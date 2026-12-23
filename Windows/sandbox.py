from settings import *
from agent_route import allowed_ports
import subprocess
SB=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Sandboxie-Plus'
def box(name):return 'BubbleZip'+name.capitalize()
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
            ini('query',section,'UseRuleSpecificity')!=['y'] or
            [x.rstrip(chr(92)+'/').casefold() for x in ini('query',section,'ClosedFilePath')]
                !=[str(DATA).rstrip(chr(92)+'/').casefold()]):
        raise ValueError('Проверьте правила Sandboxie, WFP и защиту файлов профилей. Запуск заблокирован.')
    drives=ini('query',section,'OpenFilePath')
    if drives and not set(d.casefold() for d in drives)<=set(d.casefold() for d in local_drives()):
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
    drives=list(local_drives()) if '--disks' in sys.argv else []
    if '--disks' in sys.argv and not drives:raise ValueError('Нет локальных дисков')

    ini('set','GlobalSettings','NetworkEnableWFP','y')
    for name in PROFILES:
        b=box(name)
        if '--new-only' in sys.argv and (name not in ('zcode','herdr','zcodecli','herdrcli') or ini('query',b,'NetworkAccess')):continue
        ini('set',b,'Enabled','y')
        ini('set',b,'NetworkAccess',rules(name)[0])
        for entry in rules(name)[1:]:ini('append',b,'NetworkAccess',entry)
        ini('set',b,'ClosedFilePath',str(DATA))
        ini('set',b,'UseRuleSpecificity','y')
        if drives:ini('set',b,'OpenFilePath',drives[0])
        elif ini('query',b,'OpenFilePath'):ini('set',b,'OpenFilePath')
        for drive in drives[1:]:ini('append',b,'OpenFilePath',drive)
        if sorted(ini('query',b,'OpenFilePath'))!=sorted(drives):
            raise ValueError('Не удалось проверить доступ к дискам')
        ini('set',b,'AutoDelete','n')
        verify(name)
    subprocess.run([SB/'Start.exe','/reload'],check=True,timeout=15)
if __name__=='__main__':configure()
