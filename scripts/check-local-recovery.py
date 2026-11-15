#!/usr/bin/env python3
"""Actual process death/storage faults; all assertions use authenticated HTTP.
Build :client-service:faultHarnessClasspath :client-service:installDist first.
Pass --previous-launcher for the actual previous schema-1 application artifact.
"""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid

parser = argparse.ArgumentParser()
parser.add_argument('--previous-launcher', type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
java = Path(os.environ['JAVA_HOME']) / 'bin/java'
classpath = (root / 'client-service/build/fault-classpath.txt').read_text()
launcher = root / 'client-service/build/install/client-service/bin/client-service'

class Service:
    def __init__(self, state):
        self.state = state
        self.process = None
        self.discovery = None
    def start(self, phase=None, ready=True, previous=False):
        self.marker = self.state / 'checkpoint'
        self.marker.unlink(missing_ok=True)
        command = [str(args.previous_launcher if previous else launcher), '--service']
        if phase:
            command = [str(java), '-cp', classpath, 'org.ideacapture.service.FaultServiceKt', phase, str(self.marker)]
        env = dict(os.environ, IDEA_CAPTURE_STATE_DIR=str(self.state))
        env.pop("IDEA_CAPTURE_BACKEND_URL", None)  # Includes native/ENOSPC users of this fixture.
        self.process = subprocess.Popen(command, env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if ready:
            for _ in range(200):
                if self.process.poll() is not None:
                    raise AssertionError(self.process.stderr.read().decode())
                try:
                    self.discovery = json.loads((self.state / 'service.json').read_text())
                    if self.call('GET', '/v1/queue')[0] == 200:
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(.025)
            raise AssertionError('No authenticated discovery')
    def stop(self, kill=False):
        if self.process and self.process.poll() is None:
            self.process.kill() if kill else self.process.terminate()
            self.process.wait(timeout=10)
        if self.process:
            self.process.stderr.close()
    def checkpoint(self):
        for _ in range(400):
            if self.marker.exists(): return
            if self.process.poll() is not None: raise AssertionError(self.process.stderr.read().decode())
            time.sleep(.025)
        raise AssertionError('Checkpoint not reached')
    def call(self, method, path, body=None):
        headers = {'Authorization': 'Bearer ' + self.discovery['token'], 'Content-Type': 'application/json'}
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.discovery['port']}{path}", headers=headers, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as response: return response.status, json.load(response)
        except urllib.error.HTTPError as error: return error.code, json.load(error)
    def queue(self):
        status, result = self.call('GET', '/v1/queue'); assert status == 200
        return result

def command(text='  crash boundary\nТочная мысль 🐈  '):
    return {'version': 1, 'comment': text, 'captureId': str(uuid.uuid4()), 'capturedAt': '2026-11-15T19:20:21.123456789-03:30'}
def route(): return '/v1/submissions/' + str(uuid.uuid4())

def run():
    with tempfile.TemporaryDirectory(prefix='idea-capture-owners-') as tmp:
        services = [Service(Path(tmp)), Service(Path(tmp))]
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                starts = [pool.submit(s.start) for s in services]
                outcomes = []
                for result in starts:
                    try: result.result(timeout=10); outcomes.append(True)
                    except AssertionError: outcomes.append(False)
            # A loser can briefly discover the winner before exiting. The process
            # lock, rather than which start() observes discovery first, owns work.
            time.sleep(.3)
            owners = [s for s in services if s.process.poll() is None]
            assert len(owners) == 1, outcomes
            owner = owners[0]
            assert owner.call('PUT', route(), command('single concurrent owner'))[0] == 200
            assert len(owner.queue()) == 1
            print('PASS A09: simultaneous fresh process starts leave exactly one effective queue owner')
        finally:
            for s in services: s.stop()
    # Kill a blocked actual request on either side of the real SQLite COMMIT.
    for phase, committed in [('beforecommit', False), ('aftercommit', True)]:
        with tempfile.TemporaryDirectory(prefix='idea-capture-crash-') as tmp:
            s = Service(Path(tmp)); body = command(); path = route()
            try:
                s.start(phase)
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    lost = pool.submit(s.call, 'PUT', path, body)
                    s.checkpoint(); s.stop(kill=True)
                    try: lost.result(timeout=3)
                    except (OSError, ValueError): pass
                    else: raise AssertionError('Killed request was acknowledged')
                s.start()
                recovered = s.call('GET', path)
                assert recovered[0] == (200 if committed else 404), recovered
                assert len(s.queue()) == int(committed)
                status, saved = s.call('PUT', path, body); assert status == 200
                assert saved['captureId'] == body['captureId'] and saved['capturedAt'] == body['capturedAt']
                assert len(s.queue()) == 1 and s.queue()[0]['capture']['comment'] == body['comment']
                # Actual post-ack death; repeated simultaneous Save is one capture.
                s.stop(kill=True); s.start()
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(lambda _: s.call('PUT', path, body), range(16)))
                assert all(result == (200, saved) for result in results)
                assert len(s.queue()) == 1
                print('PASS A06/A07:', phase, 'actual SIGKILL, status recovery, repeated Save and post-ack restart')
            finally: s.stop()
    # Receipt survives delivery cleanup until accounted; ACK cannot cause delayed
    # requests to invent a new permanent identity even after all content is gone.
    with tempfile.TemporaryDirectory(prefix='idea-capture-cleanup-') as tmp:
        s = Service(Path(tmp)); body = command(); path = route()
        try:
            s.start(); status, saved = s.call('PUT', path, body); assert status == 200
            assert s.call('PUT', path, dict(body, comment='changed'))[0] == 409
            assert s.call('PUT', path, dict(body, capturedAt='2026-11-15T20:20:21-03:30'))[0] == 409
            assert s.call('PUT', path, dict(body, captureId=str(uuid.uuid4())))[0] == 409
            s.stop(); s.start('cleanup')
            assert s.queue() == [] and s.call('GET', path)[0] == 404
            ack = {'inputFingerprint': saved['inputFingerprint']}
            assert s.call('POST', path + '/accounted', ack)[0] == 200
            assert s.queue() == []
            # No local capture metadata remains. A delayed command re-owns exactly
            # the original identity/time for future authoritative backend replay.
            assert s.call('PUT', path, body) == (200, saved)
            assert len(s.queue()) == 1 and s.queue()[0]['capture']['id'] == body['captureId']
            assert s.call('POST', path + '/accounted', {'inputFingerprint': 'wrong'})[0] == 409
            for _ in range(2): assert s.call('POST', path + '/accounted', ack)[0] == 200
            assert s.call('GET', path) == (200, saved)  # pending content still owns it
            s.stop(); s.start('cleanup')
            assert s.call('GET', path)[0] == 404
            assert s.call('POST', path + '/accounted', ack)[0] == 200 and s.queue() == []
            assert s.call('PUT', path, body) == (200, saved)
            print('PASS A06: lost result, content cleanup, consumed/repeated ACK and delayed PUT preserve original ID/time')
        finally: s.stop()
    # Real SQLite storage exhaustion through a platform fault port, no fake DB.
    with tempfile.TemporaryDirectory(prefix='idea-capture-full-') as tmp:
        s = Service(Path(tmp)); old = command('earlier capture'); path = route()
        try:
            s.start(); assert s.call('PUT', path, old)[0] == 200; earlier = s.queue(); s.stop()
            s.start('full'); big = command('x' * 1048576); failed = route()
            status, error = s.call('PUT', failed, big)
            assert status == 503 and error['code'] == 'save_not_committed' and error['cause'] == 'storage_full', (status, error)
            assert 'Free space' in error['error']
            assert s.queue() == earlier and s.call('GET', failed)[0] == 404
            s.stop(); s.start()
            assert s.call('PUT', failed, big)[0] == 200
            assert len(s.queue()) == 2 and s.queue()[0] == earlier[0]
            print('PASS A04: real SQLite FULL retains earlier capture, reports no commit, repaired retry succeeds')
            s.stop()
            db = Path(tmp) / 'queue.sqlite'; db.chmod(0o400)
            try:
                s.start()
                status, error = s.call('PUT', route(), command('permission denied'))
                assert status == 503 and error['code'] == 'save_not_committed' and error['cause'] == 'storage_access', (status, error)
                assert 'permissions or access' in error['error']
                assert len(s.queue()) == 2
            finally: s.stop(); db.chmod(0o600)
            s.start(); assert len(s.queue()) == 2
            print('PASS A04: actual database permission denial fails closed; repair preserves captures')
        finally: s.stop()
    # Initialization death before schema COMMIT; restart uses actual SQLite rollback.
    with tempfile.TemporaryDirectory(prefix='idea-capture-schema-') as tmp:
        s = Service(Path(tmp))
        try:
            s.start('schema', ready=False); s.checkpoint(); s.stop(kill=True)
            s.start(); assert s.queue() == []
            assert s.call('PUT', route(), command())[0] == 200
            original = s.queue()
            s.stop()
            # Fixture mutation is setup only; observations remain public API/process behavior.
            with sqlite3.connect(Path(tmp) / 'queue.sqlite') as db: db.execute('PRAGMA user_version=999')
            s.start(ready=False); s.process.wait(timeout=5); assert s.process.returncode != 0; s.stop()
            with sqlite3.connect(Path(tmp) / 'queue.sqlite') as db: db.execute('PRAGMA user_version=4')
            s.start(); assert s.queue() == original
            print('PASS A09: schema initialization interrupted transaction recovers; future schema fails without reset')
        finally: s.stop()
    if args.previous_launcher:
        with tempfile.TemporaryDirectory(prefix='idea-capture-upgrade-') as tmp:
            s = Service(Path(tmp)); path = route(); text = 'previous real artifact\nТочный текст'
            try:
                s.start(previous=True)
                status, old = s.call('PUT', path, {'version': 1, 'comment': text}); assert status == 200
                old.update(uncertaintyToken=None, reason=None, resolution=None, errorCode=None)
                old['capture'].update(source=None, category=None)  # Added optional fields are semantically absent.
                s.stop()
                s.start('schema', ready=False); s.checkpoint(); s.stop(kill=True)
                s.start()
                assert s.queue() == [old]
                status, receipt = s.call('GET', path); assert status == 200
                body = {'version': 1, 'comment': text, 'captureId': old['capture']['id'], 'capturedAt': old['capture']['capturedAt']}
                assert s.call('PUT', path, body) == (200, receipt)
                s.stop(); s.start(); assert s.queue() == [old]
                print('PASS A09: actual previous v1 artifact, interrupted migration, exact identity/content and second restart')
            finally: s.stop()

if __name__ == '__main__': run()
