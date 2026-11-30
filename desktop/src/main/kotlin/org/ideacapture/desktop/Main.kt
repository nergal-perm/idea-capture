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
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*
import org.ideacapture.ui.*
import org.ideacapture.service.runService
import org.ideacapture.service.stateDirectory

data class UiEntry(val capture: Boolean = false, val source: SourceMaterial? = null, val returnWindow: String? = null, val returnPid: Int? = null) { companion object }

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
    fun save(id: String, input: SaveCapture): SavedSubmission {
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
    } catch (_: Exception) { System.err.println("Cannot read source input. No capture was saved."); kotlin.system.exitProcess(2) }
    fun option(name: String): String? = args.indexOf(name).takeIf { it >= 0 }?.let { args.getOrNull(it + 1) }
    try {
        if ("--return-window" in args || "--return-pid" in args) OriginWindow(requireNotNull(option("--return-window")), requireNotNull(option("--return-pid")).toInt()) else null
    } catch (_: Exception) { System.err.println("Invalid source return address. No capture was saved."); kotlin.system.exitProcess(2) }
    if ("--ui-owner" !in args) { launchUiOwner(args, initialSource); return }
    val captureEntry = "--capture" in args || "--source-stdin" in args
    val entry = UiEntry(captureEntry, initialSource.takeIf { "--source-stdin" in args }, option("--return-window"), option("--return-pid")?.toInt())
    val owner = try { UiOwner.open(entry) } catch (_: Exception) {
        System.err.println("Cannot open or contact the UI owner. Restart the UI application; no incoming capture was saved."); kotlin.system.exitProcess(2)
    } ?: run { println(UI_READY); return }
    owner.use {
        application(exitProcessOnExit = false) {
            var visible by remember { mutableStateOf(true) }
            var captureMode by remember { mutableStateOf(captureEntry) }
            var windowError by remember { mutableStateOf<String?>(null) }
            val captureWindow = remember { CaptureWindow() }
            Window(visible = visible, onCloseRequest = { visible = false }, title = "Idea Capture") {
                LaunchedEffect(Unit) { window.minimumSize = java.awt.Dimension(360, 320); println(UI_READY) }
                LaunchedEffect(visible, captureMode) {
                    if (visible) {
                        val prepared = withContext(Dispatchers.IO) { captureWindow.update(captureMode) }
                        windowError = if (!prepared && captureMode) "Cannot prepare the capture window. Resize this window to keep your comment visible." else null
                    }
                }
                CaptureApp(captureEntry, initialSource, onExit = { visible = false }, entries = owner.entries,
                    initialEntry = entry, onReturn = { caller ->
                        visible = false
                        if (caller?.returnWindow != null && caller.returnPid != null) OriginWindow(caller.returnWindow, caller.returnPid).restore()
                    }, onQuit = ::exitApplication,
                    onShow = { visible = true; window.toFront(); window.requestFocus() },
                    onCaptureMode = { captureMode = it }, platformError = windowError)
            }
        }
    }
}

private fun sendFactoryCapture(text: String) {
    val process = ProcessBuilder("agent-factory", "capture")
        .redirectOutput(ProcessBuilder.Redirect.DISCARD)
        .redirectError(ProcessBuilder.Redirect.DISCARD)
        .start()
    try {
        process.outputStream.use { it.write(text.toByteArray(Charsets.UTF_8)) }
        check(process.waitFor() == 0)
    } finally {
        process.destroy()
    }
}

@Composable
fun CaptureApp(captureEntry: Boolean, initialSource: SourceMaterial = SourceMaterial(), onExit: () -> Unit, entries: kotlinx.coroutines.channels.ReceiveChannel<UiEntry>? = null,
    initialEntry: UiEntry = UiEntry(captureEntry, initialSource), onReturn: (UiEntry?) -> Unit = { onExit() },
    onQuit: (() -> Unit)? = null, onShow: () -> Unit = {}, onCaptureMode: (Boolean) -> Unit = {}, platformError: String? = null) {
    val client = remember { ServiceClient() }
    val factoryAvailable = remember { System.getProperty("os.name") == "Linux" }
    val scope = rememberCoroutineScope()
    var returnEntry by remember { mutableStateOf<UiEntry?>(initialEntry.takeIf { captureEntry }) }
    var incoming by remember { mutableStateOf<UiEntry?>(null) }
    var draftGeneration by remember { mutableStateOf(0) }
    var form by remember { mutableStateOf(captureEntry) }
    var source by remember { mutableStateOf(initialSource) }
    var category by remember { mutableStateOf<String?>(null) }
    var comment by remember { mutableStateOf("") }
    var command by remember { mutableStateOf<SaveCapture?>(null) }
    var submission by remember { mutableStateOf<String?>(null) }
    var submitting by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var queue by remember { mutableStateOf<List<QueuedCapture>>(emptyList()) }
    var queueError by remember { mutableStateOf<String?>(null) }
    var resolutionError by remember { mutableStateOf<String?>(null) }
    var resolvingIds by remember { mutableStateOf<Set<String>>(emptySet()) }
    fun clearDraft() {
        comment = ""; source = SourceMaterial(); category = null; submission = null; command = null
    }
    fun closeCapture() {
        if (returnEntry == null) form = false else onReturn(returnEntry)
        returnEntry = null
    }
    fun hasDraft() = source != SourceMaterial() || comment.isNotEmpty() || category != null || submission != null
    fun accept(entry: UiEntry) {
        source = entry.source ?: SourceMaterial(); comment = ""; category = null
        error = null; message = null; command = null; submission = null
        returnEntry = entry; draftGeneration++; form = true
    }
    LaunchedEffect(entries) {
        if (entries != null) for (entry in entries) {
            // Do not let a later launch replace an incoming offer or a save's return destination.
            snapshotFlow { incoming == null && !submitting && message == null }.first { it }
            onShow()
            if (!entry.capture) form = false
            else if (entry.source != null && hasDraft()) { incoming = entry; form = true }
            else if (hasDraft()) form = true
            else accept(entry)
        }
    }
    LaunchedEffect(form) {
        onCaptureMode(form)
        while (!form) {
            try {
                queue = withContext(Dispatchers.IO) { client.queue() }
                queueError = null
                if (queue.isEmpty()) resolutionError = null
            } catch (_: Exception) { queueError = "Cannot reach the client service. Start or restart it; saved captures remain on this device." }
            delay(2000)
        }
    }
    val sendToFactory: () -> Unit = send@ {
        if (submitting || submission != null || message != null) return@send
        val context = source.context
        val details = listOf(
            "Title" to context?.title?.value,
            "Link" to context?.url?.value,
            "Application" to context?.application?.value,
            "Filename" to context?.filename?.value,
        ).mapNotNull { (label, value) -> value?.takeIf { it.isNotEmpty() }?.let { "$label: $it" } }
        val text = (listOf(comment, source.text) + details).filter { it.isNotEmpty() }.joinToString("\n\n")
        if (text.isBlank()) {
            error = "Введите текст для отправки в Фабрику."
            return@send
        }
        submitting = true
        error = null
        scope.launch {
            try {
                withContext(Dispatchers.IO) { sendFactoryCapture(text) }
                clearDraft()
                closeCapture()
            } catch (cancelled: kotlinx.coroutines.CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                error = "Не удалось подтвердить отправку в Фабрику. Черновик сохранён в форме."
            } finally {
                submitting = false
            }
        }
    }
    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            if (form) {
                key(draftGeneration) { CaptureForm(source, comment, category, !submitting && submission == null, submitting, submission != null, error ?: platformError, message,
                    onSource = { if (submission == null) source = it }, onComment = { if (submission == null) comment = it },
                    onCategory = { if (submission == null) category = it }, onSave = save@ {
                        if (submitting || message != null) return@save

                        if (runCatching { validateText(SaveCapture(comment = comment, source = source, category = category, captureId = "", capturedAt = "")) }.isFailure) { error = "Enter source material, a valid source link or a comment" }
                        else {
                            submitting = true; error = null
                            val recovering = submission != null
                            val id = submission ?: UUID.randomUUID().toString().also { submission = it }
                            scope.launch {
                                try {
                                    val input = command ?: SaveCapture(comment = comment, captureId = UUID.randomUUID().toString(),
                                        capturedAt = OffsetDateTime.now().toString(), source = source.takeUnless { it.text.isEmpty() && it.context == null }, category = category).also { command = it }
                                    val saved = withContext(Dispatchers.IO) { client.save(id, input) }
                                    // Account in memory first. ACK failure must never revive this save.
                                    clearDraft()
                                    scope.launch(Dispatchers.IO) { runCatching { client.account(saved) } }
                                    message = "Saved on this device"
                                    delay(900)
                                    message = null
                                    closeCapture()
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
                    }, onDismiss = { if (returnEntry != null) onReturn(returnEntry) else form = false },
                    onSendToFactory = if (factoryAvailable) sendToFactory else null) }
            } else {
                Column(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f)) { QueueScreen(queue, queueError ?: resolutionError, onNewCapture = { form = true },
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
                    }) }
                onQuit?.let { quit -> TextButton(onClick = quit) { Text("Quit application (clears unsaved draft)") } }
                }
            }
            incoming?.let { offered -> DraftReplacementDialog(submission != null || submitting,
                onReplace = { if (submission == null && !submitting) { accept(offered); incoming = null } },
                onResume = { incoming = null; form = true }) }
        }
    }
}
