#!/usr/bin/env python3
import asyncio, shutil
from warnings_log import warn
from installation import executable,launch_args
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import socket
import signal
import secrets
import select
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
from settings import STATE, PROFILE, KIND, TERMINALS, SUBSCRIPTIONS, custom_root, custom_ids
from connection import adapter, dns_args
SECRET = STATE / 'proxy'
from settings import read, validate
import route_guard
cfg = (json.loads(os.environ.pop('BUBBLE_T3_SETTINGS')) if sys.argv[1:3] == ['inside','t3'] else read())
if sys.argv[1:3] == ['inside','inspect']:
    cfg['doh'] = os.environ.pop('BUBBLE_INSPECT_DOH')
validate(cfg)
PROXY_DNS = cfg.get("doh") == ""
COUNTRY, ZONE, LANGUAGE = cfg['country'],cfg['zone'],cfg['language']

from relay_transport import credentials, relay

def route_ready(control=None):
    try:
        country, ip_hash = route_guard.probe()
        if control is not None:
            control.sendall((country + ip_hash).encode('ascii'))
            if control.recv(1) != b'Y':
                raise route_guard.Blocked('Проверка маршрута BubbleZip не пройдена.')
        else:
            route_guard.record(PROFILE, os.environ['BUBBLE_ROUTE_ID'], country, ip_hash)
        return True
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        reason = str(error) if isinstance(error, route_guard.Blocked) else 'Не удалось проверить туннель.'
        print(reason, file=sys.stderr)
        warn(reason)
        return False


def stop_session_process(name, timeout, profile=None):
    """Only processes in our private Bubble and D-Bus session."""
    address = os.environ.get('DBUS_SESSION_BUS_ADDRESS')
    if not address or not Path('/run/bubble.sock').is_socket():
        return
    bus = os.fsencode('DBUS_SESSION_BUS_ADDRESS=' + address)
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if (proc / 'comm').read_text().strip() != name[:15]:
                continue
            fd = os.pidfd_open(int(proc.name))
            try:
                if (proc / 'exe').resolve().name != name:
                    continue
                if not (proc / 'ns/net').samefile('/proc/self/ns/net'):
                    continue
                if not profile and bus not in (proc / 'environ').read_bytes().split(b'\0'):
                    continue
                if profile:
                    args = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').split()
                    if os.fsencode('--user-data-dir=' + str(profile)) not in args or any(
                            arg.startswith(b'--type=') for arg in args):
                        continue
                signal.pidfd_send_signal(fd, signal.SIGTERM)
                if not select.select([fd], [], [], timeout)[0]:
                    warn(f'{name} shutdown timed out')
            finally:
                os.close(fd)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue


def desktop_session(command):
    # Keep the private bus alive while clients release their Wayland objects.
    try:
        return subprocess.call(command)
    finally:
        stop_session_process('chromium', 2, STATE / 'browser')
        # Stop the broker first so it cannot reactivate the backend on exit.
        stop_session_process('xdg-desktop-portal', 0.8)
        stop_session_process('xdg-desktop-portal-hyprland', 0.6)


def client_command(desktop=False):
    if desktop:
        if KIND!='claude':raise ValueError('Claude Desktop profile required')
        from installation import desktop_executable
        return [str(desktop_executable()),'--lang='+LANGUAGE,'--ozone-platform='+('wayland' if os.environ.get('WAYLAND_DISPLAY') else 'x11'),'--user-data-dir='+str(STATE/'desktop-app')]
    if KIND in TERMINALS:
        terminal=next((x for x in ('foot','kitty','alacritty','xterm') if shutil.which(x) and (x!='foot' or os.environ.get('WAYLAND_DISPLAY'))),None)
        if terminal is None:
            sys.exit('Install foot, kitty or alacritty')
        command=[terminal] + (['-e'] if terminal in ('alacritty','xterm') else []) + launch_args(KIND,executable())
    else:
        binary=executable()
        # Sandbox launchers own their user-data directory inside the nested home.
        from sandbox_scope import limits
        if KIND=='chatgpt' and ((binary.parent==HOME/'.local/bin' and binary.name.startswith('chatgpt-')) or limits(binary)):
            return [str(binary)]
        command=[str(binary), '--lang='+LANGUAGE, '--ozone-platform='+os.environ.get('ELECTRON_OZONE_PLATFORM_HINT','wayland'),
                 '--user-data-dir='+str(STATE/'app')]
    return command


def serve_clicks(control, dns):
    app = None
    control.sendall(b'W')
    control.settimeout(0.5)
    while app is None or app.poll() is None:
        try:
            request = control.recv(1)
        except socket.timeout:
            continue
        if request not in (b'A', b'P'):
            return 1
        if (dns is not None and dns.poll() is not None) or not route_ready():
            control.sendall(b'N' if app else b'F')
            continue
        if request == b'A' and app is None:
            command=client_command()
            app = subprocess.Popen(['setpriv', '--no-new-privs', '--inh-caps=-all',
                                    '--ambient-caps=-all', 'dbus-run-session', '--',
                                    sys.executable, str(ROOT/'bubble.py'), 'desktop-session',
                                    *command])
        control.sendall(b'Y')
    return app.returncode


def notify(message):
    try:
        subprocess.run(['notify-send', 'BubbleZip', message], timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        warn(message)


async def handle_clicks(control, requested, running):
    from updater import lease
    active_guard=None
    control.settimeout(18)
    while True:
        await requested.wait()
        requested.clear()
        if active_guard is None:
            active_guard=lease()
            if not active_guard:
                running.clear()
                await asyncio.to_thread(notify,'Идёт обновление BubbleZip. Запуск временно закрыт.')
                continue
        probe = not running.is_set()
        try:
            control.sendall(b'P' if probe else b'A')
            reply = await asyncio.to_thread(control.recv, 1)
        except OSError:
            reply = b''
        if probe and not running.is_set():
            active_guard.close()
            active_guard=None
        status = COUNTRY+' verified' if reply == b'Y' else COUNTRY+' check failed'
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            address = os.environ['NOTIFY_SOCKET']
            channel.sendto(b'STATUS=' + status.encode(), address if not address.startswith('@') else chr(0)+address[1:])
        if reply == b'Y':
            await asyncio.to_thread(notify, f'Bubble работает. Страна выхода подтверждена ({COUNTRY}).')
        else:
            warn('Bubble country check failed')
            await asyncio.to_thread(notify, 'Проверка Bubble не пройдена. Проверьте страну и внешний IP в BubbleZip.')
            if reply != b'N':
                return 1


def inside():
    with socket.socket(socket.AF_UNIX) as control:
        control.connect('/run/bubble.sock')
        with open('/dev/net/tun', 'r+b', buffering=0) as tun:
            fcntl.ioctl(tun, 0x400454ca, struct.pack('16sH', b'bubble0', 0x0001))
            for args in ('link set lo up', 'addr add 10.77.0.2/24 dev bubble0',
                         'link set bubble0 up', 'route add default dev bubble0'):
                subprocess.run(['ip', *args.split()], check=True)
            request = b'T'
            if sys.argv[2] == 't3':
                request += os.environ.pop('BUBBLE_T3_ID').encode('ascii')
            socket.send_fds(control, [request], [tun.fileno()])
            if control.recv(1) != b'Y':
                sys.exit(1)
        dns = None
        if not PROXY_DNS:
            dns = subprocess.Popen(['setpriv','--no-new-privs','--inh-caps=+net_bind_service','--ambient-caps=+net_bind_service',str(ROOT/'.dns/dnsproxy'), '-l', '127.0.0.1',
                                    *dns_args(cfg.get('doh')), '--cache', '--ipv6-disabled'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if dns.poll() is not None:
                    warn('DoH resolver exited during startup')
                    sys.exit('DoH failed')
                with socket.socket() as test:
                    if test.connect_ex(('127.0.0.1', 53)) == 0:
                        break
                time.sleep(0.03)
            else:
                warn('DoH resolver startup timeout')
                sys.exit('DoH timeout')
        if sys.argv[2] == 'standby':
            sys.exit(serve_clicks(control,dns))
        if sys.argv[2] == 'inspect':
            print(json.dumps(route_guard.probe()), flush=True)
            return
        if ((dns is not None and dns.poll() is not None)
                or not route_ready(control if sys.argv[2] == 't3' else None)):
            sys.exit('BubbleZip: launch blocked')
        if sys.argv[2] not in ('cli','t3'): print('HTTPS country: '+COUNTRY, flush=True)
        if sys.argv[2] == 'check':
            trace = subprocess.check_output(['curl','-q','-fsS','--max-time','15','https://1.1.1.1/cdn-cgi/trace'])
            print([v for v in trace.splitlines() if v.startswith((b'colo=',b'loc='))],flush=True)
            if not Path('/etc/localtime').samefile('/usr/share/zoneinfo/'+ZONE):
                sys.exit('Unexpected local timezone')
            subprocess.run(['env', '-u', 'TZ', 'date', '+%F %T %z'], check=True)
            curl = ['curl','-q','-fsS','--noproxy','*','--max-time','15']
            control.sendall(b'K')
            if control.recv(1) != b'K':
                sys.exit(1)
            for url in ['https://1.1.1.1/', 'https://[2606:4700:4700::1111]/']:
                if subprocess.run(curl + ['-o','/dev/null',url], stderr=subprocess.DEVNULL).returncode == 0:
                    sys.exit('Unexpected direct access')
            subprocess.run(['ip','route'],check=True)
            print('Tunnel stopped. IPv4/IPv6 blocked.')
            return
    command = sys.argv[3:]
    if sys.argv[2] in ('app', 'browser'):
        command = [sys.executable, str(ROOT/'bubble.py'), 'desktop-session', *command]
    os.execvp('setpriv', ['setpriv','--no-new-privs','--inh-caps=-all','--ambient-caps=-all',
                          'dbus-run-session','--', *command])


def receive(server):
    control, _ = server.accept()
    control.settimeout(8)
    _, fds, _, _ = socket.recv_fds(control, 1, 1)
    return control, fds[0]


def belongs_to_session(pid, root_pid):
    while pid > 1:
        if pid == root_pid:
            return True
        try:
            status = Path(f'/proc/{pid}/stat').read_text()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            return False
        pid = int(status.rsplit(')', 1)[1].split()[1])
    return False


async def wait_for_windows(child):
    # Hyprland reports host PIDs even for clients inside the PID namespace.
    endpoint = (Path(os.environ['XDG_RUNTIME_DIR']) / 'hypr' /
                os.environ['HYPRLAND_INSTANCE_SIGNATURE'] / '.socket2.sock')
    reader, writer = await asyncio.open_unix_connection(str(endpoint))
    exited = asyncio.create_task(child.wait())
    seen = False
    try:
        while not exited.done():
            query = await asyncio.create_subprocess_exec(
                'hyprctl', '-j', 'clients', stdout=asyncio.subprocess.PIPE)
            output, _ = await query.communicate()
            if query.returncode:
                raise RuntimeError('Hyprland window list unavailable')
            windows = [window for window in json.loads(output)
                       if window['mapped'] and window['initialClass'].lower() == 'antigravity'
                       and belongs_to_session(window['pid'], child.pid)]
            if windows:
                seen = True
            elif seen:
                # Allow Electron to flush state before the namespace is reaped.
                await asyncio.wait([exited], timeout=5)
                return 0
            while True:
                event = asyncio.create_task(reader.readline())
                await asyncio.wait([event, exited], return_when=asyncio.FIRST_COMPLETED)
                if exited.done():
                    event.cancel()
                    return exited.result()
                line = event.result()
                if not line:
                    raise RuntimeError('Hyprland disconnected')
                if line.startswith((b'openwindow>>', b'closewindow>>')):
                    break
        return exited.result()
    finally:
        writer.close()
        await writer.wait_closed()


def timezone_mount(etc):
    help_text=subprocess.check_output(['bwrap','--help'],stderr=subprocess.STDOUT)
    # A nested user namespace can reject overlayfs even when the binary
    # advertises it. Use the existing read-only zone mount in that case.
    uid_map=Path('/proc/self/uid_map').read_text().split()
    if b'--ro-overlay' in help_text and uid_map==['0','0','4294967295']:
        return ['--overlay-src','/etc','--overlay-src',str(etc),'--ro-overlay','/etc']
    return ['--ro-bind','/usr/share/zoneinfo/'+ZONE,os.path.realpath('/etc/localtime')]


async def launch(mode, folder):
    global SECRET, PROXY_DNS
    from settings import write
    snapshot = folder / 'profile'
    if mode == 'inspect':
        data = json.load(sys.stdin)
        line = data['line']
        os.environ['BUBBLE_INSPECT_DOH'] = data['doh']
        PROXY_DNS = data['doh'] == ''
        SECRET = snapshot
    else:
        line = SECRET.read_text().strip().splitlines()[-1]
        key = route_guard.identity(line)
        if mode != 'standby':
            route_guard.require(PROFILE, key, COUNTRY)
        os.environ['BUBBLE_ROUTE_ID'] = key
    write(snapshot, line)
    with adapter(snapshot, credentials) as proxy:
        return await connected(mode,folder,proxy)

def mask_other_profiles(args,state,secret):
    # Mask entire unrelated profile directories, not only currently existing
    # proxy files. A profile configured later must remain invisible to this
    # namespace even when settings are atomically replaced on the host.
    from settings import profile_paths
    from profile_catalog import initialize
    control=initialize()
    args.extend(['--ro-bind',str(control),str(control)])
    root=custom_root()
    if root.is_symlink():raise ValueError('Недопустимый каталог профилей.')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    args.extend(['--tmpfs',str(root)])
    known={profile_paths(p)[0] for p in route_guard.PROFILES} | {
        HOME/'.local/share/antigravity-bubble',HOME/'.local/share/bubblezip'}
    known.update(d for d in (HOME/'.local/share').glob('bubblezip-*') if (d/'proxy').is_file())
    # Only profile directories, never unrelated T3 app/configuration state.
    for other in sorted(known-{state},key=str):
        if other.is_symlink():raise ValueError('Недопустимая ссылка на профиль BubbleZip.')
        other.mkdir(mode=0o700,parents=True,exist_ok=True)
        args.extend(['--tmpfs',str(other),'--remount-ro',str(other)])
    # The current profile is protected separately with a stable overlay.


def mask_current_profile(args,state,folder,config):
    """View only an immutable settings snapshot + explicitly required app data.

    The proxy and any future raw profile files stay outside this mount. This is
    not a general filesystem sandbox: user project access remains available.
    """
    if state.is_symlink():raise ValueError('Недопустимая ссылка на профиль BubbleZip.')
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    snapshot=folder/'settings-view.json'
    from settings import write
    view={k:config[k] for k in ('country','zone','language','doh','client','agent_cli','desktop_client') if k in config}
    write(snapshot,json.dumps(view))
    args.extend(['--tmpfs',str(state),'--ro-bind',str(snapshot),str(state/'settings.json')])
    writable=('app','browser','config','cache','codex','data','desktop-config','desktop-cache','desktop-data','desktop-claude','desktop-app')
    readable=('locales','cli')
    for name in (*writable,*readable):
        d=state/name
        if d.is_symlink():raise ValueError('Недопустимая ссылка в данных профиля BubbleZip.')
        d.mkdir(mode=0o700,parents=True,exist_ok=True)
        args.extend(['--ro-bind' if name in readable else '--bind',str(d),str(d)])
    # Republish only a selected executable under otherwise hidden profile data.
    for key in ('client','agent_cli','desktop_client'):
        value=config.get(key)
        if not value:continue
        selected=Path(value)
        if selected.is_absolute() and selected.is_relative_to(state) and selected.is_file() and os.access(selected,os.X_OK):
            rel=selected.relative_to(state)
            if rel.parts[0] in ('proxy','settings.json'):raise ValueError('Недопустимый путь приложения.')
            if rel.parts[0] not in writable+readable:args.extend(['--ro-bind',str(selected),str(selected)])
    args.extend(['--remount-ro',str(state)])


async def connected(mode,folder,proxy):
    token = secrets.token_hex(24)
    server = await asyncio.start_server(lambda r,w: relay(r,w,proxy,token), '127.0.0.1', 0)
    port = server.sockets[0].getsockname()[1]
    path = folder / 'control'
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(1)
    listener.settimeout(8)
    etc = folder / 'etc'
    etc.mkdir()
    (etc / 'localtime').symlink_to('/usr/share/zoneinfo/'+ZONE)
    args = ['bwrap','--die-with-parent','--unshare-user','--unshare-net','--unshare-pid',
            '--cap-add','CAP_NET_ADMIN','--cap-add','CAP_NET_BIND_SERVICE','--bind','/','/','--proc','/proc','--dev-bind','/dev','/dev',
            '--dev-bind','/dev/net/tun','/dev/net/tun','--tmpfs','/tmp','--tmpfs','/var/tmp','--tmpfs','/run',
            *([] if mode in ('inspect','cli') else timezone_mount(etc)),
            '--ro-bind',str(path),'/run/bubble.sock','--ro-bind',str(ROOT/('resolv-proxy.conf' if PROXY_DNS else 'resolv.conf')),os.path.realpath('/etc/resolv.conf'),
            '--ro-bind',str(ROOT/'nsswitch.conf'),'/etc/nsswitch.conf',
            '--chdir',os.getcwd() if mode == 'cli' else str(HOME)]
    env = {k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy') and
           k not in ('DISPLAY','DBUS_SESSION_BUS_ADDRESS','SSH_AUTH_SOCK')}
    env.pop('NOTIFY_SOCKET', None)
    env['BUBBLE_DATA']=str(STATE)
    # Hide every feed, including ones saved after this standby was created.
    SUBSCRIPTIONS.mkdir(mode=0o700,parents=True,exist_ok=True)
    args.extend(['--tmpfs',str(SUBSCRIPTIONS)])
    mask_other_profiles(args,STATE,SECRET)
    mask_current_profile(args,STATE,folder,cfg)
    args.extend(['--remount-ro',str(custom_root())])
    claude_desktop=KIND=='claude' and mode=='app' and sys.argv[2:3]==['claude-desktop']
    if claude_desktop:
        runtime=Path(env.get('XDG_RUNTIME_DIR',''));display=env.get('WAYLAND_DISPLAY','')
        if not runtime.is_absolute() or not display or Path(display).name!=display or not (runtime/display).is_socket():
            raise ValueError('Для изолированного Claude Desktop требуется локальная Wayland-сессия.')
        env.update(XDG_CONFIG_HOME=str(STATE/'desktop-config'),XDG_CACHE_HOME=str(STATE/'desktop-cache'),XDG_DATA_HOME=str(STATE/'desktop-data'),CLAUDE_CONFIG_DIR=str(STATE/'desktop-claude'))
        for name in ('desktop-config','desktop-cache','desktop-data','desktop-claude','desktop-app'):
            (STATE/name).mkdir(mode=0o700,exist_ok=True)
        for key in ('ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','CLAUDE_CODE_OAUTH_TOKEN'):
            env.pop(key,None)
    if KIND=='chatgpt' and mode in ('app','standby','browser'):
        env.update(XDG_CONFIG_HOME=str(STATE/'config'),XDG_CACHE_HOME=str(STATE/'cache'),
                   CODEX_HOME=str(STATE/'codex'),XDG_DATA_HOME=str(STATE/'data'))
        for name in ('config','cache','codex','data','app'):
            (STATE/name).mkdir(mode=0o700,exist_ok=True)
        for key in ('OPENAI_API_KEY','CODEX_API_KEY','CODEX_CLI_PATH','CODEX_APP_SERVER_URL'):
            env.pop(key,None)
    if KIND in ('claude','chatgpt'):
        args.extend(['--unshare-ipc','--tmpfs','/dev/shm'])
        for key in ('SSH_AGENT_PID','TMUX','STY','DOCKER_HOST','GPG_AGENT_INFO','DBUS_STARTER_ADDRESS','HYPRLAND_INSTANCE_SIGNATURE'):
            env.pop(key,None)
        env['PATH']=str(HOME/'.local/bin')+':/usr/bin:/bin:'+env.get('PATH','')

    loc = LANGUAGE.replace('-','_')
    env.update(TZ=ZONE, LANG=loc+'.UTF-8', LC_ALL=loc+'.UTF-8',
               LANGUAGE=loc+':'+loc[:2], BUBBLE_LANGUAGE=LANGUAGE,
               LOCPATH=str(STATE/'locales'))
    # Chromium chooses its Intl locale from the available UI resource packs.
    locales = Path('/usr/lib/chromium/locales')
    if LANGUAGE == 'en-SG' and (locales/'en-GB.pak').is_file() and not (locales/'en-SG.pak').exists():
        args.extend(['--tmpfs', str(locales)])
        for pack in locales.glob('*.pak'):
            args.extend(['--ro-bind', str(pack), str(pack)])
            if pack.name.startswith('en-GB'):
                alias = pack.with_name(pack.name.replace('en-GB', 'en-SG'))
                args.extend(['--ro-bind', str(pack), str(alias)])
        args.extend(['--remount-ro', str(locales)])
    command = []
    if mode == 'cli':
        command = sys.argv[2:]
        args.extend(['--perms','0700','--dir',env['XDG_RUNTIME_DIR']])
        for key in ('WAYLAND_DISPLAY','BROWSER','HYPRLAND_INSTANCE_SIGNATURE'):
            env.pop(key,None)
    elif mode not in ('check','inspect'):
        runtime = Path(env['XDG_RUNTIME_DIR'])
        # No PipeWire screen capture in Bubble. Keep the host's file chooser.
        backend = '/usr/share/xdg-desktop-portal/portals/hyprland.portal'
        if Path(backend).is_file():
            args.extend(['--ro-bind', '/dev/null', backend])
        args.extend(['--perms','0700','--dir',str(runtime),
                     '--ro-bind',str(ROOT/'browser.sh'),'/usr/bin/xdg-open'])
        env.update(BROWSER=str(ROOT/'browser.sh'))
        if env.get('WAYLAND_DISPLAY'):
            display=runtime/env['WAYLAND_DISPLAY']
            args.extend(['--bind',str(display),str(runtime/display.name)])
            env.update(WAYLAND_DISPLAY=display.name,ELECTRON_OZONE_PLATFORM_HINT='wayland')
        else:
            import re
            display=os.environ.get('DISPLAY','')
            match=re.fullmatch(r':([0-9]+)(?:[.][0-9]+)?',display)
            if not match:
                raise RuntimeError('Local X11 or Wayland required')
            endpoint='/tmp/.X11-unix/X'+match[1]
            args.extend(['--ro-bind',endpoint,endpoint])
            auth=os.environ.get('XAUTHORITY') or str(HOME/'.Xauthority')
            if Path(auth).is_file():
                args.extend(['--ro-bind',auth,'/run/bubble.xauth'])
                env['XAUTHORITY']='/run/bubble.xauth'
            env.update(DISPLAY=display,ELECTRON_OZONE_PLATFORM_HINT='x11')
        if KIND!='claude' and mode in ('app', 'standby'):
            pulse = runtime / 'pulse' / 'native'
            args.extend(['--ro-bind-try', str(pulse), str(pulse)])
        if mode == 'app':
            command = client_command(desktop=claude_desktop)
    args.extend(['--ro-bind',str(ROOT),str(ROOT)])
    args += [sys.executable,__file__,'inside',mode,*command]
    return await run_session(mode, args, env, listener, server, port, token)


async def run_session(mode, args, env, listener, server, port, token):
    child = await asyncio.create_subprocess_exec(*args,env=env)
    tunnel = None
    try:
        control, fd = await asyncio.to_thread(receive,listener)
        listener.close()
        try:
            tunnel = await asyncio.create_subprocess_exec(sys.executable,str(ROOT/'tunnel.py'),
                '--proxy',f'socks5://127.0.0.1:{port}','--tun-fd',str(fd),'--dns','virtual' if PROXY_DNS else 'direct',
                '--verbosity','error',pass_fds=(fd,), env=dict(os.environ,BUBBLE_TOKEN=token))
        finally:
            os.close(fd)
        def tunnel_done(task):
            if not task.cancelled() and mode != 'check' and child.returncode is None:
                warn('Tunnel stopped during session')
        watcher = asyncio.create_task(tunnel.wait())
        watcher.add_done_callback(tunnel_done)
        control.sendall(b'Y')
        if mode == 'check':
            control.settimeout(45)
            if await asyncio.to_thread(control.recv,1) == b'K':
                tunnel.kill()
                await tunnel.wait()
                control.sendall(b'K')
        if mode == 'standby':
            control.settimeout(10)
            if await asyncio.to_thread(control.recv, 1) != b'W':
                raise RuntimeError('Bubble startup failed')
            requested = asyncio.Event()
            running = asyncio.Event()
            def open_app():
                running.set()
                requested.set()
            loop = asyncio.get_running_loop()
            loop.add_signal_handler(signal.SIGUSR1, open_app)
            loop.add_signal_handler(signal.SIGUSR2, requested.set)
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
                address = os.environ['NOTIFY_SOCKET']
                channel.connect(address if not address.startswith('@') else chr(0)+address[1:])
                channel.sendall(b'READY=1')
            clicks = asyncio.create_task(handle_clicks(control, requested, running))
            session = asyncio.create_task(wait_for_windows(child) if KIND=='antigravity' and os.environ.get(
                'HYPRLAND_INSTANCE_SIGNATURE') else child.wait())
            done, _ = await asyncio.wait([clicks, session, watcher], return_when=asyncio.FIRST_COMPLETED)
            if session in done:
                status = session.result()
                if status:
                    notify('Сеанс Bubble завершился с ошибкой. Повторите запуск.')
                return status
            if watcher in done:
                notify('Туннель Bubble остановлен. Сеть заблокирована.')
                if not running.is_set():
                    return 1
                await asyncio.wait([session, clicks], return_when=asyncio.FIRST_COMPLETED)
                return 1
            return clicks.result()
        if mode == 'app' and KIND == 'antigravity' and os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
            return await wait_for_windows(child)
        return await child.wait()
    finally:
        server.close()
        for proc in (child,tunnel):
            if proc and proc.returncode is None:
                proc.kill()
                await proc.wait()


if __name__ == '__main__':
    os.umask(0o077)
    if PROFILE in ('herdr','herdrcli'):
        sys.exit('Herdr запускается только в локальном режиме через herdr_host.py.')
    if sys.argv[1] == 'desktop-session':
        sys.exit(desktop_session(sys.argv[2:]))
    if sys.argv[1] == 'inside':
        inside()
    else:
        desktop_guard=update_guard=None
        if KIND=='claude' and sys.argv[1:3]==['app','claude-desktop']:
            from installation import desktop_lock
            from updater import lease
            update_guard=lease();desktop_guard=desktop_lock() if update_guard else None
            if not desktop_guard:sys.exit('BubbleZip: Claude Desktop launch blocked (update or profile busy)')
            # Re-read while holding the profile lock: the config may have been
            # atomically saved between module import and acquisition.
            cfg=read();validate(cfg);PROXY_DNS=cfg.get('doh')==''
            COUNTRY,ZONE,LANGUAGE=cfg['country'],cfg['zone'],cfg['language']
        with tempfile.TemporaryDirectory(dir=os.environ.get('XDG_RUNTIME_DIR','/tmp')) as folder:
            sys.exit(asyncio.run(launch(sys.argv[1],Path(folder))))
