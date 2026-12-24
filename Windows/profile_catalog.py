"""Named profiles with stable, disjoint broker ports. No secrets in catalog."""
import json,re,secrets,os,tempfile
from pathlib import Path
KINDS={'chatgpt':'ChatGPT','claude':'Claude Code','antigravity':'Antigravity'}
HOSTS=('herdr','herdrcli','t3')
ID=re.compile(r'(chatgpt|claude|antigravity)-[a-f0-9]{16}\Z')
FIRST,LAST=37468,37531
# Windows profiles inherit the restricted user and LocalService ACL from setup.
PROFILE_MODE = 0o777 if os.name == 'nt' else 0o700

def data():
    from settings import DATA
    safe_path(DATA.parent);return safe_path(DATA)

def running(name):
    folder=safe_path(data()/name)
    if not folder.is_dir():return False
    from PyQt6.QtCore import QLockFile
    lock=QLockFile(str(folder/'client.lock'))
    lock.setStaleLockTime(0)
    if lock.tryLock(0):
        lock.unlock()
        return False
    return True

def safe_path(p):
    import stat
    if p.is_symlink() or getattr(p,'is_junction',lambda:False)():raise ValueError('Недопустимая ссылка в профиле.')
    try:
        if getattr(p.lstat(),'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0):raise ValueError('Недопустимая точка повторного анализа.')
    except FileNotFoundError:pass
    return p

def atomic(path,data):
    safe_path(path);safe_path(path.parent)
    path.parent.mkdir(mode=PROFILE_MODE,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        f.write(data)
    try:os.replace(f.name,path)
    finally:Path(f.name).unlink(missing_ok=True)

def valid_label(value):
    return isinstance(value,str) and 0<len(value.strip())<=60 and all(c.isprintable() for c in value)

def _load():
    path=safe_path(data()/'profile-catalog.json')
    if not path.exists():return {}
    raw=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(raw,dict) or len(raw)>LAST-FIRST+1:raise ValueError('Неверный каталог профилей.')
    used=set()
    labels={x.casefold() for x in (*KINDS.values(),'Herdr App','Herdr TUI','T3 Code')}
    for key,row in raw.items():
        if not ID.fullmatch(key) or not isinstance(row,dict) or set(row)!={'label','port'}:raise ValueError('Неверный каталог профилей.')
        label,port=row['label'],row['port']
        if not valid_label(label) or label.casefold() in labels or type(port)!=int or not FIRST<=port<=LAST or port in used:raise ValueError('Конфликт профилей/портов.')
        used.add(port);labels.add(label.casefold())
    return raw

def catalog():return {k:v['label'] for k,v in _load().items()}
def ports():return {k:v['port'] for k,v in _load().items()}
def ids():return tuple(catalog())
def syntax_kind(profile):
    if profile in KINDS or profile in HOSTS:return profile
    m=ID.fullmatch(profile)
    if m:return m.group(1)
    raise ValueError('Неизвестный профиль.')
def kind(profile):
    result=syntax_kind(profile)
    if profile not in KINDS and profile not in HOSTS and profile not in catalog():raise ValueError('Неизвестный профиль.')
    return result
def label(profile):
    from settings import CLIENTS
    return catalog().get(profile,CLIENTS.get(profile,'T3 Code' if profile=='t3' else profile))
def profile_labels():
    from settings import CLIENTS
    return {**CLIENTS,'t3':'T3 Code',**catalog()}
def acquire(path):
    from PyQt6.QtCore import QLockFile
    safe_path(path);safe_path(path.parent);path.parent.mkdir(mode=PROFILE_MODE,parents=True,exist_ok=True)
    lock=QLockFile(str(path));lock.setStaleLockTime(0)
    if not lock.tryLock(300):
        if os.name == 'nt':
            from diagnostics import event
            ok, pid, _, app = lock.getLockInfo()
            owner = f'{Path(app).name}, PID {pid}' if ok else 'владелец неизвестен'
            event('actions', f'{path.parent.name}/{path.name}: {lock.error().name}, {owner}')
        if lock.error() == QLockFile.LockError.PermissionError:
            raise ValueError(f'Нет прав на запись в {path.parent}. Повторите установку BubbleZip под своей учётной записью.')
        if lock.error() != QLockFile.LockError.LockFailedError:
            raise ValueError(f'Ошибка блокировки {path} ({lock.error().name}).')
        if path.name == 'client.lock':
            raise ValueError(f'Занят профиль {label(path.parent.name)}. Закройте его сеанс в BubbleZip и повторите сохранение.')
        raise ValueError('Каталог профилей занят. Повторите попытку.')
    return lock
def add(base,name):
    if base not in KINDS or not valid_label(name):raise ValueError('Укажите тип и название профиля.')
    name=name.strip();lock=acquire(data()/'catalog.lock')
    try:
        values=_load()
        if name.casefold() in {v.casefold() for v in profile_labels().values()}:raise ValueError('Имя профиля уже существует.')
        port=next((x for x in range(FIRST,LAST+1) if x not in {v['port'] for v in values.values()}),None)
        if port is None:raise ValueError('Достигнут лимит профилей.')
        key=base+'-'+secrets.token_hex(8)
        (data()/key).mkdir(mode=PROFILE_MODE)
        atomic(data()/'profile-catalog.json',json.dumps({**values,key:{'label':name,'port':port}},ensure_ascii=False))
        return key
    finally:lock.unlock()
def choices(base):
    if base not in KINDS:raise ValueError('Неизвестный агент.')
    return [base]+[p for p in ids() if kind(p)==base]
def selection(host):
    if host not in HOSTS:raise ValueError('Неизвестная оболочка.')
    path=safe_path(data()/host/'agent-profiles.json')
    if not path.exists():return dict(zip(KINDS,KINDS))
    value=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(value,dict) or set(value)!=set(KINDS) or any(kind(p)!=k for k,p in value.items()):raise ValueError('Некорректный выбор агента.')
    return value
def set_selection(host,base,profile):
    if host not in HOSTS or base not in KINDS or kind(profile)!=base:raise ValueError('Профиль не соответствует агенту.')
    lock=acquire(data()/host/'client.lock')
    try:
        value=selection(host);value[base]=profile
        atomic(data()/host/'agent-profiles.json',json.dumps(value))
    finally:lock.unlock()
