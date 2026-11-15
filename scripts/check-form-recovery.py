#!/usr/bin/env python3
"""Actual rich Compose form across real readonly SQLite and postcommit service death."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('check-local-recovery.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
JAVA=Path(os.environ['JAVA_HOME'])/'bin/java'
def wait_for(path, process):
    for _ in range(400):
        if path.exists():return
        if process.poll() is not None: raise AssertionError(process.communicate()[0])
        time.sleep(.05)
    raise AssertionError('Form observation timed out: '+path.name)
def form(state,control,method):
    env=dict(os.environ,TEST_FORM_CAMPAIGN="1",IDEA_CAPTURE_STATE_DIR=str(state),TEST_FORM_CONTROL=str(control));env.pop('IDEA_CAPTURE_BACKEND_URL',None)
    return subprocess.Popen([str(JAVA),'-Djava.io.tmpdir=/tmp','-Djava.awt.headless=true','-cp',(ROOT/'desktop/build/form-classpath.txt').read_text(),'org.ideacapture.desktop.FormHarnessKt',method],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
def finish(process):
    output=process.communicate(timeout=30)[0]
    if process.returncode != 0: print("PUBLIC QUEUE AT FAILURE:", service.queue(), flush=True)
    assert process.returncode==0,output
with tempfile.TemporaryDirectory(prefix='idea-capture-form-recovery-') as tmp:
    t=Path(tmp);service=m.Service(t);ui=None
    try:
        service.start();service.stop();(t/'queue.sqlite').chmod(0o400);service.start()
        control=t/'readonly';control.mkdir()
        ui=form(t,control,'knownLocalFailurePreservesEditableSourceContextCommentAndCategory')
        wait_for(control/'editable-observed',ui);assert service.queue()==[]
        service.stop()
        # A readonly open can create readonly sidecars. Repair every existing owned
        # queue file after stopping the owner; retain all SQLite data/WAL bytes.
        for name in ['queue.sqlite','queue.sqlite-wal','queue.sqlite-shm']:
            path=t/name
            if path.exists():path.chmod(0o600)
        service.start();(control/'repaired').touch();finish(ui)
        saved=service.queue();assert len(saved)==1
        capture=saved[0]['capture']
        assert capture['comment']=='  Edited author comment\n  ' and capture['category']=='event'
        assert capture['source']=={'text':'  Edited source Ω\n  ','context':{'title':{'value':'Manual edited title','provenance':'manual'},'url':{'value':'https://example.invalid/edited','provenance':'manual'},'application':{'value':'Manual application','provenance':'manual'},'filename':{'value':'Manual filename.pdf','provenance':'manual'}}}
        print('PASS A04: actual readonly SQLite failure preserves editable source/comment/all context/category; repaired save keeps all author corrections',flush=True)
        service.stop();service.start('aftercommit')
        control=t/'ambiguous';control.mkdir()
        ui=form(t,control,'ambiguousSaveRetainsTheEntireImmutableCapture')
        wait_for(control/'ready-to-save',ui)
        service.checkpoint();before=service.queue();assert len(before)==2
        wait_for(control/'dismissed-while-saving',ui)
        service.stop(kill=True);wait_for(control/'immutable-observed',ui)
        service.start();(control/'repaired').touch();finish(ui)
        assert service.queue()==before
        capture=before[-1]['capture']
        assert capture['comment']=='  Immutable author comment\n  ' and capture['category']=='fact'
        assert capture['source']=={'text':'  Immutable received source Ω\n  ','context':{'title':{'value':'Received title','provenance':'received'},'url':{'value':'https://example.invalid/immutable','provenance':'received'},'application':{'value':'Received application','provenance':'received'},'filename':{'value':'Original file.pdf','provenance':'received'}}}
        print('PASS A04/A05/A06: actual lost postcommit response locks entire rich form; service restart and Retry recover exactly the same immutable capture/identity/time/category',flush=True)
        service.stop(); label_state=t/'label'; label_state.mkdir(); service=m.Service(label_state); service.start()
        ui=form(label_state,control,'queueHasAnIdentifyingSourceLabelWhenReceivedTitleIsBlank');finish(ui)
        saved=service.queue();assert len(saved)==1 and saved[0]['capture']['source']['text']=='  Queue source with missing title\n  '
        assert saved[0]['capture']['source']['context']['title']=={'value':' ','provenance':'received'}
        print('PASS A01/A04: actual saved queue has an identifying source label when received title is blank, without rewriting captured context',flush=True)
    finally:
        if ui and ui.poll() is None:ui.terminate();ui.wait(timeout=10)
        service.stop()
