"""Actual Qt offscreen footer and independent progress window, no install/network."""
import os,tempfile,sys
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
if os.name=='nt':
    print('Run portable offscreen process test on a Linux build host.');sys.exit(0)
from PyQt6.QtWidgets import QApplication,QWidget,QVBoxLayout,QScrollArea,QLabel,QProgressBar
import updater as u
app=QApplication([])
panel=QWidget();layout=QVBoxLayout(panel);scroll=QScrollArea()
scroll.setWidget(QLabel('scroll contents'));layout.addWidget(scroll)
row={'phase':'downloading','message':'Загрузка обновления; скачивание файла из GitHub','done':37,'total':100}
with patch.object(u,'read_status',lambda:row),patch.object(u,'updating',lambda:False),patch.object(u,'start_check',lambda:None):
    u.start(panel,app)
    panel.resize(320,400);panel.show();app.processEvents()
    footer=panel.findChild(QWidget,'updateFooter');bar=footer.findChild(QProgressBar)
    assert footer.isVisible() and bar.value()==37 and layout.indexOf(footer)>layout.indexOf(scroll)
    assert footer.geometry().right()<=panel.width() and footer.geometry().bottom()<=panel.height()
    print('Qt fixed footer at 320px, visible, 37%')
with tempfile.TemporaryDirectory() as d:
    os.environ['HOME']=d
    u.BASE=Path(d)/'.local/share/bubblezip'
    u.CACHE=Path(d)/'.cache/BubbleZip/updates'
    with u.lease(True,'download'):
        u.publish('installing','Установка обновления.')
        proc=u.start_progress()
        assert proc.poll() is None
        u.publish('success','Обновление установлено.')
        assert proc.wait(12)==0
    print('Qt independent progress process ready, terminal state auto-closes')
