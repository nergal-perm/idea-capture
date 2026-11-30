package org.ideacapture.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.unit.dp
import org.ideacapture.*

@Composable
fun CaptureForm(source: SourceMaterial, comment: String, category: String?, editable: Boolean,
    busy: Boolean, recovering: Boolean, error: String?, message: String?,
    onSource: (SourceMaterial) -> Unit, onComment: (String) -> Unit, onCategory: (String?) -> Unit,
    onSave: () -> Unit, onDismiss: () -> Unit, onSendToFactory: (() -> Unit)? = null) {
    val commentFocus = remember { FocusRequester() }
    LaunchedEffect(Unit) { commentFocus.requestFocus() }
    Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("New capture", style = MaterialTheme.typography.h5)
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedTextField(comment, onComment, Modifier.fillMaxWidth().focusRequester(commentFocus), enabled = editable,
                label = { Text("Your own comment") }, minLines = 3, maxLines = 6)
            OutlinedTextField(source.text, { onSource(source.copy(text = it)) }, Modifier.fillMaxWidth(), enabled = editable,
                label = { Text("Source material") }, minLines = 3, maxLines = 6)
            Text("Source context · optional", style = MaterialTheme.typography.subtitle2)
            val context = source.context ?: SourceContext()
            @Composable fun field(label: String, value: ContextValue?, change: (ContextValue?) -> SourceContext) {
                Column {
                    OutlinedTextField(value?.value ?: "", { text ->
                        onSource(source.copy(context = change(text.takeIf { it.isNotEmpty() }?.let { ContextValue(it, "manual") })))
                    }, Modifier.fillMaxWidth(), enabled = editable, singleLine = true, label = { Text(label) })
                    Text(if (value?.value.isNullOrBlank()) "$label missing — optionally add it" else "$label (${value.provenance})", style = MaterialTheme.typography.caption)
                }
            }
            field("Title", context.title) { context.copy(title = it) }
            field("Link", context.url) { context.copy(url = it) }
            field("Application", context.application) { context.copy(application = it) }
            field("Filename", context.filename) { context.copy(filename = it) }
            var choosing by remember { mutableStateOf(false) }
            Box {
                OutlinedButton(onClick = { choosing = true }, enabled = editable) { Text("Category: ${category ?: "none"}") }
                DropdownMenu(expanded = choosing && editable, onDismissRequest = { choosing = false }) {
                    listOf(null, "task", "event", "fact", "emotion", "idea", "question").forEach { value ->
                        DropdownMenuItem(onClick = { onCategory(value); choosing = false }) { Text(value ?: "No category") }
                    }
                }
            }
            Text("Category applies to the whole capture.", style = MaterialTheme.typography.caption)
        }
        error?.let { Text(it, color = MaterialTheme.colors.error) }
        message?.let { Text(it) }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button(enabled = !busy, onClick = onSave) { Text(if (busy) "Saving…" else if (recovering) "Retry save" else "Save") }
            onSendToFactory?.let { send ->
                OutlinedButton(enabled = editable && !busy, onClick = send) { Text("Отправить в Фабрику") }
            }
            TextButton(onClick = onDismiss) { Text("Dismiss") }
        }
        Text("Draft stays in memory while the app runs. Quit or restart clears it.", style = MaterialTheme.typography.caption)
    }
}

@Composable
fun QueueScreen(queue: List<QueuedCapture>, error: String?, onNewCapture: () -> Unit,
    onResolve: (QueuedCapture, String) -> Unit, resolvingIds: Set<String> = emptySet(), onRetry: (QueuedCapture) -> Unit = {}) {
    Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Delivery queue", style = MaterialTheme.typography.h5)
        Button(onClick = onNewCapture) { Text("New capture") }
        error?.let { Text(it, color = MaterialTheme.colors.error) }
        if (queue.isEmpty() && error == null) Text("No pending captures")
        LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            items(queue, key = { it.capture.id }) { item ->
                val capture = item.capture
                val source = capture.source
                val hasSource = source != null && (source.text.isNotBlank() || source.context?.url?.value?.isNotBlank() == true)
                val composition = when { hasSource && capture.comment.isNotBlank() -> "Source + comment"; hasSource -> "Source"; else -> "Comment" }
                val label = listOfNotNull(source?.context?.title?.value?.takeIf { it.isNotBlank() }, source?.text?.takeIf { it.isNotBlank() },
                    source?.context?.url?.value?.takeIf { it.isNotBlank() }, capture.comment.takeIf { it.isNotBlank() }).firstOrNull() ?: "Capture"
                Card(Modifier.fillMaxWidth(), elevation = 2.dp) {
                    Column(Modifier.padding(12.dp)) {
                        Text(label.replace('\n', ' ').replace('\r', ' ').take(80))
                        val stateLabel = when(item.state) {
                            "waiting" -> "Waiting for delivery"
                            "network_unavailable" -> "Waiting for connection or backend"
                            "accepted" -> "Backend preparing delivery"
                            "publishing" -> "Publication outcome pending"
                            "uncertain" -> "Uncertain delivery"
                            else -> "Repair required: ${item.state}"
                        }
                        Text("${capture.capturedAt} · $composition · ${capture.category ?: "No category"} · $stateLabel", style = MaterialTheme.typography.caption)
                        item.reason?.let { Text(it) }
                        if(item.state != "uncertain" || item.resolution != null || item.errorCode != null) {
                            Text(if(item.requiresDeliveryRepair()) "Waiting for repair and Retry" else "Next check: ${item.nextAttemptAt}", style = MaterialTheme.typography.caption)
                            OutlinedButton(enabled = capture.id !in resolvingIds, onClick = { onRetry(item) }) { Text(if(item.resolution != null) "Retry saved decision" else "Retry") }
                        }
                        if (item.state == "uncertain") {
                            Text("Uncertain delivery", style = MaterialTheme.typography.subtitle2)
                            if (item.resolution != null) Text("Decision saved on this device; waiting for the backend.")
                            val enabled = item.uncertaintyToken != null && item.resolution == null && capture.id !in resolvingIds
                            Button(enabled = enabled, onClick = { onResolve(item, "confirm_prior_delivery") }) { Text("Confirm prior delivery") }
                            OutlinedButton(enabled = enabled, onClick = { onResolve(item, "authorize_new_attempt") }) { Text("Authorize another publication") }
                        }

                    }
                }
            }
        }
    }
}

/** Platform-free choice: an unresolved immutable Save can only be resumed. */
@Composable
fun DraftReplacementDialog(locked: Boolean, onReplace: () -> Unit, onResume: () -> Unit) {
    AlertDialog(onDismissRequest = onResume,
        title = { Text("Replace unsaved draft?") },
        text = { Text(if (locked) "The current save may already be committed. Return to the existing draft and recover its Save before accepting another source. The incoming material has not been saved."
            else "Replacing discards the current unsaved source, comment, context and category. The incoming material will remain separate; nothing is merged.") },
        confirmButton = { TextButton(onClick = onReplace, enabled = !locked) { Text("Discard draft and replace") } },
        dismissButton = { TextButton(onClick = onResume) { Text("Return to existing draft") } })
}
