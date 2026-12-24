"""Start the local T3 desktop in a loopback-only Bubble; no shared egress profile.

The three provider binaries speak their normal protocols over stdio. Only
agent.py may attach its *child* namespace to an existing BubbleZip route.
"""
import argparse
import asyncio
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
DRIVERS = {'codex':'codex', 'claudeAgent':'claude', 'antigravity':'agy'}
APP = 'bubblezip-t3'
TARGET = '/run/bubble-bin/'

def state_dir():
    return Path.home()/'.local/share'/APP

def desktop(value):
    p = Path(value).expanduser()
    if not p.is_absolute() or not p.is_file() or not os.access(p, os.X_OK):
        raise ValueError('Укажите полный путь к T3 Code Desktop.')
    p = p.resolve()
    with p.open('rb') as stream:
        elf = stream.read(4) == b'\x7fELF'
    if not elf or not (p.name.lower().endswith('.appimage') or (p.parent/'resources/app.asar').is_file()):
        raise ValueError('Выберите AppImage или исполняемый файл из каталога T3 Code Desktop, не скрипт запуска.')
    return p

def atomic(path, data):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        f.write(data)
    try: os.replace(f.name,path)
    finally: Path(f.name).unlink(missing_ok=True)

def resolve_desktop(candidate=None):
    if candidate: return desktop(candidate)
    check_state(state_dir())
    saved=state_dir()/'desktop-path'
    if saved.is_file(): return desktop(saved.read_text().rstrip('\n'))
    for binary in (shutil.which('t3code'), Path.home()/'.local/opt/t3code/.runtime/T3.AppImage', Path('/opt/T3 Code/t3code'), Path('/opt/t3code/t3code')):
        if binary:
            try: return desktop(binary)
            except ValueError: pass
    raise ValueError('Выберите исполняемый файл T3 Code Desktop в панели.')

def settings(data):
    if not isinstance(data,dict):raise ValueError('Неверные настройки T3.')
    instances=data.setdefault('providerInstances',{})
    if not isinstance(instances,dict):raise ValueError('Неверные настройки провайдеров T3.')
    for driver,command in DRIVERS.items():
        row=instances.setdefault(driver,{'driver':driver})
        if not isinstance(row,dict) or row.get('driver',driver)!=driver:raise ValueError('Конфликт имён провайдеров в настройках T3.')
        row['driver']=driver
        config=row.setdefault('config',{})
        if not isinstance(config,dict):raise ValueError('Неверные настройки драйвера T3.')
        config['binaryPath']=TARGET+command
        if driver=='codex':config['setupMode']='existing'
    return data

def check_state(state, create=False):
    # This directory is owned by the integration. Never follow a link into an
    # ordinary T3 profile; refuse insecure/user-modified layouts rather than repairing them.
    for rel in ('.','home','home/userdata','electron','config','cache','data','state',
                'desktop.lock','desktop-path','home/userdata/settings.json'):
        path=state/rel
        if path.is_symlink():raise ValueError('Каталог T3 Bubble содержит ссылку; запуск отменён.')
        if path.exists():
            st=path.stat()
            if st.st_uid!=os.getuid() or st.st_mode & 0o022:
                raise ValueError('Проверьте владельца и права локального состояния T3 Bubble.')
    if create:state.mkdir(mode=0o700,parents=True,exist_ok=True)

def save_settings(state):
    check_state(state)
    p=state/'home/userdata/settings.json'
    data=json.loads(p.read_text()) if p.is_file() else {}
    new=settings(data)
    atomic(p,json.dumps(new,ensure_ascii=False,indent=2)+'\n')

def clean_env(state,environ):
    # Explicitly retain the caller's locale; no impersonation of another region.
    keys=('HOME','USER','LOGNAME','SHELL','TERM','LANG','LANGUAGE','LC_ALL','TZ',
          'PATH','WAYLAND_DISPLAY','XDG_RUNTIME_DIR','XDG_CURRENT_DESKTOP')
    env={k:environ[k] for k in keys if k in environ}
    env['PATH']=env.get('PATH','/usr/local/bin:/usr/bin:/bin')
    env.update(BUBBLE_T3_LOCAL_UI='1',T3CODE_HOME=str(state/'home'),XDG_CONFIG_HOME=str(state/'config'),
               XDG_CACHE_HOME=str(state/'cache'),XDG_DATA_HOME=str(state/'data'),
               XDG_STATE_HOME=str(state/'state'),ELECTRON_OZONE_PLATFORM_HINT='wayland')
    return env

def check_machine_policy(path=Path('/etc/t3code/policy.json')):
    # Never shadow or merge an administrator's policy. It can select a different
    # native provider executable. The integration does not yet verify that combination.
    if path.is_symlink() or path.exists():
        raise ValueError('Обнаружена управляемая политика T3. Для неё разделение маршрутов не проверено; запуск отменён.')

def plan(binary,folder,state,env,prepare,host='t3'):
    if host=='t3':check_machine_policy()
    runtime=Path(env.get('XDG_RUNTIME_DIR',''))
    display=env.get('WAYLAND_DISPLAY','')
    if not runtime.is_absolute() or not display or Path(display).name!=display:
        raise ValueError('Для интеграции T3 нужен локальный сокет Wayland.')
    endpoint=runtime/display
    if not endpoint.is_socket() or endpoint.stat().st_uid!=os.getuid():
        raise ValueError('Локальный сокет Wayland недоступен.')
    from settings import SUBSCRIPTIONS, profile_paths, custom_root
    from profile_catalog import selection,initialize
    from route_guard import PROFILES, DIRECTORY
    args=['/usr/bin/bwrap','--die-with-parent','--unshare-user','--unshare-net','--unshare-pid','--unshare-ipc',
          '--bind','/','/','--proc','/proc','--dev-bind','/dev','/dev',
          '--tmpfs','/tmp','--tmpfs','/var/tmp','--tmpfs','/dev/shm','--tmpfs','/run','--perms','0700','--dir',str(runtime),
          '--ro-bind',str(endpoint),str(endpoint),'--ro-bind',str(ROOT),str(ROOT)]
    # Mount whole routing-data directories before mapping exact agent binaries.
    # File bind mounts can be lost when another namespace atomically replaces
    # the file. Stable directory mounts hide both existing and future secrets.
    profiles={profile_paths(p)[0] for p in PROFILES}|{Path.home()/'.local/share/antigravity-bubble',Path.home()/'.local/share/bubblezip'}
    profiles.update(d for d in (Path.home()/'.local/share').glob('bubblezip-*') if (d/'proxy').is_file())
    control=initialize()
    args.extend(['--ro-bind',str(control),str(control)])
    custom=custom_root()
    if custom.is_symlink():raise ValueError('Недопустимый каталог профилей.')
    custom.mkdir(mode=0o700,parents=True,exist_ok=True)
    masked=(profiles-{state})|{custom}
    for d in sorted(masked,key=str):
        if d.is_symlink():raise ValueError('Недопустимая ссылка на профиль BubbleZip.')
        d.mkdir(mode=0o700,parents=True,exist_ok=True)
        args.extend(['--tmpfs',str(d)])
    prepare(folder,args,env,pin_all=True,masked_dirs=masked,profile_ids=selection(host))
    for d in sorted(masked,key=str):args.extend(['--remount-ro',str(d)])
    # Herdr's own state is needed by its app; its old proxy is not in active use.
    if state in profiles:
        for field in ('proxy','settings.json'):
            f=state/field
            if f.is_file():args.extend(['--ro-bind','/dev/null',str(f)])
    for d in (SUBSCRIPTIONS,DIRECTORY):
        if d.is_symlink():raise ValueError('Недопустимая ссылка на каталог маршрутов.')
        d.mkdir(mode=0o700,parents=True,exist_ok=True)
        args+=['--tmpfs',str(d),'--remount-ro',str(d)]
    if binary.name.lower().endswith('.appimage'):env['APPIMAGE_EXTRACT_AND_RUN']='1'
    if host!='t3':
        env.pop('T3CODE_HOME',None)
        env.update(HC_SESSION='bubblezip',HERDR_APP_HOME=str(state/'config/herdr-app'),HERDR_APP_NO_UPDATE='1')
        args+=['--chdir',str(Path.home()),sys.executable,'-E','-s','-B',str(ROOT/'herdr_host.py'),'--host',host,'--inside',str(binary)]
        return args
    args+=['--chdir',str(Path.home()),sys.executable,'-E','-s','-B',str(ROOT/'t3_host.py'),'--inside',str(binary)]
    return args

def verify_network():
    # The flag is not an alternate unconfined launcher. No exec on failure.
    import socket, struct
    if {n for _,n in socket.if_nameindex()}!={'lo'}:
        raise ValueError('Не подтверждена сеть только с loopback; запуск отменён.')
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as control:
        flags=struct.unpack_from('H',fcntl.ioctl(control,0x8913,struct.pack('256s',b'lo')),16)[0]
    if not flags & 1:
        raise ValueError('Не подтверждена сеть только с loopback; запуск отменён.')
    if not Path('/run/bubble-routes/commands.json').is_file() or not all((Path(TARGET)/n).is_file() for n in DRIVERS.values()):
        raise ValueError('Не подтверждены локальные пути агентов; запуск отменён.')
def inside(binary):
    verify_network()
    # bwrap gives the unprivileged user a private network namespace. The
    # parent requires no network administration capabilities.
    cmd=['/usr/bin/setpriv','--no-new-privs','--inh-caps=-all','--ambient-caps=-all',
         '/usr/bin/dbus-run-session','--',str(binary),'--ozone-platform=wayland',
         '--user-data-dir='+str(state_dir()/'electron')]
    os.execv(cmd[0],cmd)

async def supervise(candidate=None):
    from agent_routes import prepare,routing
    from updater import lease
    active=lease()
    if not active:raise ValueError('Идёт обновление BubbleZip.')
    with active:
        binary=resolve_desktop(candidate)
        state=state_dir()
        check_state(state,create=True)
        with (state/'desktop.lock').open('a') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('T3 Code Bubble уже запущен.') from None
            env=clean_env(state,os.environ)
            runtime=env.get('XDG_RUNTIME_DIR')
            if not runtime:raise ValueError('Нет локальной графической сессии.')
            with tempfile.TemporaryDirectory(prefix='bubblezip-t3-',dir=runtime) as tmp:
                folder=Path(tmp)
                args=plan(binary,folder,state,env,prepare)
                save_settings(state)
                if candidate: atomic(state/'desktop-path',str(binary)+'\n')
                async with routing(folder):
                    proc=await asyncio.create_subprocess_exec(*args,env=env)
                    try:return await proc.wait()
                    finally:
                        if proc.returncode is None:
                            proc.kill()
                            await proc.wait()

async def supervised_session(candidate):
    import signal
    loop=asyncio.get_running_loop()
    task=asyncio.current_task()
    loop.add_signal_handler(signal.SIGTERM,task.cancel)
    try:return await supervise(candidate)
    except asyncio.CancelledError:return 128+signal.SIGTERM
    finally:loop.remove_signal_handler(signal.SIGTERM)

def main(argv=None):
    parser=argparse.ArgumentParser(description='T3 Code Desktop в изолированном локальном окружении')
    grp=parser.add_mutually_exclusive_group()
    grp.add_argument('--desktop',metavar='PATH')
    grp.add_argument('--shortcut',action='store_true')
    grp.add_argument('--inside',help=argparse.SUPPRESS)
    cli=parser.parse_args(argv)
    os.umask(0o077)
    chooser=None
    try:
        if cli.shortcut:
            from PyQt6.QtWidgets import QApplication,QFileDialog,QMessageBox
            chooser=QApplication.instance() or QApplication(['BubbleZip'])
            try:cli.desktop=str(resolve_desktop())
            except (OSError,ValueError):
                cli.desktop,_=QFileDialog.getOpenFileName(None,'Выберите T3 Code Desktop (ELF или AppImage)',str(Path.home()))
                if not cli.desktop:return 0
        if cli.inside:return inside(desktop(cli.inside))
        code=asyncio.run(supervised_session(cli.desktop))
        if chooser and code:QMessageBox.warning(None,'BubbleZip','Сеанс T3 Code завершился с ошибкой. Проверьте Wayland, TUN и пути к агентам.')
        return code
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        reason=str(e) if isinstance(e,ValueError) else 'Не удалось создать изолированный сеанс.'
        if chooser:QMessageBox.warning(None,'BubbleZip',reason)
        print('T3 Code: '+reason,file=sys.stderr)
        return 1

if __name__=='__main__':sys.exit(main())
