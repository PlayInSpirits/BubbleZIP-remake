"""Generate the macOS payload from the common BubbleZip Python modules."""
import base64,hashlib,io,os,sys,tempfile,urllib.request,zipfile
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

# Offline builds reuse only the two pinned Xray executables from the current
# installer. No old release binaries are needed and no code from the input
# installer is executed or imported. Every reused binary is hashed below.
reuse=None
reuse_path=None
if len(sys.argv)>1 and sys.argv[1]=='--reuse-from-installer':
    if len(sys.argv)!=3:raise SystemExit('Usage: build.py --reuse-from-installer BubbleZip-Setup-macOS.command')
    reuse_path=Path(sys.argv[2])
elif len(sys.argv)==1 and out.is_file():
    reuse_path=out
if reuse_path is not None:
    if reuse_path.stat().st_size>128*1024*1024:raise RuntimeError('Installer exceeds expected size.')
    previous=reuse_path.read_bytes()
    reuse=zipfile.ZipFile(io.BytesIO(base64.b64decode(previous.split(b'\n__BUBBLE_FILES__\n',1)[1])))
    # Only read the expected sized, digest-pinned entries; no extraction of
    # arbitrary files or dependency on a legacy installer hash.
    for name,size in [('xray-64',34967200),('xray-arm64-v8a',32750306)]:
        if reuse.getinfo(name).file_size!=size:raise RuntimeError('Xray payload size mismatch.')
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
    for name in ['profile_catalog.py','route_guard.py','icon.svg','check.svg','chevron-down.svg','ru-2.36.0.zip','LICENSE-antigravity-ru','LICENSE-Xray']:
        z.write(common/name,name)
    for name in ['localize.py','install.py','actions.py','shortcut.py','installation.py','profile_auth.py','codex_accounts.py','probe.py','sandbox_policy.py','t3_host.py']:
        compile((src/name).read_text(),name,'exec')
        z.write(src/name,name)
    for name in ('t3','herdr','chatgpt','claude','antigravity'):
        z.write(src/'icons'/f'{name}.icns',f'icons/{name}.icns')
    agent=(common/'agent_route.py').read_text()
    marker="if __name__=='__main__':os.environ.pop('BUBBLE_PROFILE',None)\nfrom settings import DATA, HOME, PROFILES, ROOT, read, profile_port, profile_paths, profile_kind"
    if marker not in agent:raise RuntimeError('Common agent_route import layout changed.')
    base_ports=next(line for line in (common/'settings.py').read_text().splitlines() if line.startswith('PROFILES='))
    # A guest must never import settings/try to read the closed DATA tree.
    agent=agent.replace(marker,"if __name__=='__main__':\n    os.environ.pop('BUBBLE_PROFILE',None)\n    HOME=Path.home();ROOT=Path(__file__).resolve().parent\n    DATA=HOME/'Library/Application Support/BubbleZip/profiles'\n    "+base_ports+"\nelse:\n    from settings import DATA, HOME, PROFILES, ROOT, read, profile_port, profile_paths, profile_kind")
    start,end=agent.index('def auth_env('),agent.index('def inject(')
    agent=agent[:start]+"""def auth_env(env,profile,base,selected_home=''):
    from profile_auth import environment,client_state
    updated=environment(profile,base,client_state(profile,HOME),{'codex_home':selected_home},env,cli=True)
    env.clear();env.update(updated)
    return env


"""+agent[end:]
    compile(agent,'agent_route.py','exec');z.writestr('agent_route.py',agent)
    z.write(src.parent/'Linux/BubbleZip/app/subscriptions.py','subscriptions.py')
    z.write(src.parent/'Linux/BubbleZip/app/discovery.py','discovery.py')
    module('gui.py',[('в меню «Пуск»','в ~/Applications/BubbleZip'),("path.lower().endswith('.exe')","os.access(path,os.X_OK)"),('os.path.isfile(path)','os.path.exists(path)'),('в Sandboxie','в sandbox-exec'),('Заменяет файлы клиента и отключает его автоматическую проверку обновлений.','Создаёт отдельную локально подписанную копию. Автообновление в ней отключено.'),('BubbleZipPanel','BubbleZipPanelMac'),('Новый профиль без настроек/авторизации. В Windows примените правила Sandboxie после настройки.','Новый профиль без настроек и авторизации.'),('Выбор сохранён. В Windows примените правила Sandboxie; запуск проверит их точное соответствие.','Выбор сохранён. Перезапустите оболочку; запуск проверит выбранные маршруты.'),('Локальный T3. Сохраните путь и примените правила Sandboxie. Нативный запуск экспериментальный.','T3 без собственного прокси. Сохраните путь и выберите профили. Ненастроенные агенты недоступны; нативный запуск экспериментальный.'),('Укажите путь к EXE или к zcode.cjs для ZCode CLI.','Укажите путь к исполняемому файлу либо .app (или zcode.cjs для ZCode CLI).'),("cfg=read(self.state);self.base={'client':cfg['client']};self.drafts.pop(self.profile,None)","cfg=read(self.state);self.base={'client':cfg['client']};self.client.setText(cfg['client']);self.drafts.pop(self.profile,None)")])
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
    names={'antigravity','claude','chatgpt','claude-code','claude-desktop','t3','t3code','herdr','herdr-app','zcode','herdr-core','zcode-cli'}
    for cfg in (BASE/'profiles').glob('*/settings.json'):
        data=json.loads(cfg.read_text())
        for key in ('client','desktop_client','agent_cli'):
            if data.get(key):names.add(Path(data[key]).stem.lower())
        from PyQt6.QtCore import QLockFile
        lock=QLockFile(str(cfg.parent/'client.lock'));lock.setStaleLockTime(0)
        if not lock.tryLock(0):return True
        lock.unlock()
    listing=subprocess.check_output(['/bin/ps','-ax','-o','comm='],text=True,timeout=10)
    return not listing.strip() or any(Path(x.strip()).name.lower() in names for x in listing.splitlines())

"""+updater[updater.index('def version('):]
    updater=updater.replace("'Linux-x86_64'","'macOS-universal'").replace("'BubbleZip-Setup-Linux'","'BubbleZip-Setup-macOS.command'").replace("Path.home()/'.local/share/bubblezip'","Path.home()/'Library/Application Support/BubbleZip'").replace("Path.home()/'.cache'","Path.home()/'Library/Caches'")
    updater=updater[:updater.index('def install(')]+"""def install(exe):
    return subprocess.call(['/bin/bash',exe,'--update'])

"""+updater[updater.index('def apply('):]
    updater=updater.replace("            if not WIN:cmd=['systemd-run','--user','--quiet','--collect',*cmd]","")
    updater=updater[:updater.index('        if not WIN:\n            cmd=')]+updater[updater.index('        try:\n            subprocess.Popen(cmd,creationflags=HIDDEN,start_new_session='):]
    # macOS uses the system/venv Python outside the replaced app directory.
    # Keep a copy of the status UI independent of the app being replaced.
    old_progress="        cmd=[sys.executable,'-B',ROOT/'updater.py','--progress-window',ready]"
    if old_progress not in updater:raise RuntimeError('Updater progress entry changed')
    updater=updater.replace('    if not WIN:return True\n    from settings import DATA', '    from settings import DATA')
    updater=updater.replace(old_progress,"        helper=CACHE/'update-window.py';shutil.copyfile(__file__,helper)\n        cmd=[sys.executable,'-B',helper,'--progress-window',ready]")
    updater=updater.split("if __name__=='__main__':")[0]+"if __name__=='__main__':\n    if '--progress-window' in sys.argv:sys.exit(progress_window())\n    else:worker(ROOT)\n"
    compile(updater,'updater.py','exec')
    z.writestr('updater.py',updater)
    for arch,expected in [('64','488963e676e06f5e48547f9dd38116aaca8de4234959b4272ae8f284e658dfd0'),('arm64-v8a','233f0c66681cd0726f81a6b2b6ed6a5710869e312047b522e46ed53035bebd26')]:
        if reuse is not None:
            data=reuse.read('xray-'+arch)
            known={'64':'e0421c5877c4819f672b5bc56e553502a4e14efcc17ec88691240a5d7f52cc31',
                   'arm64-v8a':'1b2d5ebe3a4c332203db24b81a052c6d6688a7f80705090f031b7416013ee1b2'}
            if hashlib.sha256(data).hexdigest()!=known[arch]:raise RuntimeError('Pinned Xray checksum mismatch')
            z.writestr('xray-'+arch,data)
            continue
        if len(sys.argv)>1:data=(Path(sys.argv[1])/f'mac-{arch}.zip').read_bytes()
        else:
            url=f'https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-macos-{arch}.zip'
            with urllib.request.urlopen(url,timeout=90) as r:data=r.read()
        if hashlib.sha256(data).hexdigest()!=expected:raise RuntimeError(arch)
        with zipfile.ZipFile(io.BytesIO(data)) as x:z.writestr('xray-'+arch,x.read('xray'))
with tempfile.NamedTemporaryFile(dir=out.parent,delete=False) as tmp:
    tmp_path=Path(tmp.name)
try:
    tmp_path.write_bytes((src/'setup.sh').read_bytes()+base64.encodebytes(buf.getvalue()))
    tmp_path.chmod(0o755)
    os.replace(tmp_path,out)
finally:
    tmp_path.unlink(missing_ok=True)
