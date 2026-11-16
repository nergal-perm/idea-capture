#!/usr/bin/env python3
"""Check packaged launcher/helper failures with isolated state; --native also opens UI."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time


def assert_no_native_abort(result):
    markers = (b'pure virtual method called', b'terminate called without an active exception')
    assert not any(marker in result.stderr for marker in markers), 'Native launcher helper aborted despite public exit status: ' + result.stderr.decode(errors='replace')


def mapped_window(pid):
    windows = json.loads(subprocess.check_output(['hyprctl', 'clients', '-j'], timeout=3))
    return next((window for window in windows if window['pid'] == pid and window['title'] == 'Idea Capture'), None)


def wait_for_window(pid, visible):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        window = mapped_window(pid)
        if bool(window) == visible:
            return window
        time.sleep(.05)
    raise AssertionError(f'Expected UI visibility {visible} for owner {pid}')


def check_launcher(launcher, native=False):
    with tempfile.TemporaryDirectory(prefix='idea-capture-launcher-exit-') as directory:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith('IDEA_CAPTURE_') and k not in ('JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JPACKAGE_LAUNCHER')}
        env['IDEA_CAPTURE_STATE_DIR'] = directory
        result = subprocess.run([str(launcher), '--source-stdin'], input=b'{invalid JSON',
                                env=env, capture_output=True, timeout=15)
        assert_no_native_abort(result)
        assert result.returncode == 2, f'Invalid source must exit 2, got {result.returncode}: {result.stderr.decode(errors="replace")}'
        assert b'Cannot read source input. No capture was saved.' in result.stderr
        assert not list(Path(directory).iterdir()), 'Rejected input must not create UI or queue state'
        rejected_vm = subprocess.run([str(launcher), '--source-stdin'], input=b'{}',
                                     env=dict(env, JAVA_TOOL_OPTIONS='-XX:IdeaCaptureInvalidOption'),
                                     capture_output=True, timeout=15)
        assert_no_native_abort(rejected_vm)
        assert rejected_vm.returncode == 1, f'Rejected JVM option must exit 1, got {rejected_vm.returncode}'
        if native:
            pid = None
            address = None
            try:
                launches = [([], b''), (['--capture'], b''),
                            (['--source-stdin', '--return-window', '0x1234', '--return-pid', '1234'], json.dumps({'text': 'Synthetic source'}).encode())]
                for arguments, payload in launches:
                    result = subprocess.run([str(launcher), *arguments], input=payload,
                                            env=env, capture_output=True, timeout=35)
                    metadata = Path(directory) / 'ui/process.pid'
                    if metadata.exists():
                        owner = int(metadata.read_text())
                        assert pid is None or pid == owner, 'Forwarding must retain one UI owner'
                        pid = owner
                    assert result.returncode == 0, f'Normal launch {arguments} must exit 0, got {result.returncode}: {result.stderr.decode(errors="replace")}'
                    assert_no_native_abort(result)
                    assert pid is not None and Path('/proc', str(pid)).exists(), 'UI owner must survive launcher exit'
                    window = wait_for_window(pid, True)
                    assert address is None or window['address'] == address, 'Forwarding must retain the existing main window'
                    address = window['address']
                current = mapped_window(pid)
                assert current is not None and current['address'] == address
                subprocess.run(['hyprctl', 'eval', 'hl.dispatch(hl.dsp.window.close({window="address:' + address + '"}))'], check=True, capture_output=True, timeout=3)
                wait_for_window(pid, False)
                assert Path('/proc', str(pid)).exists(), 'Window close must hide rather than terminate UI owner'
                result = subprocess.run([str(launcher), '--source-stdin'], input=json.dumps({'text': 'Second synthetic source'}).encode(),
                                        env=env, capture_output=True, timeout=35)
                assert result.returncode == 0, result.stderr.decode(errors='replace')
                assert_no_native_abort(result)
                assert int(metadata.read_text()) == pid, 'Hidden forwarding created another UI owner'
                assert wait_for_window(pid, True)['address'] == address, 'Hidden forwarding replaced the main window'
            finally:
                metadata = Path(directory) / 'ui/process.pid'
                if metadata.exists():
                    candidate = int(metadata.read_text())
                    proc = Path('/proc', str(candidate))
                    try:
                        owned = (proc / 'exe').resolve() == launcher and f'IDEA_CAPTURE_STATE_DIR={directory}'.encode() in (proc / 'environ').read_bytes().split(b'\0')
                        if owned:
                            os.kill(candidate, signal.SIGTERM)
                    except (FileNotFoundError, ProcessLookupError):
                        pass
    print('PASS: packaged launcher exit status' + (' and native cold/forward/source ownership' if native else ' for rejected input'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('launcher', type=Path)
    parser.add_argument('--native', action='store_true', help='Also open and forward to an isolated real UI owner')
    args = parser.parse_args()
    check_launcher(args.launcher.resolve(strict=True), args.native)
