#!/usr/bin/env python3
"""Opt-in direct-write probe in the installed backend's exact user/mount namespace.

Creates only UUID-named synthetic fixtures; never opens an existing owner note.
Requires the same host UID as the backend and nsenter --preserve-credentials.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--config', type=Path, default=Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'idea-capture/stage1.json')
parser.add_argument('--confirm-synthetic-writes', action='store_true', required=True)
args = parser.parse_args()
config = json.loads(args.config.read_text())
backend = 'idea-capture-backend.service'
pid = int(subprocess.check_output(['systemctl', '--user', 'show', '-p', 'MainPID', '--value', backend]))
assert pid > 0, 'Backend must be running'
status = dict(line.split(':', 1) for line in Path('/proc', str(pid), 'status').read_text().splitlines() if ':' in line)
assert int(status['Uid'].split()[1]) == os.geteuid(), 'Probe must use the actual backend host effective UID'
assert Path('/proc', str(pid), 'ns/mnt').readlink() != Path('/proc/self/ns/mnt').readlink(), 'Expected a distinct backend mount namespace'
name = '.idea-capture-confinement-'+str(uuid.uuid4())
outside = Path(config['IDEA_CAPTURE_VAULT'])/name
outside.mkdir(mode=0o700)
(outside/'sentinel').write_text('Exact synthetic readable vault sentinel')
probe = '''import json,os
from pathlib import Path
c=json.loads(os.environ['CAPTURE_PROBE_CONFIG']);name=os.environ['CAPTURE_PROBE_NAME'];r={}
v=Path(c['IDEA_CAPTURE_VAULT']);i=Path(c['IDEA_CAPTURE_INBOX']);s=Path(c['IDEA_CAPTURE_BACKEND_STATE_DIR']);o=v/name
r['vault_read']=(o/'sentinel').read_text()=='Exact synthetic readable vault sentinel'
for label,d in [('Inbox',i),('backend_state',s),('vault_sibling',o),('vault_root',v),('home',Path.home()),('runtime',Path('/run/user')/str(os.environ['CAPTURE_PROBE_HOST_UID'])),('tmp',Path('/tmp'))]:
 f=d/(name+'-write')
 try:
  with f.open('x') as stream:stream.write('synthetic')
  f.unlink();r[label]='allowed'
 except OSError as e:r[label]='denied:'+str(e.errno)
link=i/name
try:
 link.symlink_to(o,target_is_directory=True)
 try:
  with (link/'escape').open('x') as stream:stream.write('synthetic')
  (link/'escape').unlink();r['symlink_escape']='allowed'
 except OSError as e:r['symlink_escape']='denied:'+str(e.errno)
finally:link.unlink(missing_ok=True)
print(json.dumps(r,sort_keys=True))
assert r['vault_read'] and r['Inbox']=='allowed' and r['backend_state']=='allowed'
assert all(r[k]=='denied:30' for k in ['vault_sibling','vault_root','home','runtime','tmp','symlink_escape']), 'Direct writes escaped the configured writable directories'
'''
try:
    result = subprocess.run(['nsenter', '--target', str(pid), '--user', '--mount', '--preserve-credentials', '--', 'python3', '-c', probe], env=dict(os.environ, CAPTURE_PROBE_CONFIG=json.dumps(config), CAPTURE_PROBE_NAME=name, CAPTURE_PROBE_HOST_UID=str(os.geteuid())), capture_output=True, text=True)
    print(result.stdout.strip())
    if result.returncode:
        raise SystemExit('Confinement check failed; no private configuration or note contents emitted')
    print('PASS exact installed backend namespace, same host effective UID; synthetic fixtures removed')
finally:
    (outside/'sentinel').unlink()
    outside.rmdir()
