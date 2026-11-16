# Installed Linux distribution

The target Linux app image includes Compose UI, the independent client owner and backend, and the application-owned Java runtime. Python 3 and systemd user services are platform dependencies. Chromium integration additionally uses Hyprland and wl-clipboard. Java updates ship with application releases; no separately installed Java is needed at runtime.

Build with the documented external JDK21/Android SDK, then assemble the installation directory:

```sh
./gradlew :desktop:createDistributable -PideaCapture.packagingJavaHome=/path/to/corrected-jdk
python scripts/package-linux.py
python build/idea-capture-linux/tools/manage-linux.py install
```

Keep the compiler/jlink JDK 21 separate from the `jpackage` tool when necessary. `ideaCapture.packagingJavaHome` selects only the packaging tasks, after Compose configures them, and is an explicit Gradle input so changing it invalidates the package task. It does not change bytecode targets or the bundled runtime. For issue 29, Arch OpenJDK 27's `jpackage` produced the corrected launcher with the existing 21.0.13 runtime; the observed Arch 21.0.13 packaging launcher contains the teardown logger defect. Verify the actual tool/artifact rather than assuming every distribution of a given Java version has the same patches. See the [launcher analysis](jpackage-launcher-crash-analysis.md).

Before replacing any existing package output, `package-linux.py` runs `check-launcher-exit.py` against the app image with isolated state. It checks invalid application input and invalid JVM options for the expected errors and native-abort diagnostics: a helper can abort while the public launcher still returns the expected code. Run `python scripts/check-launcher-exit.py /path/to/app/bin/IdeaCapture --native` on an unlocked Omarchy desktop to additionally check cold UI launch, forwarding and one effective UI owner. The native draft campaign covers actual window transitions, ordinary Quit and UI-closed delivery; a successful gate alone does not establish those behaviors.

The package's manifest verifies every included file before service interruption. Releases are content-addressed beneath `$XDG_DATA_HOME/idea-capture/releases` (fallback `~/.local/share`), and an atomic `current` symlink selects one release. Stable commands are installed in `~/.local/bin`: `idea-capture`, `idea-capture-chromium`, and `idea-capture-zotero`. Keep that directory on PATH. Plain `idea-capture` opens the queue; `idea-capture --capture` opens fast entry and best-effort retains only the validated active Hyprland window/PID for return. Explicit return arguments and service/backend/source modes are left unchanged; opening from the application's own queue does not target its hidden window. The package includes `sources/omarchy-menu-entry.json` for that later cutover; installation does not apply it. The content-addressed release also includes `sources/omarchy-plugin/{manifest.json,Capture.qml}`; final authorized cutover uses `omarchy-cutover` to rotate the scan-entry pathname to the concrete immutable release (see below), then updates the existing capture menu action and adds the related copied-Chromium-selection and queue actions, preserving all unrelated entries/keybindings. Preserve the previous link/menu externally and preserve any old unsaved draft before hot reload. Repository checkouts are not runtime dependencies. All nested assets, including the plugin manifest, are integrity-checked. Source adapters are installed assets; installing the Zotero XPI through Tools → Plugins is a separate explicit action. No personal Zotero profile is edited by this installer.

Configuration is a private `$XDG_CONFIG_HOME/idea-capture/stage1.json`; the legacy `config.toml` remains intact. Client state defaults to `$XDG_STATE_HOME/idea-capture`, backend receipts to its `backend` subdirectory. Neither configuration nor SQLite DB/WAL/SHM files live in replaceable releases. Never delete sidecars to repair a database. Stop both services before permission repair or backup, and retain the complete storage directories.

Use the installed management command through the current release, or the original package's `tools/manage-linux.py`. Configure neutral absolute paths and the normal verified HTTPS backend URL (including on the backend workstation):

```sh
MANAGER="$HOME/.local/share/idea-capture/current/tools/manage-linux.py"
python "$MANAGER" configure --vault /path/to/vault --inbox /path/to/vault/Inbox --backend-url https://workstation.example.ts.net:8443
python "$MANAGER" start
python "$MANAGER" status
python "$MANAGER" logs
python "$MANAGER" restart
python "$MANAGER" stop
idea-capture --capture
idea-capture
```

`start` enables distinct `idea-capture-client.service` and `idea-capture-backend.service` under the user manager's `default.target`, then starts them. They run as the logged-in owner with restart-on-failure; UI is requested separately and is never enabled at login. No startup before login, logout/reboot, sleep or unlock changes are required. The backend listens only on loopback; HTTPS termination and tailnet access control are configured and verified separately. Without a backend URL the client safely queues locally; this is useful during deployment preparation and is not online delivery acceptance.

The backend service uses `ProtectSystem=strict`, `ProtectHome=read-only`, `ReadOnlyPaths=/run/user`, `NoNewPrivileges=yes`, and exactly the concrete writable Inbox/backend-state paths. JVM temporary extraction lives in backend-owned state. The explicit home and runtime protections are required on the observed user-service topology: `ProtectSystem=strict` alone left those mounts writable. Verify direct write confinement in the exact backend namespace after installation; do not infer it from unit declarations. Same-user IPC and kernel API filesystems are outside this direct filesystem-write restriction. See the [deployed access and recovery procedure](deployed-access.md).

Reinstall the same version by rerunning `install --package /path/to/package`, then `restart` if services were stopped. It verifies the package before switching, preserves queued captures and permanent backend receipts, and restarts previously active services. Invalid packages leave the previous installation intact. If the UI is running, preserve its draft and use **Quit application** in the queue before replacement; the installer checks and holds the real UI owner's POSIX lock rather than killing processes. Stop both services before `configure`, then restart to apply the change. `IDEA_CAPTURE_BIN_DIR` and the standard XDG config/data/state variables permit fully isolated fixture installs while leaving HOME unchanged.

```sh
python /path/to/package/tools/manage-linux.py install --package /path/to/package
python "$MANAGER" restart
python "$MANAGER" uninstall
```

Uninstall disables/stops only the two owned units and removes their command/menu entry points and `current` link. It retains all releases, configuration, pending captures, SQLite sidecars and permanent receipts. Reinstall and `start` restore service using intact storage; this can be done immediately, within the one-day recovery objective. No dedicated storage-loss restoration is promised. Deliberate complete data removal is a separate owner action, never an uninstall default.

If the original package directory is unavailable after uninstall, select the matching retained release and use its own management script; this does not require the repository or build tools:

```sh
ls "$HOME/.local/share/idea-capture/releases"
CAPTURE_RELEASE="$HOME/.local/share/idea-capture/releases/0.1.0-MANIFEST_PREFIX"
python "$CAPTURE_RELEASE/tools/manage-linux.py" install --package "$CAPTURE_RELEASE"
python "$CAPTURE_RELEASE/tools/manage-linux.py" start
```

Previous development artifacts may contain accepted schema1/2 captures. The current client migrates through schema4 transactionally and refuses unsupported/corrupt stores without resetting them. Before changing versions, preserve an external complete copy with services stopped and retain the previous release. A first installed-release version upgrade has not yet occurred; only explicitly recorded migration fixtures and same-version reinstallation count as observed evidence.

## Verification boundaries

The installation check uses an isolated config/data/state/bin tree and starts the actual installed launcher. The workstation service campaign refuses existing exact unit names, requires explicit isolated mutable paths, links its units only into the runtime user manager, and removes those exact links afterward. Run this campaign before the production units exist. It uses a fixture CA/proxy and synthetic Inbox, tests real SIGKILL supervision, one effective queue owner, an invalid package with accepted offline captures, and same-version reinstallation followed by exactly-once delivery and permanent-receipt reconciliation after note deletion.

```sh
python scripts/check-installed-release.py build/idea-capture-linux
CAPTURE_FIXTURE="$(mktemp -d)"
XDG_CONFIG_HOME="$CAPTURE_FIXTURE/config" XDG_DATA_HOME="$CAPTURE_FIXTURE/data" XDG_STATE_HOME="$CAPTURE_FIXTURE/state" IDEA_CAPTURE_BIN_DIR="$CAPTURE_FIXTURE/bin" python scripts/check-installed-services.py build/idea-capture-linux "$CAPTURE_FIXTURE"
```

`IDEA_CAPTURE_CHECK_UI=1` additionally opens the empty fixture queue, observes bounded launcher acceptance, verifies refusal to replace a live UI owner, and terminates only that exact synthetic owner before checking the independent services. Coordinate desktop focus before this check. It never terminates a real author's draft. The schema migration campaign accepts the current installed app executable followed by actual previous schema1 and schema2 executables; it verifies original accepted descriptions after migration/restart and unsupported-version refusal followed by repair of only the synthetic version fixture.

Enabled `default.target` links and headless service startup in an existing login establish the installed startup wiring. They do not establish an observed fresh-login cycle. The pending manual observation, if not already separately recorded, is: preserve all drafts, perform an ordinary owner-controlled logout/login, then run `systemctl --user is-active idea-capture-client.service idea-capture-backend.service` before requesting UI. No automated test logs out or reboots the owner, or changes sleep/unlock behavior.

## Omarchy cutover

Preserve the old unsaved QML draft first: closed/hidden plugin status cannot establish that it is empty. Stop the Compose UI with its explicit Quit application action after preserving that draft too. The manager acquires the same UI owner lock as installation. The owner’s explicit authorization to replace the legacy route remains a separate precondition from these technical checks.

After installing a verified package, run the manager from the installed release. Substitute the actual exact previous scan-entry basename on the first call:

```sh
python3 "$HOME/.local/share/idea-capture/current/tools/manage-linux.py" omarchy-cutover --previous-entry eugene.daily-capture
```

With nondefault XDG locations, use the installed `$XDG_DATA_HOME/idea-capture/current/tools/manage-linux.py` and matching environment. The shell normally scans `$HOME/.config/omarchy/plugins`; `--plugins-dir` supports an explicitly configured scan root. Later updates use `omarchy-cutover` without `--previous-entry`, reading the exact owned entry/source from `$XDG_STATE_HOME/idea-capture/omarchy-entry.json`. Installation alone deliberately does not rotate a shell entry. Keep referenced release directories and rollback backups until no longer needed.

The command verifies the complete package and validates its concrete plugin source with `omarchy plugin validate`. The validator rejects top-level symlinks, while the registry accepts a generation-named link with the unchanged public manifest ID. It refuses any other discoverable entry with that ID. The new scan basename includes the complete package-manifest SHA-256 and points directly at the resolved release source. Changing QML assets requires a new package identity/path: the measured runtime retained old implementation bytes when only an unchanged symlink’s target changed. The precise internal cache mechanism is unknown; neither global cache clearing nor a shell restart is required by the successful isolated proof.

Before activation it creates a private durable `omarchy-backup-*` directory under the application state directory, materializes the previous source, copies existing shell/menu files and records the original entry metadata. Only the exact owned scan entry is retired there. It then rescans and polls actual public `eugene.daily-capture status` for closed, idle `writeMode=backend`, rather than trusting registry freshness or rescan completion. The command prints the backup path on success. On failure it restores the previous pathname to the frozen source, retains the original entry and backups, requests rescan and exits nonzero. Independently inspect public status after any rollback; rollback readiness is not claimed by an exit code.

Apply the packaged menu actions only after the backend status is confirmed, preserving unrelated entries/keybindings. The manager backs up menu/settings but never edits them. For a later manual rollback, preserve drafts first, retire the exact new generation link outside the scan root, recreate the previous scan basename as a link to that transaction’s `source` backup, rescan and verify the legacy mode. Restore menu bytes from that same transaction only if they were changed separately. Record the current receipt/source consistently before a later update; external entry changes intentionally fail ownership checks.
