"""Offline cross-platform release, cache and launch-gate regression."""
import hashlib,io,os,sys,subprocess,tempfile,threading,time
from pathlib import Path
from zipfile import ZipFile
import updater as u

def test():
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:z.writestr(u.FILE,b'test payload')
    data=buf.getvalue()
    tag='v1.10'
    name=f'BubbleZIP-remake-{tag}-{u.PLATFORM}.zip'
    a=dict(name=name,browser_download_url=f'https://github.com/{u.REPO}/releases/download/{tag}/{name}',digest='sha256:'+hashlib.sha256(data).hexdigest(),size=len(data))
    release=dict(tag_name=tag,assets=[a])
    assert not u.download(dict(release,tag_name=u.VERSION))
    assert not u.download(dict(release,prerelease=True))
    assert not u.download(dict(release,assets=[dict(a,browser_download_url='http://invalid')]))
    u.fetch=lambda _:io.BytesIO(b'broken')
    try:u.download(release)
    except ValueError:pass
    else:raise AssertionError('bad download')
    assert not list(u.CACHE.glob('*.part'))
    u.fetch=lambda _:io.BytesIO(data)
    launched=[]
    u.busy=lambda:False
    def fake(exe):
        assert u.updating() and u.lease() is None
        assert exe.read_bytes()==b'test payload'
        launched.append(True)
        return 0
    u.install=fake
    one,two=u.lease(),u.lease()
    assert one and two
    result=u.download(release)
    assert result[0].exists()
    u.fetch=lambda _:None
    assert u.download(release)==result
    th=threading.Thread(target=u.apply,args=result,daemon=True)
    th.start()
    time.sleep(.25)
    one.close()
    assert not u.lease(True)
    time.sleep(.3)
    assert not launched and result[0].exists()
    two.close()
    th.join(10)
    assert launched==[True] and not u.updating() and not result[0].exists()
    print('download, cache, two clients, install gate, release OK')

with tempfile.TemporaryDirectory() as d:
    u.BASE=u.CACHE=Path(d)
    print('process scan',u.busy())
    with u.lease(True):
        cmd=[sys.executable,'-B','-c',"import sys,updater as u;u.BASE=u.Path(sys.argv[1]);assert u.updating() and u.lease() is None",d]
        subprocess.run(cmd,check=True)
    test()
