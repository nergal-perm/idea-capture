#!/usr/bin/env python3
"""Production adapters and real Omarchy UI, with synthetic source/clipboard boundaries."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('launcher_check', ROOT / 'scripts/check-launcher-exit.py')
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


def wait_for(predicate, description):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.05)
    raise AssertionError(description)


def close_window(pid, address):
    window = checks.mapped_window(pid)
    assert window is not None and window['address'] == address
    subprocess.run(['hyprctl', 'eval', 'hl.dispatch(hl.dsp.window.close({window="address:' + address + '"}))'],
                   check=True, capture_output=True, timeout=3)
    checks.wait_for_window(pid, False)


def run_case(launcher, role, initial, evidence):
    with tempfile.TemporaryDirectory(prefix='idea-capture-native-source-') as directory:
        state = Path(directory)
        env = {k: v for k, v in os.environ.items() if not k.startswith('IDEA_CAPTURE_')
               and k not in ('JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JPACKAGE_LAUNCHER')}
        env['IDEA_CAPTURE_STATE_DIR'] = directory
        metadata = state / 'ui/process.pid'
        pid = None
        try:
            start = subprocess.run([str(launcher), *(['--capture'] if initial == 'form' else [])],
                                   env=env, input=b'', capture_output=True, timeout=35)
            checks.assert_no_native_abort(start)
            assert start.returncode == 0, start.stderr.decode(errors='replace')
            pid = int(metadata.read_text())
            address = checks.wait_for_window(pid, True)['address']
            if initial == 'hidden':
                close_window(pid, address)

            tools = state / 'tools'
            tools.mkdir()
            sentinel = role + ' synthetic selection'
            origin = {'class': role, 'pid': 123, 'address': '0x1234'}
            programs = {
                'hyprctl': 'print(' + repr(json.dumps(origin)) + ')',
                'wl-paste': 'import sys\nprint("text/plain" if "--list-types" in sys.argv else ' + repr(sentinel) + ',end="")',
                'launcher': 'import os,sys\nos.environ["PATH"]=' + repr(env['PATH']) + '\nos.execv(' + repr(str(launcher)) + ',[' + repr(str(launcher)) + ']+sys.argv[1:])',
            }
            for name, body in programs.items():
                path = tools / name
                path.write_text('#!' + sys.executable + '\n' + body + '\n')
                path.chmod(0o700)
            adapter_env = dict(env, PATH=str(tools) + ':' + env['PATH'])
            command = [sys.executable, str(ROOT / 'scripts' / ('capture-' + role + '.py')),
                       '--launcher', str(tools / 'launcher')]
            payload = b''
            if role == 'zotero':
                command += ['--zotero-pid', '123']
                payload = json.dumps({'text': sentinel, 'context': {'application': {'value': 'Zotero', 'provenance': 'received'}}}).encode()
            result = subprocess.run(command, input=payload, env=adapter_env, capture_output=True, timeout=35)
            checks.assert_no_native_abort(result)
            assert result.returncode == 0, result.stderr.decode(errors='replace')
            assert int(metadata.read_text()) == pid, 'Adapter created a second UI owner'
            window = checks.wait_for_window(pid, True)
            assert window['address'] == address, 'Adapter replaced the existing main window'

            image = evidence / (role + '-' + initial + '.png')
            def source_visible():
                active = json.loads(subprocess.check_output(['hyprctl', 'activewindow', '-j'], timeout=3))
                if active.get('pid') != pid or active.get('address') != address:
                    return False
                x, y = active['at']; width, height = active['size']
                subprocess.run(['grim', '-g', f'{x},{y} {width}x{height}', str(image)], check=True, capture_output=True)
                text = subprocess.check_output(['tesseract', str(image), 'stdout'], stderr=subprocess.DEVNULL, text=True)
                return sentinel.lower() in text.lower()
            wait_for(source_visible, 'Native form did not show the selected source')
            print('PASS native adapter forwarding:', role, initial, 'same owner/window and selected source visible', flush=True)
        finally:
            if pid is None and metadata.exists():
                pid = int(metadata.read_text())
            if pid is not None:
                proc = Path('/proc', str(pid))
                try:
                    if (proc / 'exe').resolve() == launcher and f'IDEA_CAPTURE_STATE_DIR={directory}'.encode() in (proc / 'environ').read_bytes().split(b'\0'):
                        os.kill(pid, signal.SIGTERM)
                except (FileNotFoundError, ProcessLookupError):
                    pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('launcher', type=Path)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    assert subprocess.run(['pgrep', '-x', 'hyprlock'], stdout=subprocess.DEVNULL).returncode != 0, 'Desktop locked'
    for role in ['chromium', 'zotero']:
        for initial in ['queue', 'form', 'hidden']:
            run_case(args.launcher.resolve(strict=True), role, initial, args.evidence)
