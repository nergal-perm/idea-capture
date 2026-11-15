import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class ChromiumEntry(unittest.TestCase):
    def test_copy_enters_source_with_literal_bytes_and_separate_return_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name, body in {
                "hyprctl": "import json; print(json.dumps({'address':'0x123','pid':123,'class':'chromium','title':'Never invent this title'}))",
                "wl-paste": "import sys; sys.stdout.buffer.write(b'text/plain\\nchromium/x-source-url\\n' if '--list-types' in sys.argv else ('https://example.invalid/selection' if sys.argv[-1]=='chromium/x-source-url' else '  Привет Ω 😀\\nLine two — café\\n  ').encode())",
                "launcher": "import sys,json,os; from pathlib import Path; Path(os.environ['RESULT']).write_text(json.dumps({'args':sys.argv[1:],'source':json.load(sys.stdin)}))",
            }.items():
                p=d/name; p.write_text('#!/usr/bin/env python3\n'+body+'\n'); p.chmod(0o700)
            result=subprocess.run(['python3',str(ROOT/'scripts/capture-chromium.py'),'--launcher',str(d/'launcher')],env=dict(os.environ,PATH=str(d)+':'+os.environ['PATH'],RESULT=str(d/'result')),capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            saved=json.loads((d/'result').read_text())
            self.assertEqual(saved['args'],['--source-stdin','--return-window','0x123','--return-pid','123'])
            self.assertEqual(saved['source'],{'text':'  Привет Ω 😀\nLine two — café\n  ','context':{'application':{'value':'Chromium','provenance':'received'},'url':{'value':'https://example.invalid/selection','provenance':'received'}}})

if __name__ == '__main__': unittest.main()
