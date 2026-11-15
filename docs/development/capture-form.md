# Text capture form

The shared `shared-ui` common source set supplies production Compose `CaptureForm` and `QueueScreen` for JVM and Android. These screens receive the existing `SourceMaterial`, `SourceContext`, `ContextValue` and queue contracts plus UI events; they contain no filesystem, daemon, HTTP, JVM time or OS integration. The desktop adapter owns in-memory form state, discovery, immutable local-save command/recovery, timestamp/identity, acknowledgment and window return. Android compilation establishes compatibility of the actual expanded UI graph, not an Android application or device acceptance.

The form keeps source material and original comment separate, permits source-only, comment-only, combined or valid-link-only capture and calls the existing shared text validation. Title/application/filename alone do not create a capture. Text is never trimmed or rewritten. Title, link, application and filename retain received/manual provenance; editing a context value marks the value manual. Missing title/link remain visible and optionally completable. No title is derived from application or filename. No category or one of task/event/fact/emotion/idea/question applies to the entire capture. Input and category remain editable before save or after a proven noncommit; the entire form locks during saving and while a lost response remains ambiguous. Retry uses the complete original command including source/context/category, identity and originating offset time.

One Save acknowledges local durability with Saved on this device and closes the entry form, or returns to the queue when opened there. Backend delivery remains independent. The queue shows capture time, composition, category, state and a short label of at most 80 characters. It does not expose a full-content view, edit, cancellation or delivered history. Comprehensive draft dismissal/resume/collision and single UI ownership are the separate draft-lifecycle slice; retry scheduling and final delivery intervention presentation remain separate work.

## Source adapter launch boundary

Launch the bundled executable with `--capture` for direct input. For received context, use `--source-stdin` and write one UTF-8 JSON `SourceMaterial` to standard input, closing the stream after the object. The command implies capture entry and does not write unsaved source data to disk. Never place captured text in command arguments. For example, an adapter can pipe this synthetic payload without making a temporary draft:

```json
{"text":"  Exact selected passage\n  ","context":{"title":{"value":"Actual source title","provenance":"received"},"url":{"value":"https://example.invalid/source","provenance":"received"},"application":{"value":"Synthetic reader","provenance":"received"},"filename":{"value":"Original.pdf","provenance":"received"}}}
```

Optional `--return-window 0xHEX --return-pid PID` identifies the originating Hyprland window separately from capture content. The desktop adapter accepts a bounded hexadecimal address and positive process ID and rechecks that both still match the same extant window before returning focus. Invalid source JSON or return arguments emit a content-free diagnostic and save nothing. The origin address/PID is never part of the backend capture. Queue New capture returns to that queue. Chromium/Zotero intake must establish exact passage/context independently; this launch boundary does not claim native adapters are complete.

## Repeatable checks

With the external JDK 21 and Android SDK configuration described in [local saving](local-save.md):

```sh
./gradlew :shared-ui:assembleDebug :client-storage:assembleDebug :client-service:installDist :client-service:faultHarnessClasspath :backend:installDist :desktop:formHarnessClasspath :desktop:createDistributable --offline
python scripts/check-capture-form.py
python scripts/check-form-recovery.py
IDEA_CAPTURE_NATIVE_EVIDENCE=/tmp/idea-capture-native-evidence python scripts/check-native-capture-form.py
```

The first campaign drives production Compose semantics with the real desktop save adapter, local HTTP/SQLite, independently running service, verified HTTPS and real backend publication to an isolated Inbox. It covers eleven actual form saves: source-only/comment-only, manual link-only completion with absent title/link, received context with a separate comment, every category and omission. It compares literal Unicode/newlines/edge whitespace, complete context/provenance, one submission per Save, offline service restart, origin offset −11 versus backend +14, occupied-note collisions and silent cleanup. When repairing owner storage access, stop the service and restore owner read/write access to every existing owned SQLite database, WAL and SHM file before restarting; never delete sidecars as a repair, because they can contain accepted data. A readonly database open may create readonly sidecars even when only the main file was deliberately made readonly.

The recovery campaign drives the same real form across readonly SQLite and actual postcommit service death; it verifies every editable field/category after known failure and complete immutable recovery after response loss. Fault controls live only in test fixtures.

The native campaign requires an unlocked Omarchy session and an idle keyboard. It creates only owned synthetic source/form windows, passes source via stdin and uses physical Java Robot input for a manual title. It refuses input under a lock or without its exact UI PID focused, records actual geometry/scale/hits and verifies one exact queued capture and return to the still-matching source window/PID. Inspect its own-window `initial-form.png` before writing `verified-hits.json` in the evidence directory with measured logical-relative title/Save coordinates; coordinates vary with the compositor layout. No clipboard or persistent desktop configuration is used. This representative packaged-window check complements production semantics; it does not replace actual Chromium/Zotero adapter checks, deployed Tailscale/write-boundary checks, installation, owner practical acceptance or physical power-loss testing.

## Verification record — #21

Initial implementation commit `3e37e2f`, integrated with receipt/cleanup work at `77c94ef`; artifact version 0.1.0 on Linux x86_64, Omarchy/Hyprland and Compose through XWayland. The final offline build passed 99 tasks, including the actual shared Compose Android AAR and contracts/core/storage graph, production desktop graph, test harness and bundled runtime. The final eleven-save form-to-Inbox campaign and both rich-form recovery scenarios passed after that integration. The packaged public local-save check also passed with an invalid system `JAVA_HOME`. The final artifact has 398 regular files; its sorted SHA-256 manifest has SHA-256 `c937b98a21b8f158e6c228b9ddb6908a626d9be4170ffb127cb3cfcb1ee26649`, and the application desktop JAR has SHA-256 `9ba1be984d14766d27168aa9d66c14850e07890c2acf73afe9d61fc7f0e5272d`.

The representative owned-window native test passed actual physical manual-title entry, exact received Unicode source/context preservation, one durable capture and return to the still-matching source window/PID. It preceded the receipt-only integration and the blank received-context caption correction; those changes were subsequently covered at the production form/public service boundaries without repeating unchanged native interaction. No Chromium/Zotero adapter, installed service, production Inbox/Tailscale/write-boundary, complete draft lifecycle, final retry/resolution UI, physical power loss or owner practical acceptance is claimed by this slice.

A targeted actual-form/real-service regression subsequently demonstrated that an empty received title could hide the queue label. The shared queue now skips blank title/link values when choosing a short label and preserves the original received context unchanged. That regression passed red-to-green; the expanded focused campaign passed rich readonly/response-loss recovery and one exact saved queue label, and the updated shared Android UI and desktop package rebuilt successfully in 62 tasks.
