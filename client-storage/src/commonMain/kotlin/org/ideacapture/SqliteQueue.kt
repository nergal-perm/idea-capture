package org.ideacapture

import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.execSQL
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Platform fault ports are inert in production; assertions use the public service. */
class SqliteQueue(path: String, private val fingerprint: (SaveComment) -> String,
    private val beforeCommit: () -> Unit = {}, configure: (SQLiteConnection) -> Unit = {}, beforeSchemaCommit: () -> Unit = {},
    private val beforeCleanupCommit: () -> Unit = {}, private val beforeResolutionCommit: () -> Unit = {}) : LocalQueue {
    private val db: SQLiteConnection = BundledSQLiteDriver().open(path)
    init {
        try {
            db.execSQL("PRAGMA journal_mode=WAL")
            db.execSQL("PRAGMA synchronous=FULL")
            val version = db.prepare("PRAGMA user_version").use { it.step(); it.getLong(0) }
            check(version <= 4) { "Unsupported queue schema; preserve data and upgrade the application" }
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
            if (version < 3) transaction {
                db.execSQL("ALTER TABLE captures ADD COLUMN uncertainty_token TEXT")
                db.execSQL("ALTER TABLE captures ADD COLUMN reason TEXT")
                db.execSQL("ALTER TABLE captures ADD COLUMN resolution_json TEXT")
                db.execSQL("PRAGMA user_version=3")
            }
            if (version < 4) transaction {
                db.execSQL("ALTER TABLE captures ADD COLUMN error_code TEXT")
                db.execSQL("PRAGMA user_version=4")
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
            db.prepare("INSERT INTO captures(request_id,capture_id,description_json,state,attempts,next_attempt_at) VALUES (?, ?, ?, ?, ?, ?)").use {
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
        db.prepare("SELECT description_json, state, attempts, next_attempt_at, uncertainty_token, reason, resolution_json, error_code FROM captures ORDER BY rowid").use {
            buildList { while (it.step()) add(QueuedCapture(Json.decodeFromString(it.getText(0)), it.getText(1), it.getLong(2), it.getText(3), if(it.isNull(4)) null else it.getText(4), if(it.isNull(5)) null else it.getText(5), if(it.isNull(6)) null else Json.decodeFromString(it.getText(6)), if(it.isNull(7)) null else it.getText(7))) }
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
    override fun deliveryStatus(id: String, status: DeliveryStatus) {
        db.prepare("UPDATE captures SET state=?,uncertainty_token=?,reason=? WHERE capture_id=?").use {
            it.bindText(1,status.state)
            status.uncertaintyToken?.let { token -> it.bindText(2,token) } ?: it.bindNull(2)
            status.reason?.let { reason -> it.bindText(3,reason) } ?: it.bindNull(3)
            it.bindText(4,id); it.step()
        }
    }
    override fun requestResolution(id: String, decision: ResolveUncertainty) {
        require(decision.action in listOf("confirm_prior_delivery", "authorize_new_attempt"))
        val item = pending().firstOrNull { it.capture.id == id } ?: throw ResolutionConflict()
        if (fingerprint(item.capture.command()) != decision.fingerprint) throw CaptureConflict()
        if (item.resolution != null) {
            if (item.resolution != decision) throw ResolutionConflict()
            return
        }
        if (item.state != "uncertain" || item.uncertaintyToken != decision.uncertaintyToken) throw ResolutionConflict()
        transaction {
            db.prepare("UPDATE captures SET resolution_json=? WHERE capture_id=?").use {
                it.bindText(1,Json.encodeToString(decision)); it.bindText(2,id); it.step()
            }
            beforeResolutionCommit()
        }
    }
    override fun resolutionApplied(id: String, token: String) {
        val item = pending().firstOrNull { it.capture.id == id } ?: return
        if(item.resolution?.uncertaintyToken == token) db.prepare("UPDATE captures SET resolution_json=NULL WHERE capture_id=?").use { it.bindText(1,id); it.step() }
    }
    override fun schedule(id: String, attempts: Long, nextAttemptAt: String, state: String?, reason: String?, errorCode: String?) {
        db.prepare("UPDATE captures SET attempts=?,next_attempt_at=?,state=COALESCE(?,state),reason=COALESCE(?,reason),error_code=? WHERE capture_id=?").use {
            it.bindLong(1, attempts); it.bindText(2,nextAttemptAt)
            state?.let { value -> it.bindText(3,value) } ?: it.bindNull(3)
            reason?.let { value -> it.bindText(4,value) } ?: it.bindNull(4)
            errorCode?.let { value -> it.bindText(5,value) } ?: it.bindNull(5)
            it.bindText(6,id); it.step()
        }
    }
    override fun close() = db.close()
}
