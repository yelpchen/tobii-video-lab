from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFrame,
                               QLineEdit,QComboBox,QMessageBox,QDoubleSpinBox,QScrollArea)
from PySide6.QtCore import Qt,QObject,Signal
from threading import Thread
import traceback


def box(*items, vertical=False, margin=0, gap=10):
    w = QWidget()
    layout = (QVBoxLayout if vertical else QHBoxLayout)(w)
    layout.setContentsMargins(margin,margin,margin,margin)
    layout.setSpacing(gap)
    for item in items:
        if isinstance(item,int):
            layout.addStretch(item)
        elif isinstance(item,tuple):
            layout.addWidget(*item)
        else:
            layout.addWidget(item)
    return w


def col(*items, **kwargs):
    return box(*items,vertical=True,**kwargs)


def card(*items, width=None):
    f = QFrame()
    f.setObjectName("card")
    layout = QVBoxLayout(f)
    layout.setContentsMargins(18,18,18,18)
    layout.setSpacing(12)
    for w in items:
        if isinstance(w,int):
            layout.addStretch(w)
        else:
            layout.addWidget(w)
    if width:
        f.setFixedWidth(width)
    return f


def scroll(w):
    s = QScrollArea()
    s.setWidget(w)
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    return s


def label(text, style=""):
    l = QLabel(text)
    l.setObjectName(style)
    return l


def button(text, slot, style=""):
    b = QPushButton(text)
    b.setObjectName(style)
    b.clicked.connect(lambda checked=False: slot())
    b.setCursor(Qt.PointingHandCursor)
    return b


def combo(*items):
    c = QComboBox()
    c.addItems(items)
    return c


def number(value=0, high=1e6, step=.1):
    n = QDoubleSpinBox()
    n.setRange(0,high)
    n.setDecimals(3)
    n.setSingleStep(step)
    n.setValue(value)
    return n


class Job(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int,str)

    def start(self, target):
        def execute():
            try:
                self.done.emit(target())
            except Exception as exc:
                traceback.print_exc()
                self.failed.emit(str(exc))
        self.thread = Thread(target=execute,daemon=True)
        self.thread.start()


STYLE = """
QWidget { color:#20334b; font: 14px 'Microsoft YaHei UI'; }
QMainWindow, QScrollArea, QStackedWidget { background:#eff3f7; }
QFrame#card { background:white; border:1px solid #dae3ea; border-radius:12px; }
QFrame#nav { background:#12243a; }
QFrame#nav QLabel { color:#a5bcd0; }
QFrame#nav QLabel#logo { color:white; font: bold 19px 'Segoe UI'; }
QFrame#nav QPushButton { text-align:left; background:transparent; color:#d1dfed; padding:13px; border:none; }
QFrame#nav QPushButton:checked { color:white; background:#087f78; }
QFrame#nav QPushButton:hover { background:#25516a; }
QLabel#title { font-size:23px; font-weight:700; }
QLabel#section { font-size:16px; font-weight:700; }
QLabel#number { font: bold 26px 'Segoe UI'; color:#097d76; }
QLabel#muted { color:#647a90; font-size:13px; }
QLabel#rec { color:#cc3547; font-weight:700; }
QPushButton,QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox,QListWidget,QPlainTextEdit,QTableWidget {
 background:#fff; border:1px solid #cdd9e3; border-radius:6px; padding:7px 9px; }
QPushButton { font-weight:600; padding:8px 13px; }
QPushButton:hover { background:#edf9f8; border-color:#139389; }
QPushButton#primary { background:#097e76; color:white; border-color:#097e76; }
QPushButton#danger { background:#ce3c4d; color:white; border-color:#ce3c4d; }
QPushButton#mark { background:#f8bd56; color:#332a1c; border:none; font-size:16px; padding:13px; }
QPushButton:disabled { color:#90a2b2; background:#e3eaf0; border-color:#e3eaf0; }
QSlider::groove:horizontal { height:5px; background:#d7e3eb; border-radius:2px; }
QSlider::sub-page:horizontal { background:#11877e; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; border-radius:7px; background:#087e76; }
QProgressBar { border:1px solid #d9e3eb; border-radius:5px; text-align:center; }
QProgressBar::chunk { background:#4bbbae; }
"""
