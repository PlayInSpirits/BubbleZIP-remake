"""macOS T3 host, no direct Internet and no profile of its own.

Only selected local CONNECT broker ports are permitted. Unlike Linux, this does
not isolate those permitted ports by child PID. Native macOS validation is still
required; a failed sandbox-exec or preflight never falls back to direct launch.
"""
import json, os, plistlib, shlex, subprocess, sys, tempfile
from pathlib import Path
from contextlib import ExitStack

from settings import DATA, ROOT, profile_paths, profile_port
from profile_catalog import selection
from profile_auth import private_directory, client_state, migrate_legacy

DRIVERS={'codex':'codex','claudeAgent':'claude','antigravity':'agy'}


def state_dir():return DATA/'t3'


def desktop(value):
    p=Path(value).expanduser()
    if not p.is_absolute():raise ValueError('Укажите полный путь к T3 Code.app.')
    if p.suffix.lower()=='.app':
        info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
        p=p/'Contents/MacOS'/Path(info['CFBundleExecutable']).name
    if not p.is_file() or not os.access(p,os.X_OK) or p.parent.name!='MacOS':
        raise ValueError('Выберите исполняемый файл T3 Code из .app.')
    if p.is_symlink():raise ValueError('Выберите настоящий файл T3 Code, не ссылку.')
    bundle=p.parent.parent.parent
    info=plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
    if Path(info['CFBundleExecutable']).name!=p.name or not any('t3' in str(info.get(k,'')).casefold() for k in ('CFBundleIdentifier','CFBundleName','CFBundleDisplayName','CFBundleExecutable')):
        raise ValueError('Выберите T3 Code.app, не скрипт запуска.')
    with p.open('rb') as f:header=f.read(4)
    if header not in (b'\xfe\xed\xfa\xce',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xcf',b'\xcf\xfa\xed\xfe',b'\xca\xfe\xba\xbe',b'\xbe\xba\xfe\xca',b'\xca\xfe\xba\xbf',b'\xbf\xba\xfe\xca'):
        raise ValueError('T3 Code должен быть Mach-O либо Universal executable.')
    return p


def resolve_desktop(candidate=None, *, discover=False):
    if candidate:return desktop(candidate)
    state=state_dir()
    saved=state/'settings.json'
    if not discover and saved.is_symlink():raise ValueError('Недопустимый путь T3 Bubble.')
    if not discover and saved.is_file():
        candidate=json.loads(saved.read_text()).get('client')
        if candidate:return desktop(candidate)
    for root in (Path('/Applications'),Path.home()/'Applications'):
        for name in ('T3 Code.app','T3Code.app','t3code.app'):
            try:return desktop(root/name)
            except (OSError,ValueError,KeyError,plistlib.InvalidFileException):pass
    raise FileNotFoundError('Выберите T3 Code.app в панели.')


def atomic(path,data):
    private_directory(path.parent)
    if path.is_symlink():raise ValueError('Недопустимая ссылка на настройки T3.')
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        f.write(data);tmp=Path(f.name)
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def settings(data,bin_root=None):
    if not isinstance(data,dict):raise ValueError('Неверные настройки T3.')
    instances=data.setdefault('providerInstances',{})
    if not isinstance(instances,dict) or set(instances)-set(DRIVERS):
        raise ValueError('Непроверенные провайдеры в профиле T3 Bubble. Используйте отдельное локальное состояние.')
    bin_root=Path(bin_root or ROOT/'agent-bin')
    for driver,command in DRIVERS.items():
        row=instances.setdefault(driver,{'driver':driver})
        if not isinstance(row,dict) or row.get('driver',driver)!=driver:raise ValueError('Конфликт настроек провайдера T3.')
        row['driver']=driver
        config=row.setdefault('config',{})
        if not isinstance(config,dict):raise ValueError('Неверные настройки драйвера T3.')
        config['binaryPath']=str(bin_root/command)
        if driver=='codex':config['setupMode']='existing'
    return data


def save_settings(state):
    for rel in ('.','home','home/userdata','electron','config','cache','data','state'):
        private_directory(state/rel)
    p=state/'home/userdata/settings.json'
    if p.is_symlink() or (p.exists() and (p.stat().st_uid!=os.getuid() or p.stat().st_mode&0o022)):raise ValueError('Недопустимая ссылка или права настроек T3.')
    data=json.loads(p.read_text()) if p.is_file() else {}
    atomic(p,json.dumps(settings(data),ensure_ascii=False,indent=2)+'\n')


def lock(stack,state):
    from PyQt6.QtCore import QLockFile
    private_directory(state)
    item=QLockFile(str(state/'client.lock'))
    item.setStaleLockTime(0)
    if not item.tryLock(0):raise ValueError('Профиль занят. Сначала закройте Bubble-клиент.')
    stack.callback(item.unlock)
    return item


def save_desktop(candidate):
    binary=desktop(candidate)
    with ExitStack() as stack:
        lock(stack,state_dir())
        atomic(state_dir()/'settings.json',json.dumps({'client':str(binary)},ensure_ascii=False))
    return str(binary)


def clean_env(state,environ):
    keys=('USER','LOGNAME','SHELL','TERM','LANG','LANGUAGE','LC_ALL','TZ','PATH','TMPDIR')
    env={k:environ[k] for k in keys if k in environ}
    env['PATH']=env.get('PATH','/usr/local/bin:/usr/bin:/bin')
    env.update(HOME=str(Path.home()),BUBBLE_PROFILE='t3',T3CODE_HOME=str(state/'home'),XDG_CONFIG_HOME=str(state/'config'),XDG_CACHE_HOME=str(state/'cache'),XDG_DATA_HOME=str(state/'data'),XDG_STATE_HOME=str(state/'state'))
    return env


def active_routes():
    from agent_route import snapshot
    mapping=selection('t3')
    routes=json.loads(snapshot('t3'))
    if not isinstance(routes,dict) or not set(routes)<=set(mapping):raise ValueError('Неверный снимок выбранных профилей T3.')
    # Missing/unconfirmed providers are deliberately omitted; their forwarders fail closed.
    # If all are missing, the UI can still open with no permitted outbound ports.
    for base,row in routes.items():
        if row.get('profile')!=mapping[base] or row.get('port')!=profile_port(mapping[base]):raise ValueError('Маршрут T3 не соответствует выбранному профилю.')
    return routes


def session(candidate=None, *, check_only=False):
    from updater import lease
    from bubble import ensure
    from agent_route import inject
    from sandbox_policy import policy, run_preflight
    if sys.platform!='darwin':raise ValueError('Нативный запуск T3 для macOS доступен только на Mac.')
    if Path('/etc/t3code/policy.json').exists():raise ValueError('Управляемая политика T3 не проверена; запуск остановлен.')
    with ExitStack() as stack:
        guard=lease()
        if not guard:raise ValueError('Идёт обновление BubbleZip.')
        stack.enter_context(guard)
        state=state_dir()
        lock(stack,state)
        mapping=selection('t3')
        for profile in sorted(set(mapping.values())):lock(stack,profile_paths(profile)[0])
        binary=None if check_only else resolve_desktop(candidate)
        routes=active_routes()
        for row in routes.values():ensure(row['profile'])
        for cmd in DRIVERS.values():
            p=ROOT/'agent-bin'/cmd
            expected='#!/bin/sh\nexec '+shlex.join([sys.executable,'-E','-s','-B',str(ROOT/'agent_route.py'),cmd])+' "$@"\n'
            if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK) or p.stat().st_uid!=os.getuid() or p.stat().st_mode&0o022 or p.read_text()!=expected:raise ValueError('Не подтверждены перенаправители агентов BubbleZip.')
        jail=['/usr/bin/sandbox-exec','-p',policy('t3',routes=routes)]
        preflight=[{'port':r['port'],'country':r['country'],'token':r['token']} for r in routes.values()]
        run_preflight(jail,preflight)
        if check_only:return 0
        client_root=migrate_legacy('t3',state)
        for row in routes.values():migrate_legacy(row['profile'],profile_paths(row['profile'])[0])
        save_settings(client_root)
        env=clean_env(client_root,os.environ)
        inject(env,json.dumps(routes,separators=(',',':')))
        # Never `open -a` or invoke an unconfined alternative. Child must inherit Seatbelt policy.
        proc=subprocess.run([*jail,str(binary),'--user-data-dir='+str(client_root/'electron')],cwd=Path.home(),env=env)
        if proc.returncode:raise ValueError('Изолированный сеанс T3 завершился с ошибкой. Обычный запуск запрещён.')
    return 0

def check_session():return session(check_only=True)

if __name__=='__main__':
    try:sys.exit(session(sys.argv[1] if len(sys.argv)>1 else None))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('T3 Code Bubble: '+str(e),file=sys.stderr);sys.exit(1)
