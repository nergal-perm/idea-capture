#!/usr/bin/env python3
"""Installed executable: hostname-verification and denied-write recovery at public APIs.

All stores, TLS certificates, notes and temporary user units are synthetic.
No production service/configuration is stopped or replaced; no UI is opened.
"""
import datetime
import http.client
import http.server
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

app=Path(sys.argv[1]).resolve(strict=True)
keytool=Path(os.environ['JAVA_HOME'])/'bin/keytool'
unit='idea-capture-recovery-'+str(uuid.uuid4())
def run(*argv):subprocess.run(argv,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(fn,label,seconds=35):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            value=fn()
            if value:return value
        except (OSError,ValueError):pass
        time.sleep(.1)
    raise AssertionError(label)
def request(url,method='GET',body=None,token=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    try:
        with urllib.request.urlopen(urllib.request.Request(url,None if body is None else json.dumps(body).encode(),headers,method=method),timeout=3) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
with tempfile.TemporaryDirectory(prefix='idea-capture-installed-recovery-') as temporary:
    t=Path(temporary);vault=t/'vault';inbox=vault/'Inbox';inbox.mkdir(parents=True);state=t/'backend';state.mkdir();(state/'tmp').mkdir();client=t/'client'
    run('openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(t/'ca.key'),'-out',str(t/'ca.pem'),'-days','1','-subj','/CN=Synthetic capture CA')
    for name,host in [('valid','localhost'),('wrong','wrong.invalid')]:
        run('openssl','req','-newkey','rsa:2048','-nodes','-keyout',str(t/(name+'.key')),'-out',str(t/(name+'.csr')),'-subj','/CN='+host)
        (t/(name+'.ext')).write_text('subjectAltName=DNS:'+host+'\nextendedKeyUsage=serverAuth\n')
        run('openssl','x509','-req','-in',str(t/(name+'.csr')),'-CA',str(t/'ca.pem'),'-CAkey',str(t/'ca.key'),'-CAcreateserial','-out',str(t/(name+'.pem')),'-days','1','-extfile',str(t/(name+'.ext')))
    run(str(keytool),'-importcert','-noprompt','-alias','synthetic-ca','-file',str(t/'ca.pem'),'-keystore',str(t/'trust.p12'),'-storepass','synthetic-test')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    def backend(writable):
        args=['systemd-run','--user','--quiet','--collect','--unit='+unit,'-p','ProtectSystem=strict','-p','ProtectHome=read-only','-p','ReadOnlyPaths=/run/user','-p','NoNewPrivileges=yes','-p','ReadWritePaths='+str(state)+(' '+str(inbox) if writable else '')]
        for k,v in dict(IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(state),IDEA_CAPTURE_BACKEND_PORT=str(port),JAVA_TOOL_OPTIONS='-Djava.io.tmpdir='+str(state/'tmp')).items():args.append('--setenv='+k+'='+v)
        run(*args,str(app),'--backend')
        wait(lambda:request('http://127.0.0.1:'+str(port)+'/v1/captures/'+str(uuid.uuid4()))[0]==404,'backend readiness')
    def stop_backend():
        subprocess.run(['systemctl','--user','stop',unit],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        wait(lambda:subprocess.run(['systemctl','--user','is-active','--quiet',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0,'backend stop')
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self):self.forward()
        def do_PUT(self):self.forward()
        def forward(self):
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
            try:
                conn.request(self.command,self.path,self.rfile.read(int(self.headers.get('Content-Length','0'))),{'Content-Type':'application/json'})
                r=conn.getresponse();data=r.read();self.send_response(r.status);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
            except OSError:
                try:self.send_error(503)
                except OSError:pass
            finally:conn.close()
        def log_message(self,*args):pass
    proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy);context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(t/'wrong.pem',t/'wrong.key');proxy.socket=context.wrap_socket(proxy.socket,server_side=True)
    threading.Thread(target=proxy.serve_forever,daemon=True).start();endpoint='https://localhost:'+str(proxy.server_port)
    process=None
    try:
        backend(False)
        env=dict(os.environ,IDEA_CAPTURE_STATE_DIR=str(client),IDEA_CAPTURE_BACKEND_URL=endpoint,JAVA_TOOL_OPTIONS='-Djavax.net.ssl.trustStore='+str(t/'trust.p12')+' -Djavax.net.ssl.trustStorePassword=synthetic-test')
        process=subprocess.Popen([str(app),'--service'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def local(route,method='GET',body=None):
            d=json.loads((client/'service.json').read_text());return request('http://127.0.0.1:'+str(d['port'])+route,method,body,d['token'])
        wait(lambda:local('/v1/queue')[0]==200,'client readiness')
        now=datetime.datetime.now().astimezone();cid=str(uuid.uuid4());cmd=dict(version=1,captureId=cid,comment='Synthetic certificate and denied-write recovery\nТочный Unicode.',capturedAt=now.isoformat(timespec='seconds'))
        assert local('/v1/submissions/'+str(uuid.uuid4()),'PUT',cmd)[0]==200
        row=wait(lambda:(lambda rows:next((r for r in rows if r['capture']['id']==cid and r.get('reason') and r.get('attempts',0)>0),None))(local('/v1/queue')[1]),'certificate error retained with reason')
        assert not list(inbox.glob('*.md')) and request('http://127.0.0.1:'+str(port)+'/v1/captures/'+cid)[0]==404
        print('PASS trusted-chain wrong-host certificate rejected by installed JVM; accepted local capture retained with reason, no backend intake/note')
        context.load_cert_chain(t/'valid.pem',t/'valid.key')
        assert local('/v1/captures/'+cid+'/retry','POST')[0]==200
        def write_failure():
            code,status=request('http://127.0.0.1:'+str(port)+'/v1/captures/'+cid)
            return status if code==200 and status['state']=='accepted' and 'write' in (status.get('reason') or '').lower() else None
        wait(write_failure,'denied publication must explain write failure')
        assert not list(inbox.glob('*.md'))
        assert local('/v1/captures/'+cid+'/retry','POST')[0]==200
        wait(lambda:any(r['capture']['id']==cid and 'write' in (r.get('reason') or '').lower() for r in local('/v1/queue')[1]),'client reports denied backend write')
        print('PASS denied Inbox mount: permanent accepted backend status and local queue retained; actionable write error; no note')
        stop_backend();backend(True)
        assert local('/v1/captures/'+cid+'/retry','POST')[0]==200
        receipt=wait(lambda:(lambda r:r[1] if r[0]==200 and r[1]['state']=='delivered' else None)(request('http://127.0.0.1:'+str(port)+'/v1/captures/'+cid)),'publication after repair')
        wait(lambda:local('/v1/queue')[1]==[],'confirmed silent cleanup after repair')
        notes=list(inbox.glob('*.md'));assert len(notes)==1 and cmd['comment'] in notes[0].read_text() and cid in notes[0].read_text()
        print('PASS same endpoint after certificate/write repair: exact one note, permanent delivered receipt, silent local cleanup')
    finally:
        if process is not None:
            process.terminate();process.wait(timeout=10)
        stop_backend();proxy.shutdown();proxy.server_close()
