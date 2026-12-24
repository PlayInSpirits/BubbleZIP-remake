"""Offline progress tests: no network or installation performed."""
import contextlib,hashlib,io,json,sys,tempfile,unittest,zipfile,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BubbleZip/app'))
import updater as u
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(u,'CACHE',Path(self.tmp.name)));self.data=b'0123456789'*120000
        name=f'BubbleZIP-remake-v9.9-{u.PLATFORM}.zip'
        self.release={'tag_name':'v9.9','assets':[{'name':name,'browser_download_url':f'https://github.com/{u.REPO}/releases/download/v9.9/{name}','digest':'sha256:'+hashlib.sha256(self.data).hexdigest(),'size':len(self.data)}]}
    def test_download_progress_and_integrity(self):
        states=[];original=u.report
        def report(*a,**kw):original(*a,**kw);states.append(u.read_status())
        with patch.object(u,'fetch',return_value=io.BytesIO(self.data)),patch.object(u,'report',side_effect=report):path,expected=u.download(self.release)
        progress=[x for x in states if x['phase']=='downloading']
        self.assertEqual(progress[0]['done'],0);self.assertEqual(progress[-1]['done'],len(self.data));self.assertEqual(progress[-1]['total'],len(self.data));self.assertEqual(states[-1]['phase'],'verifying');self.assertEqual(u.digest(path),expected);self.assertFalse(list(u.CACHE.glob('*.part')))
    def test_invalid_digest(self):
        self.release['assets'][0]['digest']='sha256:'+'0'*64
        with patch.object(u,'fetch',return_value=io.BytesIO(self.data)),self.assertRaises(ValueError):u.download(self.release)
        self.assertFalse(list(u.CACHE.glob('*.zip')));self.assertFalse(list(u.CACHE.glob('*.part')))
    def test_no_new_version(self):
        with patch.object(u,'fetch') as fetch:self.assertIsNone(u.download({'tag_name':u.VERSION}));fetch.assert_not_called()
    def test_install_status(self):
        p=u.CACHE/'release.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr(u.FILE,b'installer-not-run')
        seen=[];actual=u.report
        def record(*a,**k):actual(*a,**k);seen.append(u.read_status()['phase'])
        def install(exe):self.assertEqual(u.read_status()['phase'],'installing');self.assertEqual(exe.read_bytes(),b'installer-not-run');return 0
        with patch.object(u,'report',side_effect=record),patch.object(u,'busy',return_value=False),patch.object(u,'panel_closed',return_value=True),patch.object(u,'lease',return_value=contextlib.nullcontext()),patch.object(u,'show_install_window') as window,patch.object(u.time,'sleep'),patch.object(u,'install',side_effect=install):
            self.assertEqual(u.apply(p,u.digest(p)),0);window.assert_called_once()
        self.assertIn('waiting',seen);self.assertIn('installing',seen);self.assertFalse(p.exists())
    def test_worker_outcome(self):
        for code,phase in ((0,'success'),(1,'error')):
            with patch.object(u,'lease',return_value=contextlib.nullcontext()),patch.object(u,'fetch',return_value=io.BytesIO(json.dumps(self.release).encode())),patch.object(u,'download',return_value=(Path('x'),'h')),patch.object(u,'apply',return_value=code),patch.object(u.subprocess,'Popen'):u.worker(Path('/tmp'))
            self.assertEqual(u.read_status()['phase'],phase)
    def test_visual_states(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        try:from PyQt6.QtWidgets import QApplication,QWidget,QVBoxLayout
        except ImportError:self.skipTest('PyQt6 unavailable')
        app=QApplication.instance() or QApplication([]);p=QWidget();layout=QVBoxLayout(p);w,lab,bar=u.progress_widgets(p);layout.addWidget(w);p.resize(360,120);p.show()
        u.paint(w,lab,bar,{'phase':'downloading','text':'Загрузка: 4 / 8 МБ','done':4,'total':8});app.processEvents();self.assertEqual(bar.value(),50);self.assertTrue(bar.isVisible());self.assertLessEqual(w.width(),p.width())
        u.paint(w,lab,bar,{'phase':'installing','text':'Установка…','done':0,'total':0});self.assertEqual(bar.maximum(),0)
        u.paint(w,lab,bar,{'phase':'success','text':'Успешно','done':0,'total':0});self.assertFalse(bar.isVisible());p.hide()
if __name__=='__main__':unittest.main()
