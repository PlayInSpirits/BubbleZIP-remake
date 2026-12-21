import os,sys,tempfile,shutil,json
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    os.environ['PROGRAMDATA']=d
    import localize as l,settings
    root=Path(d)/'app/resources'
    root.mkdir(parents=True)
    exe=root.parent/'Antigravity.exe'
    exe.touch()
    settings.write(settings.CONFIG,json.dumps(dict(settings.DEFAULT,client=str(exe))))
    target=root/'app.asar'
    target.write_bytes(b'unknown')
    assert l.apply(True) and target.read_bytes()==b'unknown'
    shutil.copyfile(sys.argv[1],target)
    assert l.compatible(target)
    with target.open('ab') as f:f.write(b'test variant')
    original=l.digest(target)
    assert original!=l.ORIGINAL
    import gui
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import Qt
    app=gui.QApplication([])
    gui.icon=gui.QIcon()
    panel=gui.Panel()
    panel.show()
    assert not panel.russian.isChecked()
    for enabled in (True,False):
        panel.russian.click()
        assert panel.russian.isChecked()==enabled
        print(l.apply(enabled).encode('unicode_escape'))
        assert l.installed()==enabled
        assert l.digest(target)==(l.RUSSIAN if enabled else original)
    print('Qt checkbox, install and rollback OK')
