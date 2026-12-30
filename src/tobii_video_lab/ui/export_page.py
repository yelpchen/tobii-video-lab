from threading import Event
import os
from PySide6.QtWidgets import QWidget,QVBoxLayout,QProgressBar,QMessageBox
from .common import box,col,label,card,button,number,Job,scroll
from .heatmap_page import check,qimage
from .widgets.video_canvas import VideoCanvas
from ..media.compositor import render,Layers,compose


class ExportPage(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.canvas=VideoCanvas()
        self.name=label("请在回放页载入视频","section")
        self.gaze=check("注视气泡",True)
        self.ripple=check("注视波纹",True)
        self.hud=check("显示时间、有效率和时段",True)
        self.trail=number(350,5000,50)
        self.heat=number(0,15,.5)
        self.selection=check("仅导出回放页选区")
        self.progress=QProgressBar()
        self.progress.setValue(0)
        self.status=label("H.264   /   yuv420p   /   AAC","muted")
        self.status.setWordWrap(True)
        self.start=button("合成 MP4",self.export,"primary")
        self.cancel=button("取消",lambda:self.stop.set())
        self.cancel.setEnabled(False)
        panel=scroll(col(card(label("叠加内容","section"),self.gaze,self.ripple,self.hud,
              box(label("尾迹  ms"),self.trail),box(label("热图窗口  s"),self.heat),
              label("设为 0 可关闭对应图层","muted"),self.selection,
              button("预览回放当前位置",self.preview)),card(label("导出进度","section"),
              self.progress,self.status,box(self.start,self.cancel),button("打开目录",self.open)),1))
        panel.setFixedWidth(312)
        layout=QVBoxLayout(self)
        layout.addWidget(box((col(self.name,(self.canvas,1)),1),panel))

    def options(self):
        return Layers(self.gaze.isChecked(),self.trail.value(),self.ripple.isChecked(),
                      self.heat.value(),self.hud.isChecked())

    def preview(self):
        page=self.app.replay
        track=page.track
        if track:
            self.name.setText(track.run.id.prefix+f"     {page.a.value():.2f} – {page.b.value():.2f} s")
            t=page.p.position()/1000
            self.canvas.image=qimage(render(track,track.frame(t),t,self.options()))
            self.canvas.size_px=track.size
            self.canvas.update()
        else:
            self.name.setText("请先在回放页载入数据集")

    def open(self):
        if self.app.replay.track:
            folder=self.app.replay.track.run.visual
            folder.mkdir(parents=True,exist_ok=True)
            os.startfile(folder)

    def export(self):
        page=self.app.replay
        track=page.track
        if not track:
            self.app.warn("请先在回放页载入数据集")
            return
        a,b=(page.a.value(),page.b.value()) if self.selection.isChecked() else (0,track.duration)
        suffix=f"_t{a:.3f}-{b:.3f}" if self.selection.isChecked() else ""
        path=track.run.visual/(track.run.id.prefix+suffix+"_desc-overlay_video.mp4")
        if path.exists() and QMessageBox.question(self,"覆盖导出","替换已有的合成视频？")!=QMessageBox.Yes:
            return
        self.stop=Event()
        options=self.options()
        self.job=Job(self)
        self.app.lock_nav(True)
        self.start.setEnabled(False)
        self.cancel.setEnabled(True)
        self.job.progress.connect(self.update_progress)
        self.job.failed.connect(self.failure)
        self.job.done.connect(self.complete)
        self.job.start(lambda:compose(track,path,a,b,options,self.job.progress.emit,self.stop))

    def update_progress(self,value,text):
        self.progress.setValue(value)
        self.status.setText(text)

    def failure(self,text):
        self.start.setEnabled(True)
        self.cancel.setEnabled(False)
        self.app.lock_nav(False)
        self.update_progress(0,text)

    def complete(self,path):
        self.failure("导出与校验完成")
        self.progress.setValue(100)
