import os,tempfile
os.environ["PROGRAMDATA"]=tempfile.mkdtemp()
import gui,sys
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
a=gui.QApplication([])
gui.icon=gui.QIcon(str(gui.ROOT/'icon.svg'))
w=gui.Panel()
w.show()
for i in range(3):
 w.selector.setCurrentIndex(i)
 assert not w.doh.currentText() and not w.client.text() and not w.proxy.text()
 w.proxy.setText('http://127.0.0.1:808'+str(i))
 w.doh.setCurrentText('https://dns'+str(i)+'.example/query')
 a.processEvents()
for i in range(3):
 w.selector.setCurrentIndex(i)
 assert str(i)+'.example' in w.doh.currentText()
 w.doh.lineEdit().clear()
 assert w.config()['doh']==''
print('Windows Qt OK')
