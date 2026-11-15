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
    for _ in range(800):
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
    if module == "backend": await_value(lambda: request(endpoint+"/v1/captures/"+str(uuid.uuid4()),context=context)[0]==404,"backend ready")
    return p
def stop(p):
    if p.poll() is None: p.terminate(); p.wait(timeout=10)
with tempfile.TemporaryDirectory(prefix='idea-capture-delivery-') as temp:
    t = Path(temp); vault=t/'vault'; vault.mkdir(); inbox = vault/'inbox'; inbox.mkdir(); backend = t/'backend'; backend.mkdir(); client = t/'client'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(t/'key.pem'),'-out',str(t/'cert.pem'),'-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run([JAVA+'/bin/keytool','-importcert','-noprompt','-alias','synthetic-ca','-file',str(t/'cert.pem'),'-keystore',str(t/'trust.p12'),'-storepass','synthetic-test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    with socket.socket() as s: s.bind(('127.0.0.1',0)); backend_port = s.getsockname()[1]
    hold_status_id = None
    held_status = threading.Event(); release_status = threading.Event()
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.forward()
        def do_PUT(self): self.forward()
        def do_POST(self): self.forward()
        def forward(self):
            conn = http.client.HTTPConnection('127.0.0.1', backend_port, timeout=4)
            try:
                conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
                r=conn.getresponse(); data=r.read()
                if self.command=='GET' and self.path.endswith('/'+str(hold_status_id)):
                    held_status.set(); release_status.wait(5)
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
    try:
        if '--decisions-only' not in sys.argv:
            control=t/'recovery';control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='published',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            cp=launch('client-service',cenv);d=service()
            c=command('Positive complete publication evidence 🐈\n'+('Exact Unicode 🐈\n'*1000))
            c['captureId']='1-1-1-1-1' if '--alias-only' in sys.argv else 'A'+c['captureId'][1:].upper()
            assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',c)[0]==200
            await_value(lambda:(control/'reached').exists(),'visible publication')
            bp.kill();bp.wait(timeout=5)
            bp=launch('backend',benv)
            await_value(lambda:remote(c['captureId'])[0]==200,'backend recovery')
            assert remote(c['captureId'])[1]['state']=='delivered', remote(c['captureId'])
            await_value(lambda:local('/v1/queue')[1]==[],'positive evidence cleanup')
            assert len(list(inbox.iterdir()))==1 and next(inbox.iterdir()).suffix=='.md',list(inbox.iterdir())
            print('PASS: complete intended file establishes delivered after crash before directory sync')
            if '--positive-only' in sys.argv or '--alias-only' in sys.argv: sys.exit(0)
            stop(bp)
            control=t/'absent';control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            c=command('Owner explicitly confirms prior delivery');route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda:(control/'reached').exists(),'publishing intent')
            bp.kill();bp.wait(timeout=5);bp=launch('backend',benv)
            status=await_value(lambda:remote(c['captureId'])[1] if remote(c['captureId'])[0]==200 else None,'uncertain status')
            assert status['state']=='uncertain' and status.get('uncertaintyToken'), status
            decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
            response=remote(c['captureId']+'/resolution','POST',decision)
            assert response[0]==200 and response[1]['state']=='delivered',response
            await_value(lambda:local('/v1/queue')[1]==[],'confirmed prior delivery cleanup')
            assert local(route)[0]==404
            assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
            print('PASS: explicit confirmation durably records prior delivery and cleans both local records')
            # Exact evidence after crash remains distinguishable from owner changes.
            for phase,mutation in [('prepared','none'),('publication_synced','none'),('receipt_before_commit','none'),('published','delete'),('published','move'),('published','edit'),('published','symlink')]:
                stop(bp);control=t/(phase+'-'+mutation);control.mkdir()
                bp=launch('backend',dict(benv,TEST_PHASE=phase,TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
                c=command('Recovery '+phase+' '+mutation);route='/v1/submissions/'+str(uuid.uuid4())
                assert local(route,'PUT',c)[0]==200
                await_value(lambda:(control/'reached').exists(),phase)
                bp.kill();bp.wait(timeout=5)
                visible=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()]
                if mutation != 'none':
                    assert len(visible)==1
                    path=visible[0]
                    if mutation=='delete': path.unlink()
                    elif mutation=='move': path.rename(vault/('Owner moved '+path.name))
                    elif mutation=='edit': path.write_text(path.read_text()+'\nOwner edit\n')
                    elif mutation=='symlink':
                        moved=vault/('Symlink target '+path.name);path.rename(moved);path.symlink_to(moved)
                bp=launch('backend',benv)
                expected='delivered' if mutation=='none' else 'uncertain'
                await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']==expected,'recovery '+phase+' '+mutation)
                if expected=='uncertain':
                    await_value(lambda:any(x['capture']['id']==c['captureId'] for x in local('/v1/queue')[1]),'retained owner copy')
                    status=remote(c['captureId'])[1]
                    decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
                    assert remote(c['captureId']+'/resolution','POST',decision)[1]['state']=='delivered'
                await_value(lambda:local('/v1/queue')[1]==[],'recovery cleanup')
            print('PASS: before-visible, after-visible, receipt-transaction deaths; missing/moved/edited/symlink evidence stays uncertain')
            # A consumed authorization never applies to a later uncertainty episode.
            stop(bp);control=t/'episode-one';control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            c=command('Same immutable capture, explicit new attempt',source={'text':'  Exact renewed source\n'},category='question');route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda:(control/'reached').exists(),'first intent');bp.kill();bp.wait(timeout=5)
            control=t/'episode-two';control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            first=await_value(lambda:remote(c['captureId'])[1] if remote(c['captureId'])[0]==200 else None,'first episode')
            decision=dict(fingerprint=first['fingerprint'],uncertaintyToken=first['uncertaintyToken'],action='authorize_new_attempt')
            assert remote(c['captureId']+'/resolution','POST',decision)[0]==200
            await_value(lambda:(control/'reached').exists(),'authorized new attempt');bp.kill();bp.wait(timeout=5)
            bp=launch('backend',benv)
            second=await_value(lambda:remote(c['captureId'])[1] if remote(c['captureId'])[0]==200 else None,'second episode')
            assert second['state']=='uncertain' and second['uncertaintyToken']!=first['uncertaintyToken']
            description=dict(version=1,id=c['captureId'],comment=c['comment'],capturedAt=c['capturedAt'],localDate='2026-11-14',utcOffset='-11:00',source=c['source'],category=c['category'])
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                ordinary=list(pool.map(lambda _:remote(c['captureId'],'PUT',description),range(16)))
            assert all(code==202 and state==second for code,state in ordinary)
            assert remote(c['captureId']+'/resolution','POST',dict(decision,uncertaintyToken=str(uuid.uuid4())))[0]==409
            assert remote(c['captureId']+'/resolution','POST',decision)[1]==second
            opposing=dict(decision,action='confirm_prior_delivery')
            assert remote(c['captureId']+'/resolution','POST',opposing)[0]==409
            time.sleep(1.2)
            assert remote(c['captureId'])[1]==second
            assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
            renewed=dict(decision,uncertaintyToken=second['uncertaintyToken'])
            assert remote(c['captureId']+'/resolution','POST',renewed)[0]==200
            await_value(lambda:local('/v1/queue')[1]==[],'explicit new attempt delivery')
            assert sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
            published=next(p.read_text() for p in inbox.glob('*.md') if c['captureId'] in p.read_text())
            assert c['comment'] in published and c['source']['text'] in published and 'category: "question"' in published and c['capturedAt'] in published
            assert local(route)[0]==404
            assert remote(c['captureId']+'/resolution','POST',opposing)[1]['state']=='delivered'
            assert remote(c['captureId']+'/resolution','POST',renewed)[1]['state']=='delivered'
            assert remote(c['captureId']+'/resolution','POST',dict(renewed,fingerprint='wrong'))[0]==409
            print('PASS: repeated/opposing old authorization cannot resolve a later episode; final delivered receipt never reopens')
        else:
            bp=launch('backend',benv);cp=launch('client-service',cenv);d=service()
        # Queue action is accepted durably while offline; service restart sends the same decision.
        stop(bp);control=t/'local-decision';control.mkdir()
        bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
        c=command('Complete local source remains until explicit decision',source={'text':'Original source'},category='idea');route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'local decision intent');bp.kill();bp.wait(timeout=5);bp=launch('backend',benv)
        item=await_value(lambda:next((x for x in local('/v1/queue')[1] if x['capture']['id']==c['captureId'] and x['state']=='uncertain'),None),'queue uncertainty')
        assert item.get('uncertaintyToken') and item.get('reason'),item
        stop(bp)
        # Use backend-authoritative fingerprint from the immutable saved command's semantic encoding.
        stop(cp);bp=launch('backend',benv);status=await_value(lambda:remote(c['captureId'])[1] if remote(c['captureId'])[0]==200 else None,'decision fingerprint');stop(bp)
        cp=launch('client-service',cenv);d=service()
        decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
        result=local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)
        assert result[0]==200,result
        assert local('/v1/captures/'+c['captureId']+'/resolution','POST',dict(decision,action='authorize_new_attempt'))[0]==409
        cp.kill();cp.wait(timeout=5);cp=launch('client-service',cenv);d=service()
        assert local('/v1/queue')[1][0]['capture']['source']['text']==c['source']['text']
        assert local('/v1/queue')[1][0]['resolution']==decision
        bp=launch('backend',benv)
        await_value(lambda:local('/v1/queue')[1]==[],'durable queued decision restart')
        assert local(route)[0]==404 and remote(c['captureId'])[1]['state']=='delivered'
        print('PASS: offline queue decision persists, opposing decision conflicts, restart confirms and cleans both tables')
        def make_uncertain(label):
            global bp,control
            stop(bp);control=t/str(uuid.uuid4());control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            capture=command(label);route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',capture)[0]==200
            await_value(lambda:(control/'reached').exists(),'uncertain fixture intent');bp.kill();bp.wait(timeout=5)
            bp=launch('backend',benv)
            status=await_value(lambda:remote(capture['captureId'])[1] if remote(capture['captureId'])[0]==200 else None,'uncertain fixture recovery')
            return capture,route,status
        # An old response must not erase a decision saved while HTTPS is in flight.
        c,route,status=make_uncertain('Decision saved while older status response is held')
        await_value(lambda:any(x['capture']['id']==c['captureId'] and x['state']=='uncertain' for x in local('/v1/queue')[1]),'race durable local episode')
        hold_status_id=c['captureId']
        assert local('/v1/captures/'+c['captureId']+'/retry','POST')[0]==200
        assert held_status.wait(5)
        decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
        assert local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)[0]==200
        pending=next(x for x in local('/v1/queue')[1] if x['capture']['id']==c['captureId'])
        assert pending['resolution']==decision and pending['uncertaintyToken']==status['uncertaintyToken']
        hold_status_id=None;release_status.set()
        await_value(lambda:local('/v1/queue')[1]==[],'decision preserved across old status application')
        assert local(route)[0]==404 and remote(c['captureId'])[1]['state']=='delivered'
        assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
        print('PASS: decision saved during held actual HTTPS status survives old response; original episode confirms and both rows clean')
        if '--race-only' in sys.argv: sys.exit(0)
        if '--ui-only' in sys.argv:
            for action in ['confirm_prior_delivery','authorize_new_attempt']:
                c,route,status=make_uncertain('Actual Compose queue '+action)
                await_value(lambda:any(x['capture']['id']==c['captureId'] and x['state']=='uncertain' for x in local('/v1/queue')[1]),'actual queue episode')
                environment=dict(os.environ,**cenv,TEST_FORM_CAMPAIGN='1',TEST_QUEUE_ACTION=action)
                result=subprocess.run([JAVA+'/bin/java','-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt','queueResolutionUsesTheActualService'],env=environment,capture_output=True,text=True,timeout=30)
                assert result.returncode==0,result.stdout+result.stderr
                assert local(route)[0]==404 and local('/v1/queue')[1]==[]
                assert sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==(1 if action=='authorize_new_attempt' else 0)
                print('PASS: actual common Compose '+action+' callback reaches real local service, HTTPS, backend and atomic cleanup')
            sys.exit(0)
        for action in ['confirm_prior_delivery','authorize_new_attempt']:
            for phase in ['decision_before_commit','decision_committed']:
                c,route,status=make_uncertain(action+' '+phase)
                decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action=action)
                stop(bp);control=t/str(uuid.uuid4());control.mkdir()
                bp=launch('backend',dict(benv,TEST_PHASE=phase,TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
                await_value(lambda:remote(c['captureId'])[0]==200,'decision backend ready')
                pool=concurrent.futures.ThreadPoolExecutor(1)
                response=pool.submit(remote,c['captureId']+'/resolution','POST',decision)
                await_value(lambda:(control/'reached').exists(),phase);bp.kill();bp.wait(timeout=5)
                try: response.result(timeout=6)
                except (OSError,ValueError): pass
                pool.shutdown()
                bp=launch('backend',benv)
                await_value(lambda:remote(c['captureId'])[0]==200,'decision restart')
                if phase=='decision_before_commit': assert remote(c['captureId'])[1]['state']=='uncertain'
                assert remote(c['captureId']+'/resolution','POST',decision)[0]==200
                await_value(lambda:local('/v1/queue')[1]==[],'decision replay cleanup')
                expected=0 if action=='confirm_prior_delivery' else 1
                assert sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==expected
                assert local(route)[0]==404
        print('PASS: backend decision precommit rollback and committed lost-response replay for both owner actions')
        for phase in ['resolution_before_commit','resolution_committed']:
            c,route,status=make_uncertain('Local boundary '+phase)
            await_value(lambda:any(x['capture']['id']==c['captureId'] and x['state']=='uncertain' for x in local('/v1/queue')[1]),'local uncertainty')
            stop(cp);stop(bp);control=t/str(uuid.uuid4());control.mkdir()
            cp=launch('client-service',dict(cenv,TEST_PHASE=phase,TEST_CONTROL=str(control)),'org.ideacapture.service.DeliveryFaultServiceKt');d=service()
            decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='authorize_new_attempt')
            pool=concurrent.futures.ThreadPoolExecutor(1)
            response=pool.submit(local,'/v1/captures/'+c['captureId']+'/resolution','POST',decision)
            await_value(lambda:(control/'reached').exists(),phase);cp.kill();cp.wait(timeout=5)
            try: response.result(timeout=6)
            except (OSError,ValueError): pass
            pool.shutdown()
            cp=launch('client-service',cenv);d=service()
            pending=local('/v1/queue')[1][0]
            assert bool(pending.get('resolution'))==(phase=='resolution_committed'),pending
            assert local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)[0]==200
            bp=launch('backend',benv)
            await_value(lambda:local('/v1/queue')[1]==[],'local decision boundary delivery')
            assert local(route)[0]==404 and sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        print('PASS: local decision rollback/commit deaths retain the immutable copy and restart exactly one authorized publication')
        c,route,status=make_uncertain('Backend absence never grants republication')
        await_value(lambda:any(x['capture']['id']==c['captureId'] and x.get('uncertaintyToken') for x in local('/v1/queue')[1]),'durable local uncertainty')
        stop(cp);stop(bp)
        retained=t/'retained-backend';backend.rename(retained);backend.mkdir()
        bp=launch('backend',benv);cp=launch('client-service',cenv);d=service()
        time.sleep(2.2)
        assert remote(c['captureId'])[0]==404 and local('/v1/queue')[1][0]['state']=='uncertain'
        assert local(route)[0]==200
        stop(bp);__import__('shutil').rmtree(backend);retained.rename(backend);bp=launch('backend',benv)
        decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
        assert local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)[0]==200
        await_value(lambda:local('/v1/queue')[1]==[],'restore original backend outcome')
        print('PASS: backend404 after local restart never permits ordinary resubmission of an uncertain capture')
        c,route,status=make_uncertain('Local decision storage failure')
        await_value(lambda:any(x['capture']['id']==c['captureId'] and x['state']=='uncertain' for x in local('/v1/queue')[1]),'local decision storage state')
        stop(cp);control=t/str(uuid.uuid4());control.mkdir()
        cp=launch('client-service',dict(cenv,TEST_STORAGE_READONLY='yes',TEST_PHASE='resolution_committed',TEST_CONTROL=str(control)),'org.ideacapture.service.DeliveryFaultServiceKt');d=service()
        decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
        assert local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)[0]==503
        assert local('/v1/queue')[1][0].get('resolution') is None and local(route)[0]==200
        stop(cp);cp=launch('client-service',cenv);d=service()
        assert local('/v1/captures/'+c['captureId']+'/resolution','POST',decision)[0]==200
        await_value(lambda:local('/v1/queue')[1]==[],'local decision storage repaired')
        print('PASS: actual local SQLite readonly decision failure preserves uncertainty and complete capture')
        c,route,status=make_uncertain('Backend resolution storage failure')
        stop(bp);control=t/str(uuid.uuid4());control.mkdir()
        bp=launch('backend',dict(benv,TEST_PHASE='unused',TEST_CONTROL=str(control),TEST_STORAGE_FAILURE_PHASE='decision_requested'),'org.ideacapture.backend.FaultBackendKt')
        await_value(lambda:remote(c['captureId'])[0]==200,'readonly decision backend')
        decision=dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery')
        assert remote(c['captureId']+'/resolution','POST',decision)[0]==503
        assert remote(c['captureId'])[1]['state']=='uncertain' and local(route)[0]==200
        stop(bp);bp=launch('backend',benv);await_value(lambda:remote(c['captureId'])[0]==200,'writable restart')
        assert remote(c['captureId']+'/resolution','POST',decision)[1]['state']=='delivered'
        await_value(lambda:local('/v1/queue')[1]==[],'storage-repaired decision cleanup')
        for remove in [False,True]:
            stop(bp);control=t/str(uuid.uuid4());control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='unused',TEST_CONTROL=str(control),TEST_STORAGE_FAILURE_PHASE='publication_synced'),'org.ideacapture.backend.FaultBackendKt')
            c=command('Receipt storage failure '+str(remove));route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']=='publishing','failed receipt storage')
            await_value(lambda: 'storage' in (remote(c['captureId'])[1].get('reason') or '').lower(),'truthful failed publishing storage reason')
            await_value(lambda: any(x['capture']['id']==c['captureId'] and 'restart the backend' in (x.get('reason') or '') for x in local('/v1/queue')[1]),'queue safe storage/outcome guidance')
            assert local(route)[0]==200
            visible=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()];assert len(visible)==1
            if remove: visible[0].unlink()
            stop(bp);bp=launch('backend',benv)
            expected='uncertain' if remove else 'delivered'
            await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']==expected,'receipt failure recovery')
            if remove:
                status=remote(c['captureId'])[1]
                assert remote(c['captureId']+'/resolution','POST',dict(fingerprint=status['fingerprint'],uncertaintyToken=status['uncertaintyToken'],action='confirm_prior_delivery'))[0]==200
            await_value(lambda:local('/v1/queue')[1]==[],'receipt storage recovery cleanup')
        print('PASS: actual SQLite readonly failures at decision/receipt writes never acknowledge; removed file remains uncertain')
    finally:
        release_status.set()
        for p in reversed(processes): stop(p)
        proxy.shutdown();proxy.server_close()
