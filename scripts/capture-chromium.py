#!/usr/bin/env python3
"""Explicit Chromium Copy -> source form. No capture persistence or delivery here."""
import argparse
import json
import re
import subprocess
import sys
from urllib.parse import urlsplit

def output(*args):
    # Timeout bounds a broken native source, without imposing a text-size policy.
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=5, check=True).stdout

def main():
    parser = argparse.ArgumentParser(description='Copy a Chromium selection, then invoke while that Chromium window is focused. Pass the IdeaCapture executable path.')
    parser.add_argument('--launcher', required=True)
    args = parser.parse_args()
    try:
        if subprocess.run(['pgrep', '-x', 'hyprlock'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            raise ValueError('Desktop is locked')
        origin = json.loads(output('hyprctl', 'activewindow', '-j'))
        if origin.get('class', '').lower() not in ('chromium', 'chromium-browser'):
            raise ValueError('Focus the originating Chromium window')
        address, pid = origin.get('address', ''), origin.get('pid', 0)
        if not re.fullmatch(r'0x[0-9a-fA-F]{1,16}', address) or not isinstance(pid, int) or pid <= 0:
            raise ValueError('Originating window unavailable')
        raw = output('wl-paste', '--no-newline', '--type', 'text/plain')
        text = raw.decode('utf-8', errors='strict')
        if not text:
            raise ValueError('Copy a nonempty selection first')
        context = {'application': {'value': 'Chromium', 'provenance': 'received'}}
        types = output('wl-paste', '--list-types').decode('utf-8').splitlines()
        if 'chromium/x-source-url' in types:
            # Optional context never replaces the selected passage. No HTML/title inference.
            try:
                url = output('wl-paste', '--no-newline', '--type', 'chromium/x-source-url').decode('utf-8', errors='strict')
                if url and not any(ord(c) <= 32 for c in url) and urlsplit(url).scheme:
                    context['url'] = {'value': url, 'provenance': 'received'}
            except (ValueError, OSError):
                pass
        if output('wl-paste', '--no-newline', '--type', 'text/plain') != raw:
            raise ValueError('Clipboard changed; copy the selection again')
        current = json.loads(output('hyprctl', 'activewindow', '-j'))
        if current.get('address') != address or current.get('pid') != pid:
            raise ValueError('Source window changed; invoke again from Chromium')
        payload = json.dumps({'text': text, 'context': context}, ensure_ascii=False).encode('utf-8')
        return subprocess.run([args.launcher, '--source-stdin', '--return-window', address, '--return-pid', str(pid)], input=payload).returncode
    except (OSError, ValueError, subprocess.SubprocessError):
        print('Cannot open Chromium source. Copy the selection and retry from its Chromium window. No capture was saved.', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
