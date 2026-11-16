# Linux jpackage launcher crash analysis

Incident date: 2026-11-16. Status: diagnosed native launcher failure; remediation and regression verification remain open. This report records the investigation of the 08:32:08 UTC+04 incident and does not constitute product acceptance.

## Conclusion

The immediate SIGABRT mechanism is a pure virtual function call from the bundled OpenJDK jpackage launcher's logger during shared-library teardown. Both inspected processes were exiting through `exit()` when `libapplauncher.so` attempted to log its `unload` message. The evidence strongly matches the logger lifetime defect addressed by OpenJDK JDK-8312488. It does not establish why the owner observed the queue window disappear or prove that every incoming source was accepted.

The affected package is version `0.1.0`, release identifier `0.1.0-7ac14b7d316318ff`, manifest SHA256 `7ac14b7d316318ff47cc1dfa2029c4d990b704908b5a62b074fad8d17e69e783`. Its bundled runtime reports Java `21.0.13`; launcher debug information identifies the OpenJDK source tree as `jdk21u-jdk-21.0.13-9`. Machine-specific installation paths and private payloads are intentionally omitted.

## Confirmed evidence

| Observation | Evidence and scope |
| --- | --- |
| Public launcher aborted | `coredumpctl info 60153` records SIGABRT at 08:32:08 UTC+04 with `--source-stdin --return-window <origin-address> --return-pid <origin-pid>`. |
| A child invocation also aborted | PID 60209 has the same arguments plus `--ui-owner`, the same timestamp and the same native failure stack. |
| Failure occurred during library teardown | GDB resolved `dcon()` at `LinuxLauncherLib.cpp:171`, logging `unload`, followed by `Logger::log()` at `Log.cpp:128`, `__cxa_pure_virtual`, `std::terminate()` and `abort()`. |
| Both inspected cores contained one thread | `info threads` and `thread apply all bt` showed only the terminating native thread in each core. No JVM worker stacks were available in these dumps. |
| Failures were repeated | The initial coredump inventory contained 13 IdeaCapture SIGABRT records between 08:17:15 and 08:32:08 that morning, including one development-build invocation. Only the two 08:32:08 cores were inspected in GDB; identical causes for all 13 have not been established. |
| Packaging timing was close | The installed release directory had an 08:17:12 timestamp. This is a correlation with the first recorded failure, not proof that this release introduced the defect. |
| A separate UI process survived | The UI discovery PID was 50001; a host process check confirmed it was still running, with a start time of 08:19:19. Both headless services were active. A window query returned no mapped client for that PID. |
| Resource exhaustion was unsupported | The kernel journal query found no OOM records in the current boot. At inspection, approximately 7.7 GiB RAM was available and swap had ample free capacity. These are inspection-time measurements. |

The essential stack, read from caller to failure, is:

```text
exit()
  -> dynamic loader finalization
  -> dcon()                         LinuxLauncherLib.cpp:171
  -> Logger::log("unload")          Log.cpp:128
  -> __cxa_pure_virtual
  -> std::terminate()
  -> abort()                        SIGABRT
```

GDB also identified static `nopLogAppender` and `standardLogAppender` objects in the bundled launcher's `app.cpp`. The matching upstream correction replaces these destructible static objects with storage and in-place construction so that a shared-library destructor cannot use an already destroyed log appender. The core establishes the pure virtual call and teardown location; the destroyed-appender explanation is a strongly supported interpretation rather than a direct observation of the earlier destruction event.

## Application lifecycle and remaining uncertainty

The public launcher intentionally starts an application-owned child, waits for the `IdeaCapture UI accepted` handshake and returns. A child marked `--ui-owner` either becomes the persistent UI owner or forwards the entry to an existing owner and returns. Therefore, a short-lived process reaching native teardown can be part of a successful application-level launch. A teardown crash can turn that otherwise successful return into an abnormal exit observed by adapters and the crash watcher.

This behavior is documented in [Desktop draft and launch lifecycle](desktop-draft-lifecycle.md) and implemented in [UiLauncher.kt](../../desktop/src/main/kotlin/org/ideacapture/desktop/UiLauncher.kt), [Main.kt](../../desktop/src/main/kotlin/org/ideacapture/desktop/Main.kt) and [UiOwner.kt](../../desktop/src/main/kotlin/org/ideacapture/desktop/UiOwner.kt).

The surviving owner makes forwarding a plausible explanation for the short-lived child, but no retained handshake trace proves that this specific source entry reached the owner. The inspected journal contained no direct stdout/stderr entries for the two crashed PIDs. The cores also do not distinguish successful application completion from an earlier handled failure that subsequently reached the same teardown bug.

The owner separately reported queue-window disappearance during Chromium capture and another crash notification during Zotero PDF capture. Those observations remain part of the open defect in [Owner testing follow-up](owner-testing-follow-up.md). A surviving process does not prove that its window remained visible, that its in-memory draft survived, or that the teardown defect explains the window disappearance. Successful note delivery alone must not close this lifecycle defect.

## Data impact

No loss of saved captures was demonstrated by this investigation. The client queue files remained present and both headless services were active, but queue integrity, individual save receipts and the affected source payload were not audited. The diagnosis therefore does not certify the delivery or durability of a particular capture.

Unsaved drafts are memory-only by design. UI acceptance is not a durable local Save. The two inspected crashes do not demonstrate death of the persistent UI owner, but they also provide no independent verification of its draft contents. Before retrying an uncertain source entry, inspect the existing form and relevant saved output to avoid accidental replacement or a duplicate author-initiated capture.

## Recommended correction

1. Verify the jpackage launcher sources and patches used by the packaging toolchain against [OpenJDK JDK-8312488, commit 78a8a99](https://github.com/openjdk/jdk/commit/78a8a99d990dcc0b77c096bb2ca2c1bb86462e3f). The observed binary has the static appender layout replaced by that correction; do not assume the reported Java version guarantees inclusion of the fix.
2. Rebuild the complete Linux application image with a packaging toolchain whose launcher includes the correction, or backport the correction into the launcher build used for this package. Confirm Compose/toolchain compatibility before choosing a replacement JDK. No particular replacement version or vendor has been verified in this investigation.
3. Produce and verify a new content-addressed release through the existing [Linux distribution workflow](installed-linux.md). Updating only the machine's default Java cannot replace the existing release's bundled `app/lib/libapplauncher.so`.
4. Preserve the separate UI owner, bounded readiness handshake and durable headless queue model. Suppressing SIGABRT notifications or ignoring abnormal launcher exits does not correct the teardown defect and could conceal a genuine launch failure.
5. Investigate queue-window disappearance as an additional lifecycle issue until a controlled observation connects it to a cause. Record the exact process role, window state, readiness outcome and source-entry result rather than treating PID survival as sufficient evidence.

## Verification required before closure

Use isolated state and synthetic source content for automated or native regression checks. Observe exit status as well as visible behavior; note delivery alone is insufficient.

- Exercise the packaged public launcher both without an existing UI owner and with one already running. Require the expected successful exit status after readiness and no new matching core dumps.
- Exercise source forwarding from the Chromium and Zotero entry routes while the queue is open, while a capture form is open and while the UI is hidden. Confirm one persistent owner, the expected window transition and correct source acceptance or explicit rejection.
- Preserve an unsaved draft and verify both incoming-source replacement choices. Confirm that a normal forwarding invocation neither terminates the owner nor silently clears the draft.
- Exercise ordinary Quit and invalid-input or rejected-launch paths. Require intentional nonzero statuses for actual errors without a secondary native SIGABRT during teardown.
- Verify that saved captures remain under the separate client service's ownership and that delivery continues with the UI closed. Keep this evidence separate from launch acceptance.
- Repeat the owner scenario that produced queue-window disappearance and obtain the owner's result before marking that observation resolved. Fresh-login acceptance remains a separate, previously deferred check.

## Reporting ownership and investigation hygiene

The demonstrated failure sits in the OpenJDK jpackage launcher bundled with IdeaCapture. The current evidence does not identify an Omarchy-owned cause, so an Omarchy upstream report is not warranted. Start remediation in IdeaCapture packaging; if a fully identified toolchain unexpectedly lacks an applicable correction, report the minimal reproducer and symbolized stack to the relevant JDK package maintainer or OpenJDK after checking existing reports. Do not attach full process cores or private source payloads.

The diagnosis made no application, service or desktop configuration changes. Temporary core copies extracted for GDB were removed. Notification muting was neither applied nor treated as a fix.
