import os,sys,subprocess
os.environ['BUBBLE_PROFILE']=sys.argv[2]
from settings import *
from bubble import ensure,python,hidden,running
from installation import executable,desktop_executable
from sandbox import verify
from agent_route import HOSTS,AGENTS,snapshot
from profile_catalog import acquire,KINDS

def guarded_probe(profile):
    verify(profile)
    if profile=='t3':
        rows=snapshot(profile)
        args=['local',rows.encode().hex()]
    else:
        cfg=read(profile_paths(profile)[0])
        ensure(profile)
        args=[str(profile_port(profile)),cfg['country']]
    from probe import run_check
    run_check(profile, args, sys.argv[1])
    return True

def sync_rules():
    # Requested by explicit click; elevation handled by Windows UAC. No shell
    # concatenation of profile paths/labels.
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    argv=subprocess.list2cmdline(['-B',str(ROOT/'sandbox.py'),'--sync-catalog'])
    cmd="$ErrorActionPreference='Stop'; $p=Start-Process -FilePath $env:BZ_PY -ArgumentList $env:BZ_ARGS -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    result=subprocess.run([ps,'-NoProfile','-NonInteractive','-Command',cmd],env=dict(os.environ,BZ_PY=str(python),BZ_ARGS=argv),creationflags=hidden,timeout=180)
    if result.returncode:raise ValueError('Правила Sandboxie не обновлены. Запуск остаётся заблокирован.')
    return 'Правила Sandboxie применены; перед запуском BubbleZip ещё раз их проверит.'

def save_stage(message):
    from diagnostics import event
    event('actions', f'{PROFILE}, PID {os.getpid()}: {message}')

def main():
    mode=sys.argv[1]
    if mode=='rules':return sync_rules()
    base=profile_kind(PROFILE)
    if PROFILE=='t3':
        if mode=='save-host':
            with_host=acquire(STATE/'client.lock')
            try:
                from t3_host import valid_binary
                path=json.load(sys.stdin)['client']
                if not valid_binary(path):raise ValueError('Выберите настоящий T3 Code Desktop EXE.')
                write(CONFIG,json.dumps({'client':path}))
                from shortcut import sync
                sync('t3','LOCAL')
            finally:with_host.unlock()
            return 'Путь T3 сохранён. Примените правила Sandboxie.'
        if mode not in ('check-host','launch-host'):raise ValueError('Неизвестный режим T3.')
        guarded_probe(PROFILE)
        if mode=='check-host':return 'WFP и ограничения прямых TCP/UDP проверены; доступ только к выбранным брокерам.'
        if running(PROFILE):raise ValueError('T3 уже работает.')
        client=executable(PROFILE)
    else:
        import route_guard
        if mode=='save':
            names={PROFILE,*HOSTS} if base in KINDS else {PROFILE}
            save_stage('Проверка блокировок профилей: '+', '.join(sorted(names)))
            save_locks=[acquire(profile_paths(name)[0]/'client.lock') for name in sorted(names)]
            save_stage('Проверка прокси и страны выхода')
            cfg=route_guard.save()
            save_stage('Настройки записаны. Страна выхода '+cfg['country'])
        else:cfg=read()
        route_guard.require(cfg);validate(cfg)
        if mode in ('save','appearance'):
            from shortcut import sync
            try:
                save_stage('Обновление ярлыков')
                sync(PROFILE,cfg['country'])
                if base=='claude':sync(PROFILE,cfg['country'],desktop=True)
                if base == 'chatgpt':
                    from installation import codex_executable
                    try:
                        codex_executable(PROFILE)
                    except FileNotFoundError:
                        save_stage('Codex CLI не найден. Укажите путь к codex.exe для отдельного ярлыка.')
                    else:
                        sync(PROFILE, cfg['country'], codex=True)
            except OSError as exc:
                save_stage(f'Ошибка ярлыка: {exc}')
                raise ValueError('Профиль записан. Не удалось обновить ярлык. Подробности в журнале.') from exc
            note=''
            if PROFILE=='antigravity':
                from localize import apply
                note=apply(sys.argv[3]=='ru')
            save_stage('Проверка локального прокси службы BubbleZipEngine')
            ensure(PROFILE)
            return 'Профиль сохранён. Примените новые правила Sandboxie перед запуском. '+note
        guarded_probe(PROFILE)
        if mode=='check':return 'Выход '+cfg['country']+'. Прямые TCP/UDP проверки IPv4/IPv6 заблокированы.'
        if mode not in ('launch','launch-desktop','launch-codex') or (mode=='launch-desktop' and base!='claude'):raise ValueError('Неизвестная команда')
        if running(PROFILE):raise ValueError('Клиент уже работает.')
        if mode == 'launch-codex':
            from installation import codex_executable
            client = codex_executable(PROFILE)
        else:
            client=desktop_executable(profile=PROFILE) if mode=='launch-desktop' else executable(PROFILE)
    cmd=[str(ROOT/'runtime/pythonw.exe'),'-B',str(ROOT/'monitor.py'),PROFILE,str(client)]
    if mode=='launch-desktop':cmd.append('desktop')
    if mode=='launch-codex':cmd.append('codex')
    subprocess.Popen(cmd,creationflags=hidden,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    import time
    for _ in range(50):
        time.sleep(.1)
        if running(PROFILE):return 'Проверка пройдена. Запуск в Sandboxie запрошен; дождитесь окна клиента.'
    raise ValueError('Не удалось запустить клиент.')
if __name__=='__main__':
    from diagnostics import event
    shortcut='--shortcut' in sys.argv
    if sys.stdout:sys.stdout.reconfigure(encoding='utf-8')
    try:
        import updater
        guard=updater.lease()
        if not guard:raise ValueError('Идёт обновление BubbleZip.')
        event('actions',f'{PROFILE}: {sys.argv[1]}')
        from engine_control import MODES, request, session_guard
        if sys.argv[1] in MODES:
            message = request(sys.argv[1])
        else:
            with session_guard():
                message = main()
        event('actions',f'{PROFILE}: {message}')
        if not shortcut:print(message)
    except (ValueError,OSError,subprocess.SubprocessError,KeyError) as e:
        event('actions',f'{PROFILE}, PID {os.getpid()}: {type(e).__name__}: {e}')
        if e.__cause__ or e.__context__:
            cause=e.__cause__ or e.__context__
            event('actions',f'Причина: {type(cause).__name__}, код Windows {getattr(cause, "winerror", None)}')
        if isinstance(e, PermissionError):
            message='Нет прав доступа к файлам BubbleZip. Подробности в журнале.'
        else:
            message=str(e) if isinstance(e,ValueError) else 'Ошибка запуска. Проверьте службу, путь и права.'
        if shortcut:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,message,'BubbleZip',0x10)
        else:print(message)
        sys.exit(1)
