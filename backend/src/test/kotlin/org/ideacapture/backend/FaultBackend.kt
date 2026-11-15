package org.ideacapture.backend

import androidx.sqlite.execSQL
import java.nio.file.Files
import java.nio.file.Path

/** Only this test launcher reads harness positioning configuration. */
fun main() {
    val phase = System.getenv("TEST_PHASE")
    val directory = Path.of(System.getenv("TEST_CONTROL"))
    var connection: androidx.sqlite.SQLiteConnection? = null
    runBackend(checkpoint = { point ->
        if (point == System.getenv("TEST_STORAGE_FAILURE_PHASE")) connection!!.execSQL("PRAGMA query_only=ON")
        if (point == phase && !Files.exists(directory.resolve("reached"))) {
            Files.writeString(directory.resolve("reached"), point)
            while (!Files.exists(directory.resolve("release"))) Thread.sleep(20)
        }
    }, configureStorage = { db -> connection = db; if (System.getenv("TEST_STORAGE_FULL") == "yes") db.execSQL("PRAGMA max_page_count=8") })
}
