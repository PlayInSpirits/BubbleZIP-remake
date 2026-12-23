#!/usr/bin/python3 -I
"""Start a known CLI only after its own BubbleZip route has been verified."""
import json
import os
from pathlib import Path
import socket
import sys

ROUTES = Path('/run/bubble-routes')
NAME = Path(sys.argv[0]).name.split('.')[0].split('-')[0]
PROFILE = {'agy':'antigravity','claude':'claude','codex':'chatgpt'}.get(NAME)
if not PROFILE:
    sys.exit('BubbleZip: неизвестная команда.')
SOCKET = ROUTES / PROFILE


def request_settings():
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(4)
        conn.connect(str(SOCKET))
        conn.sendall(b'?')
        data = bytearray()
        while part := conn.recv(4096):
            data += part
            if len(data) > 16384:
                raise ValueError
        if data.startswith(b'!'):
            sys.exit('BubbleZip: ' + data[1:].decode())
        return json.loads(data)


def run():
    config = json.loads((ROUTES/'commands.json').read_text())
    panel = Path(config['root'])
    state = Path(config['states'][PROFILE])
    command = [config['commands'][NAME], *sys.argv[1:]]
    originals = []
    for i, path in enumerate(config['original']):
        originals.extend(['--ro-bind', '/run/bubble-original/'+str(i), path])
    signature, cfg = request_settings()
    if cfg.get('agent_cli') != config['selected'][NAME]:
        sys.exit('BubbleZip: путь к агенту изменился. Заново откройте приложение через BubbleZip.')
    env = {k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy') and
           k not in ('DISPLAY','WAYLAND_DISPLAY','DBUS_SESSION_BUS_ADDRESS','SSH_AUTH_SOCK',
                     'HYPRLAND_INSTANCE_SIGNATURE','BROWSER','NOTIFY_SOCKET','LD_PRELOAD')}
    locale = cfg['language'].replace('-', '_')
    for name in ('HERDR_AGENT','HC_SOCKET','BUBBLE_ROUTE_ID','APPIMAGE_EXTRACT_AND_RUN'):
        env.pop(name,None)
    env.update(BUBBLE_PROFILE=PROFILE, BUBBLE_T3_ID=signature, BUBBLE_T3_SETTINGS=json.dumps(cfg),
               TZ=cfg['zone'], LANG=locale+'.UTF-8', LC_ALL=locale+'.UTF-8', LOCPATH=str(state/'locales'),
               DISABLE_UPDATES='1', DISABLE_INSTALLATION_CHECKS='1', BUBBLE_DATA=str(state),
               PATH=env.get('PATH','').replace('/run/bubble-bin:', ''))
    if os.environ.get('BUBBLE_T3_LOCAL_UI')=='1':
        # T3 uses the selected egress only. Do not change language or timezone.
        for key in ('TZ','LANG','LC_ALL','LOCPATH','DISABLE_UPDATES','DISABLE_INSTALLATION_CHECKS'):
            env.pop(key,None)
            if key in os.environ:env[key]=os.environ[key]
    resolver = 'resolv-proxy.conf' if cfg.get('doh') == '' else 'resolv.conf'
    args = ['/usr/bin/bwrap','--die-with-parent','--unshare-user','--unshare-net','--unshare-pid',
            '--unshare-ipc','--cap-add','CAP_NET_ADMIN','--cap-add','CAP_NET_BIND_SERVICE',
            '--bind','/','/','--proc','/proc','--dev-bind','/dev','/dev','--tmpfs','/dev/shm',
            '--tmpfs','/run','--perms','0700','--dir',env['XDG_RUNTIME_DIR'],
            *originals, '--ro-bind',SOCKET,'/run/bubble.sock',
            '--ro-bind',panel/resolver,os.path.realpath('/etc/resolv.conf'),
            '--chdir',os.getcwd(),sys.executable,'-E','-s','-B',panel/'bubble.py','inside','t3',
            *command]
    os.execve(args[0], args, env)


if __name__ == '__main__':
    os.umask(0o077)
    try:
        run()
    except (OSError, KeyError, ValueError):
        sys.exit('BubbleZip: защищённая сеть недоступна. Запуск заблокирован.')
