"""Per-user Start menu links via IShellLinkW and IPersistFile."""
import ctypes as c
from ctypes import wintypes as w
import os,subprocess,tempfile,uuid,re
from contextlib import contextmanager
from pathlib import Path
from settings import ROOT
from installation import executable,desktop_executable

NAMES={'t3':'T3 Code','antigravity':'Antigravity','claude':'Claude Code','chatgpt':'ChatGPT','herdr':'Herdr App','herdrcli':'Herdr TUI'}
P=c.c_void_p
S=c.c_wchar_p

def programs():
    buf=c.create_unicode_buffer(260)
    c.oledll.shell32.SHGetFolderPathW(None,2,None,0,buf) # CSIDL_PROGRAMS
    return Path(buf.value)/'BubbleZip'

def desktop_folder():
    # CSIDL_DESKTOPDIRECTORY follows Windows folder redirection.
    buf = c.create_unicode_buffer(260)
    c.oledll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)
    folder = Path(buf.value)
    if not folder.is_absolute():
        raise OSError('Windows не вернула папку рабочего стола.')
    return folder

def guid(value):
    return c.create_string_buffer(uuid.UUID(value).bytes_le)

def call(obj,index,types,*args):
    vtable=c.cast(obj,c.POINTER(c.POINTER(P))).contents
    fn=c.WINFUNCTYPE(c.HRESULT,P,*types)(vtable[index])
    return fn(obj,*args)

@contextmanager
def link():
    ole=c.oledll.ole32
    ole.CoInitializeEx(None,2)
    obj,file=P(),P()
    try:
        ole.CoCreateInstance(guid('00021401-0000-0000-C000-000000000046'),None,1,
                             guid('000214F9-0000-0000-C000-000000000046'),c.byref(obj))
        call(obj,0,[P,P],guid('0000010b-0000-0000-C000-000000000046'),c.byref(file))
        yield obj,file
    finally:
        for ptr in (file,obj):
            if ptr:
                vt=c.cast(ptr,c.POINTER(c.POINTER(P))).contents
                c.WINFUNCTYPE(w.ULONG,P)(vt[2])(ptr)
        ole.CoUninitialize()

def inspect(path):
    with link() as (obj,file):
        call(file,5,[S,w.DWORD],str(path),0)
        buf=c.create_unicode_buffer(4096)
        call(obj,10,[S,c.c_int],buf,len(buf))
        args=buf.value
        call(obj,6,[S,c.c_int],buf,len(buf))
        desc=buf.value
        index=c.c_int()
        call(obj,16,[S,c.c_int,P],buf,len(buf),c.byref(index))
        return args,desc,buf.value

ICON_NAMES={'t3':'t3','herdr':'herdr','herdrcli':'herdr','chatgpt':'chatgpt',
            'claude':'claude','antigravity':'antigravity'}

def shortcut_icon(profile,*,desktop=False):
    from settings import profile_kind
    base=profile_kind(profile)
    if desktop and base!='claude':raise ValueError('desktop profile')
    if base in ICON_NAMES:
        path=ROOT/'icons'/(ICON_NAMES[base]+'.ico')
        if not path.is_file():raise FileNotFoundError('Missing packaged shortcut icon: '+str(path))
        return path
    try:return desktop_executable(profile=profile) if desktop else executable(profile)
    except FileNotFoundError:return ROOT/'runtime/pythonw.exe'

def same_icon(actual,expected):
    return os.path.normcase(os.path.normpath(actual))==os.path.normcase(os.path.normpath(str(expected)))

def launch_args(profile,desktop=False,*,codex=False):
    return subprocess.list2cmdline(['-B',str(ROOT/'actions.py'),
        'launch-codex' if codex else 'launch-host' if profile=='t3' else 'launch-desktop' if desktop else 'launch',
        profile,'--shortcut'])

def refresh_icons():
    """Update existing canonical Bubble links in this user's managed Start folder only."""
    from settings import profile_kind
    folder=programs()
    if not folder.is_dir():return 0
    count=0
    for dest in folder.glob('*.lnk'):
        try:
            if not dest.is_file() or dest.is_symlink():continue
            args,marker,old_icon=inspect(dest)
            if not marker.startswith('BubbleZip / '):continue
            profile=marker.removeprefix('BubbleZip / ')
            desktop=profile.endswith(' desktop')
            if desktop:profile=profile.removesuffix(' desktop')
            base=profile_kind(profile)
            if base not in ICON_NAMES or (desktop and base!='claude'):continue
            if args!=launch_args(profile,desktop):continue
            icon=shortcut_icon(profile,desktop=desktop)
            if same_icon(old_icon,icon):continue
            original=dest.read_bytes()
            # IPersistFile.Load the owned link; change only its icon field.
            with tempfile.TemporaryDirectory() as tmp:
                temp=Path(tmp)/'new.lnk'
                temp.write_bytes(original)
                with link() as (obj,file):
                    call(file,5,[S,w.DWORD],str(temp),0)
                    call(obj,17,[S,c.c_int],str(icon),0)
                    call(file,6,[S,w.BOOL],str(temp),True)
                a,m,i=inspect(temp)
                if (a,m)!=(args,marker) or not same_icon(i,icon):raise OSError('Shortcut icon verification failed')
                with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
                    staged=Path(out.name)
                    out.write(temp.read_bytes())
                try:
                    if dest.read_bytes()!=original:raise OSError('Shortcut changed while refreshing')
                    os.replace(staged,dest)
                finally:staged.unlink(missing_ok=True)
            count+=1
        except (OSError,ValueError) as exc:
            print('Skipped shortcut icon:',dest.name,str(exc))
    return count

def link_name(profile, desktop, codex):
    from profile_catalog import label
    name = NAMES.get(profile,label(profile))
    if desktop or codex:
        title = 'Claude Desktop' if desktop else 'Codex'
        name = title if profile in NAMES else title+' '+name
    name += ' Bubble'
    if profile not in NAMES:
        name=re.sub(r'[<>:"/\\|?*]+','_',name).strip(' .')+' '+profile.rsplit('-',1)[1][:8]
    return name

def desktop_status(profile, country):
    from settings import profile_kind
    from installation import codex_executable
    base = profile_kind(profile)
    if base not in ('chatgpt', 'claude', 'antigravity'):
        return []
    folder = desktop_folder()
    result = []
    variants = [False]
    if base == 'chatgpt':
        try:
            codex_executable(profile)
            variants.append(True)
        except FileNotFoundError:
            result.append('Codex CLI — файл не найден. Укажите путь к codex.exe.')
    for codex in variants:
        name = link_name(profile, False, codex)
        path = folder / f'{name} ({country}).lnk'
        try:
            if not path.is_file():
                status = 'отсутствует'
            else:
                args, marker, icon = inspect(path)
                expected = 'BubbleZip / '+profile+(' codex' if codex else '')
                if args != launch_args(profile, codex=codex) or marker != expected:
                    status = 'другая команда запуска'
                elif not same_icon(icon, shortcut_icon(profile)):
                    status = 'неверный значок'
                else:
                    status = 'команда и значок проверены'
        except OSError as exc:
            status = f'ошибка чтения {exc}'
        result.append(f'Рабочий стол · {path.name} — {status}')
    return result

def sync(profile,country,*,desktop=False,codex=False):
    from settings import profile_kind
    from profile_catalog import label
    if desktop and profile_kind(profile)!='claude':raise ValueError('desktop profile')
    folder=programs()
    folder.mkdir(parents=True,exist_ok=True)
    base = profile_kind(profile)
    if codex and base != 'chatgpt':
        raise ValueError('Codex requires a ChatGPT profile')
    name = link_name(profile, desktop, codex)
    dest=folder/f'{name} ({country}).lnk'
    target=ROOT/'runtime/pythonw.exe'
    args=launch_args(profile,desktop,codex=codex)
    marker='BubbleZip / '+profile+(' desktop' if desktop else ' codex' if codex else '')
    icon=shortcut_icon(profile,desktop=desktop)
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)/'new.lnk'
        with link() as (obj,file):
            call(obj,20,[S],str(target))
            call(obj,9,[S],str(ROOT))
            call(obj,11,[S],args)
            call(obj,7,[S],marker)
            call(obj,17,[S,c.c_int],str(icon),0)
            call(file,6,[S,w.BOOL],str(temp),True)
        actual_args,actual_marker,actual_icon=inspect(temp)
        if (actual_args,actual_marker)!=(args,marker) or not same_icon(actual_icon,icon):
            raise OSError('Shortcut verification failed (arguments, description or icon)')
        payload = temp.read_bytes()
    install_link(dest, payload, args, marker, name)
    if base in ('antigravity', 'chatgpt', 'claude') and not desktop:
        install_link(desktop_folder()/dest.name, payload, args, marker, name)
    return dest

def install_link(dest, payload, args, marker, name):
    from diagnostics import event
    folder = dest.parent
    if dest.is_symlink() or (dest.exists() and inspect(dest)[:2] != (args, marker)):
        raise FileExistsError(f'На месте ярлыка уже есть другой файл: {dest}')
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
        staged = Path(out.name)
    try:
        staged.write_bytes(payload)
        os.replace(staged, dest)
    finally:
        staged.unlink(missing_ok=True)
    if dest.read_bytes() != payload:
        raise OSError(f'Ошибка проверки записанного ярлыка {dest}')
    event('actions', f'{marker}: ярлык проверен {dest}')
    pattern = re.compile(re.escape(name) + r' \([A-Z]{2}\)\.lnk')
    for old in folder.iterdir():
        if old == dest or not pattern.fullmatch(old.name) or old.is_symlink():
            continue
        if old.is_file() and inspect(old)[:2] == (args, marker):
            old.unlink()

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--refresh-icons']:
        print('Updated BubbleZip shortcut icons:',refresh_icons())
    else:sys.exit(2)
