#!/usr/bin/env python3
"""Actual bundled Omarchy draft lifecycle through real public service and HTTPS backend.
Only owned synthetic windows receive physical ASCII input. No clipboard or WM config changes.
If OCR omits a visible control, independently review its current screenshot and add imageTarget
(pixel coordinates within that image) to the emitted exact hit request as *.verified-hit.json.
The manifest must match the current PID/address/geometry/screenshot hash before guarded input.
"""
from datetime import datetime, timedelta, timezone
import http.client
import http.server
import json
import os
import re
import fcntl
import stat
import hashlib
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

def wait_for(fn, description, timeout=20):
    for _ in range(round(timeout/.05)):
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
    bp=None; origin=None; owner_pid=None
    try:
        wait_for(lambda:(client/'service.json').exists() and get_queue(client)==[], 'local discovery')
        evidence=Path(os.environ['IDEA_CAPTURE_NATIVE_EVIDENCE']); evidence.mkdir(parents=True,exist_ok=True)
        assert subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL).returncode!=0,'Desktop locked: no native input'
        keymaps=[k.get('active_keymap','') for k in json.loads(subprocess.check_output(['hyprctl','devices','-j'])).get('keyboards',[])]
        assert any('English' in k for k in keymaps),'Current English layout required for physical ASCII fixture'
        keys=evidence/'DraftKeys.java'
        keys.write_text('''import java.awt.*; import java.awt.event.*; import javax.swing.*;
public class DraftKeys {public static void main(String[] a)throws Exception {
 if(a[0].equals("origin")){SwingUtilities.invokeLater(()->{JFrame f=new JFrame("Idea Capture owned synthetic source");f.add(new JLabel("Owned synthetic source",SwingConstants.CENTER));f.setSize(520,240);f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);f.setVisible(true);});return;}
 Robot r=new Robot();r.setAutoDelay(25);
 if(a[0].equals("click")){r.mouseMove(Integer.parseInt(a[1]),Integer.parseInt(a[2]));r.mousePress(InputEvent.BUTTON1_DOWN_MASK);r.mouseRelease(InputEvent.BUTTON1_DOWN_MASK);}
 if(a[0].equals("type"))for(char c:a[1].toCharArray()){int k=c==' '?KeyEvent.VK_SPACE:KeyEvent.getExtendedKeyCodeForChar(c);r.keyPress(k);r.keyRelease(k);}
}}''')
        subprocess.run([str(JAVA.parent/'javac'),str(keys)],check=True)
        origin=subprocess.Popen([str(JAVA),'-cp',str(evidence),'DraftKeys','origin'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def windows():return json.loads(subprocess.check_output(['hyprctl','clients','-j']))
        def active():return json.loads(subprocess.check_output(['hyprctl','activewindow','-j']))
        ow=wait_for(lambda:next((w for w in windows() if w['pid']==origin.pid),None),'own source mapped')
        launcher=ROOT/'desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture'
        owner_pid=None; actions=[]
        def launch(args=(),source=None):
            started=time.monotonic()
            result=subprocess.run([str(launcher),*args],input=json.dumps(source,ensure_ascii=False).encode() if source else b'',env=env,capture_output=True,timeout=35)
            assert result.returncode==0,result.stderr.decode()
            assert b'pure virtual method called' not in result.stderr,result.stderr.decode()
            pid=int((client/'ui/process.pid').read_text())
            actions.append({'launchArgs':list(args),'ownerPid':pid,'launcherSeconds':round(time.monotonic()-started,3)})
            return pid
        def edit_distance(left,right):
            previous=list(range(len(right)+1))
            for i,a in enumerate(left,1):
                current=[i]
                for j,b in enumerate(right,1):current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(a!=b)))
                previous=current
            return previous[-1]
        def image_text(name,target):
            w=active(); assert w.get('pid')==owner_pid,'Owned UI is not active; no screenshot/input'
            x,y=w['at'];width,height=w['size'];path=evidence/(name+'.png')
            subprocess.run(['grim','-g',f'{x},{y} {width}x{height}',str(path)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            data=subprocess.check_output(['tesseract',str(path),'stdout','tsv'],stderr=subprocess.DEVNULL).decode().splitlines()
            tokens=[]
            for line in data[1:]:
                cells=line.split('\t')
                if len(cells)==12 and cells[11].strip():tokens.append((cells[11].lower(),*[int(cells[i]) for i in [6,7,8,9]]))
            # Re-read a measured near-match with whitespace before accepting its text.
            # Input still requires exact recognition; a fuzzy candidate alone never authorizes a click.
            for i,token in enumerate(list(tokens)):
                candidates=[word for word in target.lower().split() if len(word)>=4 and word!=token[0] and edit_distance(word,token[0])<=2]
                if not candidates:continue
                left=max(0,token[1]-12);top=max(0,token[2]-12);width=token[3]+24;height=token[4]+24
                crop=evidence/'current-word-ocr.png'
                subprocess.run(['magick',str(path),'-crop',f'{width}x{height}+{left}+{top}','+repage','-resize','400%','-colorspace','Gray','-threshold','75%',str(crop)],check=True,stderr=subprocess.DEVNULL)
                reread=subprocess.check_output(['tesseract',str(crop),'stdout','--psm','7'],stderr=subprocess.DEVNULL).decode().strip().lower()
                if reread in candidates:tokens[i]=(reread,*token[1:])
            # Whole-frame OCR can ignore white text on a filled primary button.
            # Detect its actual current color components, then OCR those measured bounds.
            components=subprocess.check_output(['magick',str(path),'-fuzz','8%','-fill','#00ff00','-opaque','#6200ee','-fuzz','0','-fill','black','+opaque','#00ff00','-fill','white','-opaque','#00ff00','-define','connected-components:verbose=true','-connected-components','8','null:'],stderr=subprocess.DEVNULL).decode()
            for component in components.splitlines():
                match=re.search(r'(\d+)x(\d+)\+(\d+)\+(\d+).*? ([\d.e+]+) srgb\(255,255,255\)',component)
                if not match:continue
                width,height,left,top=map(int,match.groups()[:4])
                if width<30 or not 18<=height<=100 or float(match.group(5))<500:continue
                crop=evidence/'current-primary-button-ocr.png'
                subprocess.run(['magick',str(path),'-crop',f'{width}x{height}+{left}+{top}','+repage','-negate','-resize','300%','-colorspace','Gray','-threshold','50%',str(crop)],check=True,stderr=subprocess.DEVNULL)
                rows=subprocess.check_output(['tesseract',str(crop),'stdout','--psm','7','tsv'],stderr=subprocess.DEVNULL).decode().splitlines()
                for row in rows[1:]:
                    cells=row.split('\t')
                    if len(cells)==12 and cells[11].strip():tokens.append((cells[11].lower(),left+int(cells[6])/3,top+int(cells[7])/3,int(cells[8])/3,int(cells[9])/3))
            return w,tokens,' '.join(row[0] for row in tokens)
        def observe(phrase,name):
            until=time.monotonic()+15
            while time.monotonic()<until:
                if active().get('pid')==owner_pid:
                    w,tokens,text=image_text(name,phrase)
                    if phrase.lower() in text:return w,tokens,text
                time.sleep(.05)
            raise AssertionError('Own UI did not show '+phrase)
        def click(label,name):
            try:
                w,tokens,text=observe(label,name)
                words=label.lower().split();match=None
                for i in range(len(tokens)-len(words)+1):
                    if [r[0] for r in tokens[i:i+len(words)]]==words:
                        match=tokens[i:i+len(words)];break
                assert match,'Measured label tokens missing: '+label
                left=min(r[1] for r in match);top=min(r[2] for r in match);right=max(r[1]+r[3] for r in match);bottom=max(r[2]+r[4] for r in match)
                image_target=[(left+right)/2,(top+bottom)/2]
                verification='current OCR bounds'
            except AssertionError:
                w=active();assert w.get('pid')==owner_pid,'No manual hit handoff outside exact owned UI'
                path=evidence/(name+'.png')
                request={'control':label,'ownerPid':owner_pid,'address':w['address'],'windowAt':w['at'],'windowSize':w['size'],'screenshotSha256':hashlib.sha256(path.read_bytes()).hexdigest()}
                (evidence/(name+'.hit-request.json')).write_text(json.dumps(request,indent=2))
                print('Awaiting screenshot-verified hit manifest: '+name,flush=True)
                manifest=evidence/(name+'.verified-hit.json')
                until=time.monotonic()+60
                while not manifest.exists() and time.monotonic()<until:time.sleep(.05)
                assert manifest.exists(),'No independent screenshot-verified hit manifest supplied'
                verified=json.loads(manifest.read_text())
                assert all(verified.get(k)==v for k,v in request.items()),'Hit manifest does not match exact current screenshot/PID/geometry'
                image_target=verified['imageTarget'];assert len(image_target)==2 and all(isinstance(v,(int,float)) for v in image_target)
                verification='independently reviewed screenshot manifest'
            scale=next(m['scale'] for m in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if m['id']==w['monitor'])
            assert 0<image_target[0]<w['size'][0]*scale and 0<image_target[1]<w['size'][1]*scale
            point=[round(w['at'][0]*scale+image_target[0]),round(w['at'][1]*scale+image_target[1])]
            current=active()
            assert current.get('address')==w['address'] and current.get('pid')==owner_pid and current.get('at')==w['at'] and current.get('size')==w['size']
            key('click',*point)
            actions.append({'control':label,'verification':verification,'ownPid':owner_pid,'windowAt':w['at'],'windowSize':w['size'],'scale':scale,'measuredPhysicalTarget':point})
        def key(*args):
            assert subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL).returncode!=0,'Desktop locked: abort input'
            assert active().get('pid')==owner_pid,'Own UI focus required for input'
            subprocess.run([str(JAVA),'-cp',str(evidence),'DraftKeys',*map(str,args)],check=True)
        owner_pid=launch()
        assert stat.S_IMODE((client/'ui').stat().st_mode)==0o700
        assert all(stat.S_IMODE((client/'ui'/name).stat().st_mode)==0o600 for name in ['access.json','process.pid'])
        with (client/'ui/owner.lock').open('r+') as lock:
            try: fcntl.lockf(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise AssertionError('UI process must hold the effective POSIX owner lock')
        access=json.loads((client/'ui/access.json').read_text())
        assert set(access)=={'version','port','token'} and access['version']==1
        for headers,body,status in [({},b'{}',403),({'Authorization':'Bearer '+access['token'],'Origin':'https://example.invalid'},b'{}',403),({'Authorization':'Bearer '+access['token']},b'not-json',400)]:
            request=urllib.request.Request(f"http://127.0.0.1:{access['port']}/v1/entry",data=body,headers=headers,method='POST')
            try: urllib.request.urlopen(request,timeout=4)
            except urllib.error.HTTPError as failure: assert failure.code==status
            else: raise AssertionError('UI entry access guard accepted invalid input')
        observe('Delivery queue','01-normal-queue')
        queue_address=active()['address']
        initial_queue_floating=active()['floating']
        click('New capture','02-new-capture')
        observe('Your own comment','03-initial-small-form')
        w=wait_for(lambda:next((w for w in windows() if w['pid']==owner_pid and w.get('floating') and w['size']==[640,720]),None),'product capture-only floating geometry')
        monitor=next(m for m in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if m['id']==w['monitor'])
        reserve=monitor['reserved'];scale=monitor['scale']
        assert w['at'][0]>=monitor['x']+reserve[0] and w['at'][1]>=monitor['y']+reserve[1]
        assert w['at'][0]+w['size'][0]<=monitor['x']+monitor['width']/scale-reserve[2]
        assert w['at'][1]+w['size'][1]<=monitor['y']+monitor['height']/scale-reserve[3]
        key('type','retained thought')
        observe('retained thought','04-typed-draft')
        original_access=(client/'ui/access.json').read_text()
        try:
            (client/'ui/access.json').write_text(json.dumps(dict(access,token='synthetic-invalid-token')))
            rejected=subprocess.run([str(launcher),'--capture'],input=b'',env=env,capture_output=True,timeout=35)
            assert rejected.returncode!=0 and b'Cannot' in rejected.stderr,'Unconfirmed forward needs honest nonzero failure'
            assert b'pure virtual method called' not in rejected.stderr,rejected.stderr.decode()
            assert int((client/'ui/process.pid').read_text())==owner_pid,'A forward failure must not create a second UI owner'
        finally: (client/'ui/access.json').write_text(original_access)
        observe('retained thought','04b-forward-access-failure-retains-draft')
        click('Dismiss','05-dismiss-to-queue')
        observe('Delivery queue','06-queue-after-dismiss')
        wait_for(lambda:active().get('pid')==owner_pid and active().get('floating')==initial_queue_floating,'queue geometry restored after dismiss')
        assert launch(['--capture'])==owner_pid,'Repeated launch spawned an independent draft owner'
        observe('retained thought','07-resumed-draft')
        source={'text':'  Incoming native source Ω 😀\nnext line\n  ','context':{'title':None,'url':None,'application':{'value':'Owned synthetic reader','provenance':'received'},'filename':None}}
        source_args=['--source-stdin','--return-window',ow['address'],'--return-pid',str(origin.pid)]
        assert launch(source_args,source)==owner_pid
        observe('Replace unsaved draft?','08-replacement-warning')
        assert active()['address']==queue_address,'Source forwarding replaced the queue window instead of changing its content'
        click('Return to existing draft','09-return-to-existing')
        observe('retained thought','10-old-draft-intact')
        assert launch(source_args,source)==owner_pid
        click('Discard draft and replace','11-explicit-replacement')
        observe('Your own comment','12-incoming-form')
        key('type','new author thought')
        observe('new author thought','13-new-comment')
        stop(cp)
        click('Save','14-save-with-service-stopped')
        observe('retained','15-definite-failure')
        click('Dismiss','16-dismiss-failed-input')
        wait_for(lambda:active().get('pid')==origin.pid,'dismiss returns original owned source')
        assert launch(['--capture'])==owner_pid
        observe('new author thought','17-failed-input-resumed')
        assert active()['address']==queue_address,'Hidden UI did not resume its existing window'
        cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait_for(lambda:get_queue(client)==[],'repaired service')
        click('Save','18-save-repaired')
        captures=wait_for(lambda:get_queue(client),'durable saved capture')
        assert len(captures)==1
        capture=captures[0]['capture']; assert capture['source']==source and capture['comment']=='new author thought' and capture['category'] is None
        wait_for(lambda:active().get('pid')==origin.pid and active().get('address')==ow['address'],'successful Save returns exact source window/PID')
        assert not any(w['pid']==owner_pid for w in windows()),'Saved form remains visible'
        os.kill(owner_pid,0)
        assert launch()==owner_pid
        observe('Delivery queue','19-saved-queue')
        wait_for(lambda:active().get('pid')==owner_pid and active().get('floating')==initial_queue_floating,'queue geometry restored after hidden save and reopen')
        click('New capture','20-cleared-draft')
        observe('Your own comment','21-new-empty-form')
        key('type','unsaved restart sentinel')
        observe('unsaved restart sentinel','22-unsaved-before-restart')
        for path in (client/'ui').iterdir():
            assert b'unsaved restart sentinel' not in path.read_bytes() and b'Incoming native source' not in path.read_bytes(),'Draft content persisted in UI metadata'
        old_pid=owner_pid;os.kill(owner_pid,15)
        wait_for(lambda:not any(w['pid']==old_pid for w in windows()),'UI owner stopped')
        owner_pid=launch(['--capture','--return-window',ow['address'],'--return-pid',str(origin.pid)])
        assert owner_pid!=old_pid
        _,_,text=observe('Your own comment','23-restarted-empty-form')
        assert 'unsaved restart sentinel' not in text and 'new author thought' not in text and 'retained thought' not in text
        assert [item['capture'] for item in get_queue(client)]==[item['capture'] for item in captures],'UI restart changed immutable service-owned capture'
        key('type','after restart thought')
        click('Save','24-save-after-restart')
        wait_for(lambda:len(get_queue(client))==2,'second distinct saved capture')
        second=next(item['capture'] for item in get_queue(client) if item['capture']['id']!=capture['id'])
        assert second['comment']=='after restart thought' and second['source'] is None and second['category'] is None
        wait_for(lambda:active().get('pid')==origin.pid,'second save returns to source')
        assert launch()==owner_pid
        observe('Delivery queue','25-queue-before-quit')
        quitting_pid=owner_pid
        click('Quit application (clears unsaved draft)','26-ordinary-quit')
        wait_for(lambda:not (client/'ui/process.pid').exists(),'ordinary Quit releases UI ownership')
        assert not any(w['pid']==quitting_pid for w in windows()),'Quit left the UI window mapped'
        owner_pid=None
        benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port))
        bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        pending=get_queue(client)
        due=max(datetime.fromisoformat(item['nextAttemptAt'].replace('Z','+00:00')) for item in pending)
        timeout=max(20,min(330,(due-datetime.now(timezone.utc)).total_seconds()+30))
        wait_for(lambda:get_queue(client)==[],'UI-closed headless delivery/cleanup',timeout=timeout)
        notes=list(inbox.glob('*.md'));assert len(notes)==2
        contents='\n'.join(p.read_text() for p in notes)
        assert source['text'] in contents and 'new author thought' in contents and 'after restart thought' in contents
        assert 'unsaved restart sentinel' not in contents and 'retained thought' not in contents
        (evidence/'native-actions.json').write_text(json.dumps(actions,indent=2))
        (evidence/'saved.json').write_text(json.dumps(captures,ensure_ascii=False,indent=2))
        print('PASS packaged actual Omarchy: normal queue, focused small form, dismiss/resume, one UI owner, warned return/replacement, failed-save resume, exact source return, UI restart clears only draft, UI-closed HTTPS backend delivery/cleanup',flush=True)
    finally:
        if owner_pid is None and (client/'ui/process.pid').exists():
            candidate=int((client/'ui/process.pid').read_text())
            try:
                if Path('/proc/'+str(candidate)+'/exe').resolve()==launcher.resolve(): owner_pid=candidate
            except OSError: pass
        if owner_pid:
            try: os.kill(owner_pid,15)
            except ProcessLookupError: pass
        if origin is not None: stop(origin)
        stop(cp)
        if bp is not None: stop(bp)
        proxy.shutdown(); proxy.server_close()
