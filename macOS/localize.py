"""Translate a separate application bundle, keeping the installed client intact."""
import hashlib,plistlib,struct,subprocess,tempfile,zipfile,os
from installation import executable
from settings import ROOT,DATA,Path
copy=DATA/'antigravity/Localized/Antigravity.app'
def localized():
    return copy/'Contents/MacOS'/executable('antigravity').name
def installed():
    try:return (copy.parent/'enabled').is_file() and localized().is_file()
    except OSError:return False

def apply(enable):
    marker=copy.parent/'enabled'
    if not enable:
        marker.unlink(missing_ok=True)
        return ''
    source=executable('antigravity').parents[2]
    info=plistlib.loads((source/'Contents/Info.plist').read_bytes())
    if source.name!='Antigravity.app' or info.get('CFBundleShortVersionString')!='2.36.0':
        raise ValueError('Перевод доступен только для Antigravity 2.36.0.')
    if installed():return 'Перевод включён.'
    copy.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=copy.parent) as tmp:
        app=Path(tmp)/'Antigravity.app'
        subprocess.run(['/usr/bin/ditto',source,app],check=True)
        res=app/'Contents/Resources'
        pack=ROOT/'ru-2.36.0.zip'
        if hashlib.sha256(pack.read_bytes()).hexdigest()!='ec6d28fabc4bbe29ae626fb274d8a8cec21ee1bb0be759d693f058f12b094922':raise ValueError('Ошибка проверки перевода.')
        with zipfile.ZipFile(pack) as z:z.extractall(res)
        integrity=info.get('ElectronAsarIntegrity',{}).get('Resources/app.asar')
        if integrity:
            with (res/'app.asar').open('rb') as f:
                length=struct.unpack('<4I',f.read(16))[-1]
                integrity['hash']=hashlib.sha256(f.read(length)).hexdigest()
            (app/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
        subprocess.run(['/usr/bin/codesign','--force','--sign','-','--preserve-metadata=entitlements',app],check=True)
        subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',app],check=True)
        if copy.exists():os.replace(copy,Path(tmp)/'previous.app')
        os.replace(app,copy)
        marker.touch()
    return 'Перевод включён для отдельной копии.'
