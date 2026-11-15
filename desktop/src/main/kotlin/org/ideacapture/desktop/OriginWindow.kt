package org.ideacapture.desktop

import kotlinx.serialization.json.*

/** UI-only return address. Never included in the immutable capture or source context. */
internal class OriginWindow(private val address: String, private val pid: Int) {
    init { require(Regex("0x[0-9a-fA-F]{1,16}").matches(address) && pid > 0) }
    fun restore() {
        runCatching {
            val query = ProcessBuilder("hyprctl", "clients", "-j").redirectError(ProcessBuilder.Redirect.DISCARD).start()
            val windows = Json.parseToJsonElement(query.inputStream.bufferedReader().readText()).jsonArray
            if (query.waitFor() != 0) return
            val exists = windows.any { it.jsonObject["address"]?.jsonPrimitive?.content == address && it.jsonObject["pid"]?.jsonPrimitive?.intOrNull == pid }
            if (exists) ProcessBuilder("hyprctl", "eval", "hl.dispatch(hl.dsp.focus({window = \"address:$address\"}))")
                .redirectOutput(ProcessBuilder.Redirect.DISCARD).redirectError(ProcessBuilder.Redirect.DISCARD).start().waitFor()
        }
    }
}
