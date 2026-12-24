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

if __name__=='__main__':os.environ.pop('BUBBLE_PROFILE',None)
from settings import DATA, HOME, PROFILES, ROOT, read, profile_port, profile_paths, profile_kind
from profile_catalog import selection, syntax_kind, KINDS, FIRST, LAST

HOSTS = ('zcode', 'zcodecli', 'herdr', 'herdrcli', 't3')
AGENTS = {'claude':'claude', 'codex':'chatgpt', 'agy':'antigravity'}
BIN = ROOT/'agent-bin'


def allowed_ports(profile):
    # T3 has no own external route; configured providers only.
    own=[] if profile=='t3' else [profile_port(profile)]
    if profile in HOSTS:
        return sorted(set(own+[row['port'] for row in json.loads(snapshot(profile)).values()]))
    return own


def token(revision):
    return hashlib.sha256(revision).hexdigest()


def snapshot(host=None):
    """Only nonsecret route metadata; validated reproducible WFP allow-list."""
    from route_guard import identity, pin
    from service import revision
    from codex_accounts import valid_home
    mapping=selection(host) if host else dict(zip(KINDS,KINDS))
    routes={}
    for base,name in mapping.items():
        try:
            rev=revision(name)
            folder=profile_paths(name)[0]
            cfg=read(folder)
            country=cfg['country']
            key=identity((folder/'proxy').read_text().strip().splitlines()[-1])
            pin(key,country)
            selected=cfg.get('client' if base=='claude' else 'agent_cli') or ''
            if name!=base and not selected:continue
            account=cfg.get('codex_home','') if base=='chatgpt' else ''
            if account and not valid_home(account):continue
            if rev and rev==revision(name):
                routes[base]={'country':country,'token':token(rev),'cli':selected,'profile':name,'port':profile_port(name),'codex_home':account}
        except (OSError,ValueError,IndexError,KeyError,TypeError):
            continue
    return json.dumps(routes,separators=(',',':'))


def strip_sensitive(env):
    for key in ('OPENAI_API_KEY','CODEX_API_KEY','CODEX_APP_SERVER_URL','CODEX_CLI_PATH','ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','GOOGLE_API_KEY','GEMINI_API_KEY','OPENAI_BASE_URL','ANTHROPIC_BASE_URL','ANTHROPIC_CUSTOM_HEADERS','GOOGLE_GEMINI_BASE_URL','GEMINI_BASE_URL','ANTIGRAVITY_BASE_URL','GOOGLE_GENAI_USE_VERTEXAI'):
        env.pop(key,None)

def auth_env(env,profile,base,selected_home=''):
    # Separate login roots; never read/copy auth.json. Explicit existing account
    # choice is respected and checked by metadata, not imported into BubbleZip.
    root=Path(env.get('LOCALAPPDATA') or HOME/'Library/Application Support')/'BubbleZipClient'/profile
    root.mkdir(parents=True,exist_ok=True)
    env['BUBBLE_PROFILE']=profile
    strip_sensitive(env)
    if base=='chatgpt':
        from codex_accounts import valid_home
        home=valid_home(selected_home) if selected_home else root/'codex'
        if selected_home and not home:raise ValueError('Выбранная авторизация Codex недоступна.')
        env['CODEX_HOME']=str(home)
    if base=='claude':env['CLAUDE_CONFIG_DIR']=str(root/'claude')
    if base=='antigravity':
        account=root/'home';account.mkdir(parents=True,exist_ok=True)
        env['HOME']=str(account)
        if os.name=='nt':env['USERPROFILE']=str(account)
    return env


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
    base=AGENTS[name]
    routes=json.loads(os.environ['BUBBLE_AGENT_ROUTES'])
    row=routes[base]
    profile,country,expected,selected,port=(row[k] for k in ('profile','country','token','cli','port'))
    if syntax_kind(profile)!=base or type(port)!=int or (profile==base and port!=PROFILES[base]) or (profile!=base and not FIRST<=port<=LAST):
        raise ValueError('Некорректный профиль агента.')
    if profile!=base and not selected:raise ValueError('CLI дополнительного профиля не выбран.')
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
    if base=='claude':
        from installation import valid_desktop
        if valid_desktop(exe):raise ValueError('Выберите Claude CLI, не Desktop.')
    verify_exit(port,country,expected)
    url = 'http://127.0.0.1:' + str(port)
    env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,http_proxy=url,https_proxy=url,
               all_proxy=url,NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1',
               NODE_USE_ENV_PROXY='1', BUBBLE_PROFILE=profile)
    env.pop('BUBBLE_AGENT_ROUTES',None)
    auth_env(env,profile,base,row.get('codex_home',''))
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
            from diagnostics import event
            event('agents',f'{sys.argv[1]}: запуск после проверки')
            code=subprocess.call(args,env=env)
            event('agents',f'{sys.argv[1]}: завершение, код {code}')
            return code
        os.execve(exe,args,env)
    except (OSError,ValueError,TypeError,KeyError,IndexError,http.client.HTTPException):
        if os.name=='nt':
            from diagnostics import event
            event('agents','Ошибка проверки или запуска агента')
        print('BubbleZip: проверьте установку агента и его прокси. Перезапустите клиент из панели.',file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
