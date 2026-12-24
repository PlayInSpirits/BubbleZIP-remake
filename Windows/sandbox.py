from settings import *
from agent_route import allowed_ports
import subprocess
SB=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Sandboxie-Plus'
def box(name):
    if name in PROFILES or name=='t3':return 'BubbleZip'+name.capitalize()
    from profile_catalog import syntax_kind
    base=syntax_kind(name)
    return 'BZ_'+{'chatgpt':'G','claude':'C','antigravity':'A'}[base]+'_'+name.rsplit('-',1)[1]
def rules(name):
    entries=['*,Allow;Port='+str(port)+';Address=127.0.0.1;Protocol=TCP' for port in allowed_ports(name)]
    return [*entries,'*,Block']
def ini(*args):
    cmd=SB/'SbieIni.exe'
    if not cmd.is_file():raise ValueError('Установите Sandboxie Plus в Program Files.')
    r=subprocess.run([cmd,*args],capture_output=True,timeout=12,creationflags=0x08000000)
    if r.returncode:raise ValueError('Ошибка настройки Sandboxie Plus.')
    data=r.stdout
    return [s.strip() for s in data.decode('utf-16-le' if b'\0' in data else 'utf8','replace').lstrip('\ufeff').splitlines() if s.strip()]
def verify(name):
    section=box(name)
    if (ini('query','GlobalSettings','NetworkEnableWFP')!=['y'] or
            sorted(ini('query',section,'NetworkAccess'))!=sorted(rules(name)) or
            ini('query',section,'Enabled')!=['y'] or
            ini('query',section,'UseRuleSpecificity')!=['n'] or
            [x.rstrip(chr(92)+'/').casefold() for x in ini('query',section,'ClosedFilePath')]
                !=[str(DATA).rstrip(chr(92)+'/').casefold()]):
        raise ValueError('Проверьте правила Sandboxie, WFP и защиту файлов профилей. Запуск заблокирован.')
    drives=ini('query',section,'OpenFilePath')
    if drives and (name not in PROFILES or not set(d.casefold() for d in drives)<=set(d.casefold() for d in local_drives())):
        raise ValueError('Обнаружено неожиданное разрешение доступа к файлам. Запуск заблокирован.')
def local_drives():
    import ctypes,string
    drives=ctypes.windll.kernel32.GetLogicalDrives()
    for i,letter in enumerate(string.ascii_uppercase):
        drive=letter+':'+chr(92)
        if drives & (1<<i) and ctypes.windll.kernel32.GetDriveTypeW(drive)==3:
            yield drive

def configure():
    import sys
    from profile_catalog import acquire
    sync='--sync-catalog' in sys.argv or '--new-only' in sys.argv
    names=tuple(profile_ports())+('t3',)
    # Never rewrite rules under a running host/client. All managed locks held
    # until reload and verification finish; no unrelated boxes changed.
    held=[]
    try:
        for name in sorted(names):held.append(acquire(profile_paths(name)[0]/'client.lock'))
        drives=list(local_drives()) if '--disks' in sys.argv else []
        if '--disks' in sys.argv and not drives:raise ValueError('Нет локальных дисков')
        ini('set','GlobalSettings','NetworkEnableWFP','y')
        for name in names:
            b=box(name)
            old_drives=ini('query',b,'OpenFilePath') if sync and name in PROFILES else drives if name in PROFILES else []
            if name not in PROFILES:old_drives=[]
            if old_drives and not set(d.casefold() for d in old_drives)<=set(d.casefold() for d in local_drives()):raise ValueError('Недопустимый доступ к дискам.')
            entries=rules(name)
            ini('set',b,'Enabled','y')
            ini('set',b,'NetworkAccess',entries[0])
            for entry in entries[1:]:ini('append',b,'NetworkAccess',entry)
            ini('set',b,'ClosedFilePath',str(DATA))
            # NetworkAccess uses its own WFP rule ordering. Reset the old supporter-only path option.
            ini('set',b,'UseRuleSpecificity','n')
            if old_drives:ini('set',b,'OpenFilePath',old_drives[0])
            elif ini('query',b,'OpenFilePath'):ini('set',b,'OpenFilePath')
            for drive in old_drives[1:]:ini('append',b,'OpenFilePath',drive)
            if sorted(ini('query',b,'OpenFilePath'))!=sorted(old_drives):raise ValueError('Не удалось проверить доступ к дискам')
            ini('set',b,'AutoDelete','n')
            verify(name)
        subprocess.run([SB/'Start.exe','/reload'],check=True,timeout=15)
        for name in names:verify(name)
    finally:
        for lock in held:lock.unlock()
if __name__=='__main__':configure()
