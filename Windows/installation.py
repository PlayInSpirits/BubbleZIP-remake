from settings import *
import shutil

def executable(profile=None, *, discover=False):
    name=profile or PROFILE
    saved=read(profile_paths(name)[0]).get('client') if not discover else None
    local=Path(os.environ.get('LOCALAPPDATA',HOME))
    pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
    exe={'claude':'claude.exe','antigravity':'Antigravity.exe','chatgpt':'ChatGPT.exe','herdr':'herdr-app.exe','herdrcli':'herdr.exe','zcodecli':'zcode-cli.exe','zcode':'ZCode.exe'}[name]
    folder=exe[:-4]
    paths=[saved] if saved else [local/'Programs'/folder/exe,local/folder/exe,pf/folder/exe,
        HOME/'.local/bin'/exe,shutil.which(exe)]
    if not saved and name=='zcodecli':
        for cmd in ('zcode-windows-x64.exe','zcode.exe'):
            paths.extend([HOME/'.local/bin'/cmd,local/'Programs/ZCode-CLI'/cmd,shutil.which(cmd)])
        paths=[p for p in paths if p and not (Path(p).parent/'resources/app.asar').is_file()]
    for p in paths:
        if p and (Path(p).suffix.lower()=='.exe' or (name=='zcodecli' and Path(p).suffix.lower()=='.cjs')) and Path(p).is_file():return Path(p).absolute()
    raise FileNotFoundError('Укажите путь к EXE настольного клиента.')
