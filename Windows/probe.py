"""Executed only inside selected Sandboxie box. Refuse direct TCP/UDP."""
import os,sys,http.client,socket,ssl,json
from guard import require

# Sandboxie virtualizes file writes. Return the failed test through Start.exe
# /wait and write the report in the parent, outside the sandbox.
TESTS = (
    (socket.AF_INET, socket.SOCK_STREAM, '1.1.1.1', 443),
    (socket.AF_INET, socket.SOCK_DGRAM, '1.1.1.1', 53),
    (socket.AF_INET6, socket.SOCK_STREAM, '2606:4700:4700::1111', 443),
    (socket.AF_INET6, socket.SOCK_DGRAM, '2606:4700:4700::1111', 53),
)
DIRECT = 120
TIMEOUT = 140
SOCKET_ERROR = 100000
ERROR_RANGE = 65536

def direct_denied():
    for index, (family, kind, ip, port) in enumerate(TESTS):
        try:
            with socket.socket(family, kind) as sock:
                sock.settimeout(3)
                if kind == socket.SOCK_STREAM:
                    sock.connect((ip, port))
                else:
                    sock.sendto(b'B', (ip, port))
        except TimeoutError:
            return TIMEOUT + index
        except OSError as exc:
            code = getattr(exc, 'winerror', None) or exc.errno or 0
            if code == 10013:
                continue
            if family == socket.AF_INET6 and code in (10047, 10051, 10049):
                continue
            return SOCKET_ERROR + index * ERROR_RANGE + (code if 0 < code < ERROR_RANGE else 0)
        return DIRECT + index
    return 47

def describe(code):
    if DIRECT <= code < DIRECT + len(TESTS):
        index = code - DIRECT
        if TESTS[index][1] == socket.SOCK_STREAM:
            reason = 'код 12. Установлено прямое TCP-соединение в обход локального прокси BubbleZip.'
        else:
            reason = 'код 12. Windows приняла UDP-пакет к отправке. Доставка не подтверждена.'
    elif TIMEOUT <= code < TIMEOUT + len(TESTS):
        index = code - TIMEOUT
        reason = 'код 14. Тайм-аут. Блокировка не подтверждена.'
    elif SOCKET_ERROR <= code < SOCKET_ERROR + len(TESTS) * ERROR_RANGE:
        index, error = divmod(code - SOCKET_ERROR, ERROR_RANGE)
        reason = f'код 14. Ошибка сокета Windows {error}. Блокировка не подтверждена.'
    else:
        return {
            11: 'Драйвер Sandboxie не подтвердил WFP у процесса или потомка.',
            12: 'Прямая сетевая операция разрешена. Подробности недоступны.',
            13: 'Проверка прокси или страны выхода не пройдена.',
            14: 'Нет подтверждения блокировки.',
            47: 'Проверка пройдена.',
        }.get(code, 'Проверка Sandboxie или ipinfo.io не завершилась.')
    family, kind, ip, port = TESTS[index]
    address = f'IPv4 {ip}' if family == socket.AF_INET else f'IPv6 [{ip}]'
    operation = 'TCP connect' if kind == socket.SOCK_STREAM else 'UDP sendto'
    return f'{operation}, {address}:{port} — {reason} Проверка страны через прокси не выполнялась.'

def run_check(profile, args, stage):
    import subprocess
    from sandbox import SB, box
    from bubble import python, hidden
    from diagnostics import event
    from settings import ROOT
    section = box(profile)
    prefix = f'{profile}, {section}, {stage}, PID {os.getpid()}'
    command = [SB/'Start.exe', '/box:'+section, '/wait', python, '-B', ROOT/'probe.py', *args]
    event('checks', f'{prefix}. Правила Sandboxie сверены. Проверка прямого доступа TCP/UDP.')
    try:
        result = subprocess.run(command, creationflags=hidden, timeout=90 if profile=='t3' else 45)
    except (OSError, subprocess.TimeoutExpired) as exc:
        # TimeoutExpired includes the command line and private route metadata.
        event('checks', f'{prefix}. Ошибка запуска проверки {type(exc).__name__}, WinError {getattr(exc, "winerror", None)}')
        raise ValueError('Не удалось завершить проверку Sandboxie. Посмотрите журнал.') from None
    detail = describe(result.returncode)
    event('checks', f'{prefix}. Результат {result.returncode}. {detail}')
    if result.returncode != 47:
        raise ValueError('Запуск заблокирован. ' + detail)

def main():
    require()
    status=direct_denied()
    if status!=47:return status
    if sys.argv[1]=='local':
        os.environ.pop('BUBBLE_PROFILE',None)
        from agent_route import verify_exit
        try:
            rows=json.loads(bytes.fromhex(sys.argv[2]).decode())
            for row in rows.values():verify_exit(row['port'],row['country'],row['token'])
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):return 13
        return 47
    port=int(sys.argv[1])
    c=http.client.HTTPSConnection('127.0.0.1',port,timeout=14,context=ssl.create_default_context())
    c.set_tunnel('ipinfo.io',443);c.request('GET','/country')
    r=c.getresponse()
    return 47 if r.status==200 and r.read(64).strip()==sys.argv[2].encode() else 13

if __name__=='__main__':sys.exit(main())
