from settings import HOME, ROOT, NATIVE, profile_paths, read, validate
from pathlib import Path
import tempfile, os

def sync_profile(profile):
    if profile=='antigravity':return sync(refresh=True)
    label={'chatgpt':'ChatGPT','zcode':'ZCode','herdr':'Herdr App','herdrcli':'Herdr TUI','zcodecli':'ZCode CLI','claude':'Claude Code'}[profile]
    cfg=read(profile_paths(profile)[0])
    validate(cfg)
    apps=HOME/'.local/share/applications'
    apps.mkdir(parents=True,exist_ok=True)
    path=apps/f'bubblezip-{profile}.desktop'
    text=f'''[Desktop Entry]
Type=Application
Name={label} Bubble ({cfg["country"]})
Exec=/usr/bin/python3 -B "{ROOT}/actions.py" launch {profile}
Icon={ROOT}/icon.svg
Terminal=false
Categories=Network;
'''
    with tempfile.NamedTemporaryFile('w',dir=apps,delete=False) as out:
        out.write(text)
        os.fchmod(out.fileno(),0o644)
    os.replace(out.name,path)

def sync(refresh=False):
    cfg=read(profile_paths('antigravity')[0])
    validate(cfg)
    apps=HOME/'.local/share/applications'
    apps.mkdir(parents=True,exist_ok=True)
    icon=HOME/'.local/share/icons/google-antigravity.png'
    from localize import icon as client_icon
    icon=client_icon() or (icon if icon.is_file() else 'google-antigravity')
    command=(f'"{HOME}/Documents/Antigravity-Bubble/launch.sh"' if NATIVE else
             f'/usr/bin/python3 -B "{ROOT}/actions.py" launch antigravity')
    content=f"""[Desktop Entry]
Name=Antigravity Bubble ({cfg['country']})
Type=Application
Icon={icon}
Exec={command}
Categories=Development;
Terminal=false
"""
    dest=apps/'antigravity-bubble.desktop'
    if refresh or not dest.exists() or dest.read_text()!=content:
        with tempfile.NamedTemporaryFile('w',dir=apps,delete=False) as out:
            out.write(content)
            os.fchmod(out.fileno(),0o644)
        os.replace(out.name,dest)

if __name__=='__main__':
    sync()
    for profile in ('claude','chatgpt','zcode','herdr','herdrcli','zcodecli'):
        if (profile_paths(profile)[0]/'proxy').is_file():sync_profile(profile)
    for name in ('bubblezip-client','bubblezip-setup'):
        path=HOME/'.local/share/applications'/(name+'.desktop')
        if path.is_file() and 'BubbleZip' in path.read_text():
            path.unlink()
