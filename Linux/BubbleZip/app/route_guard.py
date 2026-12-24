"""Country history for BubbleZip. Only a verified settings change can enroll a route."""
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit, parse_qsl

from settings import write, custom_ids

PROFILES = ('antigravity', 'claude', 'chatgpt', 'herdr', 'herdrcli')
DIRECTORY = Path.home() / '.local/state/bubblezip-routes'
HISTORY = DIRECTORY / 'countries.json'


class Blocked(ValueError):
    pass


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


def load():
    if not HISTORY.exists():
        return {'countries': {}, 'profiles': {}}
    try:
        db = json.loads(HISTORY.read_text())
        if not isinstance(db['countries'], dict) or not isinstance(db['profiles'], dict):
            raise ValueError
        return db
    except (OSError, KeyError, TypeError, ValueError):
        raise Blocked('Не читается история стран BubbleZip. Запуск заблокирован.') from None


def require(profile, key, country):
    db = load()
    if (profile not in PROFILES+custom_ids() or db['profiles'].get(profile, {}).get('id') != key
            or db['countries'].get(key) != country or country == 'RU'):
        raise Blocked('Сначала проверьте и сохраните этот прокси в BubbleZip.')


def record(profile, key, country, ip_hash, *, enroll=False):
    if (profile not in PROFILES+custom_ids() or not re.fullmatch('[A-Z]{2}', country)
            or country in ('XX', 'ZZ', 'T1') or not re.fullmatch('[0-9a-f]{64}', ip_hash)
            or not re.fullmatch('[0-9a-f]{64}', key)):
        raise Blocked('Не удалось определить страну выхода. Запуск заблокирован.')
    if country == 'RU':
        raise Blocked('Обнаружен выход через РФ. Подключение заблокировано.')
    DIRECTORY.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (DIRECTORY / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        db = load()
        previous = db['countries'].get(key)
        if previous is not None and previous != country:
            raise Blocked(f'Страна этого прокси изменилась с {previous} на {country}. Запуск заблокирован.')
        if not enroll and (not previous or db['profiles'].get(profile, {}).get('id') != key):
            raise Blocked('Маршрут изменился. Проверьте подключение в BubbleZip.')
        entry = {'id': key}
        if db['profiles'].get(profile) != entry or not previous:
            db['countries'][key] = country
            db['profiles'][profile] = entry
            write(HISTORY, json.dumps(db, indent=2))
    return country


def probe():
    """Only run inside the fresh namespace, after Bubble has installed its TUN."""
    routes = json.loads(subprocess.check_output(
        ['/usr/bin/ip', '-j', 'route', 'get', '1.1.1.1'], timeout=3))
    if not routes or any(r.get('dev') != 'bubble0' for r in routes):
        raise Blocked('Нет изолированного туннеля.')
    # Never use the host's HTTP proxy, resolver or a curl config from a project.
    result = subprocess.run(
        ['/usr/bin/curl', '-q', '--noproxy', '*', '--interface', 'if!bubble0',
         '-fsS', '--max-time', '12', '--max-filesize', '16384',
         'https://1.1.1.1/cdn-cgi/trace'], capture_output=True, timeout=14,
        env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    if result.returncode:
        raise Blocked('Не удалось проверить выход через туннель. Проверьте настройки прокси.')
    trace = dict(line.split('=', 1) for line in result.stdout.decode().splitlines() if '=' in line)
    ip = ipaddress.ip_address(trace['ip'])
    country = trace['loc'].upper()
    if not ip.is_global or not re.fullmatch('[A-Z]{2}', country):
        raise Blocked('Не удалось подтвердить внешний IP и страну.')
    return country, digest(str(ip))
