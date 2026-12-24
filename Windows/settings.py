from pathlib import Path
import json, os, tempfile, re
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, unquote
from ipaddress import IPv4Address

HOME = Path.home()
ROOT = Path(__file__).resolve().parent
CLIENTS = {'antigravity':'Antigravity', 'claude':'Claude Code', 'chatgpt':'ChatGPT',
           'zcode':'ZCode', 'zcodecli':'ZCode CLI', 'herdr':'Herdr App', 'herdrcli':'Herdr TUI'}
TERMINALS = ('claude','zcodecli','herdrcli')
PROFILE=os.environ.get('BUBBLE_PROFILE','antigravity')
PROFILES={'antigravity':37461,'claude':37462,'chatgpt':37463,'zcode':37464,'herdr':37465,'herdrcli':37466,'zcodecli':37467}
DATA=Path(os.environ.get('PROGRAMDATA',HOME))/'BubbleZip'/'profiles'
def profile_ports():
    from profile_catalog import ports
    return {**PROFILES,**ports()}
def profile_kind(name):
    from profile_catalog import kind
    return kind(name)
def profile_port(name):
    if name in PROFILES:return PROFILES[name]
    return profile_ports()[name]
def profile_paths(name):
    from profile_catalog import safe_path
    if name not in PROFILES and name!='t3':profile_kind(name)
    return safe_path(DATA/name),name
STATE,UNIT=profile_paths(PROFILE)
def menu_path(state):
    return state/'subscription.json'

SECRET = STATE/'proxy'
CONFIG = STATE/'settings.json'
LANGS = ['en-SG','en-US','en-GB','ru-RU','de-DE','fr-FR','es-ES','ja-JP','zh-CN']
DEFAULT = dict(doh='',country='SG',zone='Asia/Singapore',language='en-SG')

def read(state=None):
    CONFIG=(state or STATE)/"settings.json"
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else DEFAULT.copy()

def validate(c):
    from connection import dns_args
    if c.get('doh') != '':
        dns_args(c.get('doh'))
    if not re.fullmatch('[A-Z]{2}', c['country']):
        raise ValueError('Нужны две буквы страны, например SG')
    if c['language'] not in LANGS:
        raise ValueError('Выберите язык')
    try:
        ZoneInfo(c['zone'])
    except (ValueError, KeyError):
        raise ValueError('Проверьте часовой пояс, например Asia/Singapore')

def proxy_line(line):
    if line.startswith(('vless://','http://','https://','socks5://')):
        from connection import check
        return check(line)
    try:
        if line.startswith('socks5://'):
            u=urlsplit(line)
            h,p,a,b=u.hostname,u.port,unquote(u.username),unquote(u.password)
        else:
            h,p,a,b=line.split(':',3)
        IPv4Address(h)
        if not (0<int(p)<65536 and ":" not in a):raise ValueError
        if not all(0<len(x.encode())<256 and x.isprintable() for x in (a,b)):raise ValueError
        return f'{h}:{int(p)}:{a}:{b}'
    except (AssertionError,ValueError,TypeError,AttributeError):
        raise ValueError('Нужен SOCKS5 в формате IPv4:порт:логин:пароль') from None

def write(path, data):
    STATE=path.parent
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=STATE,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)
