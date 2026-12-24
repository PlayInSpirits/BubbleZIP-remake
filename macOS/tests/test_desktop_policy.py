"""Portable tests against the extracted generated Mac payload; no live network/installer."""
import os,sys,errno,tempfile,json,stat,plistlib,contextlib
from unittest.mock import patch,MagicMock
from pathlib import Path
from types import SimpleNamespace
home=tempfile.TemporaryDirectory()
os.environ.update(HOME=home.name,QT_QPA_PLATFORM='offscreen')
os.environ.pop('BUBBLE_PROFILE',None)
sys.argv=['actions.py','probe','claude','DE']
import actions as a, probe as p, t3_host as t3, sandbox_policy as policy, settings as s
from installation import valid_desktop,desktop_executable
from codex_accounts import valid_home
from profile_catalog import add,selection,set_selection
from profile_auth import environment,client_state,migrate_legacy
from agent_route import snapshot, token


def bundle(name,exe):
    p=Path(home.name)/('Applications/'+name+'.app/Contents/MacOS/'+exe)
    p.parent.mkdir(parents=True)
    p.write_bytes(b'\xcf\xfa\xed\xfefixture');p.chmod(0o700)
    (p.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable':exe,'CFBundleName':name}))
    return p

claude=bundle('Claude','Claude'); t3binary=bundle('T3 Code','T3 Code')
assert valid_desktop(claude) and valid_desktop(claude.parent.parent.parent)
assert not valid_desktop(claude,claude)
assert t3.desktop(t3binary.parent.parent.parent)==t3binary
plain=Path(home.name)/'script';plain.write_text('#!/bin/sh\n');plain.chmod(0o700)
try:t3.desktop(plain)
except ValueError:pass
else:raise AssertionError('not a bundle')

# Catalog / routes per host, stable unique ports and label rejection.
ca=add('chatgpt','Codex Germany');cb=add('chatgpt','Codex Singapore');aa=add('antigravity','AGY Germany')
assert len({s.profile_port(x) for x in (ca,cb,aa,'chatgpt')})==4
set_selection('herdr','chatgpt',ca);set_selection('t3','chatgpt',cb)
assert selection('herdr')['chatgpt']==ca and selection('t3')['chatgpt']==cb
assert selection('herdrcli')['chatgpt']=='chatgpt'
try:set_selection('t3','claude',ca)
except ValueError:pass
else:raise AssertionError('wrong provider selection')
try:s.profile_port('t3')
except (ValueError,KeyError):pass
else:raise AssertionError('T3 must not have own proxy')

# Metadata-only auth homes, no credentials read, invalid symlink/permissions rejected.
account=Path(home.name)/'codex-account';account.mkdir(mode=0o700)
secret=account/'auth.json';secret.write_text('fixture-not-a-token');secret.chmod(0o600)
assert valid_home(account)==account
alias=Path(home.name)/'account-link';alias.symlink_to(account,target_is_directory=True)
assert valid_home(alias) is None
secret.chmod(0o644);assert valid_home(account) is None;secret.chmod(0o600)
source={'OPENAI_API_KEY':'fixture','OPENAI_BASE_URL':'fixture','ANTHROPIC_AUTH_TOKEN':'fixture','CODEX_HOME':'bad','HOME':home.name}
auth=environment(ca,'chatgpt',client_state(ca),{'codex_home':str(account)},source,cli=True)
other=environment(cb,'chatgpt',client_state(cb),{},source,cli=True)
assert auth['CODEX_HOME']==str(account) and other['CODEX_HOME']!=str(account)
assert not {'OPENAI_API_KEY','OPENAI_BASE_URL','ANTHROPIC_AUTH_TOKEN'} & set(auth)
assert secret.read_text()=='fixture-not-a-token'

# Explicit allowed routes, no T3 own port, no unrelated named route.
route={'chatgpt':{'profile':cb,'port':s.profile_port(cb),'country':'DE','token':'0'*64,'cli':str(plain),'codex_home':str(account)}}
text=policy.policy('t3',routes=route)
assert '(deny network*)' in text and f'localhost:{s.profile_port(cb)}' in text
assert f'localhost:{s.profile_port(ca)}' not in text and f'localhost:{s.profile_port("chatgpt")}' not in text
assert f'(deny file-read* file-write* (subpath "{s.DATA}"))' in text
assert str(client_state(cb)) in text
assert str(client_state(ca)) not in text
assert '(allow network-outbound' not in policy.policy('t3',routes={})
for name in s.profile_ports():
    q=policy.policy(name,routes={})
    assert f'localhost:{s.profile_port(name)}' in q
    assert f'(deny file-read* file-write* (subpath "{s.DATA}"))' in q
    assert str(client_state(name)) in q
legacy=s.profile_paths(ca)[0]/'app';legacy.mkdir(parents=True)
f=legacy/'fixture';f.write_text('fixture');inode=f.stat().st_ino
root=migrate_legacy(ca,legacy.parent)
assert not legacy.exists() and (root/'app/fixture').stat().st_ino==inode

# Direct TCP/UDP success fails closed, no broker request if direct failed.
for success in ('TCP','UDP'):
    sock=MagicMock();sock.__enter__.return_value=sock
    if success=='UDP':sock.connect.side_effect=OSError(errno.EPERM,'blocked')
    with patch.object(p.socket,'socket',return_value=sock),patch.object(p.http.client,'HTTPSConnection') as broker:
        try:p.probe(37462,'DE')
        except ValueError:pass
        else:raise AssertionError(success)
        broker.assert_not_called()
sock=MagicMock();sock.__enter__.return_value=sock
sock.connect.side_effect=OSError(errno.EPERM,'blocked');sock.sendto.side_effect=OSError(errno.EACCES,'blocked')
with patch.object(p.socket,'socket',return_value=sock),patch.object(p.http.client,'HTTPSConnection') as broker:
    response=broker.return_value.getresponse.return_value;response.status=200;response.read.return_value=b'DE'
    assert 'DE' in p.probe(37462,'DE')
    assert sock.connect.call_count==2 and sock.sendto.call_count==2

# Snapshot is per host; unconfigured profiles absent; only chosen profiles have metadata.
with patch('agent_route.snapshot',return_value=json.dumps(route)):
    assert t3.active_routes()==route
with patch('agent_route.snapshot',return_value='{}'):
    assert t3.active_routes()=={}
with patch('agent_route.snapshot',return_value=json.dumps({'chatgpt':{**route['chatgpt'],'profile':ca,'port':s.profile_port(ca)}})):
    try:t3.active_routes()
    except ValueError:pass
    else:raise AssertionError('stale selection accepted')

# T3 pinned configuration, no unrecognized provider, persistent separate path.
assert t3.save_desktop(t3binary)==str(t3binary)
assert t3.resolve_desktop()==t3binary
assert t3.settings({})['providerInstances']['codex']['config']['binaryPath'].endswith('/agent-bin/codex')
try:t3.settings({'providerInstances':{'unknown':{}}})
except ValueError:pass
else:raise AssertionError('unverified provider accepted')

# Native T3 entry point plans only sandboxed exec and verifies metadata. No program actually launched.
from agent_route import install_mac
install_mac()
with patch.object(t3.sys,'platform','darwin'),patch('updater.lease',return_value=contextlib.nullcontext()),patch('bubble.ensure'),patch('agent_route.snapshot',return_value=json.dumps(route)),patch('sandbox_policy.run_preflight') as preflight,patch.object(t3.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
    assert t3.session()==0
    jail,entries=preflight.call_args.args
    assert jail[0]=='/usr/bin/sandbox-exec' and entries==[{'port':s.profile_port(cb),'country':'DE','token':'0'*64}]
    cmd=run.call_args.args[0];env=run.call_args.kwargs['env']
    assert cmd[0]=='/usr/bin/sandbox-exec' and str(t3binary) in cmd
    assert env['T3CODE_HOME']==str(client_state('t3')/'home')
    assert json.loads(env['BUBBLE_AGENT_ROUTES'])==route
with patch.object(t3.sys,'platform','darwin'),patch('updater.lease',return_value=contextlib.nullcontext()),patch('bubble.ensure'),patch('agent_route.snapshot',return_value='{}'),patch('sandbox_policy.run_preflight',side_effect=ValueError('blocked')),patch.object(t3.subprocess,'run') as run:
    try:t3.session()
    except ValueError:pass
    else:raise AssertionError('direct launch fallback')
    run.assert_not_called()

# GUI and CLI launch actions retain independent paths and native parent guard.
cfg=dict(country='DE',zone='Europe/Berlin',language='en-GB',doh='',desktop_client=str(claude))
sys.argv=['actions.py','launch-desktop','claude']
with patch.object(a.updater,'lease',return_value=object()),patch.object(a,'read',return_value=cfg),patch('route_guard.require'),patch.object(a,'ensure'),patch.object(a,'running',return_value=False),patch.object(a,'desktop_executable',return_value=claude),patch('service.revision',return_value=b'0'*32),patch.object(a,'run_preflight',return_value='OK'),patch.object(a.subprocess,'Popen') as spawned:
    assert 'запуск' in a.main().lower();assert spawned.call_args.args[0][-2:]==['session-desktop','claude']

# Actual Qt UI in offscreen mode: named rows, selection, adaptive layouts, no live service.
import gui
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
app=QApplication.instance() or QApplication([]);gui.icon=gui.QIcon()
with patch.object(gui,'current',return_value=False),patch.object(gui,'running',return_value=False):
    panel=gui.Panel();panel.show()
    assert panel.selector.findData(ca)>=0 and panel.selector.findData(cb)>=0
    for width,height in ((360,260),(600,724),(960,860)):
        panel.resize(width,height);app.processEvents()
        for name in ('chatgpt','claude','antigravity','herdr','herdrcli','zcode','zcodecli','t3',ca,cb,aa):
            panel.go_profile(name);app.processEvents()
            assert panel.profile==name
            assert panel.netbox.isVisible()==(name!='t3')
            assert not panel.rulesbtn.isVisible()
            assert panel.routes.isVisible()==(name in ('herdr','herdrcli','zcode','zcodecli','t3'))
    panel.go_profile('t3');assert 'Codex Singapore' in panel.routebuttons['chatgpt'][0].text()
    panel.go_profile('herdr');assert 'Codex Germany' in panel.routebuttons['chatgpt'][0].text()
    panel.hide()
print('macOS v1.9: metadata-only auth, named profiles, per-host mappings, T3 partial/no-route fail-closed policy/launch plan, Claude Desktop action and Qt layouts: OK')
