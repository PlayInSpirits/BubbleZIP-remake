import os, re, shutil
from pathlib import Path
from settings import PROFILE,HOME,CLIENTS,NATIVE,read,profile_paths

def executable(profile=None, *, discover=False):
    if not discover:
        custom=read(profile_paths(profile or PROFILE)[0]).get('client')
        if custom:
            path=Path(custom)
            if path.is_absolute() and path.is_file() and valid_binary(profile or PROFILE,path):
                return path
            raise FileNotFoundError('Проверьте путь к приложению')
    name=profile or PROFILE
    if name in ('herdr','zcode','herdrcli','zcodecli'):
        binary={'herdr':'herdr-app','herdrcli':'herdr','zcode':'zcode','zcodecli':'zcode-cli'}[name]
        label=CLIENTS[name]
        paths=[shutil.which(binary),HOME/'.local/bin'/binary,Path('/usr/local/bin')/binary,
               HOME/'.local/share'/binary/binary,Path('/opt')/label/binary,Path('/opt')/binary/binary]
        if name=='zcode':
            # A standalone terminal program may also be called "zcode".
            paths=[Path('/opt/ZCode/ZCode'), Path('/opt/ZCode/zcode'),Path('/opt/zcode/zcode'),
                   HOME/'Applications/ZCode.AppImage', *sorted((HOME/'Applications').glob('ZCode-*.AppImage'),reverse=True),
                   shutil.which('ZCode')]
            binary=shutil.which('zcode')
            if binary and is_desktop(Path(binary)):paths.append(binary)
        if name=='zcodecli':
            # The desktop app ships an internal glm/zcode.cjs without @zcode/tui.
            for cmd in ('zcode-linux-x64','zcode'):
                paths.extend([shutil.which(cmd),HOME/'.local/bin'/cmd,Path('/usr/local/bin')/cmd])
            paths.extend([HOME/'.local/opt/zcode-cli/zcode.cjs',Path('/opt/zcode-cli/zcode.cjs')])
            paths=[x for x in paths if x and not is_desktop(Path(x))]
        for p in paths:
            if p and Path(p).is_file() and valid_binary(name,Path(p)):return Path(p).absolute()
        raise FileNotFoundError('Укажите путь к '+label)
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


def is_desktop(path):
    path=path.resolve()
    return path.name.lower().endswith('.appimage') or (path.parent/'resources/app.asar').is_file()

def valid_binary(profile,path):
    if profile=='zcodecli' and path.name=='zcode.cjs' and path.parent.name=='glm' and path.parent.parent.name.lower()=='resources':
        return False
    return os.access(path,os.X_OK) or (profile=='zcodecli' and path.suffix=='.cjs' and os.access(path,os.R_OK))

def launch_args(name,binary):
    args=[str(binary)]
    if name=='herdrcli':
        return args+['--session','bubblezip']
    if name=='zcodecli' and binary.suffix=='.cjs':
        node=shutil.which('node')
        if not node:raise FileNotFoundError('Для запуска zcode.cjs нужен Node.js.')
        # Recent Node releases enable an experimental FFI backend that fails
        # on OpenTUI's usize type. Prefer the fallback when the flag exists.
        import subprocess
        probe=subprocess.run([node,'-p',"process.allowedNodeEnvironmentFlags.has('--no-experimental-ffi')"],
                             capture_output=True,timeout=5,env={'PATH':os.environ.get('PATH','')})
        flags=['--no-experimental-ffi'] if probe.stdout.strip()==b'true' else []
        return [node,*flags,*args]
    return args
