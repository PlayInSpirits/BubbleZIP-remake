"""Metadata-only Codex account-home selection; no read/copy of auth tokens."""
import os
from pathlib import Path

def _plain(path):
    import stat
    for part in (path,*path.parents):
        st=part.lstat()
        if part.is_symlink() or getattr(part,'is_junction',lambda:False)() or getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0):return False
    return True

def valid_home(path, require_auth=True):
    try:
        p=Path(path).expanduser()
        if not p.is_absolute() or (os.name=='nt' and (not p.drive or p.drive.startswith(('\\','//')))):return None
        a=p/'auth.json'
        if not p.is_dir() or not _plain(p):return None
        if require_auth and (not a.is_file() or not _plain(a) or a.stat().st_size==0):return None
        return p.resolve(strict=True)
    except (OSError,ValueError,RuntimeError):return None

def account_homes(home=None):
    home=Path(home or Path.home())
    candidates=[home/'.codex',*([Path(os.environ['CODEX_HOME'])] if os.environ.get('CODEX_HOME') else [])]
    for base in (home/'.local/share/chatgpt-sandboxes',home/'.local/state/omarchy/agent-accounts',Path(os.environ.get('LOCALAPPDATA',home))/'BubbleZipClient',home/'Library/Application Support/BubbleZipClient'):
        for folder in base.glob('*'):
            if folder.is_dir() and not folder.is_symlink():
                candidates.extend((folder,folder/'.codex',folder/'home/.codex',folder/'codex'))
    return sorted({p for c in candidates if (p:=valid_home(c))},key=str)
