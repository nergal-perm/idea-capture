"""Shared authenticated loopback and verified HTTPS fixtures for form campaigns."""
from contextlib import contextmanager
import http.client
import http.server
import json
import socket
import ssl
import subprocess
import threading
import time
import urllib.request

def wait_for(fn, description, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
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


@contextmanager
def verified_https(t, java):
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(t/'key.pem'),'-out',str(t/'cert.pem'),'-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run([str(java.parent/'keytool'),'-importcert','-noprompt','-alias','synthetic-ca','-file',str(t/'cert.pem'),'-keystore',str(t/'trust.p12'),'-storepass','synthetic-test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
    try:
        yield proxy, port
    finally:
        proxy.shutdown(); proxy.server_close()
