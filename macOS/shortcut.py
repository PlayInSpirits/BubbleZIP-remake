import os,shlex,sys,plistlib,shutil
from settings import HOME,ROOT
from installation import executable,desktop_executable
NAMES={'panel':'BubbleZip','herdr':'Herdr App Bubble','herdrcli':'Herdr TUI Bubble','zcodecli':'ZCode CLI Bubble','zcode':'ZCode Bubble','claude':'Claude Code Bubble','chatgpt':'ChatGPT Bubble','antigravity':'Antigravity Bubble'}

def sync(name='panel',country='',*,desktop=False):
    if desktop and name!='claude':raise ValueError('desktop profile')
    folder=HOME/'Applications/BubbleZip'
    base_label='Claude Desktop Bubble' if desktop else NAMES[name]
    label=base_label+(f' ({country})' if country else '')
    path=folder/(label+'.app')
    ident='local.bubblezip.'+name+('.desktop' if desktop else '')
    def owned(p):
        try:return plistlib.loads((p/'Contents/Info.plist').read_bytes()).get('CFBundleIdentifier')==ident
        except (OSError,ValueError):return False
    if path.exists() and not owned(path):raise ValueError('Имя ярлыка уже занято.')
    mac=path/'Contents/MacOS'
    mac.mkdir(parents=True,exist_ok=True)
    info=dict(CFBundleName=label,CFBundleIdentifier=ident,CFBundleExecutable='start',CFBundlePackageType='APPL',LSUIElement=True)
    if desktop or name not in ('panel','claude','herdrcli','zcodecli'):
        try:
            icon=next(((desktop_executable() if desktop else executable(name)).parent.parent/'Resources').glob('*.icns'))
            dest=path/'Contents/Resources/app.icns'
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(icon,dest)
            info['CFBundleIconFile']='app.icns'
        except (StopIteration,OSError):pass
    (path/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
    args=[ROOT/'gui.py'] if name=='panel' else [ROOT/'actions.py','launch-desktop' if desktop else 'launch',name,'--shortcut']
    start=mac/'start'
    start.write_text('#!/bin/bash\nexec '+shlex.join(list(map(str,[sys.executable,'-B',*args])))+'\n')
    start.chmod(0o755)
    if country:
        for old in folder.glob(base_label+' (??).app'):
            if old!=path and owned(old) and not old.is_symlink():
                for f in ['Contents/Info.plist','Contents/MacOS/start','Contents/Resources/app.icns']:
                    (old/f).unlink(missing_ok=True)
                for d in ['Contents/MacOS','Contents/Resources','Contents','']:
                    try:(old/d).rmdir()
                    except OSError:pass

if __name__=='__main__':
    from settings import read,profile_paths
    sync()
    for profile in ('antigravity','chatgpt','claude','herdr','zcode','herdrcli','zcodecli'):
        state=profile_paths(profile)[0]
        if (state/'proxy').exists():
            sync(profile,read(state)['country'])
            if profile=='claude':sync(profile,read(state)['country'],desktop=True)
