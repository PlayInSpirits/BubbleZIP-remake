"""Portable offline tests for updater status, UI mapping and staged handoff."""
import hashlib,io,json,os,tempfile,threading,time,sys
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import updater as u
if os.name=='nt':
    print('Run this portable mock test on a Linux build host.');sys.exit(0)

class Label:
    def setText(self,v):self.text=v
    def setVisible(self,v):self.visible=v
class Bar:
    def setRange(self,a,b):self.range=(a,b)
    def setValue(self,v):self.value=v
    def show(self):self.visible=True
    def hide(self):self.visible=False

with tempfile.TemporaryDirectory() as d:
    root=Path(d);u.BASE=root/'base';u.CACHE=root/'cache';u.CACHE.mkdir()
    with io.BytesIO() as buf:
        with ZipFile(buf,'w') as z:z.writestr(u.FILE,b'x'*1500000)
        data=buf.getvalue()
    tag='v1.10';name=f'BubbleZIP-remake-{tag}-{u.PLATFORM}.zip'
    release={'tag_name':tag,'assets':[{'name':name,'browser_download_url':f'https://github.com/{u.REPO}/releases/download/{tag}/{name}',
               'digest':'sha256:'+hashlib.sha256(data).hexdigest(),'size':len(data)}]}
    original=u.publish;rows=[]
    def record(*args,**kwargs):
        original(*args,**kwargs);r=u.read_status();assert r['phase']==args[0];rows.append(r)
    u.publish=record
    def fetch(url):
        return io.BytesIO(json.dumps(release).encode() if 'api.github.com' in url else data)
    u.fetch=fetch
    u.busy=lambda:False
    calls=[]
    u.start_progress=lambda:calls.append('window-ready')
    def install(exe):
        assert u.updating() and u.read_status()['phase']=='installing'
        assert calls[-1]=='window-ready'
        assert exe.read_bytes()==b'x'*1500000
        calls.append('install')
        return 0
    u.install=install
    with patch.object(u.subprocess,'Popen',side_effect=lambda *a,**k:calls.append('relaunch')):
        u.worker(root)
    assert calls==['window-ready','install','relaunch'],calls
    assert rows[-1]['phase']=='success'
    phases=[r['phase'] for r in rows]
    for phase in ('checking','downloading','verifying','waiting','installing','success'):assert phase in phases
    downloaded=[r for r in rows if r['phase']=='downloading']
    assert downloaded[0]['done']==0 and downloaded[-1]['done']==len(data)
    assert all(0<=r['done']<=r['total']==len(data) for r in downloaded)
    assert u.read_status()['phase']=='success'
    label,bar=Label(),Bar()
    u.paint_status({'phase':'downloading','message':'download','done':37,'total':100},label,bar)
    assert bar.range==(0,100) and bar.value==37 and bar.visible
    u.paint_status({'phase':'installing','message':'install'},label,bar)
    assert bar.range==(0,0) and bar.visible
    u.paint_status({'phase':'error','message':'cancelled'},label,bar)
    assert label.text=='cancelled' and not bar.visible
    # Cancelled installer is a failure, not a false success.
    rows.clear();u.install=lambda _:1
    with patch.object(u.subprocess,'Popen',side_effect=lambda *a,**k:None):u.worker(root)
    assert rows[-1]['phase']=='error'
    # A missing progress window forbids installation.
    rows.clear()
    def no_window():raise RuntimeError('fixture')
    u.start_progress=no_window
    u.install=lambda _:(_ for _ in ()).throw(AssertionError('unexpected install'))
    u.worker(root)
    assert rows[-1]['phase']=='error'
    # Stage only verified pending update and include private runtime + needed imports.
    home=root/'home';(home/'runtime/PyQt6').mkdir(parents=True)
    (home/'runtime/PyQt6/QtCore.pyd').write_bytes(b'fixture')
    (home/'runtime/pythonw.exe').write_bytes(b'fixture')
    for n in ('updater.py','settings.py','profile_catalog.py'):(home/n).write_text('fixture')
    with patch.object(u.subprocess,'Popen') as launch:
        u.stage_worker(home,u.CACHE/name,release['assets'][0]['digest'])
        cmd=launch.call_args.args[0]
        dst=Path(cmd[0]).parent.parent
        assert (dst/'runtime/PyQt6/QtCore.pyd').is_file()
        assert all((dst/n).is_file() for n in ('updater.py','settings.py','profile_catalog.py'))
        assert '--worker' in cmd and home in cmd
print('Update phases, byte progress, indeterminate install, cancellation, private runner and failed-window blocking OK')
