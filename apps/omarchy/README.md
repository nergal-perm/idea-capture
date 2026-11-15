# Idea Capture for Omarchy

The Omarchy entry opens the installed Compose capture form. The separate main application opens the delivery queue. Saving, retry, publication and permanent delivery receipts belong to the headless client and shared backend; this plugin has no direct Inbox writer or draft storage.

Install the [owned-runtime Linux distribution](../../docs/development/installed-linux.md) first and verify the replacement route before cutting over. The package includes this thin plugin under `sources/omarchy-plugin`. At final authorized cutover, preserve the old QML draft, back up the existing plugin link/menu externally, then point the existing `eugene.daily-capture` user plugin link at the installed `current/sources/omarchy-plugin`. Keep the legacy ID and existing menu key so unrelated configuration survives. Do not point the production plugin at a mutable repository checkout.

The menu action is `idea-capture --capture`; plain `idea-capture` opens the queue. The compatibility `omarchy-shell shell summon eugene.daily-capture '{}'` also opens Compose. Old calendar payload dates are ignored: the actual save assigns capture time, and there is no separate context date. The installed direct-entry adapter obtains only validated active Hyprland window/PID metadata for caller return. It does not read source text or the clipboard. Existing drafts and incoming source conflict handling remain owned by Compose.

The **Capture copied Chromium selection** menu action uses stable `idea-capture-chromium`; **Idea Capture queue** opens the queue. The Chromium command accepts an immediately preceding ordinary Copy while Chromium remains the active source. Zotero uses the reviewed reader XPI and stable `idea-capture-zotero` helper. See the [Chromium](../../docs/development/chromium-source.md) and [Zotero](../../docs/development/zotero-source.md) instructions. Legacy TOML configuration is retained externally for rollback; production configuration is the installed `stage1.json`.

## Validation

```sh
python3 -m unittest apps/omarchy/test_integration.py -v
python3 -m unittest scripts/test_direct_entry.py -v
omarchy plugin validate apps/omarchy
```

Run the tests from the repository root. The QML check uses an offscreen, isolated shell and a recorder at the OS command boundary; it proves entry plumbing and absence of direct writing, not a saved capture or delivery. Actual backend/Inbox and owner interaction evidence are recorded in the [acceptance worksheet](../../docs/development/stage1-acceptance.md). The removed legacy implementation and its obsolete context-date/direct-write tests remain in Git history.
