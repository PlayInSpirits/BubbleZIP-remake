import os,plistlib,shutil
from settings import HOME,PROFILE,profile_paths,read,Path

def executable(profile=None,*,discover=False):
    name=profile or PROFILE
    saved=None if discover else read(profile_paths(name)[0]).get('client')
    if saved:paths=[Path(saved)]
    elif name in ('herdrcli','zcodecli'):
        cmd='herdr' if name=='herdrcli' else 'zcode-cli'
        paths=[HOME/'.local/bin'/cmd,Path('/opt/homebrew/bin')/cmd,Path('/usr/local/bin')/cmd]
        if shutil.which(cmd):paths.append(Path(shutil.which(cmd)))
        if name=='zcodecli':
            import platform
            for cmd in ('zcode-darwin-'+('arm64' if platform.machine()=='arm64' else 'x64'), 'zcode'):
                paths.extend([HOME/'.local/bin'/cmd,Path('/opt/homebrew/bin')/cmd,Path('/usr/local/bin')/cmd])
                if shutil.which(cmd):paths.append(Path(shutil.which(cmd)))
    elif name=='claude':
        paths=[HOME/'.local/bin/claude',Path('/opt/homebrew/bin/claude'),Path('/usr/local/bin/claude')]
        if shutil.which('claude'):paths.append(Path(shutil.which('claude')))
    else:
        app={'antigravity':'Antigravity.app','chatgpt':'ChatGPT.app','herdr':'Herdr.app','zcode':'ZCode.app'}[name]
        paths=[Path('/Applications')/app,HOME/'Applications'/app]
    for p in paths:
        if p.suffix=='.app' and (p/'Contents/Info.plist').is_file():
            info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
            p=p/'Contents/MacOS'/Path(info['CFBundleExecutable']).name
        if p.is_file() and (os.access(p,os.X_OK) or (name=='zcodecli' and p.suffix=='.cjs' and os.access(p,os.R_OK))):return p
    raise FileNotFoundError('Укажите путь к приложению или исполняемому файлу.')
