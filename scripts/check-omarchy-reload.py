#!/usr/bin/env python3
"""Isolated production Omarchy loader regression; no owner shell calls.

same-url must fail on the affected runtime; deploy and rollback must pass.
Uses installed registry and loader functions verbatim.
"""
import os, pathlib, subprocess, json, time, shutil, sys
import tempfile
base=pathlib.Path(tempfile.mkdtemp(prefix='idea-capture-reload-'))
variant=sys.argv[1] if len(sys.argv)>1 else 'same-url'
run=base/('fixture-'+variant)
if run.exists(): shutil.rmtree(base)
run.mkdir()
for d in ['config','state','cache','runtime','plugins','old','new']: (run/d).mkdir(mode=0o700)
src=pathlib.Path('/usr/share/omarchy/shell/shell.qml').read_text()
def fun(name):
 start=src.index('  function '+name+'('); end=src.index('\n  }', start)+4
 return src[start:end]
shutil.copy('/usr/share/omarchy/shell/services/PluginRegistry.qml',run/'PluginRegistry.qml')
(run/'Commons').symlink_to('/usr/share/omarchy/shell/Commons')
functions=['registerPanelLoader','unregisterPanelLoader','unloadPanels','deliverIfLoaded','invokeIfLoaded','callIfLoaded','syncPanelEntries','computePanelEntries','reloadPlugins','finishPluginReload']
# Verbatim production ListModel, connections and Instantiator block.
start=src.index('  ListModel { id: panelEntryModel }')
block=src[start:src.index('\n  // ---------------------------------------------------------- plugin loader',start)]
# Functions in the block are retained there.
functions=[x for x in functions if x not in ['syncPanelEntries','computePanelEntries']]
q='''import QtQuick
import QtQml.Models
import Quickshell
import Quickshell.Io
Item {
 id: shell
 property bool pluginReloading: false
 property bool pluginReloadPending: false
 property var panelLoaders: ({})
 property var pendingPayloads: ({})
 property var openPanelIds: ({})
 property var pluginRegistry: registry
 PluginRegistry {
 id: registry
 pluginsDir: Qt.resolvedUrl("plugins").toString().replace("file://", "")
 shellConfigProvider: function() { return {plugins:[{id:"eugene.daily-capture"}]} }
 }
 function pluginShellFor(m) { return {hide:function(id){return true}} }
 function publicPluginManifest(m) { return m }
 function hide(id) { invokeIfLoaded(id, "close", null); return true }
 function unloadPluginServices() {}
 function unloadPluginWidgets() {}
 function _syncServices() {}
 function syncPluginWidgets() {}
'''+ '\n'.join(fun(x) for x in functions)+'\n'+block+'''
 Connections {
 target: registry
 function onScanFinished() {
 shell.pluginReloading = false
 shell.syncPanelEntries()
 }
 }
 IpcHandler {
 target: "fixture"
 function reload(): void { shell.reloadPlugins() }
 function info(): string {
 var m = registry.installedPlugins["eugene.daily-capture"]
 return JSON.stringify({revision:registry.registryRevision,version:m?m.version:"",url:m?registry.entryPointUrl(m,"overlay"):"",cacheAPI:typeof Qt.clearComponentCache,rows:panelEntryModel.count,reloading:shell.pluginReloading,loaders:Object.keys(shell.panelLoaders),direct:shell.callIfLoaded("eugene.daily-capture","readStatus",null)})
 }
 }
}
'''
(run/'shell.qml').write_text(q)
for folder,mode,version in [('old','inbox','1.0.0'),('new','backend','2.0.0')]:
 manifest=dict(schemaVersion=1,id='eugene.daily-capture',name='Fixture',version=version,kinds=['overlay'],keepLoaded=True,entryPoints={'overlay':'Capture.qml'})
 (run/folder/'manifest.json').write_text(json.dumps(manifest))
 (run/folder/'Capture.qml').write_text('''import QtQuick
import Quickshell.Io
Item {
 id: plugin
 property string nonce: Math.random().toString()
 function readStatus() { return JSON.stringify({writeMode:"MODE",nonce:nonce}) }
 IpcHandler {
 target: "eugene.daily-capture"
 function status(): string { return plugin.readStatus() }
 }
}
'''.replace('MODE',mode))
if variant=='new-filename':
 shutil.copy(run/'new/Capture.qml',run/'new/Capture-v2.qml')
 m=json.loads((run/'new/manifest.json').read_text());m['entryPoints']['overlay']='Capture-v2.qml';(run/'new/manifest.json').write_text(json.dumps(m))
if '--candidate' in sys.argv or variant in ['deploy', 'rollback']:
 candidate=pathlib.Path(__file__).resolve().parents[1]/'apps/omarchy'
 for filename in ['manifest.json','Capture.qml']: shutil.copy(candidate/filename,run/'new'/filename)
link=run/'plugins/eugene.daily-capture'; link.symlink_to(run/'old')
env=os.environ.copy()
env.update(QT_QPA_PLATFORM='offscreen',QT_QPA_PLATFORMTHEME='',QT_QUICK_CONTROLS_STYLE='Basic',XDG_CONFIG_HOME=str(run/'config'),XDG_STATE_HOME=str(run/'state'),XDG_CACHE_HOME=str(run/'cache'),XDG_RUNTIME_DIR=str(run/'runtime'),DBUS_SESSION_BUS_ADDRESS='unix:path='+str(run/'runtime/no-owner-bus'))
logpath=base/('run-'+variant+('-candidate' if '--candidate' in sys.argv else '')+'.log')
log=open(logpath,'w')
p=subprocess.Popen(['qs','-p',str(run/'shell.qml'),'--no-color'],env=env,stdout=log,stderr=log)
def call(target,method):
 r=subprocess.run(['qs','ipc','--pid',str(p.pid),'call',target,method],env=env,text=True,capture_output=True)
 return r.stdout.strip() if r.returncode==0 and 'Target not found' not in r.stdout else ''
def until(f):
 for _ in range(150):
  v=f()
  if v:return v
  if p.poll() is not None: raise RuntimeError(logpath.read_text())
  time.sleep(.02)
 raise RuntimeError('timeout '+logpath.read_text())
try:
 print('initial',until(lambda:call('eugene.daily-capture','status')),flush=True)
 print('initial-info',call('fixture','info'),flush=True)
 initial_revision=json.loads(call('fixture','info'))['revision']
 if variant in ['deploy', 'rollback']:
  import hashlib
  package=run/'package'
  shutil.copytree(run/'new',package/'sources/omarchy-plugin')
  for name in ['app/bin/IdeaCapture','app/lib/runtime/lib/server/libjvm.so']:
   target=package/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('isolated test fixture')
  (package/'manifest.json').write_text(json.dumps([dict(path=str(f.relative_to(package)),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),executable=False) for f in sorted(package.rglob('*')) if f.is_file()],indent=2)+'\n')
  (run/'bin').mkdir()
  bridge=run/'bin/omarchy-shell'
  bridge.write_text('#!'+sys.executable+'\nimport os,subprocess,sys\na=sys.argv[1:]\nif a == ["shell","rescanPlugins"]: a=["fixture","reload"]\n'+('if a == ["eugene.daily-capture","status"]: print(\'{"writeMode":"inbox"}\');sys.exit(0)\n' if variant=='rollback' else '')+'sys.exit(subprocess.run(["qs","ipc","--pid",'+repr(str(p.pid))+',"call",*a]).returncode)\n')
  bridge.chmod(0o755)
  deploy_env=dict(env,PATH=str(run/'bin')+os.pathsep+env['PATH'])
  manager=pathlib.Path(__file__).resolve().parent/'manage-linux.py'
  result=subprocess.run([sys.executable,str(manager),'omarchy-cutover','--package',str(package),'--plugins-dir',str(run/'plugins'),'--previous-entry','eugene.daily-capture','--timeout','.5'],env=deploy_env,capture_output=True,text=True,timeout=10)
  print('deployment',result.returncode,result.stdout,result.stderr,flush=True)
  if variant=='rollback':
   assert result.returncode != 0 and 'readiness' in result.stderr
   assert (link/'Capture.qml').read_bytes()==(run/'old/Capture.qml').read_bytes()
   assert len(list((run/'plugins').iterdir()))==1
   until(lambda:'inbox' in call('eugene.daily-capture','status'))
   print('PASS: failed readiness restores frozen legacy source and public IPC',flush=True)
   sys.exit(0)
  assert result.returncode==0
 else:
  link.unlink()
  if variant=='new-directory': link=run/'plugins/idea-capture-generation-2'
  link.symlink_to(run/'new')
 if variant not in ['deploy', 'rollback']: call('fixture','reload')
 until(lambda: (lambda i:i.get('revision',0)>initial_revision and not i.get('reloading',True))(json.loads(call('fixture','info') or '{}')))
 after=until(lambda:call('eugene.daily-capture','status'))
 print('after-info',call('fixture','info'),flush=True)
 print('after',after,flush=True)
 print('PASS' if 'backend' in after else 'FAIL: fresh registry but old IPC implementation',flush=True)
 sys.exit(0 if 'backend' in after else 1)
finally:
 p.terminate()
 try:p.wait(timeout=3)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 log.close()
 shutil.rmtree(base)
