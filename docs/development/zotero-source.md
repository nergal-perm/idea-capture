# Zotero reader selection

The independent Zotero extension adds **Capture selection** to the reader's selection popup. Select a passage in a PDF or HTML snapshot, click the action, add an optional original comment/category and Save in the shared form. Opening the form acknowledges intake only; **Saved on this device** follows durable local ownership. The final thin Omarchy integration opens that same form; installing this reader extension into the personal Zotero profile remains an owner action.

## Package and configuration

The reviewed Linux release contains `sources/idea-capture-zotero.xpi` version 0.1.3 and stable installed `idea-capture-zotero`/`idea-capture` commands. Choose the current release's XPI in the plugin manager; it is not necessary to rebuild it or import a fixture library. Personal installed reader interaction remains unperformed until the owner records it.

For development, package `integrations/zotero/manifest.json` and `integrations/zotero/bootstrap.js` at the root of an XPI ZIP archive. Install the executable `scripts/capture-zotero.py` behind the stable `idea-capture-zotero` command and the shared desktop executable behind `idea-capture`. The helper also accepts an absolute `--launcher` or external `IDEA_CAPTURE_LAUNCHER`. It has no dependency on the Chromium adapter.

```sh
cd integrations/zotero
python3 -m zipfile -c /tmp/idea-capture-zotero.xpi manifest.json bootstrap.js
```

In Zotero, use **Tools → Plugins → gear → Install Plugin From File**, then choose the XPI. Reinstalling a newer XPI updates that extension without changing captures or the external client state. Disable/remove it in the same manager. Do not modify packaged Zotero files. The manifest includes the `applications.zotero.update_url` required by the installed version; its reserved example URL provides no update service. Install new application-owned releases explicitly until a real update channel is agreed.

The extension finds `idea-capture-zotero` on Zotero's inherited PATH. Alternatively, set the global string preference `extensions.ideacapture.command` to the absolute installed helper/wrapper path using Zotero's Config Editor. This is external machine configuration, never captured content. An installer can package the XPI and stable wrappers without installing anything into a personal Zotero profile. Tests use only a disposable profile and isolated library.

## Selected text and context

The public `Zotero.Reader.registerEventListener('renderTextSelectionPopup', ...)` API provides the explicit action. The measured Zotero 10.0.9 reader exposes exact HTML snapshot selection through its selected DOM range. A native snapshot selection of `  Привет Ω 😀\nLine two — café\n  ` retained all 44 UTF8 bytes, including both edge spaces and line breaks. The same range's annotation text normalized whitespace, so annotation text is never used as a fallback.

Desktop PDF uses custom selection ranges rather than an equivalent DOM Selection. On the measured version, the adapter reads only each already selected character slice through `_internalReader._primaryView._selectionRanges` and the corresponding `_pdfPages[pageIndex].chars.slice(from, to)`. Literal selected characters remain unchanged, including intact Unicode code points and any literal whitespace. Between included characters, `spaceAfter` represents a space and `lineBreakAfter` represents a newline. Flags on the final included character describe the following, unselected boundary and add nothing. Page-range boundaries follow the viewer's newline convention. There is no trimming, annotation fallback, whole-document access, PDF-file parsing, OCR or analysis of unselected document text.

The native PDF fixture selected `Привет Ω 😀\nLine two — café`, excluding both page sentinels. Its viewer slice exposed the emoji as one intact character and the first line's break through `lineBreakAfter`. The source fixture's indentation was outside that selected PDF character range; the adapter does not invent whitespace that the viewer does not expose. Snapshot DOM selection covers the separate leading/trailing whitespace case. Reconstructing original PDF-file layout or invisible/nonselectable whitespace is not claimed.

These internal range paths are guarded to measured Zotero 10.0.9 and checked for valid offsets and selected-character shape. Unknown reader versions, split panes, unavailable selections, ignorable characters and paragraph boundaries without a verified line break report an error rather than supplying normalized text. Reverify an installed reader upgrade before widening the guard. The XPI's broader installation compatibility permits the measured SOURCE build, while the runtime guard enforces the narrower tested reader version.

Context contains the actual bibliographic parent's title when present, its available URL (or an attachment's actual URL), application `Zotero` and attachment filename. A standalone attachment's filename-derived title is not promoted to a work title. Missing title/link stays optional and manually completable. The shared form retains received/manual provenance and keeps source text separate from the original comment through delivery.

## Process boundary

The extension writes SourceMaterial JSON as UTF8 to the helper's stdin and closes it at EOF. Captured text never appears in process arguments or an unsaved payload file. The helper validates that the focused native window is Zotero and has the originating Zotero PID. It sends text through the existing `--source-stdin` entry and passes only the separately validated `--return-window` address and `--return-pid` metadata as arguments. A successful helper exit means the form accepted the source, not that Save or delivery occurred. The UI's existing durable-save acknowledgment and return behavior apply; later launches can forward to an existing hidden UI owner.

## Verification

```sh
python3 -m unittest scripts/test_capture_zotero.py -v
node --check integrations/zotero/bootstrap.js
```

Build the actual form, service, backend and bundled runtime using the commands in [capture-form.md](capture-form.md). For real native source acceptance, import only synthetic HTML/PDF fixtures into an isolated Zotero library. The HTML passage contains exactly two leading spaces, `Привет Ω 😀`, a newline, `Line two — café`, a newline and two trailing spaces, with distinct whole-page sentinels outside it. The PDF has the same two visible lines and outside sentinels. Give only the PDF a synthetic bibliographic parent titled `Synthetic bibliographic title Ω` with URL `https://example.invalid/synthetic-book`. Attachment filenames are `selection.html` and `synthetic-reader.pdf`.

```sh
IDEA_CAPTURE_ZOTERO_EVIDENCE=/tmp/zotero-form-evidence python3 scripts/check-zotero-form.py
```

The script starts the actual loopback service and a verified HTTPS fixture, writes an executable helper path to `EVIDENCE/ready`, and waits for real popup actions. Configure that helper only in the disposable profile. Select/capture the exact snapshot passage first, then the two PDF lines. The actual Compose harness verifies source literals, completes missing snapshot title/link manually, saves it without a comment/category, then saves the PDF with its received parent context and a separate original comment/question category. Authenticated queue queries verify durable captures; the real backend creates two notes through verified HTTPS and confirmation empties the queue. Synthetic saved descriptions, exact resulting notes and a `delivered` marker remain in the evidence directory. No persistence or delivery is mocked.

For the bundled native form check, keep the disposable snapshot reader focused and run the following with an isolated evidence directory. Configure its `adapter-ready` helper path in the disposable profile, then invoke the actual snapshot popup. The script measures the own UI PID/window, writes `initial-form.png` and `ready.json`, and waits for screenshot-verified title/Save coordinates in `verified-hits.json`. After the failed Save, inspect `failed-save.png` independently and provide `retry-hits.json` before the script edits or retries. Coordinates are logical offsets within the measured own UI, for example `{"title":[x,y],"save":[x,y]}`; do not copy coordinates across layouts.

```sh
IDEA_CAPTURE_ZOTERO_PROFILE=/tmp/disposable-zotero-profile IDEA_CAPTURE_NATIVE_EVIDENCE=/tmp/zotero-native-evidence python3 scripts/check-native-zotero.py
```

The check stops the real local service before Save, observes retained form/focus, restarts the service, physically enters a manual title and saves. It verifies one exact durable public capture and focus return to the same still-owned Zotero address/PID. It uses no clipboard API or personal profile and stops only its own UI/service. The fixture caller must preserve both CLIPBOARD and PRIMARY before native text selection, restore them afterward and keep their owning memory server alive until a replacement owns both. Source-window and clipboard lifetime stay with the fixture caller. Practical installed owner acceptance remains a later cutover gate.
