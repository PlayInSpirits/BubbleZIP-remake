"""Install the Windows service under LocalService. Run using Setup.cmd."""
import ctypes,sys,subprocess,shutil,time,os
from pathlib import Path
from settings import DATA,ROOT
from sandbox import SB
from service import NAME
base=Path(os.environ['ProgramFiles'])/'BubbleZip'
menu=Path(os.environ['ProgramData'])/'Microsoft/Windows/Start Menu/Programs/BubbleZip.lnk'
sc=Path(os.environ['SystemRoot'])/'System32/sc.exe'
def run(*a):
    subprocess.run(list(map(str,a)),check=True)
def query():
    return subprocess.run([sc,'query',NAME],capture_output=True)
def halt():
    if query().returncode==0:
        result=subprocess.run([sc,'stop',NAME],capture_output=True)
        if result.returncode and b'STOPPED' not in query().stdout:raise RuntimeError('Failed to stop BubbleZipEngine.')
        for _ in range(50):
            if b'STOPPED' in query().stdout:return
            time.sleep(.4)
        raise RuntimeError('Stop BubbleZipEngine in services.msc and try again.')
def preflight():
    import updater
    if '--update' in sys.argv:
        if not updater.updating():raise RuntimeError('Update guard is not held')
        lease=None
    else:
        lease=updater.lease(True)
    try:
        locked = updater.active_profiles()
        if locked:
            raise RuntimeError('Закройте сеансы BubbleZip и повторите установку. Заняты профили ' + ', '.join(locked))
        if not lease and '--update' not in sys.argv:
            raise RuntimeError('Не удалось получить исключительный доступ к BubbleZip. Проверьте запущенные сеансы и обновления.')
    except Exception:
        if lease:lease.close()
        raise
    return lease
def main():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError('Right-click Setup.cmd and select Run as administrator.')
    if '--remove' in sys.argv:
        active_gate=preflight()
        halt()
        if query().returncode==0:run(sc,'delete',NAME)
        menu.unlink(missing_ok=True)
        print('Service removed. Profiles, Sandboxie rules and program files retained.')
        return
    if not all((SB/f).is_file() for f in ('SbieIni.exe','Start.exe')):
        raise RuntimeError('Install Sandboxie Plus in Program Files first.')
    if ROOT==base:raise RuntimeError('Run from a separate extracted folder.')
    print('BubbleZip: one user / PC. Закройте только панель и сеансы BubbleZip.')
    print('Installs an automatic LocalService service, enables Sandboxie WFP globally')
    print('and sets rules for managed base, named agent and T3 local boxes.')
    print('The current Windows user will manage profiles. Existing profiles are kept.')
    if '--wizard' not in sys.argv and input('Type YES to continue: ').strip()!='YES':return
    if (DATA/'panel.lock').exists():
        from PyQt6.QtCore import QLockFile
        panel=QLockFile(str(DATA/'panel.lock'))
        if not panel.tryLock(0):raise RuntimeError('Close BubbleZip before updating.')
        panel.unlock()
    print('Проверка запущенных клиентов')
    active_gate=preflight()
    halt()
    print('Копирование файлов')
    base.mkdir(exist_ok=True)
    if base.is_junction() or base.is_symlink():raise RuntimeError('Invalid install path')
    shutil.copytree(ROOT,base,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    sid=subprocess.check_output(['whoami.exe','/user','/fo','csv','/nh']).decode('ascii','ignore').strip().split(',')[-1].strip('"')
    if not sid.startswith('S-1-'):raise RuntimeError('Cannot determine user SID')
    for folder in [DATA.parent,DATA]:
        if folder.is_symlink() or folder.is_junction():raise RuntimeError('Invalid data path')
        folder.mkdir(exist_ok=True)
        run('icacls.exe',folder,'/inheritance:r','/grant:r','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F',
            '*S-1-5-19:(OI)(CI)RX','*'+sid+':(OI)(CI)M')
    # Older installs created protected, admin-only directories during UAC.
    # Restore inheritance on managed folders only, without walking user files.
    from settings import profile_ports
    from profile_catalog import safe_path
    for name in (*profile_ports(), 't3'):
        folder = safe_path(DATA / name)
        folder.mkdir(exist_ok=True)
        run('icacls.exe', folder, '/reset', '/L')
    print('Применение сетевых правил Sandboxie')
    logs=base/'Logs'
    if logs.is_symlink() or logs.is_junction():raise RuntimeError('Invalid log directory')
    logs.mkdir(exist_ok=True)
    run('icacls.exe',logs,'/inheritance:r','/grant:r','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F',
        '*S-1-5-19:(OI)(CI)M','*'+sid+':(OI)(CI)RX')
    py=base/'runtime/python.exe'
    if '--update' in sys.argv:run(py,'-B',base/'sandbox.py','--new-only')
    else:run(py,'-B',base/'sandbox.py',*(['--disks'] if '--disks' in sys.argv else []))
    print('Регистрация и запуск службы BubbleZipEngine')
    image=f'"{py}" -B "{base / "service.py"}"'
    cmd='config' if query().returncode==0 else 'create'
    from engine_control import automatic
    startup = 'auto' if cmd == 'create' or automatic() else 'demand'
    run(sc,cmd,NAME,'binPath=',image,'start=',startup,'obj=',r'NT AUTHORITY\LocalService','DisplayName=','Bubble - Profile Network Service')
    run(sc,'failure',NAME,'reset=','86400','actions=','restart/5000/restart/15000/restart/30000')
    run(sc,'failureflag',NAME,'1')
    run(sc,'start',NAME)
    print('Создание ярлыков')
    run('powershell.exe','-NoProfile','-NonInteractive','-Command',"""
$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'BubbleZip'
$link=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $env:ProgramData 'Microsoft\\Windows\\Start Menu\\Programs\\BubbleZip.lnk'))
$link.TargetPath=Join-Path $root 'runtime\\pythonw.exe'
$link.Arguments='-B gui.py'
$link.WorkingDirectory=$root
$link.IconLocation=(Join-Path $root 'icons\bubblezip.ico') + ',0'
$link.Save()
""")
    time.sleep(2)
    if b'RUNNING' not in query().stdout:raise RuntimeError('Check BubbleZipEngine in services.msc')
    run(py,'-B',base/'shortcut.py','--refresh-icons')
    print('Installed. Restart Windows for WFP, then open BubbleZip from Start.')
if __name__=='__main__':
    try:main()
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print('Ошибка установки:',exc)
        sys.exit(1)
