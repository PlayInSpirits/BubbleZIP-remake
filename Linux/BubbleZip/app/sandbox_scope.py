"""Move known ChatGPT launcher's resource scope onto Bubble's user service.
No access to the host DBus or systemd bus is exposed inside the sandbox.
Only an exact, literal launcher pattern is accepted; no eval or shell sourcing.
"""
from pathlib import Path
import os
import re
import sys

NAME='60-bubblezip-chatgpt-scope.conf'
MARK='# Managed by BubbleZip. Do not edit; use a separate drop-in.'
PATTERN=re.compile(r'^if \[\[ "\$\{(CHATGPT_[A-Z0-9_]+_LIMITS):-0\}" != 1 \]\]; then\s*\n\s*export \1=1\s*\n\s*exec (?:/usr/bin/)?systemd-run --user --scope --quiet --expand-environment=no -p CPUQuota=([1-9][0-9]{0,3})% -p MemoryMax=([1-9][0-9]{0,4}[KMG]) -p MemorySwapMax=0 -- /usr/bin/taskset -c ([0-9,-]+) "\$0" "\$@"\s*\nfi$',re.M)


def limits(path):
    if not path:return None
    try:
        p=Path(path)
        if not p.is_absolute() or not p.name.startswith('chatgpt-'):return None
        with p.open('rb') as f:raw=f.read(8192)
        if not raw.startswith(b'#!'):return None
        m=PATTERN.search(raw.decode('utf-8'))
        if not m:return None
        flag,cpu,memory,affinity=m.groups()
        # systemd CPUAffinity accepts spaces and ranges. Disallow malformed intervals.
        if not re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*',affinity):return None
        return flag,cpu,memory,affinity.replace(',',' ')
    except (OSError,UnicodeError,ValueError):return None


def sync(path, home=None, *, unit="bubblezip-chatgpt.service"):
    from settings import write
    home=Path(home or Path.home())
    target=home/'.config/systemd/user'/(unit+'.d')/NAME
    values=limits(path)
    if target.is_symlink():raise ValueError('Недопустимая ссылка на drop-in BubbleZip.')
    if target.exists() and not target.read_text().startswith(MARK):
        raise ValueError('Drop-in BubbleZip изменён вручную.')
    if not values:
        if target.exists():target.unlink()
        return
    flag,cpu,memory,affinity=values
    body=f'{MARK}\n[Service]\nEnvironment={flag}=1\nCPUQuota={cpu}%\nMemoryMax={memory}\nMemorySwapMax=0\nCPUAffinity={affinity}\n'
    if not target.exists() or target.read_text()!=body:write(target,body)


if __name__=='__main__':
    from settings import read,profile_paths
    sync(read(profile_paths('chatgpt')[0]).get('client'))
