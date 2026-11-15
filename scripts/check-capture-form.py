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
        cases=[('sourceOnlyCaptureTravelsThroughTheActualForm',None),('commentOnlyCaptureTravelsThroughTheActualForm',None),('metadataAloneIsRejectedAndMissingContextCanBeCompletedWithoutLosingInput',None),('receivedSourceAndManualCommentHaveOneOptionalCategoryForTheWholeCapture',None)]
        cases += [('eachCategoryIsOptionalAndEditableBeforeSave',c) for c in ['task','event','fact','emotion','idea','question','none']]
        captures=[]
        for method,category in cases:
            before={c['capture']['id'] for c in get_queue(client)}
            result=subprocess.run([str(JAVA),'-Djava.io.tmpdir='+tmp,'-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt',method],env=dict(env,TEST_CATEGORY=category or ''),capture_output=True,text=True,timeout=30)
            assert result.returncode==0, result.stdout+result.stderr
            added=[c['capture'] for c in get_queue(client) if c['capture']['id'] not in before]
            assert len(added)==1, 'One Save must create exactly one immutable capture'
            c=added[0]; captures.append(c)
            assert c['utcOffset']=='-11:00' and c['capturedAt'].endswith('-11:00')
            assert c['localDate']==c['capturedAt'][:10]
            if category:
                assert c['category']==(None if category=='none' else category)
                assert c['source']['text']=='  Source for category '+category+'\n  '
                assert c['comment']=='  Comment for category '+category+'\n  '
            print('PASS actual form:',method,category or '',flush=True)
        assert captures[0]['source']['text']=='  Цитата 🐈\nnext line\n  ' and captures[0]['comment']==''
        assert captures[1]['comment']=='  Моя мысль Ω 😀\n\nnext line\n  ' and captures[1]['source'] is None
        assert captures[2]['source']=={'text':'','context':{'title':{'value':'Manual title','provenance':'manual'},'url':{'value':'https://example.invalid/manual-only','provenance':'manual'},'application':{'value':'Synthetic reader','provenance':'received'},'filename':{'value':'Exact source 🐈.pdf','provenance':'received'}}}
        assert captures[3]['source']['text']=='  Received source café\n\n  ' and captures[3]['comment']=='  Original comment — separate\n  '
        assert captures[3]['source']['context']=={'title':{'value':'Actual received title','provenance':'received'},'url':{'value':'https://example.invalid/received','provenance':'received'},'application':{'value':'Synthetic application','provenance':'received'},'filename':{'value':'Original Ω.pdf','provenance':'received'}} and captures[3]['category']=='idea'
        # The UI is closed and eleven captures wait offline. Restart ownership before delivery.
        stop(cp)
        cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:len(get_queue(client))==11,'offline captures survive service restart')
        # Occupied backend-local note IDs force collision allocation without changing capture time.
        now=datetime.now(timezone(timedelta(hours=14))).replace(second=0,microsecond=0)
        owner=[]
        for minute in range(6):
            path=inbox/((now+timedelta(minutes=minute)).strftime('%Y%m%d%H%M')+' Capture.md')
            path.write_text('Owner collision fixture'); owner.append(path)
        benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port),TZ='Pacific/Kiritimati')
        bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:get_queue(client)==[],'confirmed delivery silently removes all captures')
        notes=[p for p in inbox.glob('*.md') if p not in owner]
        assert len(notes)==11 and all(p.read_text()=='Owner collision fixture' for p in owner)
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
        print('PASS A01/A02/A04/A05: eleven actual-form saves, exact source/comment/context/categories, independent service restart, verified HTTPS Inbox, origin -11/backend +14, collisions, silent cleanup',flush=True)
    finally:
        stop(cp)
        if bp: stop(bp)
        proxy.shutdown(); proxy.server_close()
