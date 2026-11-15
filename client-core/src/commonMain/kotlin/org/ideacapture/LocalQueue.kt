package org.ideacapture

interface LocalQueue {
    fun commit(requestId: String, description: CaptureDescription): SavedSubmission
    fun submission(requestId: String): SavedSubmission?
    fun account(requestId: String, fingerprint: String)
    fun pending(): List<QueuedCapture>
    fun confirmed(id: String, fingerprint: String)
    fun deliveryState(id: String, state: String)
    fun close()
}

class SaveNotCommitted(cause: Throwable) : Exception("Local save was not committed", cause)

/** Executable common intake rules; adapters validate prospective identity/time. */
class LocalCaptures(private val queue: LocalQueue, private val fingerprint: (SaveComment) -> String,
    private val describe: (SaveComment) -> CaptureDescription) {
    fun save(requestId: String, input: SaveComment): SavedSubmission {
        validateText(input)
        val description = describe(input)
        queue.submission(requestId)?.let {
            if (it.inputFingerprint != fingerprint(input)) throw CaptureConflict()
            return it
        }
        return queue.commit(requestId, description)
    }
}

/** Shared delivery decisions; HTTPS, hashing and scheduling are platform ports. */
interface CaptureBackend {
    fun status(id: String): DeliveryStatus?
    fun submit(capture: CaptureDescription): DeliveryStatus
}
class DeliveryProtocolError(val code: String) : Exception("Delivery requires protocol intervention")

class DeliveryOrchestrator(private val queue: LocalQueue, private val backend: CaptureBackend,
    private val fingerprint: (SaveComment) -> String) {
    fun scan() {
        for (item in queue.pending()) {
            val capture = item.capture
            try {
                val result = backend.status(capture.id) ?: backend.submit(capture)
                if (result.version != 1) {
                    queue.deliveryState(capture.id, "unsupported_version")
                } else if (result.captureId != capture.id || result.fingerprint != fingerprint(capture.command())) {
                    queue.deliveryState(capture.id, "identity_conflict")
                } else if (result.state == "delivered") queue.confirmed(capture.id, result.fingerprint)
                else queue.deliveryState(capture.id, result.state)
            } catch (failure: DeliveryProtocolError) {
                queue.deliveryState(capture.id, failure.code)
            } catch (_: Exception) { /* Retain the complete copy; next platform opportunity retries status first. */ }
        }
    }
}
