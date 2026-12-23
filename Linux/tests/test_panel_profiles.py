"""Actual Qt widgets, local temporary HOME, no network/agent account/TUN."""
import contextlib, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
temp=tempfile.TemporaryDirectory()
os.environ.update(QT_QPA_PLATFORM='offscreen',HOME=temp.name,
                  XDG_RUNTIME_DIR=temp.name,XDG_CACHE_HOME=temp.name+'/cache')
os.environ.pop('BUBBLE_PROFILE',None)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BubbleZip/app'))
from PyQt6.QtWidgets import QApplication,QPushButton
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QProcess
import gui, settings,t3_host
app=QApplication.instance() or QApplication(['BubbleZip—offline QA'])
gui.icon=QIcon()
class UITests(unittest.TestCase):
    def setUp(self):
        stack=self.enterContext(contextlib.ExitStack())
        self.active=stack.enter_context(patch.object(gui,'current',return_value=False))
        self.state=Path(tempfile.mkdtemp(dir=temp.name))
        stack.enter_context(patch.object(t3_host,'state_dir',return_value=self.state))
        self.panel=p=gui.Panel()
        p.show();app.processEvents()
        self.addCleanup(p.deleteLater);self.addCleanup(p.tray.hide);self.addCleanup(p.timer.stop)
    def select(self,name='T3 Code'):
        p=self.panel;p.selector.setCurrentText(name);app.processEvents()
        self.assertEqual(p.selector.currentText(),name)
    def fake_desktop(self):
        path=self.state/'Каталог и пробелы'/'Test Desktop.AppImage'
        path.parent.mkdir();path.write_bytes(b'\x7fELF'+b'\0'*20);path.chmod(0o700)
        return path
    def test_select_is_normal_profile_not_service(self):
        p=self.panel
        self.assertNotIn('t3',settings.CLIENTS)
        with self.assertRaises(ValueError):settings.profile_paths('t3')
        self.active.reset_mock()
        self.select()
        self.assertEqual(p.profile,'t3');self.assertIsNone(p.unit)
        self.assertEqual(p.launchbtn.text(),'Открыть T3 Code');self.assertEqual(p.launchbtn.objectName(),'main')
        self.assertEqual(p.runaction.text(),p.launchbtn.text())
        self.assertTrue(p.routes.isVisible());self.assertFalse(p.proxy.isVisible());self.assertFalse(p.doh.isVisible())
        self.assertFalse(p.traytest.isVisible());self.assertFalse(p.testbtn.isVisible())
        self.assertNotIn('ZCode',[p.selector.itemText(i) for i in range(p.selector.count())])
        self.assertEqual([x.text() for x in p.findChildren(QPushButton) if x.text().startswith('Открыть T3')],['Открыть T3 Code'])
        p.refresh();self.active.assert_not_called()
    def test_fields_restore_and_unsaved_drafts_preserved(self):
        p=self.panel
        p.proxy.setText('draft-test-value');self.select()
        self.assertFalse(p.proxy.text());self.assertFalse(p.agentcli.isVisible())
        p.client.setText('/несохранённый путь')
        for profile in ('Herdr App','Herdr TUI','Claude Code','ChatGPT','Antigravity'):
            self.select(profile)
            self.assertEqual(p.netbox.isVisible(),not profile.startswith('Herdr'));self.assertEqual(p.testbtn.isVisible(),not profile.startswith('Herdr'))
        self.assertEqual(p.proxy.text(),'draft-test-value')
        self.select();self.assertEqual(p.client.text(),'/несохранённый путь')
    def test_child_buttons_select_existing_profiles(self):
        p=self.panel
        for key in ('chatgpt','claude','antigravity'):
            self.select()
            b,caption=p.routebuttons[key];self.assertTrue(b.isVisible());b.click()
            self.assertEqual(p.profile,key);self.assertEqual(p.launchbtn.text(),'Открыть Claude Code CLI' if key=='claude' else 'Открыть '+settings.CLIENTS[key])
    def test_save_uses_only_t3_path_and_survives_reopen(self):
        p=self.panel;self.select();exe=self.fake_desktop();p.client.setText(str(exe))
        with patch.object(p,'start') as network,patch.object(gui,'control') as sysctl:
            p.savebtn.click();network.assert_not_called();sysctl.assert_not_called()
        self.assertEqual((self.state/'desktop-path').read_text(),str(exe)+'\n')
        self.assertFalse((self.state/'proxy').exists());self.assertFalse(p.dirty())
        self.select('Herdr App');self.select();self.assertEqual(p.client.text(),str(exe))
        p2=gui.Panel();p2.selector.setCurrentText('T3 Code')
        self.assertEqual(p2.client.text(),str(exe));p2.tray.hide();p2.timer.stop();p2.deleteLater()
    def test_main_button_and_tray_launch_the_same_isolated_entrypoint(self):
        p=self.panel;self.select();exe=self.fake_desktop();p.client.setText(str(exe));p.savebtn.click()
        with patch.object(QProcess,'startDetached',return_value=(True,1)) as launch,patch.object(p,'start') as network:
            p.launchbtn.click();p.runaction.trigger()
            self.assertEqual(launch.call_count,2);network.assert_not_called()
            for call in launch.call_args_list:
                self.assertEqual(call.args[-1],['-E','-s','-B',str(gui.ROOT/'t3_host.py'),'--desktop',str(exe)])
    def test_invalid_missing_path_will_not_launch(self):
        p=self.panel;self.select();p.client.clear()
        with patch.object(QProcess,'startDetached',return_value=(True,1)) as run:
            p.launchbtn.click();p.client.setText('missing');p.savebtn.click();p.runaction.trigger();run.assert_not_called()
        self.assertFalse((self.state/'desktop-path').exists())
    def test_profile_test_does_not_run_on_parent(self):
        p=self.panel;self.select()
        with patch.object(p,'start') as run:p.test();run.assert_not_called()
if __name__=='__main__':unittest.main()
