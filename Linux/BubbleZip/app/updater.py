"""GitHub release updater. Shared launch leases, exclusive installation lease."""
import contextlib, csv, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

VERSION='v2.0'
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
    names={'t3code','antigravity','claude','chatgpt','claude-code','claude-desktop','herdr','herdr-app','herdr-core'}
    for d in (['profiles/'+p for p in ('antigravity','claude','chatgpt','herdr','herdrcli')] if WIN else []):
        path=BASE/d/'settings.json'
        if path.exists():
            client=json.loads(path.read_text()).get('client')
            if client:names.add(Path(client).stem.lower())
    if WIN:
        listing=subprocess.check_output(['tasklist.exe','/NH','/FO','CSV'],timeout=15,creationflags=HIDDEN)
        rows=[r[0] for r in csv.reader(listing.decode('mbcs',errors='replace').splitlines()) if len(r)>=5]
        return not rows or any(Path(x).stem.lower() in names for x in rows)
    for d in ('bubblezip','bubblezip-chatgpt','bubblezip-herdr','bubblezip-herdrcli','bubblezip-claude','antigravity-bubble'):
        path=BASE.parent/d/'settings.json'
        if path.exists():
            cfg=json.loads(path.read_text())
            for client in (cfg.get('client'),cfg.get('desktop_client')):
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

STATUS_PHASES={'checking','downloading','verifying','waiting','installing','success','error','idle'}


def report(phase,text,done=0,total=0):
    """Publish a complete snapshot atomically for both panel and install window."""
    if phase not in STATUS_PHASES:raise ValueError('status phase')
    CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
    record={'phase':phase,'text':str(text),'done':int(done),'total':int(total),'updated':time.time()}
    with tempfile.NamedTemporaryFile('w',dir=CACHE,prefix='update-status-',delete=False,encoding='utf8') as f:
        f.write(json.dumps(record,ensure_ascii=False));tmp=Path(f.name)
    try:os.replace(tmp,CACHE/'status.json')
    finally:tmp.unlink(missing_ok=True)


def read_status():
    try:
        data=json.loads((CACHE/'status.json').read_text(encoding='utf8'))
        if data['phase'] not in STATUS_PHASES or not isinstance(data['text'],str):raise ValueError
        data['done']=max(0,int(data['done']));data['total']=max(0,int(data['total']))
        if data['phase'] in ('checking','downloading','verifying','waiting','installing') and time.time()-float(data['updated'])>20:
            lock=lease(True,'download')
            if lock:
                lock.close();return {'phase':'error','text':'Обновление прервано. Повторите при следующем запуске.','done':0,'total':0,'updated':time.time()}
        return data
    except (OSError,ValueError,TypeError,KeyError):
        return {'phase':'idle','text':'','done':0,'total':0,'updated':0}


def paint(widget,label,bar,state):
    phase=state['phase'];text=state['text'];total=state['total'];done=state['done']
    label.setText(text);widget.setVisible(bool(text))
    if phase=='downloading' and total:
        bar.setRange(0,100);bar.setValue(min(100,int(done*100/total)));bar.setFormat('%p%');bar.show()
    elif phase in ('checking','verifying','waiting','installing'):
        bar.setRange(0,0);bar.setFormat('');bar.show()
    else:bar.hide()


def progress_widgets(parent=None):
    from PyQt6.QtWidgets import QWidget,QVBoxLayout,QLabel,QProgressBar
    w=QWidget(parent);w.setObjectName('updateStatus');layout=QVBoxLayout(w);layout.setContentsMargins(14,6,14,8)
    layout.setSpacing(4);label=QLabel();label.setWordWrap(True);label.setObjectName('muted');layout.addWidget(label)
    bar=QProgressBar();bar.setMinimumHeight(12);bar.setTextVisible(True)
    bar.setStyleSheet('QProgressBar{border:1px solid #35445c;border-radius:6px;background:#1d293c;color:#edf3ff;text-align:center;}QProgressBar::chunk{background:#60dbc7;border-radius:5px;}')
    layout.addWidget(bar);return w,label,bar


def progress_window():
    from PyQt6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
    from PyQt6.QtCore import QTimer
    app=QApplication(['BubbleZip update']);window=QWidget();window.setWindowTitle('BubbleZip — обновление');window.resize(430,135);window.setMinimumWidth(300)
    window.setStyleSheet('QWidget{background:#101622;color:#edf3ff;}QLabel{background:transparent;}')
    layout=QVBoxLayout(window);title=QLabel('Обновление BubbleZip');title.setStyleSheet('font-size:18px;font-weight:600;');layout.addWidget(title)
    w,label,bar=progress_widgets(window);layout.addWidget(w)
    terminal_since=None
    def tick():
        nonlocal terminal_since
        state=read_status();paint(w,label,bar,state)
        if state['phase'] in ('success','error','idle'):
            if terminal_since is None:terminal_since=time.monotonic()
            if time.monotonic()-terminal_since>8:app.quit()
        else:terminal_since=None
    timer=QTimer(window);timer.timeout.connect(tick);timer.start(250);tick();window.show()
    if len(sys.argv)>2:QTimer.singleShot(0,lambda:Path(sys.argv[2]).write_text('ready'))
    return app.exec()


def show_install_window():
    # Copy only this display/worker code to a separate path so the application
    # can be replaced while its status window survives the panel shutdown.
    helper=CACHE/'update-window.py';shutil.copyfile(__file__,helper)
    with tempfile.TemporaryDirectory(prefix='progress-',dir=CACHE) as tmp:
        ready=Path(tmp)/'ready'
        cmd=[sys.executable,'-B',str(helper),'--progress-window',str(ready)]
        if not WIN:
            cmd=['systemd-run','--user','--quiet','--collect',*['--setenv='+key+'='+os.environ[key] for key in ('WAYLAND_DISPLAY','DISPLAY','XAUTHORITY','QT_QPA_PLATFORM') if key in os.environ],*cmd]
        proc=subprocess.Popen(cmd,creationflags=HIDDEN,start_new_session=not WIN,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        until=time.monotonic()+15
        while not ready.is_file():
            if proc.poll() not in (0,None):raise RuntimeError('Окно обновления не запустилось.')
            if time.monotonic()>=until:raise RuntimeError('Окно обновления не подтвердило запуск.')
            time.sleep(.1)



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
    report('verifying','Проверяем данные обновления '+tag+'…')
    if not path.exists() or digest(path)!=a['digest']:
        part=path.with_suffix('.part')
        try:
            report('downloading','Загрузка '+tag+' из GitHub: 0%',0,a['size'])
            with fetch(url) as src,part.open('wb') as out:
                last=0.0
                for block in iter(lambda:src.read(1024*1024),b''):
                    out.write(block)
                    if out.tell()>a['size']:raise ValueError('size')
                    now=time.monotonic()
                    if now-last>=.1 or out.tell()==a['size']:
                        report('downloading',f"Загрузка {tag}: {out.tell()/1048576:.1f} / {a['size']/1048576:.1f} МБ",out.tell(),a['size']);last=now
            report('verifying','Проверяем SHA-256 скачанного обновления…')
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

def panel_closed():
    if WIN:return True
    from PyQt6.QtCore import QLockFile
    runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/run/user/'+str(os.getuid())))
    if not runtime.is_dir():return True
    lock=QLockFile(str(runtime/'bubblezip-panel.lock'))
    if not lock.tryLock(0):return False
    lock.unlock();return True

def apply(path,expected):
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        exe=Path(tmp)/FILE
        report('verifying','Проверяем установочный пакет…')
        if digest(path)!=expected:raise ValueError('checksum')
        with ZipFile(path) as z:
            info=z.getinfo(FILE)
            if info.file_size>600*1024**2:raise ValueError('size')
            with z.open(info) as src,exe.open('xb') as dst:shutil.copyfileobj(src,dst)
        payload=digest(exe)
        report('waiting','Обновление проверено. Ожидание закрытия клиентов…')
        show_install_window()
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
                # Independent status UI is already ready before panel shutdown.
                report('installing','Подготовка к установке обновления…')
                # Allow the panel to close and release Qt DLLs.
                time.sleep(2)
                deadline=time.monotonic()+15
                while not panel_closed():
                    if time.monotonic()>=deadline:raise RuntimeError('Панель не закрылась; установка отменена.')
                    time.sleep(.2)
                if busy():
                    report('waiting','Ожидание закрытия клиентов…');continue
                if exe.is_symlink() or digest(exe)!=payload:raise ValueError('installer changed')
                report('installing','Установка новой версии. Пожалуйста, подождите…')
                code=install(exe)
                if code==0:path.unlink(missing_ok=True)
                return code

def worker(home):
    single=lease(True,'download')
    if not single:return
    with single:
        CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
        try:
            report('checking','Проверяем обновления на GitHub…')
            with fetch('https://api.github.com/repos/'+REPO+'/releases/latest') as r:
                rel=json.loads(r.read(2*1024**2))
            result=download(rel)
            if not result:
                report('idle','Нет доступного обновления для '+VERSION)
                return
            report('waiting','Обновление '+rel['tag_name']+' скачано. Ожидание закрытия клиентов.')
            try:code=apply(*result)
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):code=1
            if code:report('error','Обновление отменено или не установлено. Повтор при следующем запуске.')
            else:report('success','BubbleZip '+rel['tag_name']+' успешно обновлён.')
            interpreter=home/'runtime/pythonw.exe' if WIN else Path(sys.executable)
            cmd=[interpreter,'-B',home/'gui.py','--after-update']
            if not WIN:cmd=['systemd-run','--user','--quiet','--collect',*cmd]
            subprocess.Popen(cmd,creationflags=HIDDEN)
        except Exception as exc:
            report('error','Не удалось обновить BubbleZip ('+type(exc).__name__+').')

def start(panel,app):
    from PyQt6.QtCore import QTimer
    widget,label,bar=progress_widgets(panel)
    panel.layout().addWidget(widget)
    previous=None
    def tick():
        nonlocal previous
        state=read_status();paint(widget,label,bar,state)
        tray=getattr(panel,'tray',None)
        if tray is not None and state['phase'] in ('downloading','verifying','waiting','installing'):
            tray.setToolTip('BubbleZip · '+state['text'])
            if state['phase']=='downloading' and previous!='downloading':tray.showMessage('BubbleZip','Загружается обновление из GitHub.')
        previous=state['phase']
        if updating():
            app.exit(0)  # Closing normally may only hide the panel in tray.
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
    if '--progress-window' in sys.argv:sys.exit(progress_window())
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
