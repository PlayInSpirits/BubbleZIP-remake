import os,plistlib,shutil
from settings import HOME,PROFILE,profile_paths,read,Path

def executable(profile=None,*,discover=False):
    name=profile or PROFILE
    saved=None if discover else read(profile_paths(name)[0]).get('client')
    if saved:paths=[Path(saved)]
    elif name=='claude':
        paths=[HOME/'.local/bin/claude',Path('/opt/homebrew/bin/claude'),Path('/usr/local/bin/claude')]
        if shutil.which('claude'):paths.append(Path(shutil.which('claude')))
    else:
        app={'antigravity':'Antigravity.app','chatgpt':'ChatGPT.app'}[name]
        paths=[Path('/Applications')/app,HOME/'Applications'/app]
    for p in paths:
        if p.suffix=='.app' and (p/'Contents/Info.plist').is_file():
            info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
            p=p/'Contents/MacOS'/Path(info['CFBundleExecutable']).name
        if p.is_file() and os.access(p,os.X_OK):return p
    raise FileNotFoundError('Укажите путь к приложению или исполняемому файлу.')
