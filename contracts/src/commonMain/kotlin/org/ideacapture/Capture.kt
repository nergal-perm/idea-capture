package org.ideacapture

import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.*

@Serializable
data class SaveCapture(val version: Int = 1, val comment: String = "", val captureId: String, val capturedAt: String,
    val source: SourceMaterial? = null, val category: String? = null)

@Serializable
data class ContextValue(val value: String, val provenance: String)
@Serializable
data class SourceContext(val title: ContextValue? = null, val url: ContextValue? = null, val application: ContextValue? = null, val filename: ContextValue? = null)
@Serializable
data class SourceMaterial(val text: String = "", val context: SourceContext? = null)

/** Explicit v1 semantic encoding; absent additions retain existing v1 fingerprints. */
private val canonicalJson = Json { encodeDefaults = true }
fun canonicalInput(input: SaveCapture): String = buildJsonObject {
    put("version", input.version); put("comment", input.comment); put("captureId", input.captureId); put("capturedAt", input.capturedAt)
    input.source?.let { put("source", canonicalJson.encodeToJsonElement(it)) }
    input.category?.let { put("category", it) }
}.toString()

fun validateText(input: SaveCapture) {
    if (input.version != 1) throw UnsupportedCaptureVersion()
    require(input.category == null || input.category in listOf("task", "event", "fact", "emotion", "idea", "question"))
    val context = input.source?.context
    val values = listOfNotNull(context?.title, context?.url, context?.application, context?.filename)
    require(values.all { it.provenance in listOf("manual", "received") })
    val hasSourceLink = context?.url?.value?.let { Regex("^[A-Za-z][A-Za-z0-9+.-]*:[^\\s]+$").matches(it.trim()) } == true
    require(input.comment.isNotBlank() || input.source?.text?.isNotBlank() == true || hasSourceLink) { "Enter source material or a comment" }
}

@Serializable
data class DeliveryStatus(val version: Int = 1, val captureId: String, val fingerprint: String, val state: String,
    val uncertaintyToken: String? = null, val reason: String? = null)

fun CaptureDescription.command() = SaveCapture(version, comment, id, capturedAt, source, category)

@Serializable
data class SavedSubmission(val requestId: String, val inputFingerprint: String, val captureId: String,
    val capturedAt: String, val localDate: String, val utcOffset: String)

@Serializable
data class AccountSubmission(val inputFingerprint: String)

@Serializable
data class CaptureDescription(
    val version: Int = 1,
    val id: String,
    val comment: String = "",
    val capturedAt: String,
    val localDate: String,
    val utcOffset: String,
    val source: SourceMaterial? = null,
    val category: String? = null,
)

@Serializable
data class QueuedCapture(
    val capture: CaptureDescription,
    val state: String = "waiting",
    val attempts: Long = 0,
    val nextAttemptAt: String,
    val uncertaintyToken: String? = null,
    val reason: String? = null,
    val resolution: ResolveUncertainty? = null,
    val errorCode: String? = null,
)

@Serializable
data class ServiceDiscovery(val version: Int = 1, val port: Int, val token: String)

@Serializable
data class ServiceError(val error: String, val code: String = "request_failed", val cause: String = "service_unavailable")

class CaptureConflict : Exception("Capture already has different immutable content")

class UnsupportedCaptureVersion : IllegalArgumentException("Unsupported capture version; upgrade the application")

@Serializable
data class ResolveUncertainty(val fingerprint: String, val uncertaintyToken: String, val action: String)

class ResolutionConflict : Exception("Uncertainty episode or decision no longer matches")

/** Permanent delivery errors require owner repair and an explicit Retry. */
private val deliveryInterventions = setOf("unsupported_version", "identity_conflict", "invalid_capture", "resolution_conflict", "access_denied", "invalid_response", "backend_configuration")
fun QueuedCapture.requiresDeliveryRepair(): Boolean = (errorCode ?: state) in deliveryInterventions
