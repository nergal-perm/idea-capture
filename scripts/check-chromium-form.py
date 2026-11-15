#!/usr/bin/env python3
"""Chromium adapter -> production Compose -> real loopback/SQLite -> verified HTTPS -> Inbox.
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
        # Native mode consumes an already proved synthetic Chromium Copy and leaves its
        # window focused; default mode exercises the OS boundary with synthetic tools.
        native = os.environ.get('IDEA_CAPTURE_CHROMIUM_NATIVE') == '1'
        bindir=t/'bin'; bindir.mkdir()
        if not native:
            for name, body in {
                'hyprctl': "import json; print(json.dumps({'address':'0x123','pid':123,'class':'chromium'}))",
                'wl-paste': "import sys; sys.stdout.buffer.write(b'text/plain\\nchromium/x-source-url\\n' if '--list-types' in sys.argv else ('https://example.invalid/selection' if sys.argv[-1]=='chromium/x-source-url' else '  Привет Ω 😀\\nLine two — café\\n  ').encode())",
            }.items():
                p=bindir/name; p.write_text('#!/usr/bin/env python3\n'+body+'\n'); p.chmod(0o700)
        launcher=bindir/'form-launcher'
        launcher.write_text('#!/usr/bin/env python3\nimport os,subprocess,sys\nfrom pathlib import Path\nsys.exit(subprocess.call([os.environ["TEST_JAVA"],"-Djava.awt.headless=true","-cp",os.environ["TEST_FORM_CP"],"org.ideacapture.desktop.FormHarnessKt","chromiumAdapterSourceTravelsThroughTheActualForm"],stdin=sys.stdin.buffer))\n')
        launcher.chmod(0o700)
        captures=[]
        for comment in ['0','1']:
            before={c['capture']['id'] for c in get_queue(client)}
            runenv=dict(env,TEST_CHROMIUM_COMMENT=comment,TEST_JAVA=str(JAVA),TEST_FORM_CP=(ROOT/'desktop/build/form-classpath.txt').read_text())
            if not native: runenv['PATH']=str(bindir)+':'+os.environ['PATH']
            result=subprocess.run(['python3',str(ROOT/'scripts/capture-chromium.py'),'--launcher',str(launcher)],env=runenv,capture_output=True,text=True,timeout=40)
            assert result.returncode==0,result.stdout+result.stderr
            added=[c['capture'] for c in get_queue(client) if c['capture']['id'] not in before]
            assert len(added)==1
            c=added[0]; captures.append(c)
            assert c['source']['text']=='  Привет Ω 😀\nLine two — café\n  '
            assert c['source']['context']['application']=={'value':'Chromium','provenance':'received'}
            assert c['source']['context'].get('filename') is None
            assert c['source']['context']['url']['provenance']=='received'
            assert c['comment']==('  Original Chromium thought Ω\n  ' if comment=='1' else '')
            assert c['category']==('idea' if comment=='1' else None)
            assert c['source']['context'].get('title')==({'value':'Author completed title','provenance':'manual'} if comment=='1' else None)
            print('PASS actual Chromium adapter -> Compose source/comment case',comment,flush=True)
        benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port),TZ='Pacific/Kiritimati')
        bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:get_queue(client)==[],'confirmed delivery silently removes all captures')
        notes=list(inbox.glob('*.md'))
        assert len(notes)==2
        for c in captures:
            note=[p.read_text() for p in notes if c['id'] in p.read_text()]
            assert len(note)==1; note=note[0]
            assert c['capturedAt'] in note and 'capturedOn: "'+c['localDate']+'"' in note and 'utcOffset: "-11:00"' in note
            assert c['comment'] in note
            if c['source']:
                assert c['source']['text'] in note
                for key,value in (c['source'].get('context') or {}).items():
                    if value: assert value['value'] in note and '('+value['provenance']+')' in note
            if c['category']: assert 'category: "'+c['category']+'"' in note
            assert 'contextDate' not in note
        print('PASS A01/A04: Chromium adapter -> actual Compose -> durable local queue -> verified HTTPS -> two exact Inbox notes; missing/manual title, source-only and separate comment/category',flush=True)
    finally:
        stop(cp)
        if bp: stop(bp)
        proxy.shutdown(); proxy.server_close()
