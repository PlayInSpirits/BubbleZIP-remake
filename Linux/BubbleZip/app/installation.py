import os, re, shutil, fcntl
from pathlib import Path
from settings import PROFILE,HOME,CLIENTS,NATIVE,read,profile_paths,profile_kind

def executable(profile=None, *, discover=False):
    if not discover:
        custom=read(profile_paths(profile or PROFILE)[0]).get('client')
        if profile_kind(profile or PROFILE)!=(profile or PROFILE) and not custom:
            raise FileNotFoundError('Укажите путь к приложению дополнительного профиля.')
        if custom:
            path=Path(custom)
            if path.is_absolute() and path.is_file() and valid_binary(profile or PROFILE,path):
                return path
            raise FileNotFoundError('Проверьте путь к приложению')
    name=profile_kind(profile or PROFILE)
    if name in ('herdr','herdrcli'):
        binary={'herdr':'herdr-app','herdrcli':'herdr'}[name]
        label=CLIENTS[name]
        paths=[shutil.which(binary),HOME/'.local/bin'/binary,Path('/usr/local/bin')/binary,
               HOME/'.local/share'/binary/binary,Path('/opt')/label/binary,Path('/opt')/binary/binary]
        for p in paths:
            if p and Path(p).is_file() and valid_binary(name,Path(p)):return Path(p).absolute()
        raise FileNotFoundError('Укажите путь к '+label)
    if name=='chatgpt':
        for name in [Path('/usr/lib/chatgpt/ChatGPT'),shutil.which('chatgpt'),Path('/opt/ChatGPT/ChatGPT')]:
            if name and Path(name).is_file() and os.access(name,os.X_OK):return Path(name)
        raise FileNotFoundError('Установите ChatGPT')
    if name=='claude':
        for name in [HOME/'.local/bin/claude',Path('/usr/bin/claude'),shutil.which('claude')]:
            if name and valid_binary('claude',Path(name)):
                return Path(name)
        raise FileNotFoundError('Установите Claude Code CLI')
    def version(path):
        return tuple(map(int,re.findall(r'\d+',path.parent.parent.name)))
    paths=sorted((HOME/'.local/opt').glob('antigravity-app-*/Antigravity-x64/antigravity'),key=version,reverse=True)
    if NATIVE:
        paths=[x for x in paths if re.fullmatch(r'antigravity-app-\d+(?:\.\d+)+',x.parent.parent.name)]
    for base in [] if NATIVE else [HOME/'.local/opt',HOME/'Applications',HOME/'Downloads',HOME/'Загрузки',Path('/opt'),Path('/usr/share')]:
        for glob in ('[Aa]ntigravity*/antigravity','[Aa]ntigravity*/Antigravity*/antigravity'):
            paths.extend(base.glob(glob))
    for name in paths+([] if NATIVE else [shutil.which('antigravity')]):
        if not name:continue
        binary=Path(name).resolve()
        if binary.is_file() and os.access(binary,os.X_OK) and (binary.parent/'resources/app.asar').is_file():
            return binary
    raise FileNotFoundError('Распакуйте Antigravity в ~/Applications')


def valid_claude_desktop(path, cli=None):
    p=Path(path)
    if not p.is_absolute() or not p.is_file() or not os.access(p,os.X_OK):return False
    try:
        if cli and Path(cli).is_file() and p.samefile(cli):return False
        # Accept the official launcher and actual Electron/AppImage paths; never
        # silently reinterpret the old CLI path as a graphical client.
        name=p.name.casefold()
        return (name in ('claude-desktop','claude-desktop.exe') or
                (name.startswith('claude') and name.endswith('.appimage')) or
                (name=='claude' and (p.resolve().parent/'resources/app.asar').is_file()))
    except OSError:return False


def desktop_executable(*, discover=False, profile=None):
    cfg=read(profile_paths(profile or (PROFILE if profile_kind(PROFILE)=='claude' else 'claude'))[0]); cli=cfg.get('client')
    custom=cfg.get('desktop_client')
    if custom and not discover:
        if valid_claude_desktop(custom,cli):return Path(custom)
        raise FileNotFoundError('Проверьте путь к Claude Desktop')
    from discovery import discover as find
    candidates=[shutil.which('claude-desktop'),Path('/usr/bin/claude-desktop'),
                *find('claude',False)]
    for p in candidates:
        if p and valid_claude_desktop(p,cli):return Path(p)
    raise FileNotFoundError('Установите Claude Desktop или укажите его путь')


def desktop_lock(profile=None):
    # Hold the same lock for the entire Desktop session and for a profile save.
    # It prevents replacing a live Desktop session's route configuration.
    state=profile_paths(profile or (PROFILE if profile_kind(PROFILE)=='claude' else 'claude'))[0];state.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(state/'desktop-session.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    lock=os.fdopen(fd,'r+b')
    try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:lock.close();return None
    return lock


def valid_binary(profile,path):
    return path.is_file() and os.access(path,os.X_OK) and not (profile_kind(profile)=='claude' and valid_claude_desktop(path))

def launch_args(name,binary):
    args=[str(binary)]
    if name=='herdrcli':
        return args+['--session','bubblezip']
    return args
