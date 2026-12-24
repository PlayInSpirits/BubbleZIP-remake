"""Per-user Start menu links via IShellLinkW and IPersistFile."""
import ctypes as c
from ctypes import wintypes as w
import os,subprocess,tempfile,uuid,re
from contextlib import contextmanager
from pathlib import Path
from settings import ROOT
from installation import executable,desktop_executable

NAMES={'t3':'T3 Code','antigravity':'Antigravity','claude':'Claude Code','chatgpt':'ChatGPT','zcode':'ZCode','herdr':'Herdr App','herdrcli':'Herdr TUI','zcodecli':'ZCode CLI'}
P=c.c_void_p
S=c.c_wchar_p

def programs():
    buf=c.create_unicode_buffer(260)
    c.oledll.shell32.SHGetFolderPathW(None,2,None,0,buf) # CSIDL_PROGRAMS
    return Path(buf.value)/'BubbleZip'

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

def sync(profile,country,*,desktop=False):
    from settings import profile_kind
    from profile_catalog import label
    if desktop and profile_kind(profile)!='claude':raise ValueError('desktop profile')
    folder=programs()
    folder.mkdir(parents=True,exist_ok=True)
    name=('Claude Desktop' if desktop else NAMES.get(profile,label(profile)))+' Bubble'
    if profile not in NAMES:
        name=re.sub(r'[<>:"/\\|?*]+','_',name).strip(' .')+' '+profile.rsplit('-',1)[1][:8]
    dest=folder/f'{name} ({country}).lnk'
    target=ROOT/'runtime/pythonw.exe'
    args=subprocess.list2cmdline(['-B',str(ROOT/'actions.py'),'launch-host' if profile=='t3' else 'launch-desktop' if desktop else 'launch',profile,'--shortcut'])
    marker='BubbleZip / '+profile+(' desktop' if desktop else '')
    try:icon=desktop_executable(profile=profile) if desktop else executable(profile)
    except FileNotFoundError:icon=target
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)/'new.lnk'
        with link() as (obj,file):
            call(obj,20,[S],str(target))
            call(obj,9,[S],str(ROOT))
            call(obj,11,[S],args)
            call(obj,7,[S],marker)
            call(obj,17,[S,c.c_int],str(icon),0)
            call(file,6,[S,w.BOOL],str(temp),True)
        if inspect(temp)[:2]!=(args,marker):raise OSError('Shortcut verification failed')
        if dest.exists() and inspect(dest)[1]!=marker:raise OSError('Shortcut name conflict')
        # The menu may live on a different volume from TEMP.
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
            staged=Path(out.name)
            out.write(temp.read_bytes())
        try:os.replace(staged,dest)
        finally:staged.unlink(missing_ok=True)
    for old in folder.glob(name+' (??).lnk'):
        if old!=dest and inspect(old)[1]==marker:old.unlink()
    return dest
