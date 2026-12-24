import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BubbleZip/app'))
import shortcut,profile_catalog
class ShortcutIcons(unittest.TestCase):
    def test_asset_mapping(self):
        for p,base in [('t3','t3'),('herdr','herdr'),('herdrcli','herdr'),('claude','claude'),('claude-desktop','claude'),('chatgpt','chatgpt'),('antigravity','antigravity')]:
            icon=shortcut.shortcut_icon(p)
            self.assertEqual(icon.name,base+'.png');self.assertEqual(icon.read_bytes()[:8],b'\x89PNG\r\n\x1a\n')
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,HOME=td):
            named=profile_catalog.add('claude','Independent Claude')
            self.assertEqual(shortcut.shortcut_icon(named+'-desktop').name,'claude.png')
    def test_managed_shortcut_uses_expected_icon(self):
        with tempfile.TemporaryDirectory() as td,patch.object(shortcut,'HOME',Path(td)):
            shortcut.add_shortcut('t3','T3 Code Bubble',shortcut.ROOT/'t3_host.py')
            f=Path(td)/'.local/share/applications/bubblezip-t3.desktop'
            self.assertIn('Icon='+str(shortcut.ROOT/'icons/t3.png'),f.read_text())
            self.assertIn('X-BubbleZip-Managed=true',f.read_text())
            f.write_text('USER LINK')
            shortcut.add_shortcut('t3','T3 Code Bubble',shortcut.ROOT/'t3_host.py')
            self.assertEqual(f.read_text(),'USER LINK')
if __name__=='__main__':unittest.main()
