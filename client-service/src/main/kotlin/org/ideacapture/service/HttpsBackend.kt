package org.ideacapture.service

import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.*

/** Default TLS chain/hostname verification; no redirect or plaintext fallback. */
class HttpsBackend(baseUrl: String) : CaptureBackend {
    private val base = URI(baseUrl.trimEnd('/')).also {
        require(it.scheme == "https" && it.host != null && it.userInfo == null && it.query == null && it.fragment == null && it.path.isEmpty())
    }
    private val http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).followRedirects(HttpClient.Redirect.NEVER).build()
    private fun request(id: String, body: String?, resolution: Boolean = false): HttpResponse<String> {
        val builder = HttpRequest.newBuilder(URI("$base/v1/captures/$id")).timeout(Duration.ofSeconds(5))
            .header("Content-Type", "application/json")
        if (body == null) builder.GET() else if (resolution) builder.POST(HttpRequest.BodyPublishers.ofString(body)) else builder.PUT(HttpRequest.BodyPublishers.ofString(body))
        return http.send(builder.build(), HttpResponse.BodyHandlers.ofString())
    }
    private fun checkResponse(response: HttpResponse<String>, accepted: List<Int>) {
        if (response.statusCode() in accepted) return
        if (response.statusCode() in listOf(400, 409)) {
            val code = runCatching { Json.decodeFromString<ServiceError>(response.body()).code }.getOrNull()
            throw DeliveryProtocolError(if (code in listOf("unsupported_version", "identity_conflict", "invalid_capture", "resolution_conflict")) code!! else "invalid_capture")
        }
        check(false) { "Backend request unavailable" }
    }
    override fun resolve(id: String, decision: ResolveUncertainty): DeliveryStatus {
        val response = request("$id/resolution", Json.encodeToString(decision), true)
        checkResponse(response, listOf(200))
        return Json.decodeFromString(response.body())
    }
    override fun status(id: String): DeliveryStatus? {
        val response = request(id, null)
        if (response.statusCode() == 404) return null
        checkResponse(response, listOf(200))
        return Json.decodeFromString(response.body())
    }
    override fun submit(capture: CaptureDescription): DeliveryStatus {
        val response = request(capture.id, Json.encodeToString(capture))
        checkResponse(response, listOf(200, 202))
        return Json.decodeFromString(response.body())
    }
}
