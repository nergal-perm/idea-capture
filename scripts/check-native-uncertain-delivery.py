#!/usr/bin/env python3
"""Own-window Compose queue actions with real local service, verified HTTPS and stores.
Requires an unlocked desktop; clicks only the own PID after focus/lock checks.
No clipboard, configuration, lock-screen or other application input.
"""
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
    if module == "backend": await_value(lambda: request(endpoint+"/v1/captures/"+str(uuid.uuid4()),context=context)[0]==404,"backend ready")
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
        def do_POST(self): self.forward()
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
    ui=None
    evidence=Path(os.environ.get('IDEA_CAPTURE_NATIVE_EVIDENCE','/tmp/idea-capture-native19'))
    evidence.mkdir(parents=True,exist_ok=True)
    keys=t/'NativeKeys.java'
    keys.write_text('''import java.awt.*; import java.awt.event.*;
public class NativeKeys { public static void main(String[] a) throws Exception {
 Robot r=new Robot(); r.setAutoDelay(25); r.mouseMove(Integer.parseInt(a[1]),Integer.parseInt(a[2]));
 if(a[0].equals("scroll")){r.mouseWheel(Integer.parseInt(a[3]));return;}
 r.mousePress(InputEvent.BUTTON1_DOWN_MASK);r.mouseRelease(InputEvent.BUTTON1_DOWN_MASK);
}}''')
    subprocess.run([JAVA+'/bin/javac',str(keys)],check=True)
    actions=[]
    def unlocked():
        assert subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL).returncode!=0,'Desktop is locked; no input is permitted'
    def window():
        return await_value(lambda:next((w for w in json.loads(subprocess.check_output(['hyprctl','clients','-j'])) if w['pid']==ui.pid),None),'own Compose queue')
    def screenshot(name):
        w=window();x,y=w['at'];width,height=w['size'];path=evidence/(name+'.png')
        subprocess.run(['grim','-g',f'{x},{y} {width}x{height}',str(path)],check=True)
        return w,path
    def click_button(label,name):
        unlocked();w=window()
        await_value(lambda:json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')==ui.pid,'own queue already focused')
        for attempt in range(6):
            w,path=screenshot(name+('-scroll'+str(attempt) if attempt else ''))
            text=subprocess.check_output(['tesseract',str(path),'stdout','tsv'],stderr=subprocess.DEVNULL,text=True)
            groups={}
            for line in text.splitlines()[1:]:
                fields=line.split('\t')
                if len(fields)==12 and fields[11].strip(): groups.setdefault(tuple(fields[1:5]),[]).append(fields)
            match=next((words for words in groups.values() if label.lower() == ' '.join(v[11] for v in words).lower()),None)
            if match is not None: break
            unlocked()
            assert json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')==ui.pid
            monitor=next(v for v in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if v['id']==w['monitor'])
            center=[round((w['at'][0]+w['size'][0]/2)*monitor['scale']),round((w['at'][1]+w['size'][1]/2)*monitor['scale'])]
            subprocess.run([JAVA+'/bin/java','-cp',str(t),'NativeKeys','scroll',*map(str,center),'4'],check=True)
            actions.append(dict(control='own queue scroll',ownPid=ui.pid,physicalTarget=center))
            time.sleep(.35)
        assert match is not None,('Button not found in own screenshots',label,text)
        left=min(int(v[6]) for v in match);top=min(int(v[7]) for v in match)
        right=max(int(v[6])+int(v[8]) for v in match);bottom=max(int(v[7])+int(v[9]) for v in match)
        monitor=next(v for v in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if v['id']==w['monitor'])
        image_width=__import__('struct').unpack('>II',path.read_bytes()[16:24])[0]
        ratio=image_width/w['size'][0];scale=monitor['scale']
        target=[round((w['at'][0]+(left+right)/2/ratio)*scale),round((w['at'][1]+(top+bottom)/2/ratio)*scale)]
        unlocked()
        assert json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')==ui.pid
        subprocess.run([JAVA+'/bin/java','-cp',str(t),'NativeKeys','click',*map(str,target)],check=True)
        after=json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')
        actions.append(dict(button=label,ownPid=ui.pid,activeAfter=after,physicalTarget=target,windowAt=w['at'],windowSize=w['size'],scale=scale))
        assert after==ui.pid,'Own queue lost focus; no further input permitted'
    try:
        unlocked();cp=launch('client-service',cenv);d=service()
        for action,label in [('confirm_prior_delivery','Confirm prior delivery'),('authorize_new_attempt','Authorize another publication')]:
            control=t/action;control.mkdir()
            bp=launch('backend',dict(benv,TEST_PHASE='publishing_committed',TEST_CONTROL=str(control)),'org.ideacapture.backend.FaultBackendKt')
            c=command('Synthetic queue '+action,source={'text':'Exact original source'},category='idea');route='/v1/submissions/'+str(uuid.uuid4())
            assert local(route,'PUT',c)[0]==200
            await_value(lambda:(control/'reached').exists(),'native uncertain intent');bp.kill();bp.wait(timeout=5)
            bp=launch('backend',benv)
            await_value(lambda:any(x['capture']['id']==c['captureId'] and x.get('uncertaintyToken') for x in local('/v1/queue')[1]),'actual queue uncertainty')
            healthy=command('Independent healthy work while queue item blocked')
            assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',healthy)[0]==200
            await_value(lambda:remote(healthy['captureId'])[0]==200 and remote(healthy['captureId'])[1]['state']=='delivered','independent healthy work')
            await_value(lambda:len(local('/v1/queue')[1])==1,'single uncertain native item')
            launcher=ROOT/'desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture'
            ui=subprocess.Popen([str(launcher)],env=dict(os.environ,**cenv),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);processes.append(ui)
            window();time.sleep(2.5)
            click_button(label,action+'-before')
            await_value(lambda:local('/v1/queue')[1]==[],'native action silent cleanup')
            assert local(route)[0]==404 and remote(c['captureId'])[1]['state']=='delivered'
            count=sum(c['captureId'] in p.read_text() for p in inbox.glob('*.md'))
            assert count==(0 if action=='confirm_prior_delivery' else 1)
            if count:
                note=next(p.read_text() for p in inbox.glob('*.md') if c['captureId'] in p.read_text())
                assert c['comment'] in note and c['source']['text'] in note and c['capturedAt'] in note
            time.sleep(2.5);screenshot(action+'-after')
            stop(ui);ui=None;stop(bp)
            print('PASS actual shared Compose queue:',label,'through real local HTTP/verified HTTPS, durable receipt and complete silent cleanup')
    finally:
        (evidence/'native-actions.json').write_text(json.dumps(actions,indent=2))
        for p in reversed(processes): stop(p)
        proxy.shutdown();proxy.server_close()
