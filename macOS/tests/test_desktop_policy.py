"""Portable tests against generated macOS payload modules; no sandbox or network starts."""
import os,sys,errno,tempfile
from unittest.mock import patch,MagicMock
from pathlib import Path
from types import SimpleNamespace
home=tempfile.TemporaryDirectory()
os.environ.update(HOME=home.name,QT_QPA_PLATFORM='offscreen')
sys.argv=['actions.py','probe','claude','DE']
import actions as a
from settings import DATA,profile_paths
from installation import valid_desktop
import plistlib
p=Path(home.name)/'Applications/Claude.app/Contents/MacOS/Claude'
p.parent.mkdir(parents=True)
p.write_bytes(b'fixture');p.chmod(0o700)
(p.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable':'Claude'}))
assert valid_desktop(p) and valid_desktop(p.parent.parent.parent)
assert not valid_desktop(p,p)
for name in a.PROFILES:
    state=profile_paths(name)[0]
    policy=a.policy(name)
    for profile in a.PROFILES:
        target=profile_paths(profile)[0]
        for file in ('settings.json','proxy','subscription.json'):
            assert str(target/file) in policy
    assert str(DATA/'countries') in policy
    assert f'localhost:{a.PROFILES[name]}' in policy
# ANY successful direct TCP/UDP causes fail closed, even before broker request.
for success in ('TCP','UDP'):
    sock=MagicMock()
    sock.__enter__.return_value=sock
    if success=='UDP':sock.connect.side_effect=OSError(errno.EPERM,'blocked')
    with patch.object(a.socket,'socket',return_value=sock),patch.object(a.http.client,'HTTPSConnection') as broker:
        try:a.probe(37462,'DE')
        except ValueError:pass
        else:raise AssertionError(success)
        broker.assert_not_called()
sock=MagicMock();sock.__enter__.return_value=sock
sock.connect.side_effect=OSError(errno.EPERM,'blocked')
sock.sendto.side_effect=OSError(errno.EACCES,'blocked')
with patch.object(a.socket,'socket',return_value=sock),patch.object(a.http.client,'HTTPSConnection') as broker:
    response=broker.return_value.getresponse.return_value
    response.status=200;response.read.return_value=b'DE'
    assert 'DE' in a.probe(37462,'DE')
    assert sock.connect.call_count==2 and sock.sendto.call_count==2
# Launch request directly opens a detached supervisor, never host LaunchServices.
cfg=dict(country='DE',zone='Europe/Berlin',language='en-GB',doh='')
sys.argv=['actions.py','launch-desktop','claude']
with patch.object(a.updater,'lease',return_value=object()),patch.object(a,'read',return_value=cfg),patch('route_guard.require'),patch.object(a,'ensure'),patch.object(a,'running',return_value=False),patch.object(a,'desktop_executable',return_value=p),patch.object(a.subprocess,'run',return_value=SimpleNamespace(returncode=0)),patch.object(a.subprocess,'Popen') as spawned:
    assert 'запуск' in a.main().lower()
    assert spawned.call_args.args[0][-2:]==['session-desktop','claude']
# Actual command assembly is exclusively sandbox-exec with proxy and separate desktop state.
sys.argv=['actions.py','session-desktop','claude']
with patch.object(a.updater,'lease',return_value=object()),patch.object(a,'read',return_value=cfg),patch('route_guard.require'),patch.object(a,'ensure'),patch.object(a,'desktop_executable',return_value=p),patch.object(a.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
    assert a.main()==''
    client=run.call_args.args[0]
    assert client[0]=='/usr/bin/sandbox-exec' and p in client
    assert '--proxy-server=http://127.0.0.1:37462' in client
    assert any(arg.endswith('/desktop-app') for arg in client if isinstance(arg,str))
print('macOS policy credentials, direct TCP/UDP fail-closed, validated GUI launch and session command: OK')
