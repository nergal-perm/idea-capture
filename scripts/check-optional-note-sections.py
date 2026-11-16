#!/usr/bin/env python3
"""Check optional Markdown sections through an isolated real backend/Inbox."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid


def request(url, capture=None):
    data = None if capture is None else json.dumps(capture).encode()
    with urllib.request.urlopen(urllib.request.Request(
        url, data=data, headers={'Content-Type': 'application/json'},
        method='GET' if data is None else 'PUT',
    ), timeout=2) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix='idea-capture-optional-sections-') as directory:
    root = Path(directory)
    inbox = root / 'vault' / 'Inbox'
    inbox.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith('IDEA_CAPTURE_')}
    env.update(IDEA_CAPTURE_VAULT=str(inbox.parent), IDEA_CAPTURE_INBOX=str(inbox),
               IDEA_CAPTURE_BACKEND_STATE_DIR=str(root / 'backend'), IDEA_CAPTURE_BACKEND_PORT=str(port))
    with (root / 'backend.log').open('w') as log:
        process = subprocess.Popen(sys.argv[1:], env=env, stdout=log, stderr=log)
        try:
            cases = [
                ('comment-only', None, ['Comment']),
                ('manual-title', {'text': '', 'context': {'title': {'value': 'Test title', 'provenance': 'manual'}}},
                 ['Source context', 'Title (manual)', 'Comment']),
                ('empty-context', {'text': '', 'context': {}}, ['Comment']),
                ('blank-context-field', {'text': '', 'context': {'title': {'value': '', 'provenance': 'manual'}}}, ['Comment']),
                ('source-with-empty-context', {'text': 'Selected text', 'context': {}}, ['Source material', 'Comment']),
                ('source-only', {'text': 'Selected text'}, ['Source material']),
            ]
            failures = []
            for name, source, expected in cases:
                capture = dict(id=str(uuid.uuid4()), comment='' if name == 'source-only' else 'Test thought\nSecond line ё',
                               capturedAt='2026-11-16T12:00:00+04:00', localDate='2026-11-16', utcOffset='+04:00')
                if source is not None:
                    capture['source'] = source
                url = f'http://127.0.0.1:{port}/v1/captures/{capture["id"]}'
                deadline = time.monotonic() + 15
                while True:
                    try:
                        request(url, capture)
                        break
                    except urllib.error.URLError:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            raise
                        time.sleep(.05)
                while request(url)['state'] != 'delivered':
                    assert time.monotonic() < deadline, 'Delivery timed out'
                    time.sleep(.05)
                notes = [p.read_text() for p in inbox.glob('*.md') if capture['id'] in p.read_text()]
                assert len(notes) == 1, name
                note = notes[0]
                headings = [line.lstrip('# ') for line in note.splitlines() if line.startswith('##')]
                if headings != expected:
                    failures.append(f'{name}: expected {expected}, got {headings}')
                assert capture['comment'] in note
                if source and source['text']:
                    assert source['text'] in note
                if name == 'manual-title':
                    assert 'Test title' in note
            assert not failures, '\n'.join(failures)
            print('PASS: optional sections, manual title, exact text and source-only capture')
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
