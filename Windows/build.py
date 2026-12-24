"""Run from the Windows source folder with NSIS 3 installed."""
import hashlib,os,shutil,subprocess,urllib.request,sys
from pathlib import Path
stage=Path('build')
if stage.exists():sys.exit('Use a clean source folder without build/')
app=stage/'app'
app.mkdir(parents=True)
sb=stage/'Sandboxie.exe'
if len(sys.argv)>1:shutil.copyfile(sys.argv[1],sb)
else:urllib.request.urlretrieve('https://github.com/sandboxie-plus/Sandboxie/releases/download/v1.19.2/Sandboxie-Plus-x64-v1.19.2.exe',sb)
if hashlib.sha256(sb.read_bytes()).hexdigest()!='5ae95088171a4b57fc0263add36a576e3218abc2ab2e93197d82b84f2892773d':sys.exit('Sandboxie hash mismatch')
# The console helper needs only kernel32. Cross-build with clang and MinGW.
agent=stage/'forwarder.exe'
obj=stage/'forwarder.obj'
if os.name!='nt' and os.environ.get('MINGW_CC'):
    subprocess.run([os.environ['MINGW_CC'],'-O2','-ffreestanding','-fno-stack-protector','-nostdlib','-Wl,--entry,start','-Wl,--subsystem,console','-o',agent,'agent.c','-lkernel32'],check=True)
else:
    if os.name=='nt':
        subprocess.run(['cl','/nologo','/c','/GS-','/O2','/Fo'+str(obj),'agent.c'],check=True)
        linker='link'
        kernel='kernel32.lib'
    else:
        sdk=Path(os.environ.get('MINGW_ROOT','/usr/x86_64-w64-mingw32'))
        subprocess.run(['clang','--target=x86_64-w64-windows-gnu','--sysroot='+str(sdk),
                        '-O2','-ffreestanding','-fno-stack-protector','-c','agent.c','-o',obj],check=True)
        linker='lld-link'
        kernel=sdk/'lib/libkernel32.a'
    subprocess.run([linker,'/entry:start','/subsystem:console','/nodefaultlib','/out:'+str(agent),obj,kernel],check=True)
(app/'agent-bin').mkdir()
for cmd in ('agy','codex','claude'):
    shutil.copyfile(agent,app/'agent-bin'/(cmd+'.exe'))
for name in 'engine_control.py agent_route.py profile_catalog.py codex_accounts.py platform_discovery.py t3_host.py route_guard.py updater.py actions.py shortcut.py bubble.py checkfiles.py connection.py guard.py guest.py gui.py installation.py job.py diagnostics.py localize.py monitor.py probe.py sandbox.py service.py settings.py setup.py check.svg chevron-down.svg icon.svg LICENSE-Xray LICENSE-antigravity-ru ru-2.36.0.zip xray.exe README.txt Remove-Service.cmd'.split():
    shutil.copyfile(name,app/name)
shutil.copyfile('../Linux/BubbleZip/app/subscriptions.py',app/'subscriptions.py')
shutil.copyfile('../Linux/BubbleZip/app/discovery.py',app/'discovery.py')
(app/'icons').mkdir()
for name in ('bubblezip','t3','herdr','chatgpt','claude','antigravity'):
    shutil.copyfile(Path('icons')/(name+'.ico'),app/'icons'/(name+'.ico'))
shutil.copytree('runtime',app/'runtime',ignore=shutil.ignore_patterns('__pycache__','*.pyc','.lock'))
files=sorted(p for p in app.rglob('*') if p.is_file())
(app/'files.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(app).as_posix()+'\n' for p in files),encoding='utf8')
subprocess.run(['makensis','-V2','installer.nsi'],check=True)
