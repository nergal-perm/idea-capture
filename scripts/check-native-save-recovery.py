#!/usr/bin/env python3
"""Own-window Omarchy native failure/recovery test. Requires an unlocked session.
Uses real Compose, Java Robot physical ASCII keys, real services/SQLite/HTTP.
Does not touch clipboard/configuration or any other window. Leave keyboard idle.
Build :desktop:createDistributable :client-service:faultHarnessClasspath first.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

spec = importlib.util.spec_from_file_location('recovery', Path(__file__).with_name('check-local-recovery.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
if subprocess.run(['pgrep', '-x', 'hyprlock'], stdout=subprocess.DEVNULL).returncode == 0:
    raise SystemExit('Unlock the desktop before running this native test')
launcher = m.root / 'desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture'
java = Path(os.environ['JAVA_HOME']) / 'bin/java'

local_env = dict(os.environ)
local_env.pop('IDEA_CAPTURE_BACKEND_URL', None)
with tempfile.TemporaryDirectory(prefix='idea-capture-native-recovery-') as tmp:
    state = Path(tmp); service = m.Service(state); ui = None
    keys = state / 'NativeKeys.java'
    keys.write_text('''import java.awt.*; import java.awt.event.*;
public class NativeKeys { public static void main(String[] a) throws Exception {
 Robot r=new Robot(); r.setAutoDelay(25);
 if(a[0].equals("click")){r.mouseMove(Integer.parseInt(a[1]),Integer.parseInt(a[2]));r.mousePress(InputEvent.BUTTON1_DOWN_MASK);r.mouseRelease(InputEvent.BUTTON1_DOWN_MASK);}
 if(a[0].equals("all")){r.keyPress(KeyEvent.VK_CONTROL);r.keyPress(KeyEvent.VK_A);r.keyRelease(KeyEvent.VK_A);r.keyRelease(KeyEvent.VK_CONTROL);}
 if(a[0].equals("type"))for(char c:a[1].toCharArray()){int k=c==' '?KeyEvent.VK_SPACE:KeyEvent.getExtendedKeyCodeForChar(c);r.keyPress(k);r.keyRelease(k);}
}}''')
    subprocess.run([str(java.parent/'javac'), str(keys)], check=True)
    def key(*args): subprocess.run([str(java), '-cp', str(state), 'NativeKeys', *map(str,args)], check=True)
    def window():
        for _ in range(200):
            own = [w for w in json.loads(subprocess.check_output(['hyprctl','clients','-j'])) if w['pid'] == ui.pid]
            if own: return own[0]
            time.sleep(.025)
        raise AssertionError('Own Compose window did not appear')
    actions = []
    def click(part):
        w = window()
        monitor = next(v for v in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if v['id']==w['monitor'])
        scale = monitor['scale']; x,y=w['at']; width,height=w['size']
        # These controls have fixed top/bottom padding in the production form.
        if part == 'input': x+=90; y+=110
        else: x+=48; y+=height-61
        before = json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')
        target = [round(x*scale), round(y*scale)]
        key('click', *target)
        after = json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')
        actions.append({'control': part, 'ownPid':ui.pid, 'activeBefore':before, 'activeAfter':after,
                        'windowAt':w['at'], 'windowSize':w['size'], 'scale':scale, 'physicalTarget':target})
        assert after == ui.pid, 'Native click did not focus the own window; no keys will be sent'

    def replace(text): click('input'); key('all'); key('type',text)
    def save():
        # Repeated native Save actions must never produce a second capture.
        click('save'); time.sleep(.15); click('save'); time.sleep(.65)
    def screenshot(name):
        w=window();x,y=w['at'];width,height=w['size']
        subprocess.run(['grim','-g',f'{x},{y} {width}x{height}', str(state/(name+'.png'))], check=True)
    try:
        service.start(); service.stop(); (state/'queue.sqlite').chmod(0o400); service.start()
        ui = subprocess.Popen([str(launcher),'--capture'], env=dict(local_env,IDEA_CAPTURE_STATE_DIR=tmp),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window(); replace('permission original'); save(); screenshot('permission-failed')
        replace('permission edited'); screenshot('permission-edited')
        service.stop(); (state/'queue.sqlite').chmod(0o600); service.start(); save();
        assert len(service.queue())==1, 'Repaired native retry did not reach durable intake'
        ui.wait(timeout=8)
        assert len(service.queue())==1 and service.queue()[0]['capture']['comment']=='permission edited'
        print('PASS A04: native actual readonly SQLite failure retains editable input; repaired Save preserves exact author edit')
        if os.environ.get('IDEA_CAPTURE_NATIVE_ONLY_PERMISSION') == '1': sys.exit(0)
        service.stop(); (state/'service.json').unlink()
        ui = subprocess.Popen([str(launcher),'--capture'], env=dict(local_env,IDEA_CAPTURE_STATE_DIR=tmp),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window(); replace('discovery retained'); save(); screenshot('missing-discovery')
        # Editing after a definite no-PUT discovery failure must work.
        replace('access retained')
        service.start('aftercommit'); good = (state/'service.json').read_text()
        discovery = json.loads(good); discovery['token']='wrong-token'
        (state/'service.json').write_text(json.dumps(discovery))
        save(); screenshot('denied-access')
        # Editing after a definite no-PUT access failure must also work.
        replace('ambiguous original'); (state/'service.json').write_text(good)
        click('save'); service.checkpoint()
        original = service.queue()
        assert len(original)==2 and original[-1]['capture']['comment']=='ambiguous original',original
        service.stop(kill=True); time.sleep(.7); screenshot('ambiguous-response')
        # Disabled input cannot mutate the identity/body after the lost response.
        replace('must not replace')
        (state/'service.json').unlink(); save(); screenshot('recovery-discovery-failed')
        service.start('afteraccount'); save(); service.checkpoint()
        # ACK is housekeeping: even a blocked/lost response must not delay success
        # or revive the draft. Kill the actual ACK handler after UI accounting.
        for _ in range(80):
            visible = [w for w in json.loads(subprocess.check_output(['hyprctl','clients','-j'])) if w['pid']==ui.pid]
            if not visible: break
            time.sleep(.05)
        assert not visible, 'Accepted form stayed open waiting for housekeeping ACK'
        service.stop(kill=True); ui.wait(timeout=5); service.start()
        assert service.queue()==original
        print('PASS A04/A06: native discovery/access failures editable; actual postcommit death keeps immutable command through recovery outage; Retry recovers exactly one capture; lost accounting ACK never revives draft')
        # Actual UI exit/reopen does not change service ownership or identity.
        ui = subprocess.Popen([str(launcher)], env=dict(local_env,IDEA_CAPTURE_STATE_DIR=tmp),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window(); time.sleep(.5); screenshot('reopened-queue')
        assert service.queue()==original and service.process.poll() is None
        print('PASS A09: reopened real queue and independently alive service retain original ID/time')
        evidence=os.environ.get('IDEA_CAPTURE_NATIVE_EVIDENCE')
        if evidence:
            import shutil
            target=Path(evidence);target.mkdir(parents=True,exist_ok=True)
            for p in state.glob('*.png'): shutil.copyfile(p,target/p.name)
            (target/'saved.json').write_text(json.dumps(original,ensure_ascii=False,indent=2))
    finally:
        evidence=os.environ.get('IDEA_CAPTURE_NATIVE_EVIDENCE')
        if evidence:
            import shutil
            target=Path(evidence); target.mkdir(parents=True,exist_ok=True)
            if ui is not None and ui.poll() is None:
                try: screenshot('final-state')
                except Exception: pass
            for p in state.glob('*.png'): shutil.copyfile(p,target/p.name)
            (target/'native-actions.json').write_text(json.dumps(actions,indent=2))
        if ui is not None and ui.poll() is None: ui.terminate();ui.wait(timeout=10)
        service.stop()
