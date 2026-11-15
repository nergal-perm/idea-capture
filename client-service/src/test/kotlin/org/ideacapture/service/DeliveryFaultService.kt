package org.ideacapture.service
import java.nio.file.Files
import java.nio.file.Path
fun main() {
    runService(afterCommit = {
        Files.writeString(Path.of(System.getenv("TEST_CONTROL")).resolve("reached"), "local_commit")
        while (true) Thread.sleep(1000)
    })
}
