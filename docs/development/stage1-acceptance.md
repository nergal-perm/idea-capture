# Stage 1 installed acceptance record

The owner completed guided manual acceptance on 2026-11-16, deemed current usage sufficient for evaluation and explicitly requested closure of issue 27 with remaining corrections tracked as new tasks. The [owner testing record](owner-testing-follow-up.md) contains the current P1–P12 results, installed build and known limitations; this later session supersedes the pending owner observations in the historical worksheet below. Workflow review (issue 28/A21) and the parent stage decision remain open.

## Current owner acceptance and remaining work

The accepted installed package is 0.1.0, manifest SHA256 `7ac14b7d316318ff47cc1dfa2029c4d990b704908b5a62b074fad8d17e69e783`. An empty-source Markdown-section correction was reproduced, checked against the actual backend and packaged owned-runtime artifact, installed and accepted by owner retest. Earlier engineering campaigns remain scoped to their recorded builds; this session does not claim a wholesale rerun against the updated package.

Direct, Chromium, Zotero PDF/snapshot, draft replacement, Quit, local-save failure/recovery and offline automatic delivery were reviewed by the owner. Both uncertain-outcome decisions were exercised by the owner in a separate synthetic queue/backend/Inbox. A real logout/login produced no automatic UI and left both enabled headless services available on the owned runtime; the user manager and service invocations survived the transition, so cold startup after manager termination was not observed. P3 and P5 retain crash caveats; acceptance does not certify defect-free launch/exit behavior.

Follow-up tasks are [launcher/window lifecycle #29](https://github.com/nergal-perm/idea-capture/issues/29), [keyboard controls #30](https://github.com/nergal-perm/idea-capture/issues/30), [fast-capture/source-focus design #31](https://github.com/nergal-perm/idea-capture/issues/31) and [opening-delay measurement #32](https://github.com/nergal-perm/idea-capture/issues/32). The [crash analysis](jpackage-launcher-crash-analysis.md) records the diagnosed native teardown failure and unresolved window-disappearance observation. Workflow review #28/A21 still requires the owner's evaluation and concrete practices for subsequent work. Parent #14 remains open pending that review and an explicit stage-completion decision accounting for known defects and evidence limits; stage 2 has not started.

## Build and platform registry

All recorded production packages identify as 0.1.0; use hashes to distinguish them. F means isolated real production components with synthetic storage and verified HTTPS, N means actual native interaction with disposable source profiles, and I means actual installed owner-workstation observation. F/N are not personal-profile acceptance.

| Key | Actual build/platform | Evidence and limits |
| --- | --- | --- |
| FINAL | Reviewed source `20387796dd349c515d4a8c74c9493c995f7e45cd`, merged as `26b9a5b389ed35d2d1b393f75c1ad28c85a0b935`; deployment evidence merged as `d7e571d6dec01ec935540ae86be8e08f4319dca4`. Previously installed package manifest `e607d5ab5fc71492045a72dee52089e3bf3e994cc48eeb426117026456ae9fcf`, 398-file app manifest `261b024e984f969e80b0c8f7a853f9efe6ce1879e3b8e014415e5584f60a4b22`. | F final affected regressions and independent JVM/Android build; I independently authenticated installed identical application, real Inbox/receipts/literal rendering, headless services and direct write confinement. Integration after compilation changed documentation, not JVM/application bytes. |
| CUTOVER | Actually installed issue27 package `f60c136236b8d053f3fd57777268c665644f24d179cebcaaacd0a7ac93f8def9`; all398 application entries byte-identical to FINAL. | Only OS installation/entry assets change: thin release-owned QML/plugin, menu actions and validated direct caller return. Nine public entry/source checks, isolated actual owned-runtime install/save/reinstall and nested plugin-manifest tamper refusal passed. Old installed e607 verifies under the new root-only manifest exclusion. Actual update preserved stopped SQLite bytes/config/legacy/Serve and retained the prior release. Both current headless owned-runtime services are enabled/active; historical exact synthetic notes/public HTTPS receipts remain unchanged. Live integration cutover FAILED: after bounded readiness checks the registry named the thin plugin but public IPC still exposed the old direct writer. Exact frozen legacy/menu rollback was verified and made durable. Final owner interaction remains unperformed. |
| SAVE16 | Source `1e9da7dd4ab143aeb8a1c9cb1a0ab18073b0b9db`, app manifest `b2077f93ab5571eff46337a8017cf239631379542b28371cb5895e1336016a18`. | F positioned local commit/crash/storage faults; N representative failure/repair. Historical executable, not a final-build rerun. |
| RUNTIME27 | Generation-path manager implementation `ee321883ebe8f68e883680434b92a820d801e367`; review package `c186c09b7d476001e1625c1b21015177071791f3620c7452922a8dcec1242f6d`. | Same-URL actual installed-loader reproduction is red; real deployment CLI with a new scanned directory and unchanged public ID is green, and forced readiness failure restores frozen legacy public IPC. Thirteen affected public entry/source/deployment tests pass, including concrete installed validator, update/reinstall rotation, duplicate-ID/tamper refusal and Compose owner lock. Isolated actual owned-runtime install/save/reinstall passes. All398 app entries match CUTOVER; QML/manager/nested manifest/XPI source bytes verify. This row records the isolated prerequisite; the subsequent actual application is recorded separately in LIVE27. New login, personal native interaction and practical acceptance remain unclaimed. |
| LIVE27 | Actually installed RUNTIME27 package `c186c09b7d476001e1625c1b21015177071791f3620c7452922a8dcec1242f6d`; manager source `ee321883ebe8f68e883680434b92a820d801e367`, prepared docs through `bd3abc6cb6a8ab795d811af7a3599ead0e92d81e`. | PASS technical cutover: root coordinated the reviewed update and generation-path manager; actual public IPC is backend/closed/idle, registry enabled, and exactly one stable-ID scan entry points at the immutable installed release. Menu capture/copied-Chromium/queue actions were applied only after backend readiness; unrelated menu objects and shell bytes are preserved. Independent read-only postchecks verify full package integrity, all398 app entries/executable bits, distinct enabled/active headless owned-JVM services, retained previous release/config/legacy/Serve and both historical synthetic HTTPS receipts. Stopped SQLite preservation is evidenced at update time, not inferred from changing active stores. Existing owner notes were not required or recreated. Owner interaction, new login, ordinary use and explicit acceptance remain pending. |
| RECOVERY20 | Source merge `29289ce3559dcc369318ea2033d299a931ea093e`, app manifest `9c7c843d0fe81472fcd6314ad7fa2d8a3297fee6a4942dd7e114050141d0dc97`; independent merged build manifest `3eeeadfebb5409a183627b37d66afab30c5a2dd46b5f49e02cce0d593f9eea21`. | F full scheduler, fault checkpoints, uncertainty decisions and restart boundaries. FINAL reran affected normal delivery/scheduling/literal compatibility; the full crash campaign remains attributed to this build. |
| NATIVE | Chromium source `21b85ab`, Chromium 155; Zotero source `63502465c9ff11395c9e44bc243e8f9c6a9af968`, XPI 0.1.3, Zotero `10.0.9.SOURCE.0f25aca5e`; lifecycle source `97b31ad527687089c92cee110ddb97d89abdc750`; uncertainty source `463d3c7c7621620fe1366b0a9e372d50bc69b900`. | N genuine selected passages, popup/Copy, packaged form failure/repair, source return, draft and queue actions. Disposable profiles and synthetic data. Later synthetic replay does not become another native observation. |
| INSTALL25 | Source `605b9f3d02ad619893fb0718e8351a79fd5f5517`, package manifest `0ff47dbca4e01015d3b0142160f0f58246faeece481adb704f5756a481aecf9b`. | F installed owned-runtime services/reinstallation/migrations in isolated XDG roots, synthetic Inbox. I original installation; superseded by FINAL installation and confinement verification. |

Target platform is x86_64 Omarchy 4.5.0-3 (Arch), Wayland/Hyprland, Compose through XWayland. Build/runtime: Temurin 21.0.13+9, Gradle 8.14.3, Kotlin 2.2.20, Compose 1.9.3, AGP 8.11.1, Android compile35/min23, bytecode17. Android evidence compiles the selected common graph; no Android application/device acceptance is implied.

Evidence names below refer to retained external campaign logs and handoffs, never tracked personal data. [Installed evidence](installed-linux-evidence.md) and [deployed evidence](deployed-access-evidence.md) contain sanitized actual workstation observations. Repeating fixtures requires the documented matching build/harness classpaths and synthetic storage. Do not repeat the installation service campaign while production units with the same names exist.

## Scenario worksheet

### A01 — Direct input and Chromium/Zotero selection

Build/platform: FINAL F/I + NATIVE N, on the registry platform.

Preconditions: Working fixture local service, verified TLS backend and synthetic Inbox; native route uses disposable Chromium/Zotero profiles.

Steps: Run check-capture-form.py, check-chromium-form.py and check-zotero-form.py; compare immutable public capture and resulting note. Separately use actual Copy/reader popup and save.

Expected: Exact Unicode/multiline passage and comment remain separate through the saved note; source-only and comment-only input work; missing/manual context is represented honestly.

Observed: PASS engineering: FINAL eleven-save actual form, synthetic Chromium/Zotero helper-to-form pipelines and actual installed adversarial literal fields passed. Historical native browser and PDF/snapshot selections passed; personal installed source workflow NOT RUN.

Evidence: review-capture-form-final.log; review-chromium-form.log; review-zotero-form.log; handoff-22.md; handoff-23-final.md; reviewed-installed-final.private.json.

### A02 — Empty input and optional category

Build/platform: FINAL F, on the registry platform.

Preconditions: Actual form with controlled service/store.

Steps: Attempt metadata-only input, then source/comment material with no category and each of task/event/fact/emotion/idea/question; save and compare public capture and note.

Expected: Empty capture is rejected; omitted category and each of six categories work; category applies to the complete capture.

Observed: PASS engineering: eleven actual saves included all categories and absent category; empty/metadata-only input rejected.

Evidence: review-capture-form-final.log.

### A03 — Draft dismiss/resume/replacement

Build/platform: FINAL F + NATIVE N, on the registry platform.

Preconditions: One fixture UI owner and independent durable service; synthetic source entry.

Steps: Run check-draft-lifecycle.py; dismiss and reopen a draft, offer incoming source, choose return then explicit discard/replacement, restart UI and check accepted data independently.

Expected: In-memory draft resumes; replacement warns and is explicit; no automatic merge; restart clears the draft without affecting saved captures.

Observed: PASS engineering: FINAL Compose draft lifecycle passed. Historical full native lifecycle and final graceful Quit passed; installed personal draft usability NOT RUN.

Evidence: review-draft-lifecycle.log; handoff-24.md; merge24-result.md.

### A04 — Local save success/failure

Build/platform: SAVE16 F/N + FINAL F/I, on the registry platform.

Preconditions: Faults only in controlled store; retain actual DB/WAL/SHM.

Steps: Run check-local-recovery.py, check-local-enospc.py and check-form-recovery.py with documented harnesses; stop service or deny fixture writes, inspect retained input then repair permissions with services stopped and retry.

Expected: Success appears only after durable ownership, closes the form and returns correctly; disk-full/permission/service-discovery/access failures preserve editable input and do not show false success.

Observed: PASS scoped engineering: real bounded ENOSPC/readonly/discovery/access and ambiguous commit faults on historical builds; later rich form recovery passed. FINAL form normal durable feedback and installed transport/write recovery passed. No owner disk filled. Personal failure/repair interaction NOT RUN.

Evidence: handoff-16.md; merge21-recovery.log; merge24-postmerge-recovery.log; review-capture-form-final.log; recovery-installed-green.log.

### A05 — Identity, time and text fidelity

Build/platform: FINAL F + INSTALL25 F, on the registry platform.

Preconditions: Different injected originating/backend timezone/date, occupied synthetic note names and distinct submission IDs.

Steps: Run check-capture-form.py and check-text-delivery.py --packaged; submit identical content twice, restart/replay one immutable identity and compare exact text/time/offset/category.

Expected: New identical saves produce distinct captures; retry preserves identity/content/category; device date/offset and exact wording survive delayed delivery across backend timezone/date changes.

Observed: PASS engineering: FINAL form origin -11/backend +14, collision and literal field checks passed; reviewed receipt campaign preserved full contract and distinct identity. Historical installed migration/reinstall preserved accepted identity/time.

Evidence: review-capture-form-final.log; review-text-delivery.log; migrations25-final.log; install25-final.log.

### A06 — Local-save response loss and repeated submission

Build/platform: SAVE16/RECOVERY20 F + FINAL F, on the registry platform.

Preconditions: Authenticated local public protocol and positioned response-loss harness.

Steps: Run check-local-recovery.py, check-form-recovery.py and check-text-delivery.py --packaged; repeat same command concurrently, drop response after commit, recover by identity/status and replay after cleanup.

Expected: Repeated action while saving or retrying an ambiguous local-save response does not turn one submission into two accepted captures. Verify recovery through the defined public local protocol.

Observed: PASS engineering: historical sixteen concurrent matching saves and pre/postcommit losses, full-command immutability and no duplicate; FINAL packaged delivery campaign passed local response-loss/late replay. Personal repeated-action review NOT RUN.

Evidence: handoff-16.md; merge24-postmerge-recovery.log; review-text-delivery.log.

### A07 — Client save/commit crashes

Build/platform: SAVE16/RECOVERY20 F + INSTALL25 F, on the registry platform.

Preconditions: Actual prior schema1/schema2 executables retained; synthetic local state and fault harness.

Steps: Run check-local-recovery.py with the genuine previous launcher, then check-installed-migrations.py per its CLI; SIGKILL at each commit boundary, restart and read public queue.

Expected: Interrupt before durable commit, after commit before response, and after acknowledgment; all acknowledged captures recover exactly once and no incomplete write is acknowledged.

Observed: PASS historical engineering: acknowledged saves survived positioned process death; precommit work was never falsely acknowledged; real prior stores migrated and unknown version refused without reset. Unchanged commit/storage implementation reviewed through FINAL; this is not a final-package full fault rerun or physical power-loss proof.

Evidence: handoff-16.md; merge20-receipts.log; migrations25-final.log.

### A08 — Offline backlog and independent work

Build/platform: RECOVERY20/INSTALL25 F + FINAL F/I, on the registry platform.

Preconditions: Controlled unavailable backend; UI closed; clocks injectable only in fixture.

Steps: Run check-delivery-scheduling.py --packaged and check-independent-publication.py; save offline, restart, reconnect and inspect automatic queue cleanup while independent items proceed.

Expected: Save with backend stopped/asleep/unreachable; close UI, restart services, reconnect and automatically deliver; a failing capture does not block healthy captures; pending data is not evicted or expired.

Observed: PASS engineering: FINAL seven-observation scheduler regression; historical full persisted capped backoff, one-year injected clock/nonexpiry and independent publication. Actual installed absent-Serve and stopped-backend backlog recovered with exact notes/receipts and UI absent. No physical sleep/wake claim.

Evidence: review-delivery-scheduling.log; merge20-independent.log; services25-final.log; handoff-26.md.

### A09 — Single owner and UI lifetime

Build/platform: NATIVE N + INSTALL25 F + FINAL I, on the registry platform.

Preconditions: Distinct service processes; fixture owns its UI/locks.

Steps: Run documented owner/lifecycle fixture with concurrent service starts, hide/reopen/quit only fixture UI, SIGKILL fixture service and observe real user-manager restart. For actual fresh login use owner checklist below.

Expected: Concurrent client-service starts leave one effective queue owner; closing/reopening Compose does not stop scheduling or change capture identity; supervised recovery resumes saved work.

Observed: PASS historical single-owner/UI and supervised recovery; current FINAL services enabled/active headless with owned JVM. Actual ordinary new-login observation NOT RUN; enabled units are not login proof.

Evidence: handoff-24.md; merge24-owner.log; services25-final.log; merge26-final-result.md.

### A10 — Version/conflict/concurrent retry

Build/platform: RECOVERY20 F + FINAL F, on the registry platform.

Preconditions: Real public local/HTTPS protocol and controlled mismatched versions/immutable fingerprints.

Steps: Run check-text-delivery.py --packaged and check-delivery-scheduling.py --packaged; submit unsupported version and changed existing-ID body, restart, attempt matching concurrent receipt retries, then repair and Retry.

Expected: Unsupported version and same-ID changed data are explicit errors without overwrite or client loss; concurrent matching retries result in one note and one durable outcome.

Observed: PASS engineering: FINAL receipt21/scheduler7 campaigns passed; explicit permanent errors retain data and matching retries yield one authoritative outcome. Independent blocked-publication case is historical RECOVERY20.

Evidence: review-text-delivery.log; review-delivery-scheduling.log; merge20-independent.log.

### A11 — Backend storage/publication errors

Build/platform: RECOVERY20 F + FINAL F/I, on the registry platform.

Preconditions: Synthetic readonly/full SQLite/Inbox, preexisting owner sentinel and publication checkpoints.

Steps: Run check-text-delivery.py --packaged and check-uncertain-delivery.py with fault classpaths; inject FULL, permission failure, allocation race and publication death, then repair the fixture.

Expected: Disk-full/permissions, collision with an existing note and process death do not overwrite owner data, acknowledge undelivered captures or discard pending copies; repair permits appropriate retry.

Observed: PASS scoped engineering: FINAL packaged delivery regression plus actual installed readonly-Inbox failure/recovery; historical uncertainty storage double-failure and crash boundaries. No real disk fill or exact double-write ENOSPC claim; query-only positions that boundary.

Evidence: review-text-delivery.log; merge20-uncertainty.log; recovery-installed-green.log.

### A12 — Backend acceptance without connection

Build/platform: RECOVERY20 F + FINAL F, on the registry platform.

Preconditions: Durable backend intake independently observed through public API, submitting client owned by fixture.

Steps: Run check-text-delivery.py --packaged; after accepted durable intake terminate its submitter, await backend receipt, then restart client to reconcile.

Expected: After durable intake, disconnect or terminate the client and verify backend processing completes independently; normal cleanup follows when the client later obtains confirmation.

Observed: PASS engineering: FINAL packaged delivery campaign independently completes backend work after disconnect and later confirms cleanup.

Evidence: review-text-delivery.log; merge20-receipts.log.

### A13 — Lost response after durable receipt

Build/platform: RECOVERY20/INSTALL25 F + FINAL F, on the registry platform.

Preconditions: Synthetic delivered notes, permanent backend store and post-receipt checkpoint.

Steps: Run check-text-delivery.py --packaged; interrupt response after durable receipt, restart both components, rename/move/process/delete synthetic note and replay identical capture/status.

Expected: Kill/drop the response after receipt commit; restart both services, query status and recover prior delivery without a new note, including after rename/move/processing/deletion.

Observed: PASS engineering: FINAL packaged receipt regression and old-package-to-FINAL canonical replay preserved receipt and old note hashes; historical full note lifecycle/reinstall proves absence cannot trigger republication.

Evidence: review-text-delivery.log; merge-review-independent.log; services25-final.log.

### A14 — Publication/receipt boundaries

Build/platform: RECOVERY20 F + FINAL F, on the registry platform.

Preconditions: Owned synthetic backend and deterministic prepared/visible/receipt checkpoints.

Steps: Run check-uncertain-delivery.py and check-text-delivery.py --packaged; kill before visibility, after visible before receipt, after committed receipt before response; query outcome after restart.

Expected: Inject failure before visible publication, after publication before receipt, and after receipt before response. Verify recovery distinguishes known completion from uncertainty; an intent alone cannot establish delivery.

Observed: PASS scoped engineering: historical complete uncertainty campaign distinguishes positive file evidence from intent/missing/changed evidence; FINAL delivery regression retains publication safeguards. Full positioned uncertainty campaign not rerun for shell cutover.

Evidence: merge20-uncertainty.log; review-text-delivery.log; merge19-alias.log.

### A15 — Uncertain publication and owner resolution

Build/platform: RECOVERY20 F + NATIVE N, on the registry platform.

Preconditions: Synthetic publication uncertainty, removed/moved candidate note, independent healthy item; never personal uncertainty.

Steps: Run check-uncertain-delivery.py plus native uncertainty fixture when a disposable window is available; exercise Confirm prior delivery and Authorize another attempt, including offline durable decisions/restarts and stale episode races.

Expected: With the published note also moved/deleted before recovery, retain the capture and block ordinary retries; exercise both explicit owner actions and restart around their persistence boundaries; other captures continue.

Observed: PASS historical engineering: both native queue actions, eleven fault observations and four Compose decision race observations passed. FINAL shared-policy/scheduler regression passed. Personal installed queue/action understanding NOT RUN; no agent authorizes republication of a personal capture.

Evidence: handoff-19.md; merge20-uncertainty.log; merge20-ui-race.log; review-delivery-scheduling.log.

### A16 — Confirmation and cleanup interruption

Build/platform: RECOVERY20/INSTALL25 F + FINAL F/I, on the registry platform.

Preconditions: UI absent; actual receipt and positioned local cleanup transaction.

Steps: Run check-text-delivery.py --packaged; hold backend at accepted, then commit delivery, kill during both local deletes before COMMIT, restart and inspect public empty queue/status and no duplicate.

Expected: Backend acceptance alone never triggers cleanup; confirmed delivery cleans queue/data with UI closed. Interrupt cleanup and recover it without republication, notifications or delivered history.

Observed: PASS engineering: FINAL packaged receipt/cleanup campaign, old/new receipt preservation, and actual installed literal capture silently cleaned. Historical positioned transaction rollback/recovery and native UI-close delivery retained their original builds. No delivered-history/notification route was added.

Evidence: review-text-delivery.log; merge-review-independent.log; reviewed-installed-final.private.json.

### A17 — Network and write boundaries

Build/platform: FINAL F/I; approved Mac I; bounded revoked-source observation, on the registry platform.

Preconditions: Actual installed verified HTTPS endpoint and exact backend namespace; only approved synthetic access/writes.

Steps: Follow deployed-access.md and retained exact evidence; inspect TLS/listeners/local auth, trusted wrong-host rejection and queue retention, native namespace allowed/denied writes, approved direct second-device delivery and revoked-source measurement. Do not repeat identities or remote access.

Expected: Test valid HTTPS, certificate failures, allowed and denied Tailscale access, effective listener exposure and backend write restrictions; errors preserve queued captures.

Observed: PASS scoped engineering independently accepted in issue26: self and one Mac direct verified HTTPS; effective exact write/LAN/API restriction; revoked same-engine fresh request timed out after exact owner-confirmed removal while authorized control remained healthy. Original helper protocol INVALID exit2 during teardown remains visible; only completed bounded request accepted. No universal ACL, clean teardown or exact drop-mechanism claim.

Evidence: handoff-26.md; merge26-final-result.md; deployed-access-evidence.md; revocation-audit.md; revocation-reassessment.md.

### A18 — Actual build and portability

Build/platform: FINAL F/I, on the registry platform.

Preconditions: Documented external JDK/Android SDK and matching locked graph, clean source.

Steps: Build :desktop:createDistributable plus common contracts/core/storage/shared-ui Android compile tasks; verify all package/application manifest entries and owned runtime; run installed command with invalid system JAVA_HOME in isolated fixture.

Expected: Android compilation of selected common core/storage dependencies with compatible APIs/bytecode passes before stabilization; production Compose and bundled-runtime artifacts build on target. No desktop JDBC/JVM artifact is treated as an Android app.

Observed: PASS engineering: independent FINAL 58-task JVM/common Android build and source-jar equality; installed 398-file application matches reviewed manifest. Android compilation, not Android app acceptance. Shell integration changes must be separately verified without mislabeling a new JVM build.

Evidence: merge-review-build.log; merge-review-fixes-result.md; merge26-final-result.md; install25-final.log.

### A19 — Installed operation and reinstallation

Build/platform: INSTALL25 F + FINAL I, on the registry platform.

Preconditions: Service campaign requires exact production unit names absent, isolated XDG roots and synthetic Inbox. Current production units exist: do not blindly repeat it.

Steps: Use retained services25-final campaign for offline captures/reinstall/uninstall restoration and migrations. After owner ordinary logout/login, before app launch, inspect actual enabled/active distinct headless owned JVM services and absence of automatic UI.

Expected: Login starts supervised headless services without UI. Accumulate offline captures, stop components, reinstall the same version retaining queue/receipts, restart and deliver without loss/duplicates. Document uninstall retention and any required owner action.

Observed: PARTIAL: historical installed supervision/reinstall/migration/retention passed; actual stopped update to FINAL preserved complete DB/config/receipts. Fresh-login observation expressly transferred from25 remains NOT RUN. Physical sleep/wake not inferred.

Evidence: services25-final.log; install25-final.log; migrations25-final.log; merge25-result.md; merge26-final-result.md.

### A20 — Cutover and owner use

Build/platform: FINAL I + historical CUTOVER I/F + current installed LIVE27 I, on the registry platform.

Preconditions: Replacement installed and actual real Inbox route proven; preserve old shell draft and back up exact plugin/menu/config before live change.

Steps: Review and merge thin shell/menu cutover, deploy only coordinated actual configuration, then perform owner checklist; compare real resulting source/comment/category note, queue and caller return.

Expected: The old path remains until replacement works; installed capture uses the backend, passes browser/reader and queue interaction review and creates notes in the real Inbox. Owner explicitly accepts practical usability.

Observed: PASS technical cutover / OPEN owner acceptance. Historical failed attempts: replacement update to CUTOVER passed actual preservation/service checks, following prior real Inbox proof; thin integration/package passed isolated checks. Actual rescan returned before asynchronous reload; first immediate stale status caused safe rollback. A corrected bounded ten-second readiness observation then repeatedly saw new registry name with old `writeMode=inbox`, refuting readiness timing as the whole explanation. Exact frozen legacy/menu rollback was verified and made durable. Isolated production-loader diagnosis then proved that reusing the source URL can instantiate old bytes after a completed registry scan; a new scanned directory pathname loads byte-exact candidate QML with the same public ID. The precise internal cache type is unknown. The packaged generation-path deployment command and rollback then passed isolated real-loader regression. After two focused reviews and fresh deployment preparation, root installed LIVE27 under the UI replacement guard, preserving stopped stores/config/legacy/Serve and the prior release. The actual generation-path cutover returned success and was independently verified through backend/closed/idle public IPC, enabled registry metadata and a sole stable-ID scan entry linked directly to the immutable release. Only then were related menu actions applied, preserving unrelated menu objects and shell bytes. Independent current metadata/manifest/owned-runtime/retained public-receipt checks passed. No UI was opened or capture created during these checks. Personal Zotero installation, native direct/browser/reader/queue interaction, new login, ordinary use and explicit owner acceptance remain pending. No prescribed minimum days/count.

Evidence: handoff-26.md; merge26-final-result.md; entry-shell27-final.log; package27-green.log; update-evidence.private.json; readiness-failure-attempt2.private.json; rolled-back-final-observation.private.json; handoff-27.md; handoff-27-runtimefix.md; update-runtime-evidence.private.json; runtime-cutover-result.private.json; runtime-cutover-verified.private.json; generation-menu-verified.private.json; runtimefix-independent-postcheck.private.json.

## Owner observations and acceptance gates

The owner explicitly confirmed any useful legacy draft was already preserved, authorizing cutover; this is not practical acceptance. Earlier same-URL live attempts failed their backend-mode postcondition and were safely rolled back. The subsequent diagnosis, generation-path regression and reviewed root-coordinated actual cutover now pass technically with LIVE27. Remaining observations below belong to the owner; none is inferred from technical deployment success.

The owner performs personal source interactions manually; browser computer-use access is unavailable in this session. No alternate native automation, clipboard operations or personal-library modification substitutes for those observations. Agent fault campaigns above stay isolated; the owner need not repeat all crash campaigns.

- [ ] Preserve drafts, then perform an ordinary logout/login at a convenient point. Before opening Idea Capture, report whether a window appeared automatically; an agent records current session/build and distinct enabled/active headless owned-runtime services. This remains unperformed.
- [ ] Install the reviewed Zotero 0.1.3 XPI from the current release using Tools → Plugins → gear → Install Plugin From File. Set `extensions.ideacapture.command` to the stable installed `idea-capture-zotero` helper when PATH does not include it. Use the supported Zotero10.0.9 reader version; do not import fixtures into a personal library.
- [ ] Open direct fast capture from the Omarchy entry, enter a thought, choose an optional category and Save once. Observe Saved on this device and return to the caller; open the main application separately to inspect the queue and verify the resulting real Inbox note.
- [ ] In Chromium select a passage, perform ordinary Copy immediately before **Capture copied Chromium selection** in the Omarchy menu while Chromium is the active origin, inspect received source/context, optionally complete title/link and add a separate comment. Save and verify the source return and exact note. In Zotero select a PDF or snapshot passage, use Capture selection and check the same distinction; missing context remains optional.
- [ ] Dismiss a draft and reopen it; bring in another selected passage and verify explicit return/discard replacement, with no merge. Preserve any useful draft before Quit; restarting intentionally clears unsaved input.
- [ ] During a separately coordinated temporary backend stop after preserving current Compose drafts, save one ordinary thought, close UI, inspect its understandable waiting/error state, restore backend and see automatic delivery/cleanup. If desired inspect both uncertainty actions in an isolated demonstration, never fabricate uncertainty or authorize a personal duplicate merely for review.
- [ ] Review local-save failure/repair and queue Retry in a controlled demonstration if their usability is unclear; retain input on failure. Confirm that pending queue labels, reasons and the distinction between local saving/delivery are understandable.
- [ ] Use the installed tool in ordinary work and explicitly accept it or report concrete remaining failures. There is no required duration/count. An agent cannot supply this approval.

Record each observation as PASS, FAIL or NOT RUN with actual session/build and sanitized evidence; do not turn the checklist into inferred results. Issue27 remains open. After acceptance, issue28/A21 obtains useful result, attention required, decision rework and whether issues/docs preserved understanding, with concrete practices to keep/change/remove. Parent stage completion is a separate decision.
