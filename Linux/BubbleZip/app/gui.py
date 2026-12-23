import os, sys, json, subprocess, shutil
from zoneinfo import available_timezones
from PyQt6.QtWidgets import (QApplication,QInputDialog,QWidget,QLabel,QLineEdit,QComboBox,QVBoxLayout,
    QHBoxLayout,QPushButton,QCheckBox,QFileDialog,QSystemTrayIcon,QMenu,QFrame,QMessageBox)
from PyQt6.QtCore import QTimer,QProcess,QLockFile,Qt
from PyQt6.QtNetwork import QLocalServer,QLocalSocket
from PyQt6.QtGui import QIcon
from settings import CLIENTS,ROOT,profile_paths,LANGS,read,validate,proxy_line
from installation import executable
from subscriptions import ServerPicker, load_menu, save_menu

def control(unit,*args):
    return subprocess.run(['systemctl','--user',*args,unit],capture_output=True,text=True,timeout=22)

def current(unit):
    try:
        return control(unit,'is-active').stdout.strip()=='active'
    except (OSError,subprocess.TimeoutExpired):
        return False

def client_path(profile):
    try:
        return str(executable(profile,discover=True))
    except OSError:
        return ''

class Panel(QWidget):
    def __init__(self):
        super().__init__()
        from updater import VERSION
        self.setWindowTitle('BubbleZip '+VERSION)
        self.setWindowIcon(icon)
        self.resize(600,724)
        self.setMinimumWidth(495)
        self.setStyleSheet("""
        QWidget {background:#101622;color:#edf3ff;font:14px 'Inter','DejaVu Sans'}
        QLabel {background:transparent}
        QLabel#brand {font-size:25px;font-weight:700}
        QLabel#muted {color:#a7b6cc;font-size:13px}
        QLabel#status {color:#6be4c6;font-weight:600}
        QFrame#card {background:#192437;border:1px solid #2c3b50;border-radius:16px}
        QLineEdit,QComboBox,QPushButton {background:#1d293c;border:1px solid #35445c;border-radius:9px;padding:10px}
        QComboBox QLineEdit {border:0;padding:0}
        QLineEdit:focus,QComboBox:focus {border:1px solid #60dbc7}
        QPushButton {font-weight:600;padding:11px 15px}
        QPushButton:hover {background:#304361}
        QPushButton#main {background:#6be4c6;color:#102637;border:0}
        QPushButton#main:hover {background:#92f6db}
        QPushButton:disabled {color:#8594aa}
        """)
        box=QVBoxLayout(self)
        box.setContentsMargins(24,16,24,16)
        box.setSpacing(8)
        def row(parent):
            r=QHBoxLayout()
            r.setSpacing(10)
            parent.addLayout(r)
            return r
        def label(parent,text,style=''):
            l=QLabel(text)
            l.setObjectName(style)
            parent.addWidget(l)
            return l
        def button(parent,text,callback):
            b=QPushButton(text)
            b.clicked.connect(callback)
            parent.addWidget(b)
            return b
        top=row(box)
        label(top,'').setPixmap(icon.pixmap(44,44))
        label(top,'BubbleZip '+VERSION,'brand')
        top.addStretch()
        label(top,'ПРОФИЛЬ','muted')
        self.selector=QComboBox()
        self.selector.addItems(list(CLIENTS.values()))
        top.addWidget(self.selector)
        card=QFrame()
        card.setObjectName('card')
        box.addWidget(card)
        info=QVBoxLayout(card)
        info.setContentsMargins(17,10,17,10)
        self.status=label(info,'','status')
        self.note=label(info,'','muted')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(36)
        pr=row(box)
        label(pr,'Прокси или VPN')
        pr.addStretch()
        self.copybtn=button(pr,'Скопировать из профиля…',self.copy_profile)
        self.proxy=QLineEdit()
        self.proxy.setPlaceholderText('SOCKS5, HTTP(S), vless:// или HTTPS-подписка')
        link=row(box)
        link.addWidget(self.proxy,1)
        self.nodes=button(link,'Серверы',self.subscription)
        self.nodes.setToolTip('Загрузить или обновить список серверов по HTTPS через сеть компьютера.')
        self.picker=ServerPicker(self.proxy,self.nodes)
        box.addWidget(self.picker)
        dns=row(box)
        label(dns,'DNS · DoH','muted')
        self.doh=QComboBox()
        self.doh.setEditable(True)
        self.doh.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.doh.addItems(['https://9.9.9.9/dns-query','https://1.1.1.1/dns-query','https://8.8.8.8/dns-query','https://dns.adguard-dns.com/dns-query'])
        self.doh.lineEdit().setClearButtonEnabled(True)
        self.doh.lineEdit().setPlaceholderText('DNS через прокси')
        self.doh.setToolTip('Очистите поле для DNS через прокси или укажите HTTPS-адрес DoH.')
        dns.addWidget(self.doh,1)
        cfg=read()
        cols=row(box)
        def field(name):
            v=QVBoxLayout()
            cols.addLayout(v)
            label(v,name,'muted')
            return v
        self.country=QLineEdit(cfg['country'])
        self.country.setReadOnly(True)
        self.country.setPlaceholderText('Авто')
        self.country.setToolTip('Страна определяется при сохранении. Смена страны у знакомого прокси блокирует запуск.')
        self.picker.changed.connect(self.update_country)
        self.picker.combo.activated.connect(lambda _:self.message(
            'Нажмите «Сохранить и применить» для проверки страны.' if self.dirty()
            else 'Сервер уже выбран для этого профиля.'))
        self.country.setFixedWidth(74)
        field('Страна').addWidget(self.country)
        self.zone=QComboBox()
        self.zone.setEditable(True)
        self.zone.addItems(sorted(available_timezones()))
        self.doh.setCurrentText(cfg.get('doh','https://9.9.9.9/dns-query'))
        self.zone.setCurrentText(cfg['zone'])
        self.zone.setMinimumWidth(210)
        self.zone.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        field('Часовой пояс').addWidget(self.zone)
        self.lang=QComboBox()
        self.lang.addItems(LANGS)
        self.lang.setCurrentText(cfg['language'])
        field('Язык').addWidget(self.lang)
        from localize import installed
        self.russian=QCheckBox('Русский интерфейс Antigravity  ·  2.36.0')
        self.russian.setStyleSheet("""
            QCheckBox {spacing:9px; padding:3px 0; background:transparent}
            QCheckBox::indicator {width:16px; height:16px; border:1px solid #a7b6cc;
                                  border-radius:4px; background:#1d293c}
            QCheckBox:hover::indicator, QCheckBox:focus::indicator {border-color:#edf3ff}
            QCheckBox::indicator:checked {background:#6be4c6; border-color:#6be4c6;
                                         image:url("@check@")}
        """.replace('@check@',str(ROOT/'check.svg')))
        self.russian.setCursor(Qt.CursorShape.PointingHandCursor)
        self.russian.setChecked(installed())
        self.russian.setToolTip('Офлайн-перевод. Заменяет файлы клиента и отключает его автоматическую проверку обновлений. Снимите отметку для возврата оригинала.')
        box.addWidget(self.russian)
        label(box,'Путь к приложению','muted')
        r=row(box)
        self.client=QLineEdit()
        self.client.textChanged.connect(self.client.setToolTip)
        self.client.setPlaceholderText('Введите путь или нажмите «Найти»')
        r.addWidget(self.client,1)
        button(r,'Найти',self.detect)
        button(r,'Выбрать…',lambda:self.pick_file(self.client))
        self.clirow=QWidget()
        cli=QHBoxLayout(self.clirow)
        cli.setContentsMargins(0,0,0,0)
        cli.setSpacing(10)
        self.clilabel=label(cli,'','muted')
        self.agentcli=QLineEdit()
        self.agentcli.setClearButtonEnabled(True)
        self.agentcli.textChanged.connect(self.agentcli.setToolTip)
        self.agentcli.setPlaceholderText('Автопоиск для Herdr и ZCode')
        cli.addWidget(self.agentcli,1)
        button(cli,'Выбрать…',lambda:self.pick_file(self.agentcli))
        box.addWidget(self.clirow)
        r=row(box)
        self.savebtn=button(r,'Сохранить и применить',self.save)
        self.savebtn.setToolTip('Обновить настройки и ярлык. При изменении сети перезапускается только выбранный туннель.')
        self.testbtn=button(r,'Проверить Kill Switch',self.test)
        self.testbtn.setToolTip('Проверить страну, оборвать тестовый туннель и проверить блокировку IPv4 и IPv6')
        self.launchbtn=button(box,'Открыть Antigravity',self.launch)
        self.launchbtn.setObjectName('main')
        self.routes=QWidget()
        routebox=QHBoxLayout(self.routes)
        routebox.setSpacing(8)
        routebox.setContentsMargins(0,0,0,0)
        self.routebuttons={}
        for name,caption in [('chatgpt','Codex'),('claude','Claude Code'),('antigravity','Antigravity')]:
            b=button(routebox,caption,lambda checked=False,n=name:self.selector.setCurrentIndex(tuple(CLIENTS).index(n)))
            b.setStyleSheet('font-size:13px;padding:8px 5px')
            b.setToolTip('Открыть настройки маршрута '+caption)
            self.routebuttons[name]=(b,caption)
        box.addWidget(self.routes)
        self.hint=label(box,'','muted')
        self.hint.setWordWrap(True)
        self.tray=QSystemTrayIcon(icon,self)
        self.menu=QMenu()
        self.menu.addAction('Открыть BubbleZip',self.present)
        self.menu.addAction('Проверить Kill Switch',self.test)
        self.runaction=self.menu.addAction('Открыть Antigravity',self.launch)
        self.menu.addSeparator()
        self.menu.addAction('Выйти из трея • оставить Bubble',QApplication.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda reason:self.present() if reason==QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self.job=QProcess(self)
        self.node_timer=QTimer(self)
        self.node_timer.setSingleShot(True)
        self.node_timer.timeout.connect(self.job.kill)
        self.job.finished.connect(self.finished)
        self.job.errorOccurred.connect(lambda e:self.finished(1) if e==QProcess.ProcessError.FailedToStart else None)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(5000)
        self.drafts={}
        self.profile=None
        self.selector.currentIndexChanged.connect(self.select)
        self.select(0)
    def pick_file(self,field):
        title='Выберите файл агента для Herdr и ZCode' if field is self.agentcli else 'Выберите приложение'
        path,_=QFileDialog.getOpenFileName(self,title,field.text() or os.path.expanduser('~'))
        if path:
            field.setText(path)
            field.setCursorPosition(0)
    def detect(self):
        name=client_path(self.profile)
        if name!=self.client.text():
            self.client.setText(name)

        self.client.setPlaceholderText('Укажите путь к zcode.cjs или исполняемому файлу.' if self.profile=='zcodecli' else 'Не найдено. Проверьте установку.')
    def config(self):
        cfg=dict(zone=self.zone.currentText().strip(),language=self.lang.currentText(),country=self.base['country'])
        url=self.doh.currentText().strip()
        if url!='https://9.9.9.9/dns-query':cfg['doh']=url
        if self.client.text().strip():cfg['client']=self.client.text().strip()
        if self.profile in ('antigravity','chatgpt') and self.agentcli.text().strip():
            cfg['agent_cli']=self.agentcli.text().strip()
        return cfg
    def subscription(self):
        if self.job.state()!=QProcess.ProcessState.NotRunning:return
        if not self.proxy.text().strip().startswith('https://'):
            self.message('Вставьте HTTPS-ссылку на подписку.')
            return
        if QMessageBox.question(self,'Подписка','Загрузить список серверов через сеть компьютера? Провайдер подписки увидит текущий IP.')!=QMessageBox.StandardButton.Yes:return
        self.kind='nodes'
        self.message('Загружаем серверы…')
        self.setEnabled(False)
        self.job.start(sys.executable,['-B',str(ROOT/'connection.py')])
        self.job.write((self.proxy.text().strip()+'\n').encode())
        self.job.closeWriteChannel()
        self.node_timer.start(20000)

    def populate(self,cfg,line,menu=None):
        self.doh.setCurrentText(cfg.get('doh','https://9.9.9.9/dns-query'))
        self.zone.setCurrentText(cfg['zone'])
        self.lang.setCurrentText(cfg['language'])
        self.client.setText(cfg.get('client',''))
        self.agentcli.setText(cfg.get('agent_cli',''))
        self.agentcli.setCursorPosition(0)
        self.picker.restore(line,menu)
    def update_country(self):
        line=self.picker.line()
        self.country.setText(self.base['country'] if line and line==self.saved_line else '')
    def dirty(self):
        return (self.config()!=self.base or self.picker.line()!=self.saved_line
                or self.picker.snapshot()!=self.saved_menu)
    def select(self,index):
        if self.profile:
            self.drafts[self.profile]=(self.config(),self.proxy.text(),self.picker.snapshot())
        self.profile=tuple(CLIENTS)[index]
        self.clirow.setVisible(self.profile in ('antigravity','chatgpt'))
        self.clilabel.setText('Путь к agy' if self.profile=='antigravity' else 'Путь к codex')
        host=self.profile in ('zcode','zcodecli','herdr','herdrcli')
        self.routes.setVisible(host)
        if host:
            for name,(btn,caption) in self.routebuttons.items():
                state=profile_paths(name)[0]
                try:
                    code=read(state)['country'] if (state/'proxy').stat().st_size else '—'
                except (OSError,ValueError,KeyError):
                    code='—'
                btn.setText(caption+' · '+code)
            self.hint.setText('Выберите агента выше, чтобы настроить его прокси. Встроенные запросы идут через профиль приложения.')
        else:
            command={'chatgpt':'codex','antigravity':'agy','claude':'claude'}[self.profile]
            self.hint.setText('Этот профиль также использует внешняя команда '+command+' в Herdr и ZCode, запущенных через Bubble.')
        self.state,self.unit=profile_paths(self.profile)
        self.secret=self.state/'proxy'
        self.base=read(self.state)
        # Older panels discovered the client without saving its path.
        if 'client' not in self.base and ((self.state/'settings.json').is_file() or self.secret.is_file()):
            detected=client_path(self.profile)
            if detected:
                self.base['client']=detected
        try:
            self.saved_line=self.secret.read_text().strip().splitlines()[-1]
        except (OSError,IndexError):
            self.saved_line=''
        self.saved_menu=load_menu(self.state,self.saved_line)
        self.populate(*self.drafts.get(self.profile,(self.base,self.saved_line,self.saved_menu)))
        self.copybtn.setVisible(True)
        self.russian.setVisible(index==0)
        self.proxy.setPlaceholderText('SOCKS5, HTTP(S), vless:// или HTTPS-подписка')
        self.client.setPlaceholderText('Путь к отдельному ZCode CLI или zcode.cjs' if self.profile=='zcodecli' else 'Введите путь или нажмите «Найти»')
        self.launchbtn.setText('Открыть '+self.selector.currentText())
        self.runaction.setText(self.launchbtn.text())
        self.refresh()
        self.message('Изменения не сохранены.' if self.dirty() else
                     'Проверка страны перед каждым запуском.' if self.secret.exists() else 'Для этого профиля пока нет прокси.')
    def copy_profile(self):
        choices={label:name for name,label in CLIENTS.items()
                 if name!=self.profile and (profile_paths(name)[0]/'proxy').is_file()}
        if not choices:
            self.message('Сначала сохраните прокси в другом профиле.')
            return
        label,ok=QInputDialog.getItem(self,'Копирование настроек','Источник',list(choices),0,False)
        if not ok:return
        source,_=profile_paths(choices[label])
        try:
            line=proxy_line((source/'proxy').read_text().strip().splitlines()[-1])
            cfg=read(source)
            validate(cfg)
        except (ValueError,OSError,IndexError):
            self.message('Не удалось прочитать профиль.')
            return
        cfg['client']=self.client.text()
        cfg['agent_cli']=self.agentcli.text()
        cfg['doh']=self.doh.currentText()
        menu=load_menu(source,line)
        self.populate(cfg,line,menu)
        self.message('Подписка скопирована. Выберите сервер для этого профиля и сохраните настройки.' if menu
                     else 'Прокси и регион скопированы. DNS сохранён без изменений. Нажмите «Сохранить и применить».')
    def present(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
    def closeEvent(self,event):
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
        else:
            QApplication.quit()
    def refresh(self):
        active=current(self.unit)
        status='●  Bubble работает' if active else '○  Bubble не запущен'
        self.status.setText(status+'    /    '+(self.base['country'] if self.saved_line else 'Нет прокси'))
        self.status.setStyleSheet('color:'+('#6be4c6' if active else '#ffcb87'))
        self.tray.setToolTip('BubbleZip • '+status)
    def message(self,msg):
        self.note.setText(msg)
        if not self.isVisible() and self.tray.isVisible():
            self.tray.setToolTip('BubbleZip • '+msg)
    def save(self):
        import updater
        if updater.updating():return self.message('Идёт установка обновления.')
        cfg=self.config()
        try:
            validate(cfg)
            agent=cfg.get('agent_cli')
            if agent and not (os.path.isabs(agent) and os.path.isfile(agent) and
                              (agent.lower().endswith('.exe') if os.name=='nt' else os.access(agent,os.X_OK))):
                raise ValueError('Укажите исполняемый файл агента или очистите поле для автопоиска.')
            path=cfg.get('client')
            if self.profile=='zcodecli' and path and path.lower().replace(chr(92),'/').endswith('/resources/glm/zcode.cjs'):
                raise ValueError('Нужен отдельный ZCode CLI. Встроенный модуль ZCode не содержит терминальный интерфейс.')
            if path and not (os.path.isabs(path) and os.path.isfile(path) and (os.access(path,os.X_OK) or (self.profile=='zcodecli' and path.endswith('.cjs')))):
                raise ValueError('Укажите полный путь к исполняемому файлу.')
            line=self.picker.line()
            if self.picker.items and not line:
                raise ValueError('Выберите сервер из списка.')
            if line:line=proxy_line(line)
            else:raise ValueError('Вставьте адрес прокси или ссылку VLESS.')
            if current(self.unit) and control(self.unit,'show','-p','StatusText','--value').stdout.strip():
                raise ValueError('Закройте '+self.selector.currentText()+' перед изменением настроек.')
            self.start('save',{'line':line,'config':cfg})
        except ValueError as e:self.message(str(e))
        except (OSError,subprocess.TimeoutExpired):self.message('Не удалось сохранить настройки. Проверьте доступ к службе.')
    def ready(self):
        if self.job.state()!=QProcess.ProcessState.NotRunning:return False
        if self.picker.items and not self.picker.line():
            self.present()
            self.message('Выберите сервер из списка и сохраните настройки.')
            return False
        if not self.secret.exists() or self.dirty():
            self.present()
            self.message('Сначала сохраните настройки.')
            return False
        return True
    def test(self):
        if self.ready():
            self.present()
            self.start('check')
    def launch(self):
        if self.ready():
            if not self.client.text() and not client_path(self.profile):
                self.present()
                self.message('Приложение не найдено. Проверьте установку.')
                return
            self.start('launch')
    def start(self,kind,draft=None):
        self.kind=kind
        self.message({'appearance':'Обновляем перевод и ярлык…','check':'Проверяем страну выхода и блокировку при обрыве…','launch':'Запрашиваем запуск через Bubble…','save':'Проверяем страну и внешний IP через новый туннель…'}[kind])
        for b in self.findChildren(QPushButton):b.setEnabled(False)
        self.selector.setEnabled(False)
        for w in (self.country,self.zone,self.lang,self.proxy,self.picker,self.doh,self.client,self.agentcli,self.russian):w.setEnabled(False)
        self.job.start(sys.executable,['-B',str(ROOT/'actions.py'),kind,self.profile,'ru' if self.profile=='antigravity' and self.russian.isChecked() else 'original'])
        if draft:
            self.job.write(json.dumps(draft).encode())
            self.job.closeWriteChannel()
    def finished(self,code,*args):
        if self.kind=='nodes':
            self.node_timer.stop()
            self.kind=''
            self.setEnabled(True)
            data=bytes(self.job.readAllStandardOutput())
            self.message(self.picker.received(data,code))
            return
        self.selector.setEnabled(True)
        for w in (self.country,self.zone,self.lang,self.proxy,self.picker,self.doh,self.client,self.agentcli,self.russian):w.setEnabled(True)
        for b in self.findChildren(QPushButton):b.setEnabled(True)
        cache_error=False
        if self.kind=='save' and not code and self.secret.is_file():
            saved=self.secret.read_text().strip().splitlines()
            if saved and saved[-1]==self.picker.line():
                self.saved_line=saved[-1]
                self.base=read(self.state)
                menu=self.picker.snapshot()
                try:
                    save_menu(self.state,menu)
                    self.saved_menu=menu
                except OSError:
                    cache_error=True
                self.populate(self.base,self.saved_line,menu)
                self.drafts.pop(self.profile,None)
        self.refresh()
        if self.kind in ('save','appearance') and self.profile=='antigravity':
            from localize import installed
            self.russian.setChecked(installed())
        msg=bytes(self.job.readAllStandardOutput()).decode().strip()
        if cache_error:msg='Сервер применён, но записать список подписки не удалось. Проверьте доступ к папке профиля.'
        self.message(msg or 'Ошибка службы. Проверьте настройки и подключение.')
        if code:self.present()

if __name__=='__main__':
    os.umask(0o077)
    import updater
    if updater.updating():sys.exit(1)
    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setDesktopFileName('bubblezip-panel' if (ROOT/'native').exists() else 'bubblezip')
    icon=QIcon(str(ROOT/'icon.svg'))
    path=os.environ['XDG_RUNTIME_DIR']+'/bubblezip-panel'
    lock=QLockFile(path+'.lock')
    if not lock.tryLock(100):
        conn=QLocalSocket()
        conn.connectToServer(path)
        conn.waitForConnected(1000)
        sys.exit()
    server=QLocalServer()
    server.removeServer(path)
    server.listen(path)
    if '--tray' in sys.argv:
        # Some desktops use XDG autostart without starting graphical-session.target.
        names=[key for key in ('WAYLAND_DISPLAY','DISPLAY','XAUTHORITY') if os.environ.get(key)]
        if names:
            subprocess.run(['systemctl','--user','import-environment',*names],capture_output=True)
            for name in CLIENTS:
                state,unit=profile_paths(name)
                if (state/'proxy').is_file() and control(unit,'is-enabled').returncode==0:
                    control(unit,'start','--no-block')
    panel=Panel()
    updater.start(panel,app)
    def reopen():
        import updater
        if not updater.updating():updater.start_check()
        server.nextPendingConnection().deleteLater()
        panel.present()
    server.newConnection.connect(reopen)
    if '--tray' not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():panel.present()
    sys.exit(app.exec())
