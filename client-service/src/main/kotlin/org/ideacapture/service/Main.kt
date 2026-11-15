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
import java.util.UUID
import java.util.concurrent.CountDownLatch
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*

fun stateDirectory(): Path = System.getenv("IDEA_CAPTURE_STATE_DIR")?.let(Path::of)
    ?: Path.of(System.getenv("XDG_STATE_HOME") ?: (System.getProperty("user.home") + "/.local/state"), "idea-capture")

fun main() = runService()

fun runService() {
    val state = stateDirectory()
    Files.createDirectories(state)
    Files.setPosixFilePermissions(state, PosixFilePermissions.fromString("rwx------"))
    FileChannel.open(state.resolve("owner.lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE).use { channel ->
        val lock = channel.tryLock() ?: error("Client service already owns this queue")
        lock.use {
            val queue = SqliteQueue(state.resolve("queue.sqlite").toString())
            val captures = LocalCaptures(queue) { input ->
                val now = OffsetDateTime.now()
                CaptureDescription(id = UUID.randomUUID().toString(), comment = input.comment,
                    capturedAt = now.toString(), localDate = now.toLocalDate().toString(), utcOffset = now.offset.id)
            }
            val token = UUID.randomUUID().toString() + UUID.randomUUID().toString()
            val gate = Any()
            val stopped = CountDownLatch(1)
            val server = embeddedServer(CIO, host = "127.0.0.1", port = 0) {
                install(ContentNegotiation) { json() }
                intercept(ApplicationCallPipeline.Call) {
                    if (call.request.headers["Origin"] != null || call.request.headers[HttpHeaders.Authorization] != "Bearer $token") {
                        call.respond(HttpStatusCode.Forbidden, ServiceError("Local service access denied"))
                        finish()
                    }
                }
                routing {
                    get("/v1/queue") { call.respond(synchronized(gate) { queue.pending() }) }
                    get("/v1/submissions/{requestId}") {
                        val saved = synchronized(gate) { queue.submission(call.parameters["requestId"]!!) }
                        if (saved == null) call.respond(HttpStatusCode.NotFound, ServiceError("Submission not committed"))
                        else call.respond(saved)
                    }
                    put("/v1/submissions/{requestId}") {
                        val requestId = call.parameters["requestId"]!!
                        val input = try { call.receive<SaveComment>() } catch (_: Exception) {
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
                            call.respond(result)
                        } catch (_: CaptureConflict) {
                            call.respond(HttpStatusCode.Conflict, ServiceError("Submission already committed with different content"))
                        } catch (_: IllegalArgumentException) {
                            call.respond(HttpStatusCode.BadRequest, ServiceError("Use version 1 and a nonempty comment"))
                        } catch (_: Exception) {
                            call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Could not commit locally; keep input and retry this submission"))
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
            } finally { server.stop(500, 1500); queue.close() }
        }
    }
}
