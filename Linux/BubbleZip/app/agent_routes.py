"""Host end of child agent tunnels. Accept only TUN descriptors, never commands or host sockets."""
import asyncio
from contextlib import asynccontextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import socket
import stat
import struct
import sys

from settings import ROOT as PANEL, HOME
from relay_transport import credentials, relay
import route_guard as guard
from settings import profile_paths, read, validate, profile_kind
from connection import adapter


def cli_path(profile, cfg):
    return cfg.get('client' if profile_kind(profile)=='claude' else 'agent_cli') or ''


class Snapshot:
    def __init__(self, profile):
        self.state = profile_paths(profile)[0]
        secret = self.state / 'proxy'
        if not secret.is_file() or not secret.stat().st_size:
            raise guard.Blocked('Нет прокси. Сначала сохраните его в BubbleZip.')
        self.line = secret.read_text().strip().splitlines()[-1]
        self.key = guard.identity(self.line)
        cfg = read(self.state)
        validate(cfg)
        guard.require(profile, self.key, cfg['country'])
        self.cfg = {k: cfg[k] for k in ('country', 'zone', 'language', 'doh') if k in cfg}
        selected = cli_path(profile,cfg)
        if profile_kind(profile)!=profile and not selected:
            raise guard.Blocked('Для дополнительного профиля укажите отдельный путь CLI; автоматический выбор запрещён.')
        if selected and (not os.path.isabs(selected) or not os.path.isfile(selected) or not os.access(selected,os.X_OK)):
            raise guard.Blocked('Выбранный файл агента недоступен. Проверьте путь в BubbleZip.')
        if profile_kind(profile)=='claude' and selected:
            from installation import valid_binary
            if not valid_binary('claude',Path(selected)):
                raise guard.Blocked('Для Claude Code CLI выбран файл Claude Desktop.')
        self.cfg['agent_cli'] = selected
        self.signature = guard.digest(profile + '\0' + self.line + json.dumps(self.cfg, sort_keys=True))

    def read_text(self):
        return self.line


def read_request(conn):
    conn.settimeout(6)
    message, fds, flags, _ = socket.recv_fds(conn, 65, 1, socket.MSG_CMSG_CLOEXEC)
    if message == b'?' and not fds:
        return None, None
    try:
        if flags & socket.MSG_CTRUNC or len(fds) != 1 or message[:1] != b'T':
            raise ValueError
        fd = fds[0]
        device = os.fstat(fd)
        if not stat.S_ISCHR(device.st_mode) or device.st_rdev != os.stat('/dev/net/tun').st_rdev:
            raise ValueError
        # TUNGETIFF. Reject regular files, network sockets and unrelated devices.
        iface = fcntl.ioctl(fd, 0x800454d2, bytes(40))
        if iface[:16].split(b'\0')[0] != b'bubble0':
            raise ValueError
        return fd, message[1:].decode('ascii')
    except BaseException:
        for fd in fds:
            os.close(fd)
        raise


async def watch_peer(pidfd, profile, snapshot):
    loop = asyncio.get_running_loop()
    gone = asyncio.Event()
    loop.add_reader(pidfd, gone.set)
    try:
        while not gone.is_set():
            try:
                await asyncio.wait_for(gone.wait(), 1)
            except asyncio.TimeoutError:
                # A changed profile must never silently move a live agent to another exit.
                if Snapshot(profile).signature != snapshot.signature:
                    break
    finally:
        loop.remove_reader(pidfd)


async def serve_tunnel(conn, profile, snapshot, pidfd, fd):
    token = secrets.token_hex(24)
    with adapter(snapshot, credentials) as proxy:
        # Keep relay tasks alive until the provider closes or the tunnel is revoked.
        streams = set()
        def accept(reader, writer):
            task = asyncio.create_task(relay(reader, writer, proxy, token))
            streams.add(task)
            task.add_done_callback(streams.discard)
        server = await asyncio.start_server(accept, '127.0.0.1', 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            child = await asyncio.create_subprocess_exec(
                sys.executable, '-I', '-B', PANEL/'tunnel.py',
                '--proxy', f'socks5://127.0.0.1:{port}', '--tun-fd', str(fd),
                '--dns', 'virtual' if snapshot.cfg.get('doh') == '' else 'direct',
                '--verbosity', 'error', pass_fds=(fd,), env=dict(os.environ, BUBBLE_TOKEN=token),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL)
            peer = asyncio.create_task(watch_peer(pidfd, profile, snapshot))
            stopped = asyncio.create_task(child.wait())
            try:
                conn.setblocking(False)
                loop = asyncio.get_running_loop()
                await loop.sock_sendall(conn, b'Y')
                async def receive_report():
                    data = bytearray()
                    while len(data) < 66:
                        part = await loop.sock_recv(conn, 66 - len(data))
                        if not part:
                            raise ConnectionError
                        data.extend(part)
                    return data
                report = await asyncio.wait_for(receive_report(), 22)
                if stopped.done() or peer.done() or Snapshot(profile).signature != snapshot.signature:
                    return
                guard.record(profile, snapshot.key, report[:2].decode(), report[2:].decode())
                await loop.sock_sendall(conn, b'Y')
                conn.close()
                await asyncio.wait((peer, stopped), return_when=asyncio.FIRST_COMPLETED)
            finally:
                server.close()
                for stream in streams:
                    stream.cancel()
                await asyncio.gather(*streams, return_exceptions=True)
                peer.cancel()
                if child.returncode is None:
                    child.kill()
                await asyncio.gather(peer, stopped, return_exceptions=True)


async def handle(conn, profile):
    fd = pidfd = None
    with conn:
        try:
            pid, uid, _ = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != os.getuid() or pid <= 0:
                return
            pidfd = os.pidfd_open(pid)
            fd, signature = await asyncio.to_thread(read_request, conn)
            snapshot = Snapshot(profile)
            if fd is None:
                conn.sendall(json.dumps([snapshot.signature, snapshot.cfg]).encode())
            elif signature == snapshot.signature:
                await serve_tunnel(conn, profile, snapshot, pidfd, fd)
        except (OSError, ValueError, KeyError, IndexError, RuntimeError) as exc:
            if conn.fileno() != -1:
                reason = str(exc) if isinstance(exc, guard.Blocked) else 'Не удалось создать туннель BubbleZip.'
                try:
                    conn.sendall(b'!' + reason.encode())
                except OSError:
                    pass
        finally:
            if fd is not None:
                os.close(fd)
            if pidfd is not None:
                os.close(pidfd)


async def listen(path, profile, tasks):
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(32)
        server.setblocking(False)
        while True:
            conn, _ = await asyncio.get_running_loop().sock_accept(server)
            task = asyncio.create_task(handle(conn, profile))
            tasks.add(task)
            task.add_done_callback(tasks.discard)



# Only known commands are shadowed in the parent mount namespace. No host files
# are replaced. Each child restores the real executable in its private mount.
NAMES = {'agy':'antigravity', 'claude':'claude', 'codex':'chatgpt'}


def prepare(folder, args, env, *, pin_all=False, masked_dirs=(), profile_ids=None):
    routes = folder / 'routes'
    routes.mkdir(mode=0o700)
    original = []
    commands = {}
    selected = {}
    paths = [Path(p) for p in env['PATH'].split(':') if p.startswith('/')]
    paths += [HOME/'.local/state/omarchy/agent-accounts/bin', HOME/'.local/bin',
              Path('/usr/local/bin'), Path('/usr/bin'), Path('/usr/lib/openai-codex/bin'),
              Path('/usr/lib/claude-code')]
    profile_ids=profile_ids or dict(zip(NAMES.values(),NAMES.values()))
    for name,base in NAMES.items():
        profile=profile_ids[base]
        if profile_kind(profile)!=base:raise ValueError('Несовместимый профиль агента.')
        selected[name] = cli_path(profile,read(profile_paths(profile)[0]))
        candidates = [p/name for p in paths]
        if name == 'agy':
            candidates.insert(0, profile_paths(profile)[0]/'cli/agy')
        if selected[name]:
            # Never silently substitute a PATH executable for a missing selection.
            commands[name] = selected[name]
            candidates.insert(0,Path(selected[name]))
        for file in candidates:
            if not file.is_file() or not os.access(file, os.X_OK):
                continue
            # Explicitly restore a selected CLI at its visible path when its
            # home is inside a masked routing directory. Do not mount any
            # neighboring profile data or secrets.
            raw=file.absolute()
            in_mask=any(raw.is_relative_to(Path(d)) for d in masked_dirs)
            target = str(raw if in_mask else file.resolve())
            if target in original:
                continue
            # A package manager's shared shim (mise, node, etc.) is not
            # specific to this agent. Only bind agent-specific files.
            dest = Path(target)
            if (in_mask or dest.name.split('.')[0] == name or dest.name.startswith(name+'-')
                    or (name=='claude' and dest.parent==HOME/'.local/share/claude/versions')):
                original.append(target)
            commands.setdefault(name, str(file))
        if pin_all or name in commands:
            args.extend(['--ro-bind',str(PANEL/'agent.py'),'/run/bubble-bin/'+name])
    for i, target in enumerate(original):
        args.extend(['--ro-bind',target,'/run/bubble-original/'+str(i)])
    for target in original:
        args.extend(['--ro-bind',str(PANEL/'agent.py'),target])
    cfg={'commands':commands,'selected':selected,'original':original,'root':str(PANEL),
         'states':{p:str(profile_paths(profile_ids[p])[0]) for p in NAMES.values()},'profile_ids':profile_ids}
    (routes/'commands.json').write_text(json.dumps(cfg))
    args.extend(['--ro-bind',str(routes),'/run/bubble-routes'])
    env['PATH']='/run/bubble-bin:'+env['PATH']


@asynccontextmanager
async def routing(folder):
    routes = folder/'routes'
    tasks = set()
    listeners = []
    try:
        if routes.is_dir():
            mapping=json.loads((routes/'commands.json').read_text()).get('profile_ids',dict(zip(NAMES.values(),NAMES.values())))
            for base in NAMES.values():
                selected=mapping[base]
                if profile_kind(selected)!=base:raise ValueError('Несовместимый профиль агента.')
                listeners.append(asyncio.create_task(listen(routes/base,selected,tasks)))
            await asyncio.sleep(0)
            for task in listeners:
                if task.done():
                    task.result()
        yield
    finally:
        for task in listeners:
            task.cancel()
        await asyncio.gather(*listeners,return_exceptions=True)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
