import os,sys,subprocess,shlex,tempfile,ssl,http.client,socket,errno
os.environ['BUBBLE_PROFILE']=sys.argv[2]
from settings import *
from installation import executable,desktop_executable
from bubble import ensure,running
import updater
from agent_route import allowed_ports,HOSTS,inject,snapshot,node_args

def policy(profile):
    rules=['(version 1)','(allow default)','(deny network*)']
    for name in PROFILES:
        state=profile_paths(name)[0]
        for path in (menu_path(state),state/'proxy',state/'settings.json'):
            rules.append('(deny file-read* file-write* (literal '+json.dumps(str(path),ensure_ascii=False)+'))')
    rules.append('(deny file-read* file-write* (subpath '+json.dumps(str(DATA/'countries'),ensure_ascii=False)+'))')
    if profile in HOSTS:
        # Keep local herdr-core startup in the inherited sandbox.
        rules.append('(deny process-exec (literal "/bin/launchctl"))')
    for port in allowed_ports(profile):
        rules.append(f'(allow network-outbound (remote ip "localhost:{port}"))')
    return ''.join(rules)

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
    # No credentials or settings reads in the sandboxed probe. Parent supplies
    # only the validated country; the profile port is fixed in settings.
    port=PROFILES[PROFILE]
    if mode=='probe':
        if len(sys.argv)!=4 or not re.fullmatch('[A-Z]{2}',sys.argv[3]):raise ValueError('Некорректная страна проверки.')
        return probe(port,sys.argv[3])
    guard=updater.lease()
    if not guard:raise ValueError('Идёт обновление.')
    from PyQt6.QtCore import QLockFile
    lock=None
    if mode in ('save','session','session-desktop'):
        from agent_route import AGENTS
        names={PROFILE,*HOSTS} if mode=='save' and PROFILE in AGENTS.values() else {PROFILE}
        held=[]
        for name in sorted(names):
            state=profile_paths(name)[0]
            state.mkdir(parents=True,exist_ok=True)
            item=QLockFile(str(state/'client.lock'))
            item.setStaleLockTime(0)
            if not item.tryLock(0):raise ValueError('Профиль занят. Сначала закройте клиент и Herdr/ZCode Bubble.')
            held.append(item)
            if name==PROFILE:lock=item
    import route_guard
    cfg=route_guard.save() if mode=='save' else read()
    route_guard.require(cfg)
    validate(cfg)
    if mode in ('save','appearance'):
        from shortcut import sync
        sync(PROFILE,cfg['country'])
        if PROFILE=='claude':sync(PROFILE,cfg['country'],desktop=True)
        note=''
        if PROFILE=='antigravity':
            import localize
            note=localize.apply(sys.argv[3]=='ru')
        ensure(PROFILE)
        return 'Настройки и ярлык сохранены. '+note
    ensure(PROFILE)
    jail=['/usr/bin/sandbox-exec','-p',policy(PROFILE)]
    check=subprocess.run([*jail,sys.executable,'-B',__file__,'probe',PROFILE,cfg['country']],capture_output=True,timeout=30)
    if check.returncode:raise ValueError('Проверка сети или страны не пройдена. Запуск отменён.')
    if mode=='check':return check.stdout.decode().strip()
    if mode not in ('launch','session','launch-desktop','session-desktop') or (mode.endswith('-desktop') and PROFILE!='claude'):raise ValueError('Неизвестный режим.')
    desktop=mode.endswith('-desktop')
    if lock is None and running(PROFILE):raise ValueError('Приложение уже запущено.')
    if mode in ('launch','launch-desktop'):
        if desktop:desktop_executable()
        cmd=[sys.executable,'-B',__file__,'session-desktop' if desktop else 'session',PROFILE]
        if PROFILE in TERMINALS and not desktop:
            script=STATE/(CLIENTS[PROFILE]+' Bubble.command')
            script.write_text('#!/bin/bash\nexec '+shlex.join(cmd)+'\n')
            script.chmod(0o700)
            subprocess.run(['/usr/bin/open','-a','Terminal',script],check=True)
        else:
            subprocess.Popen(cmd,start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return 'Страна подтверждена. Запуск запрошен.'
    if lock is None:raise ValueError('Профиль не заблокирован.')
    url='http://127.0.0.1:'+str(port)
    env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
    env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,http_proxy=url,https_proxy=url,
               NODE_USE_ENV_PROXY='1',NO_PROXY='localhost,127.0.0.1',TZ=cfg['zone'],LANG=cfg['language'].replace('-','_')+'.UTF-8')
    exe=desktop_executable() if desktop else executable()
    if PROFILE=='antigravity':
        from localize import localized,installed
        if installed():exe=localized()
    args=[exe]
    if PROFILE in HOSTS:inject(env,snapshot())
    if PROFILE in ('herdr','herdrcli'):
        for key in list(env):
            if key.startswith(('HERDR_','HC_')):env.pop(key,None)
        env.update(HC_SESSION='bubblezip',HERDR_APP_HOME=str(STATE/'config'),HERDR_APP_NO_UPDATE='1')
    if PROFILE=='herdrcli':
        args.extend(['--session','bubblezip'])
    if PROFILE=='zcodecli' and exe.suffix=='.cjs':
        import shutil
        node=shutil.which('node') or next((p for p in ('/opt/homebrew/bin/node','/usr/local/bin/node') if os.access(p,os.X_OK)),None)
        if not node:raise ValueError('Для запуска zcode.cjs нужен Node.js.')
        args=node_args(node,exe,jail)
    if desktop or (PROFILE not in TERMINALS and PROFILE!='herdr'):
        args+=['--lang='+cfg['language'],'--proxy-server='+url,'--disable-quic','--user-data-dir='+str(STATE/('desktop-app' if desktop else 'app'))]
    if PROFILE=='chatgpt':env['CODEX_HOME']=str(STATE/'codex')
    try:subprocess.run([*jail,*args],cwd=HOME,env=env,check=True)
    finally:lock.unlock()
    return ''

if __name__=='__main__':
    try:print(main(),flush=True)
    except Exception as e:
        msg=str(e) if isinstance(e,ValueError) else 'Не удалось запустить Bubble. Проверьте клиент, службу и сеть.'
        print(msg,flush=True)
        if '--shortcut' in sys.argv or sys.argv[1] in ('session','session-desktop'):
            subprocess.run(['/usr/bin/osascript','-e','on run argv','-e','display dialog (item 1 of argv) buttons {"OK"}','-e','end run',msg])
        sys.exit(1)
