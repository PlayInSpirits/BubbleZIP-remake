"""Per-agent loopback proxies for local CLI launches in a Bubble desktop session.

The launcher and its probes always run *inside* the parent's OS sandbox.
It receives the expected country, a configuration token and the optional CLI path.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys

from settings import DATA, HOME, PROFILES, ROOT, read

HOSTS = ('zcode', 'zcodecli', 'herdr', 'herdrcli')
AGENTS = {'claude':'claude', 'codex':'chatgpt', 'agy':'antigravity'}
BIN = ROOT/'agent-bin'


def allowed_ports(profile):
    names = [profile]
    if profile in HOSTS:
        names.extend(AGENTS.values())
    return [PROFILES[name] for name in names]


def token(revision):
    return hashlib.sha256(revision).hexdigest()


def snapshot():
    """Run on the panel side. Never copy a proxy password into the guest."""
    from route_guard import identity, pin
    from service import revision
    routes = {}
    for name in AGENTS.values():
        try:
            rev = revision(name)
            folder = DATA/name
            cfg = read(folder)
            country = cfg['country']
            key = identity((folder/'proxy').read_text().strip().splitlines()[-1])
            pin(key, country)
            if rev and rev == revision(name):
                selected=cfg.get('client' if name=='claude' else 'agent_cli') or ''
                routes[name] = [country, token(rev), selected]
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            continue
    return json.dumps(routes, separators=(',',':'))


def inject(env, routes):
    env['BUBBLE_AGENT_ROUTES'] = routes
    env['PATH'] = str(BIN) + os.pathsep + env.get('PATH','')


def node_args(node,exe,jail=()):
    probe=subprocess.run([*jail,node,'-p',"process.allowedNodeEnvironmentFlags.has('--no-experimental-ffi')"],
                         capture_output=True,timeout=5,
                         env={k:v for k,v in os.environ.items() if not k.startswith('NODE_')})
    flags=['--no-experimental-ffi'] if probe.stdout.strip()==b'true' else []
    return [node,*flags,exe]


def install_mac():
    import shlex
    BIN.mkdir(mode=0o700, exist_ok=True)
    for name in AGENTS:
        path = BIN/name
        cmd = shlex.join([sys.executable,'-E','-s','-B',str(ROOT/'agent_route.py'),name])
        path.write_text('#!/bin/sh\nexec '+cmd+' "$@"\n')
        path.chmod(0o755)


def check_worker(port, expected):
    c = http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        c.request('GET','/health')
        response = c.getresponse()
        if response.status != 200 or not response.reason.startswith('BubbleZip '):
            raise ValueError
        actual = bytes.fromhex(response.reason.split(' ',1)[1])
        if token(actual) != expected:
            raise ValueError
    finally:
        c.close()


def verify_exit(port, country, expected):
    if not re.fullmatch('[A-Z]{2}',country) or country in ('XX','ZZ','RU'):
        raise ValueError
    check_worker(port, expected)
    c = http.client.HTTPSConnection('127.0.0.1',port,timeout=15,context=ssl.create_default_context())
    try:
        c.set_tunnel('ipinfo.io',443)
        c.request('GET','/country')
        response = c.getresponse()
        if response.status != 200 or response.read(64).strip() != country.encode():
            raise ValueError
    finally:
        c.close()
    check_worker(port, expected)


def command(name):
    profile = AGENTS[name]
    routes = json.loads(os.environ['BUBBLE_AGENT_ROUTES'])
    country, expected, selected = routes[profile]
    env = {k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
    paths = [p for p in env.get('PATH','').split(os.pathsep)
             if p and Path(p).is_absolute() and Path(p).resolve() != BIN.resolve()]
    paths.extend(str(p) for p in (HOME/'.local/bin',))
    if os.name == 'nt':
        paths += [str(Path(os.environ['LOCALAPPDATA'])/'Programs'/name)]
    else:
        paths += ['/opt/homebrew/bin','/usr/local/bin']
    env['PATH'] = os.pathsep.join(paths)
    if selected:
        path=Path(selected)
        if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
            raise FileNotFoundError
        if os.name=='nt' and path.suffix.lower()!='.exe':
            raise ValueError
        exe=str(path)
    else:
        exe = shutil.which(name + ('.exe' if os.name == 'nt' else ''), path=env['PATH'])
    if not exe or Path(exe).resolve().parent == BIN.resolve():
        raise FileNotFoundError
    port = PROFILES[profile]
    verify_exit(port,country,expected)
    url = 'http://127.0.0.1:' + str(port)
    env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,http_proxy=url,https_proxy=url,
               all_proxy=url,NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1',
               NODE_USE_ENV_PROXY='1', BUBBLE_PROFILE=profile)
    env.pop('BUBBLE_AGENT_ROUTES',None)
    return exe,env


def main():
    if os.name=='nt':
        from guard import require
        require()
    elif sys.platform!='darwin':
        return 1
    try:
        exe,env=command(sys.argv[1])
        args=[exe,*sys.argv[2:]]
        if os.name=='nt':
            return subprocess.call(args,env=env)
        os.execve(exe,args,env)
    except (OSError,ValueError,TypeError,KeyError,IndexError,http.client.HTTPException):
        print('BubbleZip: проверьте установку агента и его прокси. Перезапустите клиент из панели.',file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
