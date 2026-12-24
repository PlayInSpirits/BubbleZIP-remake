import os, sys, json, subprocess, shutil
from zoneinfo import available_timezones
from PyQt6.QtWidgets import (QApplication,QFileDialog,QInputDialog,QWidget,QLabel,QLineEdit,QComboBox,QVBoxLayout,
    QHBoxLayout,QPushButton,QCheckBox,QFrame,QMessageBox,QBoxLayout,QScrollArea)
from PyQt6.QtCore import QTimer,QProcess,QLockFile,Qt,QEvent
from PyQt6.QtNetwork import QLocalServer,QLocalSocket
from PyQt6.QtGui import QIcon
from settings import CLIENTS,ROOT,profile_paths,LANGS,read,validate,write,proxy_line
from installation import executable,desktop_executable,valid_desktop
from subscriptions import ServerPicker, load_menu, save_menu

from bubble import current, running, python
from settings import PROFILES, DATA, profile_kind,profile_ports
from profile_catalog import catalog,add as add_profile,choices,selection,set_selection,profile_labels,KINDS,HOSTS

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
        """.replace('@chevron@',(ROOT/'chevron-down.svg').as_posix()))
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
        brand=QHBoxLayout()
        top.addLayout(brand)
        label(brand,'').setPixmap(icon.pixmap(44,44))
        label(brand,'BubbleZip '+VERSION,'brand')
        brand.addStretch()
        self.journal=None
        if sys.platform=='win32':
            from diagnostics import Journal
            self.journal=Journal('panel',VERSION)
            button(brand,'Журнал',lambda:self.journal.show(self))
        profile_row=QHBoxLayout()
        top.addLayout(profile_row)
        label(profile_row,'ПРОФИЛЬ','muted')
        self.selector=QComboBox()
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(8)
        self.profiles=profile_labels()
        for key,value in self.profiles.items():self.selector.addItem(value,key)
        profile_row.addWidget(self.selector,1)
        self.addprofile=button(profile_row,"+",self.create_profile)
        self.addprofile.setMaximumWidth(45)
        self.addprofile.setToolTip("Добавить отдельный профиль ChatGPT, Claude Code или Antigravity")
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
        """.replace('@check@',(ROOT/'check.svg').as_posix()))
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
        self.accountrow=QWidget()
        ar=QHBoxLayout(self.accountrow)
        ar.setContentsMargins(0,0,0,0);ar.setSpacing(10)
        self.responsive_rows.append(ar)
        label(ar,'CODEX_HOME','muted')
        self.account=QLineEdit()
        self.account.setPlaceholderText('Отдельная авторизация или выбор каталога')
        self.account.setToolTip('Существующий каталог auth.json: токены не читаются и не копируются. Пусто = отдельная авторизация BubbleZip.')
        ar.addWidget(self.account,1)
        ab=QHBoxLayout();ar.addLayout(ab)
        button(ab,'Найти',self.detect_account)
        button(ab,'Выбрать…',self.pick_account)
        box.addWidget(self.accountrow)
        self.rulesbtn=button(box,'Применить правила Sandboxie (UAC)',self.apply_rules)
        self.rulesbtn.setVisible(os.name=='nt')

        r=responsive(box)
        self.savebtn=button(r,'Сохранить и применить',self.save)
        self.savebtn.setToolTip('Обновить настройки и ярлыки в меню «Пуск» и на рабочем столе. При изменении сети перезапускается только выбранный туннель.')
        self.testbtn=button(r,'Проверить Kill Switch',self.test)
        self.testbtn.setToolTip('Проверить страну и прямые TCP-подключения IPv4 и IPv6 в Sandboxie')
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
        self.engine_button = None
        if os.name == 'nt':
            controls = responsive(box)
            self.autostart = QCheckBox('Автозапуск службы с Windows')
            self.autostart.clicked.connect(self.change_autostart)
            controls.addWidget(self.autostart)
            self.engine_button = button(controls, 'Завершить Bubble', self.toggle_engine)
        self.hint=label(box,'','muted')
        self.hint.setWordWrap(True)
        box.addStretch(1)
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
        self.scroll.viewport().installEventFilter(self)
        self.adapt_layout(self.scroll.viewport().width())

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() and event.type()==QEvent.Type.Resize:
            self.adapt_layout(event.size().width())
            if self.profile in HOSTS:self.refresh_host_routes()
        return super().eventFilter(watched,event)

    def adapt_layout(self, width):
        # Use logical pixels (Qt scales these with the display DPI). Hysteresis
        # avoids oscillation when the vertical scrollbar appears/disappears.
        compact=width < (615 if self.compact else 595)
        margin=14 if compact else 24
        label_width=max(137,self.pathlabel.fontMetrics().horizontalAdvance('Путь к CLI Antigravity')+6)
        input_width=self.client.fontMetrics().horizontalAdvance('Выбор или автопоиск пути')+24
        path_min=2*margin+label_width+input_width+self.path_buttons.minimumSize().width()+20
        path_compact=compact or width < path_min
        if compact==self.compact and path_compact==self.path_compact:return
        self.compact=compact
        self.path_compact=path_compact
        direction=QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        for row_layout in self.responsive_rows:row_layout.setDirection(direction)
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
        i=self.selector.findData(key)
        if i>=0:self.selector.setCurrentIndex(i)
    def create_profile(self):
        label_,ok=QInputDialog.getItem(self,'Новый профиль','Тип',list(KINDS.values()),0,False)
        if not ok:return
        name,ok=QInputDialog.getText(self,'Новый профиль','Название')
        if not ok:return
        try:
            base=next(k for k,v in KINDS.items() if v==label_)
            new=add_profile(base,name)
            self.profiles[new]=name.strip();self.selector.addItem(name.strip(),new)
            self.go_profile(new)
            self.message('Новый профиль без настроек/авторизации. В Windows примените правила Sandboxie после настройки.')
        except (ValueError,OSError) as exc:self.message(str(exc))
    def refresh_host_routes(self):
        if self.profile not in HOSTS:return
        try:mapping=selection(self.profile)
        except (ValueError,OSError):
            for btn,caption in self.routebuttons.values():btn.setText(caption+' · ошибка')
            return
        from profile_catalog import label as profile_label
        for base,(btn,caption) in self.routebuttons.items():
            selected=mapping[base]
            state=profile_paths(selected)[0]
            try:country=read(state)['country'] if (state/'proxy').stat().st_size else '—'
            except (OSError,ValueError,KeyError):country='—'
            full=caption+' · '+profile_label(selected)+' · '+country
            available=min(960,self.scroll.viewport().width())-48
            width=max(100,(available-20)//3 if not self.compact else available)
            btn.setText(btn.fontMetrics().elidedText(full,Qt.TextElideMode.ElideRight,width))
            btn.setToolTip(full+' — выбрать профиль')
    def choose_route(self,base):
        if self.profile not in HOSTS:return
        try:
            ids=choices(base);current_id=selection(self.profile)[base]
            labels={self.profiles[p]:p for p in ids}
            edit='Открыть настройки выбранного профиля'
            value,ok=QInputDialog.getItem(self,'Профиль агента',KINDS[base],list(labels)+[edit],ids.index(current_id),False)
            if not ok:return
            if value==edit:self.go_profile(current_id);return
            set_selection(self.profile,base,labels[value])
            self.refresh_host_routes()
            self.message('Выбор сохранён. В Windows примените правила Sandboxie; запуск проверит их точное соответствие.')
        except (ValueError,OSError) as exc:self.message(str(exc))
    def pick_account(self):
        from codex_accounts import valid_home
        path=QFileDialog.getExistingDirectory(self,'Выберите локальный CODEX_HOME',self.account.text() or os.path.expanduser('~'))
        if path:
            home=valid_home(path)
            if home:self.account.setText(str(home))
            else:self.message('Каталог без доступного локального auth.json или содержит ссылки.')
    def detect_account(self):
        from codex_accounts import account_homes
        rows=[str(p) for p in account_homes()]
        if not rows:return self.message('Авторизация Codex не найдена. Выберите каталог вручную или оставьте поле пустым.')
        value,ok=QInputDialog.getItem(self,'CODEX_HOME','Локальный каталог авторизации',rows,0,False)
        if ok:self.account.setText(value)
    def apply_rules(self):
        if os.name!='nt':return
        if QMessageBox.question(self,'Правила Sandboxie','Обновить правила управляемых BubbleZip sandbox? Закройте все Bubble-клиенты; Windows запросит администратора.')==QMessageBox.StandardButton.Yes:self.start('rules')

    def pick_file(self,field):
        title='Выберите файл агента для Herdr' if field is self.agentcli else 'Выберите приложение'
        path,_=QFileDialog.getOpenFileName(self,title,field.text() or os.path.expanduser('~'))
        if path:
            field.setText(path)
            field.setCursorPosition(0)
    def detect(self, checked=False, *, cli=False):
        from discovery import discover, choose
        field=self.agentcli if cli else self.client
        if not field.isEnabled():return
        default='' if cli else (client_path(self.profile))
        if self.profile_type=='claude':
            try:default=str(executable(self.profile,discover=True) if cli else desktop_executable(discover=True,profile=self.profile))
            except OSError:default=''
        paths=discover(self.profile_type,cli,(field.text(),default))
        if os.name=='nt':
            from platform_discovery import aliases
            paths=sorted(set(paths+aliases(self.profile_type,cli)),key=str.casefold)
        if not paths:
            return self.message('Ничего не найдено. Укажите файл через «Выбрать…».')
        choose(field,paths)

    def config(self):
        if self.profile=='t3':return {'client':self.client.text().strip()} if self.client.text().strip() else {}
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
        if self.profile_type=='chatgpt' and self.account.text().strip():cfg['codex_home']=self.account.text().strip()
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
        self.job.start(str(python),['-B',str(ROOT/'connection.py')])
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
        self.account.setText(cfg.get('codex_home','') if self.profile_type=='chatgpt' else '')
        self.picker.restore(line,menu)
    def update_country(self):
        if self.profile=='t3':return
        line=self.picker.line()
        self.country.setText(self.base['country'] if line and line==self.saved_line else '')
    def dirty(self):
        if self.profile=='t3':return self.config()!=self.base
        return (self.config()!=self.base or self.picker.line()!=self.saved_line
                or self.picker.snapshot()!=self.saved_menu)
    def select(self,index):
        if self.profile:
            self.drafts[self.profile]=(self.config(),self.proxy.text(),self.picker.snapshot())
        self.profile=self.selector.itemData(index)
        if not self.profile:return
        self.clirow.setVisible(self.profile_type in ('antigravity','chatgpt','claude'))
        self.pathlabel.setText('Путь к '+('Claude Desktop' if self.profile_type=='claude' else KINDS.get(self.profile_type,self.selector.currentText())))
        self.accountrow.setVisible(self.profile_type=='chatgpt')
        self.clilabel.setText('Путь к CLI '+KINDS.get(self.profile_type,self.selector.currentText()))
        self.clilabel.setToolTip({'antigravity':'Исполняемый файл agy','chatgpt':'Исполняемый файл codex','claude':'Исполняемый файл claude'}.get(self.profile_type,''))
        self.desktopbtn.setVisible(self.profile_type=='claude')
        host=self.profile in HOSTS
        local=self.profile=='t3'
        self.routes.setVisible(host)
        self.netbox.setVisible(not local)
        self.savebtn.setText('Сохранить путь' if local else 'Сохранить и применить')
        if host:
            self.refresh_host_routes()
            self.hint.setText('Выберите отдельные профили агентов. T3 не имеет собственного прокси; доступ только к выбранным брокерам.' if local else 'Выберите агента выше. Встроенные запросы идут через профиль приложения.')
        else:
            command={'chatgpt':'codex','antigravity':'agy','claude':'claude code'}[self.profile_type]
            self.hint.setText('Herdr и T3 через Bubble используют этот профиль '+command+', если выбран и настроен.')
        self.state,self.unit=profile_paths(self.profile)
        self.secret=self.state/'proxy'
        self.base=read(self.state)
        if local:
            self.base=({'client':self.base['client']} if self.base.get('client') else {})
            self.saved_line='';self.saved_menu=None
            draft=self.drafts.get(self.profile,(self.base,'',None))[0]
            self.client.setText(draft.get('client',''));self.agentcli.clear();self.account.clear()
            self.russian.hide();self.launchbtn.setText('Открыть T3 Code')
            self.refresh();self.message('Локальный T3. Сохраните путь и примените правила Sandboxie. Нативный запуск экспериментальный.')
            return
        # Older panels discovered the client without saving its path.
        if self.profile in CLIENTS and 'client' not in self.base and ((self.state/'settings.json').is_file() or self.secret.is_file()):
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
        self.launchbtn.setText('Открыть '+KINDS.get(self.profile_type,self.selector.currentText())+(' CLI' if self.profile_type=='claude' else ''))
        self.refresh()
        self.message('Изменения не сохранены.' if self.dirty() else
                     'Проверка страны перед каждым запуском.' if self.secret.exists() else 'Для этого профиля пока нет прокси.')
    def copy_profile(self):
        choices={label:name for name,label in self.profiles.items()
                 if name!='t3' and name!=self.profile and (profile_paths(name)[0]/'proxy').is_file()}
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
        cfg.pop('codex_home',None)
        if self.profile_type=='chatgpt' and self.account.text().strip():cfg['codex_home']=self.account.text().strip()
        if self.profile_type=='claude':
            cfg['desktop_client']=self.client.text()
            cfg['client']=self.agentcli.text()
            cfg.pop('agent_cli',None)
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
        if self.job.state()!=QProcess.ProcessState.NotRunning:
            event.ignore()
            return
        QApplication.quit()
    def engine_status(self):
        if self.engine_button is None or self.job.state() != QProcess.ProcessState.NotRunning:
            return
        from engine_control import automatic, state
        try:
            self.autostart.setChecked(automatic())
            status = state()
        except OSError as exc:
            self.message('Служба BubbleZip недоступна. '+str(exc))
            status = 0
        self.autostart.setEnabled(status in (1, 4))
        self.engine_button.setEnabled(status in (1, 4))
        captions = {1:'Запустить Bubble', 4:'Завершить Bubble', 0:'Служба недоступна'}
        self.engine_button.setText(captions.get(status, 'Ожидание службы…'))

    def change_autostart(self, checked):
        self.start('engine-auto' if checked else 'engine-manual')

    def toggle_engine(self):
        from engine_control import state
        try:
            status = state()
        except OSError as exc:
            return self.message(str(exc))
        if status == 1:
            return self.start('engine-start')
        if status != 4:
            return self.engine_status()
        answer = QMessageBox.question(self, 'Завершить Bubble?',
            'Все приложения и агенты в песочницах BubbleZip будут принудительно закрыты. '
            'Несохранённые изменения могут потеряться. Затем будут остановлены прокси и служба BubbleZip.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.start('engine-stop')

    def refresh(self):
        self.engine_status()
        if self.profile=='t3':
            self.status.setText('● T3 запущен' if running('t3') else '○ T3 не запущен • без собственного прокси')
            return
        active=current(self.unit)
        status='●  Локальный прокси запущен' if active else '○  Прокси профиля не активен'
        self.status.setText(status+'    /    '+(self.base['country'] if self.saved_line else 'Нет прокси'))
        self.status.setStyleSheet('color:'+('#6be4c6' if active else '#ffcb87'))
    def message(self,msg):
        if self.journal:self.journal.add(f'[{self.profile}] {msg}')
        self.note.setText(msg)
    def save(self):
        if self.journal:
            self.journal.add(f'[{self.profile}] Нажата кнопка сохранения. Проверка настроек.')
        import updater
        if updater.updating():return self.message('Идёт установка обновления.')
        cfg=self.config()
        if self.profile=='t3':
            if not cfg.get('client'):return self.message('Выберите путь к T3 Code Desktop.')
            return self.start('save-host',cfg)
        try:
            validate(cfg)
            if cfg.get('codex_home'):
                from codex_accounts import valid_home
                if not valid_home(cfg['codex_home']):raise ValueError('Недоступная авторизация Codex.')
            if self.profile not in CLIENTS:
                if not cfg.get('client' if self.profile_type=='claude' else 'agent_cli'):raise ValueError('Выберите отдельный CLI профиля.')
                if self.profile_type!='claude' and not cfg.get('client'):raise ValueError('Выберите отдельный путь приложения.')
            agent=cfg.get('agent_cli')
            if agent and not (os.path.isabs(agent) and os.path.isfile(agent) and
                              (agent.lower().endswith('.exe') if os.name=='nt' else os.access(agent,os.X_OK))):
                raise ValueError('Укажите исполняемый файл агента или очистите поле для автопоиска.')
            path=cfg.get('client')
            if self.profile_type=='claude' and path and valid_desktop(path):raise ValueError('Выберите CLI Claude, а не Desktop.')
            if self.profile_type=='claude' and cfg.get('desktop_client') and not valid_desktop(cfg['desktop_client'],path):
                raise ValueError('Укажите отдельный исполняемый файл Claude Desktop, не Claude CLI.')
            if path and not (os.path.isabs(path) and os.path.isfile(path) and path.lower().endswith('.exe')):
                raise ValueError('Укажите путь к EXE.')
            line=self.picker.line()
            if self.picker.items and not line:
                raise ValueError('Выберите сервер из списка.')
            if line:line=proxy_line(line)
            else:raise ValueError('Вставьте адрес прокси или ссылку VLESS.')
            if os.name != "nt" and running(self.unit):
                raise ValueError('Закройте '+self.selector.currentText()+' перед изменением настроек.')
            self.start('save',{'line':line,'config':cfg})
        except ValueError as e:self.message(str(e))
        except (OSError,subprocess.TimeoutExpired):self.message('Не удалось сохранить настройки. Проверьте доступ к службе.')
    def ready(self):
        if self.job.state()!=QProcess.ProcessState.NotRunning:return False
        if self.profile=='t3':
            if not self.base.get('client') or self.dirty():self.message('Сначала сохраните путь к T3.');return False
            return True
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
            self.start('check-host' if self.profile=='t3' else 'check')
    def launch(self):
        if self.ready():
            if self.profile=='t3':return self.start('launch-host')
            field=self.agentcli if self.profile_type=='claude' else self.client
            if not field.text() and not client_path(self.profile):
                self.present()
                self.message('Приложение не найдено. Проверьте установку.')
                return
            self.start('launch')
    def launch_desktop(self):
        if self.profile_type!='claude' or not self.ready():return
        try:desktop_executable(profile=self.profile)
        except OSError:
            self.present()
            return self.message('Claude Desktop не найден. Укажите отдельный путь к приложению и сохраните настройки.')
        self.start('launch-desktop')
    def start(self,kind,draft=None):
        self.kind=kind
        if self.engine_button is not None:
            self.autostart.setEnabled(False)
        self.message({'engine-auto':'Включаем автозапуск…','engine-manual':'Отключаем автозапуск…',
                      'engine-stop':'Закрываем сеансы перед остановкой службы…','engine-start':'Запускаем службу…',
                      'appearance':'Обновляем перевод…','check':'Проверяем страну и прямые соединения…','launch':'Запрашиваем запуск через Bubble…','launch-desktop':'Запрашиваем запуск Claude Desktop через Bubble…','save':'Применяем настройки…','save-host':'Сохраняем путь T3…','launch-host':'Запрашиваем изолированный запуск T3…','check-host':'Проверяем локальный T3…','rules':'Применяем правила Sandboxie…'}[kind])
        for b in self.findChildren(QPushButton):b.setEnabled(False)
        self.selector.setEnabled(False)
        for w in (self.country,self.zone,self.lang,self.proxy,self.picker,self.doh,self.client,self.agentcli,self.russian,self.account):w.setEnabled(False)
        self.job.start(str(python),['-B',str(ROOT/'actions.py'),kind,self.profile,'ru' if self.profile=='antigravity' and self.russian.isChecked() else 'original'])
        if draft:
            self.job.write(json.dumps(draft).encode())
            self.job.closeWriteChannel()
    def finished(self,code,*args):
        if self.journal:
            self.journal.add(f'[{self.profile}] {self.kind}: код {code}')
            if code and self.kind in ('save','save-host'):
                from diagnostics import record_snapshot
                if self.job.error() != QProcess.ProcessError.UnknownError:
                    self.journal.add(self.job.errorString())
                record_snapshot(self.journal.add)
            if code and self.kind!='nodes':
                self.journal.add(bytes(self.job.readAllStandardError()).decode('utf-8','replace'))
        if self.kind=='nodes':
            self.node_timer.stop()
            self.kind=''
            self.setEnabled(True)
            data=bytes(self.job.readAllStandardOutput())
            self.message(self.picker.received(data,code))
            return
        self.selector.setEnabled(True)
        for w in (self.country,self.zone,self.lang,self.proxy,self.picker,self.doh,self.client,self.agentcli,self.russian,self.account):w.setEnabled(True)
        for b in self.findChildren(QPushButton):b.setEnabled(True)
        cache_error=False
        if self.kind=='save-host' and not code and self.profile=='t3':
            cfg=read(self.state);self.base={'client':cfg['client']};self.drafts.pop(self.profile,None)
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
        elif self.kind == 'engine-stop':
            QApplication.quit()

if __name__=='__main__':
    os.umask(0o077)
    import updater
    if updater.updating():sys.exit(1)
    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    DATA.mkdir(parents=True,exist_ok=True)
    icon=QIcon(str(ROOT/'icon.svg'))
    lock=QLockFile(str(DATA/'panel.lock'))
    if not lock.tryLock(100):
        conn=QLocalSocket()
        conn.connectToServer('BubbleZipPanel')
        conn.waitForConnected(1000)
        sys.exit()
    server=QLocalServer()
    server.listen('BubbleZipPanel')
    panel=Panel()
    updater.start(panel,app)
    def reopen():
        import updater
        if not updater.updating():updater.start_check()
        server.nextPendingConnection().deleteLater()
        panel.present()
    server.newConnection.connect(reopen)
    panel.present()
    sys.exit(app.exec())
