"""macOS panel actions. Every client launch uses a preflighted Seatbelt policy."""
import io,os,sys,subprocess,shlex,json
from contextlib import ExitStack
if len(sys.argv)>2:os.environ['BUBBLE_PROFILE']=sys.argv[2]
from settings import *
from installation import executable,desktop_executable,valid_desktop
from bubble import ensure,running
import updater
from agent_route import HOSTS,inject,snapshot,node_args,token
from profile_catalog import selection, KINDS
from sandbox_policy import policy,run_preflight
from probe import probe
from profile_auth import environment,private_directory,migrate_legacy


def acquire(stack,profile):
    from profile_catalog import acquire as take
    lock=take(profile_paths(profile)[0]/'client.lock')
    stack.callback(lock.unlock)
    return lock


def profile_route(profile,cfg):
    from service import revision
    rev=revision(profile)
    if not rev:raise ValueError('Настройки профиля не подтверждены.')
    return {'port':profile_port(profile),'country':cfg['country'],'token':token(rev)}


def validate_paths(cfg, profile):
    name=profile_kind(profile)
    cli=cfg.get('client' if name=='claude' else 'agent_cli')
    client=cfg.get('client')
    if profile!=name and not cli:raise ValueError('Укажите отдельный CLI дополнительного профиля.')
    if profile!=name and name!='claude' and not client:raise ValueError('Укажите путь к приложению дополнительного профиля.')
    if cli and (not Path(cli).is_absolute() or not Path(cli).is_file() or not os.access(cli,os.X_OK)):
        raise ValueError('Укажите доступный исполняемый файл CLI.')
    if name=='claude':
        if cli and valid_desktop(cli):raise ValueError('Выберите Claude CLI, не Claude Desktop.')
        if cfg.get('desktop_client') and not valid_desktop(cfg['desktop_client'],cli):raise ValueError('Укажите отдельный Claude Desktop.')
    if name=='chatgpt' and cfg.get('codex_home'):
        from codex_accounts import valid_home
        if not valid_home(cfg['codex_home']):raise ValueError('Укажите безопасный CODEX_HOME с локальной авторизацией.')


def t3_action(mode):
    import t3_host
    if mode=='save-host':
        cfg=json.load(sys.stdin)
        t3_host.save_desktop(cfg['client'])
        from shortcut import sync
        sync('t3')
        return 'Путь T3 Code сохранён.'
    if mode=='check-host':
        t3_host.check_session()
        return 'Проверены выбранные маршруты T3 и ограничения сети.'
    if mode=='launch-host':
        t3_host.resolve_desktop()
        t3_host.active_routes()
        if sys.platform!='darwin':raise ValueError('Нативный запуск T3 для macOS доступен только на Mac.')
        if running('t3'):raise ValueError('T3 уже запущен.')
        subprocess.Popen([sys.executable,'-E','-s','-B',str(ROOT/'t3_host.py')],start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return 'Запрошен изолированный запуск T3. Выполняется проверка сети и профилей.'
    raise ValueError('Неизвестный режим T3.')


def main():
    mode=sys.argv[1]
    # Compatibility only; new sandboxed preflight imports no settings at all.
    if mode=='probe':
        if len(sys.argv)!=4 or not re.fullmatch('[A-Z]{2}',sys.argv[3]):raise ValueError('Некорректная страна проверки.')
        return probe(profile_port(PROFILE),sys.argv[3])
    guard=updater.lease()
    if not guard:raise ValueError('Идёт обновление.')
    if PROFILE=='t3':return t3_action(mode)
    base=profile_kind(PROFILE)
    if mode not in ('save','appearance','check','launch','session','launch-desktop','session-desktop') or (mode.endswith('-desktop') and base!='claude'):
        raise ValueError('Неизвестный режим.')
    desktop=mode.endswith('-desktop')
    import route_guard
    from service import revision
    with ExitStack() as stack:
        # Lock parent and selected child profiles for the entire session. A GUI
        # save cannot switch an active agent to a new broker on the same port.
        mapping=selection(PROFILE) if PROFILE in HOSTS else {}
        if mode in ('save','appearance','session','session-desktop'):
            names={PROFILE}
            if mode=='save' and base in KINDS:names.update(HOSTS)
            if mode in ('session','session-desktop'):names.update(mapping.values())
            for name in sorted(names):acquire(stack,name)
            if PROFILE in HOSTS and selection(PROFILE)!=mapping:raise ValueError('Выбор маршрутов изменился; повторите запуск.')
        if mode=='save':
            original=sys.stdin
            draft=json.load(original);validate(draft['config']);validate_paths(draft['config'],PROFILE)
            try:
                sys.stdin=io.StringIO(json.dumps(draft))
                cfg=route_guard.save()
            finally:sys.stdin=original
        else:cfg=read()
        route_guard.require(cfg);validate(cfg);validate_paths(cfg,PROFILE)
        if mode in ('save','appearance'):
            from shortcut import sync
            sync(PROFILE,cfg['country'])
            if base=='claude':sync(PROFILE,cfg['country'],desktop=True)
            note=''
            if PROFILE=='antigravity':
                import localize
                note=localize.apply(len(sys.argv)>3 and sys.argv[3]=='ru')
            ensure(PROFILE)
            return 'Настройки и ярлык сохранены. '+note
        ensure(PROFILE)
        port=profile_port(PROFILE)
        routes=json.loads(snapshot(PROFILE)) if PROFILE in HOSTS else {}
        if any(row['profile']!=mapping[key] for key,row in routes.items()):raise ValueError('Выбор маршрутов изменился.')
        for row in routes.values():ensure(row['profile'])
        jail=['/usr/bin/sandbox-exec','-p',policy(PROFILE,routes=routes,accounts=(cfg.get('codex_home',''),))]
        preflight=[profile_route(PROFILE,cfg)]
        # T3 separately uses 3 agents. Herdr/ZCode has own route plus up to 3 configured agents.
        preflight.extend({'port':r['port'],'country':r['country'],'token':r['token']} for r in routes.values())
        check=run_preflight(jail,preflight)
        if mode=='check':return check
        if mode in ('launch','launch-desktop'):
            if running(PROFILE):raise ValueError('Приложение уже запущено.')
            if desktop:desktop_executable(profile=PROFILE)
            else:executable(PROFILE)
            cmd=[sys.executable,'-B',__file__,'session-desktop' if desktop else 'session',PROFILE]
            if base in TERMINALS and not desktop:
                script=STATE/(CLIENTS[base]+' Bubble.command')
                if script.is_symlink():raise ValueError('Недопустимый путь запуска.')
                script.write_text('#!/bin/bash\nexec '+shlex.join(cmd)+'\n')
                script.chmod(0o700)
                subprocess.run(['/usr/bin/open','-a','Terminal',script],check=True)
            else:
                subprocess.Popen(cmd,start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return 'Страна подтверждена. Запуск запрошен.'
        client_root=migrate_legacy(PROFILE,STATE,HOME)
        # Host routes get separate writable authentication roots before the guest starts.
        for row in routes.values():migrate_legacy(row['profile'],profile_paths(row['profile'])[0],HOME)
        url='http://127.0.0.1:'+str(port)
        env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
        env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,http_proxy=url,https_proxy=url,all_proxy=url,
                   NODE_USE_ENV_PROXY='1',NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1',TZ=cfg['zone'],LANG=cfg['language'].replace('-','_')+'.UTF-8')
        exe=desktop_executable(profile=PROFILE) if desktop else executable(PROFILE)
        if PROFILE=='antigravity':
            from localize import localized,installed
            if installed():exe=localized()
        args=[exe]
        if PROFILE in HOSTS:inject(env,json.dumps(routes,separators=(',',':')))
        if PROFILE in ('herdr','herdrcli'):
            for key in list(env):
                if key.startswith(('HERDR_','HC_')):env.pop(key,None)
            env.update(HC_SESSION='bubblezip',HERDR_APP_HOME=str(client_root/'config'),HERDR_APP_NO_UPDATE='1')
        if PROFILE=='herdrcli':args.extend(['--session','bubblezip'])
        if PROFILE=='zcodecli' and exe.suffix=='.cjs':
            import shutil
            node=shutil.which('node') or next((p for p in ('/opt/homebrew/bin/node','/usr/local/bin/node') if os.access(p,os.X_OK)),None)
            if not node:raise ValueError('Для запуска zcode.cjs нужен Node.js.')
            args=node_args(node,exe,jail)
        if desktop or (base not in TERMINALS and PROFILE!='herdr'):
            folder=private_directory(client_root/('desktop-app' if desktop else 'app'))
            args+=['--lang='+cfg['language'],'--proxy-server='+url,'--disable-quic','--user-data-dir='+str(folder)]
        env=environment(PROFILE,base,client_root,cfg,env,desktop=desktop,cli=(base in TERMINALS and not desktop))
        # Revalidate snapshot after preflight before exec while profile locks are held.
        if token(revision(PROFILE) or b'')!=preflight[0]['token']:raise ValueError('Маршрут изменился после проверки.')
        subprocess.run([*jail,*args],cwd=HOME,env=env,check=True)
        return ''

if __name__=='__main__':
    try:print(main(),flush=True)
    except Exception as e:
        msg=str(e) if isinstance(e,ValueError) else 'Не удалось запустить Bubble. Проверьте клиент, службу и сеть.'
        print(msg,flush=True)
        if '--shortcut' in sys.argv or sys.argv[1] in ('session','session-desktop'):
            subprocess.run(['/usr/bin/osascript','-e','on run argv','-e','display dialog (item 1 of argv) buttons {"OK"}','-e','end run',msg])
        sys.exit(1)
