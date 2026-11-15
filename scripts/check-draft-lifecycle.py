#!/usr/bin/env python3
"""Production Compose semantics -> real loopback/SQLite -> verified HTTPS -> Inbox.
No native keyboard input. All data, certificates and state are synthetic/temporary.
Build :desktop:formHarnessClasspath :client-service:installDist :backend:installDist first.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
JAVA = Path(os.environ['JAVA_HOME']) / 'bin/java'

from form_fixture import wait_for, get_queue, stop, verified_https

with tempfile.TemporaryDirectory(prefix='idea-capture-form-') as tmp:
    t=Path(tmp); client=t/'client'; vault=t/'vault'; vault.mkdir(); inbox=vault/'Inbox'; inbox.mkdir(); backend=t/'backend'
    with verified_https(t, JAVA) as (proxy, port):
        env=dict(os.environ,TEST_FORM_CAMPAIGN="1",IDEA_CAPTURE_STATE_DIR=str(client),IDEA_CAPTURE_BACKEND_URL=f'https://localhost:{proxy.server_port}',TZ='Pacific/Pago_Pago',JAVA_TOOL_OPTIONS=f'-Djavax.net.ssl.trustStore={t}/trust.p12 -Djavax.net.ssl.trustStorePassword=synthetic-test')
        cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        bp=None
        try:
            wait_for(lambda:(client/'service.json').exists() and get_queue(client)==[], 'local discovery')
            before = get_queue(client)
            result=subprocess.run([str(JAVA),'-Djava.io.tmpdir='+tmp,'-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt','dismissedDraftResumesAndIncomingSourceNeedsExplicitReplacement'],env=env,capture_output=True,text=True,timeout=40)
            assert result.returncode==0, result.stdout+result.stderr
            captures = get_queue(client)
            assert len(captures)==1
            capture=captures[0]['capture']
            assert capture['source']['text']=='Incoming second source' and capture['comment']=='' and capture['category'] is None
            stop(cp)
            cp=subprocess.Popen([str(ROOT/'client-service/build/install/client-service/bin/client-service')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait_for(lambda:len(get_queue(client))==1,'saved capture survives UI and service restart')
            benv=dict(os.environ,IDEA_CAPTURE_VAULT=str(vault),IDEA_CAPTURE_INBOX=str(inbox),IDEA_CAPTURE_BACKEND_STATE_DIR=str(backend),IDEA_CAPTURE_BACKEND_PORT=str(port),TZ='Pacific/Kiritimati')
            bp=subprocess.Popen([str(ROOT/'backend/build/install/backend/bin/backend')],env=benv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait_for(lambda:get_queue(client)==[],'headless delivery silently clears saved capture')
            notes=list(inbox.glob('*.md'))
            assert len(notes)==1 and 'Incoming second source' in notes[0].read_text() and 'Retained thought' not in notes[0].read_text()
            print('PASS actual Compose draft dismiss/resume/warned replacement -> public durable queue -> verified HTTPS -> one Inbox note',flush=True)
        finally:
            stop(cp)
            if bp is not None: stop(bp)
