import hashlib,ipaddress,json,os,re,ssl,http.client,sys,tempfile
from urllib.parse import unquote,urlsplit,parse_qsl
from settings import DATA,PROFILE,SECRET,CONFIG,write,read,validate,proxy_line,profile_kind
from connection import adapter
from bubble import via



def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def identity(line):
    # Password rotation, a display label or query order must not reset a known country.
    if '://' not in line:
        host, port, user, _ = line.split(':', 3)
        return digest(json.dumps(['socks5', str(ipaddress.IPv4Address(host)), int(port), user, []]))
    u = urlsplit(line)
    defaults = {'socks5': 1080, 'http': 80, 'https': 443, 'vless': 443}
    host = u.hostname.rstrip('.').lower()
    try:
        host = str(ipaddress.ip_address(host))
    except ValueError:
        host = host.encode('idna').decode()
    user = unquote(u.username or '')
    route = []
    if u.scheme == 'vless':
        user = user.lower()
        route = sorted((k, v) for k, v in parse_qsl(u.query)
                       if k in ('sni', 'host', 'path', 'serviceName', 'authority', 'pbk'))
    return digest(json.dumps([u.scheme, host, u.port or defaults[u.scheme], user, route]))



def pin(key,country,create=False):
    if not re.fullmatch('[A-Z]{2}',country) or country in ('RU','XX','ZZ'):
        raise ValueError('Страна не подтверждена или обнаружен выход через РФ.')
    folder=DATA/'countries'
    path=folder/key
    if create:
        folder.mkdir(parents=True,exist_ok=True)
        try:
            with path.open('x') as out:out.write(country)
        except FileExistsError:pass
    if not path.exists():raise ValueError('Проверьте и сохраните прокси в BubbleZip.')
    if path.read_text()!=country:raise ValueError('Страна знакомого прокси изменилась. Запуск отменён.')

def require(cfg):
    pin(identity(SECRET.read_text().strip().splitlines()[-1]),cfg['country'])

def save():
    draft=json.load(sys.stdin)
    line=proxy_line(draft['line'])
    cfg=draft['config']
    old=read()
    validate(cfg)
    if cfg.get('codex_home'):
        from codex_accounts import valid_home
        if profile_kind(PROFILE)!='chatgpt' or not valid_home(cfg['codex_home']):raise ValueError('Некорректный CODEX_HOME.')
    with tempfile.TemporaryDirectory() as tmp:
        from pathlib import Path
        secret=Path(tmp)/'candidate'
        write(secret,line)
        with adapter(secret,None) as proxy:
            with via(proxy,'ipinfo.io',443) as raw:
                raw.settimeout(14)
                with ssl.create_default_context().wrap_socket(raw,server_hostname='ipinfo.io') as sock:
                    sock.sendall(b'GET /country HTTP/1.1\r\nHost: ipinfo.io\r\nConnection: close\r\n\r\n')
                    reply=http.client.HTTPResponse(sock)
                    reply.begin()
                    if reply.status!=200:raise ValueError('Не удалось проверить страну.')
                    country=reply.read(64).decode('ascii').strip()
    pin(identity(line),country,True)
    if country!=old.get('country') and cfg['zone']==old.get('zone'):
        if country=='DE':cfg['zone']='Europe/Berlin'
        if country=='SG':cfg['zone']='Asia/Singapore'
    cfg['country']=country
    write(SECRET,line)
    write(CONFIG,json.dumps(cfg))
    return cfg
