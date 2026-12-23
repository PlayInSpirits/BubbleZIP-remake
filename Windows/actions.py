import os,sys,subprocess
os.environ['BUBBLE_PROFILE']=sys.argv[2]
from settings import *
from bubble import ensure,python,hidden,running
from installation import executable,desktop_executable
from sandbox import SB,box,verify

def main():
    import route_guard
    if sys.argv[1]=='save':
        from PyQt6.QtCore import QLockFile
        from agent_route import HOSTS,AGENTS
        names={PROFILE,*HOSTS} if PROFILE in AGENTS.values() else {PROFILE}
        save_locks=[]
        for name in sorted(names):
            state=profile_paths(name)[0]
            state.mkdir(parents=True,exist_ok=True)
            lock=QLockFile(str(state/'client.lock'))
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):raise ValueError('Сначала закройте этот клиент и Herdr/ZCode Bubble.')
            save_locks.append(lock)
        cfg=route_guard.save()
    else:cfg=read()
    route_guard.require(cfg)
    validate(cfg)
    mode=sys.argv[1]
    if mode in ('save','appearance'):
        from shortcut import sync
        try:
            sync(PROFILE,cfg['country'])
            if PROFILE=='claude':sync(PROFILE,cfg['country'],desktop=True)
        except OSError:raise ValueError('Профиль записан. Не удалось обновить ярлык в меню «Пуск».')
        note=''
        if PROFILE=='antigravity':
            from localize import apply
            note=apply(sys.argv[3]=='ru')
        ensure(PROFILE)
        return 'Профиль и ярлык в меню «Пуск» обновлены. '+note
    ensure(PROFILE)
    verify(PROFILE)
    start=[SB/'Start.exe','/box:'+box(PROFILE),'/wait']
    port=str(PROFILES[PROFILE])
    result=subprocess.run([*start,python,'-B',ROOT/'probe.py',port,cfg['country']],
                          creationflags=hidden,timeout=45)
    if result.returncode!=47:
        raise ValueError({11:'Нет подтверждения WFP у процесса или потомка. Перезагрузите Windows.',14:'Нет подтверждения блокировки. Запуск отменён.',12:'Есть прямой выход в сеть!',13:'Страна выхода не совпадает.'}.get(result.returncode,'Проверка Sandboxie или ipinfo.io не пройдена.'))
    if mode=='check':
        return 'Выход '+cfg['country']+'. Прямые TCP-проверки IPv4 и IPv6 не прошли. Служба не отключалась.'
    if mode not in ('launch','launch-desktop') or (mode=='launch-desktop' and PROFILE!='claude'):raise ValueError('Неизвестная команда')
    if running(PROFILE):raise ValueError('Клиент уже работает.')
    client=desktop_executable() if mode=='launch-desktop' else executable()
    cmd=[str(ROOT/'runtime/pythonw.exe'),'-B',str(ROOT/'monitor.py'),PROFILE,str(client)]
    if mode=='launch-desktop':cmd.append('desktop')
    subprocess.Popen(cmd,creationflags=hidden,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    import time
    for _ in range(50):
        time.sleep(.1)
        if running(PROFILE):return 'Выход '+cfg['country']+' проверен. Запуск в Sandboxie запрошен.'
    raise ValueError('Не удалось запустить клиент.')
if __name__=='__main__':
    shortcut='--shortcut' in sys.argv
    if sys.stdout:sys.stdout.reconfigure(encoding='utf-8')
    try:
        import updater
        guard=updater.lease()
        if not guard:raise ValueError('Идёт обновление BubbleZip.')
        message=main()
        if not shortcut:print(message)
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        message=str(e) if isinstance(e,ValueError) else 'Ошибка запуска. Проверьте службу, путь и права.'
        if shortcut:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,message,'BubbleZip',0x10)
        else:print(message)
        sys.exit(1)
