package org.ideacapture.service

import androidx.sqlite.execSQL
import java.nio.file.Files
import java.nio.file.Path

/** External harness kills the real process after observing a checkpoint. */
fun main(args: Array<String>) {
    val phase = args[0]
    val marker = Path.of(args[1])
    fun checkpoint() {
        Files.writeString(marker, "reached")
        while (true) Thread.sleep(1000)
    }
    runService(
        beforeCommit = { if (phase == "beforecommit") checkpoint() },
        afterCommit = { if (phase == "aftercommit") checkpoint() },
        configureStorage = { db ->
            if (phase == "full") db.execSQL("PRAGMA max_page_count=8")
            // Fixture representing future confirmed-delivery cleanup, never an API.
            if (phase == "cleanup") {
                db.execSQL("BEGIN IMMEDIATE")
                db.execSQL("DELETE FROM captures")
                db.execSQL("DELETE FROM submissions")
                db.execSQL("COMMIT")
            }
        }, beforeSchemaCommit = { if (phase == "schema") checkpoint() },
        observeFailure = { if (phase == "trace") it.printStackTrace() },
        afterAccount = { if (phase == "afteraccount") checkpoint() })
}
