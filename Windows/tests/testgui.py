import os,tempfile
os.environ["PROGRAMDATA"]=tempfile.mkdtemp()
import gui,sys
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
a=gui.QApplication([])
gui.icon=gui.QIcon(str(gui.ROOT/'icon.svg'))
w=gui.Panel()
w.show()
from updater import VERSION
assert VERSION in w.windowTitle() and w.selector.count()==7
assert any(VERSION in label.text() for label in w.findChildren(gui.QLabel))
for i in range(7):
 w.selector.setCurrentIndex(i)
 assert not w.doh.currentText() and not w.client.text() and not w.proxy.text()
 w.proxy.setText('http://127.0.0.1:808'+str(i))
 w.selector.setFocus()
 a.processEvents()
 assert w.proxy.displayText()==w.proxy.text()
 w.doh.setCurrentText('https://dns'+str(i)+'.example/query')
 a.processEvents()
for i in range(7):
 w.selector.setCurrentIndex(i)
 assert str(i)+'.example' in w.doh.currentText()
 w.doh.lineEdit().clear()
 assert w.config()['doh']==''
import json
from settings import write,profile_paths,DEFAULT
from subscriptions import load_menu,save_menu
from connection import servers
from installation import executable
from pathlib import Path
base=Path(os.environ['PROGRAMDATA'])/'Мои приложения с пробелами'
base.mkdir()
subscription='https://vpn.example.test/only-test'
items=servers(('socks5://127.0.0.1:3010#Германия\n'
               'http://127.0.0.1:3011#Германия\n'
               'vless://11111111-2222-4333-8444-555555555555@localhost:443#Сингапур 🇸🇬').encode())
assert len(items)==3 and 'Сингапур' in items[2][0] and items[2][1].isascii()
for i,profile in enumerate(gui.CLIENTS):
    state=profile_paths(profile)[0]
    app=base/(profile+'.exe')
    app.touch()
    cfg=dict(DEFAULT,client=str(app))
    if profile in ('antigravity','chatgpt'):
        cfg['agent_cli']=str(base/'необычная папка'/'агент.exe')
    write(state/'settings.json',json.dumps(cfg))
    line=items[i%3][1]
    write(state/'proxy',line)
    save_menu(state,(subscription,items,line))
    assert executable(profile)==app and load_menu(state,line)[2]==line
w.hide()
w=gui.Panel()
w.show()
for i,profile in enumerate(gui.CLIENTS):
    w.selector.setCurrentIndex(i)
    a.processEvents()
    assert w.picker.combo.count()==3 and w.picker.combo.currentIndex()==i%3
    assert w.picker.line()==items[i%3][1] and w.proxy.text()==subscription and not w.dirty()
    assert 'Мои приложения' in (w.agentcli.text() if profile=='claude' else w.client.text())
    if profile=='claude':assert not w.client.text()
    if profile in ('antigravity','chatgpt'):assert 'необычная папка' in w.agentcli.text()
    w.picker.combo.setCurrentIndex((i+1)%3)
    assert w.dirty()
for i,profile in enumerate(gui.CLIENTS):
    w.selector.setCurrentIndex(i)
    assert w.picker.line()==items[(i+1)%3][1]
print('Windows Qt, Cyrillic paths, seven separate subscription choices OK')
