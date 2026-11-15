#!/usr/bin/env python3
"""Opt-in real installed systemd user lifecycle; isolated stores/Inbox, no personal captures.

Requires absent exact owned unit names and explicit isolated XDG/bin directories.
Leaves only its synthetic fixture intact; removes its exact runtime unit links.
"""
import http.client
import http.server
import json
import os
from pathlib import Path
import socket
import signal
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

root = Path(__file__).resolve().parents[1]
package = Path(sys.argv[1]).resolve()
fixture = Path(sys.argv[2]).resolve()
fixture.mkdir(parents=True,exist_ok=True); fixture.chmod(0o700)
manager = root/'scripts/manage-linux.py'
state = Path(os.environ.get('XDG_STATE_HOME',Path.home()/'.local/state'))/'idea-capture'
config = Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'idea-capture/stage1.json'
for path in [state, config, Path(os.environ['IDEA_CAPTURE_BIN_DIR']), Path(os.environ['XDG_DATA_HOME'])]:
    assert path.is_relative_to(fixture), 'Fully isolate bin and all XDG directories beneath the fixture'
for name in ['idea-capture-client.service','idea-capture-backend.service']:
    existing=subprocess.check_output(['systemctl','--user','show','-p','LoadState','--value',name]).decode().strip()
    assert existing=='not-found', 'Existing service must be preserved; refuse fixture installation'
vault=fixture/'vault'; inbox=vault/'Inbox'; inbox.mkdir(parents=True,exist_ok=True)
with socket.socket() as probe:
    probe.bind(('127.0.0.1',0));backend_port=probe.getsockname()[1]
names=['idea-capture-client.service','idea-capture-backend.service']
def manage(*args): subprocess.run([sys.executable,str(manager),*args],check=True,stdout=subprocess.DEVNULL)
def ctl(*args): return subprocess.check_output(['systemctl','--user',*args],stderr=subprocess.DEVNULL).decode().strip()
def wait(fn,label):
    for _ in range(400):
        try:
            result=fn()
            if result:return result
        except (OSError,ValueError,urllib.error.URLError):pass
        time.sleep(.05)
    raise AssertionError(label)
def request(url,method='GET',body=None,token=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    try:
        with urllib.request.urlopen(urllib.request.Request(url,None if body is None else json.dumps(body).encode(),headers,method=method),timeout=3) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as error:return error.code,json.load(error)
def local(route,method='GET',body=None):
    d=json.loads((state/'service.json').read_text())
    return request('http://127.0.0.1:'+str(d['port'])+route,method,body,d['token'])
def ready():return local('/v1/queue')[0]==200

def pid(name):return int(ctl('show','-p','MainPID','--value',name))

subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(fixture/'key.pem'),'-out',str(fixture/'cert.pem'),'-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
subprocess.run([os.environ['JAVA_HOME']+'/bin/keytool','-importcert','-noprompt','-alias','fixture','-file',str(fixture/'cert.pem'),'-keystore',str(fixture/'trust.p12'),'-storepass','synthetic-test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
class Proxy(http.server.BaseHTTPRequestHandler):
    def do_GET(self):self.forward()
    def do_PUT(self):self.forward()
    def forward(self):
        conn=http.client.HTTPConnection('127.0.0.1',backend_port,timeout=3)
        try:
            conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
            r=conn.getresponse();data=r.read();self.send_response(r.status);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
        except OSError:
            try:self.send_error(503)
            except OSError:pass
        finally:conn.close()
    def log_message(self,*args):pass
proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy)
tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(fixture/'cert.pem',fixture/'key.pem');proxy.socket=tls.wrap_socket(proxy.socket,server_side=True)
threading.Thread(target=proxy.serve_forever,daemon=True).start()
try:
    manage('install','--package',str(package))
    manage('configure','--vault',str(vault),'--inbox',str(inbox),'--backend-url','https://localhost:'+str(proxy.server_port),'--port',str(backend_port))
    c=json.loads(config.read_text()); c['JAVA_TOOL_OPTIONS']='-Djavax.net.ssl.trustStore='+str(fixture/'trust.p12')+' -Djavax.net.ssl.trustStorePassword=synthetic-test -Duser.home='+str(fixture/'java-home');c['XDG_CACHE_HOME']=str(fixture/'cache');(fixture/'java-home').mkdir();(fixture/'cache').mkdir(); config.write_text(json.dumps(c));config.chmod(0o600)
    unitdir=config.parent.parent/'systemd/user'
    ctl('--runtime','link',*[str(unitdir/name) for name in names]);ctl('daemon-reload')
    ctl('--runtime','enable','--now',*names);wait(ready,'installed client')
    wait(lambda:pid(names[1])>0,'installed backend')
    print('PASS default.target enable/start: distinct unprivileged client/backend, headless startup (existing login)')
    client_pid,backend_pid=pid(names[0]),pid(names[1]);assert client_pid!=backend_pid
    for service_pid in [client_pid,backend_pid]:
        environment_entries=(Path('/proc')/str(service_pid)/'environ').read_bytes().split(b'\0')
        assert not any(value.startswith((b'DISPLAY=',b'WAYLAND_DISPLAY=',b'XAUTHORITY=')) for value in environment_entries)
    for name,old in zip(names,[client_pid,backend_pid]):
        subprocess.run(['systemctl','--user','kill','--signal=SIGKILL',name],check=True)
        wait(lambda:pid(name)>0 and pid(name)!=old,'supervised restart')
    wait(ready,'client after death')
    print('PASS actual SIGKILL: both user services supervised independently')
    launcher=Path(os.environ['IDEA_CAPTURE_BIN_DIR'])/'idea-capture'
    environment=dict(os.environ);environment.update(c)
    competitor=subprocess.run([str(launcher),'--service'],env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    assert competitor.returncode!=0 and local('/v1/queue')[0]==200
    print('PASS installed competing service cannot replace the queue owner')
    if os.environ.get('IDEA_CAPTURE_CHECK_UI')=='1':
        launched=subprocess.run([str(launcher)],env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=40)
        assert launched.returncode==0
        owner=wait(lambda:int((state/'ui/process.pid').read_text()),'UI owner metadata')
        actual_env=Path('/proc')/str(owner)/'environ'
        assert ('IDEA_CAPTURE_STATE_DIR='+str(state)).encode() in actual_env.read_bytes().split(b'\0')
        before_client,before_backend=pid(names[0]),pid(names[1])
        try:
            refused=subprocess.run([sys.executable,str(manager),'install','--package',str(package)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            assert refused.returncode!=0
            assert pid(names[0])==before_client and pid(names[1])==before_backend
        finally:
            os.kill(owner,signal.SIGTERM)
        wait(lambda:not Path('/proc',str(owner)).exists(),'fixture UI exit')
        assert pid(names[0])==before_client and pid(names[1])==before_backend and local('/v1/queue')[0]==200
        print('PASS actual installed UI: bounded launcher, owner-lock replacement refusal, independent client/backend after fixture UI exit')
    def command(text):return dict(version=1,comment=text,captureId=str(uuid.uuid4()),capturedAt='2026-11-15T12:13:14+04:00')
    first=command('Prior permanent receipt from installed artifact');rid=str(uuid.uuid4());route='/v1/submissions/'+rid
    assert local(route,'PUT',first)[0]==200
    wait(lambda:local('/v1/queue')[1]==[],'initial installed delivery')
    notes=list(inbox.glob('*.md'));assert len(notes)==1; notes[0].unlink()
    # Backend unavailability plus accepted durable captures, then stopped-component reinstall.
    ctl('stop',names[1]);waiting=[]
    for i in range(3):
        cmd=command('Offline accepted capture '+str(i));waiting.append(cmd)
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',cmd)[0]==200
    assert len(local('/v1/queue')[1])==3
    invalid=fixture/'invalid-package';invalid.mkdir();(invalid/'manifest.json').write_text('[]')
    prior_pid=pid(names[0])
    failed=subprocess.run([sys.executable,str(manager),'install','--package',str(invalid)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    assert failed.returncode!=0 and pid(names[0])==prior_pid and len(local('/v1/queue')[1])==3
    print('PASS invalid package leaves active prior service and accepted captures intact')
    manage('stop')
    before={p.name:p.read_bytes() for p in state.glob('*.sqlite*')}
    receipts={p.name:p.read_bytes() for p in (state/'backend').glob('*.sqlite*')}
    manage('install','--package',str(package))
    assert before=={p.name:p.read_bytes() for p in state.glob('*.sqlite*')}
    assert receipts=={p.name:p.read_bytes() for p in (state/'backend').glob('*.sqlite*')}
    ctl('daemon-reload');ctl('start',*names);wait(ready,'reinstalled client')
    # Persisted retry deadlines survive; explicit public Retry makes this bounded.
    for row in local('/v1/queue')[1]:assert local('/v1/captures/'+row['capture']['id']+'/retry','POST')[0]==200
    wait(lambda:local('/v1/queue')[1]==[],'backlog after reinstall')
    assert len(list(inbox.glob('*.md')))==3
    assert local(route,'PUT',first)[0]==200
    wait(lambda:local('/v1/queue')[1]==[],'old receipt after reinstall')
    assert len(list(inbox.glob('*.md')))==3
    for cmd in waiting:assert sum(cmd['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
    print('PASS same-version reinstall: accepted offline captures retained/delivered once; deleted prior note not recreated')
    # Application-owned runtime must actually be mapped by each installed process.
    for name in names:
        maps=Path('/proc')/str(pid(name))/'maps'
        assert '/idea-capture/releases/' in maps.read_text() and '/lib/runtime/lib/server/libjvm.so' in maps.read_text()
    print('PASS actual installed service mappings use the application-owned JVM')
    print('EVIDENCE unit main PIDs:',*[pid(name) for name in names])
    ctl('stop',names[1])
    restored=command('Accepted before retention-preserving uninstall')
    assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',restored)[0]==200
    manage('stop')
    configuration=config.read_bytes()
    retained_package=(Path(os.environ['XDG_DATA_HOME'])/'idea-capture/current').resolve()
    manage('uninstall')
    assert config.read_bytes()==configuration and (state/'queue.sqlite').exists() and (state/'backend/backend.sqlite').exists()
    subprocess.run([sys.executable,str(retained_package/'tools/manage-linux.py'),'install','--package',str(retained_package)],check=True,stdout=subprocess.DEVNULL)
    ctl('--runtime','link',*[str(unitdir/name) for name in names]);ctl('daemon-reload');ctl('--runtime','enable','--now',*names)
    wait(ready,'restored after uninstall')
    for row in local('/v1/queue')[1]:assert local('/v1/captures/'+row['capture']['id']+'/retry','POST')[0]==200
    wait(lambda:local('/v1/queue')[1]==[],'pending capture after uninstall restore')
    assert sum(restored['captureId'] in p.read_text() for p in inbox.glob('*.md'))==1
    assert local(route,'PUT',first)[0]==200
    wait(lambda:local('/v1/queue')[1]==[],'permanent receipt after uninstall restore')
    assert len(list(inbox.glob('*.md')))==4
    print('PASS uninstall retains config/accepted data/permanent receipts; reinstall restores service immediately without loss or prior-note recreation')
finally:
    ctl('--runtime','disable','--now',*names);ctl('daemon-reload');proxy.shutdown();proxy.server_close()
