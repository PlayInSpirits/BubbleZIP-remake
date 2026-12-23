import sys,os,subprocess
os.environ['BUBBLE_PROFILE']=sys.argv[1]
from settings import *
from sandbox import SB,box,verify
from PyQt6.QtCore import QLockFile
from bubble import python,ensure,hidden
import updater
guard=updater.lease()
if not guard:sys.exit(1)
lock=QLockFile(str(STATE/'client.lock'))
lock.setStaleLockTime(0)
if not lock.tryLock(0):sys.exit(1)
try:
    cfg=read()
    from route_guard import require
    require(cfg)
    ensure(PROFILE)
    verify(PROFILE)
    desktop=sys.argv[3:]==['desktop']
    if desktop and PROFILE!='claude':sys.exit(1)
    if desktop:
        from installation import desktop_executable
        if Path(sys.argv[2])!=desktop_executable():sys.exit(1)
    cmd=[SB/'Start.exe','/box:'+box(PROFILE),'/wait',ROOT/'runtime/pythonw.exe','-B',
         ROOT/'guest.py',PROFILE,sys.argv[2],str(PROFILES[PROFILE]),cfg['zone'],cfg['language']]
    probe=subprocess.run([SB/'Start.exe','/box:'+box(PROFILE),'/wait',python,'-B',ROOT/'probe.py',str(PROFILES[PROFILE]),cfg['country']],creationflags=hidden,timeout=45)
    if probe.returncode!=47:sys.exit(1)
    from agent_route import HOSTS,snapshot
    if desktop:cmd.append('desktop')
    elif PROFILE in HOSTS:cmd.append(snapshot().encode().hex())
    sys.exit(subprocess.call(cmd))
finally:lock.unlock()
