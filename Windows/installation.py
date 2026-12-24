from settings import *
import shutil,struct

def executable(profile=None, *, discover=False):
    pid=profile or PROFILE
    name=profile_kind(pid)
    saved=read(profile_paths(pid)[0]).get('client') if not discover else None
    if name=='t3':
        from t3_host import executable as t3_executable
        return t3_executable(saved if not discover else None)
    if pid!=name and not saved and not discover:raise FileNotFoundError('Выберите отдельный путь к приложению профиля.')
    local=Path(os.environ.get('LOCALAPPDATA',HOME))
    pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
    exe={'claude':'claude.exe','antigravity':'Antigravity.exe','chatgpt':'ChatGPT.exe','herdr':'herdr-app.exe','herdrcli':'herdr.exe'}[name]
    folder=exe[:-4]
    paths=[saved] if saved else [local/'Programs'/folder/exe,local/folder/exe,pf/folder/exe,
        HOME/'.local/bin'/exe,shutil.which(exe)]
    for p in paths:
        if p and (Path(p).suffix.lower()=='.exe') and Path(p).is_file():
            if name=='claude' and valid_desktop(p):continue
            return Path(p).absolute()
    raise FileNotFoundError('Укажите путь к EXE настольного клиента.')

def codex_executable(profile):
    if profile_kind(profile) != 'chatgpt':
        raise ValueError('Нужен профиль ChatGPT.')
    path = read(profile_paths(profile)[0]).get('agent_cli')
    if not path and profile == 'chatgpt':
        path = shutil.which('codex.exe', path=os.environ.get('PATH', ''))
    if not path:
        raise FileNotFoundError('Укажите путь к codex.exe.')
    exe = Path(path)
    if not exe.is_absolute() or not exe.is_file() or exe.suffix.lower() != '.exe' or exe.parent.name.lower() == 'agent-bin':
        raise FileNotFoundError('Проверьте путь к codex.exe.')
    return exe

def valid_desktop(path, cli=None):
    try:
        p=Path(path)
        if not (p.is_absolute() and p.is_file() and p.suffix.lower()=='.exe'):
            return False
        for other in (cli,shutil.which('claude.exe')):
            if other and Path(other).is_file() and p.samefile(other):return False
        # GUI PE subsystem, not the legacy console CLI or a packaged app alias.
        if p.parent.name.lower() in ('agent-bin','claude-code') or 'windowsapps' in str(p).lower():return False
        with p.open('rb') as f:
            if f.read(2)!=b'MZ':return False
            f.seek(0x3c);offset=struct.unpack('<I',f.read(4))[0]
            if offset>16*1024*1024:return False
            f.seek(offset)
            if f.read(4)!=b'PE\x00\x00':return False
            f.seek(offset+24+68)
            return struct.unpack('<H',f.read(2))[0]==2
    except (OSError,struct.error):return False

def desktop_executable(*,discover=False,profile=None):
    pid=profile or (PROFILE if profile_kind(PROFILE)=='claude' else 'claude')
    if profile_kind(pid)!='claude':raise ValueError('Неверный профиль Claude.')
    cfg=read(profile_paths(pid)[0])
    saved=None if discover else cfg.get('desktop_client')
    if pid!='claude' and not saved and not discover:raise FileNotFoundError('Укажите отдельный Claude Desktop.')
    local=Path(os.environ.get('LOCALAPPDATA',HOME))
    pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
    paths=[saved] if saved else [
        local/'AnthropicClaude'/'Claude.exe',local/'Programs'/'Claude'/'Claude.exe',
        local/'Programs'/'Claude Desktop'/'Claude.exe',local/'Claude'/'Claude.exe',
        pf/'Claude'/'Claude.exe',pf/'Claude Desktop'/'Claude.exe',
        shutil.which('claude-desktop.exe')]
    for path in paths:
        if path and valid_desktop(path,cfg.get('client')):return Path(path)
    raise FileNotFoundError('Укажите отдельный EXE Claude Desktop (MSIX не проверен).')
