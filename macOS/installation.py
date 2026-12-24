import os,plistlib,shutil
from pathlib import Path
HOME=Path.home()

def executable(profile=None,*,discover=False):
    from settings import PROFILE,profile_paths,profile_kind,read
    selected=profile or PROFILE
    name=profile_kind(selected)
    if name=='t3':
        from t3_host import resolve_desktop
        return resolve_desktop(discover=discover)
    saved=None if discover else read(profile_paths(selected)[0]).get('client')
    if not discover and selected!=name and not saved:raise FileNotFoundError('Укажите отдельный исполняемый файл дополнительного профиля.')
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
        if p.is_file() and p.is_absolute() and (os.access(p,os.X_OK) or (name=='zcodecli' and p.suffix=='.cjs' and os.access(p,os.R_OK))):
            if name=='claude' and valid_desktop(p):continue
            return p
    raise FileNotFoundError('Укажите путь к приложению или исполняемому файлу.')

def _desktop_binary(path):
    p=Path(path)
    if p.suffix=='.app' and (p/'Contents/Info.plist').is_file():
        info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
        p=p/'Contents/MacOS'/Path(info['CFBundleExecutable']).name
    return p

def valid_desktop(path,cli=None):
    try:
        p=_desktop_binary(path)
        if not (p.is_absolute() and p.is_file() and os.access(p,os.X_OK)):return False
        if not p.parent.name=='MacOS' or not (p.parent.parent/'Info.plist').is_file():return False
        info=plistlib.loads((p.parent.parent/'Info.plist').read_bytes())
        if Path(info['CFBundleExecutable']).name!=p.name:return False
        for other in (cli,shutil.which('claude')):
            if other and Path(other).is_file() and p.samefile(other):return False
        return True
    except (OSError,ValueError,KeyError,plistlib.InvalidFileException):return False

def desktop_executable(*,discover=False,profile=None):
    from settings import PROFILE,profile_kind,profile_paths,read
    profile=profile or PROFILE
    if profile_kind(profile)!='claude':raise ValueError('Неверный тип Claude Desktop.')
    cfg=read(profile_paths(profile)[0])
    saved=None if discover else cfg.get('desktop_client')
    if not discover and profile!='claude' and not saved:raise FileNotFoundError('Укажите отдельный путь Claude Desktop дополнительного профиля.')
    paths=[saved] if saved else [Path('/Applications/Claude.app'),HOME/'Applications/Claude.app']
    for path in paths:
        if valid_desktop(path,cfg.get('client')):return _desktop_binary(path)
    raise FileNotFoundError('Укажите исполняемый файл Claude Desktop из Claude.app.')
