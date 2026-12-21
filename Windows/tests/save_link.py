"""Use only in a disposable Wine prefix or a dedicated Windows test account."""
import os,tempfile
os.environ['PROGRAMDATA']=tempfile.mkdtemp()
import gui,service,shortcut
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt,QProcess
a=gui.QApplication([])
gui.icon=gui.QIcon()
panel=gui.Panel()
panel.show()
panel.selector.setCurrentIndex(2)
panel.client.setText(str(gui.ROOT/'runtime/python.exe'))
panel.proxy.setText('http://127.0.0.1:38079')
folder=shortcut.programs()
sg=folder/'ChatGPT Bubble (SG).lnk'
de=folder/'ChatGPT Bubble (DE).lnk'
assert not sg.exists() and not de.exists()
try:
 for cc in ['SG','SG','DE','DE']:
  panel.country.setText(cc)
  QTest.mouseClick(panel.savebtn,Qt.MouseButton.LeftButton)
  service.tick()
  for n in range(150):
   QTest.qWait(100)
   if panel.job.state()==QProcess.ProcessState.NotRunning:break
  assert panel.job.exitCode()==0, panel.note.text().encode('unicode_escape')
  link=sg if cc=='SG' else de
  assert link.exists() and (not de.exists() if cc=='SG' else not sg.exists())
  assert 'launch chatgpt --shortcut' in shortcut.inspect(link)[0]
  if cc=='SG' and not hasattr(panel,'deleted'):
   sg.unlink()
   panel.deleted=True
 print('Qt save, recreate, rename, update OK')
finally:
 service.shutdown('chatgpt')
 for link in (sg,de):
  if link.exists() and shortcut.inspect(link)[1]=='BubbleZip / chatgpt':link.unlink()
