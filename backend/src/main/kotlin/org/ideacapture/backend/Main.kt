package org.ideacapture.backend

import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.execSQL
import io.ktor.http.*
import io.ktor.serialization.kotlinx.json.*
import io.ktor.server.application.*
import io.ktor.server.cio.*
import io.ktor.server.engine.*
import io.ktor.server.plugins.contentnegotiation.*
import io.ktor.server.request.*
import io.ktor.server.response.*
import io.ktor.server.routing.*
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.nio.file.*
import java.nio.file.attribute.PosixFilePermissions
import java.nio.file.attribute.BasicFileAttributes
import java.security.MessageDigest
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*

fun fingerprint(input: SaveCapture): String = digest(canonicalInput(input).toByteArray(Charsets.UTF_8))
private fun digest(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

/** Inert production checkpoint port; deterministic faults live in test launchers only. */
fun main() = runBackend()
fun runBackend(checkpoint: (String) -> Unit = {}, configureStorage: (SQLiteConnection) -> Unit = {}) {
    val state = Path.of(requireNotNull(System.getenv("IDEA_CAPTURE_BACKEND_STATE_DIR")))
    val vault = Path.of(requireNotNull(System.getenv("IDEA_CAPTURE_VAULT"))).toRealPath()
    val inbox = Path.of(requireNotNull(System.getenv("IDEA_CAPTURE_INBOX"))).toRealPath()
    require(inbox.startsWith(vault) && inbox != vault) { "Inbox must be inside the configured vault" }
    require(Files.isDirectory(inbox, LinkOption.NOFOLLOW_LINKS)) { "Inbox must exist" }
    Files.createDirectories(state)
    Files.setPosixFilePermissions(state, PosixFilePermissions.fromString("rwx------"))
    FileChannel.open(state.resolve("owner.lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE).use { channel ->
        (channel.tryLock() ?: error("Backend already owns this store")).use {
            BackendStore(state.resolve("backend.sqlite"), vault, inbox, checkpoint, configureStorage).use { store ->
                val worker = Executors.newSingleThreadScheduledExecutor()
                worker.scheduleWithFixedDelay({ runCatching { store.process() } }, 0, 1, TimeUnit.SECONDS)
                val server = embeddedServer(CIO, host = "127.0.0.1", port = System.getenv("IDEA_CAPTURE_BACKEND_PORT")?.toInt() ?: 18080) {
                    install(ContentNegotiation) { json() }
                    routing {
                        get("/v1/captures/{id}") {
                            val status = store.status(call.parameters["id"]!!)
                            if (status == null) call.respond(HttpStatusCode.NotFound, ServiceError("Unknown capture", "not_found"))
                            else {
                                if (status.state == "delivered") checkpoint("delivered_response")
                                call.respond(status)
                            }
                        }
                        post("/v1/captures/{id}/resolution") {
                            try {
                                val result = store.resolve(call.parameters["id"]!!, call.receive<ResolveUncertainty>())
                                call.respond(result)
                            } catch (_: CaptureConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("Capture fingerprint differs", "identity_conflict", "protocol_intervention")) }
                            catch (_: ResolutionConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("This uncertainty decision no longer applies. Refresh the queue.", "resolution_conflict", "protocol_intervention")) }
                            catch (_: IllegalArgumentException) { call.respond(HttpStatusCode.BadRequest, ServiceError("Invalid uncertainty decision", "invalid_resolution", "protocol_intervention")) }
                            catch (_: Exception) { call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Decision could not be committed", "storage_unavailable")) }
                        }
                        put("/v1/captures/{id}") {
                            try {
                                val text = call.receiveText()
                                val capture = Json.decodeFromString<CaptureDescription>(text)
                                validateText(capture.command())
                                UUID.fromString(capture.id)
                                require(capture.id == call.parameters["id"])
                                val time = OffsetDateTime.parse(capture.capturedAt)
                                require(time.toLocalDate().toString() == capture.localDate && time.offset.id == capture.utcOffset)
                                val result = store.accept(capture)
                                checkpoint("intake_committed")
                                if (result.state == "delivered") checkpoint("delivered_response")
                                call.respond(if (result.state == "delivered") HttpStatusCode.OK else HttpStatusCode.Accepted, result)
                            } catch (_: UnsupportedCaptureVersion) { call.respond(HttpStatusCode.BadRequest, ServiceError("Unsupported capture version; upgrade the application", "unsupported_version", "protocol_intervention")) }
                            catch (_: CaptureConflict) { call.respond(HttpStatusCode.Conflict, ServiceError("Capture has different immutable content", "identity_conflict", "protocol_intervention")) }
                            catch (_: IllegalArgumentException) { call.respond(HttpStatusCode.BadRequest, ServiceError("Invalid or unsupported capture description", "invalid_capture", "protocol_intervention")) }
                            catch (_: Exception) { call.respond(HttpStatusCode.ServiceUnavailable, ServiceError("Backend storage unavailable", "storage_unavailable")) }
                        }
                    }
                }
                val stopped = java.util.concurrent.CountDownLatch(1)
                val hook = Thread { server.stop(500, 1500); worker.shutdownNow(); stopped.countDown() }
                Runtime.getRuntime().addShutdownHook(hook)
                try { server.start(wait = false); stopped.await() }
                finally { worker.shutdownNow(); worker.awaitTermination(10, TimeUnit.SECONDS); server.stop(500, 1500); runCatching { Runtime.getRuntime().removeShutdownHook(hook) } }
            }
        }
    }
}

private class BackendStore(path: Path, private val vault: Path, private val inbox: Path, private val checkpoint: (String) -> Unit, configureStorage: (SQLiteConnection) -> Unit) : AutoCloseable {
    private val publicationProblems = mutableSetOf<String>()
    private val writeFailures = mutableSetOf<String>()
    private val db: SQLiteConnection = BundledSQLiteDriver().open(path.toString())
    private val gate = Any()
    private val inFlight = mutableSetOf<String>()
    private val publishers = Executors.newCachedThreadPool()
    init {
        db.execSQL("PRAGMA journal_mode=WAL"); db.execSQL("PRAGMA synchronous=FULL")
        val version = db.prepare("PRAGMA user_version").use { it.step(); it.getLong(0) }
        check(version <= 2) { "Unsupported backend schema" }
        if (version == 0L) tx {
            db.execSQL("CREATE TABLE captures (id TEXT PRIMARY KEY NOT NULL, fingerprint TEXT NOT NULL, state TEXT NOT NULL, description TEXT, attempt TEXT, destination TEXT, digest TEXT)")
            db.execSQL("PRAGMA user_version=1")
        }
        if (version < 2) tx {
            db.execSQL("ALTER TABLE captures ADD COLUMN resolution_token TEXT")
            db.execSQL("ALTER TABLE captures ADD COLUMN resolution_action TEXT")
            db.execSQL("PRAGMA user_version=2")
        }
        recover()
        cleanup()
        configureStorage(db)
    }
    /** Only the exact intended regular file is evidence; absence never permits republication. */
    private fun recover() {
        val attempts = db.prepare("SELECT id,attempt,destination,digest FROM captures WHERE state='publishing'").use {
            buildList { while (it.step()) add(List(4) { index -> it.getText(index) }) }
        }
        for ((id, attempt, destination, expected) in attempts) {
            val complete = runCatching {
                require(Path.of(destination).fileName.toString() == destination)
                val path = inbox.resolve(destination)
                val before = Files.readAttributes(path, BasicFileAttributes::class.java, LinkOption.NOFOLLOW_LINKS)
                require(before.isRegularFile && before.fileKey() != null)
                FileChannel.open(path, StandardOpenOption.READ, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS).use { file ->
                    val hash = MessageDigest.getInstance("SHA-256")
                    val buffer = ByteBuffer.allocate(8192)
                    var header: String? = null
                    while (file.read(buffer) != -1) {
                        buffer.flip()
                        if (header == null) {
                            val prefix = buffer.asReadOnlyBuffer()
                            val bytes = ByteArray(prefix.remaining()); prefix.get(bytes)
                            header = bytes.toString(Charsets.UTF_8)
                        }
                        hash.update(buffer); buffer.clear()
                    }
                    val metadata = header.orEmpty().lineSequence().take(20).toList()
                    require("captureId: ${Json.encodeToString(id)}" in metadata && "captureAttempt: ${Json.encodeToString(attempt)}" in metadata)
                    require(hash.digest().joinToString("") { "%02x".format(it) } == expected)
                    file.force(true)
                    val after = Files.readAttributes(path, BasicFileAttributes::class.java, LinkOption.NOFOLLOW_LINKS)
                    require(after.isRegularFile && before.fileKey() == after.fileKey() && before.size() == after.size() && before.lastModifiedTime() == after.lastModifiedTime())
                    directorySync()
                    val final = Files.readAttributes(path, BasicFileAttributes::class.java, LinkOption.NOFOLLOW_LINKS)
                    require(final.isRegularFile && final.fileKey() == before.fileKey() && final.size() == before.size() && final.lastModifiedTime() == before.lastModifiedTime())
                }
                true
            }.getOrDefault(false)
            tx {
                db.prepare(if (complete) "UPDATE captures SET state='delivered',description=NULL,attempt=NULL,destination=NULL,digest=NULL,resolution_token=NULL,resolution_action=NULL WHERE id=?"
                    else "UPDATE captures SET state='uncertain' WHERE id=?").use { it.bindText(1,id); it.step() }
                checkpoint("recovery_before_commit")
            }
        }
    }
    private fun <T> tx(block: () -> T): T {
        db.execSQL("BEGIN IMMEDIATE")
        try { val result = block(); db.execSQL("COMMIT"); return result }
        catch (failure: Throwable) { runCatching { db.execSQL("ROLLBACK") }; throw failure }
    }
    fun status(id: String): DeliveryStatus? = synchronized(gate) {
        db.prepare("SELECT fingerprint,state,attempt FROM captures WHERE id=?").use {
            it.bindText(1, id)
            if (it.step()) {
                val state = it.getText(1)
                if(state != "publishing") publicationProblems.remove(id)
                if(state != "accepted") writeFailures.remove(id)
                DeliveryStatus(captureId=id, fingerprint=it.getText(0), state=state,
                    uncertaintyToken=if (state == "uncertain") it.getText(2) else null,
                    reason=if (state == "accepted" && id in writeFailures) "Backend could not write the fleeting note. Repair Inbox access, free space or storage, then Retry. The accepted capture is retained and delivery is unconfirmed." else if (state == "uncertain") "Publication could not be established after an interruption. Confirm prior delivery or explicitly authorize another publication." else if (id in publicationProblems) "Backend storage could not record publication outcome. Delivery is unconfirmed; automatic republication is blocked. Repair backend space, access or storage and restart the backend to recover evidence. Then Retry checks status; do not remove capture data." else null)
            } else null
        }
    }
    fun resolve(id: String, decision: ResolveUncertainty): DeliveryStatus = synchronized(gate) {
        require(decision.action in listOf("confirm_prior_delivery", "authorize_new_attempt"))
        val current = status(id) ?: throw ResolutionConflict()
        if (current.fingerprint != decision.fingerprint) throw CaptureConflict()
        if (current.state == "delivered") return@synchronized current
        val previous = db.prepare("SELECT resolution_token,resolution_action FROM captures WHERE id=?").use {
            it.bindText(1,id); it.step()
            if (it.isNull(0)) null else it.getText(0) to it.getText(1)
        }
        if (previous?.first == decision.uncertaintyToken) {
            if (previous.second != decision.action) throw ResolutionConflict()
            return@synchronized current
        }
        if (current.state != "uncertain" || current.uncertaintyToken != decision.uncertaintyToken) throw ResolutionConflict()
        checkpoint("decision_requested")
        tx {
            val confirm = decision.action == "confirm_prior_delivery"
            db.prepare(if (confirm) "UPDATE captures SET state='delivered',description=NULL,attempt=NULL,destination=NULL,digest=NULL,resolution_token=NULL,resolution_action=NULL WHERE id=? AND state='uncertain' AND attempt=?"
                else "UPDATE captures SET state='accepted',attempt=NULL,destination=NULL,digest=NULL,resolution_token=?,resolution_action=? WHERE id=? AND state='uncertain' AND attempt=?").use {
                var index = 1
                if (!confirm) { it.bindText(index++,decision.uncertaintyToken); it.bindText(index++,decision.action) }
                it.bindText(index++,id); it.bindText(index,decision.uncertaintyToken); it.step()
            }
            checkpoint("decision_before_commit")
        }
        checkpoint("decision_committed")
        status(id)!!
    }
    fun accept(capture: CaptureDescription): DeliveryStatus = synchronized(gate) {
        val hash = fingerprint(capture.command())
        status(capture.id)?.let { if (it.fingerprint != hash) throw CaptureConflict(); return@synchronized it }
        tx {
            db.prepare("INSERT INTO captures(id,fingerprint,state,description) VALUES(?,?,'accepted',?)").use {
                it.bindText(1,capture.id); it.bindText(2,hash); it.bindText(3,Json.encodeToString(capture)); it.step()
            }
        }
        DeliveryStatus(captureId=capture.id, fingerprint=hash, state="accepted")
    }
    fun process() {
        val pending = synchronized(gate) {
            db.prepare("SELECT description FROM captures WHERE state='accepted' ORDER BY rowid").use {
                buildList { while(it.step()) {
                    val capture = Json.decodeFromString<CaptureDescription>(it.getText(0))
                    if(inFlight.add(capture.id)) add(capture)
                } }
            }
        }
        for (capture in pending) {
            publishers.submit {
                try { publish(capture) }
                catch (_: Exception) { /* Retain accepted or blocked outcome for the next opportunity. */ }
                finally { synchronized(gate) { inFlight.remove(capture.id) } }
            }
        }
        synchronized(gate) { cleanup() }
    }
    private fun directorySync() = FileChannel.open(inbox, StandardOpenOption.READ).use { it.force(true) }
    private fun allocate(): String {
        val format = DateTimeFormatter.ofPattern("yyyyMMddHHmm")
        val used = mutableSetOf<String>()
        Files.walk(vault).use { files ->
            for (path in files.filter { it.fileName.toString().endsWith(".md") }.toList()) {
                Regex("^(\\d{12})(?: |-)").find(path.fileName.toString())?.let { used.add(it.groupValues[1]) }
                if (!Files.isSymbolicLink(path) && Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
                    Files.newBufferedReader(path).use { reader ->
                        repeat(30) { reader.readLine()?.let { line -> Regex("^id: [\"']?(\\d{12})[\"']?$").find(line)?.let { used.add(it.groupValues[1]) } } }
                    }
                }
            }
        }
        var candidate = LocalDateTime.now().withSecond(0).withNano(0)
        while (candidate.format(format) in used) candidate = candidate.plusMinutes(1)
        return candidate.format(format)
    }
    private fun render(c: CaptureDescription, noteId: String, attempt: String): ByteArray {
        fun quoted(s: String) = Json.encodeToString(s)
        // Treat every captured field as literal text, including Markdown delimiters.
        // A longer fence cannot be closed by any run inside that field. Keep the
        // original bytes between framing newlines; never trim or escape the input.
        fun StringBuilder.literal(value: String) {
            val fence = "~".repeat(maxOf(3, (Regex("~+").findAll(value).maxOfOrNull { it.value.length } ?: 0) + 1))
            append(fence).append('\n').append(value).append('\n').append(fence).append('\n')
        }
        val note = buildString {
            append("---\nid: ").append(quoted(noteId)).append("\ntype: inbox_note\nprocessingStatus: unprocessed\n")
            append("captureId: ").append(quoted(c.id)).append("\ncaptureAttempt: ").append(quoted(attempt))
            append("\ncapturedAt: ").append(quoted(c.capturedAt)).append("\ncapturedOn: ").append(quoted(c.localDate)).append("\nutcOffset: ").append(quoted(c.utcOffset)).append('\n')
            c.category?.let { append("category: ").append(quoted(it)).append('\n') }
            append("---\n")
            c.source?.let { source ->
                if (source.text.isNotEmpty()) {
                    append("\n## Source material\n\n"); literal(source.text)
                }
                source.context?.let { context ->
                    val fields = listOf("Title" to context.title,"URL" to context.url,"Application" to context.application,"Filename" to context.filename)
                        .filter { (_, value) -> value != null && value.value.isNotEmpty() }
                    if (fields.isNotEmpty()) {
                        append("\n\n## Source context\n")
                        for ((label, value) in fields) {
                            append("\n### ").append(label).append(" (").append(value!!.provenance).append(")\n\n"); literal(value.value)
                        }
                    }
                }
            }
            if (c.comment.isNotEmpty()) { append("\n\n## Comment\n\n"); literal(c.comment) }
        }
        return note.toByteArray(Charsets.UTF_8)
    }
    private fun publish(c: CaptureDescription) {
        val attempt = UUID.randomUUID().toString()
        val noteId = allocate()
        val destination = inbox.resolve("$noteId Capture.md")
        val staging = inbox.resolve(".idea-capture-${c.id}-$attempt.tmp")
        val bytes = render(c,noteId,attempt)
        var crossed = false
        try {
            FileChannel.open(staging, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS).use {
                val buffer = ByteBuffer.wrap(bytes); while(buffer.hasRemaining()) it.write(buffer); it.force(true)
            }
            directorySync()
            checkpoint("prepared")
            synchronized(gate) {
                tx {
                    db.prepare("UPDATE captures SET state='publishing',attempt=?,destination=?,digest=? WHERE id=? AND state='accepted'").use {
                        it.bindText(1,attempt); it.bindText(2,destination.fileName.toString()); it.bindText(3,digest(bytes)); it.bindText(4,c.id); it.step()
                    }
                }
            }
            crossed = true
            checkpoint("publishing_committed")
            try { Files.createLink(destination, staging) }
            catch (collision: FileAlreadyExistsException) {
                synchronized(gate) { tx { db.prepare("UPDATE captures SET state='accepted',attempt=NULL,destination=NULL,digest=NULL WHERE id=?").use { it.bindText(1,c.id); it.step() } } }
                crossed = false
                return
            }
            checkpoint("published")
            directorySync()
            checkpoint("publication_synced")
            synchronized(gate) {
                tx { db.prepare("UPDATE captures SET state='delivered',description=NULL,attempt=NULL,destination=NULL,digest=NULL,resolution_token=NULL,resolution_action=NULL WHERE id=?").use { it.bindText(1,c.id); it.step() }; checkpoint("receipt_before_commit") }
            }
            checkpoint("receipt_committed")
        } catch (failure: Exception) {
            if (!crossed) synchronized(gate) { writeFailures.add(c.id) }
            if (crossed) synchronized(gate) {
                publicationProblems.add(c.id)
                runCatching { tx { db.prepare("UPDATE captures SET state='uncertain' WHERE id=? AND state='publishing'").use { it.bindText(1,c.id); it.step() } } }
            }
            throw failure
        } finally {
            if (!crossed || status(c.id)?.state == "delivered") runCatching { Files.deleteIfExists(staging); directorySync() }
        }
    }
    private fun cleanup() {
        Files.newDirectoryStream(inbox, ".idea-capture-*.tmp").use { files ->
            for (path in files) {
                // Capture IDs retain every accepted UUID spelling; only the generated attempt has fixed width.
                val match = Regex("^\\.idea-capture-(.+)-([a-f0-9-]{36})\\.tmp$").matchEntire(path.fileName.toString()) ?: continue
                if (match.groupValues[1] in inFlight) continue
                val state = status(match.groupValues[1])?.state
                if (state == "delivered" || state == "accepted") runCatching { Files.deleteIfExists(path); directorySync() }
            }
        }
    }
    override fun close() {
        publishers.shutdownNow()
        publishers.awaitTermination(10, TimeUnit.SECONDS)
        synchronized(gate) { db.close() }
    }
}
