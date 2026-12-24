import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BubbleZip/app'))
from codex_profiles import account_homes,make_launcher,valid_home
from sandbox_scope import limits,sync,NAME
from discovery import discover

SCRIPT='''#!/usr/bin/bash
set -euo pipefail
umask 077
if [[ "${CHATGPT_B_LIMITS:-0}" != 1 ]]; then
    export CHATGPT_B_LIMITS=1
    exec systemd-run --user --scope --quiet --expand-environment=no -p CPUQuota=400% -p MemoryMax=4G -p MemorySwapMax=0 -- /usr/bin/taskset -c 0-3 "$0" "$@"
fi
'''
class Profiles(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.env=self.enterContext(patch.dict(os.environ,HOME=str(self.home),XDG_DATA_HOME=str(self.home/'Данные'),XDG_STATE_HOME=str(self.home/'State'),PATH='/usr/bin',clear=False))
        self.env.pop('CODEX_HOME',None)
    def create(self,p,text='#!/bin/sh\nexit 0\n'):
        p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);p.chmod(0o700);return p
    def test_discovery_variants(self):
        custom=self.create(self.home/'.local/bin/codex-b-bubble')
        custom2=self.create(self.home/'bin space/codex-office')
        omarchy=self.create(self.home/'.local/state/omarchy/agent-accounts/bin/codex-personal')
        with patch.dict(os.environ,PATH=str(custom2.parent)):
            res=discover('chatgpt',True)
        self.assertTrue({str(custom),str(custom2),str(omarchy)}.issubset(res))
    def test_profile_discovery_and_guard(self):
        p=self.home/'Данные/chatgpt-sandboxes/Work B/home/.codex'
        p.mkdir(parents=True);(p/'auth.json').write_text('FAKE-DO-NOT-READ');(p/'auth.json').chmod(0o600)
        p2=self.home/'State/omarchy/agent-accounts/employee/.codex'
        p2.mkdir(parents=True);(p2/'auth.json').write_text('FAKE');(p2/'auth.json').chmod(0o600)
        self.assertEqual(set(account_homes()),{p,p2})
        target=Path(make_launcher(p,binary='/usr/bin/true'))
        self.assertIn(str(p),target.read_text())
        self.assertNotIn('FAKE-DO-NOT-READ',target.read_text())
        self.assertEqual(make_launcher(p,binary='/usr/bin/true'),str(target))
        self.assertEqual(subprocess.run(['/usr/bin/bash','-n',str(target)]).returncode,0)
        self.assertNotEqual(subprocess.run([str(target)],env={}).returncode,0)
        target.write_text('user edit')
        with self.assertRaises(ValueError):make_launcher(p,binary='/usr/bin/true')
        self.assertEqual(target.read_text(),'user edit')
    def test_auth_permissions_rechecked_on_launch(self):
        import socket
        p=self.home/'private-profile';p.mkdir(mode=0o700)
        auth=p/'auth.json';auth.write_text('FAKE');auth.chmod(0o600)
        stub=self.create(self.home/'codex-fixture',"#!/bin/sh\nprintf '%s|%s' \"$CODEX_HOME\" \"${OPENAI_API_KEY:-}\"\n")
        target=make_launcher(p,binary=stub)
        try:sock=socket.socket(socket.AF_UNIX)
        except PermissionError:self.skipTest('AF_UNIX unavailable in cloud sandbox')
        try:
            path=self.home/'control.sock';sock.bind(str(path))
            args=['bwrap','--unshare-user','--ro-bind','/','/','--tmpfs','/run','--ro-bind',str(path),'/run/bubble.sock',target]
            env=dict(os.environ,BUBBLE_PROFILE='chatgpt',OPENAI_API_KEY='FAKE-OVERRIDE')
            r=subprocess.run(args,env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout,str(p)+'|')
            auth.chmod(0o644)
            self.assertIsNone(valid_home(p))
            r=subprocess.run(args,env=env,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(r.returncode,0)
        finally:sock.close()
    def test_auth_private_metadata(self):
        p=self.home/'private-home';p.mkdir(mode=0o700)
        auth=p/'auth.json';auth.write_text('FAKE');auth.chmod(0o600)
        self.assertEqual(valid_home(p),p)
        auth.chmod(0o644);self.assertIsNone(valid_home(p))
        auth.chmod(0o600);p.chmod(0o777);self.assertIsNone(valid_home(p))
    def test_invalid_home(self):
        p=self.home/'missing';p.mkdir()
        self.assertIsNone(valid_home(p))
        with self.assertRaises(ValueError):make_launcher(p,binary='/usr/bin/true')
    def test_scope_and_removal(self):
        p=self.create(self.home/'other dir/chatgpt-b',SCRIPT)
        self.assertEqual(limits(p),('CHATGPT_B_LIMITS','400','4G','0-3'))
        sync(p,self.home)
        target=self.home/'.config/systemd/user/bubblezip-chatgpt.service.d'/NAME
        self.assertIn('Environment=CHATGPT_B_LIMITS=1',target.read_text())
        self.assertIn('CPUAffinity=0-3',target.read_text())
        manual=target.with_name('50-sandbox-b.conf');manual.write_text('manual')
        sync(None,self.home);self.assertFalse(target.exists());self.assertEqual(manual.read_text(),'manual')
    def test_unrecognized_script_not_used(self):
        p=self.create(self.home/'chatgpt-b',SCRIPT.replace('CPUQuota=400%','CPUQuota=$(danger)'))
        self.assertIsNone(limits(p))
        sync(p,self.home)
        self.assertFalse((self.home/'.config/systemd/user/bubblezip-chatgpt.service.d'/NAME).exists())
if __name__=='__main__':unittest.main()
