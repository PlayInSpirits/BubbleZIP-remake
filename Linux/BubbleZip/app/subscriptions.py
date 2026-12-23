"""The panel keeps each subscription separate from the active tunnel credentials."""
import json
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QCompleter, QHBoxLayout, QLabel, QWidget

from settings import menu_path, write


def load_menu(state, active):
    if not active:
        return None
    try:
        path = menu_path(state)
        if path.stat().st_size > 32*1024*1024:
            return None
        url, items, selected = json.loads(path.read_bytes())
        if (selected != active or not isinstance(url, str) or not url.startswith('https://')
                or not isinstance(items, list) or not items or len(url)>32767
                or not all(isinstance(pair, list) and len(pair)==2 and
                           all(isinstance(s, str) and s.isprintable() for s in pair)
                           for pair in items)
                or not any(line == active for _, line in items)):
            return None
        return url, items, active
    except (OSError, ValueError, TypeError):
        return None


def save_menu(state, menu):
    path = menu_path(state)
    if menu:
        write(path, json.dumps(menu, separators=(',', ':')))
    else:
        path.unlink(missing_ok=True)


class ServerPicker(QWidget):
    changed = pyqtSignal()

    def __init__(self, address, fetch):
        super().__init__()
        self.address, self.fetch = address, fetch
        self.source = ''
        self.items = []
        self.labels = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.count = QLabel()
        self.count.setObjectName('muted')
        row.addWidget(self.count)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMaxVisibleItems(12)
        self.combo.setAccessibleName('Сервер VPN')
        self.combo.setToolTip('Откройте список или найдите сервер по части названия.')
        self.combo.lineEdit().setPlaceholderText('Выберите сервер или введите название')
        self.combo.lineEdit().setClearButtonEnabled(True)
        self.combo.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.combo.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.combo.editTextChanged.connect(lambda _: self.changed.emit())
        row.addWidget(self.combo, 1)
        self.address.textChanged.connect(self.address_changed)
        self.restore('', None)

    def address_changed(self, text):
        if self.items and text.strip() != self.source:
            self.fill('', [], '')
        self.changed.emit()

    def line(self):
        if self.items:
            return self.labels.get(self.combo.currentText(), '')
        return self.address.text().strip()

    def snapshot(self):
        if self.items:
            return self.source, self.items, self.line()
        return None

    def restore(self, line, menu):
        source, items, selected = menu or ('', [], '')
        self.address.setText(source or line)
        self.address.setCursorPosition(0)
        self.fill(source, items, selected)

    def fill(self, source, items, selected):
        # Match the saved URI, never a row number or a non-unique server label.
        self.source, self.items = source, items
        self.labels = dict(items)
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(list(self.labels))
        index = next((i for i, (_, uri) in enumerate(items) if uri == selected), -1)
        if selected and index<0:
            route=selected.partition('#')[0]
            matches=[i for i, (_, uri) in enumerate(items) if uri.partition('#')[0]==route]
            if len(matches)==1:
                index=matches[0]
        self.combo.setCurrentIndex(index)
        self.combo.lineEdit().setCursorPosition(0)
        self.combo.blockSignals(False)
        self.count.setText('Серверы · '+str(len(items)))
        self.fetch.setText('Обновить' if items else 'Серверы')
        self.setVisible(bool(items))
        self.changed.emit()

    def received(self, data, failed):
        try:
            items = json.loads(data) if data and not failed else []
        except (ValueError, UnicodeError):
            items = []
        if not items:
            return 'Список не загружен. Проверьте HTTPS-ссылку и формат подписки (текст или Base64).'
        selected = self.line() if self.items else ''
        self.fill(self.address.text().strip(), items, selected)
        if selected and not self.line():
            return 'Выбранного сервера больше нет в списке. Выберите другой и сохраните настройки.'
        if not self.line():
            self.combo.setFocus()
            return 'Выберите сервер и нажмите «Сохранить и применить».'
        return 'Список обновлён. Выбран тот же сервер. Сохраните изменения.'
