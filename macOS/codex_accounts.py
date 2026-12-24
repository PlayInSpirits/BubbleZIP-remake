"""macOS CODEX_HOME selection using path metadata only (no token reads/copies)."""
import os, stat
from pathlib import Path


def valid_home(path, require_auth=True):
    try:
        p=Path(path).expanduser()
        if not p.is_absolute() or any(x.is_symlink() for x in (p,*p.parents)):return None
        p=p.resolve(strict=True)
        ds=p.stat()
        if not stat.S_ISDIR(ds.st_mode) or ds.st_uid!=os.getuid() or ds.st_mode&0o022:return None
        if require_auth:
            a=p/'auth.json'
            s=a.lstat()
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or not s.st_size or s.st_mode&0o077:return None
        return p
    except (OSError,ValueError,TypeError,RuntimeError):return None


def account_homes(home=None):
    home=Path(home or Path.home())
    candidates=[home/'.codex',*([Path(os.environ['CODEX_HOME'])] if os.environ.get('CODEX_HOME') else [])]
    for base in (home/'.local/share/chatgpt-sandboxes',home/'.local/state/omarchy/agent-accounts',home/'Library/Application Support/BubbleZipClient',home/'Library/Application Support/BubbleZip/profiles'):
        for folder in base.glob('*'):
            if folder.is_dir() and not folder.is_symlink():
                candidates.extend((folder,folder/'.codex',folder/'home/.codex',folder/'codex'))
    return sorted({p for c in candidates if (p:=valid_home(c))},key=str)
