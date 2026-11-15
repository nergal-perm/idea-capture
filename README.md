# Idea Capture

A personal tool for capturing source material and original thoughts into a
PersonalOS Inbox.

The agreed target includes native Android, macOS, and Linux (Omarchy) clients,
a durable local queue, delivery over Tailscale, and server-side creation of
fleeting notes in a configured Inbox. Entry points include sharing from other
apps and direct input; comments can be typed or recorded. One capture may combine
source material, multiple arbitrary original file attachments, and a comment,
producing one fleeting note with linked attachments. File-content extraction,
including OCR and PDF text extraction, is outside the agreed scope.
All three clients support optional categorization, following the existing
Omarchy plugin. They prioritize fast capture and provide delivery status and
retry; post-capture content viewing and editing are not required.
Native OS integration is required; client UI may use platform toolkits or a
cross-platform framework such as Compose. A native Share adapter may hand work
to the shared executable core through a local service protocol. The selected
stack uses Kotlin/KMP, Ktor, Compose and SQLite, with a small Swift macOS Share
form and separate JVM desktop service/UI; see the
[technology boundaries](docs/technology-boundaries.md).
Fast entry opens the capture form; the main application opens a separate
delivery queue. Selected source text and available identifying context remain
separate from the author's thought; missing titles or links can be added
optionally without blocking capture. Unsaved drafts remain in memory only.
See the [capture interaction](docs/capture-interaction.md). The desktop [draft and launch lifecycle](docs/development/desktop-draft-lifecycle.md) documents memory-only resume and source-adapter launch acceptance.
Each local save creates an immutable capture, without content-based
deduplication. Capture time preserves the originating device's local date and
UTC offset; there is no separate context date. Once delivery is confirmed,
clients remove the capture and its local data without a success notification
or delivered history. See the [capture lifecycle](docs/capture-lifecycle.md).
Speech processing is coordinated by the shared backend; recognition may run
locally or use a third-party service. The recognition method remains open.
For recorded comments, the initial note links the preserved audio and delivery
does not wait for recognition. Background transcription later supplements the
note with text or an error, retaining the original-audio link.
Comments may combine typed text and one recording. Speech supports Russian,
English, and mixed speech, with a five-minute recording limit and faithful
transcription rather than summarization. See the [speech policy](docs/speech.md).
Delivery is confirmed only after the note exists; retries must not create
duplicate notes. Captures with attachments require every original file to be
preserved and linked before delivery is confirmed; the note appears in the
Inbox only after all attachments have been saved. See the
[attachment policies](docs/attachments.md) and the
[delivery contract](docs/delivery.md).

All entry points must use a shared backend processing mechanism, including
when a client and the backend run on the same machine. The initial server is
the owner's existing local machine, which may also remain the final host.
Captures wait in client queues while it is asleep or powered off; availability
independently of user workstations is no longer required. The backend starts
after user login and writes into the existing local Inbox. Further vault
synchronization and processing of notes and attachments are outside Idea
Capture's scope, except for the explicitly agreed post-delivery transcription
of recorded comments. See the
[architecture decision](docs/adr/0001-workstation-backend-and-inbox-lifecycle.md)
and the [server placement and operations resolution](https://github.com/nergal-perm/idea-capture/issues/4)
for the deployment decisions.

## Configuration

Machine-specific paths belong outside the repository in
`$XDG_CONFIG_HOME/idea-capture/config.toml`, falling back to the user's `.config`
directory. Set `CAPTURE_CONFIG` to select another file.
See the [client README](apps/omarchy/README.md) for settings and environment
variables, and [config.example.toml](apps/omarchy/config.example.toml) for neutral
sample values. Keep live configuration, credentials, and captured notes out of
the repository.

## Secret checks before committing

The repository includes a pre-commit hook using `detect-secrets` 1.5.0.
To enable it in a new checkout, install `uv` and run:

```sh
git config --local core.hooksPath .githooks
```

The hook scans the entire Git index, including the staged content of partially
staged files. Potential secrets and scanner failures block the commit.
Diagnostics include only the filename, line number, and finding type.
Two reviewed synthetic request IDs in tests have inline
`pragma: allowlist secret` annotations. On its first run, `uv` downloads the
pinned dependency; subsequent runs use its cache.
Run the check manually without creating a commit:

```sh
git hook run pre-commit
```

## Current state

The existing `eugene.daily-capture` Omarchy plugin, tests, and technical notes
have moved into [apps/omarchy](apps/omarchy/README.md). It retains its current
behavior: text input, an optional category, and direct Inbox writes with
background title generation. The plugin's shared backend integration, voice input and other clients remain future work.

A separate [Kotlin local-save development slice](docs/development/local-save.md) now supplies shared JVM/Android Compose source/comment/category screens, a headless loopback service, a durable shared SQLite queue and an application-owned runtime. Its separate backend now publishes text captures through verified HTTPS into a configured Inbox and silently removes confirmed captures. The headless service persists bounded retry schedules, recovers an offline backlog with the UI closed and exposes queue repair/Retry and explicit uncertainty decisions; see the [text delivery protocol and development checks](docs/development/text-delivery.md). The [text capture form](docs/development/capture-form.md) uses the complete immutable text contract and optional received/manual source context. The separate [Chromium Copy adapter](docs/development/chromium-source.md) passes exact selected text and available URI context into that form. The separate [Zotero reader adapter](docs/development/zotero-source.md) supports measured native PDF/snapshot selections through the same form. These adapters do not replace the installed plugin. The selected common contracts/core/storage/UI graph compiles for Android; that build is not an Android client.

The [Linux distribution and lifecycle commands](docs/development/installed-linux.md) install content-addressed releases with the owned Java runtime, stable launch/source commands and distinct headless systemd user services. Configuration, accepted captures and permanent backend receipts stay outside releases; installation preserves the legacy plugin/menu until the later cutover. See the [installed verification record](docs/development/installed-linux-evidence.md) for actual package/service/reinstall observations and remaining gates. The [deployed access procedure](docs/development/deployed-access.md) and [observed evidence](docs/development/deployed-access-evidence.md) cover the actual HTTPS endpoint, corrected direct-write confinement, recovery and pending remote-policy checks.

See the [plugin README](apps/omarchy/README.md) for installation and validation.

The [Wayfinder map](https://github.com/nergal-perm/idea-capture/issues/1) tracks
the decisions leading to an agreed specification for the entire tool and an
ordered implementation plan. The product vision can evolve along the way.
The [stack decision](https://github.com/nergal-perm/idea-capture/issues/10#issuecomment-6883781978)
is owner-approved. Detailed API schemas and delivery implementation, exact
compatible dependencies, and remaining speech pipeline choices still need
implementation-stage specification. The delivery contract chooses HTTPS over Tailscale,
versioned JSON capture descriptions, separate file uploads, and status queries.
See [GLOSSARY.md](GLOSSARY.md) for domain terminology.

The first implementation stage will be text-only capture through Omarchy,
durable local saving, shared backend processing, Inbox creation, and confirmed
delivery. Attachments, server-side voice, Android, and macOS remain required
later stages. Their order, prerequisites and acceptance gates are recorded in
the owner-approved [implementation roadmap](docs/roadmap.md).

The project will also serve as a trial of Matt Pocock's workflow from
Software Factories for Real Engineers. The trial includes a workflow review
after the first end-to-end stage; its accepted evaluation criteria are recorded
in the roadmap.
