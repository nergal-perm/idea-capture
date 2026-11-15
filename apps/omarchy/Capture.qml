import Quickshell
import Quickshell.Io
import QtQuick

// Compatibility entry point only. Compose and the client service own all input.
Item {
    id: root
    property var shell: null
    property var manifest: null
    property bool opened: false
    property bool busy: false
    property string lastResult: ""

    function open(payloadJson) {
        if (root.busy)
            return false;
        // Legacy calendar dates never become a separate capture/context date.
        root.busy = true;
        root.lastResult = "opening";
        launcher.running = true;
        Qt.callLater(function () {
            if (root.shell)
                root.shell.hide("eugene.daily-capture");
        });
        return true;
    }
    function close() { root.opened = false; }

    Process {
        id: launcher
        command: ["idea-capture", "--capture"]
        stdout: StdioCollector { }
        stderr: StdioCollector { }
        onRunningChanged: {
            if (!running && root.busy) {
                root.busy = false;
                root.lastResult = "launch-failed";
            }
        }
        onExited: function(code) {
            root.busy = false;
            root.lastResult = code === 0 ? "opened" : "launch-failed";
            if (code !== 0)
                console.warn("Idea Capture could not open. Check the installed command and client service.");
        }
    }
    IpcHandler {
        target: "eugene.daily-capture"
        function status(): string {
            return JSON.stringify({opened: false, writeMode: "backend", busy: root.busy, lastResult: root.lastResult});
        }
    }
}
