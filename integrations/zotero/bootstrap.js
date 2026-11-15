/* Public reader-popup integration. No annotation-text or clipboard fallback. */
var pluginID = 'reader-selection@idea-capture.invalid';

function install() {}
function uninstall() {}
function startup() {
    Zotero.Reader.unregisterEventListener('renderTextSelectionPopup', renderCapture);
    Zotero.Reader.registerEventListener('renderTextSelectionPopup', renderCapture, pluginID);
}
function shutdown() {
    Zotero.Reader.unregisterEventListener('renderTextSelectionPopup', renderCapture);
}

function selectedText(reader) {
    // These selected-range paths were measured on Zotero 10.0.9 only. Refuse a
    // changed viewer shape/version rather than silently normalizing annotation.text.
    if (!/^10\.0\.9(?:\.|$)/.test(Zotero.version)) throw new Error('This Zotero version has not been verified for exact selection.');
    let internal = reader._internalReader;
    if (!internal || internal._secondaryView) throw new Error('Use a single reader pane for capture.');
    let view = internal._primaryView;
    if (reader._type === 'snapshot') {
        let selection = view?._iframeDocument?.defaultView?.getSelection();
        if (!selection || selection.isCollapsed || selection.rangeCount !== 1) throw new Error('Select a passage in the snapshot first.');
        return selection.toString();
    }
    if (reader._type !== 'pdf' || !Array.isArray(view?._selectionRanges) || !view._selectionRanges.length) throw new Error('Select a passage in a PDF or snapshot first.');
    let parts = [];
    for (let range of view._selectionRanges) {
        let { pageIndex, anchorOffset, headOffset } = range;
        let chars = view._pdfPages?.[pageIndex]?.chars;
        let from = Math.min(anchorOffset, headOffset), to = Math.max(anchorOffset, headOffset);
        if (!Number.isInteger(pageIndex) || !Number.isInteger(anchorOffset) || !Number.isInteger(headOffset) || !Array.isArray(chars) || from < 0 || to > chars.length || from === to) throw new Error('The selected PDF range is unavailable.');
        // Read only the already selected slice, never adjacent/document text.
        let selected = chars.slice(from, to);
        let text = '';
        selected.forEach((char, index) => {
            if (typeof char.c !== 'string' || char.ignorable) throw new Error('This PDF selection contains characters whose exact form is unavailable.');
            text += char.c;
            // Flags describe the gap to the following character. A flag on the
            // final selected character describes text outside the selected range.
            if (index < selected.length - 1) {
                if (char.paragraphBreakAfter && !char.lineBreakAfter) throw new Error('The selected PDF paragraph boundary has no verified line break.');
                if (char.lineBreakAfter) text += '\n';
                else if (char.spaceAfter) text += ' ';
            }
        });
        parts.push(text);
    }
    return parts.join('\n');
}

function sourceMaterial(reader, text) {
    let attachment = Zotero.Items.get(reader.itemID);
    if (!attachment?.isAttachment()) throw new Error('The reader attachment is unavailable.');
    let parent = attachment.parentItemID ? Zotero.Items.get(attachment.parentItemID) : null;
    let received = value => typeof value === 'string' && value.length ? {value, provenance: 'received'} : null;
    return {text, context: {
        // Standalone attachment titles commonly derive from filenames; only an
        // actual bibliographic parent supplies the detected work title.
        title: received(parent?.getField('title')),
        url: received(parent?.getField('url') || attachment.getField('url')),
        application: received('Zotero'),
        filename: received(attachment.attachmentFilename)
    }};
}

function renderCapture({reader, doc, append}) {
    let button = doc.createElement('button');
    button.textContent = 'Capture selection';
    button.title = 'Open Idea Capture with this selected passage';
    button.style.cssText = 'margin: 6px; padding: 6px 10px;';
    // Keep snapshot DOM Selection intact while the popup button receives input.
    button.addEventListener('mousedown', event => event.preventDefault());
    button.addEventListener('click', async () => {
        button.disabled = true;
        try {
            let text = selectedText(reader);
            if (!text || !text.isWellFormed()) throw new Error('The exact selected text is unavailable.');
            let source = sourceMaterial(reader, text);
            let {Subprocess} = ChromeUtils.importESModule('resource://gre/modules/Subprocess.sys.mjs');
            let configured = Zotero.Prefs.get('extensions.ideacapture.command', true);
            let command = configured || await Subprocess.pathSearch('idea-capture-zotero');
            let process = await Subprocess.call({command, arguments:['--zotero-pid', String(Services.appinfo.processID)], stderr:'pipe'});
            // UTF8 string pipe, closed at EOF. No text argv, files or draft cache.
            await process.stdin.write(JSON.stringify(source));
            await process.stdin.close();
            let drain = async pipe => { while ((await pipe.read()).byteLength) {} };
            let [result] = await Promise.all([process.wait(), drain(process.stdout), drain(process.stderr)]);
            if (result.exitCode !== 0) throw new Error('The capture form did not accept the selection. Retry from this reader.');
            // Acceptance opens the form; only its durable Save acknowledges a capture.
        } catch (error) {
            Services.prompt.alert(Zotero.getMainWindow(), 'Idea Capture', String(error.message || error));
        } finally {
            button.disabled = false;
        }
    });
    append(button);
}
