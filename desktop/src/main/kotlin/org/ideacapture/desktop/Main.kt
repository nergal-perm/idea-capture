package org.ideacapture.desktop

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.nio.file.Files
import java.time.Duration
import java.time.OffsetDateTime
import org.ideacapture.service.inputFingerprint
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*
import org.ideacapture.service.runService
import org.ideacapture.service.stateDirectory

private class SaveNotStarted(val reason: String = "Cannot reach the client service. Start or restart it and retry.", cause: Exception? = null) : Exception(cause)
private class SaveRejected(val reason: String) : Exception()
private class SaveUncertain(val reason: String) : Exception()

private class ServiceClient {
    private val http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build()
    private fun request(method: String, path: String, body: String? = null): HttpResponse<String> {
        val discovery = Json.decodeFromString<ServiceDiscovery>(Files.readString(stateDirectory().resolve("service.json")))
        check(discovery.version == 1 && discovery.port in 1..65535) { "Unsupported client service discovery" }
        val builder = HttpRequest.newBuilder(URI("http://127.0.0.1:${discovery.port}$path"))
            .timeout(Duration.ofSeconds(8)).header("Authorization", "Bearer ${discovery.token}")
            .header("Content-Type", "application/json")
        return http.send(builder.method(method, body?.let(HttpRequest.BodyPublishers::ofString)
            ?: HttpRequest.BodyPublishers.noBody()).build(), HttpResponse.BodyHandlers.ofString())
    }
    fun queue(): List<QueuedCapture> {
        val response = request("GET", "/v1/queue")
        check(response.statusCode() == 200) { "Client service access failed" }
        return Json.decodeFromString(response.body())
    }
    fun save(id: String, input: SaveComment): SavedSubmission {
        val recovered = try { request("GET", "/v1/submissions/$id") } catch (failure: Exception) { throw SaveNotStarted(cause = failure) }
        val response = when (recovered.statusCode()) {
            200 -> recovered
            404 -> request("PUT", "/v1/submissions/$id", Json.encodeToString(input))
            403 -> throw SaveNotStarted("Local service access was denied. Restart the client service to restore discovery and access, then retry.")
            else -> throw SaveNotStarted("Cannot check the local save outcome. Restart the client service, then retry.")
        }
        if (response.statusCode() != 200) {
            val error = runCatching { Json.decodeFromString<ServiceError>(response.body()) }.getOrNull()
            val reason = error?.error ?: "Local save could not be confirmed. Restore the client service, then Retry save."
            if (error?.code == "save_not_committed" || response.statusCode() in listOf(400, 403)) throw SaveRejected(reason)
            throw SaveUncertain(reason)
        }
        val saved = Json.decodeFromString<SavedSubmission>(response.body())
        check(saved.requestId == id && saved.inputFingerprint == inputFingerprint(input)
            && saved.captureId == input.captureId && saved.capturedAt == input.capturedAt) { "Local save identity differs" }
        return saved
    }
    fun account(saved: SavedSubmission) {
        request("POST", "/v1/submissions/${saved.requestId}/accounted", Json.encodeToString(AccountSubmission(saved.inputFingerprint)))
    }

}

fun main(args: Array<String>) {
    if ("--backend" in args) { org.ideacapture.backend.runBackend(); return }
    if ("--service" in args) { runService(); return }
    application {
        val client = remember { ServiceClient() }
        val scope = rememberCoroutineScope()
        val captureEntry = "--capture" in args
        var form by remember { mutableStateOf(captureEntry) }
        var comment by remember { mutableStateOf("") }
        var command by remember { mutableStateOf<SaveComment?>(null) }
        var submission by remember { mutableStateOf<String?>(null) }
        var submitting by remember { mutableStateOf(false) }
        var message by remember { mutableStateOf<String?>(null) }
        var error by remember { mutableStateOf<String?>(null) }
        var queue by remember { mutableStateOf<List<QueuedCapture>>(emptyList()) }
        var queueError by remember { mutableStateOf<String?>(null) }
        LaunchedEffect(form) {
            while (!form) {
                try {
                    queue = withContext(Dispatchers.IO) { client.queue() }
                    queueError = null
                } catch (_: Exception) { queueError = "Cannot reach the client service. Start or restart it; saved captures remain on this device." }
                delay(2000)
            }
        }
        Window(onCloseRequest = ::exitApplication, title = if (form) "Idea Capture — New capture" else "Idea Capture — Delivery queue") {
            LaunchedEffect(Unit) { window.minimumSize = java.awt.Dimension(480, 360) }
            MaterialTheme {
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        if (form) {
                            Text("New capture", style = MaterialTheme.typography.h5)
                            Text("Your own comment")
                            OutlinedTextField(comment, { if (submission == null) comment = it }, Modifier.fillMaxWidth().weight(1f),
                                enabled = !submitting && submission == null, placeholder = { Text("Capture a thought…") })
                            error?.let { Text(it, color = MaterialTheme.colors.error) }
                            message?.let { Text(it) }
                            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                Button(enabled = !submitting, onClick = {
                                    if (comment.isBlank()) { error = "Enter a nonempty comment" }
                                    else {
                                        submitting = true; error = null
                                        val recovering = submission != null
                                        val id = submission ?: UUID.randomUUID().toString().also { submission = it }
                                        scope.launch {
                                            try {
                                                val input = command ?: SaveComment(comment = comment, captureId = UUID.randomUUID().toString(),
                                                    capturedAt = OffsetDateTime.now().toString()).also { command = it }
                                                val saved = withContext(Dispatchers.IO) { client.save(id, input) }
                                                // Account in memory first. ACK failure must never revive this save.
                                                comment = ""; submission = null; command = null
                                                scope.launch(Dispatchers.IO) { runCatching { client.account(saved) } }
                                                message = "Saved on this device"
                                                delay(900)
                                                comment = ""; submission = null; message = null
                                                if (captureEntry) exitApplication() else form = false
                                            } catch (failure: SaveNotStarted) {
                                                // A recovery outage cannot erase the identity of an earlier ambiguous PUT.
                                                if (!recovering) { submission = null; command = null }
                                                error = failure.reason + " Your input is retained."
                                            } catch (failure: SaveRejected) {
                                                submission = null; command = null
                                                error = failure.reason + " Your input is retained and editable."
                                            } catch (failure: SaveUncertain) {
                                                error = "Save outcome is unknown. " + failure.reason + " Your input is retained; Retry save keeps this submission."
                                            } catch (_: Exception) {
                                                error = "Save outcome is unknown. Your input is retained. Restore the client service and Retry save to recover this submission."
                                            }
                                            finally { submitting = false }
                                        }
                                    }
                                }) { Text(if (submitting) "Saving…" else if (submission != null) "Retry save" else "Save") }
                                TextButton(enabled = !submitting, onClick = { if (captureEntry) exitApplication() else form = false }) { Text("Dismiss") }
                            }
                            Text("Unsaved input stays in memory only. Closing the app clears it.", style = MaterialTheme.typography.caption)
                        } else {
                            Text("Delivery queue", style = MaterialTheme.typography.h5)
                            Button(onClick = { form = true; error = null }) { Text("New capture") }
                            queueError?.let { Text(it, color = MaterialTheme.colors.error) }
                            if (queue.isEmpty() && queueError == null) Text("No pending captures")
                            LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                items(queue, key = { it.capture.id }) { item ->
                                    Card(Modifier.fillMaxWidth(), elevation = 2.dp) {
                                        Column(Modifier.padding(12.dp)) {
                                            Text(item.capture.comment.replace('\n', ' ').take(80))
                                            Text("${item.capture.capturedAt} · Comment · Waiting", style = MaterialTheme.typography.caption)
                                            Text(item.capture.id, style = MaterialTheme.typography.caption)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
