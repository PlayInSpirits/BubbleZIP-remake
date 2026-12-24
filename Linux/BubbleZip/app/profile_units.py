"""Install per-profile user services using a fixed Bubble entry point."""
from pathlib import Path
import os
import subprocess
from settings import ROOT,profile_paths,profile_kind,custom_ids,write

MARK='# Managed by BubbleZip custom profile'


def desktop_unit(profile):
    return 'bubblezip-claude-desktop.service' if profile=='claude' else profile_paths(profile)[1].removesuffix('.service')+'-desktop.service'


def sync(profile, *, reload=True):
    if profile not in custom_ids():return
    state,unit=profile_paths(profile)
    root=Path.home()/'.config/systemd/user'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    rel=state.relative_to(Path.home())
    body=f'''{MARK}
[Unit]
Description=BubbleZip custom profile
PartOf=graphical-session.target
After=graphical-session-pre.target
ConditionFileNotEmpty=%h/{rel}/proxy

[Service]
Type=notify
Environment=BUBBLE_PROFILE={profile}
ExecStart=/usr/bin/python3 -B "{ROOT}/bubble.py" standby
ExecReload=/usr/bin/kill -USR1 $MAINPID
Restart=always
RestartSec=3
TimeoutStartSec=22
TimeoutStopSec=5
KillMode=control-group
UMask=0077

[Install]
WantedBy=graphical-session.target
'''
    def store(name,text):
        p=root/name
        if p.is_symlink() or (p.exists() and not p.read_text().startswith(MARK)):raise ValueError('Конфликт пользовательской службы BubbleZip.')
        if not p.exists() or p.read_text()!=text:write(p,text)
    store(unit,body)
    if profile_kind(profile)=='claude':
        desktop=body.split('[Install]')[0].replace('Type=notify','Type=exec').replace(' standby',' app claude-desktop').replace('Restart=always','Restart=no')
        desktop='\n'.join(x for x in desktop.splitlines() if not x.startswith(('ExecReload=','RestartSec=')))+'\n'
        store(desktop_unit(profile),desktop)
    if reload:
        subprocess.run(['systemctl','--user','daemon-reload'],check=True,capture_output=True,timeout=25)


def manage(mode):
    for p in custom_ids():
        state,unit=profile_paths(p)
        units=[unit]+([desktop_unit(p)] if profile_kind(p)=='claude' else [])
        for name in units:
            if mode=='check':
                if name==unit:
                    r=subprocess.run(['systemctl','--user','show',name,'-p','StatusText','--value'],capture_output=True,text=True,timeout=10)
                    if r.stdout.strip():raise ValueError('Закройте приложение дополнительного профиля.')
                elif subprocess.run(['systemctl','--user','is-active','--quiet',name],timeout=10).returncode==0:
                    raise ValueError('Закройте Claude Desktop дополнительного профиля.')
            elif mode=='restart' and name==unit and (state/'proxy').is_file():
                if subprocess.run(['systemctl','--user','is-enabled','--quiet',unit],timeout=10).returncode==0:
                    subprocess.run(['systemctl','--user','restart',unit],check=True,capture_output=True,timeout=35)
            elif mode=='uninstall':
                path=Path.home()/'.config/systemd/user'/name
                if path.is_file() and not path.is_symlink() and path.read_text().startswith(MARK):
                    subprocess.run(['systemctl','--user','disable','--now',name],check=True,capture_output=True,timeout=25)
                    path.unlink()
                from sandbox_scope import sync as scope
                scope(None,unit=name)
                app=Path.home()/'.local/share/applications'/('bubblezip-'+p+('-desktop' if name!=unit else '')+'.desktop')
                if app.is_file() and not app.is_symlink() and 'X-BubbleZip-Managed=true' in app.read_text():
                    app.unlink()

if __name__=='__main__':
    import sys
    if len(sys.argv)>1:
        manage(sys.argv[1]);sys.exit(0)
    for p in custom_ids():
        sync(p,reload=False)
        if profile_kind(p)=='chatgpt':
            from sandbox_scope import sync as scope
            from settings import read
            scope(read(profile_paths(p)[0]).get('client'),unit=profile_paths(p)[1])
