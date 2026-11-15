#!/usr/bin/env python3
"""Real prior application artifacts -> current installed runtime, public observations."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

current=Path(sys.argv[1]).resolve()
for version,previous in enumerate(map(Path,sys.argv[2:]),1):
    with tempfile.TemporaryDirectory(prefix='idea-capture-installed-migration-') as tmp:
        state=Path(tmp);env=dict(os.environ,IDEA_CAPTURE_STATE_DIR=tmp)
        env.pop('IDEA_CAPTURE_BACKEND_URL',None)
        process=None
        def call(route,body=None):
            d=json.loads((state/'service.json').read_text())
            req=urllib.request.Request('http://127.0.0.1:'+str(d['port'])+route,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+d['token'],'Content-Type':'application/json'},method='GET' if body is None else 'PUT')
            with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
        def start(launcher):
            global process
            process=subprocess.Popen([str(launcher),'--service'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for _ in range(200):
                try:
                    if process.poll() is not None:raise AssertionError('Migration process exited')
                    call('/v1/queue');return
                except (OSError,ValueError):time.sleep(.05)
            raise AssertionError('Service not ready')
        def stop():
            if process and process.poll() is None:process.terminate();process.wait(timeout=10)
        def captures():return [row['capture'] for row in call('/v1/queue')]
        try:
            start(previous)
            cmd=dict(version=1,comment='  Actual previous accepted capture 🐈\nline 2  ')
            if version==2:cmd.update(captureId=str(uuid.uuid4()),capturedAt='2026-11-14T23:59:58-11:00')
            route='/v1/submissions/'+str(uuid.uuid4());call(route,cmd);old=captures();stop()
            for capture in old:capture.update(source=None,category=None)
            start(current);assert captures()==old;stop();start(current);assert captures()==old;stop()
            # Unsupported-version fixture changes ONLY synthetic version metadata.
            db=state/'queue.sqlite'
            with sqlite3.connect(db) as connection:connection.execute('PRAGMA user_version=999')
            process=subprocess.Popen([str(current),'--service'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            assert process.wait(timeout=10)!=0
            with sqlite3.connect(db) as connection:connection.execute('PRAGMA user_version=4')
            start(current);assert captures()==old
            print('PASS real schema'+str(version)+' -> installed schema4, restart and unsupported-version refusal retain exact accepted capture')
        finally:stop()
