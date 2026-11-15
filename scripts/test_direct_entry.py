#!/usr/bin/env python3
"""Public installed launch command; substitute only executable/compositor boundaries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class DirectEntry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='idea-capture-entry-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        (self.base/'app/bin').mkdir(parents=True)
        (self.base/'tools').mkdir()
        (self.base/'bin').mkdir()
        shutil.copy2(ROOT/'scripts/manage-linux.py', self.base/'tools/manage-linux.py')
        executable = self.base/'app/bin/IdeaCapture'
        executable.write_text('#!'+sys.executable+'\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n')
        executable.chmod(0o755)
        compositor = self.base/'bin/hyprctl'
        compositor.write_text('#!'+sys.executable+'\nimport os,sys,time\nfrom pathlib import Path\nPath(os.environ["FIXTURE_PROBE"]).touch()\ntime.sleep(float(os.environ.get("FIXTURE_DELAY", "0")))\nassert sys.argv[1:]==["activewindow", "-j"]\nprint(os.environ["FIXTURE_WINDOW"])\n')
        compositor.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.base/'bin')+os.pathsep+os.environ['PATH'], XDG_CONFIG_HOME=str(self.base/'config'), XDG_STATE_HOME=str(self.base/'state'), IDEA_CAPTURE_BACKEND_STATE_DIR=str(self.base/'backend'), FIXTURE_PROBE=str(self.base/'probe'), FIXTURE_WINDOW='{"address":"0xabc123","pid":321}')
    def launch(self, *args):
        result = subprocess.run([sys.executable, str(self.base/'tools/manage-linux.py'), 'launch', 'idea-capture', *args], env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)
    def test_fast_capture_retains_origin_without_reading_source(self):
        self.assertEqual(self.launch('--capture'), ['--capture', '--return-window', '0xabc123', '--return-pid', '321'])

    def test_unavailable_or_malformed_origin_still_opens_capture(self):
        for value in ['null', '[]', '{}', 'invalid', '{"address":"0xabc;ignored","pid":321}', '{"address":"0xabc","pid":true}', '{"address":"0xabc","pid":-1}', '{"address":"0xabc","pid":2147483648}']:
            with self.subTest(value=value):
                self.env['FIXTURE_WINDOW'] = value
                self.assertEqual(self.launch('--capture'), ['--capture'])

    def test_explicit_origin_and_other_entry_modes_never_probe_or_change_arguments(self):
        for args in [[], ['--service'], ['--backend'], ['--source-stdin'], ['--capture', '--return-window', '0xdef', '--return-pid', '456'], ['--capture', '--return-pid', '456'], ['--capture', '--source-stdin'], ['--capture', '--service'], ['--capture', '--backend']]:
            with self.subTest(args=args):
                self.assertEqual(self.launch(*args), args)
                self.assertFalse((self.base/'probe').exists())

    def test_fast_entry_from_own_queue_has_no_hidden_window_return(self):
        directory = self.base/'state/idea-capture/ui'
        directory.mkdir(parents=True, mode=0o700)
        owner = directory/'process.pid'
        owner.write_text('321')
        owner.chmod(0o600)
        self.assertEqual(self.launch('--capture'), ['--capture'])
        owner.write_text('999')
        self.assertEqual(self.launch('--capture'), ['--capture', '--return-window', '0xabc123', '--return-pid', '321'])

    def test_compositor_timeout_does_not_block_capture(self):
        self.env['FIXTURE_DELAY'] = '10'
        self.assertEqual(self.launch('--capture'), ['--capture'])

if __name__ == '__main__': unittest.main()
