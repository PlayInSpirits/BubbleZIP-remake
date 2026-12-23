"""Portable Windows routing launch tests with stubs; no processes/network actually start."""
import os,sys,tempfile,struct
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
home=tempfile.TemporaryDirectory()
os.environ.update(HOME=home.name,PROGRAMDATA=home.name,LOCALAPPDATA=home.name,QT_QPA_PLATFORM='offscreen')
sys.argv=['actions.py','launch-desktop','claude']
import actions as a
from installation import valid_desktop
data=bytearray(512);data[:2]=b'MZ';struct.pack_into('<I',data,0x3c,0x80)
data[0x80:0x84]=b'PE\0\0';struct.pack_into('<H',data,0x80+24+68,2)
gui=Path(home.name)/'ClaudeDesktop.exe';gui.write_bytes(data)
assert valid_desktop(gui)
assert not valid_desktop(gui,gui)
cli=Path(home.name)/'claude.exe';struct.pack_into('<H',data,0x80+24+68,3);cli.write_bytes(data)
assert not valid_desktop(cli)
cfg=dict(country='DE',zone='Europe/Berlin',language='en-GB',doh='')
with patch.object(a,'read',return_value=cfg),patch('route_guard.require'),patch.object(a,'ensure'),patch.object(a,'verify'),patch.object(a,'running',side_effect=[False,True]),patch.object(a,'desktop_executable',return_value=gui),patch.object(a.subprocess,'run',return_value=SimpleNamespace(returncode=47)) as probe,patch.object(a.subprocess,'Popen') as popped:
    assert 'Sandboxie' in a.main()
    assert 'probe.py' in str(probe.call_args.args[0])
    args=popped.call_args.args[0];assert args[-3:]==['claude',str(gui),'desktop']
    assert 'monitor.py' in args[2]
print('Windows GUI PE subsystem check and pre-probed desktop monitor dispatch: OK')
