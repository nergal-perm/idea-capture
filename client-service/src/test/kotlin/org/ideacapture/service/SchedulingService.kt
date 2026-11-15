package org.ideacapture.service
import org.ideacapture.DeliveryClock
import java.nio.file.Files
import java.nio.file.Path
import java.time.Instant
/** File clock is available only in the isolated test launcher. */
fun main() {
    val path = Path.of(System.getenv("TEST_CLOCK_FILE"))
    fun instant() = Instant.parse(Files.readString(path).trim())
    runService(clock = object : DeliveryClock {
        override fun now() = instant().toString()
        override fun after(seconds: Long) = instant().plusSeconds(seconds).toString()
        override fun isDue(at: String) = !Instant.parse(at).isAfter(instant())
    })
}
