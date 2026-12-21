"""Offline localization for known releases. Never overwrite an unknown client."""
from hashlib import sha256
from pathlib import Path
import json, os, shutil, struct, tempfile, zipfile
from installation import executable
from settings import ROOT, HOME

ORIGINAL='d2bc25eab00f2ff6f14395e45f13347eef605af5a63f28db7edbfd2ab42a7571'
RUSSIAN='b128d2ecabfd5335db15638552948ab2546c095c203f625559ce2d97fea878be'
PACK=ROOT/'ru-2.36.0.zip'

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def resources():
    return executable('antigravity').parent/'resources'

def installed():
    try:
        root=resources()
        return (root/'web_bundle_ru/index.html').is_file() and b'web_bundle_ru' in (root/'app.asar').read_bytes()
    except OSError:
        return False

def icon():
    try:
        with (resources()/'app.asar').open('rb') as f:
            _,header,_,length=struct.unpack('<4I',f.read(16))
            if length>16000000:return None
            entry=json.loads(f.read(length))['files']['icon.png']
            if not 0<entry['size']<4000000:return None
            f.seek(8+header+int(entry['offset']))
            data=f.read(entry['size'])
        if not data.startswith(b'\x89PNG\r\n\x1a\n'):return None
        folder=HOME/'.local/share/icons'
        folder.mkdir(parents=True,exist_ok=True)
        dst=folder/('bubblezip-ag-'+sha256(data).hexdigest()[:12]+'.png')
        if not dst.is_file() or dst.read_bytes()!=data:
            with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
                out.write(data)
            os.replace(out.name,dst)
        return dst
    except (OSError,ValueError,TypeError,KeyError,struct.error):
        return None

def apply(enable):
    try:
        root=resources()
    except OSError:
        return 'Клиент не найден. Перевод не применён.' if enable else ''
    target=root/'app.asar'
    bundle=root/'web_bundle_ru'
    backup=root/'.antigravity_ru_backup/app.asar'
    current=digest(target)
    if current not in (ORIGINAL,RUSSIAN):
        return 'Для этой сборки нет проверенного перевода. Клиент не изменён.' if enable or installed() else ''
    if current==ORIGINAL and not enable:return ''
    if target.is_symlink() or bundle.is_symlink() or backup.parent.is_symlink() or backup.is_symlink():
        raise ValueError('Неожиданная ссылка в папке приложения')
    if current==RUSSIAN and enable and installed():
        script=bundle/'i18n-ru.js'
        if not script.is_file() or script.is_symlink():
            raise ValueError('Не найден файл перевода команд.')
        data=script.read_bytes()
        if sha256(data).hexdigest()=='9e288c3e9495be1eb64e94a986fb073961f3cb0b547aafa212a32a17d12a590d':
            return 'Русский интерфейс уже включён.'
        if sha256(data).hexdigest()!='4df259eba9c6b5ba9482887f74a8ea9e97238fd433ce82b400eec113e8744f7d':
            raise ValueError('Обнаружен другой перевод. Файл оставлен без изменений.')
        patched=data.replace(b"['file','directory'].includes(el.getAttribute?.('data-scope-kind'))",b"['file','directory','slashCommand'].includes(el.getAttribute?.('data-scope-kind'))",1)
        if sha256(patched).hexdigest()!='9e288c3e9495be1eb64e94a986fb073961f3cb0b547aafa212a32a17d12a590d':
            raise ValueError('Ошибка проверки перевода команд.')
        with tempfile.TemporaryDirectory(dir=bundle) as folder:
            temp=Path(folder)/script.name
            temp.write_bytes(patched)
            shutil.copymode(script,temp)
            if script.read_bytes()!=data:raise ValueError('Файл перевода изменился.')
            os.replace(temp,script)
        return 'Имена команд исправлены. Откройте новое окно.'
    if any(p.name.isdigit() and (p/'exe').is_symlink() and os.path.realpath(p/'exe')==str(root.parent/'antigravity') for p in Path('/proc').iterdir()):
        return 'Закройте Antigravity и повторите сохранение.'
    if backup.exists() and digest(backup)!=ORIGINAL:
        raise ValueError('Другая резервная копия')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage=Path(tmp)
        if not enable:
            if not backup.is_file() or digest(backup)!=ORIGINAL:
                raise ValueError('Нет исходной копии')
            shutil.copyfile(backup,stage/'app.asar')
            os.replace(stage/'app.asar',target)
            return 'Восстановлен исходный интерфейс.'
        if digest(PACK)!='ec6d28fabc4bbe29ae626fb274d8a8cec21ee1bb0be759d693f058f12b094922':raise ValueError('Неизвестный пакет')
        with zipfile.ZipFile(PACK) as pack:
            pack.extractall(stage)
        if digest(stage/'app.asar')!=RUSSIAN:raise ValueError('Неизвестный перевод')
        if not backup.exists():
            if current!=ORIGINAL:raise ValueError('Нет оригинала')
            backup.parent.mkdir(exist_ok=True)
            shutil.copyfile(target,stage/'original')
            if digest(stage/'original')!=ORIGINAL:raise ValueError('Копирование')
            os.replace(stage/'original',backup)
        if bundle.exists():
            if not (bundle/'.bubblezip').is_file():
                previous={f.relative_to(bundle):digest(f) for f in bundle.rglob('*') if f.is_file()}
                expected={f.relative_to(stage/'web_bundle_ru'):digest(f) for f in (stage/'web_bundle_ru').rglob('*') if f.is_file()}
                if previous!=expected:return 'Найден сторонний перевод. Файлы оставлены без изменений.'
            os.replace(bundle,stage/'previous')
        try:
            (stage/'web_bundle_ru/.bubblezip').touch()
            os.replace(stage/'web_bundle_ru',bundle)
            os.replace(stage/'app.asar',target)
        except BaseException:
            if bundle.exists():os.replace(bundle,stage/'failed')
            if (stage/'previous').exists():os.replace(stage/'previous',bundle)
            raise
    return 'Русский интерфейс установлен.'
