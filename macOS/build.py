"""Generate the macOS payload from the common BubbleZip Python modules."""
import base64,hashlib,io,sys,urllib.request,zipfile
from pathlib import Path
src=Path(__file__).resolve().parent
common=src.parent/'Windows'
out=src.parent/'BubbleZip-Setup-macOS.command'
def module(name,changes):
    text=(common/name).read_text()
    for before,after in changes:
        if before not in text:raise RuntimeError(before)
        text=text.replace(before,after)
    compile(text,name,'exec')
    z.writestr(name,text)

reuse=None
if len(sys.argv)>1 and sys.argv[1]=='--reuse-from-installer':
    if len(sys.argv)!=3:raise SystemExit('Usage: build.py --reuse-from-installer PREVIOUS.command')
    previous=Path(sys.argv[2]).read_bytes()
    if hashlib.sha256(previous).hexdigest()!='834c9934339451bc31969897c6bc7ac50c769a376857565440fb5799d38540c0':
        raise RuntimeError('Previous installer does not match the supplied v1.6 archive.')
    reuse=zipfile.ZipFile(io.BytesIO(base64.b64decode(previous.split(b'\n__BUBBLE_FILES__\n',1)[1])))
    if reuse.testzip():raise RuntimeError('Previous payload CRC failed.')
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
    for name in ['agent_route.py','route_guard.py','icon.svg','check.svg','chevron-down.svg','ru-2.36.0.zip','LICENSE-antigravity-ru','LICENSE-Xray']:
        z.write(common/name,name)
    for name in ['localize.py','install.py','actions.py','shortcut.py','installation.py']:
        compile((src/name).read_text(),name,'exec')
        z.write(src/name,name)
    z.write(src.parent/'Linux/BubbleZip/app/subscriptions.py','subscriptions.py')
    z.write(src.parent/'Linux/BubbleZip/app/discovery.py','discovery.py')
    module('gui.py',[('в меню «Пуск»','в ~/Applications/BubbleZip'),("path.lower().endswith('.exe')","os.access(path,os.X_OK)"),('os.path.isfile(path)','os.path.exists(path)'),('в Sandboxie','в sandbox-exec'),('Заменяет файлы клиента и отключает его автоматическую проверку обновлений.','Создаёт отдельную локально подписанную копию. Автообновление в ней отключено.'),('BubbleZipPanel','BubbleZipPanelMac')])
    module('settings.py',[("Path(os.environ.get('PROGRAMDATA',HOME))","HOME/'Library/Application Support'")])
    module('connection.py',[("with_name('xray.exe')","with_name('xray')")])
    module('bubble.py',[('allow_reuse_address=False','allow_reuse_address=True'),("python=ROOT/'runtime/python.exe'","python=Path(sys.executable)"),("    from job import contain\n    job=contain()","    import signal\n    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))")])
    service=(common/'service.py').read_text().split('def scm():')[0]
    service=service.replace('from ctypes import wintypes as W','import signal').replace("str(ROOT/'runtime/python.exe')","sys.executable").replace('Windows','macOS').replace('Bubble SCM','Bubble LaunchAgent')
    z.writestr('service.py',service+"""
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    supervise()
""")
    updater=(common/'updater.py').read_text()
    updater=updater[:updater.index('def busy()')]+"""def busy():
    names={'antigravity','claude','chatgpt','claude-code','herdr','herdr-app','zcode','herdr-core','zcode-cli'}
    for cfg in (BASE/'profiles').glob('*/settings.json'):
        data=json.loads(cfg.read_text())
        for key in ('client','desktop_client'):
            if data.get(key):names.add(Path(data[key]).stem.lower())
    listing=subprocess.check_output(['/bin/ps','-ax','-o','comm='],text=True,timeout=10)
    return not listing.strip() or any(Path(x.strip()).name.lower() in names for x in listing.splitlines())

"""+updater[updater.index('def version('):]
    updater=updater.replace("'Linux-x86_64'","'macOS-universal'").replace("'BubbleZip-Setup-Linux'","'BubbleZip-Setup-macOS.command'").replace("Path.home()/'.local/share/bubblezip'","Path.home()/'Library/Application Support/BubbleZip'").replace("Path.home()/'.cache'","Path.home()/'Library/Caches'")
    updater=updater[:updater.index('def install(')]+"""def install(exe):
    return subprocess.call(['/bin/bash',exe,'--update'])

"""+updater[updater.index('def apply('):]
    updater=updater.replace("            if not WIN:cmd=['systemd-run','--user','--quiet','--collect',*cmd]","")
    updater=updater[:updater.index('        if not WIN:\n            cmd=')]+updater[updater.index('        try:\n            subprocess.Popen(cmd,creationflags=HIDDEN,start_new_session='):]
    updater=updater.split("if __name__=='__main__':")[0]+"if __name__=='__main__':worker(ROOT)\n"
    compile(updater,'updater.py','exec')
    z.writestr('updater.py',updater)
    for arch,expected in [('64','488963e676e06f5e48547f9dd38116aaca8de4234959b4272ae8f284e658dfd0'),('arm64-v8a','233f0c66681cd0726f81a6b2b6ed6a5710869e312047b522e46ed53035bebd26')]:
        if reuse is not None:
            data=reuse.read('xray-'+arch)
            known={'64':'e0421c5877c4819f672b5bc56e553502a4e14efcc17ec88691240a5d7f52cc31',
                   'arm64-v8a':'1b2d5ebe3a4c332203db24b81a052c6d6688a7f80705090f031b7416013ee1b2'}
            if hashlib.sha256(data).hexdigest()!=known[arch]:raise RuntimeError('Local Xray checksum mismatch')
            z.writestr('xray-'+arch,data)
            continue
        if len(sys.argv)>1:data=(Path(sys.argv[1])/f'mac-{arch}.zip').read_bytes()
        else:
            url=f'https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-macos-{arch}.zip'
            with urllib.request.urlopen(url,timeout=90) as r:data=r.read()
        if hashlib.sha256(data).hexdigest()!=expected:raise RuntimeError(arch)
        with zipfile.ZipFile(io.BytesIO(data)) as x:z.writestr('xray-'+arch,x.read('xray'))
out.write_bytes((src/'setup.sh').read_bytes()+base64.encodebytes(buf.getvalue()))
out.chmod(0o755)
