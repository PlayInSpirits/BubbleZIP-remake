"""Windows-only controls for the installed BubbleZip service."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time

from diagnostics import event
from sandbox import SB, box
from service import NAME
from settings import ROOT, profile_ports
from updater import HIDDEN, lease

SYSTEM = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
MODES = ('engine-stop', 'engine-start', 'engine-auto', 'engine-manual')


def automatic():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SYSTEM\\CurrentControlSet\\Services\\' + NAME) as key:
        return winreg.QueryValueEx(key, 'Start')[0] == 2


def state():
    from ctypes import wintypes as w
    api = ctypes.WinDLL('advapi32', use_last_error=True)
    api.OpenSCManagerW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    api.OpenSCManagerW.restype = w.HANDLE
    api.OpenServiceW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD]
    api.OpenServiceW.restype = w.HANDLE
    api.CloseServiceHandle.argtypes = [w.HANDLE]
    api.QueryServiceStatus.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    manager = api.OpenSCManagerW(None, None, 1)
    if not manager:
        raise ctypes.WinError(ctypes.get_last_error())
    service = None
    try:
        service = api.OpenServiceW(manager, NAME, 4)
        status = (w.DWORD * 7)()
        if not service or not api.QueryServiceStatus(service, status):
            raise ctypes.WinError(ctypes.get_last_error())
        return status[1]
    finally:
        if service:
            api.CloseServiceHandle(service)
        api.CloseServiceHandle(manager)


def session_guard():
    # Keep a shared lease through launch and through the monitor's lifetime.
    active = lease(False, 'sessions')
    if active:
        gate = lease(False, 'shutdown')
        if gate:
            gate.close()
            return active
        active.close()
    raise ValueError('BubbleZip завершает сеансы. Повторите после запуска службы.')


def sandbox_command(section, option):
    return subprocess.check_output([SB/'Start.exe', '/box:'+section, option],
                                   timeout=8, creationflags=HIDDEN)


def processes(section):
    fields = sandbox_command(section, '/listpids').split()
    if not fields or not all(item.isdigit() for item in fields) or int(fields[0]) != len(fields)-1:
        raise ValueError('Не удалось проверить процессы '+section)
    return [int(item) for item in fields[1:]]


def service_command(command, *args):
    subprocess.run([SYSTEM/'sc.exe', command, NAME, *args], check=True,
                   timeout=15, creationflags=HIDDEN)
    if command == 'config':
        return
    target = 1 if command == 'stop' else 4
    deadline = time.monotonic() + 40
    while state() != target:
        if time.monotonic() >= deadline:
            raise TimeoutError('Служба не подтвердила смену состояния.')
        time.sleep(.25)


def stop_all():
    gate = lease(True, 'shutdown')
    if not gate:
        raise ValueError('Уже выполняется завершение.')
    with gate:
        sections = [box(name) for name in (*profile_ports(), 't3')]
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            for section in sections:
                pids = processes(section)
                if pids:
                    event('actions', f'{section}: завершение PID {pids}')
                    sandbox_command(section, '/terminate')
            idle = lease(True, 'sessions')
            if idle:
                with idle:
                    if not any(processes(section) for section in sections):
                        event('actions', 'Сеансы завершены. Останавливаем BubbleZipEngine.')
                        if state() != 1:
                            service_command('stop')
                        return
            time.sleep(.3)
    raise TimeoutError('Остались активные сеансы BubbleZip.')


def elevated(mode):
    if mode == 'engine-stop':
        stop_all()
    elif mode == 'engine-start':
        if state() != 4:
            service_command('start')
    elif mode in ('engine-auto', 'engine-manual'):
        enabled = mode == 'engine-auto'
        service_command('config', 'start=', 'auto' if enabled else 'demand')
        if automatic() != enabled:
            raise ValueError('Windows не подтвердила настройку автозапуска.')
    else:
        raise ValueError('Неизвестная команда службы.')


def request(mode):
    if mode not in MODES:
        raise ValueError('Неизвестная команда службы.')
    script = """$ErrorActionPreference='Stop'
$p=Start-Process -FilePath $env:BZ_PY -ArgumentList $env:BZ_ARGS -Verb RunAs -Wait -PassThru
exit $p.ExitCode"""
    args = subprocess.list2cmdline(['-I','-B',str(ROOT/'engine_control.py'),mode])
    result = subprocess.run([SYSTEM/'WindowsPowerShell/v1.0/powershell.exe','-NoProfile',
                             '-NonInteractive','-Command',script], creationflags=HIDDEN,
                            env=dict(os.environ,BZ_PY=sys.executable,BZ_ARGS=args))
    if result.returncode:
        raise ValueError('Команда не завершена. Проверьте подтверждение UAC и журнал.')
    return {'engine-auto':'Автозапуск включён.', 'engine-manual':'Автозапуск отключён.',
            'engine-stop':'BubbleZip остановлен.', 'engine-start':'BubbleZip запущен.'}[mode]


if __name__ == '__main__':
    try:
        if not ctypes.windll.shell32.IsUserAnAdmin():
            raise PermissionError('Требуются права администратора.')
        elevated(sys.argv[1])
    except Exception as exc:
        event('actions', f'Управление службой: {type(exc).__name__}: {exc}', True)
        sys.exit(1)
