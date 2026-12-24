"""Offscreen selector test. Never run the discovered programs."""
import os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from test_panel_profiles import UITests as Base, app, gui
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLineEdit
from discovery import discover

class Selection(unittest.TestCase):
    setUp=Base.setUp
    select=Base.select
    def test_paths(self):
        target=Path.home()/'.local/bin'
        target.mkdir(parents=True,exist_ok=True)
        marker=Path.home()/'started'
        for name in ('chatgpt-a','chatgpt-b','codex','agy','claude'):
            p=target/name
            p.write_text('#!/bin/sh\ntouch "'+str(marker)+'"\n')
            p.chmod(0o700)
        other=Path.home()/'Другой путь'
        other.mkdir()
        (other/'codex').symlink_to(target/'codex')
        self.select('ChatGPT')
        panel=self.panel
        panel.client.setText(str(target/'chatgpt-a'))
        def pick(value):
            m=app.activePopupWidget()
            if value:
                m.findChild(QLineEdit).setText(value)
                for a in m.actions():
                    if a.isVisible() and a.text():
                        QTest.mouseClick(m,Qt.MouseButton.LeftButton,pos=m.actionGeometry(a).center())
                        return
            m.close()
        QTimer.singleShot(30,lambda:pick(''))
        panel.detect()
        self.assertEqual(panel.client.text(),str(target/'chatgpt-a'))
        QTimer.singleShot(30,lambda:pick('chatgpt-b'))
        panel.detect()
        with patch.dict(os.environ,PATH=str(other)+os.pathsep+os.environ['PATH']):
            QTimer.singleShot(30,lambda:pick('Другой'))
            panel.detect(cli=True)
        cfg=panel.config()
        self.assertEqual(cfg['client'],str(target/'chatgpt-b'))
        self.assertEqual(cfg['agent_cli'],str(other/'codex'))
        panel.populate(cfg,'')
        self.assertEqual(panel.client.text(),cfg['client'])
        self.assertIn(str(target/'agy'),discover('antigravity',True))
        self.assertIn(str(target/'claude'),discover('claude',True))
        self.assertFalse(marker.exists())
    def test_codex_custom_auth_directory_action(self):
        from PyQt6.QtWidgets import QFileDialog
        home=Path.home()/'custom profile'
        home.mkdir(exist_ok=True)
        (home/'auth.json').write_text('FAKE-CREDENTIAL');(home/'auth.json').chmod(0o600)
        self.select('ChatGPT')
        def pick():
            m=app.activePopupWidget()
            for a in m.actions():
                if a.text()=='Выбрать каталог авторизации Codex…':
                    QTest.mouseClick(m,Qt.MouseButton.LeftButton,pos=m.actionGeometry(a).center())
                    return
            m.close()
        with patch('codex_profiles.executable',return_value=Path('/usr/bin/true')),patch.object(QFileDialog,'getExistingDirectory',return_value=str(home)):
            QTimer.singleShot(30,pick)
            self.panel.detect(cli=True)
        launcher=Path(self.panel.agentcli.text())
        self.assertTrue(launcher.is_file())
        self.assertIn(str(home),launcher.read_text())
        self.assertNotIn('FAKE-CREDENTIAL',launcher.read_text())
del Base
if __name__=='__main__':unittest.main()
