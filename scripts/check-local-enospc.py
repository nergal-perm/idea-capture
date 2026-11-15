#!/usr/bin/env python3
"""Run inside an isolated bounded tmpfs, never on production storage.
Example (STATE must exist and be an empty temporary directory):
  bwrap --unshare-user --unshare-pid --die-with-parent --new-session \
    --ro-bind / / --dev /dev --proc /proc --bind /tmp /tmp --size 8388608 --tmpfs "$STATE" \
    -- python scripts/check-local-enospc.py "$STATE"
"""
import importlib.util
import os
from pathlib import Path
import sys

state = Path(sys.argv[1]).resolve()
if not state.is_dir() or any(state.iterdir()): raise SystemExit('Use an empty isolated tmpfs')
if os.statvfs(state).f_blocks * os.statvfs(state).f_frsize > 16 * 1024 * 1024:
    raise SystemExit('Refusing to fill a filesystem larger than 16 MiB')
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('check-local-recovery.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
s = m.Service(state)
try:
    s.start()
    assert s.call('PUT', m.route(), m.command('earlier acknowledged capture'))[0] == 200
    earlier = s.queue()
    filler = state / 'filler'
    with filler.open('wb', buffering=0) as stream:
        try:
            for _ in range(4096): stream.write(b'x' * 65536)
        except OSError as error:
            assert error.errno == 28, error
        else: raise AssertionError('Filesystem unexpectedly failed to fill')
    path = m.route(); body = m.command('preserve me ' * 8192)
    status, error = s.call('PUT', path, body)
    assert status == 503 and error['code'] in ('save_not_committed', 'save_outcome_unknown'), (status, error)
    assert error['cause'] == 'storage_full' and 'Free space' in error['error'], error
    # COMMIT itself can fail and auto-rollback on ENOSPC. Without a proven
    # rollback the UI must retain the immutable command as an unknown outcome.
    assert s.queue() == earlier and s.call('GET', path)[0] == 404
    filler.unlink()
    assert s.call('PUT', path, body)[0] == 200
    assert s.queue()[0] == earlier[0] and len(s.queue()) == 2
    s.stop(kill=True); s.start()
    assert s.queue()[0] == earlier[0] and len(s.queue()) == 2
    print('PASS A04/A07: actual filesystem errno28/SQLite FULL, no false save/eviction, repair+retry+SIGKILL restart')
finally: s.stop()
