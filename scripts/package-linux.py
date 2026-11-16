#!/usr/bin/env python3
"""Assemble the target-platform distribution after :desktop:createDistributable."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--image',type=Path,default=root/'desktop/build/compose/binaries/main/app/IdeaCapture')
parser.add_argument('--output',type=Path,default=root/'build/idea-capture-linux')
args = parser.parse_args()
for required in [args.image/'bin/IdeaCapture', args.image/'lib/runtime/lib/server/libjvm.so', root/'scripts/capture-chromium.py', root/'scripts/capture-zotero.py', root/'integrations/zotero/manifest.json', root/'integrations/zotero/bootstrap.js', root/'apps/omarchy/manifest.json', root/'apps/omarchy/Capture.qml']:
    if not required.is_file(): raise SystemExit('Required platform/source asset missing; build the complete integrated target first')
subprocess.run([sys.executable, str(root/'scripts/check-launcher-exit.py'), str(args.image/'bin/IdeaCapture')], check=True)
if args.output.exists():
    if not (args.output/'manifest.json').exists(): raise SystemExit('Refusing to replace a directory without an existing package manifest')
    shutil.rmtree(args.output)
shutil.copytree(args.image,args.output/'app')
# Repackaging a verified installed image must not make the build tree immutable.
for directory in [args.output/'app', *(args.output/'app').rglob('*')]:
    if directory.is_dir(): directory.chmod(0o755)
(args.output/'tools').mkdir()
shutil.copy2(root/'scripts/manage-linux.py',args.output/'tools/manage-linux.py')
(args.output/'sources').mkdir()
shutil.copy2(root/'integrations/omarchy/menu-entry.json',args.output/'sources/omarchy-menu-entry.json')
(args.output/'sources/omarchy-plugin').mkdir()
for name in ['manifest.json', 'Capture.qml']:
    shutil.copy2(root/'apps/omarchy'/name, args.output/'sources/omarchy-plugin'/name)
for name in ['capture-chromium.py','capture-zotero.py']:
    shutil.copy2(root/'scripts'/name,args.output/'sources'/name)
with zipfile.ZipFile(args.output/'sources/idea-capture-zotero.xpi','w',zipfile.ZIP_DEFLATED) as archive:
    for name in ['manifest.json','bootstrap.js']: archive.write(root/'integrations/zotero'/name,name)
shutil.copy2(root/'docs/development/installed-linux.md',args.output/'README.md')
sys.dont_write_bytecode = True
spec=importlib.util.spec_from_file_location('manage',root/'scripts/manage-linux.py')
module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
(args.output/'manifest.json').write_text(json.dumps(module.manifest(args.output),indent=2)+'\n')
print('Packaged 0.1.0 '+module.verify(args.output))
