package org.ideacapture.desktop

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.nio.channels.FileChannel
import java.nio.channels.FileLock
import java.nio.file.*
import java.nio.file.attribute.PosixFilePermissions
import java.time.Duration
import java.util.UUID
import java.util.concurrent.Executors
import kotlinx.coroutines.channels.Channel
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.*
import org.ideacapture.ServiceDiscovery
import org.ideacapture.SourceMaterial
import org.ideacapture.service.stateDirectory

/** Separate from service/queue ownership. Only access metadata ever reaches disk. */
internal class UiOwner private constructor(private val server: HttpServer, private val lock: FileLock,
    private val file: FileChannel, private val discovery: Path, val entries: Channel<UiEntry>) : AutoCloseable {
    override fun close() {
        server.stop(0)
        (server.executor as java.util.concurrent.ExecutorService).shutdownNow()
        entries.close()
        Files.deleteIfExists(discovery)
        Files.deleteIfExists(discovery.resolveSibling("process.pid"))
        lock.release(); file.close()
    }
    companion object {
        fun open(entry: UiEntry): UiOwner? {
            val directory = stateDirectory().resolve("ui")
            Files.createDirectories(directory)
            require(!Files.isSymbolicLink(directory) && Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS))
            val user = directory.fileSystem.userPrincipalLookupService.lookupPrincipalByName(System.getProperty("user.name"))
            require(Files.getOwner(directory, LinkOption.NOFOLLOW_LINKS) == user)
            Files.setPosixFilePermissions(directory, PosixFilePermissions.fromString("rwx------"))
            val file = FileChannel.open(directory.resolve("owner.lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS)
            val lock = file.tryLock()
            val discovery = directory.resolve("access.json")
            if (lock == null) {
                file.close()
                // An owner may still be starting. Failure never starts an independent draft owner.
                val launchId = UUID.randomUUID().toString()
                var failure: Exception? = null
                val deadline = System.nanoTime() + java.util.concurrent.TimeUnit.SECONDS.toNanos(5)
                while (System.nanoTime() < deadline) {
                    try {
                        val d = Json.decodeFromString<ServiceDiscovery>(Files.readString(discovery))
                        require(d.version == 1 && d.port in 1..65535 && d.token.isNotEmpty())
                        val request = HttpRequest.newBuilder(URI("http://127.0.0.1:${d.port}/v1/entry"))
                            .timeout(Duration.ofSeconds(2)).header("Authorization", "Bearer ${d.token}")
                            .POST(HttpRequest.BodyPublishers.ofString(entry.encode(launchId))).build()
                        val response = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(1)).build()
                            .send(request, HttpResponse.BodyHandlers.discarding())
                        check(response.statusCode() == 200) { "UI owner rejected launch" }
                        return null
                    } catch (problem: Exception) { failure = problem; Thread.sleep(50) }
                }
                throw IllegalStateException("Cannot forward to the running UI. Restart the UI application; no incoming capture was saved.", failure)
            }
            var server: HttpServer? = null
            try {
                val entries = Channel<UiEntry>(16)
                val token = UUID.randomUUID().toString() + UUID.randomUUID().toString()
                server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
                server.executor = Executors.newSingleThreadExecutor { work -> Thread(work, "capture-ui-entry").apply { isDaemon = true } }
                val acceptedLaunches = mutableSetOf<String>()
                server.createContext("/v1/entry") { call ->
                    call.use {
                        val status = if (call.requestMethod != "POST" || call.requestURI.path != "/v1/entry" ||
                            call.requestHeaders.getFirst("Origin") != null || call.requestHeaders.getFirst("Authorization") != "Bearer $token") 403
                        else try {
                            val body = call.requestBody.readBytes().toString(Charsets.UTF_8)
                            val launchId = Json.parseToJsonElement(body).jsonObject.getValue("launchId").jsonPrimitive.content
                            require(UUID.fromString(launchId).toString() == launchId)
                            val next = UiEntry.decode(body)
                            if (launchId in acceptedLaunches) 200
                            else if (entries.trySend(next).isSuccess) { acceptedLaunches += launchId; 200 } else 503
                        } catch (_: Exception) { 400 }
                        call.sendResponseHeaders(status, -1)
                    }
                }
                server.start()
                val temporary = Files.createTempFile(directory, "access-", ".tmp", PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))
                try {
                    Files.writeString(temporary, Json { encodeDefaults = true }.encodeToString(ServiceDiscovery(port = server.address.port, token = token)))
                    Files.move(temporary, discovery, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
                } finally { Files.deleteIfExists(temporary) }
                Files.writeString(directory.resolve("process.pid"), ProcessHandle.current().pid().toString(), StandardOpenOption.CREATE, StandardOpenOption.TRUNCATE_EXISTING, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS)
                Files.setPosixFilePermissions(directory.resolve("process.pid"), PosixFilePermissions.fromString("rw-------"))
                return UiOwner(server, lock, file, discovery, entries)
            } catch (failure: Exception) {
                server?.stop(0); lock.release(); file.close(); throw failure
            }
        }
    }
}

private fun UiEntry.encode(launchId: String): String = buildJsonObject {
    put("launchId", launchId)
    put("capture", capture)
    source?.let { put("source", Json.encodeToJsonElement(it)) }
    returnWindow?.let { put("returnWindow", it) }; returnPid?.let { put("returnPid", it) }
}.toString()

private fun UiEntry.Companion.decode(value: String): UiEntry {
    val json = Json.parseToJsonElement(value).jsonObject
    val address = json["returnWindow"]?.jsonPrimitive?.content
    val pid = json["returnPid"]?.jsonPrimitive?.int
    if (address != null || pid != null) OriginWindow(requireNotNull(address), requireNotNull(pid))
    return UiEntry(json.getValue("capture").jsonPrimitive.boolean, json["source"]?.let { Json.decodeFromJsonElement<SourceMaterial>(it) }, address, pid)
}
