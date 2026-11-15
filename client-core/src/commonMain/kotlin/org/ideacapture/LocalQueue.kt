package org.ideacapture

interface LocalQueue {
    fun commit(requestId: String, description: CaptureDescription): SavedSubmission
    fun submission(requestId: String): SavedSubmission?
    fun account(requestId: String, fingerprint: String)
    fun pending(): List<QueuedCapture>
    fun close()
}

class CaptureConflict : Exception("Submission already has different immutable content")
class SaveNotCommitted(cause: Throwable) : Exception("Local save was not committed", cause)

/** Executable common intake rules; adapters validate prospective identity/time. */
class LocalCaptures(private val queue: LocalQueue, private val fingerprint: (SaveComment) -> String,
    private val describe: (SaveComment) -> CaptureDescription) {
    fun save(requestId: String, input: SaveComment): SavedSubmission {
        require(input.version == 1) { "Unsupported capture version" }
        require(input.comment.isNotBlank()) { "Enter a nonempty comment" }
        val description = describe(input)
        queue.submission(requestId)?.let {
            if (it.inputFingerprint != fingerprint(input)) throw CaptureConflict()
            return it
        }
        return queue.commit(requestId, description)
    }
}
