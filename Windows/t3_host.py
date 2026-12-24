"""Experimental native Windows T3 Desktop, only entered inside verified Sandboxie."""
from pathlib import Path
import os,json,shutil,tempfile,struct
from profile_catalog import safe_path
DRIVERS={'codex':'codex','claudeAgent':'claude','antigravity':'agy'}

def valid_binary(path):
    try:
        p=Path(path)
        if not p.is_absolute() or p.suffix.lower()!='.exe' or not p.is_file():return False
        safe_path(p)
        if not (p.parent/'resources/app.asar').is_file():return False
        with p.open('rb') as f:
            if f.read(2)!=b'MZ':return False
            f.seek(0x3c);off=struct.unpack('<I',f.read(4))[0]
            if off>16*1024**2:return False
            f.seek(off)
            if f.read(4)!=b'PE\x00\x00':return False
            f.seek(off+24+68)
            return struct.unpack('<H',f.read(2))[0]==2
    except (OSError,ValueError,struct.error):return False

def executable(saved=None):
    if saved:
        if valid_binary(saved):return Path(saved)
        raise FileNotFoundError('Нужен исполняемый T3 Code Desktop, не скрипт запуска.')
    local=Path(os.environ.get('LOCALAPPDATA',Path.home()))
    pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
    for p in (shutil.which('t3code.exe'),local/'Programs/T3 Code/T3 Code.exe',local/'Programs/t3code/t3code.exe',pf/'T3 Code/T3 Code.exe'):
        if p and valid_binary(p):return Path(p)
    raise FileNotFoundError('Выберите T3 Code Desktop EXE.')

def pin_settings(data,bin_root):
    if not isinstance(data,dict):raise ValueError('Некорректные настройки T3.')
    instances=data.setdefault('providerInstances',{})
    if not isinstance(instances,dict) or any(k not in DRIVERS for k in instances):raise ValueError('Неизвестный провайдер T3; запуск заблокирован.')
    for driver,command in DRIVERS.items():
        row=instances.setdefault(driver,{'driver':driver})
        if not isinstance(row,dict) or row.get('driver',driver)!=driver:raise ValueError('Конфликт драйвера T3.')
        row['driver']=driver
        cfg=row.setdefault('config',{})
        if not isinstance(cfg,dict):raise ValueError('Недопустимый драйвер T3.')
        path=bin_root/(command+'.exe')
        if not path.is_file():raise ValueError('Нет защищённого перенаправителя T3.')
        cfg['binaryPath']=str(path)
        if driver=='codex':cfg['setupMode']='existing'
    return data

def prepare(env,home,bin_root):
    from profile_catalog import atomic
    # Do not silently override an administrator policy; support requires a native test.
    for root in (Path(os.environ.get('ProgramData',r'C:\ProgramData')),Path(os.environ.get('APPDATA',Path.home()))):
        if (root/'t3code/policy.json').exists():raise ValueError('Управляемая политика T3 не поддержана.')
    home=safe_path(home)
    state=safe_path(home/'t3');state.mkdir(parents=True,exist_ok=True)
    folder=safe_path(state/'userdata');folder.mkdir(parents=True,exist_ok=True)
    settings=safe_path(folder/'settings.json')
    data=json.loads(settings.read_text(encoding='utf8')) if settings.is_file() else {}
    atomic(settings,json.dumps(pin_settings(data,bin_root),ensure_ascii=False,indent=2))
    env={k:v for k,v in env.items() if not k.startswith('T3CODE_') and not k.lower().endswith('_proxy')}
    env.update(T3CODE_HOME=str(state),BUBBLE_T3_LOCAL_UI='1')
    return env

def desktop(path):
    if not valid_binary(path):raise ValueError('Неверный T3 Desktop.')
    return Path(path)
