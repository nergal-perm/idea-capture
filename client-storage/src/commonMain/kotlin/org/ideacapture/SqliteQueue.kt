package org.ideacapture

import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.execSQL
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** One owner serializes access. SQL and migrations execute on both Android and JVM. */
class SqliteQueue(path: String) : LocalQueue {
    private val db: SQLiteConnection = BundledSQLiteDriver().open(path)
    init {
        try {
            db.execSQL("PRAGMA journal_mode=WAL")
            db.execSQL("PRAGMA synchronous=FULL")
            val version = db.prepare("PRAGMA user_version").use { it.step(); it.getLong(0) }
            check(version <= 1) { "Unsupported queue schema; preserve data and upgrade the application" }
            if (version == 0L) {
                db.execSQL("BEGIN IMMEDIATE")
                try {
                    db.execSQL("""CREATE TABLE captures (
                        request_id TEXT PRIMARY KEY NOT NULL,
                        capture_id TEXT UNIQUE NOT NULL,
                        description_json TEXT NOT NULL,
                        state TEXT NOT NULL,
                        attempts INTEGER NOT NULL,
                        next_attempt_at TEXT NOT NULL
                    )""")
                    db.execSQL("PRAGMA user_version=1")
                    db.execSQL("COMMIT")
                } catch (failure: Throwable) { db.execSQL("ROLLBACK"); throw failure }
            }
        } catch (failure: Throwable) { db.close(); throw failure }
    }

    override fun commit(requestId: String, description: CaptureDescription): QueuedCapture {
        val result = QueuedCapture(description, nextAttemptAt = description.capturedAt)
        db.execSQL("BEGIN IMMEDIATE")
        try {
            db.prepare("INSERT INTO captures VALUES (?, ?, ?, ?, ?, ?)").use {
                it.bindText(1, requestId)
                it.bindText(2, description.id)
                it.bindText(3, Json.encodeToString(description))
                it.bindText(4, result.state)
                it.bindLong(5, result.attempts)
                it.bindText(6, result.nextAttemptAt)
                it.step()
            }
            db.execSQL("COMMIT")
            return result
        } catch (failure: Throwable) { db.execSQL("ROLLBACK"); throw failure }
    }

    override fun submission(requestId: String): QueuedCapture? =
        db.prepare("SELECT description_json, state, attempts, next_attempt_at FROM captures WHERE request_id=?").use {
            it.bindText(1, requestId)
            if (it.step()) QueuedCapture(Json.decodeFromString(it.getText(0)), it.getText(1), it.getLong(2), it.getText(3)) else null
        }

    override fun pending(): List<QueuedCapture> =
        db.prepare("SELECT description_json, state, attempts, next_attempt_at FROM captures ORDER BY rowid").use {
            buildList {
                while (it.step()) add(QueuedCapture(Json.decodeFromString(it.getText(0)), it.getText(1), it.getLong(2), it.getText(3)))
            }
        }

    override fun close() = db.close()
}
