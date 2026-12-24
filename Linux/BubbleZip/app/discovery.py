"""Find installed clients without executing them or resolving launcher aliases."""
import os
from pathlib import Path
import re
import shlex
import sys

NAMES = {'zcode': ('zcode',), 'zcodecli': ('zcode-cli','zcode-windows-x64'),
         'chatgpt': ('chatgpt', 'chat gpt'), 'claude': ('claude-desktop','claude'),
         'antigravity': ('antigravity',), 'herdr': ('herdr-app','herdr app'),
         'herdrcli': ('herdr',), 't3': ('t3-code','t3code','t3 code','t3')}
CLI = {'chatgpt':'codex','antigravity':'agy','claude':'claude'}


def discover(profile, cli=False, extra=()):
    home = Path.home()
    names = (CLI[profile],) if cli else NAMES[profile]
    win = sys.platform == 'win32'
    found = set()

    def add(path):
        if not path:
            return
        p = Path(path)
        try:
            if not p.is_absolute() or not p.is_file() or any(c in str(p) for c in '\n\r'):
                return
            if p.parent == home/'.local/opt/t3code/bin':
                return  # Bubble forwarding stubs would recurse
            if win:
                if p.suffix.lower() != '.exe':
                    return
            elif not os.access(p, os.X_OK):
                return
            if profile=='claude' and sys.platform.startswith('linux'):
                from installation import valid_claude_desktop
                if valid_claude_desktop(p)==cli:return
            elif profile=='claude':
                from installation import valid_desktop
                if valid_desktop(p)==cli:return
            if profile == 't3':
                from t3_host import desktop
                desktop(p)
            found.add(str(p))
        except (OSError, ValueError, RuntimeError):
            return

    for p in extra:
        add(p)
    bins = {Path(s) for s in os.get_exec_path() if os.path.isabs(s)}
    bins.add(home/'.local/bin')
    if profile=='chatgpt' and cli and sys.platform.startswith('linux'):
        bins.update((home/'.local/state/omarchy/agent-accounts/bin',home/'.local/share/bubblezip-launchers/bin'))
    if win:
        local = Path(os.environ.get('LOCALAPPDATA',home))
        roots = [local/'Programs',local,Path(os.environ.get('ProgramFiles',r'C:\Program Files'))]
    else:
        bins.update(map(Path, ['/usr/bin','/usr/local/bin','/opt/homebrew/bin']))
        roots = [home/'Applications',home/'Downloads',home/'Загрузки',home/'.local/opt',Path('/opt')]
        if sys.platform == 'darwin':
            roots.append(Path('/Applications'))
        bins.update([home/'.local/share/antigravity-bubble/cli',Path('/usr/lib/openai-codex/bin'),
                     Path('/usr/lib/claude-code'),Path('/usr/lib/chatgpt')])
        if profile == 'claude' and cli:
            for version in (home/'.local/share/claude/versions').glob('[0-9]*'):
                add(version)
        if profile == 'chatgpt' and not cli:
            add(home/'.local/lib/chatgpt-files/launch')
            for entry in (home/'.local/share/applications').glob('chatgpt*.desktop'):
                try:
                    if entry.stat().st_size>65536:
                        continue
                    for line in entry.read_text(encoding='utf-8').splitlines():
                        if line.startswith('Exec='):
                            args=shlex.split(line[5:])
                            if args and Path(args[0]).name.lower().startswith('chatgpt') and all(
                                    arg in ('%u','%U','%f','%F') for arg in args[1:]):
                                add(args[0])
                            break
                except (ValueError,OSError):
                    continue
            for alias in (home/'.local/bin').glob('chatgpt-*'):
                if re.fullmatch(r'chatgpt-[\w]+',alias.name) and alias.name!='chatgpt-admin':
                    add(alias)

    def entries(folder):
        try:
            return list(folder.iterdir())
        except OSError:
            return []

    for root in roots:
        bins.add(root)
        for folder in entries(root):
            name = folder.name.casefold()
            if sys.platform == 'darwin' and name.endswith('.app') and not cli:
                if not name.startswith(names + (('herdr.',) if profile=='herdr' else ())):
                    continue
                import plistlib
                try:
                    with (folder/'Contents/Info.plist').open('rb') as f:
                        binary = plistlib.load(f)['CFBundleExecutable']
                    add(folder/'Contents/MacOS'/Path(binary).name)
                except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
                    pass
            elif not name.startswith('.') and not folder.is_symlink() and folder.is_dir():
                bins.update([folder,folder/'bin'])
                if name.startswith(('antigravity','chatgpt','claude','herdr','t3','codex')):
                    bins.update(sub for sub in entries(folder) if sub.is_dir() and not sub.name.startswith('.'))
    for folder in bins:
        if cli:
            for file in entries(folder):
                title=file.stem.casefold() if win else file.name.casefold()
                if re.fullmatch(re.escape(names[0])+r'[-_.][a-z0-9][a-z0-9_.-]*',title):add(file)
        if profile=='chatgpt' and not cli and not win:
            for file in entries(folder):
                if re.fullmatch(r'chatgpt-[a-zA-Z0-9_-]+',file.name) and not file.name.endswith(('-launch','-admin')):add(file)
        for name in names:
            add(folder/(name+'.exe' if win else name))
        if folder in roots or folder.parent in roots:
            for file in entries(folder):
                title = file.name.casefold()
                if not cli and profile not in ('herdrcli','zcodecli') and title.startswith(names) and title.endswith('.appimage'):
                    add(file)
                if title in names or (win and file.stem.casefold() in names):
                    add(file)
    return sorted(found,key=str.casefold)


def choose(field, paths, *, directory=None):
    from PyQt6.QtWidgets import QMenu, QWidgetAction, QLineEdit
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtGui import QFontMetrics
    menu = QMenu(field)
    menu.setStyleSheet('QMenu {background:#182335;color:#eef3ff;padding:5px;} QMenu::item {padding:8px;} QMenu::item:selected {background:#28655e;}')
    search = QLineEdit(menu)
    search.setPlaceholderText('Фильтр по названию или пути')
    available=field.screen().availableGeometry().width()
    menu_width=max(160,min(720,available-32))
    search.setMinimumWidth(max(100,min(540,menu_width-24)))
    menu.setMaximumWidth(menu_width)
    metrics=QFontMetrics(menu.font())
    box = QWidgetAction(menu)
    box.setDefaultWidget(search)
    menu.addAction(box)
    actions = {}
    for path in paths:
        caption = Path(path).name+'   —   '+path
        visible=metrics.elidedText(caption,Qt.TextElideMode.ElideMiddle,menu_width-40)
        action = menu.addAction(visible.replace('&','&&'))
        action.setToolTip(path)
        actions[action] = path
    folder_action=menu.addAction('Выбрать каталог авторизации Codex…') if directory else None
    menu.setToolTipsVisible(True)
    def filter_paths(value):
        for action, path in actions.items():
            action.setVisible(value.casefold() in path.casefold())
    search.textChanged.connect(filter_paths)
    search.setFocus(Qt.FocusReason.PopupFocusReason)
    selected = menu.exec(field.mapToGlobal(QPoint(0,field.height())))
    if folder_action is not None and selected is folder_action:
        directory()
    elif selected in actions:
        field.setText(actions[selected])
        field.setCursorPosition(0)
    menu.deleteLater()
