package org.ideacapture.desktop

import java.nio.file.Path
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.ideacapture.SourceMaterial

internal const val UI_READY = "IdeaCapture UI accepted"

/** The public launcher retains input only until a bounded in-memory acceptance handshake. */
internal fun launchUiOwner(args: Array<String>, source: SourceMaterial) {
    val packaged = System.getProperty("jpackage.app-path")
    val executable = if (packaged != null) listOf(packaged)
        else listOf(Path.of(System.getProperty("java.home"), "bin", "java").toString(), "-cp", System.getProperty("java.class.path"), "org.ideacapture.desktop.MainKt")
    val builder = ProcessBuilder(executable + args + "--ui-owner")
    // jpackage's private recursion marker would otherwise treat app args as raw JVM options.
    builder.environment().remove("_JPACKAGE_LAUNCHER")
    val child = builder.start()
    // Never inherit the caller's pipes into the long-lived owner: communicate() would
    // otherwise wait for EOF and retain a source adapter's payload until UI shutdown.
    Thread({ runCatching { child.errorStream.use { it.copyTo(System.err) } } }, "capture-ui-startup-errors").apply { isDaemon = true; start() }
    val executor = Executors.newSingleThreadExecutor { work -> Thread(work, "capture-ui-launch").apply { isDaemon = true } }
    try {
        executor.submit<Boolean> {
            child.outputStream.bufferedWriter(Charsets.UTF_8).use { input ->
                if ("--source-stdin" in args) input.write(Json.encodeToString(source))
            }
            child.inputStream.bufferedReader().useLines { lines -> lines.any { it == UI_READY } }
        }.get(30, TimeUnit.SECONDS).also { check(it) }
    } catch (_: Exception) {
        System.err.println("Cannot confirm UI launch. Inspect or restart the existing UI before retrying; no local Save was confirmed.")
        kotlin.system.exitProcess(2)
    } finally { child.errorStream.close(); executor.shutdownNow() }
}
