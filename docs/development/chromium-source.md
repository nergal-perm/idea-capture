# Chromium selected text on Omarchy

The separate development entry point is `python3 scripts/capture-chromium.py --launcher /path/to/IdeaCapture/bin/IdeaCapture`. Invoke it from a command shortcut while the originating Chromium window remains focused, immediately after ordinary Copy (Ctrl+C) of the desired passage. This ticket does not install a shortcut or change the existing plugin/menu. Installation and the final owner workflow belong to the cutover ticket. Running the command in a focused terminal is rejected: the browser window must be the active origin when the entry point starts.

The supported route uses Chromium's Wayland clipboard offer, not universal Share, OCR, a browser extension or browser-profile scraping. The adapter reads `text/plain` bytes with `wl-paste --no-newline`; it does not trim, normalize newlines, parse HTML or replace a passage with page content/title/URL. It transfers JSON `SourceMaterial` through the application's stdin, with the originating compositor window address/PID in separate arguments. No selected text appears in process arguments or an adapter draft file. Native reads have a five-second timeout and retain all selected text without a fixed text-size ceiling. Dependencies are Python 3, wl-clipboard, Hyprland `hyprctl`, `pgrep`.

Chromium's optional `chromium/x-source-url` offer supplies a raw UTF-8 URI. The adapter accepts that context when usable, and records `Chromium` as the received application. It never derives a page/book title from the window title, filename or markup. The form visibly identifies a missing title and a missing link when absent; either can be completed manually without blocking a source-only Save. The original comment and category remain separate form fields. Save uses the existing durable local service; the UI briefly shows local-save feedback and returns to the still-existing origin with matching address/PID. Save errors retain the form and do not produce successful return.

Copy must be performed immediately beforehand. Clipboard text cannot prove that it still represents the current visible selection: Copying in another application and later focusing Chromium can supply stale material. The adapter checks that plain text and active origin remain unchanged during intake, but clipboard offers are not atomic across MIME reads, and identical text copied from a different source can defeat that check. It deliberately does not infer selection ownership from a browser title. Inspect the received source/context before Save. There is no promise of exact original formatting: the contract preserves the plain-text bytes Chromium actually copies, and the measured fixture also matched its visible selected text exactly.

## Measured source payload

On the tested workstation, ordinary native Ctrl+C in a disposable Chromium 155 window copied exactly 44 UTF-8 bytes: two leading spaces, `Привет Ω 😀`, a newline, `Line two — café`, a newline and two trailing spaces. The document contained surrounding `WHOLE_PAGE_SENTINEL` and `NOT_SELECTED_SENTINEL` text; neither was copied. Offered MIME types included `text/plain`, UTF-8/text aliases, `text/html`, `chromium/x-source-url`, and an internal Chromium source token. The source URL was the synthetic fixture's `file:` URI encoded directly as UTF-8, without a trailing NUL or title. HTML/internal-token MIME is ignored. This establishes this native Chromium route, not every website, Chromium platform backend, browser or rich-text editor.

## Verification

Build the matching clients/backend and actual-form harness, then run the portable OS-boundary and actual-pipeline checks:

```sh
python3 scripts/test_capture_chromium.py
JAVA_HOME=/path/to/jdk-21 gradle :desktop:formHarnessClasspath :desktop:createDistributable :client-service:installDist :client-service:faultHarnessClasspath :backend:installDist --offline
JAVA_HOME=/path/to/jdk-21 python3 scripts/check-chromium-form.py
```

The first check substitutes only the public OS clipboard/window and executable boundaries and checks literal payload plus separate return arguments. The second drives the production adapter and actual Compose Save through real loopback/SQLite and a validating HTTPS proxy into the production backend and a temporary Inbox. It checks source-only and source-plus-comment/category, missing/manual title and exact bytes/provenance. Its default OS clipboard/window fixtures are synthetic; `IDEA_CAPTURE_CHROMIUM_NATIVE=1` instead consumes an already established synthetic native Copy while its disposable Chromium origin remains focused. It does not copy or read a personal browser profile.

For native verification, first preserve the entire current clipboard offer across all MIME formats in a process-memory Wayland source. Keep that restoration source alive after the test; never serialize the owner's clipboard. Open an isolated Chromium `--user-data-dir` with a synthetic HTML `<pre>` passage and surrounding sentinel text, select only the passage, verify its DOM selection, focus the exact owned address/PID, use native Ctrl+C, and compare `wl-paste --no-newline --type text/plain` bytes with the known 44-byte literal before any adapter input. Abort without printing content on a mismatch. While that browser stays alive and focused, run native mode above; run the packaged check below with the exact disposable profile path. Capture/inspect its own-window screenshot before supplying `verified-hits.json` with logical-relative title/Save coordinates in the evidence directory. The check verifies its browser PID/profile, refuses input under hyprlock, and only sends physical input to its own focused form.

```sh
IDEA_CAPTURE_CHROMIUM_NATIVE=1 JAVA_HOME=/path/to/jdk-21 python3 scripts/check-chromium-form.py
IDEA_CAPTURE_CHROMIUM_PROFILE=/temporary/disposable/profile IDEA_CAPTURE_NATIVE_EVIDENCE=/temporary/evidence JAVA_HOME=/path/to/jdk-21 python3 scripts/check-native-chromium.py
```

The native check floats/resizes/repositions only its owned form to make the controls visible, then first attempts Save with the local service stopped, checks the form still owns focus, restores the service, enters a manual title and saves exactly one source capture. It checks durable queue bytes and exact browser return. It does not exercise backend faults again; the actual-form HTTPS campaign covers delivery. Restore all original clipboard MIME formats before closing the browser; keep the memory restoration source alive and remove obsolete owned guards only after replacement ownership is established. Screenshots/evidence contain synthetic material only. No installed config, old plugin, live Inbox, production profile or owner practical acceptance is implied.
