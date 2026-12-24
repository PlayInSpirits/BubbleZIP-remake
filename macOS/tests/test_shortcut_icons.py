"""Portable .app bundle checks: use extracted compiled macOS payload on Linux or Mac."""
import tempfile,sys,os,plistlib,struct
from pathlib import Path
home=tempfile.TemporaryDirectory();os.environ['HOME']=home.name
from shortcut import sync
from settings import ROOT,HOME
from profile_catalog import add
for profile,kind in [('t3','t3'),('herdr','herdr'),('herdrcli','herdr'),('chatgpt','chatgpt'),('claude','claude'),('antigravity','antigravity'),(add('chatgpt','Extra Codex'),'chatgpt')]:
    sync(profile,'DE')
    apps=HOME/'Applications/BubbleZip'
    expected='local.bubblezip.'+profile
    matches=[p for p in apps.glob('*.app') if plistlib.loads((p/'Contents/Info.plist').read_bytes())['CFBundleIdentifier']==expected]
    assert len(matches)==1
    p=matches[0];info=plistlib.loads((p/'Contents/Info.plist').read_bytes())
    assert info['CFBundleIconFile']=='app.icns'
    actual=(p/'Contents/Resources/app.icns').read_bytes();assert actual==(ROOT/'icons'/f'{kind}.icns').read_bytes()
    assert actual[:4]==b'icns' and struct.unpack('>I',actual[4:8])[0]==len(actual)
sync('claude','DE',desktop=True)
assert (apps/'Claude Desktop Bubble (DE).app/Contents/Resources/app.icns').read_bytes()==(ROOT/'icons/claude.icns').read_bytes()
print('macOS shortcut ICNS mapping: 8 local bundle cases passed (not native LaunchServices).')
