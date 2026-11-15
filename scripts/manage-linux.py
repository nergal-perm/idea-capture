#!/usr/bin/env python3
"""User-owned Linux release installation and lifecycle; never edits legacy config."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HOME = Path.home()
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', HOME/'.config'))/'idea-capture'
DATA = Path(os.environ.get('XDG_DATA_HOME', HOME/'.local/share'))/'idea-capture'
STATE = Path(os.environ.get('XDG_STATE_HOME', HOME/'.local/state'))/'idea-capture'
BIN = Path(os.environ.get('IDEA_CAPTURE_BIN_DIR', HOME/'.local/bin'))
UNITS = Path(os.environ.get('XDG_CONFIG_HOME', HOME/'.config'))/'systemd/user'
NAMES = ['idea-capture-client.service', 'idea-capture-backend.service']
UNIT_MARKER = '# Managed by Idea Capture Stage 1\n'

def check_unit_ownership():
    for name in NAMES:
        path = UNITS/name
        if path.exists() and not path.read_text().startswith(UNIT_MARKER):
            raise RuntimeError('Refusing to replace or stop an unrelated service: '+name)

def private_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)

def atomic(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.'+path.name)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text); stream.flush(); os.fsync(stream.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)

def systemctl(*args, check=True):
    return subprocess.run(['systemctl', '--user', *args], check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def settings():
    return json.loads((CONFIG/'stage1.json').read_text())

def quote(value):
    return '"'+str(value).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')+'"'

def units(config=None):
    for role in ['client', 'backend']:
        text = UNIT_MARKER+'[Unit]\nDescription=Idea Capture '+role+'\n\n[Service]\nType=simple\nExecStart='+quote(BIN/'idea-capture')+' --'+('service' if role=='client' else 'backend')+'\nRestart=on-failure\nRestartSec=2\nUnsetEnvironment=DISPLAY WAYLAND_DISPLAY XAUTHORITY\nUMask=0077\nNoNewPrivileges=yes\n'
        if role == 'backend':
            # Refuse backend startup until concrete writable paths are configured.
            if config:
                text += 'ProtectSystem=strict\nProtectHome=read-only\nReadOnlyPaths=/run/user\nReadWritePaths='+quote(config['IDEA_CAPTURE_INBOX'])+' '+quote(config['IDEA_CAPTURE_BACKEND_STATE_DIR'])+'\n'
            else:
                text += 'ExecCondition=/usr/bin/test -f '+quote(CONFIG/'stage1.json')+'\n'
        text += '\n[Install]\nWantedBy=default.target\n'
        atomic(UNITS/('idea-capture-'+role+'.service'), text)

@contextlib.contextmanager
def replacement_guard():
    owner_state = Path(settings()['IDEA_CAPTURE_STATE_DIR']) if (CONFIG/'stage1.json').exists() else STATE
    private_dir(owner_state/'ui')
    with (owner_state/'ui/owner.lock').open('a+') as stream:
        try: fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('UI is running. Preserve the draft, then choose Quit application in the queue before installing.')
        yield

def manifest(directory):
    return [{'path':str(p.relative_to(directory)), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest(), 'executable':bool(p.stat().st_mode & 0o111)} for p in sorted(directory.rglob('*')) if p.is_file() and p != directory/'manifest.json']

def verify(package):
    expected = json.loads((package/'manifest.json').read_text())
    if expected != manifest(package): raise RuntimeError('Package integrity verification failed; existing release retained')
    if not (package/'app/bin/IdeaCapture').is_file() or not (package/'app/lib/runtime/lib/server/libjvm.so').is_file():
        raise RuntimeError('Package requires the owned application runtime')
    return hashlib.sha256((package/'manifest.json').read_bytes()).hexdigest()

def install(package):
    identity = verify(package)
    check_unit_ownership()
    for name in ['idea-capture', 'idea-capture-chromium', 'idea-capture-zotero']:
        path = BIN/name
        if path.exists() and 'current/tools/manage-linux.py' not in path.read_text():
            raise RuntimeError('Refusing to replace an unrelated command: '+name)
    private_dir(DATA); private_dir(DATA/'releases'); private_dir(CONFIG)
    with replacement_guard():
        target = DATA/'releases'/('0.1.0-'+identity[:16])
        if not target.exists():
            temporary = Path(tempfile.mkdtemp(prefix='.staging-', dir=DATA/'releases'))
            try:
                shutil.copytree(package, temporary, dirs_exist_ok=True)
                verify(temporary)
                for item in temporary.rglob('*'):
                    if item.is_file(): item.chmod(0o555 if item.stat().st_mode & 0o111 else 0o444)
                for item in sorted(temporary.rglob('*'), reverse=True):
                    if item.is_dir(): item.chmod(0o555)
                temporary.chmod(0o555); temporary.rename(target)
            finally:
                if temporary.exists():
                    for item in temporary.rglob('*'):
                        if item.is_dir(): item.chmod(0o755)
                    temporary.chmod(0o755); shutil.rmtree(temporary)
        else: verify(target)
        active = []
        if (DATA/'current').exists():
            for name in NAMES:
                if systemctl('is-active', '--quiet', name, check=False).returncode == 0: active.append(name)
            if active: systemctl('stop', *active)
        switch = DATA/'.current-new'
        switch.unlink(missing_ok=True); switch.symlink_to(target); switch.replace(DATA/'current')
        BIN.mkdir(parents=True, exist_ok=True)
        for name in ['idea-capture', 'idea-capture-chromium', 'idea-capture-zotero']:
            wrapper = '#!/usr/bin/env python3\nimport os, sys\nos.environ.update('+repr(dict(XDG_CONFIG_HOME=str(CONFIG.parent), XDG_DATA_HOME=str(DATA.parent), XDG_STATE_HOME=str(STATE.parent), IDEA_CAPTURE_BIN_DIR=str(BIN)))+')\nos.execv(sys.executable, [sys.executable, '+repr(str(DATA/'current/tools/manage-linux.py'))+', "launch", "'+name+'", *sys.argv[1:]])\n'
            path = BIN/name
            if path.exists() and 'current/tools/manage-linux.py' not in path.read_text():
                raise RuntimeError('Refusing to replace an unrelated command: '+name)
            atomic(path, wrapper, 0o755)
        units(settings() if (CONFIG/'stage1.json').exists() else None)
        applications = Path(os.environ.get('XDG_DATA_HOME', HOME/'.local/share'))/'applications'
        atomic(applications/'idea-capture-stage1.desktop', '[Desktop Entry]\nType=Application\nName=Idea Capture (Stage 1)\nExec='+quote(BIN/'idea-capture')+'\nTerminal=false\nCategories=Utility;\n', 0o644)
        if active:
            systemctl('daemon-reload'); systemctl('start', *active)
    print('Installed 0.1.0 '+identity)

def configure(args):
    check_unit_ownership()
    for name in NAMES:
        if (UNITS/name).exists() and systemctl('is-active', '--quiet', name, check=False).returncode == 0:
            raise RuntimeError('Stop both services before configuring; existing data is retained')
    vault, inbox = args.vault.resolve(strict=True), args.inbox.resolve(strict=True)
    if not inbox.is_dir() or inbox == vault or not inbox.is_relative_to(vault): raise RuntimeError('Inbox must be a directory inside the vault')
    if not 1 <= args.port <= 65535: raise RuntimeError('Backend port must be between 1 and 65535')
    if args.backend_url and not args.backend_url.startswith('https://'): raise RuntimeError('Backend URL must use verified HTTPS')
    private_dir(CONFIG); private_dir(STATE); private_dir(STATE/'backend'); private_dir(STATE/'backend/tmp')
    config = dict(IDEA_CAPTURE_STATE_DIR=str(STATE), IDEA_CAPTURE_BACKEND_STATE_DIR=str(STATE/'backend'), IDEA_CAPTURE_VAULT=str(vault), IDEA_CAPTURE_INBOX=str(inbox), IDEA_CAPTURE_BACKEND_PORT=str(args.port))
    if args.backend_url: config['IDEA_CAPTURE_BACKEND_URL'] = args.backend_url
    atomic(CONFIG/'stage1.json', json.dumps(config, indent=2)+'\n')
    units(config)
    print('Configured; restart services to apply. Existing queues and receipts retained.')

def direct_origin(env):
    """Best-effort native return metadata; never inspect source text or clipboard."""
    try:
        result = subprocess.run(['hyprctl', 'activewindow', '-j'], capture_output=True, timeout=1, check=True)
        window = json.loads(result.stdout)
        if not isinstance(window, dict): return []
        address, pid = window.get('address'), window.get('pid')
        if not isinstance(address, str) or not re.fullmatch(r'0x[0-9a-fA-F]{1,16}', address): return []
        if type(pid) is not int or not 0 < pid <= 2147483647: return []
        directory = Path(env.get('IDEA_CAPTURE_STATE_DIR', STATE))/'ui'
        owner = directory/'process.pid'
        try:
            # Only application-owned private metadata may identify the queue UI.
            d, p = directory.lstat(), owner.lstat()
            if stat.S_ISDIR(d.st_mode) and stat.S_IMODE(d.st_mode) == 0o700 and d.st_uid == os.getuid() and stat.S_ISREG(p.st_mode) and stat.S_IMODE(p.st_mode) == 0o600 and p.st_uid == os.getuid():
                with owner.open('rb') as stream:
                    if stream.read(12).strip() == str(pid).encode(): return []
        except OSError: pass
        return ['--return-window', address, '--return-pid', str(pid)]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []

def launch(name, args):
    env = dict(os.environ)
    if (CONFIG/'stage1.json').exists(): env.update(settings())
    release = Path(__file__).resolve().parents[1]
    if name == 'idea-capture':
        if '--capture' in args and not any(flag in args for flag in ['--return-window', '--return-pid', '--service', '--backend', '--source-stdin']):
            args = [*args, *direct_origin(env)]
        if '--backend' in args:
            temp = Path(env['IDEA_CAPTURE_BACKEND_STATE_DIR'])/'tmp'
            env['JAVA_TOOL_OPTIONS'] = env.get('JAVA_TOOL_OPTIONS','')+' -Djava.io.tmpdir='+str(temp)
        os.execve(release/'app/bin/IdeaCapture', ['IdeaCapture', *args], env)
    helper = 'capture-chromium.py' if name == 'idea-capture-chromium' else 'capture-zotero.py'
    path = release/'sources'/helper
    if not path.is_file(): raise RuntimeError('Source adapter unavailable in this release')
    os.execve(sys.executable, [sys.executable, str(path), '--launcher', str(BIN/'idea-capture'), *args], env)

def main():
    if len(sys.argv)>2 and sys.argv[1]=='launch':
        launch(sys.argv[2],sys.argv[3:]); return
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('install'); p.add_argument('--package',type=Path,default=Path(__file__).resolve().parents[1])
    p = sub.add_parser('configure'); p.add_argument('--vault',type=Path,required=True); p.add_argument('--inbox',type=Path,required=True); p.add_argument('--backend-url'); p.add_argument('--port',type=int,default=18080)
    for action in ['start','stop','restart','status','logs','uninstall']: sub.add_parser(action)
    args = parser.parse_args()
    if args.action=='install': install(args.package)
    elif args.action=='configure': configure(args)
    elif args.action=='start':
        settings(); systemctl('daemon-reload'); systemctl('enable','--now',*NAMES)
    elif args.action=='uninstall':
        check_unit_ownership()
        with replacement_guard():
            systemctl('disable','--now',*NAMES)
            for name in NAMES: (UNITS/name).unlink(missing_ok=True)
            for name in ['idea-capture','idea-capture-chromium','idea-capture-zotero']: (BIN/name).unlink(missing_ok=True)
            (Path(os.environ.get('XDG_DATA_HOME', HOME/'.local/share'))/'applications/idea-capture-stage1.desktop').unlink(missing_ok=True)
            (DATA/'current').unlink(missing_ok=True)
            systemctl('daemon-reload')
        print('Uninstalled entry points/services. Releases, configuration, queues and permanent receipts retained; install/start restores service.')
    elif args.action=='logs': subprocess.run(['journalctl','--user','-u',NAMES[0],'-u',NAMES[1],'-n','80','--no-pager'],check=True)
    else:
        if args.action=='restart': systemctl('daemon-reload')
        result = systemctl(args.action,*NAMES,check=args.action!='status')
        sys.stdout.buffer.write(result.stdout)

if __name__=='__main__':
    try: main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, KeyError) as error:
        print('Installation/lifecycle command failed: '+(str(error) if isinstance(error,RuntimeError) else type(error).__name__)+'. Existing data retained.',file=sys.stderr)
        sys.exit(1)
