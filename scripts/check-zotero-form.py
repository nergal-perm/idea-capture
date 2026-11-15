#!/usr/bin/env python3
"""Actual Zotero popup -> production Compose -> real queue -> verified HTTPS -> Inbox.
Interactive native campaign: install extension and configure helper from EVIDENCE/ready.
No native keyboard input. All data, certificates and state are synthetic/temporary.
Build :desktop:formHarnessClasspath :client-service:installDist :backend:installDist first.
"""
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

with tempfile.TemporaryDirectory(prefix='idea-capture-zotero-form-') as tmp:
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
        evidence=Path(os.environ['IDEA_CAPTURE_ZOTERO_EVIDENCE']); evidence.mkdir(parents=True,exist_ok=True)
        phase=evidence/'phase'; phase.write_text('snapshot')
        launcher=evidence/'form-launcher'
        launcher.write_text('#!/usr/bin/env python3\nimport os,subprocess,sys\nfrom pathlib import Path\nenv=dict(os.environ,TEST_FORM_CAMPAIGN="1",IDEA_CAPTURE_STATE_DIR='+repr(str(client))+',TEST_ZOTERO_KIND=Path('+repr(str(phase))+').read_text())\nsys.exit(subprocess.call(['+repr(str(JAVA))+',"-Djava.awt.headless=true","-cp",'+repr((ROOT/'desktop/build/form-classpath.txt').read_text())+',"org.ideacapture.desktop.FormHarnessKt","zoteroReaderSourceTravelsThroughTheActualForm"],stdin=sys.stdin.buffer,env=env))\n')
        launcher.chmod(0o700)
        helper=evidence/'idea-capture-zotero'
        helper.write_text('#!/usr/bin/env python3\nimport os,sys\nos.execv('+repr(str(ROOT/'scripts/capture-zotero.py'))+',['+repr(str(ROOT/'scripts/capture-zotero.py'))+',"--launcher",'+repr(str(launcher))+']+sys.argv[1:])\n')
        helper.chmod(0o700)
        (evidence/'ready').write_text(str(helper))
        print('READY: actual Zotero extension must invoke helper; snapshot then PDF',flush=True)
        captures=[]
        for kind in ['snapshot','pdf']:
            phase.write_text(kind)
            before={c['capture']['id'] for c in get_queue(client)}
            deadline=time.monotonic()+900
            added=[]
            while time.monotonic()<deadline:
                added=[c['capture'] for c in get_queue(client) if c['capture']['id'] not in before]
                if added: break
                time.sleep(.1)
            assert len(added)==1, 'Actual reader popup/form did not save one capture'
            c=added[0];captures.append(c)
            pdf=kind=='pdf'
            assert c['source']['text']==('Привет Ω 😀\nLine two — café' if pdf else '  Привет Ω 😀\nLine two — café\n  ')
            expected_context={
                'title': {'value':'Synthetic bibliographic title Ω' if pdf else 'Author completed snapshot title','provenance':'received' if pdf else 'manual'},
                'url': {'value':'https://example.invalid/synthetic-book' if pdf else 'https://example.invalid/manual-snapshot','provenance':'received' if pdf else 'manual'},
                'application': {'value':'Zotero','provenance':'received'},
                'filename': {'value':'synthetic-reader.pdf' if pdf else 'selection.html','provenance':'received'}
            }
            assert c['source']['context']==expected_context,c['source']['context']
            assert c['comment']==('  Original Zotero thought Ω\n  ' if pdf else '')
            assert c['category']==('question' if pdf else None)
            (evidence/(kind+'-saved.json')).write_text(json.dumps(c,ensure_ascii=False,indent=2))
            (evidence/(kind+'-saved')).write_text('observed durable public queue result')
            print('PASS actual Zotero selection -> production extension/helper -> Compose -> real durable queue:',kind,flush=True)
        benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port),TZ='Pacific/Kiritimati')
        bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:get_queue(client)==[],'confirmed delivery silently removes all captures')
        notes=list(inbox.glob('*.md'))
        assert len(notes)==2
        for c in captures:
            note=[p.read_text() for p in notes if c['id'] in p.read_text()]
            assert len(note)==1; note=note[0]
            (evidence/(c['id']+'.md')).write_text(note)
            assert c["capturedAt"] in note and f'capturedOn: "{c["localDate"]}"' in note and f'utcOffset: "{c["utcOffset"]}"' in note
            assert c['comment'] in note
            if c['source']:
                assert c['source']['text'] in note
                for key,value in (c['source'].get('context') or {}).items():
                    if value: assert value['value'] in note and '('+value['provenance']+')' in note
            if c['category']: assert 'category: "'+c['category']+'"' in note
            assert 'contextDate' not in note
        (evidence/'delivered').write_text('two exact verified HTTPS Inbox notes, queue empty')
        print('PASS A01: actual Zotero snapshot/PDF selections -> production extension/helper -> Compose -> durable queue -> verified HTTPS -> two exact Inbox notes',flush=True)
    finally:
        stop(cp)
        if bp: stop(bp)
        proxy.shutdown(); proxy.server_close()
