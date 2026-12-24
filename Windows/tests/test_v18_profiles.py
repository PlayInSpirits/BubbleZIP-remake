"""Portable named profiles, route binding, CODEX_HOME metadata, and T3 gates."""
import os,tempfile,json,sys,struct
from pathlib import Path
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ.update(PROGRAMDATA=tmp.name,HOME=tmp.name,LOCALAPPDATA=tmp.name,QT_QPA_PLATFORM='offscreen')
from profile_catalog import add,selection,set_selection,catalog,ports,choices,acquire
from settings import *
from route_guard import identity,pin
import agent_route as ar
from codex_accounts import valid_home
g1=add('chatgpt','ChatGPT Alpha')
g2=add('chatgpt','ChatGPT Beta')
c=add('claude','Claude Beta')
a=add('antigravity','agy Unconfigured')
assert len(set(ports().values()))==4 and set(ports().values()).isdisjoint(PROFILES.values())
assert choices('chatgpt')==['chatgpt',g1,g2]
try:add('chatgpt','CHATGPT ALPHA')
except ValueError:pass
else:raise AssertionError('duplicate label')
files={}
home=Path(tmp.name)/'account'
home.mkdir();(home/'auth.json').write_text('FAKE_TEST_AUTH_BODY')
assert valid_home(home)==home
alias=Path(tmp.name)/'link'
alias.symlink_to(home,target_is_directory=True)
assert valid_home(alias) is None
for i,name in enumerate((g1,g2,c)):
    base=profile_kind(name);exe=Path(tmp.name)/(name+'.exe')
    exe.write_text('fixture');exe.chmod(0o700)
    cfg=dict(DEFAULT,country='DE',client=str(exe))
    if base=='chatgpt':cfg.update(agent_cli=str(exe),codex_home=str(home))
    folder,_=profile_paths(name)
    line='socks5://127.0.0.1:'+str(23000+i)
    pin(identity(line),'DE',True)
    write(folder/'proxy',line);write(folder/'settings.json',json.dumps(cfg))
    files[name]=exe
set_selection('herdr','chatgpt',g1);set_selection('t3','chatgpt',g2);set_selection('t3','claude',c);set_selection('t3','antigravity',a)
assert selection('herdr')['chatgpt']==g1 and selection('t3')['chatgpt']==g2
assert set(ar.allowed_ports('t3'))=={profile_port(g2),profile_port(c)}
assert set(ar.allowed_ports('herdr'))=={profile_port('herdr'),profile_port(g1)}
rows=json.loads(ar.snapshot('t3'))
assert set(rows)=={'chatgpt','claude'}
assert rows['chatgpt']['profile']==g2 and rows['chatgpt']['port']==profile_port(g2)
assert 'FAKE_TEST_AUTH_BODY' not in json.dumps(rows)
os.environ['BUBBLE_AGENT_ROUTES']=json.dumps(rows);os.environ['OPENAI_API_KEY']='fixture';os.environ['OPENAI_BASE_URL']='http://example.invalid'
with patch.object(ar,'verify_exit') as verify:
    exe,env=ar.command('codex')
    assert Path(exe)==files[g2] and env['CODEX_HOME']==str(home) and env['BUBBLE_PROFILE']==g2
    assert 'OPENAI_API_KEY' not in env and 'OPENAI_BASE_URL' not in env
    verify.assert_called_once_with(profile_port(g2),'DE',rows['chatgpt']['token'])
try:ar.command('agy')
except KeyError:pass
else:raise AssertionError('unconfigured agent fell back')
(home/'auth.json').unlink()
with patch.object(ar,'verify_exit'):
    try:ar.command('codex')
    except ValueError:pass
    else:raise AssertionError('missing selected CODEX_HOME accepted')
lock=acquire(DATA/'t3'/'client.lock')
try:
    try:set_selection('t3','chatgpt',g1)
    except ValueError:pass
    else:raise AssertionError('changed active host')
finally:lock.unlock()
assert selection('t3')['chatgpt']==g2
# GUI binary is validated; provider binaries are forced to installed forwarders.
from t3_host import valid_binary,pin_settings
exe=Path(tmp.name)/'T3.exe'
raw=bytearray(512);raw[:2]=b'MZ';struct.pack_into('<I',raw,0x3c,0x80)
raw[0x80:0x84]=b'PE\x00\x00';struct.pack_into('<H',raw,0x80+24+68,2);exe.write_bytes(raw)
(exe.parent/'resources').mkdir();(exe.parent/'resources/app.asar').write_bytes(b'fixture')
assert valid_binary(exe)
bin_root=Path(tmp.name)/'agents';bin_root.mkdir()
for name in ('agy','codex','claude'):(bin_root/(name+'.exe')).touch()
cfg=pin_settings({},bin_root)
assert cfg['providerInstances']['codex']['config']['binaryPath']==str(bin_root/'codex.exe')
try:pin_settings({'providerInstances':{'unknown':{}}},bin_root)
except ValueError:pass
else:raise AssertionError('unverified T3 provider')
print('Named profile catalog, independent routes, partial T3 provider setup, CODEX_HOME fail-closed, and T3 binary pins OK')
