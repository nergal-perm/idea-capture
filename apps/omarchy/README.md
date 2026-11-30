# Idea Capture for Omarchy

The Omarchy entry opens the installed Compose capture form. The separate main application opens the delivery queue. Saving, retry, publication and permanent delivery receipts belong to the headless client and shared backend; this plugin has no direct Inbox writer or draft storage.

Install the [owned-runtime Linux distribution](../../docs/development/installed-linux.md) first and verify the replacement route before cutting over. The package includes this thin plugin under `sources/omarchy-plugin`. At final authorized cutover, preserve the old QML draft, back up the existing plugin link/menu externally, then run the installed manager’s `omarchy-cutover` command described below. It rotates the filesystem scan-entry name while keeping public manifest/IPC ID `eugene.daily-capture` and the existing menu key, so unrelated configuration survives. Do not point the production plugin at a mutable repository checkout.

The menu action is `idea-capture --capture`; plain `idea-capture` opens the queue. The compatibility `omarchy-shell shell summon eugene.daily-capture '{}'` also opens Compose. Old calendar payload dates are ignored: the actual save assigns capture time, and there is no separate context date. The installed direct-entry adapter obtains only validated active Hyprland window/PID metadata for caller return. It does not read source text or the clipboard. Existing drafts and incoming source conflict handling remain owned by Compose.

The **Capture copied Chromium selection** menu action uses stable `idea-capture-chromium`; **Idea Capture queue** opens the queue. The Chromium command accepts an immediately preceding ordinary Copy while Chromium remains the active source. Zotero uses the reviewed reader XPI and stable `idea-capture-zotero` helper. See the [Chromium](../../docs/development/chromium-source.md) and [Zotero](../../docs/development/zotero-source.md) instructions. Legacy TOML configuration is retained externally for rollback; production configuration is the installed `stage1.json`.

## Send to Agent Factory

On Linux, the Compose capture form offers **Отправить в Фабрику**. It sends the entered comment, source text and available source context as UTF-8 to `agent-factory capture` on stdin. Install the separate Agent Factory CLI on the desktop process's `PATH`. A successful local capture closes the form immediately. If the command fails, the form retains the draft and shows an error.

## Validation

```sh
python3 -m unittest apps/omarchy/test_integration.py -v
python3 -m unittest scripts/test_direct_entry.py -v
omarchy plugin validate apps/omarchy
```

Run the tests from the repository root. The QML check uses an offscreen, isolated shell and a recorder at the OS command boundary; it proves entry plumbing and absence of direct writing, not a saved capture or delivery. Actual backend/Inbox and owner interaction evidence are recorded in the [acceptance worksheet](../../docs/development/stage1-acceptance.md). The removed legacy implementation and its obsolete context-date/direct-write tests remain in Git history.

## Applying changed QML to a running shell

The installed runtime can create a new object from old QML when a plugin source URL is reused, even after the registry scan completes. The sufficient measured fix is a new scanned directory pathname; the internal cache type is not established. Renaming only the QML filename behind the same replaced symlink failed on the measured runtime. A successful rescan is not readiness evidence.

After preserving any legacy draft and installing the release, use the installed manager (see [Linux lifecycle](../../docs/development/installed-linux.md#omarchy-cutover)). The first call requires the exact previous filesystem entry basename, commonly `eugene.daily-capture`. Later calls use the owned receipt. The generation entry points directly to the immutable installed release, never through mutable `current` or a checkout. Run the command after each package update that should change the shell assets; ordinary installation leaves the current shell entry in place until this explicit step.

The command validates the concrete source directory, freezes the previous source and backs up shell/menu files outside the scanned namespace, retires only the exact previous entry, activates a package-digest generation name, rescans, and polls the public IPC for closed/idle backend mode. It refuses duplicate public IDs, changed ownership and a running Compose UI. A failed cutover restores the old pathname to its frozen source and requests a rescan; the caller must verify the restored public status. It does not change menu, settings, keybindings or backend services. Menu application remains the separately coordinated cutover step.

Replay the affected installed loader without contacting the owner shell:

```sh
python3 scripts/check-omarchy-reload.py same-url --candidate # expected failure on affected runtime
python3 scripts/check-omarchy-reload.py deploy
python3 scripts/check-omarchy-reload.py rollback
python3 -m unittest scripts/test_omarchy_cutover.py
```

The replay copies the installed registry and extracts loader functions/model verbatim, uses isolated XDG directories and explicit fixture PID IPC, and removes its process/files afterward. It requires local Quickshell/Omarchy and Unix socket access. `deploy` runs the real deployment CLI with a neutral package fixture containing byte-exact candidate QML; `rollback` forces a readiness failure. This does not certify a future live cutover or practical owner acceptance.
