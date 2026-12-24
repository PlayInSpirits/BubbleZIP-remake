"""Named independently routed profiles and explicit per-host route selections."""
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

KINDS={'chatgpt':'ChatGPT','claude':'Claude Code','antigravity':'Antigravity'}
HOSTS=('t3','herdr','herdrcli')
ID=re.compile(r'(chatgpt|claude|antigravity)-[a-f0-9]{16}\Z')


def root():return Path.home()/'.local/share/bubblezip-custom-profiles'
def control_root():return Path.home()/'.local/state/bubblezip-profile-control'
def catalog_file():return control_root()/'catalog.json'
def legacy_catalog():return Path.home()/'.local/share/bubblezip-profile-catalog.json'
def selection_file(host):
    if host not in HOSTS:raise ValueError('Неизвестная оболочка.')
    return control_root()/(host+'.json')


def atomic(path,data):
    if path.is_symlink():raise ValueError('Недопустимая ссылка в настройках профилей.')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)


def catalog():
    p=catalog_file()
    if not p.exists():p=legacy_catalog()
    if not p.exists():return {}
    if p.is_symlink():raise ValueError('Недопустимый каталог профилей.')
    raw=json.loads(p.read_text())
    if not isinstance(raw,dict):raise ValueError('Неверный каталог профилей.')
    for key,label in raw.items():
        if not ID.fullmatch(key) or not valid_label(label):raise ValueError('Неверный каталог профилей.')
    return raw


def valid_label(label):
    return isinstance(label,str) and 0<len(label.strip())<=60 and all(c.isprintable() for c in label)


def kind(profile):
    if profile in KINDS or profile in HOSTS:return profile
    m=ID.fullmatch(profile)
    if m and profile in catalog():return m.group(1)
    raise ValueError('Неизвестный профиль.')


def label(profile):
    return catalog()[profile] if ID.fullmatch(profile) and profile in catalog() else KINDS.get(profile,profile)


def ids():return tuple(catalog())


def add(base,name):
    if base not in KINDS or not valid_label(name):raise ValueError('Укажите тип и название профиля.')
    name=name.strip()
    initialize()
    p=catalog_file()
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=p.with_suffix('.lock')
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+b') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        data=catalog()
        if name.casefold() in {v.casefold() for v in (*KINDS.values(),'Herdr App','Herdr TUI','T3 Code',*data.values())}:raise ValueError('Профиль с таким названием уже есть.')
        key=base+'-'+secrets.token_hex(8)
        if root().is_symlink():raise ValueError('Недопустимая ссылка на каталог профилей.')
        root().mkdir(mode=0o700,parents=True,exist_ok=True)
        (root()/key).mkdir(mode=0o700)
        atomic(p,json.dumps({**data,key:name},ensure_ascii=False))
        return key


def choices(base):
    return [base]+[p for p in ids() if kind(p)==base]


def host_folder(host):
    from settings import profile_paths
    if host=='t3':
        from t3_host import state_dir
        return state_dir()
    if host not in HOSTS:raise ValueError('Неизвестная оболочка.')
    return profile_paths(host)[0]


def selection(host):
    path=selection_file(host)
    if not path.exists():path=host_folder(host)/'agent-profiles.json'
    if path.is_symlink():raise ValueError('Недопустимая ссылка на выбор агентов.')
    if not path.exists():return dict(zip(KINDS,KINDS))
    data=json.loads(path.read_text())
    if not isinstance(data,dict) or set(data)!=set(KINDS) or any(kind(p)!=k for k,p in data.items()):
        raise ValueError('Неизвестный или несовместимый профиль агента. Запуск заблокирован.')
    return data


def initialize():
    root=control_root()
    if root.is_symlink():raise ValueError('Недопустимый каталог метаданных профилей.')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    info=root.stat()
    if info.st_uid!=os.getuid() or info.st_mode & 0o022:raise ValueError('Небезопасный каталог метаданных профилей.')
    fd=os.open(root/'migration.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+b') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        if not catalog_file().exists():atomic(catalog_file(),json.dumps(catalog(),ensure_ascii=False))
        for host in HOSTS:
            path=selection_file(host)
            if not path.exists():atomic(path,json.dumps(selection(host),ensure_ascii=False))
    return root

def set_selection(host,base,profile):
    if base not in KINDS or kind(profile)!=base:raise ValueError('Профиль не соответствует агенту.')
    initialize()
    folder=host_folder(host);folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(folder/'desktop.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+b') as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Закройте '+host+' перед сменой профилей.') from None
        data=selection(host);data[base]=profile
        atomic(selection_file(host),json.dumps(data))


if __name__=='__main__':initialize()
