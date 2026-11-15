package org.ideacapture.service
import java.nio.file.Files
import java.nio.file.Path
fun main() {
    fun checkpoint() {
        Files.writeString(Path.of(System.getenv("TEST_CONTROL")).resolve("reached"), "local_commit")
        while (true) Thread.sleep(1000)
    }
    runService(afterCommit = { if (System.getenv("TEST_PHASE") != "cleanup") checkpoint() },
        beforeCleanupCommit = { if (System.getenv("TEST_PHASE") == "cleanup") checkpoint() })
}
