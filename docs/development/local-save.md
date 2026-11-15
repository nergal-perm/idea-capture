# Local-save development slice (#15)

## Build decision

Pin Kotlin 2.2.20, Compose 1.9.3 (compiler plugin 2.2.20), Gradle 8.14.3, AGP 8.11.1, build JDK 21, JVM bytecode 17, Android compile SDK 35/min SDK 23, Kotlin serialization 1.9.0, Ktor CIO 3.3.1, coroutines 1.10.2 and AndroidX SQLite bundled 2.6.1. The common contracts/core/storage modules target JVM and Android; desktop service/UI are JVM only. Schema and prepared queries use the common AndroidX SQLite API and BundledSQLiteDriver on both targets, with no JDBC and no generated SQL layer. These conservative versions are selected for the documented Kotlin/Gradle/AGP compatibility intersection rather than independent latest versions.

Primary references: [Kotlin compatibility](https://kotlinlang.org/docs/multiplatform/multiplatform-compatibility-guide.html), [Compose 1.9.3](https://kotlinlang.org/docs/multiplatform/whats-new-compose-190.html), [Compose compiler](https://kotlinlang.org/docs/multiplatform/compose-compiler.html), [AndroidX SQLite KMP API and drivers](https://developer.android.com/kotlin/multiplatform/sqlite), [SQLite release notes](https://developer.android.com/jetpack/androidx/releases/sqlite), [Ktor dependencies](https://ktor.io/docs/server-dependencies.html), [owned-runtime packaging](https://www.jetbrains.com/help/kotlin-multiplatform-dev/compose-native-distribution.html). Build observations below are the compatibility gate for this exact graph.

## Local contract, version 1

The client service alone opens the database. Its state directory defaults to `$XDG_STATE_HOME/idea-capture` (fallback `~/.local/state/idea-capture`); `IDEA_CAPTURE_STATE_DIR` selects isolated storage. A process-held file lock prevents competing owners for the same directory. The service binds only `127.0.0.1`, port 0. After the listener starts, it atomically publishes a discovery JSON file containing port, protocol version and a fresh random bearer token. State directory is mode 0700; discovery is 0600. UI rediscovers on every request; stale discovery is not success. Local access is same-user trust, not protection against other processes running as that user. Reject browser Origin headers; require the token on every route. Never log request bodies/tokens.

`PUT /v1/submissions/{requestId}` accepts `{"version":1,"comment":"literal text"}`. Request IDs are UI-generated UUIDs retained for the pending save. Validate nonblank input without trimming stored text. First successful save assigns the permanent capture UUID and originating OffsetDateTime (including offset and local date) in the service on the originating device. The immutable description and request ID are inserted in one SQLite transaction, with WAL and synchronous FULL. A 200 response follows commit. Repeating the same request and body returns the same capture; changed body returns 409. A new deliberate save uses a fresh request ID even for identical text. `GET /v1/submissions/{requestId}` recovers a committed result or returns 404; the UI retries the same request on communication failure. No ambiguous response becomes a new save. This ticket establishes that protocol; #16 extends fault and ambiguous-response coverage.

`GET /v1/queue` returns waiting captures with immutable description, permanent ID, state, retry count and next-attempt timestamp. This local API permits recovery verification; the queue UI shows only identifying metadata/short labels. There is no edit/delete route, Inbox write or delivery claim. Scheduling/delivery, source input/category controls, comprehensive fault handling, supervised installation and cutover are following tickets. Unknown schema versions fail without deleting or replacing stored captures.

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

## Verification record — 2026-11-15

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

Pending stage gates remain explicit: deterministic commit/response crash positioning and full disk/permissions/discovery recovery (#16), backend publication/receipts (#17–#19), scheduling (#20), richer text/category UI (#21), real source adapters (#22–#23), draft/caller lifecycle (#24), supervised installation/reinstallation (#25), deployed network/write restrictions (#26), owner cutover/practical acceptance (#27) and workflow review (#28). This local-save slice is not completion of stage 1. No physical power-loss, Android-device, actual backend delivery or owner practical acceptance is claimed.
