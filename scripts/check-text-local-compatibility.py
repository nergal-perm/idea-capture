#!/usr/bin/env python3
"""A retained #16 artifact creates the real schema2/receipt fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

previous=Path(sys.argv[1]).resolve()
current=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix='idea-capture-text-compatibility-') as temp:
    env=dict(os.environ,IDEA_CAPTURE_STATE_DIR=temp)
    env.pop('IDEA_CAPTURE_BACKEND_URL',None)
    process=None
    def start(launcher):
        global process,d
        process=subprocess.Popen([str(launcher),'--service'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(200):
            try:
                d=json.loads((Path(temp)/'service.json').read_text())
                if request('/v1/queue')[0]==200:return
            except (OSError,ValueError):pass
            time.sleep(.05)
        raise AssertionError('discovery unavailable')
    def request(route,body=None):
        req=urllib.request.Request(f"http://127.0.0.1:{d['port']}"+route,headers={'Authorization':'Bearer '+d['token'],'Content-Type':'application/json'},data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),method='GET' if body is None else 'PUT')
        with urllib.request.urlopen(req,timeout=5) as response:return response.status,json.load(response)
    def compatible_queue():
        result=request('/v1/queue')
        for entry in result[1]:
            for key in ('uncertaintyToken','reason','resolution','errorCode'):
                if entry.get(key) is None: entry.pop(key,None)
            for key in ('source','category'):
                if entry['capture'].get(key) is None: entry['capture'].pop(key,None)
        return result
    def stop():
        process.terminate();process.wait(timeout=10)
    try:
        start(previous)
        command=dict(version=1,comment='  Retained old wording 🐈\nsecond line\n',captureId=str(uuid.uuid4()),capturedAt='2026-11-14T23:59:58.123-11:00')
        route='/v1/submissions/'+str(uuid.uuid4())
        old=request(route,command);pending=request('/v1/queue')
        stop();start(current)
        assert request(route)==old and request(route,command)==old
        assert compatible_queue()==pending
        stop();start(current)
        assert request(route)==old and compatible_queue()==pending
        print('PASS A05/A06: actual prior #16 immutable description and operational fingerprint survive expanded v1 contract across restarts')
    finally:
        if process is not None and process.poll() is None:stop()
