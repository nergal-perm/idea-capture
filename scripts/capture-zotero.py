#!/usr/bin/env python3
"""Receive a reader-selected SourceMaterial over stdin; open the shared form."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description='Invoked by the Zotero reader extension with selected source on UTF8 stdin.')
    parser.add_argument('--launcher',default=os.environ.get('IDEA_CAPTURE_LAUNCHER') or shutil.which('idea-capture'))
    parser.add_argument('--zotero-pid',required=True,type=int)
    args=parser.parse_args()
    try:
        if not args.launcher or args.zotero_pid<=0: raise ValueError('Launcher or origin unavailable')
        if subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0: raise ValueError('Desktop locked')
        source=json.loads(sys.stdin.buffer.read().decode('utf-8',errors='strict'))
        if not isinstance(source,dict) or not isinstance(source.get('text'),str) or not source['text']: raise ValueError('No selected text')
        origin=json.loads(subprocess.run(['hyprctl','activewindow','-j'],check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5).stdout)
        address=origin.get('address','');pid=origin.get('pid')
        if origin.get('class','').lower()!='zotero' or type(pid) is not int or pid!=args.zotero_pid or not re.fullmatch(r'0x[0-9a-fA-F]{1,16}',address): raise ValueError('Reader no longer focused')
        return subprocess.run([args.launcher,'--source-stdin','--return-window',address,'--return-pid',str(pid)],input=json.dumps(source,ensure_ascii=False).encode('utf-8')).returncode
    except (OSError,ValueError,subprocess.SubprocessError):
        print('Cannot open Zotero source. Invoke Capture selection from the focused reader and retry. No capture was saved.',file=sys.stderr)
        return 1

if __name__=='__main__': sys.exit(main())
