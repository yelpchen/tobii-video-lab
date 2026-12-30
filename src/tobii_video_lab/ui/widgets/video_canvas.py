from PySide6.QtCore import QRectF,Qt,QPointF,Signal,QUrl
from PySide6.QtGui import QPainter,QPen,QColor,QImage
from PySide6.QtWidgets import QWidget
from PySide6.QtMultimedia import QMediaPlayer,QVideoSink,QAudioOutput
from ...core.coords import letterbox


class VideoCanvas(QWidget):
    fullscreen_requested = Signal()
    frame = Signal(float)
    clicked = Signal(float,float)
    def __init__(self):
        super().__init__()
        self.setMinimumSize(320,180)
        self.setFocusPolicy(Qt.StrongFocus)
        self.image = QImage()
        self.size_px = (16,9)
        self.gaze = None
        self.overlay = None
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(.6)
        self.sink = QVideoSink(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.receive)
        self.frames = 0

    def load(self,path,size):
        self.size_px = size
        self.frames = 0
        self.image = QImage()
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.update()

    def receive(self,frame):
        if frame.isValid():
            image = frame.toImage()
            if image.isNull():
                return
            self.image = image
            self.frames += 1
            self.frame.emit(frame.startTime()/1e6 if frame.startTime() >= 0 else self.player.position()/1000)
            self.update()

    def bounds(self):
        return letterbox((0,0,self.width(),self.height()),self.size_px)

    def physical(self):
        screen = self.screen()
        ratio = screen.devicePixelRatio()
        origin = self.mapToGlobal(self.rect().topLeft())-screen.geometry().topLeft()
        x,y,w,h = self.bounds()
        return tuple(i*ratio for i in (origin.x()+x,origin.y()+y,w,h))

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.fullscreen_requested.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self,event):
        x,y,w,h = self.bounds()
        u,v = (event.position().x()-x)/w,(event.position().y()-y)/h
        if 0 <= u < 1 and 0 <= v < 1:
            self.clicked.emit(u*self.size_px[0],v*self.size_px[1])

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),Qt.black if self.window().isFullScreen() else QColor("#101d2e"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        dest = QRectF(*self.bounds())
        if self.image.isNull():
            p.setPen(QColor("#adbdcf"))
            p.drawText(self.rect(),Qt.AlignCenter,"选择视频后在此预览")
        else:
            p.drawImage(dest,self.image)
        if self.overlay:
            self.overlay(p,dest)
        if self.gaze:
            p.setPen(QPen(QColor("white"),2))
            p.setBrush(QColor(255,70,73,185))
            p.drawEllipse(QPointF(*self.gaze),10,10)
        p.end()
