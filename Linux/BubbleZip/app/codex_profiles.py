"""Discover explicit Codex account homes; never read or copy their credentials."""
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import stat

MARK='# BubbleZip managed Codex profile v2'
OLD_MARK='# BubbleZip managed Codex profile v1'


def executable():
    for candidate in ('/usr/bin/codex','/usr/lib/openai-codex/bin/codex',shutil.which('codex')):
        if candidate and Path(candidate).is_absolute() and os.access(candidate,os.X_OK) and Path(candidate).is_file():
            return Path(candidate)
    raise ValueError('Не найден исполняемый Codex CLI.')


def valid_home(path):
    try:
        p=Path(path).expanduser().resolve(strict=True)
        a=p/'auth.json'
        d=p.stat(); f=a.lstat()
        return p if stat.S_ISDIR(d.st_mode) and d.st_uid==os.getuid() and not d.st_mode & 0o022 and stat.S_ISREG(f.st_mode) and f.st_uid==os.getuid() and not f.st_mode & 0o077 and f.st_size>0 else None
    except (OSError,ValueError,RuntimeError):return None


def account_homes(home=None):
    home=Path(home or Path.home())
    data=Path(os.environ.get('XDG_DATA_HOME',home/'.local/share'))
    state=Path(os.environ.get('XDG_STATE_HOME',home/'.local/state'))
    candidates=[home/'.codex',*([Path(os.environ['CODEX_HOME'])] if os.environ.get('CODEX_HOME') else [])]
    for base in {home/'.local/share/chatgpt-sandboxes',data/'chatgpt-sandboxes',
                 home/'.local/state/omarchy/agent-accounts',state/'omarchy/agent-accounts'}:
        for folder in base.glob('*'):
            if folder.is_dir() and not folder.is_symlink():
                candidates.extend((folder,folder/'.codex',folder/'home/.codex'))
    return sorted({p for c in candidates if (p:=valid_home(c))},key=str)


def make_launcher(home, *, root=None, binary=None):
    p=valid_home(home)
    if not p:raise ValueError('Нет безопасной локальной авторизации Codex: нужен auth.json владельца с правами 600 и защищённый каталог.')
    binary=Path(binary) if binary else executable()
    root=Path(root or Path.home()/'.local/share/bubblezip-launchers/bin')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    s=root.stat()
    if root.is_symlink() or root.parent.is_symlink() or s.st_uid!=os.getuid() or s.st_mode & 0o022:
        raise ValueError('Небезопасный каталог скриптов BubbleZip.')
    label=p.parent.parent.name if p.name=='.codex' and p.parent.name=='home' else p.parent.name if p.name=='.codex' else p.name
    label=re.sub(r'[^a-zA-Z0-9_-]+','-',label).strip('-')[:40] or 'profile'
    name='codex-'+label+'-'+hashlib.sha256(os.fsencode(p)).hexdigest()[:10]+'-bubble'
    target=root/name
    old_body=f'''#!/usr/bin/bash
{OLD_MARK}
set -euo pipefail
[[ ${{BUBBLE_PROFILE:-}} == chatgpt && -S /run/bubble.sock ]] || exit 1
export CODEX_HOME={shlex.quote(str(p))}
[[ -s "$CODEX_HOME/auth.json" ]] || {{ echo 'Codex: авторизация выбранного профиля отсутствует' >&2; exit 1; }}
exec {shlex.quote(str(binary))} "$@"
'''
    body=f'''#!/usr/bin/bash
{MARK}
set -euo pipefail
[[ ${{BUBBLE_PROFILE:-}} == chatgpt || ${{BUBBLE_PROFILE:-}} =~ ^chatgpt-[a-f0-9]{{16}}$ ]] || exit 1
[[ -S /run/bubble.sock ]] || exit 1
export CODEX_HOME={shlex.quote(str(p))}
unset OPENAI_API_KEY CODEX_API_KEY OPENAI_BASE_URL OPENAI_API_BASE CODEX_CLI_PATH CODEX_APP_SERVER_URL AZURE_OPENAI_API_KEY
auth="$CODEX_HOME/auth.json"
[[ -d "$CODEX_HOME" && -O "$CODEX_HOME" && ! -L "$CODEX_HOME" && $(/usr/bin/realpath -e -- "$CODEX_HOME") == "$CODEX_HOME" ]] || exit 1
[[ -f "$auth" && -O "$auth" && ! -L "$auth" && -s "$auth" ]] || exit 1
d=$(/usr/bin/stat -c %a -- "$CODEX_HOME"); f=$(/usr/bin/stat -c %a -- "$auth")
[[ $d =~ ^[0-7]{{3,4}}$ && $f =~ ^[0-7]{{3,4}}$ ]] || exit 1
(( (8#$d & 0022) == 0 && (8#$f & 0077) == 0 )) || exit 1
exec {shlex.quote(str(binary))} "$@"
'''
    # Do not overwrite an existing launcher, including one edited by the user.
    try:
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700)
    except FileExistsError:
        if target.is_symlink() or not target.is_file():raise ValueError('Недопустимый скрипт профиля.')
        existing=target.read_text()
        if existing==old_body:
            import tempfile
            with tempfile.NamedTemporaryFile('w',dir=root,delete=False) as out:
                out.write(body);os.fchmod(out.fileno(),0o700)
            os.replace(out.name,target)
        elif existing!=body:
            raise ValueError('Существующий скрипт профиля изменён; выберите его вручную.')
    else:
        with os.fdopen(fd,'w') as stream:stream.write(body)
    return str(target)


def known_launchers():
    result=[]
    for p in account_homes():
        try: result.append(make_launcher(p))
        except (OSError,ValueError):continue
    return result
