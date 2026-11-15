package org.ideacapture

interface LocalQueue {
    fun commit(requestId: String, description: CaptureDescription): SavedSubmission
    fun submission(requestId: String): SavedSubmission?
    fun account(requestId: String, fingerprint: String)
    fun pending(): List<QueuedCapture>
    fun confirmed(id: String, fingerprint: String)
    fun deliveryState(id: String, state: String)
    fun deliveryStatus(id: String, status: DeliveryStatus)
    fun requestResolution(id: String, decision: ResolveUncertainty)
    fun resolutionApplied(id: String, token: String)
    fun schedule(id: String, attempts: Long, nextAttemptAt: String, state: String? = null, reason: String? = null, errorCode: String? = null)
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

/** Shared status-first scheduling; platform dispatches independent opportunities. */
interface CaptureBackend {
    fun status(id: String): DeliveryStatus?
    fun submit(capture: CaptureDescription): DeliveryStatus
    fun resolve(id: String, decision: ResolveUncertainty): DeliveryStatus
}
class DeliveryStorageError(cause: Exception) : Exception("Delivery storage unavailable", cause)
class DeliveryProtocolError(val code: String) : Exception("Delivery requires protocol intervention")
interface DeliveryClock {
    fun now(): String
    fun after(seconds: Long): String
    fun isDue(at: String): Boolean
}
val deliveryInterventions = setOf("unsupported_version", "identity_conflict", "invalid_capture", "resolution_conflict", "access_denied", "invalid_response", "backend_configuration")

class DeliveryOrchestrator(private val queue: LocalQueue, private val backend: CaptureBackend,
    private val fingerprint: (SaveComment) -> String, private val clock: DeliveryClock,
    private val local: (() -> Unit) -> Unit = { it() }) {
    private fun delay(attempts: Long): Long = (1L shl attempts.coerceIn(0, 9).toInt()).coerceAtMost(300)
    fun due(): List<QueuedCapture> = queue.pending().filter {
        (it.errorCode ?: it.state) !in deliveryInterventions && clock.isDue(it.nextAttemptAt)
    }
    fun deliver(item: QueuedCapture) {
        val capture = item.capture
        val attempts = if (item.attempts == Long.MAX_VALUE) Long.MAX_VALUE else item.attempts + 1
        val retryAt = clock.after(delay(item.attempts))
        fun record(next: String, state: String? = null, reason: String? = null, error: String? = null) {
            local {
                val latest = queue.pending().firstOrNull { it.capture.id == capture.id } ?: return@local
                val expedited = latest.attempts == 0L || (latest.resolution != null && item.resolution == null)
                queue.schedule(capture.id, if(latest.attempts == 0L) 0 else attempts,
                    if(expedited) clock.now() else next, state, reason, error)
            }
        }
        try {
            // Reserve durably before I/O. A crash cannot erase the retry schedule.
            local { queue.schedule(capture.id, attempts, retryAt) }
            var result = backend.status(capture.id)
            var latest: QueuedCapture? = null
            local { latest = queue.pending().firstOrNull { it.capture.id == capture.id } }
            val current = latest ?: return
            if (result == null && (current.uncertaintyToken != null || current.state == "uncertain")) {
                record(clock.after(30), reason = "Backend has no receipt for this uncertain capture. Restore backend records; absence does not authorize publication.")
                return
            }
            if (result == null) result = backend.submit(capture)
            var status = requireNotNull(result)
            fun matches() = status.version == 1 && status.captureId == capture.id && status.fingerprint == fingerprint(capture.command())
            val resolution = current.resolution
            if (matches() && status.state != "delivered" && resolution != null) {
                try {
                    status = backend.resolve(capture.id, resolution)
                    if (matches()) local { queue.resolutionApplied(capture.id, resolution.uncertaintyToken) }
                } catch (failure: DeliveryProtocolError) {
                    if (failure.code == "resolution_conflict") local { queue.resolutionApplied(capture.id, resolution.uncertaintyToken) }
                    else throw failure
                }
            }
            local {
                when {
                    status.version != 1 -> throw DeliveryProtocolError("unsupported_version")
                    !matches() -> throw DeliveryProtocolError("identity_conflict")
                    status.state == "delivered" -> queue.confirmed(capture.id, status.fingerprint)
                    status.state !in setOf("accepted", "publishing", "uncertain") -> throw DeliveryProtocolError("invalid_response")
                    else -> {
                        queue.deliveryStatus(capture.id, status)
                        record(clock.after(if(status.state == "uncertain") 30 else 2))
                    }
                }
            }
        } catch (failure: DeliveryStorageError) { throw failure
        } catch (failure: DeliveryProtocolError) {
            record(retryAt, if(item.state == "uncertain" || item.uncertaintyToken != null) "uncertain" else failure.code,
                when(failure.code) {
                    "backend_configuration" -> "Backend address is invalid. Configure a valid HTTPS origin, restart the client service, then Retry. Local captures are retained."
                    "unsupported_version" -> "Unsupported protocol version. Upgrade the client/backend, then Retry."
                    "identity_conflict" -> "Immutable capture identity conflicts with backend records. Repair the backend/configuration, then Retry."
                    "access_denied" -> "Backend access denied. Repair access configuration, then Retry."
                    else -> "Backend protocol requires intervention (${failure.code}). Repair or upgrade the backend, then Retry."
                }, failure.code)
        } catch (_: Exception) {
            // A storage failure may also prevent recording this failure. The platform
            // overlays a safe volatile diagnostic and retains the last durable state.
            record(retryAt,
                if(item.uncertaintyToken != null || item.state == "uncertain") "uncertain" else "network_unavailable",
                "Delivery could not be checked. The capture is retained; automatic retry continues. Check network, TLS, backend and storage.")
        }
    }
}
