"""Full-screen host for the live video canvas. The player and sink stay connected."""
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget, QFrame, QHBoxLayout, QVBoxLayout, QSlider
from ..common import button, label


class Presentation(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_owner = window
        self.page = None
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.bar = QFrame(self)
        self.bar.setObjectName("transport")
        self.bar.setStyleSheet("""
            QFrame#transport {background:#152639;border-radius:9px;}
            QFrame#transport QLabel {color:white;}
            QFrame#transport QPushButton {background:#28405a;color:white;border:0;}
            QFrame#transport QPushButton:hover {background:#087f78;}
        """)
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(14, 9, 14, 9)
        self.time = label("")
        self.seek = QSlider(Qt.Horizontal)
        self.seek.sliderReleased.connect(lambda: self.seek_to(self.seek.value()))
        self.seek.actionTriggered.connect(lambda _: self.seek_to(self.seek.sliderPosition())
                                          if not self.seek.isSliderDown() else None)
        self.play = button("播放", lambda: self.page.toggle())
        self.record = button("开始录制  R", self.toggle_recording)
        self.mark = button("开始标记  S", self.toggle_marker)
        for widget in (self.play, self.time, self.seek, self.record, self.mark,
                       button("退出全屏  Esc", self.leave)):
            row.addWidget(widget, int(widget is self.seek))
        self.bar.hide()
        self.fade = QTimer(self, singleShot=True, interval=1800)
        self.fade.timeout.connect(self.hide_controls)
        self.refresh = QTimer(self, interval=120)
        self.refresh.timeout.connect(self.sync)
        actions = {
            "Esc": self.leave, "Space": lambda: self.page.toggle(),
            "Left": lambda: self.seek_to(self.page.p.position()-5000),
            "Right": lambda: self.seek_to(self.page.p.position()+5000),
            "R": self.toggle_recording, "S": lambda: self.marker(True),
            "E": lambda: self.marker(False),
            "I": lambda: self.select_time(True), "O": lambda: self.select_time(False),
        }
        for key, action in actions.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(action)

    @property
    def acquiring(self):
        return self.page is self.window_owner.experiment

    def enter(self, page):
        if self.page or not page.isEnabled() or page.p.source().isEmpty():
            return
        owner = self.window_owner
        self.page = page
        self.was_maximized = owner.isMaximized()
        canvas = page.canvas
        self.original = canvas.parentWidget().layout()
        self.index = self.original.indexOf(canvas)
        self.stretch = self.original.stretch(self.index)
        self.original.removeWidget(canvas)
        self.layout_box.addWidget(canvas)
        self.record.setVisible(self.acquiring)
        self.mark.setVisible(self.acquiring)
        self.bar.raise_()
        owner.centralWidget().setCurrentWidget(self)
        owner.showFullScreen()
        self.layout_box.activate()
        canvas.show()
        canvas.setMouseTracking(True)
        canvas.installEventFilter(self)
        canvas.setFocus(Qt.OtherFocusReason)
        canvas.setCursor(Qt.BlankCursor)
        self.refresh.start()
        if self.acquiring:
            page.sync_rect()

    def leave(self):
        if not self.page:
            return
        page, self.page = self.page, None
        owner = self.window_owner
        self.fade.stop()
        self.refresh.stop()
        self.bar.hide()
        canvas = page.canvas
        canvas.removeEventFilter(self)
        canvas.setMouseTracking(False)
        canvas.unsetCursor()
        self.layout_box.removeWidget(canvas)
        self.original.insertWidget(self.index, canvas, self.stretch)
        owner.centralWidget().setCurrentIndex(0)
        if self.was_maximized:
            owner.showMaximized()
        else:
            owner.showNormal()
        self.original.activate()
        canvas.show()
        canvas.setFocus(Qt.OtherFocusReason)
        if page is owner.experiment:
            page.sync_rect()

    def eventFilter(self, obj, event):
        if self.page and event.type() == QEvent.MouseMove:
            obj.unsetCursor()
            if event.position().y() >= self.height()-100:
                self.sync()
                self.bar.show()
            self.fade.start()
        return False

    def hide_controls(self):
        if self.page and not self.seek.isSliderDown() and not self.bar.underMouse():
            self.bar.hide()
            self.page.canvas.setCursor(Qt.BlankCursor)
        elif self.page:
            self.fade.start()

    def sync(self):
        if not self.page:
            return
        p = self.page.p
        self.play.setText("暂停" if p.isPlaying() else "播放")
        self.time.setText(f"{p.position()/1000:.1f} / {p.duration()/1000:.1f} s")
        if not self.seek.isSliderDown():
            self.seek.setRange(0, p.duration())
            self.seek.setValue(p.position())
        if self.acquiring:
            rec = self.page.rec
            self.record.setText("● 停止录制  R" if rec else "开始录制  R")
            self.record.setEnabled(self.page.record.isEnabled())
            self.mark.setEnabled(bool(rec))
            self.mark.setText("结束标记  E" if rec and rec.segments.active else "开始标记  S")
        width = min(1120, self.width()-24)
        height = self.bar.sizeHint().height()
        self.bar.setGeometry((self.width()-width)//2, self.height()-height-16, width, height)

    def seek_to(self, ms):
        if self.page:
            ms = max(0, min(self.page.p.duration(), ms))
            if self.acquiring:
                self.page.seek(ms)
            else:
                self.page.p.setPosition(ms)

    def toggle_recording(self):
        if self.acquiring and self.page.record.isEnabled():
            self.page.record_toggle()

    def toggle_marker(self):
        if self.acquiring:
            self.page.mark()

    def marker(self, start):
        if self.acquiring:
            self.page.shortcut(start)

    def select_time(self, start):
        if self.page is self.window_owner.replay:
            self.page.set_time(self.page.a if start else self.page.b)
