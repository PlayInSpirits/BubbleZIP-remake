import os,sys,subprocess,shlex,tempfile,ssl,http.client,socket,errno
os.environ['BUBBLE_PROFILE']=sys.argv[2]
from settings import *
from installation import executable
from bubble import ensure,running
import updater

def policy(port):
    return f'(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:{int(port)}"))'

def probe(port,country):
    for family,addr in [(socket.AF_INET,'192.0.2.1'),(socket.AF_INET6,'2001:db8::1')]:
        for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
            with socket.socket(family,kind) as sock:
                sock.settimeout(2)
                try:
                    if kind==socket.SOCK_STREAM:sock.connect((addr,443))
                    else:sock.sendto(b'B',(addr,53))
                except OSError as e:
                    if e.errno in (errno.EPERM,errno.EACCES):continue
                raise ValueError('Нет подтверждения блокировки прямого TCP или UDP.')
    c=http.client.HTTPSConnection('127.0.0.1',port,timeout=15,context=ssl.create_default_context())
    c.set_tunnel('ipinfo.io',443)
    c.request('GET','/country')
    r=c.getresponse()
    if r.status!=200 or r.read(64).strip()!=country.encode():raise ValueError('Страна не совпала.')
    return 'Проверены ограничения TCP/UDP и страна '+country+'.'

def main():
    mode=sys.argv[1]
    import route_guard
    cfg=route_guard.save() if sys.argv[1]=="save" else read()
    route_guard.require(cfg)
    validate(cfg)
    port=PROFILES[PROFILE]
    if mode=='probe':return probe(port,cfg['country'])
    guard=updater.lease()
    if not guard:raise ValueError('Идёт обновление.')
    if mode in ('save','appearance'):
        from shortcut import sync
        sync(PROFILE,cfg['country'])
        note=''
        if PROFILE=='antigravity':
            import localize
            note=localize.apply(sys.argv[3]=='ru')
        ensure(PROFILE)
        return 'Настройки и ярлык сохранены. '+note
    ensure(PROFILE)
    jail=['/usr/bin/sandbox-exec','-p',policy(port)]
    check=subprocess.run([*jail,sys.executable,'-B',__file__,'probe',PROFILE],capture_output=True,timeout=30)
    if check.returncode:raise ValueError('Проверка сети или страны не пройдена. Запуск отменён.')
    if mode=='check':return check.stdout.decode().strip()
    if mode not in ('launch','session'):raise ValueError('Неизвестный режим.')
    if running(PROFILE):raise ValueError('Приложение уже запущено.')
    if mode=='launch':
        cmd=[sys.executable,'-B',__file__,'session',PROFILE]
        if PROFILE=='claude':
            script=STATE/'Claude Bubble.command'
            script.write_text('#!/bin/bash\nexec '+shlex.join(cmd)+'\n')
            script.chmod(0o700)
            subprocess.run(['/usr/bin/open','-a','Terminal',script],check=True)
        else:
            subprocess.Popen(cmd,start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return 'Страна подтверждена. Запуск запрошен.'
    from PyQt6.QtCore import QLockFile
    lock=QLockFile(str(STATE/'client.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):raise ValueError('Профиль занят.')
    url='http://127.0.0.1:'+str(port)
    env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
    env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,http_proxy=url,https_proxy=url,
               NODE_USE_ENV_PROXY='1',NO_PROXY='localhost,127.0.0.1',TZ=cfg['zone'],LANG=cfg['language'].replace('-','_')+'.UTF-8')
    exe=executable()
    if PROFILE=='antigravity':
        from localize import localized,installed
        if installed():exe=localized()
    args=[exe]
    if PROFILE!='claude':
        args+=['--lang='+cfg['language'],'--proxy-server='+url,'--disable-quic','--user-data-dir='+str(STATE/'app')]
    if PROFILE=='chatgpt':env['CODEX_HOME']=str(STATE/'codex')
    try:subprocess.run([*jail,*args],cwd=HOME,env=env,check=True)
    finally:lock.unlock()
    return ''

if __name__=='__main__':
    try:print(main(),flush=True)
    except Exception as e:
        msg=str(e) if isinstance(e,ValueError) else 'Не удалось запустить Bubble. Проверьте клиент, службу и сеть.'
        print(msg,flush=True)
        if '--shortcut' in sys.argv or sys.argv[1]=='session':
            subprocess.run(['/usr/bin/osascript','-e','on run argv','-e','display dialog (item 1 of argv) buttons {"OK"}','-e','end run',msg])
        sys.exit(1)
