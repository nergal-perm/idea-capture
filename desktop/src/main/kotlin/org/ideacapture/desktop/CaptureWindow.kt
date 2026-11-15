package org.ideacapture.desktop

import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit
import kotlinx.serialization.json.*
import kotlin.math.min
import kotlin.math.roundToInt

/** Transient changes to this process's main window only; never writes compositor rules. */
internal class CaptureWindow {
    private data class Layout(val address: String, val floating: Boolean, val x: Int, val y: Int, val width: Int, val height: Int)
    private data class WorkArea(val x: Int, val y: Int, val width: Int, val height: Int)
    private var original: Layout? = null
    private val pid = ProcessHandle.current().pid()

    private fun command(vararg arguments: String): String {
        val process = ProcessBuilder("hyprctl", *arguments).redirectError(ProcessBuilder.Redirect.DISCARD).start()
        val output = CompletableFuture.supplyAsync { process.inputStream.bufferedReader().use { it.readText() } }
        try {
            check(process.waitFor(800, TimeUnit.MILLISECONDS) && process.exitValue() == 0)
            return output.get(200, TimeUnit.MILLISECONDS)
        } finally { process.destroyForcibly() }
    }
    private fun window(): JsonObject? = Json.parseToJsonElement(command("clients", "-j")).jsonArray
        .map { it.jsonObject }.singleOrNull { it["pid"]?.jsonPrimitive?.longOrNull == pid && it["title"]?.jsonPrimitive?.content == "Idea Capture" }
    private fun JsonObject.number(name: String) = getValue(name).jsonPrimitive.int
    private fun JsonObject.vector(name: String) = getValue(name).jsonArray.map { it.jsonPrimitive.int }
    private fun layout(window: JsonObject): Layout {
        val address = window.getValue("address").jsonPrimitive.content
        require(Regex("0x[0-9a-fA-F]{1,16}").matches(address))
        val at = window.vector("at"); val size = window.vector("size")
        return Layout(address, window.getValue("floating").jsonPrimitive.boolean, at[0], at[1], size[0], size[1])
    }
    private fun workArea(window: JsonObject): WorkArea {
        val monitor = Json.parseToJsonElement(command("monitors", "-j")).jsonArray.map { it.jsonObject }
            .single { it.number("id") == window.number("monitor") }
        val scale = monitor.getValue("scale").jsonPrimitive.double
        require(scale.isFinite() && scale > 0)
        val rotated = monitor.number("transform") % 2 != 0
        val width = monitor.number(if (rotated) "height" else "width") / scale
        val height = monitor.number(if (rotated) "width" else "height") / scale
        // Hyprland monitor JSON orders reserved edges left, top, right, bottom.
        val reserved = monitor.vector("reserved")
        return WorkArea(monitor.number("x") + reserved[0], monitor.number("y") + reserved[1],
            width.roundToInt() - reserved[0] - reserved[2], height.roundToInt() - reserved[1] - reserved[3])
    }
    private fun dispatch(address: String, action: String) {
        // Revalidate exact PID/address before every native mutation, including after a resize.
        check(window()?.let { layout(it).address == address } == true)
        command("eval", "hl.dispatch(hl.dsp.window.$action)")
    }
    private fun floating(address: String, enabled: Boolean) {
        val current = requireNotNull(window()).let(::layout)
        check(current.address == address)
        if (current.floating != enabled) {
            dispatch(address, "float({action=\"toggle\",window=\"address:$address\"})")
            check(requireNotNull(window()).let(::layout).floating == enabled)
        }
    }
    private fun geometry(address: String, area: WorkArea, width: Int, height: Int, x: Int?, y: Int?) {
        val boundedWidth = min(width, area.width - 32); val boundedHeight = min(height, area.height - 32)
        check(boundedWidth >= 240 && boundedHeight >= 240)
        val left = (x ?: (area.x + (area.width - boundedWidth) / 2)).coerceIn(area.x + 16, area.x + area.width - boundedWidth - 16)
        val top = (y ?: (area.y + (area.height - boundedHeight) / 2)).coerceIn(area.y + 16, area.y + area.height - boundedHeight - 16)
        dispatch(address, "resize({x=$boundedWidth,y=$boundedHeight,relative=false,window=\"address:$address\"})")
        dispatch(address, "move({x=$left,y=$top,relative=false,window=\"address:$address\"})")
    }
    @Synchronized fun update(capture: Boolean): Boolean {
        if (System.getenv("HYPRLAND_INSTANCE_SIGNATURE").isNullOrEmpty()) return true
        return runCatching {
            val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(3)
            var current = window()
            while (current == null && System.nanoTime() < deadline) { Thread.sleep(25); current = window() }
            val mapped = requireNotNull(current)
            val currentLayout = layout(mapped)
            if (capture) {
                if (original == null) original = currentLayout
                floating(currentLayout.address, true)
                geometry(currentLayout.address, workArea(requireNotNull(window())), 640, 720, null, null)
            } else original?.let { previous ->
                check(previous.address == currentLayout.address)
                floating(previous.address, previous.floating)
                if (previous.floating) geometry(previous.address, workArea(requireNotNull(window())), previous.width, previous.height, previous.x, previous.y)
                original = null
            }
        }.isSuccess
    }
}
