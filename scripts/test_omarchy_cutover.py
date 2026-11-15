#!/usr/bin/env python3
"""Deployment CLI contract in disposable XDG roots; shell IPC is a boundary stub."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Cutover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='idea-capture-cutover-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plugins = self.root/'config/omarchy/plugins'
        self.plugins.mkdir(parents=True)
        self.old = self.plugins/'legacy-entry'
        shutil.copytree(ROOT/'apps/omarchy', self.old)
        (self.old/'Capture.qml').write_text('preserved synthetic legacy source')
        self.package = self.root/'release-one'
        shutil.copytree(ROOT/'apps/omarchy', self.package/'sources/omarchy-plugin')
        for name in ['app/bin/IdeaCapture', 'app/lib/runtime/lib/server/libjvm.so']:
            file = self.package/name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('isolated package fixture')
        self.seal(self.package)
        self.bin = self.root/'bin'
        self.bin.mkdir()
        ipc = self.bin/'omarchy-shell'
        ipc.write_text('#!'+sys.executable+'\nimport json,sys\nprint(json.dumps(dict(writeMode="backend",opened=False,busy=False)))\n')
        ipc.chmod(0o755)
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.root/'config'), XDG_STATE_HOME=str(self.root/'state'), XDG_DATA_HOME=str(self.root/'data'), PATH=str(self.bin)+os.pathsep+os.environ['PATH'])

    def seal(self, package):
        files = [p for p in sorted(package.rglob('*')) if p.is_file() and p != package/'manifest.json']
        (package/'manifest.json').write_text(json.dumps([dict(path=str(p.relative_to(package)), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), executable=bool(p.stat().st_mode & 0o111)) for p in files], indent=2)+'\n')

    def call(self, *extra, first=True, package=None):
        args = [sys.executable, str(ROOT/'scripts/manage-linux.py'), 'omarchy-cutover', '--package', str(package or self.package), '--plugins-dir', str(self.plugins)]
        if first: args += ['--previous-entry', self.old.name]
        return subprocess.run([*args, *extra], env=self.env, capture_output=True, text=True, timeout=15)

    def test_reinstall_and_update_rotate_only_owned_entry(self):
        unrelated = self.plugins/'unrelated'
        unrelated.mkdir()
        (unrelated/'sentinel').write_text('unchanged')
        first = self.call()
        self.assertEqual(first.returncode, 0, first.stderr)
        receipt = self.root/'state/idea-capture/omarchy-entry.json'
        installed = json.loads(receipt.read_text())
        entry = self.plugins/installed['entry']
        self.assertEqual((Path(installed['backup'])/'source/Capture.qml').read_text(), 'preserved synthetic legacy source')
        self.assertEqual(json.loads((entry/'manifest.json').read_text())['id'], 'eugene.daily-capture')
        self.assertEqual(self.call(first=False).returncode, 0)
        second = self.root/'release-two'
        shutil.copytree(self.package, second)
        with (second/'sources/omarchy-plugin/Capture.qml').open('a') as file: file.write('\n// changed release\n')
        self.seal(second)
        result = self.call(first=False, package=second)
        self.assertEqual(result.returncode, 0, result.stderr)
        updated = json.loads(receipt.read_text())
        self.assertNotEqual(updated['entry'], installed['entry'])
        self.assertFalse(entry.exists())
        self.assertEqual((self.plugins/updated['entry']).resolve(), second/'sources/omarchy-plugin')
        self.assertEqual((unrelated/'sentinel').read_text(), 'unchanged')

    def test_tampered_nested_manifest_is_refused_before_retiring_legacy(self):
        (self.package/'sources/omarchy-plugin/manifest.json').write_text('{}')
        result = self.call()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('integrity', result.stderr)
        self.assertEqual((self.old/'Capture.qml').read_text(), 'preserved synthetic legacy source')

    def test_duplicate_public_id_is_refused(self):
        shutil.copytree(self.old, self.plugins/'other-same-id')
        result = self.call()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('same public plugin ID', result.stderr)
        self.assertTrue(self.old.exists())

    def test_running_compose_owner_is_refused(self):
        ui = self.root/'state/idea-capture/ui'
        ui.mkdir(parents=True)
        with (ui/'owner.lock').open('a+') as owner:
            fcntl.lockf(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.call()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('UI is running', result.stderr)
        self.assertTrue(self.old.exists())

if __name__ == '__main__': unittest.main()
