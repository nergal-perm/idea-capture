#!/usr/bin/env python3
"""Installation failure/retention at real command and packaged-process seams."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
package = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix="idea-capture-install-") as tmp:
    home = Path(tmp)
    env = dict(os.environ, JAVA_HOME='/no-system-java', IDEA_CAPTURE_BIN_DIR=str(home/'bin'), XDG_CONFIG_HOME=str(home/"config"), XDG_DATA_HOME=str(home/"data"), XDG_STATE_HOME=str(home/"state"))
    def install(path):
        return subprocess.run([sys.executable, str(root/"scripts/manage-linux.py"), "install", "--package", str(path)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    result = install(package)
    assert result.returncode == 0, result.stderr.decode()
    current = home/"data/idea-capture/current"
    before = current.resolve()
    plugin = current/'sources/omarchy-plugin'
    assert json.loads((plugin/'manifest.json').read_text())['id'] == 'eugene.daily-capture'
    assert (plugin/'Capture.qml').read_bytes() == (root/'apps/omarchy/Capture.qml').read_bytes()
    assert not (plugin/'capture.py').exists()
    corrupt = home/'corrupt-plugin'
    shutil.copytree(package, corrupt)
    (corrupt/'sources/omarchy-plugin/manifest.json').write_text('{}')
    assert install(corrupt).returncode != 0
    assert current.resolve() == before
    subprocess.run([sys.executable, str(root/"scripts/check-local-save.py"), str(home/"bin/idea-capture")], env=env, check=True)
    result = install(package)
    assert result.returncode == 0, result.stderr.decode()
    assert current.resolve() == before
    invalid = home/"invalid"; invalid.mkdir()
    assert install(invalid).returncode != 0
    assert current.resolve() == before
    assert (home/"config/systemd/user/idea-capture-client.service").exists()
    print("PASS installed public launcher/owned runtime; same-version immutable replacement; invalid release retains prior installation/data")
