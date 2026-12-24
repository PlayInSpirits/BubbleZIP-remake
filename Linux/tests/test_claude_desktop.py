"""Claude GUI/CLI contract checks: real Qt widgets and temporary settings; no network."""
import unittest,os,sys,subprocess
from pathlib import Path
from unittest.mock import patch
from test_panel_profiles import UITests as Base, gui, app, temp
import settings,installation,agent_routes,discovery

class ClaudeDesktop(unittest.TestCase):
    setUp=Base.setUp
    select=Base.select
    def fake_paths(self):
        path=self.state/'claude';path.write_text('#!/bin/sh\nexit 99\n');path.chmod(0o700)
        desktop=self.state/'claude-desktop';desktop.write_text('#!/bin/sh\nexit 98\n');desktop.chmod(0o700)
        return path,desktop
    def test_existing_cli_field_remains_legacy_key(self):
        p=self.panel; self.select('Claude Code');cli,desktop=self.fake_paths()
        base=settings.DEFAULT.copy();base['client']=str(cli);p.populate(base,'')
        self.assertEqual(p.agentcli.text(),str(cli));self.assertFalse(p.client.text())
        p.client.setText(str(desktop));cfg=p.config()
        self.assertEqual(cfg['desktop_client'],str(desktop));self.assertEqual(cfg['client'],str(cli))
        self.assertEqual(agent_routes.cli_path('claude',cfg),str(cli))
        self.select('Antigravity');self.select('Claude Code');self.assertEqual(p.agentcli.text(),str(cli));self.assertEqual(p.client.text(),str(desktop))
    def test_desktop_and_cli_buttons_distinct(self):
        p=self.panel;self.select('Claude Code');cli,desktop=self.fake_paths();p.agentcli.setText(str(cli));p.client.setText(str(desktop))
        self.assertTrue(p.desktopbtn.isVisible());self.assertTrue(p.desktopaction.isVisible());self.assertTrue(p.clirow.isVisible())
        with patch.object(p,'ready',return_value=True),patch.object(installation,'desktop_executable',return_value=desktop),patch.object(p,'start') as start:
            p.desktopbtn.click();p.desktopaction.trigger();p.launchbtn.click();p.runaction.trigger()
            self.assertEqual([x.args[0] for x in start.call_args_list],['launch-desktop','launch-desktop','launch','launch'])
        self.select('ChatGPT');self.assertFalse(p.desktopbtn.isVisible());self.assertFalse(p.desktopaction.isVisible())
    def test_distinct_discovery_no_fallback_to_cli(self):
        cli,desktop=self.fake_paths(); self.assertTrue(installation.valid_claude_desktop(desktop,cli));self.assertFalse(installation.valid_claude_desktop(cli,cli));self.assertFalse(installation.valid_claude_desktop(cli))
        with patch.dict(os.environ,PATH=str(self.state)):
            self.assertIn(str(desktop),discovery.discover('claude',False));self.assertNotIn(str(cli),discovery.discover('claude',False))
            self.assertIn(str(cli),discovery.discover('claude',True));self.assertNotIn(str(desktop),discovery.discover('claude',True))
        with patch.object(installation,'read',return_value={'client':str(cli),'desktop_client':str(cli)}):
            with self.assertRaises(FileNotFoundError):installation.desktop_executable()
    def test_desktop_lock_blocks_concurrent_save_or_launch(self):
        with patch.object(installation,'profile_paths',return_value=(self.state,'unit')):
            lock=installation.desktop_lock();self.assertIsNotNone(lock)
            with lock:self.assertIsNone(installation.desktop_lock())
            with installation.desktop_lock():pass
    def test_mask_unconfigured_other_profiles(self):
        import bubble
        base=self.state/'home';base.mkdir();current=base/'profile-claude';current.mkdir()
        with patch.object(bubble,'HOME',base),patch.object(settings,'profile_paths',side_effect=lambda name:(base/('profile-'+name),'unit')):
            args=[];bubble.mask_other_profiles(args,current,current/'proxy')
            target=base/'profile-chatgpt';self.assertTrue(target.is_dir())
            self.assertIn(['--tmpfs',str(target),'--remount-ro',str(target)],[args[i:i+4] for i in range(len(args))])
            self.assertNotIn(str(current),args)
            self.assertFalse((target/'proxy').exists())

    def test_current_profile_mask_preserves_only_needed_state(self):
        import bubble,json
        state=self.state/'current';state.mkdir();folder=self.state/'session';folder.mkdir()
        (state/'proxy').write_text('FAKE-SECRET');cfg=settings.DEFAULT.copy()
        args=[];bubble.mask_current_profile(args,state,folder,cfg)
        self.assertIn(['--tmpfs',str(state)],[args[i:i+2] for i in range(len(args))])
        self.assertNotIn(str(state/'proxy'),args)
        self.assertEqual(json.loads((folder/'settings-view.json').read_text()),cfg)
        self.assertIn(['--bind',str(state/'browser'),str(state/'browser')],[args[i:i+3] for i in range(len(args))])
        self.assertIn(['--remount-ro',str(state)],[args[i:i+2] for i in range(len(args))])
        self.assertEqual((state/'proxy').read_text(),'FAKE-SECRET')

    def test_action_missing_proxy_fails_closed(self):
        home=self.state/'empty-home';home.mkdir()
        r=subprocess.run([sys.executable,'-B',str(gui.ROOT/'actions.py'),'launch-desktop','claude'],env={'HOME':str(home),'PATH':'/no-executables','LANG':'C.UTF-8'},capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,1);self.assertIn('Сначала настройте подключение',r.stdout);self.assertNotIn('Traceback',r.stderr)
    def test_desktop_launch_service_has_no_direct_fallback(self):
        # Static entry point and mocked app command; never execute configured paths.
        text=(gui.ROOT.parent/'install.sh').read_text()
        self.assertIn('ExecStart=/usr/bin/python3 -E -s -B "$base/bubble.py" app claude-desktop',text)
        self.assertIn('ConditionPathExists=%h/.local/share/bubblezip-claude/proxy',text)
        self.assertIn('KillMode=control-group',text)
        with patch.dict(os.environ,BUBBLE_PROFILE='claude'):
            import bubble
            cli,desktop=self.fake_paths()
            with patch.object(bubble,'PROFILE','claude'),patch.object(bubble,'KIND','claude'),patch.object(installation,'desktop_executable',return_value=desktop):
                cmd=bubble.client_command(desktop=True);self.assertEqual(cmd[0],str(desktop));self.assertTrue(any(x.startswith('--user-data-dir=') for x in cmd));self.assertNotIn(str(cli),cmd)

del Base
if __name__=='__main__':unittest.main()
