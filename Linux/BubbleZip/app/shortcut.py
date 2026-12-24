from settings import HOME, ROOT, NATIVE, profile_paths, read, validate, profile_kind,custom_ids
from pathlib import Path
import tempfile, os, re, subprocess


def desktop_dir():
    """Never create ~/Desktop or guess a localized path."""
    try:
        run=subprocess.run(['xdg-user-dir','DESKTOP'],capture_output=True,text=True,timeout=2,check=True)
        path=Path(run.stdout.rstrip('\n'))
        if path.is_absolute() and path.is_dir() and path.resolve()!=HOME.resolve() and path.resolve().is_relative_to(HOME.resolve()):
            return path
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return None

def quote_exec(value):
    # Exec is a desktop-entry argument list, not a shell command.
    val=str(value)
    if any(ord(c)<32 for c in val):raise ValueError('Недопустимый путь ярлыка.')
    escaped=''.join(('\\'+c if c in '\\"$\x60' else '%%' if c=='%' else c) for c in val)
    return '"'+escaped.replace('\\','\\\\')+'"'

def write_link(path, text, *, desktop=False):
    if path.is_symlink():return
    if path.exists():
        previous=path.read_text(errors='replace').splitlines()
        if 'X-BubbleZip-Managed=true' not in previous:
            # Upgrade an original v1.4 menu entry only, never a user's custom launcher.
            profile=path.stem.removeprefix('bubblezip-')
            known=f'Exec=/usr/bin/python3 -B "{ROOT}/actions.py" launch {profile}'
            if desktop or known not in previous:return
    if path.exists() and path.read_text(errors='replace')==text:return
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as out:
        out.write(text)
        os.fchmod(out.fileno(),0o700 if desktop else 0o644)
    os.replace(out.name,path)

def shortcut_icon(stem):
    name=stem.removesuffix('-desktop')
    try: base=profile_kind(name)
    except ValueError: base=name
    if base=='herdrcli':base='herdr'
    icon=ROOT/'icons'/f'{base}.png'
    return icon if base in ('t3','herdr','chatgpt','claude','antigravity') and icon.is_file() else ROOT/'icon.svg'


def add_shortcut(stem,label,entry,args=(),mirror=False):
    apps=HOME/'.local/share/applications'
    apps.mkdir(parents=True,exist_ok=True)
    name='bubblezip-'+stem+'.desktop'
    text='\n'.join(['[Desktop Entry]','Type=Application','Name='+label,
        'Exec=/usr/bin/python3 -E -s -B '+quote_exec(entry)+''.join(' '+quote_exec(a) for a in args),
        'Icon='+str(shortcut_icon(stem)),'Terminal=false','Categories=Development;Network;',
        'X-BubbleZip-Managed=true',''])
    write_link(apps/name,text)
    if (desk:=desktop_dir()) is not None and (mirror or (desk/name).is_file()):
        write_link(desk/name,text,desktop=True)

def saved_region(profile):
    # The label reports last saved/pinned settings, not a fresh network probe.
    from route_guard import require, identity
    folder=profile_paths(profile)[0]
    try:
        country=read(folder)['country']
        if not re.fullmatch('[A-Z]{2}',country):return '—'
        line=(folder/'proxy').read_text().strip().splitlines()[-1]
        require(profile,identity(line),country)
        return country
    except (OSError,IndexError,KeyError,ValueError,TypeError):
        return '—'

def sync_t3():
    from profile_catalog import selection, label as profile_label
    mapping=selection('t3')
    labels=[name+(' '+profile_label(mapping[p]) if mapping[p]!=p else '')+' '+saved_region(mapping[p]) for name,p in [('Codex','chatgpt'),('Claude','claude'),('agy','antigravity')]]
    add_shortcut('t3','T3 Code Bubble Multi ('+' / '.join(labels)+')',ROOT/'t3_host.py',['--shortcut'],True)

def sync_profile(profile):
    if profile=='antigravity':return sync(refresh=True)
    from profile_catalog import label as profile_label
    label={'herdr':'Herdr App','herdrcli':'Herdr TUI'}.get(profile,profile_label(profile))
    kind=profile_kind(profile)
    if profile in ('herdr','herdrcli'):
        from profile_catalog import selection
        mapping=selection(profile)
        suffix=' / '.join(profile_label(mapping[k])+' '+saved_region(mapping[k]) for k in mapping) if any(k!=v for k,v in mapping.items()) else ''
        return add_shortcut(profile,label+' Bubble Multi'+(' ('+suffix+')' if suffix else ''),ROOT/'herdr_host.py',['--host',profile],True)
    cfg=read(profile_paths(profile)[0])
    validate(cfg)
    add_shortcut(profile,(label+' CLI' if kind=='claude' else label)+' Bubble ('+cfg['country']+')',ROOT/'actions.py',['launch',profile],False)
    if kind=='claude':
        add_shortcut(profile+'-desktop',('Claude Desktop' if profile=='claude' else label+' Desktop')+' Bubble ('+cfg['country']+')',ROOT/'actions.py',['launch-desktop',profile],False)

def sync(refresh=False):
    cfg=read(profile_paths('antigravity')[0])
    validate(cfg)
    apps=HOME/'.local/share/applications'
    apps.mkdir(parents=True,exist_ok=True)
    icon=shortcut_icon('antigravity')
    command=(f'"{HOME}/Documents/Antigravity-Bubble/launch.sh"' if NATIVE else
             f'/usr/bin/python3 -B "{ROOT}/actions.py" launch antigravity')
    content=f"""[Desktop Entry]
Name=Antigravity Bubble ({cfg['country']})
Type=Application
Icon={icon}
Exec={command}
Categories=Development;
Terminal=false
"""
    dest=apps/'antigravity-bubble.desktop'
    if refresh or not dest.exists() or dest.read_text()!=content:
        with tempfile.NamedTemporaryFile('w',dir=apps,delete=False) as out:
            out.write(content)
            os.fchmod(out.fileno(),0o644)
        os.replace(out.name,dest)
    if (desk:=desktop_dir()) is not None:
        old=desk/dest.name
        if old.is_file() and not old.is_symlink():
            lines=old.read_text(errors='replace').splitlines()
            if 'Exec='+command in lines and any(line.startswith('Name=Antigravity Bubble (') for line in lines):
                lines=[('Icon='+str(icon)) if line.startswith('Icon=') else line for line in lines]
                with tempfile.NamedTemporaryFile('w',dir=desk,delete=False) as out:
                    out.write('\n'.join(lines)+'\n');os.fchmod(out.fileno(),old.stat().st_mode&0o777)
                os.replace(out.name,old)

if __name__=='__main__':
    sync()
    sync_t3()
    for profile in ('claude','chatgpt','herdr','herdrcli')+custom_ids():
        if profile in ('herdr','herdrcli') or (profile_paths(profile)[0]/'proxy').is_file():sync_profile(profile)
    for name in ('bubblezip-client','bubblezip-setup'):
        path=HOME/'.local/share/applications'/(name+'.desktop')
        if path.is_file() and 'BubbleZip' in path.read_text():
            path.unlink()
