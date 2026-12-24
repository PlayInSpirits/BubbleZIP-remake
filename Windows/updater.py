"""GitHub release updater. Shared launch leases, exclusive installation lease."""
import contextlib, csv, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

VERSION='v1.91'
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

ACTIVE={'checking','downloading','verifying','waiting','installing'}
TERMINAL={'success','error'}
def publish(phase,message,done=None,total=None):
    if phase not in ACTIVE|TERMINAL:raise ValueError('status phase')
    CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
    if WIN:
        from diagnostics import event
        event('updates',f'{phase}: {message} {done or 0}/{total or 0}')
    row={'phase':phase,'message':message,'ts':time.time()}
    if done is not None and total is not None:row.update(done=int(done),total=int(total))
    with tempfile.NamedTemporaryFile('w',dir=CACHE,delete=False,encoding='utf8') as f:
        f.write(json.dumps(row,ensure_ascii=False));tmp=Path(f.name)
    try:
        # Windows readers may briefly hold the prior file open without delete sharing.
        for attempt in range(10):
            try:os.replace(tmp,CACHE/'status.json');break
            except PermissionError:
                if attempt==9:raise
                time.sleep(.025)
    finally:tmp.unlink(missing_ok=True)

def read_status():
    try:
        row=json.loads((CACHE/'status.json').read_text(encoding='utf8'))
        if not isinstance(row,dict) or row.get('phase') not in ACTIVE|TERMINAL:return {}
        if row['phase'] in ACTIVE and time.time()-float(row['ts'])>20:
            lock=lease(True,'download')
            if lock:
                lock.close()
                return {'phase':'error','message':'Обновление прервано. Повторите при следующем запуске.'}
        return row
    except (OSError,ValueError,TypeError,KeyError):return {}

def busy():
    return bool(blockers())

def blockers():
    names={'t3code','t3 code','t3','antigravity','claude','chatgpt','claude-code','claude-desktop','zcode','herdr','herdr-app','herdr-core','zcode-cli'}
    from settings import profile_ports
    for d in (['profiles/'+p for p in (*profile_ports(),'t3')] if WIN else []):
        path=BASE/d/'settings.json'
        if path.exists():
            cfg=json.loads(path.read_text())
            for k in ('client','desktop_client','agent_cli'):
                if cfg.get(k):names.add(Path(cfg[k]).stem.lower())
    if WIN:
        try:
            listing=subprocess.check_output(['tasklist.exe','/NH','/FO','CSV'],timeout=15,creationflags=HIDDEN)
        except (OSError,subprocess.SubprocessError) as error:
            return ['Не удалось получить список процессов Windows: '+str(error)]
        rows=[r for r in csv.reader(listing.decode('mbcs',errors='replace').splitlines())
              if len(r)>=5 and r[1].isdigit()]
        if not rows:return ['Windows не вернула читаемый список процессов. Проверьте tasklist.exe.']
        return [f'{r[0]} (PID {r[1]})' for r in rows if Path(r[0]).stem.lower() in names]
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
    if tag=='v1.91':tag='v1.9.1'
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
            publish('downloading','Загрузка обновления '+tag,0,a['size'])
            with fetch(url) as src,part.open('wb') as out:
                for block in iter(lambda:src.read(1024*1024),b''):
                    out.write(block)
                    if out.tell()>a['size']:raise ValueError('size')
                    publish('downloading','Загрузка обновления '+tag,out.tell(),a['size'])
            publish('verifying','Проверка контрольной суммы обновления.')
            if part.stat().st_size!=a['size'] or digest(part)!=a['digest']:raise ValueError('checksum')
            os.replace(part,path)
        finally:part.unlink(missing_ok=True)
    else:publish('verifying','Проверка сохранённого обновления.')
    return path,a['digest']

def panel_closed():
    if not WIN:return True
    from settings import DATA
    from PyQt6.QtCore import QLockFile
    lock=QLockFile(str(DATA/'panel.lock'))
    if not lock.tryLock(0):return False
    lock.unlock();return True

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
    publish('verifying','Проверка и подготовка установщика.')
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        exe=Path(tmp)/FILE
        if digest(path)!=expected:raise ValueError('checksum')
        with ZipFile(path) as z:
            info=z.getinfo(FILE)
            if info.file_size>600*1024**2:raise ValueError('size')
            with z.open(info) as src,exe.open('xb') as dst:shutil.copyfileobj(src,dst)
        payload=digest(exe)
        publish('waiting','Ожидание закрытия клиентов BubbleZip.')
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
                publish('installing','Подготовка установки. Дождитесь окончания и подтвердите UAC, если потребуется.')
                time.sleep(2)
                deadline=time.monotonic()+15
                while not panel_closed():
                    if time.monotonic()>=deadline:raise RuntimeError('panel did not close')
                    time.sleep(.2)
                if busy():
                    publish('waiting','Ожидание закрытия клиентов BubbleZip.')
                    continue
                if exe.is_symlink() or digest(exe)!=payload:raise ValueError('installer changed')
                publish('installing','Установка обновления. Не выключайте компьютер; подтвердите UAC, если потребуется.')
                code=install(exe)
                if code==0:path.unlink(missing_ok=True)
                return code

def start_progress():
    # Do not close the panel/start installation unless the independent window
    # actually initialized its private Qt runtime.
    with tempfile.TemporaryDirectory(prefix='progress-',dir=CACHE) as tmp:
        ready=Path(tmp)/'ready'
        cmd=[sys.executable,'-B',ROOT/'updater.py','--progress-window',ready]
        proc=subprocess.Popen(cmd,creationflags=HIDDEN,
                              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        until=time.monotonic()+15
        while not ready.is_file():
            if proc.poll() is not None:raise RuntimeError('progress window failed')
            if time.monotonic()>=until:
                proc.terminate();raise RuntimeError('progress window timeout')
            time.sleep(.1)
        return proc

def stage_worker(home,path,expected):
    # The private Python+Qt tree is copied only for a verified pending update.
    # Installed updater/Qt DLLs must not be held open during replacement.
    for old in CACHE.glob('runner-*'):
        if old.is_dir() and not old.is_symlink():
            try:shutil.rmtree(old)
            except OSError:pass
    dst=Path(tempfile.mkdtemp(prefix='runner-',dir=CACHE))
    try:
        publish('verifying','Подготовка отдельного окна и установщика обновления.')
        shutil.copytree(home/'runtime',dst/'runtime',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        if WIN:shutil.copyfile(home/'diagnostics.py',dst/'diagnostics.py')
        for name in ('updater.py','settings.py','profile_catalog.py'):
            shutil.copyfile(home/name,dst/name)
        publish('waiting','Обновление скачано. Ожидание закрытия клиентов.')
        subprocess.Popen([dst/'runtime/pythonw.exe','-B',dst/'updater.py','--worker',home,path,expected],
                         creationflags=HIDDEN,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except Exception:
        shutil.rmtree(dst,ignore_errors=True)
        raise

def worker(home,prepared=None):
    single=lease(True,'download')
    # The live checker still owns this lock for a moment during the handoff.
    if prepared:
        until=time.monotonic()+15
        while not single and time.monotonic()<until:
            time.sleep(.2);single=lease(True,'download')
    if not single:return
    with single:
        # A second live checker must not race the just-spawned staged worker.
        if WIN and not prepared:
            previous=read_status()
            if previous.get('phase')=='waiting' and time.time()-float(previous.get('ts',0))<20:return
        CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
        (CACHE/'status.txt').unlink(missing_ok=True)
        try:
            if prepared:result=prepared
            else:
                publish('checking','Проверка обновлений GitHub.')
                with fetch('https://api.github.com/repos/'+REPO+'/releases/latest') as r:
                    rel=json.loads(r.read(2*1024**2))
                result=download(rel)
                if not result:
                    publish('success','Подходящего обновления нет.')
                    return
                if WIN:
                    stage_worker(home,*result)
                    return
            progress=start_progress()
            try:code=apply(*result)
            except (OSError,ValueError,subprocess.SubprocessError):code=1
            if code:publish('error','Обновление отменено или не установлено. Повтор при следующем запуске.')
            else:publish('success','Обновление установлено.')
            interpreter=home/'runtime/pythonw.exe' if WIN else Path(sys.executable)
            cmd=[interpreter,'-B',home/'gui.py','--after-update']
            if not WIN:cmd=['systemd-run','--user','--quiet','--collect',*cmd]
            subprocess.Popen(cmd,creationflags=HIDDEN)
        except Exception as exc:
            publish('error','Не удалось обновить BubbleZip ('+type(exc).__name__+').')

def paint_status(row,label,bar):
    phase=row.get('phase')
    label.setText(str(row.get('message','')))
    label.setVisible(bool(row))
    if phase=='downloading' and type(row.get('total')) is int and row['total']>0 and type(row.get('done')) is int:
        bar.setRange(0,100)
        bar.setValue(max(0,min(100,100*row['done']//row['total'])))
        bar.show()
    elif phase in ACTIVE:
        bar.setRange(0,0)
        bar.show()
    else:bar.hide()

def progress_window():
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication,QWidget,QLabel,QProgressBar,QVBoxLayout,QPushButton
    app=QApplication(sys.argv[:1])
    class StatusWindow(QWidget):
        def closeEvent(self,event):
            if read_status().get('phase') in ACTIVE:event.ignore()
            else:event.accept()
    panel=StatusWindow()
    panel.setWindowTitle('BubbleZip — обновление')
    panel.setMinimumWidth(280)
    panel.resize(420,130)
    layout=QVBoxLayout(panel)
    label=QLabel();label.setWordWrap(True);layout.addWidget(label)
    bar=QProgressBar();layout.addWidget(bar)
    close=QPushButton('Закрыть');close.clicked.connect(panel.close);layout.addWidget(close)
    timer=QTimer(panel)
    finish=QTimer(panel);finish.setSingleShot(True);finish.timeout.connect(panel.close)
    def tick():
        row=read_status()
        paint_status(row,label,bar)
        close.setEnabled(row.get('phase') not in ACTIVE)
        if row.get('phase') in TERMINAL and not finish.isActive():finish.start(6000)
    timer.timeout.connect(tick);timer.start(400)
    tick();panel.show()
    if len(sys.argv)>2:
        def signal_ready():
            ready=Path(sys.argv[2]);tmp=ready.with_suffix('.tmp')
            tmp.write_text('ready');os.replace(tmp,ready)
        QTimer.singleShot(0,signal_ready)
    return app.exec()

def start(panel,app):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QWidget,QVBoxLayout,QLabel,QProgressBar
    footer=QWidget(panel)
    footer.setObjectName('updateFooter')
    layout=QVBoxLayout(footer)
    layout.setContentsMargins(16,6,16,8)
    layout.setSpacing(4)
    label=QLabel()
    label.setWordWrap(True)
    label.setObjectName('muted')
    layout.addWidget(label)
    bar=QProgressBar()
    layout.addWidget(bar)
    panel.layout().addWidget(footer)
    footer.hide()
    def tick():
        if updating():
            app.quit()
            return
        row=read_status()
        paint_status(row,label,bar)
        footer.setVisible(bool(row))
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
    if '--progress-window' in sys.argv:
        sys.exit(progress_window())
    elif WIN and len(sys.argv)==5 and sys.argv[1]=='--worker':
        worker(Path(sys.argv[2]),(Path(sys.argv[3]),sys.argv[4]))
    else:worker(ROOT)
