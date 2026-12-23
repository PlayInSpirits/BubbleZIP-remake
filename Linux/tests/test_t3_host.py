"""Portable offline contract tests; these do NOT pretend to exercise kernel TUN."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]/'BubbleZip/app'
sys.path.insert(0,str(APP))
import t3_host as t3
import agent_routes as routes

class RouteProbe:
    def __init__(self, cfg):
        self.data=json.dumps(['test-signature',cfg]).encode()
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def settimeout(self,*args):pass
    def connect(self,path):self.path=path
    def sendall(self,data):assert data==b'?'
    def recv(self,n):
        data,self.data=self.data,b''
        return data

class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'Каталог с пробелами'
        self.root.mkdir()
    def test_shortcuts_separate_entries_refresh_and_no_overwrite(self):
        import shortcut
        from shutil import which
        desktop=self.root/'Рабочий стол';desktop.mkdir()
        panel=self.root/'Панель с пробелами'
        countries={'claude':'BB','chatgpt':'AA','antigravity':'—','herdr':'CC'}
        with patch.object(shortcut,'HOME',self.root),patch.object(shortcut,'ROOT',panel),patch.object(shortcut,'desktop_dir',return_value=desktop),patch.object(shortcut,'saved_region',side_effect=lambda n:countries[n]):
            shortcut.sync_t3();shortcut.sync_profile('herdr')
            entry=self.root/'.local/share/applications/bubblezip-t3.desktop'
            original=entry.read_text()
            self.assertIn('Codex AA / Claude BB / agy —',original)
            self.assertIn('t3_host.py" "--shortcut"',original)
            self.assertNotIn('actions.py',original)
            self.assertEqual(original,(desktop/'bubblezip-t3.desktop').read_text())
            self.assertIn('Herdr App Bubble Multi',(desktop/'bubblezip-herdr.desktop').read_text())
            countries['claude']='DD';shortcut.sync_t3()
            self.assertIn('Claude DD',entry.read_text());self.assertNotIn('Claude BB',entry.read_text())
            other=desktop/'bubblezip-t3.desktop';other.write_text('user file');shortcut.sync_t3()
            self.assertEqual(other.read_text(),'user file')
            self.assertEqual(stat.S_IMODE((desktop/'bubblezip-herdr.desktop').stat().st_mode),0o700)
            if which('desktop-file-validate'):
                subprocess.run(['desktop-file-validate',str(entry)],check=True,capture_output=True)
    def test_shortcut_refuses_home_as_desktop(self):
        import shortcut
        result=subprocess.CompletedProcess([],0,str(self.root)+'\n','')
        with patch.object(shortcut,'HOME',self.root),patch('subprocess.run',return_value=result):
            self.assertIsNone(shortcut.desktop_dir())
    def test_record_of_saved_region_not_live_traffic(self):
        import shortcut
        with patch.object(shortcut,'profile_paths',return_value=(self.root,'unit')):
            self.assertEqual(shortcut.saved_region('claude'),'—')
            (self.root/'proxy').write_text('127.0.0.1:8080:user:test-fixture')
            (self.root/'settings.json').write_text('{"country":"AA"}')
            with patch('route_guard.require',side_effect=ValueError): self.assertEqual(shortcut.saved_region('claude'),'—')
            with patch('route_guard.require') as require:
                self.assertEqual(shortcut.saved_region('claude'),'AA')
                self.assertEqual(require.call_args.args[0],'claude')
    def test_existing_actions_reject_missing_profile(self):
        for profile in ('antigravity','claude','chatgpt','herdr','herdrcli'):
            with self.subTest(profile=profile):
                p=subprocess.run([sys.executable,'-B',str(APP/'actions.py'),'launch',profile],
                                 env={'HOME':str(self.root),'PATH':'/no-executables','LANG':'C.UTF-8'},
                                 capture_output=True,text=True,timeout=5)
                self.assertEqual(p.returncode,1)
                self.assertIn('Herdr' if profile.startswith('herdr') else 'Сначала настройте подключение',p.stdout+p.stderr)
                self.assertNotIn('Traceback',p.stderr)
    def test_existing_broker_blocks_missing_proxy_before_launch(self):
        for name in routes.NAMES.values():
            with patch.object(routes,'profile_paths',return_value=(self.root/name,'unit')):
                with self.assertRaisesRegex(routes.guard.Blocked,'Нет прокси'):
                    routes.Snapshot(name)
    def test_selected_binary_cannot_silently_change(self):
        name='codex';path='/tmp/original-test-binary'
        config={'root':str(APP),'states':{'chatgpt':'/tmp/missing'},
                'commands':{name:path},'selected':{name:path},'original':[]}
        probe=RouteProbe(dict(agent_cli='/tmp/changed-test-binary',language='en-US',zone='UTC',doh=''))
        with patch.object(sys,'argv',[t3.TARGET+name]),patch('os.execve') as run,patch.object(Path,'read_text',return_value=json.dumps(config)),patch('socket.socket',return_value=probe):
            with self.assertRaisesRegex(SystemExit,'изменился'):
                exec(compile((APP/'agent.py').read_bytes(),str(APP/'agent.py'),'exec'),{'__name__':'__main__'})
            run.assert_not_called()
    def test_broker_import_does_not_read_an_unrelated_profile(self):
        bad=self.root/'.local/share/bubblezip'
        bad.mkdir(parents=True)
        (bad/'settings.json').write_text('intentionally invalid')
        result=subprocess.run([sys.executable,'-B','-c','import agent_routes; print(len(agent_routes.NAMES))'],
                                cwd=APP,env={'HOME':str(self.root),'PATH':'/no-executables'},capture_output=True,text=True)
        self.assertEqual((result.returncode,result.stdout.strip()),(0,'3'))
    def test_shared_or_redirected_state_refused(self):
        target=self.root/'ordinary-t3';target.mkdir()
        state=self.root/t3.APP
        state.mkdir()
        (state/'home').symlink_to(target,target_is_directory=True)
        with self.assertRaises(ValueError):t3.save_settings(state)
        self.assertEqual(list(target.iterdir()),[])
        (state/'home').unlink()
        state.chmod(0o777)
        with self.assertRaises(ValueError):t3.check_state(state)
    def test_managed_policy_never_shadowed(self):
        path=self.root/'policy.json';path.write_text('{}')
        with self.assertRaisesRegex(ValueError,'политика'):t3.check_machine_policy(path)
        self.assertEqual(path.read_text(),'{}')
    def test_retirement_only_touches_known_managed_artifacts(self):
        import retired
        base=self.root/'Программы с пробелами'
        units=self.root/'.config/systemd/user';units.mkdir(parents=True)
        apps=self.root/'.local/share/applications';apps.mkdir(parents=True)
        unit=units/'bubblezip-zcode.service';unit.write_text('Description=BubbleZip network\nEnvironment=BUBBLE_PROFILE=zcode\nExecStart=/usr/bin/python3 -B "'+str(base/'bubble.py')+'" standby\n')
        custom=units/'bubblezip-zcodecli.service';custom.write_text('My custom service')
        old=apps/'bubblezip-zcode.desktop';old.write_text('[Desktop Entry]\nType=Application\nExec=/usr/bin/python3 -B "'+str(base/'actions.py')+'" launch zcode\n')
        secret=self.root/'proxy';secret.write_text('neutral fixture')
        history=[]
        def running(cmd,**kw):
            history.append(cmd);return subprocess.CompletedProcess(cmd,0,'working','')
        with self.assertRaises(RuntimeError):retired.retire(base,True,self.root,running)
        self.assertTrue(old.is_file());self.assertEqual(len(history),1)
        history.clear()
        def stopped(cmd,**kw):
            history.append(cmd);return subprocess.CompletedProcess(cmd,0,'','')
        retired.retire(base,True,self.root,stopped)
        self.assertIn(['systemctl','--user','disable','--now','bubblezip-zcode.service'],history)
        self.assertEqual(custom.read_text(),'My custom service')
        self.assertTrue(unit.is_file());self.assertEqual(secret.read_text(),'neutral fixture')
        self.assertTrue((apps/'bubblezip-zcode.desktop.retired-v1.4').is_file())
    def test_driver_settings(self):
        original={'keep':{'favorite':True},'providerInstances':{'claudeAgent':{'driver':'claudeAgent','config':{'customModels':['my-model']}}}}
        c=t3.settings(original)
        self.assertEqual(c['keep'],{'favorite':True})
        self.assertEqual(c['providerInstances']['claudeAgent']['config']['customModels'],['my-model'])
        self.assertEqual({d:e['config']['binaryPath'] for d,e in c['providerInstances'].items()},
                         {'codex':'/run/bubble-bin/codex','claudeAgent':'/run/bubble-bin/claude','antigravity':'/run/bubble-bin/agy'})
        self.assertEqual(c['providerInstances']['codex']['config']['setupMode'],'existing')
        self.assertEqual(c,t3.settings(c))
    def test_conflicts_abort(self):
        for v in ([],{'providerInstances':[]},{'providerInstances':{'codex':{'driver':'claudeAgent'}}}):
            with self.assertRaises(ValueError):t3.settings(v)
    def test_original_global_settings_untouched(self):
        old=self.root/'.t3/userdata/settings.json'
        old.parent.mkdir(parents=True)
        old.write_bytes(b'local-fixture')
        t3.save_settings(self.root/t3.APP)
        new=self.root/t3.APP/'home/userdata/settings.json'
        self.assertEqual(old.read_bytes(),b'local-fixture')
        self.assertEqual(stat.S_IMODE(new.stat().st_mode),0o600)
        self.assertEqual(json.loads(new.read_text())['providerInstances']['codex']['config']['binaryPath'],t3.TARGET+'codex')
    def test_environment(self):
        env=t3.clean_env(self.root,dict(HOME='/home/test',HTTP_PROXY='do-not-use',OPENAI_API_KEY='x',SSH_AUTH_SOCK='/not/shared',
                                       WAYLAND_DISPLAY='wayland-7',TZ='UTC',LANG='C',NODE_OPTIONS='--inspect',T3CODE_HOME='/not/shared'))
        self.assertEqual(env['TZ'],'UTC'); self.assertEqual(env['T3CODE_HOME'],str(self.root/'home'))
        for k in ('HTTP_PROXY','OPENAI_API_KEY','SSH_AUTH_SOCK','NODE_OPTIONS'): self.assertNotIn(k,env)
    def test_explicit_missing_is_not_replaced(self):
        with self.assertRaises(ValueError):t3.resolve_desktop(self.root/'missing')
    def test_ordinary_wrapper_is_not_desktop(self):
        sh=self.root/'start';sh.write_text('#!/bin/sh\nexit 0\n');sh.chmod(0o755)
        with self.assertRaises(ValueError):t3.desktop(sh)
    def test_kernel_loopback_validation_rejects_extra_interface(self):
        with patch('socket.if_nameindex',return_value=[(1,'lo'),(2,'eth0')]):
            with self.assertRaisesRegex(ValueError,'loopback'):t3.inside(Path('/not/launched'))
    def test_no_display_does_not_start_desktop(self):
        with self.assertRaises(ValueError):t3.plan(Path('/no-client'),self.root,self.root,dict(XDG_RUNTIME_DIR='/run'),routes.prepare)
    def test_command_plan(self):
        folder=self.root/'test';folder.mkdir()
        state=self.root/'state';state.mkdir()
        env={'XDG_RUNTIME_DIR':'/run/user/1000','WAYLAND_DISPLAY':'wayland-6','PATH':'/no-such-bin'}
        ep=Path('/run/user/1000/wayland-6')
        original=Path.stat
        import types
        def statpath(p,*a,**kw):
            return types.SimpleNamespace(st_mode=stat.S_IFSOCK,st_uid=os.getuid()) if p==ep else original(p,*a,**kw)
        def empty_state(p):return (self.root/'missing'/p,'unit')
        with patch.object(Path,'stat',statpath),patch.object(routes,'HOME',self.root),patch.object(routes,'profile_paths',empty_state),patch('settings.profile_paths',empty_state),patch('settings.SUBSCRIPTIONS',self.root/'subscriptions'),patch('route_guard.DIRECTORY',self.root/'route-state'),patch.object(Path,'home',return_value=self.root):
            args=t3.plan(self.root/'the.AppImage',folder,state,env,routes.prepare)
        self.assertIn('--unshare-net',args);self.assertNotIn('--share-net',args);self.assertNotIn('CAP_NET_ADMIN',args)
        self.assertNotIn('/run/bubble.sock',args);self.assertNotIn('--no-sandbox',args)
        self.assertIn('--inside',args)
        self.assertEqual([x for x in args if x.startswith(t3.TARGET)], [t3.TARGET+n for n in routes.NAMES])
        self.assertEqual(env['PATH'].split(':')[0],t3.TARGET.rstrip('/'))
        self.assertNotIn('parent',(folder/'routes/commands.json').read_text())
        for key in ('antigravity','claude','chatgpt'):
            path=str(self.root/'missing'/key)
            self.assertIn(['--tmpfs',path],[args[i:i+2] for i in range(len(args))])
            self.assertIn(['--remount-ro',path],[args[i:i+2] for i in range(len(args))])
        self.assertTrue((self.root/'subscriptions').is_dir());self.assertTrue((self.root/'route-state').is_dir())
    def test_masked_profile_cli_is_rebound_without_credentials(self):
        root=self.root/'profile';root.mkdir();cli=root/'chosen-claude';cli.write_text('#!/bin/sh\nexit 0\n');cli.chmod(0o700)
        folder=self.root/'launch';folder.mkdir();args=['--tmpfs',str(root)];env={'PATH':'/no-executables'}
        with patch.object(routes,'HOME',self.root),patch.object(routes,'profile_paths',side_effect=lambda name:(root if name=='claude' else self.root/name,'unit')),patch.object(routes,'read',side_effect=lambda state:{'client':str(cli)} if state==root else {}):
            routes.prepare(folder,args,env,pin_all=True,masked_dirs={root})
        cfg=json.loads((folder/'routes/commands.json').read_text());self.assertEqual(cfg['commands']['claude'],str(cli));self.assertIn(str(cli),cfg['original']);self.assertNotIn(str(root/'proxy'),args)
        self.assertIn(['/run/bubble-original/'+str(cfg['original'].index(str(cli)))],[args[i:i+1] for i in range(len(args))])

    def test_real_argument_and_stdio_contract(self):
        # Exercise the shipped agent.py entry (loads its config, selects its fixed socket,
        # builds the nested command and invokes execve). Replace the external kernel/TUN
        # and broker only. A real mock CLI child receives argv and round-trips stdin.
        program=compile((APP/'agent.py').read_bytes(),str(APP/'agent.py'),'exec')
        selected={}
        for name in routes.NAMES:
            p=self.root/(name+' helper')
            p.write_text('#!/usr/bin/env python3\nimport sys,os,json\nprint(json.dumps([os.environ["BUBBLE_PROFILE"],sys.argv[1:],sys.stdin.read()]))\n')
            p.chmod(0o700);selected[name]=str(p)
        cfg={'root':str(APP),'states':{p:str(self.root/p) for p in routes.NAMES.values()},'original':[],
             'commands':selected,'selected':selected}
        for name,profile in routes.NAMES.items():
            with self.subTest(agent=name):
                probe=RouteProbe(dict(agent_cli=selected[name],language='en-US',zone='UTC',doh=''))
                seen=[]
                def mock_exec(binary,args,env):
                    assert binary=='/usr/bin/bwrap' and '--unshare-net' in args
                    self.assertIn(Path('/run/bubble-routes')/profile,args)
                    self.assertEqual(str(args[-2]),selected[name])
                    self.assertNotIn('HTTP_PROXY',env)
                    self.assertNotIn('DISABLE_INSTALLATION_CHECKS',env)
                    self.assertEqual(env['TZ'],'Etc/UTC')
                    q=subprocess.run([str(x) for x in args[-2:]],input='{"probe":true}\n',text=True,
                                     capture_output=True,env=env,check=True)
                    seen.append(json.loads(q.stdout))
                with patch.object(Path,'read_text',return_value=json.dumps(cfg)),patch('socket.socket',return_value=probe),patch('os.execve',mock_exec),patch.object(sys,'argv',[t3.TARGET+name,'параметр с пробелами']),patch.dict(os.environ,{'XDG_RUNTIME_DIR':'/run/user/1000','TZ':'Etc/UTC','BUBBLE_T3_LOCAL_UI':'1','HTTP_PROXY':'blocked'}):
                    exec(program,{'__name__':'__main__'})
                self.assertEqual(probe.path,'/run/bubble-routes/'+profile)
                self.assertEqual(seen,[[profile,['параметр с пробелами'],'{"probe":true}\n']])
    def test_no_fallback_if_agent_missing(self):
        cfg={'commands':{},'root':str(APP),'states':{'chatgpt':'/tmp/missing'}}
        with patch.object(sys,'argv',[t3.TARGET+'codex']),patch('os.execve') as run,patch.object(Path,'read_text',return_value=json.dumps(cfg)):
            with self.assertRaisesRegex(SystemExit,'заблокирован'):
                exec(compile((APP/'agent.py').read_bytes(),str(APP/'agent.py'),'exec'),{'__name__':'__main__'})
            run.assert_not_called()
    def test_sandbox_entrypoint_rejects_invalid_desktop(self):
        result=subprocess.run([sys.executable,'-B',str(APP/'t3_host.py'),'--inside',str(self.root/'not-a-desktop')],text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0);self.assertIn('T3 Code',result.stderr)
    def test_old_profile_does_not_open_another(self):
        import settings
        for name in ('obsolete-name','another-name'):
            with self.assertRaises(ValueError):settings.profile_paths(name)
        self.assertEqual(set(settings.CLIENTS),{'antigravity','claude','chatgpt','herdr','herdrcli'})

if __name__=='__main__':unittest.main()
