import sys,os,subprocess
os.environ['BUBBLE_PROFILE']=sys.argv[1]
from settings import *
from sandbox import SB,box,verify
from PyQt6.QtCore import QLockFile
from bubble import python
import updater
guard=updater.lease()
if not guard:sys.exit(1)
lock=QLockFile(str(STATE/'client.lock'))
lock.setStaleLockTime(0)
if not lock.tryLock(0):sys.exit(1)
try:
    cfg=read()
    verify(PROFILE)
    cmd=[SB/'Start.exe','/box:'+box(PROFILE),'/wait',ROOT/'runtime/pythonw.exe','-B',
         ROOT/'guest.py',PROFILE,sys.argv[2],str(PROFILES[PROFILE]),cfg['zone'],cfg['language']]
    from agent_route import HOSTS,snapshot
    if PROFILE in HOSTS:cmd.append(snapshot().encode().hex())
    sys.exit(subprocess.call(cmd))
finally:lock.unlock()
