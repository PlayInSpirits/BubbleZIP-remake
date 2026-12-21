from settings import *
import shutil

def executable(profile=None, *, discover=False):
    name=profile or PROFILE
    saved=read(profile_paths(name)[0]).get('client') if not discover else None
    local=Path(os.environ.get('LOCALAPPDATA',HOME))
    pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
    exe={'claude':'claude.exe','antigravity':'Antigravity.exe','chatgpt':'ChatGPT.exe'}[name]
    folder=exe[:-4]
    paths=[saved] if saved else [local/'Programs'/folder/exe,local/folder/exe,pf/folder/exe,
        HOME/'.local/bin'/exe,shutil.which(exe)]
    for p in paths:
        if p and Path(p).suffix.lower()=='.exe' and Path(p).is_file():return Path(p).absolute()
    raise FileNotFoundError('Укажите путь к EXE настольного клиента.')
