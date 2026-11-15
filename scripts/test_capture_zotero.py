import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class ZoteroEntry(unittest.TestCase):
    def test_selected_source_uses_stdin_and_exact_origin_separately(self):
        source = {'text': '  Привет Ω 😀\nLine two — café\n  ', 'context': {'application': {'value': 'Zotero', 'provenance': 'received'}, 'filename': {'value': 'Synthetic Ω.html', 'provenance': 'received'}}}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name, body in {
                'hyprctl': "import json; print(json.dumps({'address':'0xabc','pid':123,'class':'Zotero','title':'Not a bibliographic title'}))",
                'launcher': "import sys,json,os; from pathlib import Path; Path(os.environ['RESULT']).write_text(json.dumps({'args':sys.argv[1:],'source':json.load(sys.stdin)}))",
            }.items():
                p=d/name; p.write_text('#!/usr/bin/env python3\n'+body+'\n'); p.chmod(0o700)
            result = subprocess.run(['python3', str(ROOT/'scripts/capture-zotero.py'), '--launcher', str(d/'launcher'), '--zotero-pid', '123'],input=json.dumps(source,ensure_ascii=False).encode(),env=dict(os.environ,PATH=str(d)+':'+os.environ['PATH'],RESULT=str(d/'result')),capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            received=json.loads((d/'result').read_text())
            self.assertEqual(received,{'args':['--source-stdin','--return-window','0xabc','--return-pid','123'],'source':source})

if __name__=='__main__': unittest.main()
