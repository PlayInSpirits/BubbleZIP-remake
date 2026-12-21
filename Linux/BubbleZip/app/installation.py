import os, re, shutil
from pathlib import Path
from settings import PROFILE,HOME,NATIVE,read,profile_paths

def executable(profile=None, *, discover=False):
    if not discover:
        custom=read(profile_paths(profile or PROFILE)[0]).get('client')
        if custom:
            path=Path(custom)
            if path.is_absolute() and path.is_file() and os.access(path,os.X_OK):
                return path
            raise FileNotFoundError('Проверьте путь к приложению')
    if (profile or PROFILE)=='chatgpt':
        for name in [Path('/usr/lib/chatgpt/ChatGPT'),shutil.which('chatgpt'),Path('/opt/ChatGPT/ChatGPT')]:
            if name and Path(name).is_file() and os.access(name,os.X_OK):return Path(name)
        raise FileNotFoundError('Установите ChatGPT')
    if (profile or PROFILE)=='claude':
        for name in [HOME/'.local/bin/claude',Path('/usr/bin/claude'),shutil.which('claude')]:
            if name and Path(name).is_file() and os.access(name,os.X_OK):
                return Path(name)
        raise FileNotFoundError('Установите Claude Code')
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
