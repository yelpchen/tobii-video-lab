from PySide6.QtWidgets import QApplication,QMainWindow,QStackedWidget,QMessageBox
from PySide6.QtCore import QTimer,QSize
from PySide6.QtGui import QCursor,QShortcut,QKeySequence,QIcon
from ..settings import ICON
from .widgets.presentation import Presentation
from .common import box,card,col,label,button
from .device_page import DevicePage
from .heatmap_page import HeatmapPage
from .export_page import ExportPage
from .analysis_page import AnalysisPage
from .experiment_page import ExperimentPage
from ..backends.mock_backend import MockGazeBackend
from ..backends.tobii_stream_engine import TobiiStreamEngineBackend


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        icon = QIcon(str(ICON))
        QApplication.setWindowIcon(icon)
        self.setWindowIcon(icon)
        self.setWindowTitle("TobiiVideoLab")
        self.resize(1280,820)
        self.backend=self.calibration=None
        self.locked=False
        self.stack=QStackedWidget()
        self.device=DevicePage(self)
        self.experiment=ExperimentPage(self)
        self.replay=HeatmapPage(self)
        self.export=ExportPage(self)
        self.analysis=AnalysisPage(self)
        self.pages=[("设备检查",self.device),("实验采集",self.experiment),("回放与热图",self.replay),("视频合成",self.export),("科研分析",self.analysis)]
        self.buttons=[]
        for i,(name,page) in enumerate(self.pages):
            self.stack.addWidget(page)
            b=button(f"0{i+1}    {name}",lambda i=i:self.goto(i))
            b.setCheckable(True)
            self.buttons.append(b)
        self.title=label("","title")
        self.state=label("连接中…","muted")
        mark = label("")
        mark.setPixmap(icon.pixmap(QSize(40, 40), self.devicePixelRatioF()))
        brand = box(mark, col(label("TobiiVideoLab","logo"),label("眼动实验工作台","muted"),gap=2),gap=8)
        nav=card(brand,label(""),*self.buttons,1,
                 label("VIDEO  /  GAZE    0.1.2"),width=202)
        nav.setObjectName("nav")
        host=QStackedWidget()
        self.setCentralWidget(host)
        host.addWidget(box(nav,(col(box(self.title,1,self.state,margin=9),(self.stack,1),margin=16),1),gap=0))
        self.presentation=Presentation(self)
        host.addWidget(self.presentation)
        self.fullscreen_key=QShortcut(QKeySequence("F11"),self)
        self.fullscreen_key.setAutoRepeat(False)
        self.fullscreen_key.activated.connect(self.toggle_fullscreen)
        for page in (self.experiment,self.replay):
            page.canvas.fullscreen_requested.connect(self.toggle_fullscreen)
        self.goto(0)
        self.connect_backend()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(30)
        QTimer.singleShot(100,self.experiment.recover)

    def toggle_fullscreen(self):
        if self.presentation.page:
            self.presentation.leave()
            return
        page=self.stack.currentWidget()
        if page in (self.experiment,self.replay):
            self.presentation.enter(page)

    def warn(self,text):
        QMessageBox.warning(self,"TobiiVideoLab",str(text))

    def goto(self,i):
        self.presentation.leave()
        if i!=2:
            self.replay.p.pause()
        if i in (2,3,4) and hasattr(self,"pending_run"):
            run=self.pending_run
            del self.pending_run
            self.replay.dataset(run.root,run.id)
        if i==4:
            self.analysis.load()
        if i==3:
            self.export.preview()
        if i!=1:
            self.experiment.p.pause()
        for j,b in enumerate(self.buttons):
            b.setChecked(i==j)
        self.title.setText(self.pages[i][0])
        self.stack.setCurrentIndex(i)

    def lock_nav(self,locked):
        self.locked=locked
        for b in self.buttons:
            b.setEnabled(not locked)

    def connect_backend(self):
        if self.backend:
            self.backend.stop()
        self.calibration=None
        self.device.monitor.points.clear()
        self.device.history.values.clear()
        self.device.summary.setText("依次注视全屏目标，按 Esc 退出。验证不会写入设备。")
        mode=self.device.mode.currentIndex()
        self.backend=(TobiiStreamEngineBackend() if mode==2 else
                      MockGazeBackend("mouse" if mode else "synthetic")).start()
        self.device.details.setText("正在连接…")
        self.reported=False

    def available(self):
        return self.backend.ready.is_set() and not self.backend.error

    def screen_size(self):
        geo=self.screen().geometry()
        return tuple(round(s*self.screen().devicePixelRatio()) for s in (geo.width(),geo.height()))

    def tick(self):
        b=self.backend
        if isinstance(b,MockGazeBackend):
            pos=QCursor.pos()-self.screen().geometry().topLeft()
            b.mouse=(pos.x()/self.screen().geometry().width(),pos.y()/self.screen().geometry().height())
        if self.available():
            info=b.info
            name=info.get("Mode",info["ManufacturersModelName"])
            self.state.setText(f"●   {name}     {getattr(b,'hz',0):.1f} Hz     有效 {b.valid/max(1,b.count):.1%}")
            last=b.last.get("gaze")
            presence={0:"未知",1:"离开",2:"在场"}.get(last.presence if last else 0,"未知")
            self.device.details.setText(f"{presence}    {info['ManufacturersModelName']}   /   {info['DeviceSerialNumber']}    "
                f"屏幕 {self.screen_size()[0]} × {self.screen_size()[1]} px    瞳孔直径 {info['PupilDiameter']}")
            if self.stack.currentIndex()==0:
                self.device.update_data(b)
        elif b.error:
            self.state.setText("设备连接失败，请检查 USB 或选择 Mock")
            self.device.details.setText(b.error)
        if self.stack.currentIndex()==1:
            self.experiment.tick(b)
        if b.error and not self.reported:
            self.reported=True
            self.warn(b.error+"\n请检查 Tobii Experience，或切换到 Mock。")

    def saved(self,run,meta):
        self.pending_run=run
        QMessageBox.information(self,"录制完成 · 数据校验通过",
            f"{run.id.prefix}\n{meta['Rows']} 个样本    {meta.get('SamplingFrequency') or 0:.2f} Hz"
            f"    有效率 {meta.get('ValidRatio',0):.1%}\n{run.folder}")

    def closeEvent(self,e):
        if self.locked:
            e.ignore()
            if self.experiment.rec and QMessageBox.question(self,"结束实验","结束并保存录制？")==QMessageBox.Yes:
                self.experiment.finish(self.experiment.p.position()/1000)
            return
        self.timer.stop()
        self.experiment.p.stop()
        self.backend.stop()
        super().closeEvent(e)
