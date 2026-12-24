import os,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    os.environ['PROGRAMDATA']=d
    import shortcut as s
    s.programs=lambda:Path(d)/'Меню тест'
    s.executable=lambda p:s.ROOT/'runtime/python.exe'
    for profile in s.NAMES:
        a=s.sync(profile,'SG')
        args,desc,icon=s.inspect(a)
        assert f"{'launch-host' if profile=='t3' else 'launch'} {profile} --shortcut" in args and s.same_icon(icon,s.shortcut_icon(profile)),(args,icon)
        a.unlink()
        assert s.sync(profile,'SG').exists()
        b=s.sync(profile,'DE')
        assert b.exists() and not a.exists()
        assert s.sync(profile,'DE')==b
    s.desktop_executable=lambda **kw:s.ROOT/'runtime/pythonw.exe'
    a=s.sync('claude','SG',desktop=True)
    assert 'launch-desktop claude --shortcut' in s.inspect(a)[0]
    assert s.same_icon(s.inspect(a)[2],s.ROOT/'icons/claude.ico')
    b=s.sync('claude','DE',desktop=True)
    assert b.exists() and not a.exists()
    assert len(list(s.programs().glob('*.lnk')))==len(s.NAMES)+1
    print('8 profiles plus Claude Desktop, icons, create, restore, rename, no duplicates OK')
