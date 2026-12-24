"""Named profiles: real file metadata, mock route guards and isolated mounts."""
import asyncio, json, os, sys, tempfile, subprocess, unittest, fcntl
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/'BubbleZip/app'
sys.path.insert(0,str(ROOT))
import profile_catalog as cat,settings,route_guard,agent_routes as routes,profile_units
class Profiles(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.enterContext(patch.dict(os.environ,HOME=str(self.home)))
        self.enterContext(patch.object(settings,'HOME',self.home))
        self.enterContext(patch.object(routes,'HOME',self.home))
        self.enterContext(patch.object(route_guard,'DIRECTORY',self.home/'routes'))
        self.enterContext(patch.object(route_guard,'HISTORY',self.home/'routes/history.json'))
        self.a=cat.add('chatgpt','Рабочий A')
        self.b=cat.add('chatgpt','Личный B')
        self.c=cat.add('claude','Claude отдельный')
    def put(self,p,proxy,country,cli=None):
        state,_=settings.profile_paths(p)
        state.mkdir(mode=0o700,parents=True,exist_ok=True)
        (state/'proxy').write_text(proxy)
        cfg={'country':country,'zone':'Europe/Berlin','language':'de-DE','doh':''}
        if cli:cfg['client' if cat.kind(p)=='claude' else 'agent_cli']=str(cli)
        settings.write(state/'settings.json',json.dumps(cfg))
        route_guard.record(p,route_guard.identity(proxy),country,'a'*64,enroll=True)
    def test_create_distinct_and_no_collision(self):
        self.assertNotEqual(self.a,self.b)
        self.assertEqual(cat.kind(self.a),'chatgpt')
        self.assertNotEqual(settings.profile_paths(self.a),settings.profile_paths(self.b))
        self.assertEqual(cat.choices('chatgpt'),['chatgpt',self.a,self.b])
        with self.assertRaises(ValueError):cat.add('claude','рабочий a')
        with self.assertRaises(ValueError):settings.profile_paths('chatgpt-'+ '0'*16)
        with self.assertRaises(ValueError):cat.add('chatgpt','../\n')
    def test_independent_host_choice_and_lock(self):
        cat.set_selection('t3','chatgpt',self.b)
        cat.set_selection('herdr','chatgpt',self.a)
        self.assertEqual(cat.selection('t3')['chatgpt'],self.b)
        self.assertEqual(cat.selection('herdr')['chatgpt'],self.a)
        self.assertEqual(cat.selection('herdrcli')['chatgpt'],'chatgpt')
        with self.assertRaises(ValueError):cat.set_selection('t3','chatgpt',self.c)
        with (cat.host_folder('t3')/'desktop.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            with self.assertRaises(ValueError):cat.set_selection('t3','chatgpt',self.a)
        self.assertEqual(cat.selection('t3')['chatgpt'],self.b)
    def test_snapshot_no_fallback_and_distinct_guard(self):
        cli=self.home/'codex-b';cli.write_text('#!/bin/sh\nexit 0');cli.chmod(0o700)
        self.put(self.a,'1.2.3.4:123:user:pass','DE',cli)
        self.put(self.b,'1.2.3.5:123:user:pass','SG',cli)
        a,b=routes.Snapshot(self.a),routes.Snapshot(self.b)
        self.assertNotEqual(a.signature,b.signature)
        self.assertEqual(b.cfg['country'],'SG')
        with self.assertRaises(route_guard.Blocked):route_guard.require(self.a,b.key,'SG')
        self.put(self.c,'1.2.3.6:123:user:pass','DE')
        with self.assertRaises(route_guard.Blocked):routes.Snapshot(self.c)
    def test_prepare_pins_selected_custom_cli(self):
        cli=self.home/'codex-b';cli.write_text('#!/bin/sh\nexit 0');cli.chmod(0o700)
        self.put(self.b,'1.2.3.5:123:user:pass','SG',cli)
        folder=self.home/'scratch';folder.mkdir()
        args=[];env={'PATH':'/usr/bin'}
        mapping={'chatgpt':self.b,'claude':'claude','antigravity':'antigravity'}
        routes.prepare(folder,args,env,pin_all=True,masked_dirs={cat.root()},profile_ids=mapping)
        cfg=json.loads((folder/'routes/commands.json').read_text())
        self.assertEqual(cfg['profile_ids'],mapping)
        self.assertEqual(cfg['commands']['codex'],str(cli))
        self.assertEqual(cfg['states']['chatgpt'],str(settings.profile_paths(self.b)[0]))
        self.assertNotIn('pass',json.dumps(cfg))
    def test_broker_mapping(self):
        folder=self.home/'scratch';folder.mkdir()
        args=[];env={'PATH':'/usr/bin'}
        mapping={'chatgpt':self.b,'claude':self.c,'antigravity':'antigravity'}
        routes.prepare(folder,args,env,pin_all=True,profile_ids=mapping)
        seen={}
        async def listener(path,profile,tasks):
            seen[path.name]=profile
            await asyncio.Event().wait()
        async def go():
            with patch.object(routes,'listen',listener):
                async with routes.routing(folder):await asyncio.sleep(0)
        asyncio.run(go())
        self.assertEqual(seen,mapping)
    def test_custom_cli_rebound_without_neighboring_secret(self):
        state=settings.profile_paths(self.b)[0]
        cli=state/'cli/codex-b';cli.parent.mkdir();cli.write_text('#!/bin/sh\n# REAL-CLI-STUB\n');cli.chmod(0o700)
        self.put(self.b,'1.2.3.5:123:user:pass','SG',cli)
        folder=self.home/'scratch';folder.mkdir()
        args=['bwrap','--unshare-user','--ro-bind','/','/','--tmpfs','/run','--tmpfs',str(cat.root())]
        mapping={'chatgpt':self.b,'claude':'claude','antigravity':'antigravity'}
        routes.prepare(folder,args,{'PATH':'/usr/bin'},pin_all=True,masked_dirs={cat.root()},profile_ids=mapping)
        cfg=json.loads((folder/'routes/commands.json').read_text())
        index=cfg['original'].index(str(cli))
        args+=['--remount-ro',str(cat.root()),'/usr/bin/python3','-c',
               'from pathlib import Path; assert not Path('+repr(str(state/'proxy'))+').exists(); assert "REAL-CLI-STUB" in Path("/run/bubble-original/'+str(index)+'").read_text(); assert "Start a known CLI" in Path('+repr(str(cli))+').read_text()']
        r=subprocess.run(args,capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr)
    def test_unit_separate_and_claude_desktop(self):
        profile_units.sync(self.a,reload=False)
        profile_units.sync(self.c,reload=False)
        unit=self.home/'.config/systemd/user'/settings.profile_paths(self.a)[1]
        self.assertIn('Environment=BUBBLE_PROFILE='+self.a,unit.read_text())
        self.assertIn('bubblezip-custom-profiles/'+self.a,unit.read_text())
        self.assertIn('app claude-desktop',(unit.parent/profile_units.desktop_unit(self.c)).read_text())
    def test_migrate_metadata_and_mount_readonly(self):
        other=self.home/'legacy-user';other.mkdir()
        with patch.dict(os.environ,HOME=str(other)),patch.object(settings,'HOME',other):
            key='chatgpt-'+ '1'*16
            legacy=cat.legacy_catalog();legacy.parent.mkdir(parents=True)
            legacy.write_text(json.dumps({key:'Existing B'}))
            old=cat.host_folder('t3')/'agent-profiles.json';old.parent.mkdir(parents=True)
            old.write_text(json.dumps({'chatgpt':key,'claude':'claude','antigravity':'antigravity'}))
            control=cat.initialize()
            self.assertEqual(cat.catalog()[key],'Existing B')
            self.assertEqual(cat.selection('t3')['chatgpt'],key)
            old.write_text(json.dumps({'chatgpt':'chatgpt','claude':'claude','antigravity':'antigravity'}))
            self.assertEqual(cat.selection('t3')['chatgpt'],key)
            # Whole-directory mount forbids in-namespace replacement as well as direct writes.
            dest=cat.selection_file('t3')
            r=subprocess.run(['bwrap','--unshare-user','--bind','/','/','--ro-bind',str(control),str(control),'/usr/bin/python3','-c','from pathlib import Path; Path('+repr(str(dest))+').write_text("{}")'],capture_output=True,timeout=10)
            self.assertNotEqual(r.returncode,0)
            self.assertEqual(cat.selection('t3')['chatgpt'],key)
    def test_new_future_profile_is_hidden_by_root_overlay(self):
        # Actual kernel mount test; no credentials, network or TUN.
        other=settings.profile_paths(self.b)[0]
        secret=other/'proxy';secret.write_text('FAKE-OTHER')
        current=settings.profile_paths(self.a)[0];current.mkdir(exist_ok=True)
        (current/'proxy').write_text('FAKE-CURRENT')
        folder=self.home/'sandbox';folder.mkdir()
        future=cat.root()/'future-created'
        env=dict(os.environ,BUBBLE_PROFILE='antigravity')
        script=f'''import sys,os
from pathlib import Path
sys.path.insert(0,{str(ROOT)!r})
import bubble
from profile_catalog import root
state=Path({str(current)!r});folder=Path({str(folder)!r});other=Path({str(other)!r});future=Path({str(future)!r})
args=['bwrap','--unshare-user','--ro-bind','/','/']
bubble.mask_other_profiles(args,state,state/'proxy')
bubble.mask_current_profile(args,state,folder,{{'country':'DE','language':'de-DE','zone':'Europe/Berlin','doh':''}})
args+=['--remount-ro',str(root()),'/usr/bin/python3','-c',"from pathlib import Path; a=Path("+repr(str(state))+"); b=Path("+repr(str(other))+"); assert not (a/'proxy').exists(); assert not (b/'proxy').exists(); assert (a/'settings.json').is_file(); (a/'app/test').write_text('ok'); print('ready',flush=True); input(); assert not Path("+repr(str(future))+").exists()"]
os.execvp(args[0],args)
'''
        with subprocess.Popen([sys.executable,'-c',script],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as r:
            self.assertEqual(r.stdout.readline().strip(),'ready')
            future.mkdir();(future/'proxy').write_text('FAKE-FUTURE')
            out,err=r.communicate('continue\n',timeout=10)
            self.assertEqual(r.returncode,0,err)
        self.assertEqual((current/'app/test').read_text(),'ok')
if __name__=='__main__':unittest.main()
