"""Credential-free sandbox-exec probe; only validates permitted local broker(s)."""
import errno, hashlib, http.client, json, re, socket, ssl, sys


def blocked_direct():
    # A successful connection/send, timeout or unrelated errno is *not* proof.
    for family,addr in [(socket.AF_INET,'192.0.2.1'),(socket.AF_INET6,'2001:db8::1')]:
        for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
            with socket.socket(family,kind) as sock:
                sock.settimeout(2)
                try:
                    if kind==socket.SOCK_STREAM:sock.connect((addr,443))
                    else:sock.sendto(b'B',(addr,53))
                except OSError as e:
                    if e.errno in (errno.EPERM,errno.EACCES):continue
                raise ValueError('Нет подтверждения блокировки прямого TCP или UDP.')


def worker(port,expected):
    if expected is None:return
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        c.request('GET','/health')
        r=c.getresponse()
        if r.status!=200 or not r.reason.startswith('BubbleZip '):raise ValueError('Не подтверждён локальный брокер.')
        rev=bytes.fromhex(r.reason.split(' ',1)[1])
        if len(rev)!=32 or hashlib.sha256(rev).hexdigest()!=expected:raise ValueError('Маршрут изменился.')
    finally:c.close()


def probe(port,country,expected=None):
    if type(port) is not int or not 1<=port<=65535 or not re.fullmatch('[A-Z]{2}',country) or country in ('RU','XX','ZZ','T1'):
        raise ValueError('Неверные данные проверки.')
    if expected is not None and not re.fullmatch('[0-9a-f]{64}',expected):raise ValueError('Неверный снимок маршрута.')
    blocked_direct()
    worker(port,expected)
    c=http.client.HTTPSConnection('127.0.0.1',port,timeout=15,context=ssl.create_default_context())
    try:
        c.set_tunnel('ipinfo.io',443)
        c.request('GET','/country')
        r=c.getresponse()
        if r.status!=200 or r.read(64).strip()!=country.encode():raise ValueError('Страна не совпала.')
    finally:c.close()
    worker(port,expected)
    return 'Проверены ограничения TCP/UDP и страна '+country+'.'


def main():
    data=json.loads(sys.argv[1])
    if not isinstance(data,list) or not 0<=len(data)<=4:raise ValueError('Неверный набор маршрутов.')
    if not data:
        blocked_direct();print('Прямой TCP/UDP заблокирован; активных маршрутов нет.')
    for entry in data:
        if not isinstance(entry,dict) or set(entry)!={'port','country','token'}:raise ValueError('Неверный маршрут.')
        print(probe(entry['port'],entry['country'],entry['token']))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,TypeError,KeyError,IndexError,http.client.HTTPException) as e:
        print('BubbleZip: проверка не пройдена: '+str(e),file=sys.stderr)
        sys.exit(1)
