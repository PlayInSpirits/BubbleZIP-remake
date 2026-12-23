"""Qt geometry regression with no network, agents, or real profiles."""
import unittest
from test_panel_profiles import UITests as Base, app, gui
from PyQt6.QtWidgets import QLabel,QPushButton,QLineEdit,QComboBox,QCheckBox
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QFontMetrics

class ResponsiveLayout(unittest.TestCase):
    setUp=Base.setUp
    select=Base.select
    def assert_geometry(self,p):
        content=p.content
        self.assertLessEqual(content.width(),p.scroll.viewport().width())
        self.assertEqual(p.scroll.horizontalScrollBar().maximum(),0)
        widgets=[]
        for w in content.findChildren(gui.QWidget):
            if not isinstance(w,(QLabel,QPushButton,QLineEdit,QComboBox,QCheckBox)) or not w.isVisibleTo(content):continue
            if isinstance(w,QLineEdit) and isinstance(w.parentWidget(),QComboBox):continue
            if isinstance(w,QLabel) and not w.text():continue
            r=w.geometry(); r.moveTopLeft(w.mapTo(content,QPoint(0,0)))
            self.assertTrue(content.rect().contains(r),f'{w.metaObject().className()} {getattr(w,"text",lambda:"")()} {r}')
            if isinstance(w,(QPushButton,QLineEdit,QComboBox)):
                self.assertGreaterEqual(r.height(),w.minimumSizeHint().height(),f'{w.metaObject().className()} clipped {r}')
            if isinstance(w,(QPushButton,QCheckBox)):
                self.assertGreaterEqual(r.width(),w.minimumSizeHint().width(),f'clipped {w.text()} {r}')
            if isinstance(w,QLabel) and w.wordWrap():
                self.assertGreaterEqual(r.height(),w.heightForWidth(r.width()),f'wrapped label clipped: {w.text()}')
            for previous,rect in widgets:
                self.assertFalse(r.intersects(rect),f'{type(w).__name__} {r} overlaps {type(previous).__name__} {rect}')
            widgets.append((w,r))
    def test_all_profiles_at_all_sizes(self):
        p=self.panel
        for profile in gui.PANEL_PROFILES.values():
            self.select(profile)
            if profile=='Antigravity':
                p.picker.restore('',('https://example.invalid/list',[('Название '+ 'сервера '*20,'socks5://example.invalid:1')],'socks5://example.invalid:1'))
            p.message('Длинное диагностическое сообщение. Проверьте путь к приложению и сохраните настройки. '*3)
            for width,height in [(360,260),(390,640),(480,640),(540,720),(580,720),(600,724),(1024,600),(1920,1080),(480,640)]:
                with self.subTest(profile=profile,width=width,height=height):
                    p.resize(width,height);app.processEvents();app.processEvents()
                    self.assertEqual((p.width(),p.height()),(width,height))
                    self.assert_geometry(p)
                    scroll=p.scroll.verticalScrollBar()
                    scroll.setValue(scroll.maximum());app.processEvents()
                    self.assertTrue(p.scroll.viewport().rect().intersects(p.hint.geometry().translated(p.hint.parentWidget().mapTo(p.scroll.viewport(),QPoint(0,0)))))
                    scroll.setValue(0)
    def test_integrated_dropdown_arrows_open_lists(self):
        from PyQt6.QtTest import QTest
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QStyle,QStyleOptionComboBox
        p=self.panel;self.select('Antigravity');p.resize(600,724);app.processEvents()
        p.picker.restore('',('https://example.invalid/list',[('Test one','socks5://example.invalid:1'),('Test two','socks5://example.invalid:2')],'socks5://example.invalid:1'))
        for combo in (p.selector,p.doh,p.zone,p.lang,p.picker.combo):
            with self.subTest(combo=combo.objectName() or combo.currentText()):
                p.scroll.ensureWidgetVisible(combo);app.processEvents()
                opt=QStyleOptionComboBox();combo.initStyleOption(opt)
                arrow=combo.style().subControlRect(QStyle.ComplexControl.CC_ComboBox,opt,QStyle.SubControl.SC_ComboBoxArrow,combo)
                self.assertTrue(combo.rect().contains(arrow));self.assertGreaterEqual(arrow.width(),24)
                QTest.mouseClick(combo,Qt.MouseButton.LeftButton,pos=arrow.center());app.processEvents()
                self.assertTrue(combo.view().isVisible(),'click target must open actual popup')
                combo.hidePopup();app.processEvents()

    def test_path_labels_align_with_search_fields(self):
        p=self.panel
        for profile in ('Antigravity','ChatGPT'):
            self.select(profile)
            for width in (600,900,1280):
                p.resize(width,724);app.processEvents()
                self.assertEqual(p.client.mapTo(p.content,QPoint(0,0)).x(),p.agentcli.mapTo(p.content,QPoint(0,0)).x())
                for label,field in ((p.pathlabel,p.client),(p.clilabel,p.agentcli)):
                    r=label.geometry();r.moveTopLeft(label.mapTo(p.content,QPoint(0,0)))
                    target=field.geometry();target.moveTopLeft(field.mapTo(p.content,QPoint(0,0)))
                    # At 600px the font metrics can require a stacked layout.
                    if width == 600 and p.path_compact:
                        self.assertLess(r.bottom(),target.top())
                        self.assertEqual(r.left(),target.left())
                    else:
                        self.assertLess(r.right(),target.left())
                        self.assertLessEqual(abs(r.center().y()-target.center().y()),2)
            p.resize(480,640);app.processEvents()
            self.assertLess(p.pathlabel.mapTo(p.content,QPoint(0,0)).y(),p.client.mapTo(p.content,QPoint(0,0)).y())

    def test_profile_names_and_full_search_placeholder(self):
        p=self.panel
        phrase='Выбор или автопоиск пути'
        for profile in gui.PANEL_PROFILES.values():
            self.select(profile)
            self.assertEqual(p.pathlabel.text(),'Путь к Claude Desktop' if profile=='Claude Code' else 'Путь к '+profile)
            self.assertEqual(p.client.placeholderText(),phrase)
            if profile in ('Antigravity','ChatGPT','Claude Code'):
                self.assertEqual(p.clilabel.text(),'Путь к CLI '+profile)
                self.assertEqual(p.agentcli.placeholderText(),phrase)
            for w in (360,480,545,580,600,900):
                p.resize(w,724);app.processEvents();app.processEvents()
                for field in (p.client,p.agentcli):
                    if field.isVisible(): self.assertGreaterEqual(field.width(),field.fontMetrics().horizontalAdvance(phrase)+24)

    def test_cli_hint_uses_selected_command(self):
        p=self.panel
        for profile,command in [('Antigravity','agy'),('Claude Code','claude code'),('ChatGPT','codex')]:
            self.select(profile)
            self.assertEqual(p.hint.text(),'Herdr и T3 Code, запущенные через Bubble, используют этот профиль '+command+', если он настроен')
            self.assertTrue(p.hint.wordWrap())

    def test_version_title(self):
        import updater
        self.assertEqual(updater.VERSION,'v1.7')
        self.assertEqual(self.panel.windowTitle(),'BubbleZip v1.7')

    def test_resize_preserves_input(self):
        p=self.panel;self.select('ChatGPT');p.client.setText('/test/длинный путь/codex');p.agentcli.setText('/test/codex-cli')
        for width in (360,900,450,600):
            p.resize(width,640);app.processEvents()
            self.assertEqual(p.client.text(),'/test/длинный путь/codex')
            self.assertEqual(p.agentcli.text(),'/test/codex-cli')

del Base
if __name__=='__main__':unittest.main()
