# Local save and recovery development slices (#15–#16)

## Build decision

Pin Kotlin 2.2.20, Compose 1.9.3 (compiler plugin 2.2.20), Gradle 8.14.3, AGP 8.11.1, build JDK 21, JVM bytecode 17, Android compile SDK 35/min SDK 23, Kotlin serialization 1.9.0, Ktor CIO 3.3.1, coroutines 1.10.2 and AndroidX SQLite bundled 2.6.1. The common contracts/core/storage and shared Compose screen modules target JVM and Android; desktop service/window/OS adapters are JVM only. Schema and prepared queries use the common AndroidX SQLite API and BundledSQLiteDriver on both targets, with no JDBC and no generated SQL layer. These conservative versions are selected for the documented Kotlin/Gradle/AGP compatibility intersection rather than independent latest versions.

Primary references: [Kotlin compatibility](https://kotlinlang.org/docs/multiplatform/multiplatform-compatibility-guide.html), [Compose 1.9.3](https://kotlinlang.org/docs/multiplatform/whats-new-compose-190.html), [Compose compiler](https://kotlinlang.org/docs/multiplatform/compose-compiler.html), [AndroidX SQLite KMP API and drivers](https://developer.android.com/kotlin/multiplatform/sqlite), [SQLite release notes](https://developer.android.com/jetpack/androidx/releases/sqlite), [Ktor dependencies](https://ktor.io/docs/server-dependencies.html), [owned-runtime packaging](https://www.jetbrains.com/help/kotlin-multiplatform-dev/compose-native-distribution.html). Build observations below are the compatibility gate for this exact graph.

## Local contract, version 1

The client service alone opens the database. Its state directory defaults to `$XDG_STATE_HOME/idea-capture` (fallback `~/.local/state/idea-capture`); `IDEA_CAPTURE_STATE_DIR` selects isolated storage. A process-held file lock prevents competing owners for the same directory. The service binds only `127.0.0.1`, port 0. After the listener starts, it atomically publishes a discovery JSON file containing port, protocol version and a fresh random bearer token. State directory is mode 0700; discovery is 0600. UI rediscovers on every request; stale discovery is not success. Local access is same-user trust, not protection against other processes running as that user. Reject browser Origin headers; require the token on every route. Never log request bodies/tokens.

`PUT /v1/submissions/{requestId}` accepts `{"version":1,"comment":"literal text","captureId":"prospective UUID","capturedAt":"2026-11-15T19:20:21+04:00"}`. Request and candidate capture IDs are UI-generated UUIDs retained with the timestamp/body for a pending save. Validate nonblank input without trimming stored text. The service adopts the immutable command in one SQLite transaction with WAL and synchronous FULL; 200 follows COMMIT. PUT and GET return a minimal saved-submission receipt. Repeating the same request/body recovers the original identity/time; changed body conflicts while its receipt or queued capture remains. A deliberate new Save generates fresh identities even for identical text. After acknowledged command accounting and later content cleanup, a delayed identical command still carries the same permanent ID/time for backend deduplication. See the finalized #16 protocol below.

`GET /v1/queue` returns waiting captures with immutable description, permanent ID, state, retry count and next-attempt timestamp. This local API permits recovery verification; the queue UI shows only identifying metadata/short labels. There is no edit/delete route, Inbox write or delivery claim. Text delivery and rich source/comment/category controls are now implemented in separate slices; supervised installation and cutover remain following tickets. See [the current capture form](capture-form.md). Unknown schema versions fail without deleting or replacing stored captures.

## Recovery protocol refinement (#16, finalized before implementation)

The UI creates one immutable prospective command at explicit Save: request UUID, candidate capture UUID, originating OffsetDateTime and exact comment. The service validates and adopts that identity/time at first durable commit. They remain prospective until committed; retry never generates replacements. Timestamp parsing preserves the original offset and local date. This refines #15's engineering choice of generating identity/time inside the service, without changing immutable capture semantics. It makes even delayed PUTs after delivery cleanup identify the same capture to the backend's permanent delivery receipt.

PUT/GET return a minimal `SavedSubmission` containing request UUID, input fingerprint, capture UUID, timestamp/local date/offset. The fingerprint is SHA-256 over deterministic JSON encoding of the complete versioned command (fixed property order, defaults included, no text normalization). Full comment content is only returned by the separate queue interface. Initial commit atomically writes content plus unresolved command receipt. Matching replay returns original identity/time, changed command conflicts. A 404 permits replay of the identical prospective command; after content cleanup this may re-own the same capture for backend receipt reconciliation, never a new capture identity/time.

After accounting for a successful result in memory, the UI clears its draft/submission and sends `POST /v1/submissions/{requestId}/accounted` with the input fingerprint. ACK is idempotent and removes only unresolved command bookkeeping, never queue content. Failure is housekeeping failure, never Retry save. Unaccounted minimal receipts have no independent expiry while the capture is queued; they contain no source/comment or delivered history. Confirmed-delivery cleanup must remove both the capture row and its submissions row regardless of ACK, including after UI death. No local capture history or permanent submission tombstone remains. A delayed identical PUT still carries the original permanent identity/time; #17 must reconcile its backend receipt before publishing. Ordinary intentional saves always create fresh prospective identities, including identical text.

Known transaction failures return `save_not_committed` when COMMIT was never attempted or rollback succeeded. A failed COMMIT without confirmed rollback remains unknown, including actual filesystem ENOSPC. Discovery/access failures before the first PUT and known noncommit failures leave editable input. Unknown transport/response outcomes preserve the immutable pending command and lock editing until recovery. A failed recovery GET never erases an earlier ambiguous command. Schema 2 transactionally migrates real schema 1 captures and preserves their identities/time. Unknown future schemas/corruption fail closed without resetting files. Actual backend reconciliation and content cleanup remain #17; #16 tests their local prerequisite using a storage-cleanup harness port. Positioned fault controls belong solely to the process test harness and injected platform ports, never product API switches. Process-kill tests make no physical power-loss claim.

## Reproduce

Build prerequisites are a JDK 21 and an Android SDK with platform 35/build-tools 35.0.0; export `JAVA_HOME` and `ANDROID_HOME` to those external installations. A Gradle wrapper pins 8.14.3 and verifies its distribution SHA-256. Dependency lockfiles pin the configurations used by this Android/desktop build. Do not put SDK/JDK installations or machine-specific `local.properties` in Git.

```sh
./gradlew :client-storage:assembleDebug :client-service:installDist :desktop:createDistributable
python scripts/check-local-save.py
JAVA_HOME=/no-system-java python scripts/check-local-save.py desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture
```

The second test command runs the packaged application as a service with its bundled runtime. The script creates temporary state, authenticates through discovery, exercises only public HTTP operations and restarts actual service processes. It never queries SQLite directly. The initial save/restart tracer failed before implementation (missing launcher), then passed; the blank-input slice failed with an accepted blank comment, then passed after common validation; submission replay failed with a service error, then passed after common immutable-replay rules. The same boundary supplies regression coverage for distinct identical saves, version rejection and a competing process.

For an interactive development run, choose a fresh external state directory and use that same `IDEA_CAPTURE_STATE_DIR` in the service and UI terminals. Start the service first; the UI does not silently create or own the queue. Supervision/installation belongs to #25.

```sh
export IDEA_CAPTURE_STATE_DIR="$(mktemp -d)"
desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture --service
# In another terminal with the SAME state-directory setting:
desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture --capture
# Normal entry opens the separate queue:
desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture
```

Save a synthetic comment, observe local-save feedback/window closure, close/reopen the UI, restart the service with the same directory and reopen the queue. The capture remains Waiting with the original identity. Exiting the UI leaves the independently started service alive. Stop the development service with Ctrl+C; retain its state directory if its captures matter. The app image is replaceable; state is external. No Inbox path is configured or written by this slice.

## Initial #15 verification record — 2026-11-15

Implementation source commit `bf9c2a4` (this evidence-only follow-up does not change executable code); artifact version 0.1.0. The final application image contains 396 files. Its sorted manifest (one line per regular file: SHA-256, two spaces, relative POSIX path, final newline) has SHA-256 `b43054c6ce55aed383d5be72d812bf302fb4b480afbdb7178b0bd668a811cc10`; the desktop JAR SHA-256 is `cfa76ecd45b2b2f402c3ebd944ef66a2c88d838ae4c8cb06918e2393268c6334`. Native inspection of the running service's process mappings confirmed its JVM loaded from the application image's `lib/runtime/lib/server/libjvm.so`.

Linux x86_64/Arch, Omarchy/Hyprland Wayland with desktop Compose running through XWayland. Build/runtime JDK: Temurin 21.0.13+9. The downloaded JDK archive SHA-256 was `d7f5d5cf865a2902b70ff549b97586a7d3f234e016f041ab447ea740c7d66d1c`. Android SDK platform 35, build-tools 35.0.0; shared libraries target bytecode 17/min API 23. The production modules are `contracts`, `client-core`, `client-storage`, `client-service` and `desktop`.

| Criterion | Preconditions and repeatable steps | Observed result |
| --- | --- | --- |
| A18 Android | Build the actual `:client-storage:compileDebugKotlinAndroid` dependency graph before stabilizing the interfaces; then `:client-storage:assembleDebug`. | Passed: contracts, executable common validation/replay core, shared schema/queries and Android SQLite bundled driver compiled. Lockfile selects `sqlite-bundled-android:2.6.1`, separately from JVM runtime. This is not an Android app/device acceptance. |
| A18 desktop | Build `:desktop:createDistributable`; run the packaged binary with `JAVA_HOME=/no-system-java`. | Passed: actual Compose graph and jlink/jpackage application image with owned Java runtime; the same binary starts headless service with `--service`. |
| A02, A04, A05 | Run `scripts/check-local-save.py` against production service or packaged launcher with isolated storage. | Passed: blank/unsupported version rejected without queue changes, durable Save/query/restart, literal Russian/English/emoji, internal line breaks and edge whitespace; original offset `+14:00` and local date retained. |
| A05, A06 initial contract | Replay the same request/body, retry with changed body, then save the same text with a new request ID. | Passed: replay returns original description/ID/time, changed body returns 409 without overwrite, two deliberate saves produce distinct IDs. Positioned response-loss/crash tests belong to #16. |
| A09 initial ownership | Start a second real service process with the same state directory; omit auth and supply a browser Origin. | Passed: competitor exits without replacing discovery; private state/discovery permissions are 0700/0600; missing token and browser request rejected. Full access/failure recovery campaign belongs to #16. |
| A04, A09 native UI | Launch packaged service and actual `--capture`, enter synthetic multiline text using native key events, click Save, query locally, restart service and reopen packaged queue. | Passed: exact typed `compose local save` plus `second line` separated by a newline committed; form closed, independent service remained alive, queue after restart displayed the same permanent ID and Waiting state. The final artifact was also exercised with native Cyrillic text in the active Russian keyboard layout, including leading/trailing spaces and an internal newline; the visible form and public saved description matched exactly. After public durable ownership was visible, the actual form displayed Saved on this device and closed. The [acknowledgment screenshot](evidence/local-save-acknowledgment.png) records that final native observation; the [reopened queue screenshot](evidence/local-save-reopened-queue.png) records the preceding native save/restart check. A `wtype` virtual-keymap attempt was unreliable under Java/XWayland and was cleared before saving; Java Robot physical key events were interpreted using the current keyboard layout, which the harness then accounted for. Unicode transport/storage is independently covered at the public loopback boundary. |

The initial native check used only the application's own synthetic window rectangles for observation. A crowded tiling workspace shrank the form too far; the final build sets a 480×360 minimum-size hint. The test window was floated/resized without changing any persistent window-manager configuration. Private application windows, clipboard data, the existing plugin and real Inbox were untouched.

Pending stage gates remain explicit: backend publication/receipts (#17–#19), scheduling (#20), richer text/category UI (#21), real source adapters (#22–#23), draft/caller lifecycle (#24), supervised installation/reinstallation (#25), deployed network/write restrictions (#26), owner cutover/practical acceptance (#27) and workflow review (#28). This local-save slice is not completion of stage 1. No physical power-loss, Android-device, actual backend delivery or owner practical acceptance is claimed.


## Recovery verification record — #16

The finalized command protocol adopts a prospective device UUID/time only at durable commit. This preserves service-only queue ownership and avoids retaining permanent local delivery history. A delayed PUT after confirmed cleanup can only re-own the same capture; #17 must reconcile the backend receipt before publishing and remove **both** `captures` and `submissions` records at confirmed cleanup. The cleanup fixture removes both tables' rows; no actual backend or Inbox is exercised here. An older running #15 UI does not understand the revised development command/result shape; use matching service/UI artifacts and preserve unsaved input before replacing them. Installed upgrade coordination remains #25.

Repeatable commands, after the normal Android/desktop build:

```sh
./gradlew :client-service:faultHarnessClasspath :client-service:installDist
python scripts/check-local-recovery.py --previous-launcher "$PREVIOUS_LAUNCHER"
python scripts/check-native-save-recovery.py
```

`PREVIOUS_LAUNCHER` selects the actual previous schema-1 application image, not a hand-written SQL approximation. The recovery test creates data with that executable, kills the new process before migration COMMIT, then verifies exact content/identity/time through public HTTP after migration and a further restart. It also kills schema initialization before COMMIT and verifies future-schema refusal without capture loss after restoring only the synthetic version fixture.

The production-process campaign passed actual SIGKILL before save COMMIT, after COMMIT before response, and after a received acknowledgment; simultaneous fresh process starts; sixteen concurrent identical PUTs; changed text/identity/time conflicts; complete local cleanup followed by late matching replay; repeated/mismatched accounting acknowledgments; actual readonly database failures; real SQLite FULL; and repair/retry preserving earlier acknowledged captures. All assertions observe public authenticated HTTP or process lifetime. SQL is used only by explicitly isolated fault/cleanup/version fixtures, never as an observation seam.

Actual filesystem exhaustion is separately reproducible with bubblewrap and an empty temporary mountpoint. The script refuses filesystems over 16 MiB and fills only the private 8 MiB tmpfs; the host mountpoint remains empty.

```sh
STATE="$(mktemp -d)"
bwrap --unshare-user --unshare-pid --die-with-parent --new-session --ro-bind / / --dev /dev --proc /proc --bind /tmp /tmp --size 8388608 --tmpfs "$STATE" -- python scripts/check-local-enospc.py "$STATE"
rmdir "$STATE"
```

Observed raw filesystem errno 28 and SQLite FULL at COMMIT, with failed explicit rollback. The service conservatively reported unknown outcome with `cause: storage_full` and a free-space/retry instruction, retained the immutable command, and recovered after space repair. A different SQLite FULL before COMMIT and actual readonly storage returned known noncommit with separately classified storage cause. Sanitized causes are `storage_full`, `storage_access`, `storage_io` or `service_unavailable`; certainty remains the independent response code. No raw SQLite exception, path, captured content or credential enters the error response.

The native script uses actual Compose windows, physical Java Robot keys and real services with synthetic temporary state. Readonly Save visibly retained the input and allowed an explicit author edit; repair saved that exact edit. Missing discovery and denied local access likewise left editable input. An actual postcommit service kill retained and locked the original command; an attempted edit and another discovery outage could not replace its identity/body. Retry after restart recovered precisely one capture. A blocked/lost accounting-ACK response did not keep the accepted form open or revive the draft. Closing/reopening the separate queue left the independently running service and original capture ID/time intact. Keyboard/clipboard/configuration outside the own windows were untouched. Run with an unlocked session and idle keyboard; physical ASCII keys assume the observed keyboard layout. Screenshots are cropped to synthetic windows.

The native regression first exposed an overstrong harness assumption that the UI process must exit before a blocked ACK fails: the accepted window had already closed, while a bounded HTTP housekeeping request was still alive. The final test asserts native window closure before killing the ACK handler and then observes process exit. This is distinct from the earlier synchronous ACK path, which was changed so housekeeping cannot delay form feedback.

These checks establish ordinary process-crash recovery, not physical power-loss durability. Android common/storage compilation passed again; no Android client/device, actual delivery, real Inbox, installation/cutover or owner practical acceptance is claimed.


Native evidence: [specific permission failure](evidence/local-recovery-permission.png), [explicit edit after failure](evidence/local-recovery-editable.png), [ambiguous response retained](evidence/local-recovery-ambiguous.png), and [reopened queue](evidence/local-recovery-queue.png). The script records only own-window geometry/click coordinates and active PIDs when an external `IDEA_CAPTURE_NATIVE_EVIDENCE` directory is selected, and refuses keyboard injection unless its own window is focused. One targeted run intermittently did not submit its repair click; it was not treated as evidence of storage failure or repaired with a product change. The harness now uses repeated ordinary Save clicks and asserts public durable intake before expecting process exit. Button coordinates are derived from current own-window geometry; inspect the crop/hit-target record if a changed layout stops a future native run.
