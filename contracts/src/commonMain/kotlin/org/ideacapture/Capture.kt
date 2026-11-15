package org.ideacapture

import kotlinx.serialization.Serializable

@Serializable
data class SaveComment(val version: Int = 1, val comment: String)

@Serializable
data class CaptureDescription(
    val version: Int = 1,
    val id: String,
    val comment: String,
    val capturedAt: String,
    val localDate: String,
    val utcOffset: String,
)

@Serializable
data class QueuedCapture(
    val capture: CaptureDescription,
    val state: String = "waiting",
    val attempts: Long = 0,
    val nextAttemptAt: String,
)

@Serializable
data class ServiceDiscovery(val version: Int = 1, val port: Int, val token: String)

@Serializable
data class ServiceError(val error: String)
