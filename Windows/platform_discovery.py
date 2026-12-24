"""Windows alias discovery without executing launchers or shell commands."""
from pathlib import Path
import os,re
def aliases(base,cli=False):
    if os.name!='nt':return []
    names={'chatgpt':'codex' if cli else 'chatgpt','claude':'claude' if cli else 'claude-desktop','antigravity':'agy' if cli else 'antigravity'}
    prefix=names.get(base)
    if not prefix:return []
    roots={Path(x) for x in os.get_exec_path() if os.path.isabs(x)}
    roots.add(Path.home()/'.local/bin')
    local=Path(os.environ.get('LOCALAPPDATA',Path.home()))
    for root in (local/'Programs',local,Path(os.environ.get('ProgramFiles',r'C:\Program Files'))):
        try:
            for d in root.iterdir():
                if d.is_dir() and not d.is_symlink() and d.name.casefold().startswith(('chatgpt','codex','claude','antigravity','agy')):
                    roots.update((d,d/'bin'))
        except OSError:pass
    found=set()
    for folder in roots:
        try:
            for p in folder.glob('*.exe'):
                if not p.is_file() or not re.fullmatch(re.escape(prefix)+r'[-_.][a-z0-9][a-z0-9_.-]*',p.stem.casefold()):continue
                if p.stem.lower().endswith(('-admin','-launch')) or 'bubblezip' in str(p).lower() or p.parent.name=='agent-bin':continue
                if base=='claude':
                    from installation import valid_desktop
                    if valid_desktop(p)==cli:continue
                found.add(str(p))
        except OSError:continue
    return sorted(found,key=str.casefold)
