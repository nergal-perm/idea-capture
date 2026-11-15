package org.ideacapture

import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.execSQL
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Platform fault ports are inert in production; assertions use the public service. */
class SqliteQueue(path: String, private val fingerprint: (SaveComment) -> String,
    private val beforeCommit: () -> Unit = {}, configure: (SQLiteConnection) -> Unit = {}, beforeSchemaCommit: () -> Unit = {},
    private val beforeCleanupCommit: () -> Unit = {}) : LocalQueue {
    private val db: SQLiteConnection = BundledSQLiteDriver().open(path)
    init {
        try {
            db.execSQL("PRAGMA journal_mode=WAL")
            db.execSQL("PRAGMA synchronous=FULL")
            val version = db.prepare("PRAGMA user_version").use { it.step(); it.getLong(0) }
            check(version <= 2) { "Unsupported queue schema; preserve data and upgrade the application" }
            if (version < 2) transaction {
                if (version == 0L) db.execSQL("""CREATE TABLE captures (
                    request_id TEXT PRIMARY KEY NOT NULL, capture_id TEXT UNIQUE NOT NULL,
                    description_json TEXT NOT NULL, state TEXT NOT NULL,
                    attempts INTEGER NOT NULL, next_attempt_at TEXT NOT NULL)""")
                db.execSQL("CREATE TABLE submissions (request_id TEXT PRIMARY KEY NOT NULL, receipt_json TEXT NOT NULL)")
                db.prepare("SELECT request_id, description_json FROM captures").use {
                    while (it.step()) storeReceipt(receipt(it.getText(0), Json.decodeFromString(it.getText(1))))
                }
                db.execSQL("PRAGMA user_version=2")
                beforeSchemaCommit()
            }
            configure(db)
        } catch (failure: Throwable) { db.close(); throw failure }
    }

    private fun <T> transaction(block: () -> T): T {
        try { db.execSQL("BEGIN IMMEDIATE") } catch (failure: Exception) { throw SaveNotCommitted(failure) }
        var commitAttempted = false
        try { val result = block(); commitAttempted = true; db.execSQL("COMMIT"); return result }
        catch (failure: Throwable) {
            // SQLITE_FULL can automatically roll back; a subsequent explicit ROLLBACK
            // then reports no transaction. Only classify confirmed rollback as known.
            val rolledBack = runCatching { db.execSQL("ROLLBACK") }.isSuccess
            if (!commitAttempted || rolledBack) throw SaveNotCommitted(failure)
            throw failure
        }
    }
    private fun receipt(requestId: String, d: CaptureDescription) = SavedSubmission(requestId,
        fingerprint(d.command()), d.id, d.capturedAt, d.localDate, d.utcOffset)
    private fun storeReceipt(r: SavedSubmission) {
        db.prepare("INSERT INTO submissions VALUES (?, ?)").use {
            it.bindText(1, r.requestId); it.bindText(2, Json.encodeToString(r)); it.step()
        }
    }
    override fun commit(requestId: String, description: CaptureDescription): SavedSubmission {
        val result = receipt(requestId, description)
        return transaction {
            db.prepare("INSERT INTO captures VALUES (?, ?, ?, ?, ?, ?)").use {
                it.bindText(1, requestId); it.bindText(2, description.id)
                it.bindText(3, Json.encodeToString(description)); it.bindText(4, "waiting")
                it.bindLong(5, 0); it.bindText(6, description.capturedAt); it.step()
            }
            storeReceipt(result)
            beforeCommit()
            result
        }
    }
    override fun submission(requestId: String): SavedSubmission? {
        db.prepare("SELECT receipt_json FROM submissions WHERE request_id=?").use {
            it.bindText(1, requestId)
            if (it.step()) return Json.decodeFromString(it.getText(0))
        }
        return db.prepare("SELECT description_json FROM captures WHERE request_id=?").use {
            it.bindText(1, requestId)
            if (it.step()) receipt(requestId, Json.decodeFromString(it.getText(0))) else null
        }
    }
    override fun account(requestId: String, fingerprint: String) {
        submission(requestId)?.let { if (it.inputFingerprint != fingerprint) throw CaptureConflict() }
        transaction {
            db.prepare("DELETE FROM submissions WHERE request_id=?").use { it.bindText(1, requestId); it.step() }
        }
    }
    override fun pending(): List<QueuedCapture> =
        db.prepare("SELECT description_json, state, attempts, next_attempt_at FROM captures ORDER BY rowid").use {
            buildList { while (it.step()) add(QueuedCapture(Json.decodeFromString(it.getText(0)), it.getText(1), it.getLong(2), it.getText(3))) }
        }
    override fun confirmed(id: String, fingerprint: String) {
        transaction {
            val match = pending().firstOrNull { it.capture.id == id } ?: return@transaction
            if (this.fingerprint(match.capture.command()) != fingerprint) throw CaptureConflict()
            db.prepare("DELETE FROM submissions WHERE request_id IN (SELECT request_id FROM captures WHERE capture_id=?)").use {
                it.bindText(1, id); it.step()
            }
            db.prepare("DELETE FROM captures WHERE capture_id=?").use { it.bindText(1, id); it.step() }
            beforeCleanupCommit()
        }
    }
    override fun deliveryState(id: String, state: String) {
        db.prepare("UPDATE captures SET state=? WHERE capture_id=?").use { it.bindText(1, state); it.bindText(2, id); it.step() }
    }
    override fun close() = db.close()
}
