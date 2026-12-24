"""Windows setup and panel diagnostics. Never record CLI arguments or profile data."""
import csv
import ctypes
import json
import datetime
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import traceback

def redact(text):
    text = re.sub(r'(?i)\b[a-z][a-z0-9+.-]*://\S+', '[адрес скрыт]', str(text))
    text = re.sub(r'(?i)(?<!\w)(?!\d{2}:\d{2}:\d{2}(?=\s|$))(?:\S+@)?(?:[\w.-]+|\[[0-9a-f:]+\]):\d{1,5}:\S+', '[прокси скрыт]', text)
    text = re.sub(r'(?i)\b(?:bearer\s+|(?:password|passwd|пароль|secret|authorization|proxy|token|access_token|api[_-]?key)["\x27]?\s*[:=]\s*).*', '[данные скрыты]', text)
    text = re.sub(r'(?i)\bsk-[a-z0-9_-]{10,}', '[ключ скрыт]', text)
    return re.sub(r'(?i)[a-z]:\\users\\[^\\\r\n]+', '%USERPROFILE%', text)

def process_list():
    # Only image names and PIDs. Never request command lines or user names.
    exe = Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
    output = subprocess.check_output(
        [str(exe), '/NH', '/FO', 'CSV'], timeout=4, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    rows = csv.reader(output.decode('oem', errors='replace').splitlines())
    processes = {int(row[1]):row[0] for row in rows if len(row) >= 2 and row[1].isdigit()}
    if not processes:
        raise ValueError('Windows вернула пустой список процессов')
    return processes

def snapshot():
    from PyQt6.QtCore import QLockFile
    from settings import DATA, profile_ports
    from profile_catalog import safe_path
    lines = ['--- Состояние Windows на момент проверки ---']
    processes = None
    try:
        processes = process_list()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        lines.append('Не удалось получить список процессов: '+str(exc))
    names = {'claude','claude-code','claude-desktop','chatgpt','codex','antigravity','agy',
             'herdr','herdr-app','herdr-core','t3','t3code','t3 code','xray','sbiesvc'}
    locks = []
    try:
        profiles = [*profile_ports(), 't3']
    except (OSError,ValueError) as exc:
        lines.append('Ошибка чтения каталога профилей: '+str(exc))
        from settings import PROFILES
        profiles = [*PROFILES, 't3']
    for name in profiles:
        try:
            folder = safe_path(DATA/name)
            path = safe_path(folder/'client.lock')
            if path.exists():
                ok, pid, _, app = QLockFile(str(path)).getLockInfo()
                if not ok:
                    locks.append(f'{name}: файл блокировки есть, данные владельца недоступны')
                else:
                    status = 'статус процесса неизвестен'
                    if processes is not None:
                        status = processes.get(pid, 'такого PID уже нет, возможна старая блокировка')
                    locks.append(f'{name}: в файле блокировки {Path(app).name}, PID {pid}. Сейчас в Windows: {status}')
            config = safe_path(folder/'settings.json')
            if config.is_file():
                cfg = json.loads(config.read_text(encoding='utf-8'))
                if isinstance(cfg,dict):
                    for key in ('client','desktop_client','agent_cli'):
                        if isinstance(cfg.get(key),str):
                            names.add(Path(cfg[key]).stem.casefold())
        except (ValueError,OSError) as exc:
            locks.append(f'{name}: ошибка доступа к профилю: {exc}')
    if processes is not None:
        groups = {}
        for pid, image in processes.items():
            if Path(image).stem.casefold() in names:
                groups.setdefault(image.casefold(), []).append(pid)
        lines.append('Процессы приложений и агентов. Совпадение имени само по себе не блокирует сохранение.')
        for image, ids in sorted(groups.items()):
            lines.append(f'{image} — {len(ids)} шт., PID '+', '.join(map(str,sorted(ids))))
        if not groups:
            lines.append('Подходящих процессов нет.')
    lines.extend(locks or ['Файлы блокировки сеансов BubbleZip не обнаружены.'])
    return '\n'.join(lines)

def record_snapshot(add):
    try:
        add(snapshot())
    except Exception as exc:
        add(f'Ошибка диагностики Windows: {type(exc).__name__}: {exc}')

class Journal:
    def __init__(self, kind, version):
        self.lines = []
        self.path = None
        try:
            root = Path(os.environ['LOCALAPPDATA'])/'BubbleZip'/'Logs'
            root.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
            self.stream = tempfile.NamedTemporaryFile(dir=root, prefix=f'{kind}-{stamp}-', suffix='.log',
                                                     mode='w', encoding='utf-8', delete=False)
            self.path = Path(self.stream.name)
        except (OSError, KeyError):
            pass
        self.add(f'BubbleZip {version} | {kind} | {platform.system()} {platform.version()} | {platform.machine()}')

    def add(self, message):
        if not message:
            return
        line = datetime.datetime.now().isoformat(' ', timespec='seconds')+'  '+redact(message).rstrip()
        self.lines.append(line)
        if self.path:
            try:
                self.stream.write(line+'\n')
                self.stream.flush()
            except OSError:
                self.path = None

    def show(self, parent=None, failed=False):
        from PyQt6.QtWidgets import QApplication,QDialog,QLabel,QPlainTextEdit,QPushButton,QVBoxLayout
        from PyQt6.QtCore import Qt
        app = QApplication.instance() or QApplication(['BubbleZip'])
        dialog = QDialog(parent)
        dialog.setWindowTitle('Установка не завершена — журнал BubbleZip' if failed else 'Журнал BubbleZip')
        dialog.resize(700,460)
        layout = QVBoxLayout(dialog)
        label = QLabel('Файл: '+str(self.path) if self.path else 'Не удалось сохранить файл. Скопируйте журнал до закрытия.')
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(label)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        if os.name == 'nt':
            record_snapshot(self.add)
        view.setPlainText(collect(self))
        from PyQt6.QtGui import QTextCursor
        view.moveCursor(QTextCursor.MoveOperation.End)
        layout.addWidget(view)
        copy = QPushButton('Скопировать журнал')
        def copy_all():
            app.clipboard().setText(view.toPlainText())
            copy.setText('Журнал скопирован')
        copy.clicked.connect(copy_all)
        layout.addWidget(copy)
        close = QPushButton('Закрыть')
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

def setup(args):
    from updater import VERSION
    report = Journal('setup', VERSION)
    report.add('Права администратора: '+str(bool(ctypes.windll.shell32.IsUserAnAdmin())) if os.name=='nt' else 'Тестовый запуск')
    report.add('Распаковка BubbleZip завершена. Sandboxie Plus: '+args[0])
    result = 1
    try:
        if args[0].startswith('error'):
            report.add('Не удалось установить Sandboxie Plus. Проверьте драйвер и перезагрузите Windows.')
        else:
            report.add('Обновление' if '--update' in args else 'Установка')
            with subprocess.Popen([sys.executable,'-B','-u',Path(__file__).with_name('setup.py'),'--wizard',*args[1:]],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                                  env=dict(os.environ,PYTHONIOENCODING='utf-8')) as process:
                for raw in process.stdout:
                    try:
                        line = raw.decode('utf-8')
                    except UnicodeDecodeError:
                        line = raw.decode('oem',errors='replace')
                    report.add(line)
                result = process.wait()
    except Exception:
        report.add(traceback.format_exc())
    report.add(f'Код завершения: {result}')
    if result and '--update' not in args and '--quiet' not in args:
        try:
            report.show(failed=True)
        except Exception:
            report.add(traceback.format_exc())
            if os.name=='nt':
                ctypes.windll.user32.MessageBoxW(None, 'Ошибка установки. Журнал: '+str(report.path),'BubbleZip',16)
    return result



def roots():
    return (Path(os.environ.get('LOCALAPPDATA',Path.home()))/'BubbleZip'/'Logs',
            Path(os.environ.get('ProgramFiles',Path.home()))/'BubbleZip'/'Logs')

def event(source, detail, service=False):
    """Fixed component names only. Diagnostics must never block a launch."""
    if os.name != 'nt':
        return
    try:
        folder=roots()[int(service)]
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/(source+'.log')
        if path.is_symlink():
            return
        if path.exists() and path.stat().st_size>2_000_000:
            path.replace(path.with_suffix('.previous.log'))
        with path.open('a', encoding='utf-8') as f:
            f.write(datetime.datetime.now().isoformat(' ',timespec='seconds')+'  '+redact(detail)+'\n')
    except (OSError,ValueError,KeyError):
        pass

def collect(journal):
    sections=[]
    for root in roots():
        try:
            if root.is_symlink() or getattr(root,'is_junction',lambda:False)():
                continue
            files=sorted(root.glob('*.log'))
        except OSError:
            continue
        for path in files:
            try:
                if not re.fullmatch(r'(?:(?:setup|panel)-[0-9-]+[a-z0-9_]+|(?:actions|updates|agents|monitor|checks|broker|service)(?:\.previous)?)\.log', path.name):
                    continue
                if path.is_symlink() or not path.is_file() or path==journal.path:
                    continue
                sections.append('--- '+path.name+' ---\n'+redact(path.read_text(encoding='utf-8',errors='replace')))
            except OSError:
                sections.append('Не удалось прочитать '+path.name)
    return '\n'.join(sections+['--- Текущий запуск ---',*journal.lines])

if __name__=='__main__':
    sys.exit(setup(sys.argv[1:]))
