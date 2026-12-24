import sys,os,subprocess
os.environ['BUBBLE_PROFILE']=sys.argv[1]
from settings import *
from sandbox import SB,box,verify
from profile_catalog import acquire
from bubble import python,ensure,hidden
from agent_route import HOSTS,snapshot
import updater
from diagnostics import event
def record(message):
    event('monitor',f'{PROFILE}: {message}')
def failure(kind,value,tb):
    record(f'{kind.__name__}: {value}')
sys.excepthook=failure
record('Проверка запуска')
guard=updater.lease()
if not guard:record('Идёт обновление');sys.exit(1)
from engine_control import session_guard
session = session_guard()
lock=acquire(STATE/'client.lock')
try:
    cfg=read()
    base=profile_kind(PROFILE)
    desktop=sys.argv[3:]==['desktop']
    if desktop and base!='claude':sys.exit(1)
    from installation import executable,desktop_executable
    codex = sys.argv[3:] == ['codex']
    if codex:
        from installation import codex_executable
        expected = codex_executable(PROFILE)
    else:
        expected=desktop_executable(profile=PROFILE) if desktop else executable(PROFILE)
    if Path(sys.argv[2])!=expected:sys.exit(1)
    verify(PROFILE)
    rows=snapshot(PROFILE) if PROFILE in HOSTS else '{}'
    if PROFILE=='t3':
        args=['local',rows.encode().hex()]
        port='local'
        zone,lang='',''
    else:
        from route_guard import require
        require(cfg);ensure(PROFILE)
        args=[str(profile_port(PROFILE)),cfg['country']]
        port=args[0];zone,lang=cfg['zone'],cfg['language']
    from probe import run_check
    run_check(PROFILE, args, 'перед запуском')
    # Rule list and route state rechecked immediately before launch.
    verify(PROFILE)
    if PROFILE in HOSTS and snapshot(PROFILE)!=rows:sys.exit(1)
    meta={'base':base,'desktop':desktop,'codex':codex,'routes':json.loads(rows),'codex_home':cfg.get('codex_home','')}
    cmd=[SB/'Start.exe','/box:'+box(PROFILE),'/wait',ROOT/'runtime/pythonw.exe','-B',
         ROOT/'guest.py',PROFILE,sys.argv[2],port,zone,lang,json.dumps(meta).encode().hex()]
    record('Запуск Sandboxie')
    result=subprocess.call(cmd)
    record(f'Клиент завершён, код {result}')
    sys.exit(result)
finally:lock.unlock()
