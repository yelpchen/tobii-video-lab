from pathlib import Path
import os
import numpy as np
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFileDialog,QInputDialog,QCheckBox,QSlider
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QImage,QPainter,QColor,QPen,QShortcut,QKeySequence
from PySide6.QtMultimedia import QMediaPlayer
from .common import box,col,label,card,button,combo,number,scroll,Job
from .widgets.video_canvas import VideoCanvas
from ..media.frame_cache import Track
from ..storage.bids_loader import find_runs
from ..analysis.heatmap import generate,MAPS


def qimage(frame):
    h,w=frame.shape[:2]
    return QImage(frame.data,w,h,frame.strides[0],QImage.Format_BGR888).copy()


def check(text,enabled=False):
    c=QCheckBox(text)
    c.setChecked(enabled)
    return c


class Ribbon(QWidget):
    def __init__(self,page):
        super().__init__()
        self.page=page
        self.setFixedHeight(28)
        self.setToolTip("绿色为有效样本，红色为无效样本，灰色为无数据。拖动选择时段。")
        self.start=None

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor("#dce5eb"))
        track=self.page.track
        if not track:
            return
        scale=self.width()/track.duration
        n=min(self.width(),300)
        count=np.histogram(track.t,bins=n,range=(0,track.duration))[0]
        good=np.histogram(track.data[track.data[:,3]==1,0],bins=n,range=(0,track.duration))[0]
        for i,value in enumerate(count):
            if value:
                r=good[i]/value
                p.fillRect(round(i*self.width()/n),5,int(self.width()/n)+1,18,QColor(int(208-181*r),int(73+91*r),98))
        p.setPen(QPen(QColor("#162a40"),1))
        for event in track.events:
            if event["video_time_s"]!="n/a":
                x=int(float(event["video_time_s"])*scale)
                p.drawLine(x,0,x,27)
        p.setPen(QPen(QColor("#ec951c"),3))
        p.drawRect(round(self.page.a.value()*scale),2,round((self.page.b.value()-self.page.a.value())*scale),23)

    def mousePressEvent(self,e):
        if self.page.track:
            self.start=e.position().x()/self.width()*self.page.track.duration

    def mouseMoveEvent(self,e):
        if self.start is not None:
            self.page.select(*sorted((self.start,e.position().x()/self.width()*self.page.track.duration)))

    def mouseReleaseEvent(self,e):
        self.start=None


class HeatmapPage(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.track=None
        self.canvas=VideoCanvas()
        self.p=self.canvas.player
        self.canvas.frame.connect(self.show_gaze)
        self.canvas.overlay=self.paint_trail
        self.position=0
        self.result=None
        self.show_point=check("注视点",True)
        self.trail=check("轨迹",True)
        self.rolling=check("滚动热图")
        self.slider=QSlider(Qt.Horizontal)
        self.p.positionChanged.connect(self.progress)
        self.slider.sliderMoved.connect(self.p.setPosition)
        self.slider.sliderReleased.connect(lambda:self.p.setPosition(self.slider.value()))
        self.time=label("0.00 s")
        self.a,self.b=number(),number()
        self.ribbon=Ribbon(self)
        self.a.valueChanged.connect(self.ribbon.update)
        self.b.valueChanged.connect(self.ribbon.update)
        self.segments=combo("整个视频")
        self.segments.activated.connect(self.interval)
        self.weight=combo("采样点密度","注视时长 · I-VT")
        from ..settings import defaults
        self.sigma=number(defaults()["heatmap"]["sigma_deg"],1000)
        self.unit=combo("°","px")
        self.unit.activated.connect(lambda i:self.sigma.setValue(30 if i else 1))
        self.bg=combo("中间帧","起始帧","结束帧","平均帧","关键帧","黑色","透明")
        self.cmap=combo(*MAPS)
        self.alpha=number(.7,1,.05)
        self.clip=number(.1,1,.05)
        self.scan=check("视线轨迹")
        self.contour=check("等高线")
        self.message=label("请载入采集记录","muted")
        self.message.setWordWrap(True)
        self.name=label("未选择记录")
        self.runbox=combo()
        self.runbox.activated.connect(self.load_index)
        self.preview=button("预览",lambda:self.generate(False))
        self.save=button("导出热力图",lambda:self.generate(True),"primary")
        side=scroll(col(card(label("时段   /   秒","section"),self.segments,
                  box(self.a,self.b),box(button("设为开始  I",lambda:self.set_time(self.a)),
                  button("设为结束  O",lambda:self.set_time(self.b)))),
                  card(label("热力图","section"),self.weight,box(label("带宽"),self.sigma,self.unit),
                       box(self.bg,self.cmap),box(label("透明度"),self.alpha),box(label("低值裁剪"),self.clip),
                       box(self.scan,self.contour),box(self.preview,self.save),self.message,
                       button("打开输出目录",self.open_folder)),1))
        side.setFixedWidth(313)
        layout=QVBoxLayout(self)
        layout.addWidget(box(button("载入数据集",self.choose),(self.runbox,1),self.name))
        layout.addWidget(box((col((self.canvas,1),self.ribbon,self.slider,box(button("播放 / 暂停",self.toggle),
                       self.time,1,self.show_point,self.trail,self.rolling,button("全屏 F11",app.toggle_fullscreen))),1),side),1)
        for key,spin in [("I",self.a),("O",self.b)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda spin=spin:self.set_time(spin))

    def open_folder(self):
        if self.track:
            folder=self.track.run.visual/"heatmaps"
            folder.mkdir(parents=True,exist_ok=True)
            os.startfile(folder)

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,"选择数据集根目录",self.app.experiment.root.text())
        if path:
            self.dataset(path)

    def dataset(self,root,selected=None):
        runs=list(find_runs(root))
        if not runs:
            self.app.warn("未发现已完成的采集记录")
            return
        self.runs=runs
        self.runbox.clear()
        self.runbox.addItems([r.id.prefix for r in runs])
        i=next((i for i,r in enumerate(runs) if r.id==selected),0)
        self.runbox.setCurrentIndex(i)
        self.load_index(i)

    def load_index(self,i):
        run=self.runs[i]
        self.p.stop()
        self.track=None
        try:
            try:
                track=Track(run)
            except FileNotFoundError as exc:
                path,_=QFileDialog.getOpenFileName(self,f"定位源视频 {exc}")
                if not path:
                    return
                track=Track(run,path)
        except Exception as exc:
            self.app.warn(str(exc))
            return
        self.track=track
        self.result=None
        self.canvas.load(track.path,track.size)
        self.name.setText(track.path.name[:32])
        self.canvas.image=qimage(track.frame(0))
        self.slider.setRange(0,round(track.duration*1000))
        self.segments.clear()
        self.segments.addItems(["整个视频"]+[s["segment_id"]+"   "+s["name"] for s in track.segments])
        self.a.setMaximum(track.duration)
        self.b.setMaximum(track.duration)
        self.interval(0)
        self.message.setText(f"{len(track.good)} 个有效屏内视频采样点")
        self.canvas.update()

    def interval(self,i):
        if not self.track:
            return
        if i:
            seg=self.track.segments[i-1]
            self.select(float(seg["start_s"]),float(seg["end_s"]))
        else:
            self.select(0,self.track.duration)
        self.p.setPosition(round(self.a.value()*1000))

    def select(self,a,b):
        self.a.setValue(a)
        self.b.setValue(b)
        self.ribbon.update()

    def set_time(self,spin):
        spin.setValue(self.p.position()/1000)

    def progress(self,pos):
        if not self.slider.isSliderDown():
            self.slider.setValue(pos)
        self.time.setText(f"{pos/1000:.2f} s")

    def toggle(self):
        self.result=None
        if self.p.playbackState()==QMediaPlayer.PlayingState:
            self.p.pause()
        elif self.track:
            self.p.play()

    def show_gaze(self,t):
        self.position=t
        self.result=None

    def paint_trail(self,p,dest):
        if not self.track or self.result is not None:
            return
        t=self.position
        points=self.track.span(t-1,t+.001)
        if not len(points):
            return
        if self.rolling.isChecked():
            from ..analysis.heatmap import density,blend
            size=(240,135)
            heat=density(size,points[:,1:3]*size/self.track.size,9)
            overlay=blend(np.zeros((135,240,3),np.uint8),heat)[1]
            p.drawImage(dest,QImage(overlay.data,240,135,240*4,QImage.Format_ARGB32))
        mapped=[QPointF(dest.x()+u*dest.width()/self.track.size[0],dest.y()+v*dest.height()/self.track.size[1])
                for _,u,v,*_ in points]
        if self.trail.isChecked():
            p.setPen(QPen(QColor("#ffbb4b"),2))
            for i in range(1,len(mapped)):
                if points[i,0]-points[i-1,0]<.08:
                    p.drawLine(mapped[i-1],mapped[i])
        if self.show_point.isChecked() and t-points[-1,0]<.06:
            p.setBrush(QColor("#f04355"))
            p.setPen(QPen(Qt.white,2))
            p.drawEllipse(mapped[-1],9,9)

    def generate(self,save):
        if not self.track:
            self.app.warn("请先载入采集记录")
            return
        self.p.pause()
        args=(self.track,self.a.value(),self.b.value(),self.sigma.value(),self.unit.currentText(),
              self.weight.currentIndex()==1,self.bg.currentText(),self.cmap.currentText(),
              self.alpha.value(),self.clip.value(),self.contour.isChecked(),self.scan.isChecked(),save,
              self.segments.currentText().split()[0] if self.segments.currentIndex()>0 else "manual")
        self.saving=save
        self.setEnabled(False)
        self.app.lock_nav(True)
        self.message.setText("正在计算…")
        self.job=Job(self)
        self.job.done.connect(self.done)
        self.job.failed.connect(self.error)
        self.job.start(lambda:generate(*args))

    def done(self,frame):
        self.setEnabled(True)
        self.app.lock_nav(False)
        self.result=frame
        self.canvas.image=qimage(frame)
        self.canvas.update()
        self.message.setText("已保存 PNG、透明叠加图、矩阵和 JSON" if self.saving else "预览已更新")

    def error(self,msg):
        self.setEnabled(True)
        self.app.lock_nav(False)
        self.message.setText(msg)
