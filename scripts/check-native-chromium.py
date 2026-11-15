#!/usr/bin/env python3
"""Representative packaged own-window capture/source return. Requires unlocked desktop.
Only owned synthetic windows receive keyboard input. Reads only a previously proven synthetic Copy. No clipboard writes or desktop config changes.
First inspect the evidence screenshot, then supply verified relative hit coordinates via
IDEA_CAPTURE_NATIVE_HITS with logical-relative title/Save coordinate pairs for the measured layout.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=Path(os.environ['IDEA_CAPTURE_NATIVE_EVIDENCE']); EVIDENCE.mkdir(parents=True,exist_ok=True)
if subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL).returncode==0: raise SystemExit('Unlock the desktop before native verification')
spec=importlib.util.spec_from_file_location('recovery',Path(__file__).with_name('check-local-recovery.py')); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
JAVA=Path(os.environ['JAVA_HOME'])/'bin/java'
launcher=ROOT/'desktop/build/compose/binaries/main/app/IdeaCapture/bin/IdeaCapture'
state=EVIDENCE/'client';state.mkdir(exist_ok=True)
keys=EVIDENCE/'NativeFormKeys.java';keys.write_text('''import java.awt.*; import java.awt.event.*; import javax.swing.*;
public class NativeFormKeys { public static void main(String[] a) throws Exception {
 Robot r=new Robot();r.setAutoDelay(30);
 if(a[0].equals("click")){r.mouseMove(Integer.parseInt(a[1]),Integer.parseInt(a[2]));r.mousePress(InputEvent.BUTTON1_DOWN_MASK);r.mouseRelease(InputEvent.BUTTON1_DOWN_MASK);}
 if(a[0].equals("end")){r.keyPress(KeyEvent.VK_CONTROL);r.keyPress(KeyEvent.VK_END);r.keyRelease(KeyEvent.VK_END);r.keyRelease(KeyEvent.VK_CONTROL);}
 if(a[0].equals("type"))for(char c:a[1].toCharArray()){int k=c==' '?KeyEvent.VK_SPACE:KeyEvent.getExtendedKeyCodeForChar(c);r.keyPress(k);r.keyRelease(k);}
}}''')
subprocess.run([str(JAVA.parent/'javac'),str(keys)],check=True)
service=m.Service(state); ui=None; origin=None; actions=[]
def own_window(process):
 for _ in range(200):
  windows=[w for w in json.loads(subprocess.check_output(['hyprctl','clients','-j'])) if w['pid']==process.pid]
  if windows:return windows[0]
  if process.poll() is not None:raise AssertionError('Own fixture exited')
  time.sleep(.025)
 raise AssertionError('Own fixture window did not appear')
def active():return json.loads(subprocess.check_output(['hyprctl','activewindow','-j'])).get('pid')
def screenshot(name):
 w=own_window(ui);x,y=w['at'];width,height=w['size'];subprocess.run(['grim','-g',f'{x},{y} {width}x{height}',str(EVIDENCE/(name+'.png'))],check=True)
def key(*args):
 assert subprocess.run(['pgrep','-x','hyprlock'],stdout=subprocess.DEVNULL).returncode!=0,'Desktop locked: no input'
 assert active()==ui.pid,'Own UI is not active: no input'
 subprocess.run([str(JAVA),'-cp',str(EVIDENCE),'NativeFormKeys',*map(str,args)],check=True)
def click(name,hits):
 w=own_window(ui);monitor=next(m for m in json.loads(subprocess.check_output(['hyprctl','monitors','-j'])) if m['id']==w['monitor'])
 rx,ry=hits[name];assert 0<rx<w['size'][0] and 0<ry<w['size'][1]
 x,y=w['at'];target=[round((x+rx)*monitor['scale']),round((y+ry)*monitor['scale'])]
 assert active()==ui.pid,'Only already focused own UI may receive clicks'
 key('click',*target)
 actions.append({'control':name,'ownPid':ui.pid,'activeAfter':active(),'windowAt':w['at'],'windowSize':w['size'],'scale':monitor['scale'],'relativeTarget':[rx,ry],'physicalTarget':target})
 assert active()==ui.pid
try:
 service.start()
 # An external disposable Chromium fixture must already own its exact synthetic Copy.
 expected='  Привет Ω 😀\nLine two — café\n  '.encode()
 assert subprocess.check_output(['wl-paste','--no-newline','--type','text/plain'])==expected,'Synthetic Copy mismatch; no content emitted'
 ow=json.loads(subprocess.check_output(['hyprctl','activewindow','-j']))
 assert ow['class'].lower()=='chromium'
 assert str(os.environ['IDEA_CAPTURE_CHROMIUM_PROFILE']) in Path('/proc/'+str(ow['pid'])+'/cmdline').read_bytes().decode()
 class Origin: pid=ow['pid']
 origin=Origin()
 source={'text':expected.decode(),'context':{'title':None,'url':{'value':subprocess.check_output(['wl-paste','--no-newline','--type','chromium/x-source-url']).decode(),'provenance':'received'},'application':{'value':'Chromium','provenance':'received'},'filename':None}}
 env=dict(os.environ,IDEA_CAPTURE_STATE_DIR=str(state));env.pop('IDEA_CAPTURE_BACKEND_URL',None)
 pidfile=EVIDENCE/'ui-pid'
 wrapper=EVIDENCE/'native-launcher'
 wrapper.write_text('#!/usr/bin/env python3\nimport os,sys\nfrom pathlib import Path\nPath('+repr(str(pidfile))+').write_text(str(os.getpid()))\nos.execv('+repr(str(launcher))+',['+repr(str(launcher))+']+sys.argv[1:])\n');wrapper.chmod(0o700)
 adapter=subprocess.Popen(['python3',str(ROOT/'scripts/capture-chromium.py'),'--launcher',str(wrapper)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 for _ in range(200):
  if pidfile.exists():break
  time.sleep(.05)
 assert pidfile.exists()
 class UI:
  pid=int(pidfile.read_text())
  def poll(self):
   try:os.kill(self.pid,0);return None
   except ProcessLookupError:return 0
  def wait(self,timeout):return adapter.wait(timeout=timeout)
  def terminate(self):os.kill(self.pid,15)
 ui=UI()
 w=own_window(ui)
 # Make only the owned fixture readable, without persistent desktop configuration.
 if not w.get('floating'):
  subprocess.run(['hyprctl','eval','hl.dispatch(hl.dsp.window.float({action="toggle",window="address:'+w['address']+'"}))'],check=True,stdout=subprocess.DEVNULL)
 for action in ['resize({x=640,y=720,relative=false,window="address:'+w['address']+'"})','move({x=700,y=70,relative=false,window="address:'+w['address']+'"})']:
  subprocess.run(['hyprctl','eval','hl.dispatch(hl.dsp.window.'+action+')'],check=True,stdout=subprocess.DEVNULL)
 time.sleep(.8);w=own_window(ui);screenshot('initial-form')
 (EVIDENCE/'ready.json').write_text(json.dumps({'uiPid':ui.pid,'originPid':origin.pid,'windowAt':w['at'],'windowSize':w['size']}))
 hits=os.environ.get('IDEA_CAPTURE_NATIVE_HITS')
 if not hits:
  for _ in range(2400):
   if (EVIDENCE/'verified-hits.json').exists():hits=(EVIDENCE/'verified-hits.json').read_text();break
   time.sleep(.05)
  assert hits,'Native hit coordinates were not verified'
 hits=json.loads(hits)
 keymaps=[k.get('active_keymap','') for k in json.loads(subprocess.check_output(['hyprctl','devices','-j'])).get('keyboards',[])]
 assert any('English' in k for k in keymaps),'Physical ASCII fixture requires current English keyboard layout'
 # Missing local service is a definite save failure: input remains, no false return.
 service.stop()
 click('save',hits);time.sleep(1);screenshot('failed-save')
 assert active()==ui.pid and ui.poll() is None
 service.start()
 click('title',hits);key('type','native manual title');screenshot('edited-form')
 click('save',hits)
 for _ in range(160):
  if service.queue():break
  time.sleep(.05)
 captures=service.queue();assert len(captures)==1
 expected=dict(source,context=dict(source['context'],title={'value':'native manual title','provenance':'manual'}))
 assert captures[0]['capture']['source']==expected and captures[0]['capture']['comment']=='' and captures[0]['capture']['category'] is None
 ui.wait(timeout=10)
 for _ in range(80):
  if active()==origin.pid:break
  time.sleep(.05)
 assert active()==origin.pid and json.loads(subprocess.check_output(['hyprctl','activewindow','-j']))['address']==ow['address'],'Successful capture did not return to the exact still-owned source window'
 (EVIDENCE/'saved.json').write_text(json.dumps(captures,ensure_ascii=False,indent=2))
 print('PASS A01/A04: real Chromium Copy -> production adapter -> bundled form; failed save keeps form/focus, repaired Save retains exact source/manual title, durable ack then exact browser window return')
finally:
 (EVIDENCE/'native-actions.json').write_text(json.dumps(actions,indent=2))
 if ui and ui.poll() is None:ui.terminate();ui.wait(timeout=10)
 # Browser and clipboard lifetime belong to the calling synthetic fixture.
 service.stop()
