"""GitHub release updater. Shared launch leases, exclusive installation lease."""
import contextlib, csv, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

VERSION='v1.8'
REPO='PlayInSpirits/BubbleZIP-remake'
WIN=os.name=='nt'
PLATFORM='Windows-x64' if WIN else 'Linux-x86_64'
FILE='BubbleZip-Setup-Windows.exe' if WIN else 'BubbleZip-Setup-Linux'
ROOT=Path(__file__).resolve().parent
BASE=(Path(os.environ['PROGRAMDATA'])/'BubbleZip' if WIN else Path.home()/'.local/share/bubblezip')
CACHE=(Path(os.environ['LOCALAPPDATA']) if WIN else Path.home()/'.cache')/'BubbleZip'/'updates'
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)

def lease(exclusive=False,name='launch'):
    BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
    f=(BASE/(name+'.lck')).open('a+b')
    if WIN:
        import ctypes as c, msvcrt
        k=c.WinDLL('kernel32',use_last_error=True)
        handle=c.c_void_p(msvcrt.get_osfhandle(f.fileno()))
        if not k.LockFileEx(handle,3 if exclusive else 1,0,1,0,c.create_string_buffer(32)):
            error=c.get_last_error()
            f.close()
            if error==33:return None
            raise c.WinError(error)
    else:
        import fcntl
        try:fcntl.flock(f,fcntl.LOCK_NB | (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH))
        except BlockingIOError:
            f.close()
            return None
    return f

def updating():
    f=lease()
    if not f:return True
    f.close()
    return False

def busy():
    names={'t3code','t3 code','t3','antigravity','claude','chatgpt','claude-code','claude-desktop','zcode','herdr','herdr-app','herdr-core','zcode-cli'}
    from settings import profile_ports
    for d in (['profiles/'+p for p in (*profile_ports(),'t3')] if WIN else []):
        path=BASE/d/'settings.json'
        if path.exists():
            cfg=json.loads(path.read_text())
            for k in ('client','desktop_client','agent_cli'):
                if cfg.get(k):names.add(Path(cfg[k]).stem.lower())
    if WIN:
        listing=subprocess.check_output(['tasklist.exe','/NH','/FO','CSV'],timeout=15,creationflags=HIDDEN)
        rows=[r[0] for r in csv.reader(listing.decode('mbcs',errors='replace').splitlines()) if len(r)>=5]
        return not rows or any(Path(x).stem.lower() in names for x in rows)
    for d in ('bubblezip','bubblezip-chatgpt','bubblezip-zcode','bubblezip-herdr','bubblezip-zcodecli','bubblezip-herdrcli','bubblezip-claude','antigravity-bubble'):
        path=BASE.parent/d/'settings.json'
        if path.exists():
            client=json.loads(path.read_text()).get('client')
            if client:names.add(Path(client).name.lower())
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid!=os.getuid():continue
            if (p/'comm').read_text(errors='replace').strip().lower() in names:return True
            if Path(os.readlink(p/'exe')).name.lower() in names:return True
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
    return False

def version(tag):
    if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?',tag):raise ValueError('tag')
    return tuple(map(int,tag[1:].split('.')))+(0,)*(2-tag.count('.'))

def fetch(url):
    return urlopen(Request(url,headers={'User-Agent':'BubbleZIP-remake/'+VERSION}),timeout=30)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return 'sha256:'+h.hexdigest()

def download(release):
    tag=release['tag_name']
    if release.get('draft') or release.get('prerelease') or version(tag)<=version(VERSION):return
    name=f'BubbleZIP-remake-{tag}-{PLATFORM}.zip'
    url=f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    a=next((x for x in release['assets'] if x['name']==name),None)
    if not a or a['browser_download_url']!=url:return
    if not re.fullmatch('sha256:[0-9a-f]{64}',a.get('digest') or ''):raise ValueError('digest')
    if not 0<a['size']<=512*1024**2:raise ValueError('size')
    path=CACHE/name
    if not path.exists() or digest(path)!=a['digest']:
        part=path.with_suffix('.part')
        try:
            with fetch(url) as src,part.open('wb') as out:
                for block in iter(lambda:src.read(1024*1024),b''):
                    out.write(block)
                    if out.tell()>a['size']:raise ValueError('size')
            if part.stat().st_size!=a['size'] or digest(part)!=a['digest']:raise ValueError('checksum')
            os.replace(part,path)
        finally:part.unlink(missing_ok=True)
    return path,a['digest']

def install(exe):
    if not WIN:
        exe.chmod(0o700)
        return subprocess.call([exe,'--update'])
    # PowerShell waits for the elevated NSIS process. UAC cancellation is a failure.
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    return subprocess.call([ps,'-NoProfile','-NonInteractive','-Command',
        "$ErrorActionPreference='Stop'; $p=Start-Process -FilePath $env:BZ_INSTALL -Verb RunAs -ArgumentList '/S','/UPDATE' -PassThru -Wait; exit $p.ExitCode"],
        env=dict(os.environ,BZ_INSTALL=str(exe)),creationflags=HIDDEN)

def apply(path,expected):
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        exe=Path(tmp)/FILE
        if digest(path)!=expected:raise ValueError('checksum')
        with ZipFile(path) as z:
            info=z.getinfo(FILE)
            if info.file_size>600*1024**2:raise ValueError('size')
            with z.open(info) as src,exe.open('xb') as dst:shutil.copyfileobj(src,dst)
        payload=digest(exe)
        while True:
            if busy():
                time.sleep(5)
                continue
            gate=lease(True)
            if not gate:
                time.sleep(3)
                continue
            with gate:
                if busy():continue
                # Allow the panel to close and release Qt DLLs.
                time.sleep(2)
                if busy():continue
                if exe.is_symlink() or digest(exe)!=payload:raise ValueError('installer changed')
                code=install(exe)
                if code==0:path.unlink(missing_ok=True)
                return code

def worker(home):
    single=lease(True,'download')
    if not single:return
    with single:
        CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
        status=CACHE/'status.txt'
        try:
            with fetch('https://api.github.com/repos/'+REPO+'/releases/latest') as r:
                rel=json.loads(r.read(2*1024**2))
            result=download(rel)
            if not result:
                status.unlink(missing_ok=True)
                return
            status.write_text('Обновление '+rel['tag_name']+' скачано. Ожидание закрытия клиентов.',encoding='utf8')
            try:code=apply(*result)
            except (OSError,ValueError,subprocess.SubprocessError):code=1
            if code:status.write_text('Обновление отменено или не установлено. Повтор при следующем запуске.',encoding='utf8')
            else:status.unlink(missing_ok=True)
            interpreter=home/'runtime/pythonw.exe' if WIN else Path(sys.executable)
            cmd=[interpreter,'-B',home/'gui.py','--after-update']
            if not WIN:cmd=['systemd-run','--user','--quiet','--collect',*cmd]
            subprocess.Popen(cmd,creationflags=HIDDEN)
        except Exception as exc:
            status.write_text('Не удалось обновить BubbleZip ('+type(exc).__name__+').',encoding='utf8')

def start(panel,app):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QLabel
    label=QLabel()
    label.setWordWrap(True)
    label.hide()
    panel.content_layout.addWidget(label)
    label.setObjectName('muted')
    def tick():
        if updating():
            app.quit()
            return
        try:text=(CACHE/'status.txt').read_text(encoding='utf8')
        except OSError:text=''
        label.setText(text)
        label.setVisible(bool(text))
    timer=QTimer(panel)
    timer.timeout.connect(tick)
    timer.start(400)
    tick()
    if '--after-update' not in sys.argv:start_check()

def start_check():
    if not updating():
        cmd=[sys.executable,'-B',ROOT/'updater.py','--start']
        if not WIN:
            cmd=['systemd-run','--user','--quiet','--collect',*['--setenv='+key+'='+os.environ[key] for key in ('WAYLAND_DISPLAY','DISPLAY','XAUTHORITY') if key in os.environ],*cmd]
        try:
            subprocess.Popen(cmd,creationflags=HIDDEN,start_new_session=not WIN,
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:pass

if __name__=='__main__':
    if WIN and '--start' in sys.argv:
        # Run from an independent runtime so the installer can replace locked binaries.
        CACHE.mkdir(parents=True,exist_ok=True)
        with contextlib.ExitStack() as stack:
            lock=lease(True,'stage')
            if not lock:sys.exit()
            stack.enter_context(lock)
            check=lease(True,'download')
            if not check:sys.exit()
            check.close()
            dst=CACHE/'runner'
            dst.mkdir(exist_ok=True)
            for p in (ROOT/'runtime').iterdir():
                if p.is_file() and p.suffix in ('.pyd','.dll','.zip','.exe','._pth'):shutil.copyfile(p,dst/p.name)
            shutil.copyfile(__file__,dst/'updater.py')
            subprocess.Popen([dst/'pythonw.exe','-B',dst/'updater.py','--worker',ROOT],creationflags=HIDDEN)
            time.sleep(1)
    else:worker(Path(sys.argv[2]) if WIN else ROOT)
