package org.ideacapture

interface LocalQueue {
    fun commit(requestId: String, description: CaptureDescription): QueuedCapture
    fun submission(requestId: String): QueuedCapture?
    fun pending(): List<QueuedCapture>
    fun close()
}

class CaptureConflict : Exception("Submission already has different immutable content")

/** Executable common intake rules; platform adapters supply identity and device time. */
class LocalCaptures(private val queue: LocalQueue, private val describe: (SaveComment) -> CaptureDescription) {
    fun save(requestId: String, input: SaveComment): QueuedCapture {
        require(input.version == 1) { "Unsupported capture version" }
        require(input.comment.isNotBlank()) { "Enter a nonempty comment" }
        queue.submission(requestId)?.let {
            if (it.capture.comment != input.comment || it.capture.version != input.version) throw CaptureConflict()
            return it
        }
        return queue.commit(requestId, describe(input))
    }
}
