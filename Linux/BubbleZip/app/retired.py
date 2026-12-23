"""Disable only BubbleZip's verified v1.4 units when the owner upgrades.

Do not delete clients, units, credentials, history, subscriptions or custom launchers.
"""
import os
from pathlib import Path
import subprocess
import sys

def owned(path,lines):
    if path.is_symlink() or not path.is_file() or path.stat().st_uid!=os.getuid():return False
    return set(lines)<=set(path.read_text().splitlines())

def retire(base, apply=False, home=None, run=subprocess.run):
    home=Path.home() if home is None else home
    units=home/'.config/systemd/user'
    apps=home/'.local/share/applications'
    changes=[]
    for name in ('zcode','zcodecli','herdr','herdrcli'):
        unit='bubblezip-'+name+'.service'
        if owned(units/unit,['Description=BubbleZip network','Environment=BUBBLE_PROFILE='+name,
                            'ExecStart=/usr/bin/python3 -B "'+str(base/'bubble.py')+'" standby']):
            s=run(['systemctl','--user','show','-p','StatusText','--value',unit],capture_output=True,text=True,timeout=10)
            if s.returncode or s.stdout.strip():
                raise RuntimeError('Сначала закройте старый клиент BubbleZip. Обновление отложено.')
            changes.append(('unit',unit))
        if name.startswith('herdr'):continue
        p=apps/('bubblezip-'+name+'.desktop')
        if owned(p,['[Desktop Entry]','Type=Application','Exec=/usr/bin/python3 -B "'+str(base/'actions.py')+'" launch '+name]):
            changes.append(('shortcut',p))
    if apply:
        for kind,item in changes:
            if kind=='unit':
                run(['systemctl','--user','disable','--now',item],check=True,capture_output=True,timeout=30)
            elif item.is_file():
                backup=item.with_name(item.name+'.retired-v1.4')
                if backup.exists():continue
                item.rename(backup)
    return changes

if __name__=='__main__':
    try:retire(Path(sys.argv[1]),'--apply' in sys.argv[2:])
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print(str(e) if isinstance(e,RuntimeError) else 'Не удалось проверить прежние службы BubbleZip.',file=sys.stderr)
        sys.exit(1)
