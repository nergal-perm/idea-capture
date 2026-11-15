package org.ideacapture.desktop

import androidx.compose.foundation.layout.*
import androidx.compose.material.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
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
import org.ideacapture.ui.*
import org.ideacapture.service.runService
import org.ideacapture.service.stateDirectory

private class QueueDecisionFailure(val reason: String) : Exception()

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
    fun retry(item: QueuedCapture) {
        val response = request("POST", "/v1/captures/${item.capture.id}/retry")
        if(response.statusCode() != 200) throw QueueDecisionFailure(runCatching { Json.decodeFromString<ServiceError>(response.body()).error }
            .getOrDefault("Retry could not be scheduled. Restore the client service/storage; the capture is retained."))
    }
    fun resolve(item: QueuedCapture, action: String) {
        val decision = ResolveUncertainty(inputFingerprint(item.capture.command()), requireNotNull(item.uncertaintyToken), action)
        val response = request("POST", "/v1/captures/${item.capture.id}/resolution", Json.encodeToString(decision))
        if (response.statusCode() != 200) throw QueueDecisionFailure(runCatching { Json.decodeFromString<ServiceError>(response.body()).error }
            .getOrDefault("Decision could not be saved. The complete capture is retained; repeat the same action after restoring the client service."))
    }
    fun account(saved: SavedSubmission) {
        request("POST", "/v1/submissions/${saved.requestId}/accounted", Json.encodeToString(AccountSubmission(saved.inputFingerprint)))
    }

}

fun main(args: Array<String>) {
    if ("--backend" in args) { org.ideacapture.backend.runBackend(); return }
    if ("--service" in args) { runService(); return }
    val initialSource = try {
        if ("--source-stdin" in args) Json.decodeFromString<SourceMaterial>(System.`in`.readBytes().toString(Charsets.UTF_8)) else SourceMaterial()
    } catch (_: Exception) { System.err.println("Cannot read source input. No capture was saved."); return }
    fun option(name: String): String? = args.indexOf(name).takeIf { it >= 0 }?.let { args.getOrNull(it + 1) }
    val origin = try {
        if ("--return-window" in args || "--return-pid" in args) OriginWindow(requireNotNull(option("--return-window")), requireNotNull(option("--return-pid")).toInt()) else null
    } catch (_: Exception) { System.err.println("Invalid source return address. No capture was saved."); return }
    val captureEntry = "--capture" in args || "--source-stdin" in args
    application {
        Window(onCloseRequest = ::exitApplication, title = "Idea Capture") {
            LaunchedEffect(Unit) { window.minimumSize = java.awt.Dimension(640, 720) }
            CaptureApp(captureEntry, initialSource, onExit = { origin?.restore(); exitApplication() })
        }
    }
}

@Composable
fun CaptureApp(captureEntry: Boolean, initialSource: SourceMaterial = SourceMaterial(), onExit: () -> Unit) {
    val client = remember { ServiceClient() }
    val scope = rememberCoroutineScope()
    var form by remember { mutableStateOf(captureEntry) }
    var source by remember { mutableStateOf(initialSource) }
    var category by remember { mutableStateOf<String?>(null) }
    var comment by remember { mutableStateOf("") }
    var command by remember { mutableStateOf<SaveComment?>(null) }
    var submission by remember { mutableStateOf<String?>(null) }
    var submitting by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var queue by remember { mutableStateOf<List<QueuedCapture>>(emptyList()) }
    var queueError by remember { mutableStateOf<String?>(null) }
    var resolutionError by remember { mutableStateOf<String?>(null) }
    var resolvingIds by remember { mutableStateOf<Set<String>>(emptySet()) }
    LaunchedEffect(form) {
        while (!form) {
            try {
                queue = withContext(Dispatchers.IO) { client.queue() }
                queueError = null
                if (queue.isEmpty()) resolutionError = null
            } catch (_: Exception) { queueError = "Cannot reach the client service. Start or restart it; saved captures remain on this device." }
            delay(2000)
        }
    }
    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            if (form) {
                CaptureForm(source, comment, category, !submitting && submission == null, submitting, submission != null, error, message,
                    onSource = { if (submission == null) source = it }, onComment = { if (submission == null) comment = it },
                    onCategory = { if (submission == null) category = it }, onSave = {

                        if (runCatching { validateText(SaveComment(comment = comment, source = source, category = category, captureId = "", capturedAt = "")) }.isFailure) { error = "Enter source material, a valid source link or a comment" }
                        else {
                            submitting = true; error = null
                            val recovering = submission != null
                            val id = submission ?: UUID.randomUUID().toString().also { submission = it }
                            scope.launch {
                                try {
                                    val input = command ?: SaveComment(comment = comment, captureId = UUID.randomUUID().toString(),
                                        capturedAt = OffsetDateTime.now().toString(), source = source.takeUnless { it.text.isEmpty() && it.context == null }, category = category).also { command = it }
                                    val saved = withContext(Dispatchers.IO) { client.save(id, input) }
                                    // Account in memory first. ACK failure must never revive this save.
                                    comment = ""; source = SourceMaterial(); category = null; submission = null; command = null
                                    scope.launch(Dispatchers.IO) { runCatching { client.account(saved) } }
                                    message = "Saved on this device"
                                    delay(900)
                                    comment = ""; submission = null; message = null
                                    if (captureEntry) onExit() else form = false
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
                    }, onDismiss = { if (captureEntry) onExit() else form = false })
            } else {
                QueueScreen(queue, queueError ?: resolutionError, onNewCapture = { form = true; error = null },
                    resolvingIds = resolvingIds, onRetry = { item ->
                        resolutionError = null
                        resolvingIds = resolvingIds + item.capture.id
                        scope.launch {
                            try {
                                withContext(Dispatchers.IO) { client.retry(item) }
                                queue = withContext(Dispatchers.IO) { client.queue() }
                            } catch (failure: QueueDecisionFailure) { resolutionError = failure.reason }
                            catch (_: Exception) { resolutionError = "Retry could not be confirmed. Restore the client service; the capture is retained." }
                            finally { resolvingIds = resolvingIds - item.capture.id }
                        }
                    }, onResolve = { item, action ->
                        resolutionError = null
                        resolvingIds = resolvingIds + item.capture.id
                        scope.launch {
                            try {
                                withContext(Dispatchers.IO) { client.resolve(item, action) }
                                queue = withContext(Dispatchers.IO) { client.queue() }
                            } catch (failure: QueueDecisionFailure) { resolutionError = failure.reason }
                            catch (_: Exception) { resolutionError = "Decision could not be confirmed. The complete capture is retained; restore the client service and repeat the same action." }
                            finally { resolvingIds = resolvingIds - item.capture.id }
                        }
                    })
            }
        }
    }
}
