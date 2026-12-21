import os,tempfile,sys
os.environ['PROGRAMDATA']=tempfile.mkdtemp()
import gui,service,bubble,settings
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt,QProcess
a=gui.QApplication([])
gui.icon=gui.QIcon(str(gui.ROOT/'icon.svg'))
panel=gui.Panel()
panel.show()
panel.selector.setCurrentIndex(2)
panel.proxy.setText('http://127.0.0.1:38079')
QTest.mouseClick(panel.savebtn,Qt.MouseButton.LeftButton)
assert (panel.state/'settings.json').exists(),panel.note.text()
try:
 service.tick()
 for n in range(130):
  QTest.qWait(100)
  if panel.job.state()==QProcess.ProcessState.NotRunning:break
 print(panel.note.text().encode('unicode_escape'))
 assert bubble.current('chatgpt')
 panel.close()
 a.processEvents()
 assert bubble.current('chatgpt')
 print('Saved, closed, service worker alive')
finally:service.shutdown('chatgpt')
