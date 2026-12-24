"""Portable icon mapping and managed-link refresh test; native COM checked by links.py."""
import contextlib,json,os,tempfile
from pathlib import Path
import shortcut as s
import settings,profile_catalog

with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    s.ROOT=root/'app'
    settings.DATA=root/'data'
    folder=root/'programs'
    folder.mkdir()
    icons=s.ROOT/'icons'
    icons.mkdir(parents=True)
    for name in set(s.ICON_NAMES.values()):(icons/(name+'.ico')).write_bytes(b'fixture')
    settings.DATA.mkdir()
    named='chatgpt-'+'a'*16
    (settings.DATA/'profile-catalog.json').write_text(json.dumps({named:{'label':'Work', 'port':37468}}))
    for profile,expected in s.ICON_NAMES.items():
        assert s.shortcut_icon(profile)==icons/(expected+'.ico')
    assert s.shortcut_icon(named)==icons/'chatgpt.ico'
    assert s.shortcut_icon('claude',desktop=True)==icons/'claude.ico'
    s.executable=lambda p:root/'legacy.exe'
    assert s.shortcut_icon('zcode')==root/'legacy.exe'
    def missing(p):raise FileNotFoundError
    s.executable=missing
    assert s.shortcut_icon('zcodecli')==s.ROOT/'runtime/pythonw.exe'
    s.programs=lambda:folder
    # Fake the COM load/set/save operations, inspect serialised shell link fields.
    @contextlib.contextmanager
    def link():
        row={}
        yield 'obj',row
    def call(obj,index,types,*args):
        if index==5:
            obj.update(json.loads(Path(args[0]).read_text()))
            state.clear();state.update(obj)
        elif index==17:state['icon']=args[0]
        elif index==6:
            obj.update(state);Path(args[0]).write_text(json.dumps(obj))
    state={}
    s.link=link;s.call=call
    def inspect(path):
        row=json.loads(path.read_text())
        return row['args'],row['marker'],row['icon']
    s.inspect=inspect
    def fixture(name,profile,desktop=False,foreign=False):
        path=folder/(name+'.lnk')
        row=dict(marker='Other' if foreign else 'BubbleZip / '+profile+(' desktop' if desktop else ''),
                 args=s.launch_args(profile,desktop),icon='old.exe',
                 target='retained target',custom_property='retained value')
        path.write_text(json.dumps(row));return path
    paths=[fixture('T3','t3'),fixture('Herdr app','herdr'),fixture('Herdr TUI','herdrcli'),
           fixture('Claude Desktop','claude',True),fixture('Named ChatGPT',named)]
    other=fixture('Other','claude',foreign=True)
    legacy=fixture('Legacy','zcode')
    bad=fixture('Wrong arguments','antigravity')
    row=json.loads(bad.read_text());row['args']='arbitrary';bad.write_text(json.dumps(row))
    foreign=[other,legacy,bad]; before={p:p.read_bytes() for p in foreign}
    assert s.refresh_icons()==len(paths)
    for path in paths:
        row=json.loads(path.read_text())
        profile=row['marker'].split(' / ')[1].removesuffix(' desktop')
        assert row['icon']==str(s.shortcut_icon(profile))
        assert row['target']=='retained target' and row['custom_property']=='retained value'
    assert before=={p:p.read_bytes() for p in foreign}
    assert s.refresh_icons()==0
    (icons/'claude.ico').unlink()
    try:s.shortcut_icon('claude')
    except FileNotFoundError:pass
    else:raise AssertionError('missing packaged icon silently falls back')
print('Icon mapping, named profiles, Claude GUI, Herdr modes, safe owned-link refresh OK')
