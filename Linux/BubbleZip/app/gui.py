import os, sys, json, subprocess, shutil
from zoneinfo import available_timezones
from PyQt6.QtWidgets import (QApplication,QInputDialog,QWidget,QLabel,QLineEdit,QComboBox,QVBoxLayout,
    QHBoxLayout,QPushButton,QCheckBox,QFileDialog,QSystemTrayIcon,QMenu,QFrame,QMessageBox,
    QBoxLayout,QScrollArea,QSizePolicy)
from PyQt6.QtCore import QTimer,QProcess,QLockFile,Qt,QEvent
from PyQt6.QtNetwork import QLocalServer,QLocalSocket
from PyQt6.QtGui import QIcon
from settings import CLIENTS,ROOT,profile_paths,LANGS,read,validate,proxy_line
from installation import executable
from subscriptions import ServerPicker, load_menu, save_menu
from profile_catalog import catalog, initialize as init_profiles, add as add_profile, kind as profile_kind, choices, selection, set_selection, KINDS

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

# A host shown in the selector is not necessarily a network service.
# Never add this presentation-only entry to settings.CLIENTS or profile_paths().
LOCAL_HOSTS = ('herdr','herdrcli','t3')
PANEL_PROFILES = {**CLIENTS, 't3':'T3 Code'}

class Panel(QWidget):
    def __init__(self):
        super().__init__()
        from updater import VERSION
        self.setWindowTitle('BubbleZip '+VERSION)
        self.setWindowIcon(icon)
        self.resize(600,724)
        self.setMinimumSize(360,260)
        self.setStyleSheet("""
        QWidget {background:#101622;color:#edf3ff;font:14px 'Inter','DejaVu Sans'}
        QLabel {background:transparent}
        QLabel#brand {font-size:25px;font-weight:700}
        QLabel#muted {color:#a7b6cc;font-size:13px}
        QLabel#status {color:#6be4c6;font-weight:600}
        QFrame#card {background:#192437;border:1px solid #2c3b50;border-radius:16px}
        QLineEdit,QComboBox,QPushButton {background:#1d293c;border:1px solid #35445c;border-radius:9px;padding:10px;min-height:18px}
        QScrollArea {border:0;background:#101622}
        QScrollBar:vertical {background:#101622;width:10px;margin:2px}
        QScrollBar::handle:vertical {background:#35445c;min-height:24px;border-radius:4px}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent}
        QComboBox {padding-right:30px}
        QComboBox QLineEdit {border:0;padding:0;background:transparent}
        QComboBox::drop-down {subcontrol-origin:padding;subcontrol-position:top right;width:28px;border:none;background:transparent}
        QComboBox::down-arrow {image:url("@chevron@");width:12px;height:12px}
        QComboBox::down-arrow:disabled {image:url("@chevron@")}
        QLineEdit:focus,QComboBox:focus {border:1px solid #60dbc7}
        QPushButton {font-weight:600;padding:11px 15px}
        QPushButton:hover {background:#304361}
        QPushButton#main {background:#6be4c6;color:#102637;border:0}
        QPushButton#main:hover {background:#92f6db}
        QPushButton:disabled {color:#8594aa}
        """.replace('@chevron@',str(ROOT/'chevron-down.svg')))
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        self.scroll=QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.scroll)
        self.content=QWidget()
        self.content.setMaximumWidth(960)
        self.scroll.setWidget(self.content)
        box=QVBoxLayout(self.content)
        self.content_layout=box
        box.setContentsMargins(24,16,24,16)
        box.setSpacing(8)
        self.responsive_rows=[]
        self.compact=None
        self.path_compact=None
        def row(parent):
            r=QHBoxLayout()
            r.setSpacing(10)
            parent.addLayout(r)
            return r
        def responsive(parent):
            r=row(parent)
            self.responsive_rows.append(r)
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
        top=responsive(box)
        self.top_row=top
        brand=QHBoxLayout()
        top.addLayout(brand)
        label(brand,'').setPixmap(icon.pixmap(44,44))
        label(brand,'BubbleZip '+VERSION,'brand')
        brand.addStretch()
        profile_row=QHBoxLayout()
        top.addLayout(profile_row)
        label(profile_row,'ПРОФИЛЬ','muted')
        self.selector=QComboBox()
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(12)
        init_profiles()
        self.profiles={**PANEL_PROFILES,**catalog()}
        for key,value in self.profiles.items():self.selector.addItem(value,key)
        profile_row.addWidget(self.selector,1)
        self.addprofile=button(profile_row,"+",self.create_profile)
        self.addprofile.setToolTip("Добавить профиль ChatGPT, Claude Code или Antigravity")
        self.addprofile.setMaximumWidth(45)
        card=QFrame()
        card.setObjectName('card')
        box.addWidget(card)
        info=QVBoxLayout(card)
        info.setContentsMargins(17,10,17,10)
        self.status=label(info,'','status')
        self.status.setWordWrap(True)
        self.note=label(info,'','muted')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(36)
        self.netbox=QWidget()
        box.addWidget(self.netbox)
        net=QVBoxLayout(self.netbox)
        net.setContentsMargins(0,0,0,0)
        net.setSpacing(8)
        pr=responsive(net)
        label(pr,'Прокси или VPN')
        # A stretch in a vertical row would waste height.
        self.copybtn=button(pr,'Скопировать из профиля…',self.copy_profile)
        self.proxy=QLineEdit()
        self.proxy.setPlaceholderText('SOCKS5, HTTP(S), vless:// или HTTPS-подписка')
        link=responsive(net)
        link.addWidget(self.proxy,1)
        self.nodes=button(link,'Серверы',self.subscription)
        self.nodes.setToolTip('Загрузить или обновить список серверов по HTTPS через сеть компьютера.')
        self.picker=ServerPicker(self.proxy,self.nodes)
        net.addWidget(self.picker)
        dns=responsive(net)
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
        cols=responsive(net)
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
        self.country.setMinimumWidth(74)
        field('Страна').addWidget(self.country)
        self.zone=QComboBox()
        self.zone.setEditable(True)
        self.zone.addItems(sorted(available_timezones()))
        self.doh.setCurrentText(cfg.get('doh','https://9.9.9.9/dns-query'))
        self.zone.setCurrentText(cfg['zone'])
        self.zone.setMinimumWidth(140)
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
        r=responsive(box)
        self.pathlabel=label(r,'Путь к приложению','muted')
        self.pathlabel.setWordWrap(True)
        self.client=QLineEdit()
        self.client.textChanged.connect(self.client.setToolTip)
        self.client.setPlaceholderText('Выбор или автопоиск пути')
        r.addWidget(self.client,1)
        path_buttons=QHBoxLayout()
        r.addLayout(path_buttons)
        for b in (button(path_buttons,'Найти',self.detect),button(path_buttons,'Выбрать…',lambda:self.pick_file(self.client))):
            b.setStyleSheet('padding:11px 10px')
        self.path_row=r
        self.clirow=QWidget()
        cli=QHBoxLayout(self.clirow)
        cli.setContentsMargins(0,0,0,0)
        cli.setSpacing(10)
        self.responsive_rows.append(cli)
        self.clilabel=label(cli,'','muted')
        self.clilabel.setWordWrap(True)
        self.agentcli=QLineEdit()
        self.agentcli.setClearButtonEnabled(True)
        self.agentcli.textChanged.connect(self.agentcli.setToolTip)
        self.agentcli.setPlaceholderText('Выбор или автопоиск пути')
        cli.addWidget(self.agentcli,1)
        cli_buttons=QHBoxLayout()
        cli.addLayout(cli_buttons)
        for b in (button(cli_buttons,'Найти',lambda:self.detect(cli=True)),button(cli_buttons,'Выбрать…',lambda:self.pick_file(self.agentcli))):
            b.setStyleSheet('padding:11px 10px')
        self.cli_layout=cli
        self.path_buttons=path_buttons
        box.addWidget(self.clirow)
        r=responsive(box)
        self.savebtn=button(r,'Сохранить и применить',self.save)
        self.savebtn.setToolTip('Обновить настройки и ярлык. При изменении сети перезапускается только выбранный туннель.')
        self.testbtn=button(r,'Проверить Kill Switch',self.test)
        self.testbtn.setToolTip('Проверить страну, оборвать тестовый туннель и проверить блокировку IPv4 и IPv6')
        launch_row=responsive(box)
        self.launchbtn=button(launch_row,'Открыть Antigravity',self.launch)
        self.desktopbtn=button(launch_row,'Открыть Claude Desktop',self.launch_desktop)
        self.desktopbtn.setObjectName('main')
        self.desktopbtn.hide()
        self.launchbtn.setObjectName('main')
        self.routes=QWidget()
        routebox=QHBoxLayout(self.routes)
        routebox.setSpacing(8)
        self.responsive_rows.append(routebox)
        routebox.setContentsMargins(0,0,0,0)
        self.routebuttons={}
        for name,caption in [('chatgpt','Codex'),('claude','Claude Code'),('antigravity','Antigravity')]:
            b=button(routebox,caption,lambda checked=False,n=name:self.choose_route(n))
            b.setStyleSheet('font-size:13px;padding:8px 5px')
            b.setToolTip('Открыть настройки маршрута '+caption)
            self.routebuttons[name]=(b,caption)
        box.addWidget(self.routes)
        self.hint=label(box,'','muted')
        self.hint.setWordWrap(True)
        box.addStretch(1)
        self.tray=QSystemTrayIcon(icon,self)
        self.menu=QMenu()
        self.menu.addAction('Открыть BubbleZip',self.present)
        self.traytest=self.menu.addAction('Проверить Kill Switch',self.test)
        self.runaction=self.menu.addAction('Открыть Antigravity',self.launch)
        self.desktopaction=self.menu.addAction('Открыть Claude Desktop',self.launch_desktop)
        self.desktopaction.setVisible(False)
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
        self.host_drafts={}
        self.host_saved=''
        self.profile=None
        self.selector.currentIndexChanged.connect(self.select)
        self.select(0)
        self.scroll.viewport().installEventFilter(self)
        self.adapt_layout(self.scroll.viewport().width())

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() and event.type()==QEvent.Type.Resize:
            self.adapt_layout(event.size().width())
        return super().eventFilter(watched,event)

    def adapt_layout(self, width):
        # Use logical pixels (Qt scales these with the display DPI). Hysteresis
        # avoids oscillation when the vertical scrollbar appears/disappears.
        compact=width < (565 if self.compact else 545)
        top_compact=width<600
        margin=14 if compact else 24
        label_width=max(137,self.pathlabel.fontMetrics().horizontalAdvance('Путь к CLI Antigravity')+6)
        input_width=self.client.fontMetrics().horizontalAdvance('Выбор или автопоиск пути')+24
        path_min=2*margin+label_width+input_width+self.path_buttons.minimumSize().width()+20
        path_compact=compact or width < path_min
        if compact==self.compact and path_compact==self.path_compact:
            self.top_row.setDirection(QBoxLayout.Direction.TopToBottom if top_compact else QBoxLayout.Direction.LeftToRight)
            return
        self.compact=compact
        self.path_compact=path_compact
        direction=QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        for row_layout in self.responsive_rows:row_layout.setDirection(direction)
        self.top_row.setDirection(QBoxLayout.Direction.TopToBottom if top_compact else QBoxLayout.Direction.LeftToRight)
        path_direction=QBoxLayout.Direction.TopToBottom if path_compact else QBoxLayout.Direction.LeftToRight
        for path_row in (self.path_row,self.cli_layout):path_row.setDirection(path_direction)
        self.content_layout.setContentsMargins(margin,16,margin,16)
        self.country.setMaximumWidth(16777215 if compact else 100)
        for path_label in (self.pathlabel,self.clilabel):
            path_label.setMinimumWidth(0 if path_compact else label_width)
            path_label.setMaximumWidth(16777215 if path_compact else label_width)
        self.content.updateGeometry()

    @property
    def profile_type(self):
        return profile_kind(self.profile) if self.profile else None

    def go_profile(self,key):
        index=self.selector.findData(key)
        if index>=0:self.selector.setCurrentIndex(index)

    def create_profile(self):
        base,ok=QInputDialog.getItem(self,'Новый профиль','Тип приложения',list(KINDS.values()),0,False)
        if not ok:return
        key=next(k for k,v in KINDS.items() if v==base)
        name,ok=QInputDialog.getText(self,'Новый профиль','Название профиля')
        if not ok:return
        try:
            profile=add_profile(key,name)
            self.profiles[profile]=name.strip()
            self.selector.addItem(name.strip(),profile)
            self.go_profile(profile)
            self.message('Профиль создан. Укажите пути приложения, CLI и подключение.')
        except (OSError,ValueError) as e:self.message(str(e))

    def refresh_host_routes(self):
        from shortcut import saved_region
        try:mapping=selection(self.profile)
        except (OSError,ValueError,TypeError):
            for btn,caption in self.routebuttons.values():btn.setText(caption+' · ошибка')
            return
        for base,(btn,caption) in self.routebuttons.items():
            selected=mapping[base]
            name=self.profiles.get(selected,selected)
            short=name if len(name)<=16 else name[:14]+'…'
            btn.setText((caption if selected==base else short)+' · '+saved_region(selected))
            btn.setToolTip(caption+' → '+name+'; нажмите для выбора профиля')

    def choose_route(self,base):
        from shortcut import saved_region,sync_t3,sync_profile
        try:
            candidates=choices(base)
            current_id=selection(self.profile)[base]
            if len(candidates)==1:
                self.go_profile(base)
                return
            rows={self.profiles[p]+' · '+saved_region(p):p for p in candidates}
            edit='Настроить текущий профиль…'
            options=[*rows,edit]
            default=candidates.index(current_id)
            value,ok=QInputDialog.getItem(self,'Профиль агента',KINDS[base],options,default,False)
            if not ok:return
            if value==edit:self.go_profile(current_id);return
            selected=rows[value]
            set_selection(self.profile,base,selected)
            if self.profile=='t3':sync_t3()
            else:sync_profile(self.profile)
            self.refresh_host_routes()
            self.message('Профиль агента сохранён. Используется при следующем запуске.')
        except (OSError,ValueError,KeyError,TypeError) as e:self.message(str(e))

    def host_path(self):
        if self.profile=='t3':return self.t3_detected()
        from herdr_host import resolve
        try:return str(resolve(self.profile))
        except (OSError,ValueError):return ''

    def save_host(self):
        if self.profile=='t3':return self.save_t3_path()
        from herdr_host import save
        try:
            path=self.client.text().strip()
            if not path:raise ValueError('Укажите путь к Herdr.')
            self.host_saved=save(self.profile,path)
            self.client.setText(self.host_saved)
            self.message('Путь сохранён. Интернет доступен только агентам.')
        except (ValueError,OSError):
            self.message('Не удалось сохранить путь. Проверьте исполняемый файл Herdr.')

    def t3_detected(self):
        from t3_host import resolve_desktop,check_state,state_dir,desktop
        from pathlib import Path
        try:
            return str(resolve_desktop())
        except (ValueError,OSError):
            # Check only the named desktop entry, not helpers or hidden engines.
            # An explicitly saved selection and any state-integrity error win.
            try:
                state=state_dir()
                check_state(state)
                if (state/'desktop-path').exists():return ''
                return str(desktop(Path.home()/'.local/opt/t3code/.runtime/squashfs-root/t3code'))
            except (ValueError,OSError):return ''
    def save_t3_path(self):
        from t3_host import atomic,check_state,desktop,state_dir
        from pathlib import Path
        text=self.client.text().strip()
        try:
            path=str(desktop(text))
        except (OSError,ValueError):
            # Diagnostics only. Never invoke the selected file. desktop() decides acceptance.
            try:
                selected=Path(text).expanduser()
                if not selected.is_absolute() or not selected.is_file():
                    return self.message('Путь не сохранён: нужен абсолютный путь к существующему файлу, не к папке.')
                if not os.access(selected,os.X_OK):
                    return self.message('Путь не сохранён: у выбранного файла нет права на выполнение.')
                with selected.open('rb') as f:header=f.read(4)
                if header.startswith(b'#!'):
                    return self.message('Путь не сохранён: выбран скрипт запуска, а не T3 Desktop. Выберите официальный T3 Code AppImage. Не запускайте внутренние файлы наугад.')
                if header!=b'\x7fELF':
                    return self.message('Путь не сохранён: файл не является Linux ELF или AppImage.')
                return self.message('Путь не сохранён: рядом с этим ELF не найден resources/app.asar. Выберите официальный T3 Code AppImage.')
            except (OSError,ValueError,RuntimeError):
                return self.message('Путь не сохранён: файл не удалось прочитать. Проверьте выбранный путь и доступ.')
        try:
            state=state_dir()
            check_state(state,create=True)
            atomic(state/'desktop-path',path+'\n')
        except ValueError as exc:
            return self.message('Путь не сохранён: '+str(exc))
        except OSError:
            return self.message('Файл T3 распознан, но записать путь не удалось. Проверьте доступ к локальному каталогу состояния BubbleZip T3.')
        self.host_saved=path
        self.client.setText(path)
        self.message('Путь к T3 Code сохранён для панели и ярлыка. Настройки маршрутов не менялись.')
    def launch_host(self):
        name=self.profiles[self.profile]
        path=self.client.text().strip()
        if not path or self.dirty():
            self.present()
            return self.message('Укажите и сохраните путь к '+name+'.')
        if self.host_path()!=path:
            return self.message('Проверьте путь к '+name+'.')
        args=([str(ROOT/'t3_host.py'),'--desktop',path] if self.profile=='t3' else
              [str(ROOT/'herdr_host.py'),'--host',self.profile])
        if not QProcess.startDetached(sys.executable,['-E','-s','-B',*args])[0]:
            return self.message('Не удалось запустить '+name+'.')
        self.message('Запрошен запуск '+name+' без внешнего подключения.')

    def pick_file(self,field):
        title='Выберите файл агента для Herdr и T3 Code' if field is self.agentcli else 'Выберите приложение'
        path,_=QFileDialog.getOpenFileName(self,title,field.text() or os.path.expanduser('~'))
        if path:
            field.setText(path)
            field.setCursorPosition(0)
    def detect(self, checked=False, *, cli=False):
        from discovery import discover, choose
        field=self.agentcli if cli else self.client
        if not field.isEnabled():return
        if self.profile_type=='claude' and not cli:
            from installation import desktop_executable
            try:default=str(desktop_executable(discover=True,profile=self.profile))
            except OSError:default=''
        else:default='' if cli else (self.t3_detected() if self.profile=='t3' else client_path(self.profile))
        paths=discover(self.profile_type,cli,(field.text(),default))
        if cli and self.profile_type=='chatgpt':
            from codex_profiles import known_launchers, make_launcher
            paths=sorted(set(paths+known_launchers()),key=str.casefold)
            def choose_home():
                folder=QFileDialog.getExistingDirectory(self,'Выберите каталог CODEX_HOME',os.path.expanduser('~'))
                if folder:
                    try:field.setText(make_launcher(folder));field.setCursorPosition(0)
                    except (OSError,ValueError) as e:self.message(str(e))
            choose(field,paths,directory=choose_home)
        elif not paths:
            return self.message('Ничего не найдено. Укажите файл через «Выбрать…».')
        else:choose(field,paths)

    def config(self):
        cfg=dict(zone=self.zone.currentText().strip(),language=self.lang.currentText(),country=self.base['country'])
        url=self.doh.currentText().strip()
        if url!='https://9.9.9.9/dns-query':cfg['doh']=url
        if self.profile_type=='claude':
            if self.client.text().strip():cfg['desktop_client']=self.client.text().strip()
            if self.agentcli.text().strip():cfg['client']=self.agentcli.text().strip()
        else:
            if self.client.text().strip():cfg['client']=self.client.text().strip()
            if self.profile_type in ('antigravity','chatgpt') and self.agentcli.text().strip():
                cfg['agent_cli']=self.agentcli.text().strip()
        return cfg
    def subscription(self):
        if self.profile in LOCAL_HOSTS:return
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
        self.client.setText(cfg.get('desktop_client' if self.profile_type=='claude' else 'client',''))
        self.agentcli.setText(cfg.get('client' if self.profile_type=='claude' else 'agent_cli',''))
        self.agentcli.setCursorPosition(0)
        self.picker.restore(line,menu)
    def update_country(self):
        if self.profile in LOCAL_HOSTS:return
        line=self.picker.line()
        self.country.setText(self.base['country'] if line and line==self.saved_line else '')
    def dirty(self):
        if self.profile in LOCAL_HOSTS:return self.client.text().strip()!=self.host_saved
        return (self.config()!=self.base or self.picker.line()!=self.saved_line
                or self.picker.snapshot()!=self.saved_menu)
    def select(self,index):
        if self.profile in LOCAL_HOSTS:self.host_drafts[self.profile]=self.client.text()
        elif self.profile:
            self.drafts[self.profile]=(self.config(),self.proxy.text(),self.picker.snapshot())
        self.profile=self.selector.itemData(index)
        if self.profile is None:return
        local=self.profile in LOCAL_HOSTS
        self.netbox.setVisible(not local)
        self.pathlabel.setText('Путь к Claude Desktop' if self.profile_type=='claude' else 'Путь к '+KINDS.get(self.profile_type,self.profiles[self.profile]))
        self.pathlabel.setToolTip('Исполняемый файл T3 Code Desktop (ELF или AppImage)' if self.profile=='t3' else 'Путь к исполняемому файлу '+self.profiles[self.profile])
        self.traytest.setVisible(not local)
        self.testbtn.setVisible(not local)
        self.savebtn.setToolTip('Сохранить только путь к приложению.' if local else
            'Обновить настройки и ярлык. При изменении сети перезапускается только выбранный туннель.')
        launch_name=self.selector.currentText()+(' CLI' if self.profile_type=='claude' else '')
        self.launchbtn.setText('Открыть '+(launch_name if len(launch_name)<=27 else launch_name[:25]+'…'))
        self.launchbtn.setToolTip('Открыть '+launch_name)
        self.runaction.setText(self.launchbtn.text())
        self.desktopbtn.setVisible(self.profile_type=='claude')
        self.desktopaction.setVisible(self.profile_type=='claude')
        self.clirow.setVisible(self.profile_type in ('antigravity','chatgpt','claude'))
        self.clilabel.setText('Путь к CLI '+KINDS.get(self.profile_type,self.profiles[self.profile]))
        self.clilabel.setToolTip({'antigravity':'Исполняемый файл agy','chatgpt':'Исполняемый файл codex','claude':'Исполняемый файл claude'}.get(self.profile_type,''))
        self.routes.setVisible(local)
        if local:
            from shortcut import saved_region
            self.refresh_host_routes()
            self.unit=self.secret=self.state=None
            self.proxy.clear()
            self.agentcli.clear()
            self.russian.hide()
            self.host_saved=self.host_path()
            self.client.setText(self.host_drafts.get(self.profile,self.host_saved))
            self.client.setPlaceholderText('Выбор или автопоиск пути')
            self.hint.setText('Нажмите на агента, чтобы выбрать сохранённый профиль. Перезапустите оболочку после смены профиля.')
            self.refresh()
            self.message('Для Git и загрузок используйте агента. Вход через обычный браузер использует сеть браузера.')
            return
        command={'chatgpt':'codex','antigravity':'agy','claude':'claude code'}[self.profile_type]
        self.hint.setText('Herdr и T3 Code, запущенные через Bubble, используют этот профиль '+command+', если он выбран и настроен' if self.profile in PANEL_PROFILES else 'Выберите этот профиль '+command+' в настройках Herdr или T3 Code, чтобы использовать его маршрут и CLI.')
        self.state,self.unit=profile_paths(self.profile)
        self.secret=self.state/'proxy'
        self.base=read(self.state)
        # Older panels discovered the client without saving its path.
        if self.profile in PANEL_PROFILES and 'client' not in self.base and ((self.state/'settings.json').is_file() or self.secret.is_file()):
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
        self.client.setPlaceholderText('Выбор или автопоиск пути')
        self.refresh()
        self.message('Изменения не сохранены.' if self.dirty() else
                     'Проверка страны перед каждым запуском.' if self.secret.exists() else 'Для этого профиля пока нет прокси.')
    def copy_profile(self):
        if self.profile in LOCAL_HOSTS:return
        choices={label:name for name,label in self.profiles.items()
                 if name not in LOCAL_HOSTS and name!=self.profile and (profile_paths(name)[0]/'proxy').is_file()}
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
        cfg.pop('desktop_client',None)
        cfg.pop('agent_cli',None)
        if self.profile_type=='claude':
            cfg['desktop_client']=self.client.text()
            cfg['client']=self.agentcli.text()
        else:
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
        if self.profile in LOCAL_HOSTS:
            label=self.profiles[self.profile]+'  /  Без внешней сети'
            self.status.setText(label)
            self.status.setStyleSheet('color:#a7b6cc')
            self.tray.setToolTip('BubbleZip · '+label)
            return
        active=current(self.unit)
        status='●  Bubble работает' if active else '○  Bubble не запущен'
        if not active:
            try:
                state=control(self.unit,'show','-p','ActiveState','--value').stdout.strip()
                if state in ('activating','reloading','deactivating'):status='○  Bubble перезапускается'
                elif state=='failed':status='○  Ошибка службы Bubble'
            except (OSError,subprocess.TimeoutExpired):pass
        self.status.setText(status+'    /    '+(self.base['country'] if self.saved_line else 'Нет прокси'))
        self.status.setStyleSheet('color:'+('#6be4c6' if active else '#ffcb87'))
        self.tray.setToolTip('BubbleZip  '+status)
    def message(self,msg):
        self.note.setText(msg)
        if not self.isVisible() and self.tray.isVisible():
            self.tray.setToolTip('BubbleZip • '+msg)
    def save(self):
        import updater
        if updater.updating():return self.message('Идёт установка обновления.')
        if self.profile in LOCAL_HOSTS:return self.save_host()
        cfg=self.config()
        try:
            validate(cfg)
            agent=cfg.get('client' if self.profile_type=='claude' else 'agent_cli')
            if self.profile not in PANEL_PROFILES and not agent:raise ValueError('Укажите отдельный CLI для дополнительного профиля.')
            if self.profile not in PANEL_PROFILES and self.profile_type!='claude' and not cfg.get('client'):raise ValueError('Укажите путь к приложению дополнительного профиля.')
            if self.profile_type=='claude' and cfg.get('desktop_client'):
                from installation import valid_claude_desktop
                if not valid_claude_desktop(cfg['desktop_client'],agent):raise ValueError('Укажите отдельный исполняемый файл Claude Desktop.')
            if self.profile_type=='claude' and agent:
                from installation import valid_binary
                from pathlib import Path
                if not valid_binary('claude',Path(agent)):raise ValueError('Укажите отдельный исполняемый файл Claude Code CLI.')
            if agent and not (os.path.isabs(agent) and os.path.isfile(agent) and
                              (agent.lower().endswith('.exe') if os.name=='nt' else os.access(agent,os.X_OK))):
                raise ValueError('Укажите исполняемый файл агента или очистите поле для автопоиска.')
            path=cfg.get('client')
            if path and not (os.path.isabs(path) and os.path.isfile(path) and (os.access(path,os.X_OK))):
                raise ValueError('Укажите полный путь к исполняемому файлу.')
            line=self.picker.line()
            if self.picker.items and not line:
                raise ValueError('Выберите сервер из списка.')
            if line:line=proxy_line(line)
            else:raise ValueError('Вставьте адрес прокси или ссылку VLESS.')
            if self.profile_type=='claude' and current(__import__('profile_units').desktop_unit(self.profile)):
                raise ValueError('Закройте Claude Desktop перед изменением настроек.')
            if current(self.unit) and control(self.unit,'show','-p','StatusText','--value').stdout.strip():
                raise ValueError('Закройте '+self.selector.currentText()+' перед изменением настроек.')
            self.start('save',{'line':line,'config':cfg})
        except ValueError as e:self.message(str(e))
        except (OSError,subprocess.TimeoutExpired):self.message('Не удалось сохранить настройки. Проверьте доступ к службе.')
    def ready(self):
        if self.profile in LOCAL_HOSTS:return False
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
        if self.profile in LOCAL_HOSTS:return self.launch_host()
        if self.ready():
            if not (self.agentcli.text() if self.profile_type=='claude' else self.client.text()) and not client_path(self.profile):
                self.present()
                self.message('Приложение не найдено. Проверьте установку.')
                return
            self.start('launch')
    def launch_desktop(self):
        if self.profile_type!='claude' or not self.ready():return
        from installation import desktop_executable
        try:desktop_executable(profile=self.profile)
        except OSError:return self.message('Claude Desktop не найден. Укажите его путь и сохраните настройки.')
        self.start('launch-desktop')
    def start(self,kind,draft=None):
        self.kind=kind
        self.message({'appearance':'Обновляем перевод и ярлык…','check':'Проверяем страну выхода и блокировку при обрыве…','launch':'Запрашиваем запуск через Bubble…','launch-desktop':'Запрашиваем запуск Claude Desktop через Bubble…','save':'Проверяем страну и внешний IP через новый туннель…'}[kind])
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
            from profile_catalog import ids
            for name in (*CLIENTS,*ids()):
                if name in LOCAL_HOSTS:continue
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
