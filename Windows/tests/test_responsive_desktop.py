"""Portable Qt widget/regression checks; no native clients or network are started."""
import os,sys,tempfile,struct,json
from pathlib import Path
from unittest.mock import patch
home=tempfile.TemporaryDirectory()
os.environ.update(QT_QPA_PLATFORM='offscreen',HOME=home.name,PROGRAMDATA=home.name,LOCALAPPDATA=home.name,XDG_CACHE_HOME=home.name+'/cache')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gui
from PyQt6.QtWidgets import QApplication,QPushButton,QLineEdit,QComboBox,QCheckBox,QLabel
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QPoint,Qt
from PyQt6.QtTest import QTest
import installation,settings
from updater import VERSION
app=QApplication(['portable GUI tests']);gui.icon=QIcon(str(gui.ROOT/'icon.svg'))
assert VERSION=='v2.0.2'
with patch.object(gui,'current',return_value=False):
    p=gui.Panel()
    p.timer.stop();p.show();app.processEvents()
    assert p.windowTitle()=='BubbleZip v2.0.2'
    from profile_catalog import add
    for key in ('chatgpt','claude','antigravity'):
        name='Длинный дополнительный профиль '+key+' 1234567890'
        named=add(key,name);p.profiles[named]=name;p.selector.addItem(name,named)
    for i,profile in enumerate(p.profiles):
        p.selector.setCurrentIndex(i);app.processEvents()
        if settings.profile_kind(profile)=='claude':
            assert p.clirow.isVisible() and p.desktopbtn.isVisible()
            assert p.pathlabel.text()=='Путь к Claude Desktop'
            assert p.clilabel.text()=='Путь к CLI Claude Code'
            assert 'claude code' in p.hint.text()
        else:assert not p.desktopbtn.isVisible()
        for width,height in [(360,260),(390,640),(480,640),(540,720),(580,720),(600,724),(1024,600),(1920,1080),(480,640)]:
            p.resize(width,height);app.processEvents();app.processEvents()
            content=p.content
            assert content.width()<=p.scroll.viewport().width(),(profile,width,'content',content.width(),p.scroll.viewport().width(),content.minimumSizeHint().width(),p.compact,p.path_compact)
            assert p.scroll.horizontalScrollBar().maximum()==0
            widgets=[]
            for w in content.findChildren(gui.QWidget):
                if not isinstance(w,(QLabel,QPushButton,QLineEdit,QComboBox,QCheckBox)) or not w.isVisibleTo(content):continue
                if isinstance(w,QLineEdit) and isinstance(w.parentWidget(),QComboBox):continue
                if isinstance(w,QLabel) and not w.text():continue
                r=w.geometry(); r.moveTopLeft(w.mapTo(content,QPoint(0,0)))
                assert content.rect().contains(r),(profile,width,w,r)
                if isinstance(w,(QPushButton,QLineEdit,QComboBox)):assert r.height()>=w.minimumSizeHint().height(),(profile,width,w,r)
                if isinstance(w,(QPushButton,QCheckBox)):assert r.width()>=w.minimumSizeHint().width(),(profile,width,w,r)
                if isinstance(w,QLabel) and w.wordWrap():assert r.height()>=w.heightForWidth(r.width()),(profile,width,w.text(),r)
                for previous,rect in widgets:
                    assert not r.intersects(rect),(profile,width,w,previous,r,rect)
                widgets.append((w,r))
            scroll=p.scroll.verticalScrollBar();scroll.setValue(scroll.maximum());app.processEvents()
            if p.hint.isVisible():
                r=p.hint.geometry();r.moveTopLeft(p.hint.mapTo(p.scroll.viewport(),QPoint(0,0)))
                assert p.scroll.viewport().rect().intersects(r)
            scroll.setValue(0)
    # Legacy CLI key migration and new distinct GUI path.
    p.selector.setCurrentIndex(tuple(gui.CLIENTS).index('claude'));app.processEvents()
    cli=str(Path(home.name)/'claude.exe');desktop=str(Path(home.name)/'ClaudeDesktop.exe')
    p.populate(dict(settings.DEFAULT,client=cli),'mock-proxy')
    assert p.agentcli.text()==cli and not p.client.text() and p.config()['client']==cli
    p.client.setText(desktop);assert p.config()['desktop_client']==desktop and p.config()['client']==cli
    p.resize(600,724);app.processEvents()
    assert p.client.mapTo(p.content,QPoint(0,0)).x()==p.agentcli.mapTo(p.content,QPoint(0,0)).x()
    for profile in ('ChatGPT','Antigravity','Claude Code'):
        p.selector.setCurrentText(profile);app.processEvents()
    assert p.client.text()==desktop and p.agentcli.text()==cli
    # GUI button only dispatches guarded launch-desktop, CLI uses prior launch.
    with patch.object(p,'ready',return_value=True),patch.object(gui,'desktop_executable',return_value=desktop),patch.object(p,'start') as start:
        p.desktopbtn.click();start.assert_called_once_with('launch-desktop')
    with patch.object(p,'ready',return_value=True),patch.object(p,'start') as start:
        p.launchbtn.click();start.assert_called_once_with('launch')
    p.grab().save(str(Path.home()/'claude-layout.png'))
print('11 profiles x 9 sizes, legacy and separate paths, GUI/CLI launch dispatch: OK')
