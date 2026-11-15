package org.ideacapture.service
import androidx.sqlite.execSQL
import java.nio.file.Files
import java.nio.file.Path
fun main() {
    fun checkpoint() {
        Files.writeString(Path.of(System.getenv("TEST_CONTROL")).resolve("reached"), "local_commit")
        while (true) Thread.sleep(1000)
    }
    runService(configureStorage = { if (System.getenv("TEST_STORAGE_READONLY") == "yes") it.execSQL("PRAGMA query_only=ON") }, afterCommit = { if (System.getenv("TEST_PHASE") !in listOf("cleanup", "resolution_before_commit", "resolution_committed")) checkpoint() },
        beforeCleanupCommit = { if (System.getenv("TEST_PHASE") == "cleanup") checkpoint() },
        beforeResolutionCommit = { if (System.getenv("TEST_PHASE") == "resolution_before_commit") checkpoint() },
        afterResolutionCommit = { if (System.getenv("TEST_PHASE") == "resolution_committed") checkpoint() })
}
