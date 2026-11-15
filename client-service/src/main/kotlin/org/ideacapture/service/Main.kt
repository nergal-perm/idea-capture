package org.ideacapture.service

import io.ktor.http.*
import io.ktor.serialization.kotlinx.json.*
import io.ktor.server.application.*
import io.ktor.server.cio.*
import io.ktor.server.engine.*
import io.ktor.server.plugins.contentnegotiation.*
import io.ktor.server.request.*
import io.ktor.server.response.*
import io.ktor.server.routing.*
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.nio.file.StandardOpenOption
import java.nio.file.attribute.PosixFilePermissions
import java.time.OffsetDateTime
import java.security.MessageDigest
import androidx.sqlite.SQLiteConnection
import androidx.sqlite.SQLiteException
import java.util.UUID
import java.util.concurrent.CountDownLatch
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*

fun stateDirectory(): Path = System.getenv("IDEA_CAPTURE_STATE_DIR")?.let(Path::of)
    ?: Path.of(System.getenv("XDG_STATE_HOME") ?: (System.getProperty("user.home") + "/.local/state"), "idea-capture")

fun main() = runService()

fun inputFingerprint(input: SaveCapture): String = MessageDigest.getInstance("SHA-256")
    .digest(canonicalInput(input).toByteArray(Charsets.UTF_8))
    .joinToString("") { "%02x".format(it) }

private fun saveFailure(failure: Throwable, knownNotCommitted: Boolean): ServiceError {
    val cause = if (failure is SaveNotCommitted) failure.cause ?: failure else failure
    // AndroidX exposes SQLite result codes only through this stable prefix.
    // Never return the raw exception: it may include paths or statement details.
    val sqliteCode = if (cause is SQLiteException)
        Regex("^Error code: ([0-9]+),").find(cause.message.orEmpty())?.groupValues?.get(1)?.toIntOrNull()?.and(255) else null
    val (kind, action) = when (sqliteCode) {
        13 -> "storage_full" to "Storage is full. Free space on this device, then Retry save."
        3, 8, 14, 23 -> "storage_access" to "Cannot write capture storage. Fix storage permissions or access, then Retry save."
        10 -> "storage_io" to "Capture storage could not be written. Check the device storage, then Retry save."
        else -> "service_unavailable" to "Local save could not be confirmed. Restore the client service, then Retry save."
    }
    return ServiceError(action, if (knownNotCommitted) "save_not_committed" else "save_outcome_unknown", kind)
}

class SystemDeliveryClock : DeliveryClock {
    override fun now() = java.time.Instant.now().toString()
    override fun after(seconds: Long) = java.time.Instant.now().plusSeconds(seconds).toString()
    override fun isDue(at: String) = !java.time.Instant.parse(at).isAfter(java.time.Instant.now())
}

fun runService(beforeCommit: () -> Unit = {}, afterCommit: () -> Unit = {},
    configureStorage: (SQLiteConnection) -> Unit = {}, beforeSchemaCommit: () -> Unit = {}, observeFailure: (Exception) -> Unit = {}, afterAccount: () -> Unit = {}, beforeCleanupCommit: () -> Unit = {}, beforeResolutionCommit: () -> Unit = {}, afterResolutionCommit: () -> Unit = {}, clock: DeliveryClock = SystemDeliveryClock()) {
    val state = stateDirectory()
    Files.createDirectories(state)
    Files.setPosixFilePermissions(state, PosixFilePermissions.fromString("rwx------"))
    FileChannel.open(state.resolve("owner.lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE).use { channel ->
        val lock = channel.tryLock() ?: error("Client service already owns this queue")
        lock.use {
            val queue = SqliteQueue(state.resolve("queue.sqlite").toString(), ::inputFingerprint, beforeCommit, configureStorage, beforeSchemaCommit, beforeCleanupCommit, beforeResolutionCommit)
            val captures = LocalCaptures(queue, ::inputFingerprint) { input ->
                UUID.fromString(input.captureId)
                val now = OffsetDateTime.parse(input.capturedAt)
                CaptureDescription(id = input.captureId, comment = input.comment,
                    capturedAt = input.capturedAt, localDate = now.toLocalDate().toString(), utcOffset = now.offset.id, source = input.source, category = input.category)
            }
            val token = UUID.randomUUID().toString() + UUID.randomUUID().toString()
            val gate = Any()
            val stopped = CountDownLatch(1)
            val deliveryProblems = mutableMapOf<String, String>()
            val storageRetryAt = mutableMapOf<String, String>()
            val storageFailures = mutableMapOf<String, Int>()
            val inFlight = mutableSetOf<String>()
            val workers = java.util.concurrent.Executors.newCachedThreadPool()
            val delivery = System.getenv("IDEA_CAPTURE_BACKEND_URL")?.let { url ->
                val backend = runCatching<CaptureBackend> { HttpsBackend(url) }.getOrElse {
                    object : CaptureBackend {
                        override fun status(id: String): DeliveryStatus? = throw DeliveryProtocolError("backend_configuration")
                        override fun submit(capture: CaptureDescription): DeliveryStatus = throw DeliveryProtocolError("backend_configuration")
                        override fun resolve(id: String, decision: ResolveUncertainty): DeliveryStatus = throw DeliveryProtocolError("backend_configuration")
                    }
                }
                val orchestrator = DeliveryOrchestrator(queue, backend, ::inputFingerprint, clock) { operation -> synchronized(gate) { try { operation() } catch (failure: DeliveryProtocolError) { throw failure } catch (failure: Exception) { throw DeliveryStorageError(failure) } } }
                java.util.concurrent.Executors.newSingleThreadScheduledExecutor().also { executor ->
                    executor.scheduleWithFixedDelay({
                        val due = synchronized(gate) { runCatching { orchestrator.due().filter { (storageRetryAt[it.capture.id]?.let(clock::isDue) != false) && inFlight.add(it.capture.id) } }.getOrDefault(emptyList()) }
                        due.forEach { item -> workers.submit {
                            try {
                                orchestrator.deliver(item)
                                synchronized(gate) { deliveryProblems.remove(item.capture.id); storageRetryAt.remove(item.capture.id); storageFailures.remove(item.capture.id) }
                            } catch (_: Exception) {
                                synchronized(gate) {
                                    val failures = (storageFailures[item.capture.id] ?: 0).coerceAtMost(9)
                                    storageRetryAt[item.capture.id] = clock.after((1L shl failures).coerceAtMost(300))
                                    storageFailures[item.capture.id] = failures + 1
                                    deliveryProblems[item.capture.id] = "Local delivery storage could not be updated. The complete capture and last durable outcome are retained. Repair device space, permissions or storage, then Retry; restart the client service if needed. Retry checks backend status first." }
                            } finally { synchronized(gate) { inFlight.remove(item.capture.id) } }
                        } }
                    }, 0, 250, java.util.concurrent.TimeUnit.MILLISECONDS)
                }
            }
            val server = embeddedServer(CIO, host = "127.0.0.1", port = 0) {
                install(ContentNegotiation) { json() }
                intercept(ApplicationCallPipeline.Call) {
                    if (call.request.headers["Origin"] != null || call.request.headers[HttpHeaders.Authorization] != "Bearer $token") {
                        call.respond(HttpStatusCode.Forbidden, ServiceError("Local service access denied"))
                        finish()
                    }
                }
                routing {
                    post("/v1/captures/{id}/resolution") {
                        try {
                            val decision = call.receive<ResolveUncertainty>()
                            synchronized(gate) {
                                val id = call.parameters["id"]!!
                                queue.requestResolution(id, decision)
                                val item = queue.pending().first { it.capture.id == id }
                                queue.schedule(id, item.attempts, clock.now())
                            }
                            afterResolutionCommit()
                            call.respond(mapOf("status" to "decision_saved"))
                        } catch (_: ResolutionConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("This uncertainty decision no longer applies. Refresh the queue.", "resolution_conflict")) }
                        catch (_: CaptureConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("Capture fingerprint differs", "identity_conflict")) }
                        catch (_: IllegalArgumentException) { call.respond(HttpStatusCode.BadRequest, ServiceError("Invalid uncertainty decision", "invalid_resolution")) }
                        catch (_: Exception) { call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Decision could not be saved. The complete capture is retained.", "storage_unavailable")) }
                    }
                    post("/v1/captures/{id}/retry") {
                        try {
                            synchronized(gate) {
                                val item = queue.pending().firstOrNull { it.capture.id == call.parameters["id"] } ?: throw NoSuchElementException()
                                queue.schedule(item.capture.id, 0, clock.now(),
                                    if(item.uncertaintyToken != null || item.state == "uncertain") "uncertain" else "waiting")
                                deliveryProblems.remove(item.capture.id); storageRetryAt.remove(item.capture.id); storageFailures.remove(item.capture.id)
                            }
                            call.respond(mapOf("status" to "retry_scheduled"))
                        } catch (_: NoSuchElementException) { call.respond(HttpStatusCode.NotFound, ServiceError("Capture no longer pending")) }
                        catch (_: Exception) { call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Retry could not be scheduled. Repair local storage; the capture is retained.", "storage_unavailable")) }
                    }
                    get("/v1/queue") { call.respond(synchronized(gate) { queue.pending().map { item ->
                        deliveryProblems[item.capture.id]?.let { item.copy(reason = it) } ?: item
                    } }) }
                    get("/v1/submissions/{requestId}") {
                        val saved = synchronized(gate) { queue.submission(call.parameters["requestId"]!!) }
                        if (saved == null) call.respond(HttpStatusCode.NotFound, ServiceError("Submission not committed"))
                        else call.respond(saved)
                    }
                    post("/v1/submissions/{requestId}/accounted") {
                        try {
                            val input = call.receive<AccountSubmission>()
                            synchronized(gate) { queue.account(call.parameters["requestId"]!!, input.inputFingerprint) }
                            afterAccount()
                            call.respond(HttpStatusCode.OK, mapOf("status" to "accounted"))
                        } catch (failure: SaveNotCommitted) {
                            call.respond(HttpStatusCode.ServiceUnavailable, saveFailure(failure, true))
                        } catch (_: CaptureConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("Receipt fingerprint differs")) }
                        catch (_: Exception) { call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Could not account for result")) }
                    }
                    put("/v1/submissions/{requestId}") {
                        val requestId = call.parameters["requestId"]!!
                        val input = try { call.receive<SaveCapture>() } catch (_: Exception) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Invalid save description")); return@put
                        }
                        try { UUID.fromString(requestId) } catch (_: IllegalArgumentException) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Use version 1, a UUID submission ID and a nonempty comment")); return@put
                        }
                        try {
                            UUID.fromString(requestId)
                            val result = synchronized(gate) {
                                captures.save(requestId, input)
                            }
                            afterCommit()
                            call.respond(result)
                        } catch (failure: SaveNotCommitted) {
                            call.respond(HttpStatusCode.ServiceUnavailable, saveFailure(failure, true))
                        } catch (_: CaptureConflict) {
                            call.respond(HttpStatusCode.Conflict, ServiceError("Submission already committed with different content"))
                        } catch (_: java.time.format.DateTimeParseException) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Invalid originating timestamp", "save_not_committed"))
                        } catch (_: UnsupportedCaptureVersion) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Unsupported capture version; upgrade the application", "unsupported_version", "protocol_intervention"))
                        } catch (_: IllegalArgumentException) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Use version 1 and a nonempty comment"))
                        } catch (failure: Exception) {
                            observeFailure(failure)
                            call.respond(HttpStatusCode.ServiceUnavailable, saveFailure(failure, false))
                        }
                    }
                }
            }
            try {
                server.start(wait = false)
                val port = runBlocking { server.engine.resolvedConnectors().single().port }
                val discovery = state.resolve("service.json")
                val temp = Files.createTempFile(state, "discovery-", ".json", PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))
                Files.writeString(temp, Json.encodeToString(ServiceDiscovery(port = port, token = token)))
                Files.move(temp, discovery, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
                val hook = Thread { server.stop(500, 1500); stopped.countDown() }
                Runtime.getRuntime().addShutdownHook(hook)
                try { stopped.await() } finally { runCatching { Runtime.getRuntime().removeShutdownHook(hook) } }
            } finally { delivery?.shutdownNow(); workers.shutdownNow(); workers.awaitTermination(10, java.util.concurrent.TimeUnit.SECONDS); server.stop(500, 1500); synchronized(gate) { queue.close() } }
        }
    }
}
