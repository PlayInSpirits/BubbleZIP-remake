"""Portable Windows setup, clipboard and diagnostics checks without real installation."""
import os,sys,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ.update(QT_QPA_PLATFORM='offscreen', LOCALAPPDATA=tmp.name, PROGRAMDATA=tmp.name)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import diagnostics as log, updater, settings
from PyQt6.QtWidgets import QApplication,QPushButton
from PyQt6.QtCore import QTimer
app=QApplication([])
rows=b'"ChatGPT.exe","418","Console","1","12 K"\n"other.exe","7","Console","1","9 K"\n"T3Code.exe","51","Console","1","9 K"'
import codecs
codecs.register(lambda name: codecs.lookup('utf-8') if name=='mbcs' else None)
with patch.object(updater,'WIN',True),patch.object(settings,'profile_ports',return_value={}),patch.object(subprocess,'check_output') as listing:
    listing.return_value=rows
    assert updater.blockers()==['ChatGPT.exe (PID 418)','T3Code.exe (PID 51)']
    listing.return_value=b''
    assert 'tasklist' in updater.blockers()[0] and updater.busy()
    listing.side_effect=subprocess.TimeoutExpired('tasklist',15)
    assert 'получить список' in updater.blockers()[0]
j=log.Journal('panel','1.9')
j.add('Ошибка '+('текст '*1500))
j.add('socks5://foo:secret@localhost:1080 https://test/secret vless://secret@server:443')
j.add('127.0.0.1:8080:user:secret')
j.add('token=secret')
j.add(r'C:\Users\Пользователь\Example')
j.add('ChatGPT.exe (PID 418)')
def copy():
    dialog=app.activeModalWidget()
    dialog.findChildren(QPushButton)[0].click()
    dialog.accept()
QTimer.singleShot(50,copy)
j.show(failed=True)
text=app.clipboard().text()
assert text.endswith(j.path.read_text().rstrip()) and 'secret' not in text and 'Пользователь' not in text
assert text.endswith('ChatGPT.exe (PID 418)') and len(text)>8000
with patch.object(log,'__file__',str(Path(tmp.name)/'diagnostics.py')),patch.object(log.Journal,'show') as show:
    Path(tmp.name,'setup.py').write_text("print('Ошибка теста: ChatGPT.exe (PID 418)')\nraise SystemExit(1)")
    assert log.setup(['existing'])==1 and show.called
    setupfile=next(j.path.parent.glob('setup-*.log'))
    assert 'Ошибка теста: ChatGPT.exe (PID 418)' in setupfile.read_text()
    show.reset_mock()
    assert log.setup(['error-2','--quiet'])==1 and not show.called
    Path(tmp.name,'setup.py').write_text("print('OK')")
    assert log.setup(['existing'])==0 and not show.called
print('OK: process list, empty, timeout, redaction, full clipboard, error, quiet and success')
import gui
from PyQt6.QtGui import QIcon
from unittest.mock import Mock
gui.icon=QIcon()
os.environ['ProgramFiles']=tmp.name+'/Программы'
with patch.object(gui,'current',return_value=False),patch.object(gui,'sys',Mock(platform='win32',argv=['test'])):
    p=gui.Panel()
    p.timer.stop()
    p.message('Ошибка профиля vless://token@example.com:443')
    prev=log.Journal('setup','1.91')
    prev.add('T3Code.exe PID 175')
    service=log.roots()[1]
    service.mkdir(parents=True)
    (service/'service.log').write_text('Broker offline')
    QTimer.singleShot(50,copy)
    next(b for b in p.findChildren(QPushButton) if b.text()=='Журнал').click()
    text=app.clipboard().text()
    assert all(i in text for i in ('Ошибка профиля','T3Code.exe PID 175','Broker offline')) and 'token' not in text
    print('panel + setup + service clipboard OK')
