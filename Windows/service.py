"""Bubble SCM entry point. No desktop, no UI, no execution of client paths."""
import ctypes as C
from ctypes import wintypes as W
import subprocess, threading, time, sys, os, hashlib
from settings import ROOT,DATA,profile_ports
NAME='BubbleZipEngine'
stop=threading.Event()
workers={}
def log(message):
    if os.name=='nt':
        from diagnostics import event
        event('service', message, True)
def revision(name):
    try:
        from profile_catalog import safe_path
        folder=safe_path(DATA/name)
        files=[safe_path(folder/'proxy'),safe_path(folder/'settings.json')]
        data=[]
        for path in files:
            with path.open('rb') as stream:data.append(stream.read(65537))
        if not data[0] or max(map(len,data))>65536:return None
        return hashlib.sha256(b'\x00'.join(data)).digest()
    except (OSError,ValueError):return None

def shutdown(name):
    item=workers.pop(name,None)
    if not item:return
    proc=item[1]
    log(f'{name}: остановка брокера, PID {proc.pid}, код {proc.poll()}')
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(3)
        except subprocess.TimeoutExpired:proc.kill()

def tick():
    try:ports=profile_ports()
    except (OSError,ValueError):
        for name in list(workers):shutdown(name)
        return
    for name in list(workers):
        if name not in ports:shutdown(name)
    for name in ports:
        rev=revision(name)
        old=workers.get(name)
        if old and (old[0]!=rev or old[1].poll() is not None):shutdown(name)
        if rev and name not in workers:
            try:
                proc=subprocess.Popen([str(ROOT/'runtime/python.exe'),'-B',str(ROOT/'bubble.py'),name],
                    cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                workers[name]=(rev,proc)
                log(f'{name}: брокер запущен, PID {proc.pid}')
            except OSError as exc:log(f'{name}: {exc}')

def supervise():
    log("Служба запущена")
    try:
        while not stop.is_set():
            tick()
            stop.wait(2)
    finally:
        for name in list(workers):shutdown(name)
        log("Остановка службы")

def scm():
    dll=C.WinDLL('advapi32',use_last_error=True)
    main_type=C.WINFUNCTYPE(None,W.DWORD,C.POINTER(W.LPWSTR))
    handler_type=C.WINFUNCTYPE(None,W.DWORD)
    class Entry(C.Structure):
        _fields_=[('name',W.LPWSTR),('main',main_type)]
    class Status(C.Structure):
        _fields_=[(k,W.DWORD) for k in ('kind','state','accept','exit','specific','point','hint')]
    register=dll.RegisterServiceCtrlHandlerW
    register.argtypes=[W.LPCWSTR,handler_type]
    register.restype=W.HANDLE
    dll.SetServiceStatus.argtypes=[W.HANDLE,C.POINTER(Status)]
    dll.StartServiceCtrlDispatcherW.argtypes=[C.POINTER(Entry)]
    status=Status(16,2,0,0,0,1,10000)
    handle=None
    def report(state):
        status.state=state
        status.accept=5 if state==4 else 0
        status.point=int(state in (2,3))
        status.hint=15000 if status.point else 0
        dll.SetServiceStatus(handle,C.byref(status))
    @handler_type
    def handler(code):
        if code in (1,5):
            report(3)
            stop.set()
        elif code==4:report(status.state)
    @main_type
    def main(argc,argv):
        nonlocal handle
        handle=register(NAME,handler)
        if not handle:return
        report(4)
        try:supervise()
        except Exception:status.exit=1
        finally:report(1)
    table=(Entry*2)()
    table[0]=Entry(NAME,main)
    if not dll.StartServiceCtrlDispatcherW(table):raise C.WinError(C.get_last_error())
if __name__=='__main__':scm()
