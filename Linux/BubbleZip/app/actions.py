import os,sys,subprocess,shutil,time
os.environ['BUBBLE_PROFILE']=sys.argv[2] if len(sys.argv)>2 else 'antigravity'
from settings import PROFILE,NATIVE, HOME
from settings import STATE,UNIT,ROOT,SECRET,read

def result(msg,code=0):
    print(msg)
    if code and sys.argv[1]=='launch' and shutil.which('notify-send'):
        subprocess.run(['notify-send','BubbleZip',msg])
    sys.exit(code)

def ctl(*args):
    return subprocess.run(['systemctl','--user',*args,UNIT],capture_output=True,timeout=25)

def main():
    mode=sys.argv[1]
    if not SECRET.exists():result('Сначала настройте подключение в BubbleZip.',1)
    cfg=read()
    if mode=='check':
        p=subprocess.run([sys.executable,'-B',str(ROOT/'bubble.py'),'check'],capture_output=True,timeout=90)
        if p.returncode or b'IPv4/IPv6 blocked' not in p.stdout:
            if b'Unexpected direct access' in p.stderr:result('Обнаружен выход без туннеля. Не запускайте клиент.',1)
            if b'bwrap:' in p.stderr:result('Не удалось создать изолированную сеть. Проверьте bubblewrap и доступ к TUN.',1)
            result('Проверка не пройдена. Проверьте прокси, страну и доступ к ipinfo.io и 1.1.1.1.',1)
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
        if PROFILE!='antigravity':
            from shortcut import sync_profile
            sync_profile(PROFILE)
        loc=cfg['language'].replace('-','_')
        folder=STATE/'locales'
        folder.mkdir(exist_ok=True)
        if shutil.which('localedef') and not (folder/(loc+'.UTF-8')).exists():
            subprocess.run(['localedef','--no-archive','-i',loc,'-f','UTF-8',str(folder/(loc+'.UTF-8'))],capture_output=True,timeout=40)
        if ctl('enable').returncode or ctl('restart').returncode:
            result('Настройки записаны. Служба не запустилась. Проверьте Wayland, TUN и bubblewrap.',1)
        if PROFILE=='antigravity':result('Настройки сохранены. '+report)
        result('Сохранено. Автозапуск включён. Проверьте Kill Switch.' if (folder/(loc+'.UTF-8')).exists() else 'Сохранено. Системная локаль недоступна, язык приложения может отличаться.')
    if mode=='launch':
        from installation import executable
        try:binary=executable()
        except OSError:result('Приложение не найдено. Проверьте установку.',1)
        if not os.access(binary,os.X_OK):result('Проверьте путь к приложению.',1)
        if PROFILE=='claude' and not any(shutil.which(x) for x in (('foot',) if os.environ.get('WAYLAND_DISPLAY') else ())+('kitty','alacritty','xterm')):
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
    try:main()
    except (OSError,subprocess.TimeoutExpired):result('Не удалось завершить действие. Проверьте службу и сеть.',1)
