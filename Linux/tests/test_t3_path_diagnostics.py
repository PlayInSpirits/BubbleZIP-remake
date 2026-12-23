"""Offline diagnostic tests on actual methods, fake UI, real candidate validation. No target runs."""
import ast,contextlib,os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent/'BubbleZip/app'))
import t3_host as t3
m=ast.parse((base.parent/'BubbleZip/app/gui.py').read_text())
methods=[n for n in next(n for n in m.body if isinstance(n,ast.ClassDef) and n.name=='Panel').body if getattr(n,'name','') in ('t3_detected','save_t3_path')]
scope={'os':os};exec(compile(ast.Module(body=methods,type_ignores=[]),'gui.py','exec'),scope)
class Field:
 def setText(self,v):self.v=v
 def text(self):return self.v
class Panel:
 client=Field()
 def message(self,msg):self.msg=msg
 save_t3_path=scope['save_t3_path']
 t3_detected=scope['t3_detected']
with tempfile.TemporaryDirectory() as h:
 os.environ['HOME']=h;os.environ['PATH']=''
 state=t3.state_dir(); layout=Path(h)/'.local/opt/t3code/.runtime/squashfs-root'; layout.mkdir(parents=True)
 launch=layout/'t3code'; engine=layout/'.engine';asar=layout/'resources/app.asar';asar.parent.mkdir();asar.touch()
 panel=Panel()
 def save(p,expect):
  panel.client.setText(str(p));panel.save_t3_path();assert expect in panel.msg,panel.msg
 launch.write_text('#!/bin/sh\nexit 99'); launch.chmod(0o700);engine.write_bytes(b'\x7fELF'+b'\0'*15);engine.chmod(0o700)
 save(launch,'скрипт');assert not (state/'desktop-path').exists()
 assert panel.t3_detected()==''              # never discover hidden engine / shell wrappers
 launch.write_bytes(engine.read_bytes()); launch.chmod(0o600);save(launch,'права на выполнение')
 launch.chmod(0o700);asar.unlink();save(launch,'resources/app.asar')
 asar.touch();assert panel.t3_detected()==str(launch)
 save(launch,'сохранён для панели');assert (state/'desktop-path').read_text().strip()==str(launch)
 save(layout/'missing','существующему')
 with patch.object(t3,'atomic',side_effect=PermissionError):save(launch,'записать путь не удалось')
 (state/'desktop-path').write_text(str(layout/'missing'));assert panel.t3_detected()==''
 with patch.object(t3,'check_state',side_effect=ValueError('Ошибка проверки владельца')):save(launch,'Ошибка проверки владельца')
 print('8 diagnostic/detection cases passed; real validator; no binary or shell wrapper executed.')
