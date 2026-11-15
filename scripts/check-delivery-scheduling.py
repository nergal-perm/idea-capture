#!/usr/bin/env python3
"""Real loopback -> verified HTTPS -> independent backend/store/Inbox."""
from datetime import datetime, timedelta, timezone
import concurrent.futures
import re
import http.client
import http.server
import json
import os
from pathlib import Path
import sqlite3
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
    protocol_fault = None
    held_id = None
    entered = threading.Event(); release = threading.Event()
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.forward()
        def do_PUT(self): self.forward()
        def forward(self):
            if self.command=='GET' and self.path.endswith('/'+str(held_id)):
                entered.set(); release.wait(5)
            conn = http.client.HTTPConnection('127.0.0.1', backend_port, timeout=4)
            try:
                conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
                r=conn.getresponse(); data=r.read()
                if protocol_fault and self.command=='GET' and r.status==200:
                    corrupt=json.loads(data)
                    if protocol_fault=='unsupported_version': corrupt['version']=99
                    else: corrupt['fingerprint']='0'*64
                    data=json.dumps(corrupt).encode()
                self.send_response(r.status); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(data)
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
    clock=t/'clock'; clock.write_text('2026-11-15T12:00:00Z')
    def set_clock(value):
        temp_clock=clock.with_suffix('.new');temp_clock.write_text(value);temp_clock.replace(clock)
    cenv['TEST_CLOCK_FILE']=str(clock)
    def start_client(): return launch('client-service',cenv,'org.ideacapture.service.SchedulingServiceKt')
    def advance(seconds):
        now=datetime.fromisoformat(clock.read_text().replace('Z','+00:00'))+timedelta(seconds=seconds)
        set_clock(now.isoformat())
    def items(): return local('/v1/queue')[1]
    def item(id): return next((x for x in items() if x['capture']['id']==id),None)
    try:
        # Invalid backend configuration must never disable local durable saves.
        cenv['IDEA_CAPTURE_BACKEND_URL']='http://localhost:1'
        cp=start_client(); d=service()
        invalid=command('saved with invalid endpoint'); route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',invalid)[0]==200
        await_value(lambda: item(invalid['captureId'])['state']=='backend_configuration','invalid HTTPS configuration intervention')
        assert local(route)[0]==200
        stop(cp);cenv['IDEA_CAPTURE_BACKEND_URL']=endpoint
        cp=start_client();d=service();bp=launch('backend',benv)
        await_value(lambda:remote(str(uuid.uuid4()))[0]==404,'backend listener ready before explicit Retry')
        assert item(invalid['captureId'])['state']=='backend_configuration'
        assert local('/v1/captures/'+invalid['captureId']+'/retry','POST')[0]==200
        await_value(lambda:remote(invalid['captureId'])[0]==200 and remote(invalid['captureId'])[1]['state']=='delivered','fixed HTTPS endpoint delivery')
        advance(2);await_value(lambda:items()==[],'fixed configuration cleanup')
        stop(bp)
        print('PASS A08/A10: invalid plaintext endpoint preserves local saves; repaired HTTPS configuration plus explicit Retry recovers')
        set_clock('2026-11-15T12:00:00Z')
        cmd=command('persisted offline capture'); rid=str(uuid.uuid4())
        assert local('/v1/submissions/'+rid,'PUT',cmd)[0]==200
        found=await_value(lambda: next((x for x in items() if x['state']=='network_unavailable'),None),'classified offline retry')
        assert found['attempts']==1 and found.get('reason')
        assert found['nextAttemptAt']=='2026-11-15T12:00:01Z', found
        for expected,seconds,next_delay in [(2,1,2),(3,2,4),(4,4,8),(5,8,16),(6,16,32),(7,32,64),(8,64,128),(9,128,256),(10,256,300),(11,300,300)]:
            advance(seconds)
            found=await_value(lambda: x if (x:=item(cmd['captureId']))['attempts']==expected and x['state']=='network_unavailable' else None,'increasing persisted retry')
            actual=datetime.fromisoformat(found['nextAttemptAt'].replace('Z','+00:00'))
            now=datetime.fromisoformat(clock.read_text().replace('Z','+00:00'))
            assert (actual-now).total_seconds()==next_delay,found
        stop(cp); cp=start_client(); d=service()
        retained=items()[0]
        assert retained==found, (retained,found)
        bp=launch('backend',benv)
        time.sleep(.7)
        assert item(cmd['captureId'])['attempts']==11
        advance(299);time.sleep(.4)
        assert item(cmd['captureId'])['attempts']==11
        advance(1)
        await_value(lambda: remote(cmd['captureId'])[0]==200 and remote(cmd['captureId'])[1]['state']=='delivered','scheduled backend delivery')
        advance(2)
        await_value(lambda: items()==[],'automatic recovery without UI')
        assert sum(cmd['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        print('PASS A08/A09/A10: 1..300s bounded backoff, long schedule/restart and UI-absent recovery preserve capture')

        # Hold one genuine HTTPS status request while another save and delivery proceed.
        slow=command('slow capture');held_id=slow['captureId']
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',slow)[0]==200
        assert entered.wait(5)
        healthy=command('healthy capture during blocked network')
        started=time.monotonic()
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',healthy)[0]==200
        assert time.monotonic()-started<1
        await_value(lambda: remote(healthy['captureId'])[0]==200 and remote(healthy['captureId'])[1]['state']=='delivered','healthy independent delivery')
        advance(2)
        await_value(lambda: item(healthy['captureId']) is None,'healthy independent cleanup')
        assert item(slow['captureId']) is not None
        held_id=None;release.set()
        await_value(lambda: remote(slow['captureId'])[0]==200 and remote(slow['captureId'])[1]['state']=='delivered','slow release delivery')
        advance(2);await_value(lambda:items()==[],'slow release cleanup')
        print('PASS A10: held actual HTTPS request cannot block new save, independent delivery or cleanup')

        # Repeat outage with the same clock and restarted backend/client.
        stop(bp)
        again=command('second outage retained verbatim')
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',again)[0]==200
        await_value(lambda:item(again['captureId'])['state']=='network_unavailable','second outage')
        stop(cp);cp=start_client();d=service();bp=launch('backend',benv)
        await_value(lambda:remote(str(uuid.uuid4()))[0]==404,'backend listener ready before explicit Retry')
        assert local('/v1/captures/'+again['captureId']+'/retry','POST')[0]==200
        await_value(lambda:remote(again['captureId'])[0]==200 and remote(again['captureId'])[1]['state']=='delivered','explicit retry status first')
        advance(2);await_value(lambda:items()==[],'second outage cleanup')
        print('PASS A08/A09: repeated outages and independent component restarts recover with explicit safe Retry')

        # Deliberately corrupt real status responses; never fabricate delivery acceptance.
        for fault in ['unsupported_version','identity_conflict']:
            protocol_fault=fault
            c=command('Original comment remains immutable',source={'text':'Literal source remains'},category='fact')
            route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda: item(c['captureId']) and item(c['captureId'])['state']=='accepted','accepted capture before corrupt status polling')
            await_value(lambda: remote(c['captureId'])[1].get('state')=='delivered','real delivered receipt before corrupt status polling')
            advance(2)
            blocked=await_value(lambda:x if (x:=item(c['captureId'])) and x['state']==fault else None,'permanent protocol intervention')
            before=blocked['attempts'];advance(10000);time.sleep(.5)
            assert item(c['captureId'])['attempts']==before
            # Restart retains the intervention instead of silently reattempting.
            stop(cp);cp=start_client();d=service()
            assert item(c['captureId'])['state']==fault
            control=t/fault;control.mkdir()
            environment=dict(os.environ,**cenv,TEST_FORM_CAMPAIGN='1',TEST_FORM_CONTROL=str(control))
            ui=subprocess.Popen([JAVA+'/bin/java','-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt','queueRetryUsesTheActualServiceAfterRepair'],env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            processes.append(ui)
            await_value(lambda:(control/'queue-observed').exists(),'actual common queue metadata/error actions')
            protocol_fault=None
            await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']=='delivered','real backend receipt before protocol repair Retry')
            (control/'repaired').touch()
            await_value(lambda:(control/'retry-clicked').exists(),'actual Compose Retry callback')
            output=ui.communicate(timeout=25)[0]
            assert ui.returncode==0,output
            assert local(route)[0]==404 and item(c['captureId']) is None
            notes=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()]
            assert len(notes)==1 and 'Original comment remains immutable' in notes[0].read_text() and 'Literal source remains' in notes[0].read_text()
            print('PASS A10: '+fault+' persists across restart, stops automatic retries and actual Compose Retry recovers after repair')

        # Synthetic old queue setup only: schema3 uncertainty had no required token.
        stop(cp);client=t/'legacy-client';cenv['IDEA_CAPTURE_STATE_DIR']=str(client)
        cenv['IDEA_CAPTURE_BACKEND_URL']='http://localhost:1'
        cp=start_client();d=service()
        legacy=command('Legacy tokenless uncertainty must remain blocked')
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',legacy)[0]==200
        stop(cp)
        with sqlite3.connect(t/'legacy-client'/'queue.sqlite') as fixture:
            fixture.execute("UPDATE captures SET state='uncertain',uncertainty_token=NULL,error_code=NULL,next_attempt_at='2020-01-01T00:00:00Z'")
            fixture.execute('ALTER TABLE captures DROP COLUMN error_code')
            fixture.execute('PRAGMA user_version=3')
        cp=start_client();d=service()
        blocked=await_value(lambda: x if (x:=item(legacy['captureId'])).get('errorCode')=='backend_configuration' else None,'legacy uncertainty intervention')
        assert blocked['state']=='uncertain' and blocked.get('uncertaintyToken') is None
        stop(cp);cenv['IDEA_CAPTURE_BACKEND_URL']=endpoint;cp=start_client();d=service()
        assert local('/v1/captures/'+legacy['captureId']+'/retry','POST')[0]==200
        checked=await_value(lambda:x if (x:=item(legacy['captureId']))['attempts']>0 and 'no receipt' in (x.get('reason') or '') else None,'legacy uncertainty status first after Retry')
        assert checked['state']=='uncertain' and remote(legacy['captureId'])[0]==404
        advance(365*86400)
        assert local('/v1/captures/'+legacy['captureId']+'/retry','POST')[0]==200
        time.sleep(.5)
        assert item(legacy['captureId'])['state']=='uncertain' and remote(legacy['captureId'])[0]==404
        assert not any(legacy['captureId'] in p.read_text() for p in inbox.glob('*.md'))
        print('PASS A10/A15: schema3 tokenless uncertainty survives migration, intervention, repair, Retry and a year without automatic republication')
    finally:
        release.set()
        for p in processes: stop(p)
        proxy.shutdown()
