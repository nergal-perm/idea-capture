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
        # Start offline; the only ownership acknowledgment is local durable save.
        cp=launch('client-service',cenv); d=service()
        for field,value in [('title','Metadata title'),('application','Zotero'),('filename','Original.pdf')]:
            empty=command(' \n',source={'text':'\t ', 'context':{field:{'value':value,'provenance':'received'}}})
            assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',empty)[0]==400
            assert local('/v1/queue')[1]==[] and list(inbox.glob('*.md'))==[]
        print('PASS A02: title/application/filename metadata alone cannot create an empty capture')
        cmd=command('', source={'text':'  exact selected source\n', 'context':{'title':{'value':'Manual title','provenance':'manual'}}}, category='idea'); rid=str(uuid.uuid4())
        assert local('/v1/submissions/'+rid,'PUT',cmd)[0]==200
        assert len(local('/v1/queue')[1])==1
        bp=launch('backend',benv)
        await_value(lambda: remote(cmd['captureId'])[0]==200,'durable intake')
        await_value(lambda: local('/v1/queue')[1]==[],'silent cleanup')
        notes=list(inbox.glob('*.md')); assert len(notes)==1
        note=notes[0].read_text(); assert cmd['comment'] in note and cmd['capturedAt'] in note and 'type: inbox_note' in note and 'processingStatus: unprocessed' in note
        assert 'capturedOn: \"2026-11-14\"' in note and 'utcOffset: \"-11:00\"' in note and 'contextDate' not in note
        assert local('/v1/submissions/'+rid)[0]==404
        assert remote(cmd['captureId'])[1]['state']=='delivered'
        print('PASS A05/A08/A16: offline save, autonomous HTTPS delivery, original wording/time, silent complete cleanup')
        assert cmd['source']['text'] in note and 'Manual title' in note and '(manual)' in note and 'category: "idea"' in note
        # An owner-moved note outside Inbox keeps its unique vault note identity.
        processed=vault/'processed';processed.mkdir()
        moved=processed/'Owner renamed note.md';notes[0].rename(moved);notes[0]=moved
        occupied_id=json.loads(re.search(r'^id: (.+)$',note,re.M).group(1))
        # Reserve the next five candidate minutes too, so a minute boundary cannot make this test pass accidentally.
        occupied={occupied_id}
        for minute in range(1,6):
            identity=(datetime.strptime(occupied_id,'%Y%m%d%H%M')+timedelta(minutes=minute)).strftime('%Y%m%d%H%M')
            occupied.add(identity)
            (processed/(identity+' Existing owner note.md')).write_text('---\nid: \"'+identity+'\"\n---\nOwner fixture')
        other=command('New capture after owner processes the earlier note')
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',other)[0]==200
        await_value(lambda:local('/v1/queue')[1]==[], 'vault-wide note ID allocation')
        generated=[p.read_text() for p in inbox.glob('*.md') if other['captureId'] in p.read_text()]
        assert len(generated)==1 and json.loads(re.search(r'^id: (.+)$',generated[0],re.M).group(1)) not in occupied
        assert other['capturedAt'] in generated[0] and moved.read_text()==note
        # Remove only this second synthetic note; receipt replay checks below expect an empty Inbox.
        for path in inbox.glob('*.md'):
            if other['captureId'] in path.read_text():path.unlink()
        print('PASS A05/A11: moved/renamed note outside Inbox reserves its vault-wide ID; original capture time is unchanged')
        # A permanent receipt recognizes late reownership after complete client deletion.
        notes[0].unlink()
        stop(cp); stop(bp); bp=launch('backend',benv); cp=launch('client-service',cenv); d=service()
        assert local('/v1/submissions/'+rid)[0]==404
        result=local('/v1/submissions/'+rid,'PUT',cmd)
        assert result[0]==200 and result[1]['captureId']==cmd['captureId'] and result[1]['capturedAt']==cmd['capturedAt']
        await_value(lambda: local('/v1/queue')[1]==[], 'matching permanent receipt cleanup')
        assert list(inbox.glob('*.md'))==[]
        print('PASS A16: receipt survives note deletion and process restarts; late GET404/identical PUT cannot republish')
        # Changed immutable content conflicts even after backend content compaction.
        original=dict(version=1,id=cmd['captureId'],comment=cmd['comment'],capturedAt=cmd['capturedAt'],localDate='2026-11-14',utcOffset='-11:00',source=cmd['source'],category='idea')
        assert remote(cmd['captureId'],'PUT',original)[1]['state']=='delivered'
        for key,value in [('comment','changed'),('category','task'),('capturedAt','2026-11-14T23:59:57.123-11:00'),('source',{'text':'changed'})]:
            assert remote(cmd['captureId'],'PUT',dict(original,**{key:value}))[0]==409
        assert remote(str(uuid.uuid4()),'PUT',original)[0]==400
        unsupported=remote(cmd['captureId'],'PUT',dict(original,version=99))
        assert unsupported[0]==400 and unsupported[1]['code']=='unsupported_version' and unsupported[1]['cause']=='protocol_intervention', unsupported
        assert remote(cmd['captureId'],'PUT',dict(original,unknown=True))[0]==400
        for field,value in [('title','Metadata title'),('application','Zotero'),('filename','Original.pdf')]:
            empty=dict(original,id=str(uuid.uuid4()),source={'context':{field:{'value':value,'provenance':'received'}}})
            assert remote(empty['id'],'PUT',empty)[0]==400 and remote(empty['id'])[0]==404

        print('PASS A10: immutable fingerprint, ID/version/unknown-field errors across permanent receipt')
        # Withhold an actual backend delivered status AFTER its durable receipt.
        # The request-thread checkpoint (not the worker checkpoint) holds GET's response.
        for owner_action in ['rename','move','process','delete']:
            stop(cp);stop(bp)
            control=t/('receipt-'+owner_action);control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='delivered_response',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            cp=launch('client-service',cenv);d=service()
            c=command('Receipt response lost before '+owner_action,source={'text':'Exact source remains', 'context':{'filename':{'value':'Original 🐈.pdf','provenance':'received'}}},category='fact')
            route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda:(control/'reached').exists(),'durable receipt before backend delivered response')
            matched=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()]
            assert len(matched)==1
            note=matched[0]; original_bytes=note.read_bytes()
            assert c['comment'].encode() in original_bytes and b'Exact source remains' in original_bytes
            cp.kill();cp.wait(timeout=5);bp.kill();bp.wait(timeout=5)
            cp=launch('client-service',{k:v for k,v in cenv.items() if k!='IDEA_CAPTURE_BACKEND_URL'});d=service()
            assert local(route)[0]==200 and len(local('/v1/queue')[1])==1
            changed_note=note
            if owner_action=='rename': changed_note=note.with_name('Owner renamed receipt note.md');note.rename(changed_note)
            elif owner_action=='move': changed_note=processed/('Moved '+note.name);note.rename(changed_note)
            elif owner_action=='process': note.write_bytes(original_bytes.replace(b'processingStatus: unprocessed',b'processingStatus: processed')+b'\nOwner processing bytes\n')
            else: note.unlink()
            expected=None if owner_action=='delete' else changed_note.read_bytes()
            stop(cp);bp=launch('backend',benv);cp=launch('client-service',cenv);d=service()
            await_value(lambda:local('/v1/queue')[1]==[],'receipt cleanup after '+owner_action)
            assert local(route)[0]==404 and remote(c['captureId'])[1]['state']=='delivered'
            if expected is not None: assert changed_note.read_bytes()==expected
            assert sum(c['captureId'] in p.read_text() for p in vault.rglob('*.md'))==(0 if owner_action=='delete' else 1)
            # Concurrent matching receipt requests return the one immutable recorded result.
            desc=dict(version=1,id=c['captureId'],comment=c['comment'],capturedAt=c['capturedAt'],localDate='2026-11-14',utcOffset='-11:00',source=c['source'],category=c['category'])
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                replay=list(pool.map(lambda _:remote(c['captureId'],'PUT',desc),range(16)))
            assert all(code==200 and value==replay[0][1] and value['state']=='delivered' for code,value in replay)
            assert sum(c['captureId'] in p.read_text() for p in vault.rglob('*.md'))==(0 if owner_action=='delete' else 1)
            print('PASS A13/A16: backend delivered response lost after receipt; both processes SIGKILL; '+owner_action+' preserved; concurrent receipt replay never republishes')

        # Kill the actual confirmed cleanup transaction after deletions, before COMMIT.
        stop(cp);control=t/'cleanup';control.mkdir()
        cp=launch('client-service',dict(cenv,TEST_PHASE='cleanup',TEST_CONTROL=str(control)),'org.ideacapture.service.DeliveryFaultServiceKt');d=service()
        c=command('Interrupted confirmed local cleanup');route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'confirmed cleanup before real SQLite COMMIT')
        assert remote(c['captureId'])[1]['state']=='delivered'
        published=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()];assert len(published)==1
        before=published[0].read_bytes();cp.kill();cp.wait(timeout=5)
        cp=launch('client-service',{k:v for k,v in cenv.items() if k!='IDEA_CAPTURE_BACKEND_URL'});d=service()
        assert local(route)[0]==200 and len(local('/v1/queue')[1])==1
        stop(cp);cp=launch('client-service',cenv);d=service()
        await_value(lambda:local('/v1/queue')[1]==[],'automatic cleanup after interrupted transaction')
        assert local(route)[0]==404 and published[0].read_bytes()==before
        assert sum(c['captureId'] in p.read_text() for p in vault.rglob('*.md'))==1
        # Reopen again: neither local capture nor unaccounted submission survives.
        stop(cp);cp=launch('client-service',cenv);d=service()
        assert local('/v1/queue')[1]==[] and local(route)[0]==404
        print('PASS A16: SIGKILL inside actual confirmed cleanup rolls back both local copies; restart silently completes atomic deletion with no history')
        # Local client holds the changed-ID copy when a permanent backend receipt differs.
        stop(cp)
        cp=launch('client-service',{k:v for k,v in cenv.items() if k!='IDEA_CAPTURE_BACKEND_URL'});d=service()
        conflict=dict(c,comment='Changed description reusing delivered identity');route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',conflict)[0]==200
        invalid=local(route,'PUT',dict(conflict,version=99))
        assert invalid[0]==400 and invalid[1]['code']=='unsupported_version' and invalid[1]['cause']=='protocol_intervention', invalid
        assert local(route)[0]==200
        stop(cp);cp=launch('client-service',cenv);d=service()
        await_value(lambda:local('/v1/queue')[1][0]['state']=='identity_conflict','permanent changed-description error')
        assert local(route)[0]==200 and local('/v1/queue')[1][0]['capture']['comment']==conflict['comment']
        assert published[0].read_bytes()==before and remote(c['captureId'])[1]['state']=='delivered'
        stop(cp);cp=launch('client-service',cenv);d=service()
        assert local(route)[0]==200 and local('/v1/queue')[1][0]['state']=='identity_conflict'
        stop(cp)
        # Keep this intervention-required copy in its own durable store for the rest of the campaign.
        cenv=dict(cenv,IDEA_CAPTURE_STATE_DIR=str(t/'continued-client'));client=t/'continued-client'
        cp=launch('client-service',cenv);d=service()
        print('PASS A10/A16: explicit unsupported-version rejection and changed-ID intervention retain accepted client data and recorded backend result')

        source_only=dict(original,id=str(uuid.uuid4()));source_only.pop('comment')
        assert remote(source_only['id'],'PUT',source_only)[0] in (200,202)
        # Each category, source-only, context-only and comment-only travel over actual production HTTPS.
        for category in ['task','event','fact','emotion','idea','question',None]:
            c=command(category=category, source={'text':'  passage\n\n', 'context':{'url':{'value':'https://example.invalid/source','provenance':'received'},'application':{'value':'Synthetic reader','provenance':'received'},'filename':{'value':'Exact source filename 🐈.pdf','provenance':'received'}}})
            assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',c)[0]==200
            await_value(lambda: local('/v1/queue')[1]==[], 'complete text contract')
            content=[p.read_text() for p in inbox.glob('*.md') if c['captureId'] in p.read_text()]
            assert len(content)==1 and c['comment'] in content[0] and c['source']['text'] in content[0] and '(received)' in content[0] and 'Exact source filename 🐈.pdf' in content[0] and 'Filename (received)' in content[0]
        c=command('',source={'context':{'url':{'value':'https://example.invalid/link-only','provenance':'manual'}}})
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',c)[0]==200
        await_value(lambda: local('/v1/queue')[1]==[], 'link-only source delivery')
        print('PASS A01/A02/A05: exact source/comment separation, provenance and all optional categories')
        # Previously accepted 1 MiB text remains valid with the complete JSON envelope.
        large=command('x'*1048576)
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',large)[0]==200
        await_value(lambda:local('/v1/queue')[1]==[], '1 MiB full JSON envelope delivery')
        published=[p.read_text() for p in inbox.glob('*.md') if large['captureId'] in p.read_text()]
        assert len(published)==1 and large['comment'] in published[0]
        print('PASS A05: previously accepted 1 MiB text plus full JSON overhead survives actual HTTPS publication and cleanup')

        # Concurrent independent HTTPS callers never publish more than one note.
        c=command('Concurrent identical save')
        desc=dict(version=1,id=c['captureId'],comment=c['comment'],capturedAt=c['capturedAt'],localDate='2026-11-14',utcOffset='-11:00')
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:remote(c['captureId'],'PUT',desc),range(16)))
        assert all(status in (200,202) for status,_ in results)
        await_value(lambda: remote(c['captureId'])[1]['state']=='delivered','concurrent publication')
        assert sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        # Actual verification fails without CA trust and for a mismatched hostname.
        try: request(endpoint+'/v1/captures/'+c['captureId']); raise AssertionError('untrusted TLS accepted')
        except urllib.error.URLError: pass
        try: request(endpoint.replace('localhost','127.0.0.1')+'/v1/captures/'+c['captureId'],context=context); raise AssertionError('wrong hostname accepted')
        except urllib.error.URLError: pass
        print('PASS A10/A17: concurrent publication once; real untrusted/wrong-host TLS rejected')
        # Durably accepted work completes while its submitting client is terminated.
        control=t/'control'; control.mkdir(); stop(bp)
        bp=launch('backend',dict(benv,TEST_PHASE='prepared',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
        c=command('Autonomous backend after disconnect'); route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'backend prepared durable intake')
        assert remote(c['captureId'])[1]['state']=='accepted'
        assert len(local('/v1/queue')[1])==1
        stop(cp); (control/'release').touch()
        await_value(lambda:remote(c['captureId'])[1]['state']=='delivered','backend independent completion')
        cp=launch('client-service',cenv); d=service(); await_value(lambda:local('/v1/queue')[1]==[],'cleanup with UI absent')
        print('PASS A12: acceptance retains copy; client termination does not stop backend; receipt later cleans')
        # Lose the real local PUT response, deliver+clean before any UI accounting, then replay.
        stop(cp); (control/'reached').unlink()
        cp=launch('client-service',dict(cenv,TEST_CONTROL=str(control)),'org.ideacapture.service.DeliveryFaultServiceKt'); d=service()
        c=command('Local response lost before complete silent cleanup'); route='/v1/submissions/'+str(uuid.uuid4())
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future=pool.submit(local,route,'PUT',c)
            await_value(lambda:(control/'reached').exists(),'actual local response withheld')
            await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']=='delivered','background delivery after local response loss')
            await_value(lambda:local('/v1/queue')[1]==[],'cleanup before local response')
            assert local(route)[0]==404
            try: future.result(timeout=6); raise AssertionError('response unexpectedly arrived')
            except (TimeoutError,urllib.error.URLError): pass
        cp.kill();cp.wait(timeout=5)
        matched=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()];assert len(matched)==1;matched[0].unlink()
        stop(bp);bp=launch('backend',benv);cp=launch('client-service',cenv);d=service()
        assert local(route)[0]==404
        assert local(route,'PUT',c)[1]['captureId']==c['captureId']
        await_value(lambda:local('/v1/queue')[1]==[],'late same immutable command reconciliation')
        assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
        print('PASS A06/A16: actual local response loss + complete cleanup + restarts + note removal + identical replay produces no duplicate')
        # Definite pre-publication filesystem denial retains both durable copies; repair resumes.
        inbox.chmod(0o500)
        c=command('Publication denied before visible write');route='/v1/submissions/'+str(uuid.uuid4())
        assert local(route,'PUT',c)[0]==200
        await_value(lambda:remote(c['captureId'])[0]==200,'accepted while Inbox readonly')
        time.sleep(1.5)
        assert remote(c['captureId'])[1]['state']=='accepted' and len(local('/v1/queue')[1])==1
        inbox.chmod(0o700)
        await_value(lambda:local('/v1/queue')[1]==[],'automatic publication after permissions repair')
        print('PASS A11: real Inbox permission failure never confirms or deletes; repair automatically delivers')
        # Real SQLite FULL at durable intake cannot masquerade as accepted/delivered.
        stop(bp)
        bp=launch('backend',dict(benv,TEST_PHASE='unused',TEST_CONTROL=str(control),TEST_STORAGE_FULL='yes'),'org.ideacapture.backend.FaultBackendKt')
        c=command('Large retained capture '+('x'*131072));route='/v1/submissions/'+str(uuid.uuid4());assert local(route,'PUT',c)[0]==200
        description=dict(version=1,id=c['captureId'],comment=c['comment'],capturedAt=c['capturedAt'],localDate='2026-11-14',utcOffset='-11:00')
        await_value(lambda:remote(c['captureId'],'PUT',description)[0]==503,'actual SQLite FULL intake')
        assert remote(c['captureId'])[0]==404 and local(route)[0]==200
        assert len(local('/v1/queue')[1])==1
        stop(bp);bp=launch('backend',benv)
        await_value(lambda:local('/v1/queue')[1]==[],'repair SQLite capacity')
        print('PASS A11: real SQLite FULL never acknowledges incomplete intake or deletes client copy; repair delivers')

        # Crash after durable intent, with the expected file absent: ordinary retry cannot republish.
        stop(bp);(control/'reached').unlink(missing_ok=True);(control/'release').unlink(missing_ok=True)
        bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
        c=command('Unknown publication must stop');route='/v1/submissions/'+str(uuid.uuid4());assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'publishing intent committed');bp.kill();bp.wait(timeout=5)
        bp=launch('backend',benv)
        await_value(lambda:remote(c['captureId'])[0]==200 and remote(c['captureId'])[1]['state']=='uncertain','conservative recovered intent')
        time.sleep(1.5)
        assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
        assert local(route)[0]==200
        healthy=command('Healthy capture continues past uncertain capture');assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',healthy)[0]==200
        await_value(lambda:remote(healthy['captureId'])[0]==200 and remote(healthy['captureId'])[1]['state']=='delivered','independent healthy publication')
        await_value(lambda:len(local('/v1/queue')[1])==1,'only uncertain local copy remains')
        print('PASS A11/A14: crash at publication intent stops unknown outcome; independent captures still deliver')
        # Race a real owner-created destination after allocation: link must never overwrite it.
        stop(bp);(control/'reached').unlink(missing_ok=True);(control/'release').unlink(missing_ok=True)
        bp=launch('backend',dict(benv,TEST_PHASE='prepared',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
        c=command('Collision safe capture');route='/v1/submissions/'+str(uuid.uuid4());assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'prepared collision race')
        staged=[p for p in inbox.glob('.idea-capture-*.tmp') if c['captureId'] in p.read_text()];assert len(staged)==1
        note_id=json.loads(staged[0].read_text().split('id: ',1)[1].split('\n',1)[0])
        owner=inbox/(note_id+' Capture.md');owner.write_text('Owner note must remain byte-identical')
        (control/'release').touch()
        await_value(lambda:remote(c['captureId'])[1]['state']=='delivered','new collision-safe name')
        assert owner.read_text()=='Owner note must remain byte-identical'
        assert sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
        print('PASS A11: actual allocated-name race preserves owner bytes and allocates a compatible distinct note')
        # A real directory fsync/open denial AFTER link visibility must remain uncertain.
        stop(bp);(control/'reached').unlink(missing_ok=True);(control/'release').unlink(missing_ok=True)
        bp=launch('backend',dict(benv,TEST_PHASE='published',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
        c=command('Visible publication with directory durability failure');route='/v1/submissions/'+str(uuid.uuid4());assert local(route,'PUT',c)[0]==200
        await_value(lambda:(control/'reached').exists(),'visible publication before directory sync')
        visible=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()];assert len(visible)==1
        inbox.chmod(0o000);(control/'release').touch()
        await_value(lambda:remote(c['captureId'])[1]['state']=='uncertain','fsync permission failure becomes uncertain')
        inbox.chmod(0o700);visible[0].unlink();stop(bp);bp=launch('backend',benv)
        await_value(lambda:remote(c['captureId'])[0]==200,'restart after visible failure');time.sleep(1.5)
        assert remote(c['captureId'])[1]['state']=='uncertain' and local(route)[0]==200
        assert not any(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
        print('PASS A11/A14: directory durability failure after visibility never becomes republishable; removal/restart retains uncertainty')



    finally:
        for p in reversed(processes): stop(p)
        proxy.shutdown();proxy.server_close()
