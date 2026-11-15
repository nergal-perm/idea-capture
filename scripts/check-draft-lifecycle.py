#!/usr/bin/env python3
"""Production Compose semantics -> real loopback/SQLite -> verified HTTPS -> Inbox.
No native keyboard input. All data, certificates and state are synthetic/temporary.
Build :desktop:formHarnessClasspath :client-service:installDist :backend:installDist first.
"""
from datetime import datetime, timedelta, timezone
import http.client
import http.server
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
JAVA = Path(os.environ['JAVA_HOME']) / 'bin/java'

def wait_for(fn, description):
    for _ in range(400):
        try:
            value = fn()
            if value: return value
        except (OSError, ValueError): pass
        time.sleep(.05)
    raise AssertionError(description)

def get_queue(state):
    d = json.loads((state/'service.json').read_text())
    req = urllib.request.Request(f"http://127.0.0.1:{d['port']}/v1/queue", headers={'Authorization':'Bearer '+d['token']})
    with urllib.request.urlopen(req, timeout=4) as response: return json.load(response)

def stop(process):
    if process.poll() is None: process.terminate(); process.wait(timeout=10)

with tempfile.TemporaryDirectory(prefix='idea-capture-form-') as tmp:
    t=Path(tmp); client=t/'client'; vault=t/'vault'; vault.mkdir(); inbox=vault/'Inbox'; inbox.mkdir(); backend=t/'backend'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(t/'key.pem'),'-out',str(t/'cert.pem'),'-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run([str(JAVA.parent/'keytool'),'-importcert','-noprompt','-alias','synthetic-ca','-file',str(t/'cert.pem'),'-keystore',str(t/'trust.p12'),'-storepass','synthetic-test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.forward()
        def do_PUT(self): self.forward()
        def forward(self):
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
            try:
                conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
                response=conn.getresponse(); data=response.read(); self.send_response(response.status); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(data)
            except OSError: self.send_error(503)
            finally: conn.close()
        def log_message(self,*args): pass
    proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(t/'cert.pem',t/'key.pem'); proxy.socket=tls.wrap_socket(proxy.socket,server_side=True)
    threading.Thread(target=proxy.serve_forever,daemon=True).start()
    env=dict(os.environ,TEST_FORM_CAMPAIGN="1",IDEA_CAPTURE_STATE_DIR=str(client),IDEA_CAPTURE_BACKEND_URL=f'https://localhost:{proxy.server_port}',TZ='Pacific/Pago_Pago',JAVA_TOOL_OPTIONS=f'-Djavax.net.ssl.trustStore={t}/trust.p12 -Djavax.net.ssl.trustStorePassword=synthetic-test')
    cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    bp=None
    try:
        wait_for(lambda:(client/'service.json').exists() and get_queue(client)==[], 'local discovery')
        before = get_queue(client)
        result=subprocess.run([str(JAVA),'-Djava.io.tmpdir='+tmp,'-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt','dismissedDraftResumesAndIncomingSourceNeedsExplicitReplacement'],env=env,capture_output=True,text=True,timeout=40)
        assert result.returncode==0, result.stdout+result.stderr
        captures = get_queue(client)
        assert len(captures)==1
        capture=captures[0]['capture']
        assert capture['source']['text']=='Incoming second source' and capture['comment']=='' and capture['category'] is None
        stop(cp)
        cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:len(get_queue(client))==1,'saved capture survives UI and service restart')
        benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port),TZ='Pacific/Kiritimati')
        bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:get_queue(client)==[],'headless delivery silently clears saved capture')
        notes=list(inbox.glob('*.md'))
        assert len(notes)==1 and 'Incoming second source' in notes[0].read_text() and 'Retained thought' not in notes[0].read_text()
        print('PASS actual Compose draft dismiss/resume/warned replacement -> public durable queue -> verified HTTPS -> one Inbox note',flush=True)
    finally:
        stop(cp)
        if bp is not None: stop(bp)
        proxy.shutdown(); proxy.server_close()
