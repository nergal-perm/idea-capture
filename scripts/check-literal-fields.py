#!/usr/bin/env python3
"""Real loopback -> verified HTTPS -> independent backend/store/Inbox."""
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import hashlib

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
def launch(module, env, launcher=None):
    command = [launcher or os.environ.get('IDEA_CAPTURE_TEST_LAUNCHER', str(ROOT/'build/idea-capture-linux/app/bin/IdeaCapture')), '--backend' if module=='backend' else '--service']
    environment={k:v for k,v in os.environ.items() if not k.startswith('IDEA_CAPTURE_') and k not in ('CAPTURE_CONFIG','JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS')}; environment.update(env)
    p = subprocess.Popen(command, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    processes.append(p)
    return p
from form_fixture import stop, verified_https
from contextlib import nullcontext
with nullcontext(tempfile.mkdtemp(prefix='idea-capture-markdown-')) as temp:
    t = Path(temp); vault=t/'vault'; vault.mkdir(); inbox = vault/'inbox'; inbox.mkdir(); backend = t/'backend'; backend.mkdir(); client = t/'client'
    with verified_https(t, Path(JAVA)/'bin/java') as (proxy, backend_port):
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
            cp=launch('client-service',cenv); d=service()
            bp=launch('backend',benv,os.environ.get('IDEA_CAPTURE_TEST_PREVIOUS_LAUNCHER'))
            prior=command('Prior delivered literal comment Ω',source={'text':'Prior source\n```'})
            assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',prior)[0]==200
            await_value(lambda: local('/v1/queue')[1]==[], 'prior delivery')
            prior_path=next(inbox.glob('*.md'))
            prior_receipt=remote(prior['captureId'])
            prior_checksum=hashlib.sha256(prior_path.read_bytes()).hexdigest()
            stop(bp); bp=launch('backend',benv)
            await_value(lambda: remote(prior['captureId'])==prior_receipt, 'prior receipt after upgrade')
            cases = [
                ('heading', '  SOURCE_START 🐈\n\n## Comment\n\nSOURCE_OWNED_WORDS\n\n```text\nSOURCE_FENCED_WORDS\n```\nSOURCE_END\n  ', '  Title Ω\n\n## Comment\n\nCONTEXT_OWNED_WORDS\n~~~~~~~\n  '),
                ('open-fence', '  SOURCE_START 🐈\n\n## Comment\n\nSOURCE_OWNED_WORDS\n\n```text\nSOURCE_OPEN_FENCE\n  ', '  Title Ω\n\n## Comment\n\nCONTEXT_OWNED_WORDS\n~~~~~~~\n  '),
            ]
            results=[]
            historical=[(prior_path,prior_checksum,prior['captureId'],prior_receipt)]
            for name,source,title in cases:
                comment='  AUTHOR_COMMENT_SENTINEL_'+name+' 🐈\n\n## Source material\n~~~\n~~~~~~~\n```\nAUTHOR_END\n  '
                context_values={'title':{'value':title,'provenance':'received'}, 'url':{'value':'https://example.invalid/Ω\n\n## Comment\n~~~\n  ','provenance':'manual'}, 'application':{'value':'  App\n<div>\n## Comment\n','provenance':'received'}, 'filename':{'value':'  Ω.md\n~~~\n## Source context\n  ','provenance':'manual'}}
                c=command(comment, source={'text':source,'context':context_values})
                submission=local('/v1/submissions/'+str(uuid.uuid4()),'PUT',c)
                assert submission[0]==200, submission
                await_value(lambda: local('/v1/queue')[1]==[], 'delivered and cleaned '+name)
                receipt=remote(c['captureId']); assert receipt[0]==200 and receipt[1]['state']=='delivered',receipt
                notes=[p for p in inbox.glob('*.md') if c['captureId'] in p.read_text()];assert len(notes)==1
                raw=notes[0].read_bytes(); note=raw.decode()
                assert source.encode() in raw and comment.encode() in raw
                assert all(value['value'].encode() in raw for value in context_values.values())
                body=note.split('---\n',2)[2]
                (t/(name+'.body.md')).write_text(body)
                for kind in ['html','xml']:
                    out=subprocess.check_output(['cmark-gfm','--sourcepos','--to',kind],input=body.encode())
                    (t/(name+'.'+kind)).write_bytes(out)
                tree=ET.fromstring((t/(name+'.xml')).read_text())
                ns={'c':'http://commonmark.org/xml/1.0'}
                headings=[''.join(h.itertext()).strip() for h in tree.findall('.//c:heading',ns)]
                assert headings==['Source material','Source context','Title (received)','URL (manual)','Application (received)','Filename (manual)','Comment'], headings
                blocks=[b.text for b in tree.findall('.//c:code_block',ns)]
                assert blocks==[source+'\n']+[value['value']+'\n' for value in context_values.values()]+[comment+'\n'], blocks
                (t/(name+'.input.json')).write_text(json.dumps(c,ensure_ascii=False,indent=2))
                for path,checksum,old_id,old_receipt in historical:
                    assert hashlib.sha256(path.read_bytes()).hexdigest()==checksum
                    assert remote(old_id)==old_receipt
                historical.append((notes[0],hashlib.sha256(raw).hexdigest(),c['captureId'],receipt))
                results.append({'case':name,'local_save_status':submission[0],'queue_after':local('/v1/queue')[1], 'backend_status':receipt[1],'note':str(notes[0]),'all_exact_input_utf8_substrings_present':True})
            (t/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
            stop(bp); bp=launch('backend',benv)
            for path,checksum,old_id,old_receipt in historical:
                await_value(lambda: remote(old_id)==old_receipt,'receipt survives restart')
                assert hashlib.sha256(path.read_bytes()).hexdigest()==checksum
            print('PASS exact literal fields in separate cmark blocks, generated boundaries, permanent receipts and unchanged delivered notes')
            print(str(t))
            print(json.dumps(results,ensure_ascii=False,indent=2))
        finally:
            for p in processes: stop(p)
