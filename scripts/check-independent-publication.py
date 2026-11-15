#!/usr/bin/env python3
"""Real loopback -> verified HTTPS -> independent backend/store/Inbox."""
from datetime import datetime, timedelta
import concurrent.futures
import re
import http.client
import http.server
import json
import os
from pathlib import Path
import socket
import sys
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
JAVA = os.environ.get('JAVA_HOME', '')
processes = []
def await_value(fn, message):
    last = None
    for _ in range(240):
        try:
            last = fn()
            if last: return last
        except (OSError, ValueError, urllib.error.URLError): pass
        time.sleep(.05)
    raise AssertionError((message, last))
def request(url, method='GET', body=None, token=None, context=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {'Content-Type': 'application/json'}
    if token: headers['Authorization'] = 'Bearer ' + token
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), context=context, timeout=4) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, json.load(e)
def launch(module, env, main=None):
    command = [str(ROOT / module / 'build/install' / module / 'bin' / module)]
    if '--packaged' in sys.argv:
        command = [str(ROOT/'desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture'), '--backend' if module=='backend' else '--service']
    if main:
        command = [JAVA + '/bin/java', '-cp', (ROOT / module / 'build/fault-classpath.txt').read_text(), main]
    environment=dict(os.environ); environment.pop("IDEA_CAPTURE_BACKEND_URL",None); environment.update(env)
    p = subprocess.Popen(command, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    processes.append(p)
    return p
def stop(p):
    if p.poll() is None: p.terminate(); p.wait(timeout=10)
with tempfile.TemporaryDirectory(prefix='idea-capture-delivery-') as temp:
    t = Path(temp); vault=t/'vault'; vault.mkdir(); inbox = vault/'inbox'; inbox.mkdir(); backend = t/'backend'; backend.mkdir(); client = t/'client'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(t/'key.pem'),'-out',str(t/'cert.pem'),'-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run([JAVA+'/bin/keytool','-importcert','-noprompt','-alias','synthetic-ca','-file',str(t/'cert.pem'),'-keystore',str(t/'trust.p12'),'-storepass','synthetic-test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    with socket.socket() as s: s.bind(('127.0.0.1',0)); backend_port = s.getsockname()[1]
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.forward()
        def do_PUT(self): self.forward()
        def forward(self):
            conn = http.client.HTTPConnection('127.0.0.1', backend_port, timeout=4)
            try:
                conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
                r=conn.getresponse(); data=r.read(); self.send_response(r.status); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(data)
            except OSError:
                try: self.send_error(503)
                except OSError: pass  # Expected when a fault kills the requesting process.
            finally: conn.close()
        def log_message(self,*args): pass
    proxy = http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(t/'cert.pem',t/'key.pem'); proxy.socket=tls.wrap_socket(proxy.socket,server_side=True)
    threading.Thread(target=proxy.serve_forever,daemon=True).start()
    endpoint=f'https://localhost:{proxy.server_port}'
    context=ssl.create_default_context(cafile=str(t/'cert.pem'))
    benv={'IDEA_CAPTURE_VAULT':str(vault),'IDEA_CAPTURE_BACKEND_STATE_DIR':str(backend),'IDEA_CAPTURE_INBOX':str(inbox),'IDEA_CAPTURE_BACKEND_PORT':str(backend_port)}
    cenv={'IDEA_CAPTURE_STATE_DIR':str(client),'IDEA_CAPTURE_BACKEND_URL':endpoint,'JAVA_TOOL_OPTIONS':f'-Djavax.net.ssl.trustStore={t}/trust.p12 -Djavax.net.ssl.trustStorePassword=synthetic-test'}
    def service():
        def ready():
            d=json.loads((client/'service.json').read_text())
            return d if request(f"http://127.0.0.1:{d['port']}/v1/queue",token=d['token'])[0]==200 else None
        return await_value(ready,'client discovery')
    def local(route,method='GET',body=None): return request(f"http://127.0.0.1:{d['port']}"+route,method,body,d['token'])
    def remote(id,method='GET',body=None): return request(endpoint+'/v1/captures/'+id,method,body,context=context)
    def command(comment='  Точная мысль 🐈\nnext line\n  ', **extra):
        return dict(version=1,comment=comment,captureId=str(uuid.uuid4()),capturedAt='2026-11-14T23:59:58.123-11:00',**extra)
    try:
        cp=launch('client-service',cenv);d=service()
        control=t/'slow';control.mkdir()
        bp=launch('backend',dict(benv,TEST_CONTROL=str(control),TEST_PHASE='prepared'),'org.ideacapture.backend.FaultBackendKt')
        slow=command('Slow backend publication')
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',slow)[0]==200
        await_value(lambda:(control/'reached').exists(),'slow prepared publication')
        healthy=command('Independent backend publication')
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',healthy)[0]==200
        await_value(lambda:remote(healthy['captureId'])[0]==200 and remote(healthy['captureId'])[1]['state']=='delivered','healthy publication while first paused')
        await_value(lambda:all(x['capture']['id']!=healthy['captureId'] for x in local('/v1/queue')[1]),'independent cleanup')
        assert any(x['capture']['id']==slow['captureId'] for x in local('/v1/queue')[1])
        (control/'release').touch()
        await_value(lambda:local('/v1/queue')[1]==[],'slow publication cleanup')
        assert sum(healthy['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        assert sum(slow['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        print('PASS A10: paused real backend prepared publication cannot stop independent delivery and cleanup')
    finally:
        for p in processes: stop(p)
        proxy.shutdown()
