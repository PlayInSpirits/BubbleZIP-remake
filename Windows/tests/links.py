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
        assert f'launch {profile} --shortcut' in args and Path(icon)==s.executable(profile),(args,icon)
        a.unlink()
        assert s.sync(profile,'SG').exists()
        b=s.sync(profile,'DE')
        assert b.exists() and not a.exists()
        assert s.sync(profile,'DE')==b
    assert len(list(s.programs().glob('*.lnk')))==3
    print('3 profiles, icons, create, restore, rename, no duplicates OK')
