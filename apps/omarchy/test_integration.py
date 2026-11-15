#!/usr/bin/env python3
"""Isolated public Omarchy open -> native launcher seam; no capture is saved."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent

class ShellIntegration(unittest.TestCase):
    def test_summon_opens_compose_without_a_direct_writer(self):
        with tempfile.TemporaryDirectory(prefix='idea-capture-shell-') as tmp:
            fixture = Path(tmp)
            (fixture/'CapturePlugin').symlink_to(ROOT, target_is_directory=True)
            shell = Path(os.environ.get('OMARCHY_PATH', '/usr/share/omarchy'))/'shell'
            for name in ['Commons', 'Ui']: (fixture/name).symlink_to(shell/name, target_is_directory=True)
            (fixture/'bin').mkdir()
            recorder = fixture/'bin/idea-capture'
            recorder.write_text('#!'+sys.executable+'\nimport json,os,sys\nwith open(os.environ["ENTRY_RECORD"], "a") as stream: stream.write(json.dumps(sys.argv[1:])+"\\n")\n')
            recorder.chmod(0o755)
            (fixture/'shell.qml').write_text('''import QtQuick
import "CapturePlugin" as Plugin
Item {
    id: host
    function hide(id) { capture.close(); return true }
    Plugin.Capture { id: capture; shell: host }
    Component.onCompleted: Qt.callLater(function() { capture.open('{"date":"2000-01-01"}'); capture.open('{}'); done.start() })
    Timer { id: done; interval: 20; repeat: true; onTriggered: { if (!capture.busy) Qt.quit() } }
}
''')
            env = dict(os.environ, PATH=str(fixture/'bin')+os.pathsep+os.environ['PATH'], ENTRY_RECORD=str(fixture/'record'), QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QT_QPA_PLATFORMTHEME='generic', QT_STYLE_OVERRIDE='Basic', CAPTURE_VAULT=str(fixture/'vault'), CAPTURE_CONFIG=str(fixture/'missing-config.toml'))
            result = subprocess.run(['quickshell', '-p', str(fixture/'shell.qml'), '--no-duplicate'], env=env, capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr+result.stdout)
            records = [json.loads(x) for x in (fixture/'record').read_text().splitlines()] if (fixture/'record').exists() else []
            self.assertEqual(records, [['--capture']])
            self.assertFalse((fixture/'inbox').exists())
    def test_menu_uses_stable_capture_command(self):
        menu = json.loads((ROOT/'menu-entry.json').read_text())
        self.assertEqual(menu['idea-capture']['action'], 'idea-capture --capture')
        self.assertEqual(menu['idea-capture-chromium']['action'], 'idea-capture-chromium')
        self.assertEqual(menu['idea-capture-queue']['action'], 'idea-capture')

if __name__ == '__main__': unittest.main()
