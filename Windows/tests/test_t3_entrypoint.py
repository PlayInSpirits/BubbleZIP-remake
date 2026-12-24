"""Portable mock of Windows T3 launch; neither real Sandboxie nor T3 starts."""
import os,sys,json,tempfile,runpy,types,struct
from pathlib import Path
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ.update(PROGRAMDATA=tmp.name,HOME=tmp.name,LOCALAPPDATA=tmp.name,QT_QPA_PLATFORM='offscreen')
sys.argv=['actions.py','launch-host','t3']
import actions,agent_route,settings,guard
from types import SimpleNamespace
# Host probe is local-only, no reserved own external broker.
with patch.object(actions,'verify') as verify,patch.object(actions,'snapshot',return_value='{}'),patch.object(actions.subprocess,'run',return_value=SimpleNamespace(returncode=47)) as run:
    assert actions.guarded_probe('t3')
    assert run.call_args.args[0][-2:]==['local','7b7d']
    verify.assert_called_once_with('t3')
# Direct client dispatch inside guest follows require() and writes pinned T3 settings.
exe=Path(tmp.name)/'T3.exe';exe.touch()
bin_root=Path(tmp.name)/'agent-bin';bin_root.mkdir()
for name in ('agy','codex','claude'):(bin_root/(name+'.exe')).touch()
meta={'base':'t3','desktop':False,'routes':{},'codex_home':''}
sys.argv=['guest.py','t3',str(exe),'local','','',json.dumps(meta).encode().hex()]
with patch.object(guard,'require') as require,patch.object(agent_route,'BIN',bin_root),patch('subprocess.call',return_value=0) as call:
    try:runpy.run_path(str(Path(__file__).resolve().parents[1]/'guest.py'),run_name='__main__')
    except SystemExit as exc:assert exc.code==0
    require.assert_called_once()
    cmd=call.call_args.args[0];env=call.call_args.kwargs['env']
    assert cmd[0]==str(exe) and 'HTTP_PROXY' not in env and 'HTTPS_PROXY' not in env
    assert env['BUBBLE_AGENT_ROUTES']=='{}'
    assert any(arg.startswith('--user-data-dir=') for arg in cmd)
    cfg=json.loads((Path(env['T3CODE_HOME'])/'userdata/settings.json').read_text())
    assert cfg['providerInstances']['codex']['config']['binaryPath']==str(bin_root/'codex.exe')
print('T3 local WFP probe plan, no own external route, and guarded pinned guest dispatch OK')
