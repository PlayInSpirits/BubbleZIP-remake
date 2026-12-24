import os,sys,subprocess,shutil,time,json
os.environ['BUBBLE_PROFILE']=sys.argv[2] if len(sys.argv)>2 else 'antigravity'
from pathlib import Path
from settings import TERMINALS,PROFILE,KIND,NATIVE, HOME, custom_ids
from settings import STATE,UNIT,ROOT,SECRET,read,validate,write,proxy_line
from route_guard import Blocked, identity, record

def result(msg,code=0):
    print(msg)
    if code and sys.argv[1] in ('launch','launch-desktop') and shutil.which('notify-send'):
        subprocess.run(['notify-send','BubbleZip',msg])
    sys.exit(code)

def ctl(*args):
    return subprocess.run(['systemctl','--user',*args,UNIT],capture_output=True,timeout=25)

def checked_save():
    # This subprocess receives the draft on stdin. The current profile stays live
    # until the candidate has its own tunnel and passes the exit checks.
    data=json.load(sys.stdin)
    cfg=data['config']
    validate(cfg)
    if PROFILE in custom_ids():
        choice=cfg.get('client' if KIND=='claude' else 'agent_cli')
        if not choice or not Path(choice).is_absolute() or not Path(choice).is_file() or not os.access(choice,os.X_OK):
            raise Blocked('Выберите отдельный CLI для дополнительного профиля.')
        if KIND!='claude' and not cfg.get('client'):raise Blocked('Укажите путь к приложению.')
    if KIND=='claude':
        from installation import valid_claude_desktop,valid_binary
        if cfg.get('desktop_client') and not valid_claude_desktop(cfg['desktop_client'],cfg.get('client')):
            raise ValueError('Укажите отдельный исполняемый файл Claude Desktop.')
        if cfg.get('client') and (not Path(cfg['client']).is_absolute() or not valid_binary('claude',Path(cfg['client']))):
            raise ValueError('Укажите исполняемый файл Claude Code CLI.')
    line=proxy_line(data['line'])
    test=subprocess.run([sys.executable,'-B',str(ROOT/'bubble.py'),'inspect'],
                        input=json.dumps({'line':line,'doh':cfg.get('doh','https://9.9.9.9/dns-query')}),
                        text=True,capture_output=True,timeout=42)
    if test.returncode:
        raise Blocked('Выход через новый прокси не подтверждён. Настройки не изменены.')
    country,ip_hash=json.loads(test.stdout)
    old=read()
    if country!=old['country'] and cfg['zone']==old['zone']:
        if country=='DE': cfg['zone']='Europe/Berlin'
        if country=='SG': cfg['zone']='Asia/Singapore'
    cfg['country']=country
    validate(cfg)
    # Any interrupted write leaves a mismatch, so the launch guard fails closed.
    record(PROFILE,identity(line),country,ip_hash,enroll=True)
    write(SECRET,line)
    write(STATE/'settings.json',json.dumps(cfg))
    return cfg

def main():
    mode=sys.argv[1]
    if PROFILE in ('herdr','herdrcli'):
        if mode!='launch':result('У Herdr нет собственного подключения.',1)
        os.execv(sys.executable,[sys.executable,'-E','-s','-B',str(ROOT/'herdr_host.py'),'--host',PROFILE])
    if mode=='save':
        cfg=checked_save()
    else:
        if not SECRET.exists():result('Сначала настройте подключение в BubbleZip.',1)
        cfg=read()
    if mode=='check':
        p=subprocess.run([sys.executable,'-B',str(ROOT/'bubble.py'),'check'],capture_output=True,timeout=90)
        if p.returncode or b'IPv4/IPv6 blocked' not in p.stdout:
            if b'Unexpected direct access' in p.stderr:result('Обнаружен выход без туннеля. Не запускайте клиент.',1)
            if b'bwrap:' in p.stderr:result('Не удалось создать изолированную сеть. Проверьте bubblewrap и доступ к TUN.',1)
            for line in p.stderr.decode(errors='replace').splitlines():
                if line.startswith(('Страна этого прокси','Обнаружен выход','Этот сервер','Маршрут изменился')):
                    result(line,1)
            result('Проверка не пройдена. Проверьте прокси, страну и доступ к 1.1.1.1.',1)
        result(time.strftime('%H:%M')+'   •   Выход '+cfg['country']+' подтверждён. При обрыве IPv4 и IPv6 заблокированы.')
    if mode in ('save','appearance') and PROFILE=='antigravity':
        import localize
        from shortcut import sync
        try:
            sync(refresh=True)
            note=localize.apply(sys.argv[3]=='ru') if len(sys.argv)>3 else ''
            report='Ярлык обновлён. '+note
        except (OSError,ValueError,localize.zipfile.BadZipFile):
            report='Не удалось обновить перевод или ярлык. Проверьте права и резервную копию.'
        if mode=='appearance':result(report)
    if mode=='save':
        from profile_units import sync as sync_unit
        sync_unit(PROFILE)
        from shortcut import sync_t3
        sync_t3()
        if PROFILE!='antigravity':
            from shortcut import sync_profile
            sync_profile(PROFILE)
        loc=cfg['language'].replace('-','_')
        folder=STATE/'locales'
        folder.mkdir(exist_ok=True)
        if shutil.which('localedef') and not (folder/(loc+'.UTF-8')).exists():
            subprocess.run(['localedef','--no-archive','-i',loc,'-f','UTF-8',str(folder/(loc+'.UTF-8'))],capture_output=True,timeout=40)
        if KIND=='chatgpt':
            from sandbox_scope import sync
            sync(cfg.get('client'),unit=UNIT)
            if subprocess.run(['systemctl','--user','daemon-reload'],capture_output=True,timeout=25).returncode:
                result('Не удалось применить ограничения запуска ChatGPT.',1)
        if ctl('enable').returncode or ctl('restart').returncode:
            result('Настройки записаны. Служба не запустилась. Проверьте Wayland, TUN и bubblewrap.',1)
        result('Страна выхода '+cfg['country']+' подтверждена. '+(report if PROFILE=='antigravity'
               else 'Настройки сохранены. Можно проверить Kill Switch.'))
    if mode=='launch-desktop':
        if KIND!='claude':result('Этот запуск доступен только для Claude Desktop.',1)
        runtime=Path(os.environ.get('XDG_RUNTIME_DIR',''));display=os.environ.get('WAYLAND_DISPLAY','')
        if not runtime.is_absolute() or not display or Path(display).name!=display or not (runtime/display).is_socket():
            result('Для Claude Desktop через Bubble нужна локальная Wayland-сессия.',1)
        from installation import desktop_executable
        try:desktop_executable()
        except OSError:result('Claude Desktop не найден. Проверьте путь.',1)
        from profile_units import desktop_unit
        unit=desktop_unit(PROFILE)
        if subprocess.run(['systemctl','--user','start',unit],capture_output=True,timeout=25).returncode:
            result('Не удалось запустить изолированный Claude Desktop.',1)
        result('Запуск Claude Desktop запрошен. Bubble проверит страну выхода.')
    if mode=='launch':
        from installation import executable,valid_binary
        try:binary=executable()
        except OSError:result('Приложение не найдено. Проверьте установку.',1)
        if not valid_binary(PROFILE,binary):result('Проверьте путь к приложению.',1)
        if KIND in TERMINALS and not any(shutil.which(x) for x in (('foot',) if os.environ.get('WAYLAND_DISPLAY') else ())+('kitty','alacritty','xterm')):
            result('Установите терминал kitty, alacritty, xterm или foot для Wayland.',1)
        if NATIVE and PROFILE=='antigravity':
            if subprocess.call([str(HOME/'Documents/Antigravity-Bubble/launch.sh')]):result('Служба не запустилась.',1)
            result('Запуск запрошен. Bubble проверит страну выхода.')
        for _ in range(3):
            if not ctl('start').returncode and not ctl('reload').returncode:
                result('Запуск запрошен. Bubble проверит страну перед открытием.')
            time.sleep(1)
        result('Не удалось запустить Bubble.',1)

if __name__=='__main__':
    os.umask(0o077)
    import updater
    guard=updater.lease()
    if not guard:result('Идёт обновление BubbleZip.',1)
    desktop_guard=None
    if KIND=='claude' and sys.argv[1]=='save':
        from installation import desktop_lock
        try:desktop_guard=desktop_lock()
        except OSError:result('Не удалось заблокировать профиль Claude.',1)
        if not desktop_guard:result('Закройте Claude Desktop перед изменением настроек.',1)
    try:main()
    except Blocked as e:result(str(e),1)
    except (ValueError,TypeError,KeyError):result('Не удалось проверить настройки. Проверьте ссылку и подключение.',1)
    except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError):result('Не удалось завершить действие. Проверьте службу и сеть.',1)
