import os,plistlib,subprocess,sys
from settings import DATA,ROOT,HOME
from PyQt6.QtCore import QLockFile
from updater import busy,updating
base=DATA.parent
dest=base/'app'
label='local.bubblezip.service'
domain='gui/'+str(os.getuid())
plist=HOME/'Library/LaunchAgents'/f'{label}.plist'
data=dict(Label=label,ProgramArguments=[sys.executable,'-B',str(dest/'service.py')],
          RunAtLoad=True,KeepAlive=True,ThrottleInterval=5,Umask=63)
if __name__=='__main__':
    DATA.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(DATA/'panel.lock'))
    if busy() or not lock.tryLock(500):sys.exit('Закройте панель и все клиенты.')
    if sys.argv[1]=='--update' and not updating():sys.exit('Нет блокировки обновления.')
    plist.parent.mkdir(parents=True,exist_ok=True)
    def ctl(*args,check=True):
        return subprocess.run(['/bin/launchctl',*args],check=check,capture_output=True)
    old=ROOT.parent/'previous'
    before=plist.read_bytes() if plist.exists() else None
    if not ctl('print',domain+'/'+label,check=False).returncode:ctl('bootout',domain+'/'+label)
    if dest.exists():os.replace(dest,old)
    try:
        os.replace(ROOT,dest)
        subprocess.run([sys.executable,'-B','-c','from agent_route import install_mac; install_mac()'],cwd=dest,check=True)
        plist.write_bytes(plistlib.dumps(data))
        ctl('bootstrap',domain,plist)
        subprocess.run([sys.executable,'-B',dest/'shortcut.py'],check=True)
    except BaseException:
        ctl('bootout',domain+'/'+label,check=False)
        if dest.exists():os.replace(dest,ROOT)
        if old.exists():os.replace(old,dest)
        if before:
            plist.write_bytes(before)
            ctl('bootstrap',domain,plist,check=False)
        else:plist.unlink(missing_ok=True)
        raise
    lock.unlock()
