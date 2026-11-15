# Stage 1: installed text capture on Omarchy

Published as the
[stage-1 build specification](https://github.com/nergal-perm/idea-capture/issues/14)
with the ready-for-agent label.

## Problem Statement

The owner needs to capture a thought or an exact passage from reading without
losing it while returning to the source. The existing Omarchy plugin writes
directly to the Inbox. It does not provide the agreed durable client queue,
shared backend, source/comment interaction or permanent delivery receipts.
Finding an old note cannot prevent duplication after that note has been deleted.

Stage 1 must deliver a usable installed text tool, not merely a working build,
storage component or API demonstration. Saving locally must remain possible
while the backend is unavailable, and confirmation must distinguish local
ownership from creation of the resulting fleeting note.

## Solution

Provide an Omarchy entry point opening a Compose capture form, a separate
delivery queue and a supervised headless client service. Save text durably on
the device, then deliver through one Kotlin/Ktor backend over HTTPS through
Tailscale into the existing Inbox. All input follows that backend, including
input originating on the backend workstation.

Support direct input and exact selected text from Chromium and Zotero, with
available source context, a separate original comment and an optional category.
Briefly acknowledge successful local saving and return to the originating
application or queue. Deliver automatically when possible. Keep accepted data
until creation of the resulting note is confirmed, then silently clean up.

Install the application-owned Java runtime, UI, client service, backend and
Omarchy integration on the actual workstation. Verify faults, recovery and
ordinary owner use, then review the workflow before stage 2. Stage 1 also
establishes the portable executable core and checks Android compilation early;
it does not deliver an Android application.

## User Stories

1. As the author, I want fast Omarchy entry to open a capture form, so that I can record a thought without navigating the delivery queue.
2. As the author, I want opening the main application to show the delivery queue with access to New capture, so that I can inspect pending work separately from writing.
3. As the author, I want to save a typed comment on its own, so that capturing my own thought does not require a source.
4. As the author, I want an exact selected passage from Chromium to enter the source-material field, so that I can preserve the wording I was reading.
5. As the author, I want an exact selected passage from Zotero to enter the source-material field, so that I can capture reading material from the agreed reader.
6. As the author, I want to save source material on its own or with a comment, so that an additional thought is optional.
7. As the author, I want my comment to remain distinguishable from source material, so that later processing does not attribute quoted words to me.
8. As the author, I want available title, URL, source application and filename retained, so that I can identify the source later.
9. As the author, I want missing title or link to be visible and optionally completable, so that unavailable context does not block capture.
10. As the author, I want supplied context distinguished from context I enter myself, so that the tool does not claim to have detected missing information.
11. As the author, I want Unicode, explicit line breaks and original wording preserved, so that capture does not rewrite my source or thought.
12. As the author, I want an optional task, event, fact, emotion, idea or question category, so that I can add a hint without making classification mandatory.
13. As the author, I want to correct input and category before successful saving, so that I can fix a draft before it becomes immutable.
14. As the author, I want one Save action without a second confirmation screen, so that capture stays quick.
15. As the author, I want empty input rejected without a saved capture, so that an accidental submission does not create an empty note.
16. As the author, I want dismissed unsaved input retained in memory when possible, so that I can return to the source and resume writing.
17. As the author, I want to know that an unsaved draft does not survive an application restart reliably, so that I do not mistake it for durable capture.
18. As the author, I want incoming source material to offer explicit draft replacement or return to my existing draft, so that earlier input is not silently overwritten or merged.
19. As the author, I want a local-save failure to retain my input and explain the problem, so that I can correct the cause and retry.
20. As the author, I want acknowledgment only after durable local saving, so that I can safely leave the capture form after success.
21. As the author, I want brief Saved on this device feedback followed by return to my source or queue, so that I can continue my original activity.
22. As the author, I want saving to work while the backend is asleep, stopped or unreachable, so that capture does not depend on server availability.
23. As the author, I want closing the UI to leave saved captures and delivery running, so that I do not have to keep a window open.
24. As the author, I want saved captures to survive ordinary service crashes and restarts, so that accepted input is not lost.
25. As the author, I want each new save to create its own capture even when the text is identical, so that separate thoughts are not merged by content deduplication.
26. As the author, I want a delivery retry to continue the same immutable capture, so that it does not become a second submission.
27. As the author, I want capture time to retain the originating local date and UTC offset, so that delayed delivery or a different backend timezone does not change when I captured the thought.
28. As the author, I want the queue to show time, category, composition, a short identifying label, state and an understandable error, so that I can recognize pending work without opening or editing its full contents.
29. As the author, I want temporary delivery failures retried automatically, so that ordinary outages do not require repeated manual action.
30. As the author, I want intervention-required failures to explain the cause and offer an appropriate retry, so that I can restore progress after correcting the problem.
31. As the author, I want one blocked capture not to stop others, so that a single problem does not stall the whole queue.
32. As the author, I want waiting captures retained without age-based expiry or eviction for newer captures, so that an extended outage does not silently discard work.
33. As the author, I want a single complete fleeting note in the real Inbox, so that all parts of my text capture stay together for later processing.
34. As the author, I want creation of that note confirmed independently of initial backend acceptance, so that local data is not deleted before delivery is established.
35. As the author, I want a lost response recovered by querying the previous outcome, so that a retry does not create a duplicate note.
36. As the vault owner, I want previous delivery recognized even after I rename, move, process or delete its note, so that retrying does not recreate material I have already handled.
37. As the author, I want an uncertain publication outcome clearly distinguished from an ordinary failure, so that automatic retries cannot create an unverified duplicate.
38. As the owner, I want to confirm that an uncertain capture was already delivered, so that the recorded outcome can permit local cleanup.
39. As the owner, I want to authorize another publication attempt after checking an uncertain outcome, so that I can resolve it explicitly for the same capture identity.
40. As the author, I want confirmed captures removed with their local data without requiring an open UI, so that cleanup does not depend on my checking the queue.
41. As the author, I want no delivery-success notification or delivered history, so that completed background work does not create more items for my attention.
42. As the vault owner, I want raw Inbox notes compatible with the existing intake contract and without a daily-note trace, so that capture fits the established processing workflow.
43. As the operator, I want every entry point to use one backend, so that publication and duplicate prevention follow the same rules.
44. As the operator, I want only authorized Tailscale devices to reach intake and normal certificate verification to apply, so that access follows the accepted network boundary.
45. As the vault owner, I want backend writes limited to the configured Inbox and owned service storage, so that unrelated vault content is protected.
46. As the operator, I want headless services supervised after login while UI opens only on request, so that ordinary restarts restore work without opening windows.
47. As the operator, I want the desktop package to include its Java runtime, so that installation does not require a separately maintained Java installation.
48. As the operator, I want documented installation, configuration, status, logs, restart and reinstallation commands, so that I or an agent can restore service with intact data.
49. As the author, I want queued captures and delivered receipts to survive reinstalling the same version, so that software repair does not erase pending work or duplicate prevention.
50. As the owner, I want the existing plugin retained until its replacement works, so that the migration does not remove my current capture route prematurely.
51. As the maintainer, I want the common core and selected dependencies compiled for Android before their interfaces stabilize, so that desktop-only assumptions are discovered early.
52. As the owner, I want repeatable technical evidence and practical review of the installed tool, so that acceptance reflects the product I will actually use.
53. As the owner, I want a workflow review after using stage 1, so that later stages incorporate observed improvements to our working process.

## Implementation Decisions

### D1 — Product and stage boundary

- Deliver the complete text-only Omarchy path through durable local save,
  shared backend, real Inbox creation and confirmation. The owner reconfirmed
  this boundary immediately before specification synthesis.
- A text capture has up to one source-material block and up to one typed
  comment, with at least one present. Category is optional and applies to the
  whole capture. There are no attachment or recording controls in this stage.
- Capture identity, content, context, category and capture time become immutable
  after successful local save. There is no editing or cancellation after save.
  The owner may later delete an unwanted note during ordinary Inbox processing.
- Keep capture identity separate from the note's vault identity and filename.
  New saves of identical content are distinct; retries reuse the original
  identity and unchanged data.
- No separate thought/context date exists. Record capture time on the
  originating device with local date and UTC offset; preserve it through all
  delivery and recovery paths without converting it to the backend's local date.

### D2 — Installed components and executable sharing

| Component | Responsibility |
| --- | --- |
| Thin Omarchy shell/menu integration | Open the capture or queue UI and pass available source input; no direct Inbox writing or retained Python business logic. |
| Compose UI | Present shared capture/queue screens, retain unsaved in-memory drafts, submit commands and show service state. |
| Headless desktop client service | Sole owner of durable local capture storage, state, retry scheduling, delivery orchestration and cleanup. UI exit does not stop it. |
| KMP common client core | Shared executable models, validation, queue/state/retry rules and delivery orchestration, with Android/JVM boundaries. |
| Client storage | Shared SQLite schema, queries and migrations with platform drivers; UI does not open its database directly. |
| Shared contracts | Versioned immutable capture descriptions and exchange data used by client and backend. |
| Kotlin/Ktor backend | Independent durable processing/publication store and permanent minimal delivery records; creation of Inbox notes. |
| Platform adapters | OS intake, window/source return, system supervision, storage/transport engines and later native lifecycle/scheduling integrations. |

Keep these boundaries within one repository. Desktop UI/service and backend
use ordinary JVM; distribute the desktop application with its owned runtime.
Keep desktop-only storage, HTTP engine and OS APIs outside common/Android code.
GraalVM and Kotlin/Native embedding are not stage-1 requirements.

Before stabilizing shared modules, select and verify compatible dependency
versions, Android bytecode/API targets and storage drivers. Compile the actual
portable core/storage dependency graph for Android and build the actual Compose
desktop graph and packaged runtime. Earlier separate JVM/Android/Swing research
does not establish compatibility of this selected production graph. Required
compatibility failure reopens the affected stack/boundary decision and focused
research; it cannot silently remove executable sharing or accepted capabilities.

### D3 — Intake, source context and draft interaction

- Fast entry opens capture; normal app entry opens the queue with New capture.
  Direct input and incoming source material use the same form.
- Verify actual selected-text intake from Chromium and Zotero. Preserve the
  exact passage separately from the original comment, including Unicode,
  explicit line breaks and leading/trailing text whitespace. Do not substitute
  a whole document, a title or a URL for the requested passage.
- Preserve title, URL, source application and filename when available. An
  application name or filename alone does not establish a book title. Show
  missing title/link and allow optional manual completion; never invent it or
  present manually entered context as automatically received context.
- The specific Omarchy selected-text intake mechanism is an implementation
  choice validated against these real applications. A universal Share intent,
  automatic metadata from arbitrary applications and background inspection of
  all applications are not assumed or required by this spec.
- One Save action submits the complete text capture without an extra
  confirmation screen. Failure to save preserves editable input and category.
  Prevent accidental repeat submission while a save is in progress; an
  ambiguous response must not be interpreted as a new author-requested save.
  The local protocol must define response-loss recovery without duplicate
  creation; its concrete identity/discovery mechanics are specified before
  implementation.
- Dismissing retains the draft in memory when possible, with no persistent
  draft storage, guaranteed lifetime or expiry timer. Application restart clears
  it. A draft has no durable-save guarantee and is not a queue entry.
- Fast entry without new material resumes the draft. New incoming material
  offers explicit replacement with a discard warning or return to the old
  draft; do not merge automatically.
- After durable local success, close the form and briefly show Saved on this
  device. Return to the originating application, or to the queue when capture
  was opened there. This acknowledges local save, not backend delivery.

### D4 — Local protocol, storage and recovery

- UI talks to the client service through loopback HTTP/JSON. Implement service
  discovery, local access checks, error handling and restoration of service
  communication. The loopback listener is distinct from backend network intake.
  If communication cannot be restored, retain input and report failure; never
  claim successful saving without durable ownership.
- At durable local save assign the permanent unique capture ID and persist the
  immutable description, originating timestamp/offset, queue state and retry
  schedule in SQLite. Acknowledgment follows durable commit. Define the exact
  save/recovery protocol before implementing it.
- Recover queue ownership and scheduling after service death/restart. Concurrent
  service starts must not create competing owners. Closing/reopening the UI
  must neither reset queue state nor restart the same capture as new input.
- Keep accepted captures through storage errors and long outages. Insufficient
  local space blocks a new save without silently deleting existing captures.
  There is no age/attempt-based deletion or separate initial whole-queue quota.
- Stage 1 stores no original files. Keep the approved storage/module boundary
  ready for separately owned originals later without implementing file intake,
  binary streaming or attachment cleanup in this stage.

### D5 — Backend API, publication and Inbox contract

- Use HTTPS through Tailscale, versioned JSON descriptions and status queries
  by capture ID. This stage exchanges text captures; separate binary originals
  belong to stage 2. Exact endpoints, encodings and version numbers are
  implementation choices made before their consumers are implemented.
- Reject unsupported versions and a changed description under an existing ID
  explicitly, without overwriting accepted data or discarding the client copy.
  Persist enough immutable-description information to validate matching retries.
- After durably receiving the complete text input, process it independently of
  an open client connection. One blocked capture cannot prevent other work;
  note arrival order need not match local save order.
- Create one temporary Markdown fleeting note in the configured existing Inbox,
  preserving source/comment distinction, original wording, capture identity,
  optional category and originating capture date/time. Preserve Inbox-compatible
  note identity/naming and processing metadata, including inbox-note type and
  unprocessed status. Category remains a hint, not an accepted task or event.
- Use collision-safe publication without overwriting an existing owner note.
  Do not create a daily note, daily link, separate context date or interpreted
  task/event date. Do not use filename allocation time as actual capture time.
- Store backend processing/recovery state and receipts in its own SQLite store,
  not the client queue. Backend acceptance is not delivery: confirm only once
  creation of the complete note has been established and durably recorded.
- Keep minimal delivered-capture records without automatic expiry, separately
  from note contents. Their identity/validation data must recognize a matching
  retry after an ordinary restart even when the note is renamed, moved,
  processed or deleted. Neither vault search nor an intent record alone proves
  completed publication.

### D6 — Delivery states, retries and uncertain outcomes

- Before confirmed delivery, expose waiting, processing or an error with its
  reason and appropriate action. Queue entries show capture time, optional
  category, text composition and a short identifying label from the comment
  or source title. There is no full-content browser/editor or delivered history.
- Backend unavailability leaves captures waiting. Retry transient failures
  automatically with increasing intervals capped at a maximum. Define concrete
  intervals, polling and classification before scheduling implementation; no
  age/attempt limit may discard accepted captures. Opening the app resumes its
  queue, but desktop delivery must also run while the UI is closed.
- Show intervention-required errors in the queue and allow retry after their
  cause is fixed. Examples include unsupported versions and identity conflict;
  storage errors must preserve data until the underlying condition is repaired.
  Delivery problems do not produce system notifications.
- After a lost backend response query status first. A delivered response permits
  cleanup; an unfinished capture continues with the same identity/data. A lost
  response does not itself authorize publication of another note.
- A crash between visible note publication and durable receipt may leave an
  uncertain outcome, especially if the owner moves/deletes the note before
  recovery. If the outcome cannot be established, retain the complete client
  copy, block publication/acknowledgment for that capture and request owner
  verification. Other captures continue normally.
- Offer two explicit uncertain-outcome actions: confirm prior delivery, which
  records delivery and permits cleanup; or authorize another publication
  attempt for the same ID after checking the result. Neither automatic nor
  ordinary manual retry can bypass that decision. Persist resolution and its
  recovery semantics; do not merely change a UI flag.
- After confirmed delivery, remove the queue entry and its local data silently,
  without requiring an open UI or acknowledgment by the owner. Cleanup itself
  must recover after interruption without triggering republication.
- There is no fixed background-delivery deadline or guaranteed UI/save latency.
  Measure the installed tool and address observed usability/resource problems;
  old plugin timings are not acceptance thresholds for the new implementation.

### D7 — Deployment, access and migration

- Use the owner's existing Linux workstation and existing local Inbox as the
  initial backend deployment; it may remain the final host. Do not create a
  second server vault or require an always-available independent machine.
- Client service and backend remain separate responsibilities even on the
  same workstation. Run unprivileged, supervised user services after login;
  before-login startup and changes to sleep/unlock behavior are not required.
  The queue absorbs backend sleep, shutdown or unavailability. UI starts only
  on demand, and service supervision must restore headless work after failure.
- Tailscale owns authorization and device revocation. Verify effective network
  exposure, permitted/denied access and certificate configuration. Do not add
  application-specific client keys, a separate revocation system or a
  trust-all TLS bypass. Local protocol access controls are a separate boundary.
- Permit backend reads of the vault but restrict writes to the configured Inbox
  and owned service directories. Select and verify the enforcement mechanism
  before deployment. Keep configuration, machine paths and credentials external.
- Ship desktop UI and service together with their owned Java runtime, service
  definition and shell/menu integration. Treat runtime updates as application
  updates. Validate the actual target-built distributable artifact.
- Keep the existing plugin working until the replacement has passed its
  installation checks. At cutover replace the QML form and Python direct-Inbox
  writer with thin integration opening Compose and the new backend path. The
  retained old plugin is a temporary migration safeguard, not an alternative
  path for accepted production captures after cutover.
- Document installation/configuration, status/log inspection, start/restart,
  reinstallation and uninstall/data-retention behavior. Verify same-version
  reinstallation while preserving client queues and backend receipt state.
  Check real upgrades/migrations when a previous new-system version exists;
  a first release cannot claim an unperformed upgrade passed.
- Service restoration with intact storage within one day is acceptable.
  Dedicated capture backups and content restoration after server disk loss are
  not stage-1 requirements; the owner accepts possible loss of unprocessed
  material after that loss. Ordinary crash/restart durability remains mandatory.
- Start with existing resources. New hardware or hosting expenditure needs
  separate owner approval. Do not change downstream vault synchronization.

## Testing Decisions

### Owner-confirmed verification boundaries

The owner confirmed the following three verification boundaries before
publication of this specification.

Use the highest practical public boundary and assert externally observable
behavior. Do not mirror SQL statements, private class layouts or call order.

1. **Primary vertical boundary: the client service's loopback interface.**
   Submit a capture as the UI would; query the queue/outcome, run the real common
   core with real SQLite and a real backend process, inspect the resulting Inbox
   note and verify eventual queue cleanup. Use temporary configuration and an
   isolated test Inbox. This is the principal automated product test path.
2. **Backend HTTPS boundary for protocol cases.** Exercise mismatched IDs,
   unsupported versions, concurrent retries, status/receipt behavior and explicit
   uncertainty resolution directly when the normal UI cannot generate them.
   Use the real backend store and filesystem; share fixtures with the primary
   path. Do not replace delivery acceptance with mocked HTTP responses.
3. **Installed Omarchy interaction and lifecycle boundary.** Verify actual
   Chromium/Zotero selection, Compose form/queue, draft behavior, source return,
   startup/supervision and the bundled artifact on the real workstation. These
   checks cover OS behavior an API harness cannot establish; owner practical
   review remains mandatory.

These are complementary views of the same vertical flow, not separate test
interfaces for every module. Introduce a lower-level seam only when a specific
failure cannot be exercised meaningfully at these boundaries. Fault controls
and controllable time belong to the test harness and platform ports, not new
product-facing controls. Kill/restart actual processes at known persistence
boundaries; do not claim a process-kill test proves physical power-loss behavior.

### Required scenarios and observable outcomes

| ID | Scenario | Required evidence / outcome |
| --- | --- | --- |
| A01 | Direct input and Chromium/Zotero selection | Exact Unicode/multiline passage and comment remain separate through the saved note; source-only and comment-only input work; missing/manual context is represented honestly. |
| A02 | Empty input and optional category | Empty capture is rejected; omitted category and each of six categories work; category applies to the complete capture. |
| A03 | Draft dismiss/resume/replacement | In-memory draft resumes; replacement warns and is explicit; no automatic merge; restart clears the draft without affecting saved captures. |
| A04 | Local save success/failure | Success appears only after durable ownership, closes the form and returns correctly; disk-full/permission/service-discovery/access failures preserve editable input and do not show false success. |
| A05 | Identity, time and text fidelity | New identical saves produce distinct captures; retry preserves identity/content/category; device date/offset and exact wording survive delayed delivery across backend timezone/date changes. |
| A06 | Local-save response loss and repeated submission | Repeated action while saving or retrying an ambiguous local-save response does not turn one submission into two accepted captures. Verify recovery through the defined public local protocol. |
| A07 | Client save/commit crashes | Interrupt before durable commit, after commit before response, and after acknowledgment; all acknowledged captures recover exactly once and no incomplete write is acknowledged. |
| A08 | Offline backlog and independent work | Save with backend stopped/asleep/unreachable; close UI, restart services, reconnect and automatically deliver; a failing capture does not block healthy captures; pending data is not evicted or expired. |
| A09 | Single owner and UI lifetime | Concurrent client-service starts leave one effective queue owner; closing/reopening Compose does not stop scheduling or change capture identity; supervised recovery resumes saved work. |
| A10 | Version/conflict/concurrent retry | Unsupported version and same-ID changed data are explicit errors without overwrite or client loss; concurrent matching retries result in one note and one durable outcome. |
| A11 | Backend storage/publication errors | Disk-full/permissions, collision with an existing note and process death do not overwrite owner data, acknowledge undelivered captures or discard pending copies; repair permits appropriate retry. |
| A12 | Backend acceptance without connection | After durable intake, disconnect or terminate the client and verify backend processing completes independently; normal cleanup follows when the client later obtains confirmation. |
| A13 | Lost response after durable receipt | Kill/drop the response after receipt commit; restart both services, query status and recover prior delivery without a new note, including after rename/move/processing/deletion. |
| A14 | Publication/receipt boundaries | Inject failure before visible publication, after publication before receipt, and after receipt before response. Verify recovery distinguishes known completion from uncertainty; an intent alone cannot establish delivery. |
| A15 | Uncertain publication and owner resolution | With the published note also moved/deleted before recovery, retain the capture and block ordinary retries; exercise both explicit owner actions and restart around their persistence boundaries; other captures continue. |
| A16 | Confirmation and cleanup interruption | Backend acceptance alone never triggers cleanup; confirmed delivery cleans queue/data with UI closed. Interrupt cleanup and recover it without republication, notifications or delivered history. |
| A17 | Network and write boundaries | Test valid HTTPS, certificate failures, allowed and denied Tailscale access, effective listener exposure and backend write restrictions; errors preserve queued captures. |
| A18 | Actual build and portability | Android compilation of selected common core/storage dependencies with compatible APIs/bytecode passes before stabilization; production Compose and bundled-runtime artifacts build on target. No desktop JDBC/JVM artifact is treated as an Android app. |
| A19 | Installed operation and reinstallation | Login starts supervised headless services without UI. Accumulate offline captures, stop components, reinstall the same version retaining queue/receipts, restart and deliver without loss/duplicates. Document uninstall retention and any required owner action. |
| A20 | Cutover and owner use | The old path remains until replacement works; installed capture uses the backend, passes browser/reader and queue interaction review and creates notes in the real Inbox. Owner explicitly accepts practical usability. |
| A21 | Workflow review | After practical stage-1 use, record useful result, owner attention, decision rework and whether issues/docs preserved understanding; agree practices to keep/change/remove before stage 2, with no preset minimum days/capture count. |

Run destructive storage and fault injection against controlled test storage and
synthetic captures, using production components. Then verify the installed real
backend/Inbox path with safe representative captures. Do not fill or damage the
owner's real filesystem merely to demonstrate storage failure.

### Coverage, prior art and evidence

- The primary path covers common validation/state/retry orchestration, client
  storage, the local adapter, transport and backend publication together.
  Backend-boundary tests cover adversarial protocol and publication cases;
  installed checks cover UI and native integration. Android compilation is a
  separate build gate, not Android device acceptance.
- Existing Python helper tests provide prior scenarios for literal text,
  temporary external configuration, collision-safe creation, concurrent matching
  requests, conflicts and preserving owner-edited/moved notes. They exercise a
  different direct-writer implementation and cannot certify the new queue or
  receipts. Port applicable behavioral cases rather than private helper calls.
- Existing JavaScript and shell-driven QML/input checks provide prior scenarios
  for optional categories, multiline entry, form interaction and source fidelity.
  Their context-date and legacy rendering expectations are superseded by the
  accepted lifecycle; they must not reintroduce that behavior into Compose.
- The retained Kotlin research supplies examples of real HTTPS/status exchange,
  lost acknowledgment after a receipt and uncertainty before a receipt. Its
  disposable Inbox, explicit drain calls, isolated SSH forwarding and Java/Swing
  lifecycle demonstrations are not production scheduling, deployment or Compose
  acceptance. Reproduce applicable cases on the selected implementation.
- Record criterion ID, artifact/build version, platform, preconditions,
  repeatable steps, expected/observed results and sanitized evidence. Mark
  unperformed checks explicitly. Keep private captures/configuration outside
  published artifacts. Tests assert public behavior; deterministic fault
  positioning is permitted to expose otherwise unrepeatable recovery edges.
- Stage completion requires passing applicable technical gates and explicit
  owner acceptance of the installed result. Run relevant checks for each
  implementation slice and the integrated set before accepting stage 1.

## Out of Scope

- Original file attachments, file selection/upload/streaming, external-original
  staging/cleanup and their numeric limits; these are mandatory stage-2 work.
- Recording, playback, speech recognition, recognition-provider selection and
  post-delivery transcription; these are mandatory stage-3 work.
- Usable Android/macOS clients, real-device Android lifecycle/Share and macOS
  Swift Share/signing/agent acceptance; these belong to stages 4/5. The early
  Android compilation check remains in scope for stage 1.
- A system-wide Share mechanism from arbitrary applications. Optional separate
  research may investigate a built-in Omarchy route or spike a global entry
  into Idea Capture. It does not block stage 1, replace the required
  Chromium/Zotero selected-text path or automatically expand accepted scope.
- A general multi-destination Share broker, guaranteed automatic metadata from
  arbitrary applications, OCR, document/file content extraction or interpretation.
- Post-save capture editing/cancellation, full-content queue browsing, delivered
  history, delivery-success notifications and durable unsaved drafts.
- Separate thought/context dates, automatic task acceptance, daily-note creation
  or daily linking. Old plugin behaviors do not override the approved lifecycle.
- Selecting or expanding model-generated note titles as a new product feature;
  note naming must remain Inbox-compatible and must not rewrite original input
  or add a model dependency to durable save/delivery.
- A dedicated always-on host, automatic failover, startup before login,
  application-specific client-key/revocation management, a multi-user service,
  dedicated capture backup/content restore after server disk loss or guaranteed
  background-delivery/capture-latency deadlines.
- Changes to downstream synchronization or subsequent vault processing.
- Production implementation or deployment merely by publishing this spec,
  commits/pushes without a separate owner request, and detailed implementation
  tickets for later stages during this first-stage specification.

## Further Notes

### Accepted sources and precedence

- [Project planning map](https://github.com/nergal-perm/idea-capture/issues/1)
  indexes the decisions. The
  [accepted implementation roadmap](https://github.com/nergal-perm/idea-capture/issues/11#issuecomment-6895474804)
  sets stage scope, work sequence, gates and optional research separation.
- The [coarse route](https://github.com/nergal-perm/idea-capture/issues/12#issuecomment-6855308010)
  fixes stage order and progressive elaboration; later decisions refine its
  original delivery-feedback and speech wording.
- The [Inbox contract findings](https://github.com/nergal-perm/idea-capture/issues/3#issuecomment-6849809429),
  [server/operating decision](https://github.com/nergal-perm/idea-capture/issues/4#issuecomment-6855942629),
  [capture lifecycle](https://github.com/nergal-perm/idea-capture/issues/5#issuecomment-6877534664),
  [delivery contract](https://github.com/nergal-perm/idea-capture/issues/7#issuecomment-6877947380),
  [interaction decision](https://github.com/nergal-perm/idea-capture/issues/9#issuecomment-6880190310)
  and [technology boundaries](https://github.com/nergal-perm/idea-capture/issues/10#issuecomment-6883781978)
  supply the stage-1 behavior and architectural constraints. Use the project
  glossary and applicable workstation, receipt, common-core and SQLite ADRs.
- [Research suitability with conditions](https://github.com/nergal-perm/idea-capture/issues/13#issuecomment-6883520262)
  supplies evidence and carried checks, not a passed product gate.
- The owner explicitly reconfirmed the whole installed text-tool boundary,
  including source intake, service/backend, recovery, installation and workflow
  review, while requesting this first-stage spec.

### Traceability into acceptance

| Source / decision group | Spec decisions | Acceptance scenarios |
| --- | --- | --- |
| Inbox contract and immutable lifecycle | D1, D3, D5 | A01–A07, A10, A13, A20 |
| Capture/queue interaction | D3, D6 | A01–A06, A09, A15–A16, A20 |
| Durable delivery and uncertainty | D4–D6 | A06–A16 |
| Workstation, access and operation | D7 | A08–A09, A17, A19–A20 |
| Selected stack and research follow-through | D2, D4–D7 | A07, A09–A19 |
| Roadmap stage-1 gates and workflow review | D1–D7 | A01–A21 |

### Implementation choices to resolve at their agreed gates

Do not mistake open technical choices for silently approved concrete designs.
They are bounded engineering work, not reasons to drop accepted behavior:

| Choice | Required decision point |
| --- | --- |
| Exact dependencies, build wiring, SQL tooling/drivers and Android API/bytecode targets | Compatibility/build work before shared-module stabilization |
| Local discovery/access and ambiguous-save protocol, database schema, migrations and crash recovery | Before implementing affected client storage/protocol |
| Numeric retry/poll intervals, scheduling and error classification | Before implementing client scheduling; test with controllable time |
| Backend endpoints/encodings, note identity/naming details, publication/recovery and durable resolution algorithm | Before implementing the affected delivery/publication contract |
| HTTPS certificate setup, listener exposure and write-restriction mechanism | Before deployment and access-control acceptance |
| Concrete Chromium/Zotero selected-text integration and available payloads | Before finalizing source intake; verify on actual applications |
| Package, service, configuration, reinstallation and uninstall commands | Before cutover/installed acceptance |

The roadmap's four stage-1 work units are execution ordering, not a requirement
to publish four layer-only implementation tickets. Subsequent ticketing should
produce independently verifiable vertical slices and retain compatibility and
acceptance prerequisites. Later-stage implementation details remain deferred.

No calendar dates are set. The owner confirmed the verification boundaries and
authorized publication as a first-stage build spec with the ready-for-agent
label. That label does not report passing implementation or owner-acceptance
checks; there is no claim that the new production components have been
implemented.
