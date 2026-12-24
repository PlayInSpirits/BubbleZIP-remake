"""Offscreen Qt: creating profiles and selecting one per provider/host."""
import unittest
from unittest.mock import patch
from test_panel_profiles import UITests as Base, gui, app
from PyQt6.QtWidgets import QInputDialog
from profile_catalog import selection,kind,catalog
class CustomUI(unittest.TestCase):
    setUp=Base.setUp
    select=Base.select
    def test_create_and_choose(self):
        p=self.panel
        with patch.object(QInputDialog,'getItem',return_value=('ChatGPT',True)),patch.object(QInputDialog,'getText',return_value=('ChatGPT тест B',True)):
            p.addprofile.click()
        app.processEvents()
        self.assertEqual(p.selector.currentText(),'ChatGPT тест B')
        key=p.profile
        self.assertEqual(kind(key),'chatgpt')
        self.assertEqual(p.client.text(),'')
        self.assertEqual(p.agentcli.text(),'')
        self.assertFalse(p.secret.exists())
        p.client.setText('/fake/gui-b')
        p.agentcli.setText('/fake/codex-b')
        self.select('T3 Code')
        with patch.object(QInputDialog,'getItem',return_value=('ChatGPT тест B · —',True)),patch('shortcut.sync_t3'):
            p.routebuttons['chatgpt'][0].click()
        app.processEvents()
        self.assertEqual(p.profile,'t3')
        self.assertEqual(selection('t3')['chatgpt'],key)
        self.assertIn('ChatGPT тест B',p.routebuttons['chatgpt'][0].text())
        self.select('Herdr App')
        self.assertEqual(selection('herdr')['chatgpt'],'chatgpt')
        with patch.object(QInputDialog,'getItem',return_value=('ChatGPT тест B · —',True)):
            p.routebuttons['chatgpt'][0].click()
        self.assertEqual(selection('herdr')['chatgpt'],key)
        self.select('ChatGPT тест B')
        self.assertEqual(p.agentcli.text(),'/fake/codex-b')
        self.select('ChatGPT')
        self.assertNotEqual(p.agentcli.text(),'/fake/codex-b')
del Base
if __name__=='__main__':unittest.main()
