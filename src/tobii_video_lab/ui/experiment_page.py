from pathlib import Path
from PySide6.QtCore import Qt,QSettings
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QFileDialog,QLineEdit,QSlider,QCheckBox,QListWidget,
                               QMessageBox,QInputDialog)
from PySide6.QtMultimedia import QMediaPlayer
from .common import box,col,label,card,button,scroll,Job
from .widgets.video_canvas import VideoCanvas
from ..core.clock import now
from ..core.coords import Geometry
from ..core.recorder import Recorder
from ..storage.bids_loader import Run,RunID
from ..storage.bids_writer import sha256,finalize


class ExperimentPage(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.rec=self.path=self.digest=None
        self.canvas=VideoCanvas()
        self.p=self.canvas.player
        self.p.mediaStatusChanged.connect(self.status)
        self.p.errorOccurred.connect(self.playback_error)
        self.canvas.frame.connect(self.frame)
        self.p.durationChanged.connect(self.duration)
        self.p.metaDataChanged.connect(self.metadata)
        self.p.positionChanged.connect(self.position)
        self.slider=QSlider(Qt.Horizontal)
        self.slider.sliderReleased.connect(lambda:self.seek(self.slider.value()))
        self.slider.actionTriggered.connect(lambda a:self.seek(self.slider.sliderPosition())
                                            if not self.slider.isSliderDown() else None)
        self.clock=label("0.00 / 0.00 s")
        self.play=button("播放 / 暂停", self.toggle)
        self.point=QCheckBox("显示注视点")
        self.name=label("未载入视频","muted")
        self.rec_status=label("未录制","rec")
        self.open=button("选择视频",self.choose)
        self.root=QLineEdit(QSettings().value("root",str(Path.home()/"TobiiData")))
        self.subject,self.session,self.task=[QLineEdit(s) for s in ("sub-01","ses-01","task-stim01")]
        self.person=[QLineEdit() for i in range(4)]
        for field,name in zip(self.person,["性别","年龄","疲劳程度","视力"]):
            field.setPlaceholderText(name+"（可选）")
        self.form=card(label("数据集","section"),box((self.root,1),button("浏览",self.directory)),
            label("被试   /   会话","muted"),box(self.subject,self.session),
            label("任务编号","muted"),self.task,box(*self.person[:2]),box(*self.person[2:]))
        self.record=button("开始录制",self.record_toggle,"primary")
        self.note=QLineEdit()
        self.note.setPlaceholderText("时段备注")
        self.mark_button=button("开始标记   S",self.mark,"mark")
        self.mark_button.setEnabled(False)
        self.list=QListWidget()
        self.list.setMinimumHeight(80)
        self.list.itemDoubleClicked.connect(self.rename)
        layout=QVBoxLayout(self)
        side=scroll(col(self.form,card(self.record,label("时段标记","section"),self.note,self.mark_button,
            label("双击时段可修改名称和备注","muted"),self.list),1))
        side.setFixedWidth(335)
        layout.addWidget(box((col(box(self.open,(self.name,1),self.rec_status), (self.canvas,1),
                   self.slider,box(self.play,self.clock,1,self.point)),1),side))
        for key, start in [("S",True),("E",False)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda start=start:self.shortcut(start))

    def shortcut(self,start):
        if self.rec and not self.note.hasFocus() and start != bool(self.rec.segments.active):
            self.mark()

    def directory(self):
        root=QFileDialog.getExistingDirectory(self,"数据集目录",self.root.text())
        if root:
            self.root.setText(root)
            self.recover()

    def recover(self):
        root=Path(self.root.text())
        files=list(root.glob("sub-*/ses-*/eyetrack/*.tsv.tmp"))
        if files and QMessageBox.question(self,"恢复采集",f"发现 {len(files)} 个未完成的文件。确认没有其他录制进程后恢复？")==QMessageBox.Yes:
            for f in files:
                try:
                    finalize(f,True)
                except Exception as exc:
                    self.app.warn(str(exc))

    def choose(self):
        file,_=QFileDialog.getOpenFileName(self,"选择视频","","视频 (*.mp4 *.mkv *.avi *.mov *.webm)")
        if file:
            self.load(Path(file))

    def load(self,path):
        self.path=path.resolve()
        self.name.setText(self.path.name[:44])
        self.digest=None
        self.open.setEnabled(False)
        self.job=Job(self)
        self.job.done.connect(self.hashed)
        self.job.failed.connect(self.load_error)
        self.job.start(lambda:sha256(self.path))
        self.canvas.load(self.path,(16,9))

    def load_error(self,error):
        self.open.setEnabled(True)
        self.app.warn(error)

    def hashed(self,digest):
        self.digest=digest
        self.open.setEnabled(True)

    def metadata(self):
        from PySide6.QtMultimedia import QMediaMetaData
        size=self.p.metaData().value(QMediaMetaData.Resolution)
        if size and size.isValid():
            self.canvas.size_px=(size.width(),size.height())

    def duration(self,ms):
        self.slider.setRange(0,ms)

    def position(self,ms):
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.clock.setText(f"{ms/1000:.2f} / {self.p.duration()/1000:.2f} s")

    def playback_error(self,*args):
        if self.rec:
            self.finish(self.p.position()/1000)
        self.app.warn(self.p.errorString())

    def status(self,status):
        if status==QMediaPlayer.EndOfMedia and self.rec:
            self.rec.event("video_end",self.p.duration()/1000)
            self.finish(self.p.duration()/1000)

    def frame(self,t):
        if self.rec and self.p.playbackState()==QMediaPlayer.PlayingState:
            self.rec.event("frame_changed",t,rect=self.canvas.physical())

    def toggle(self):
        if self.p.playbackState()==QMediaPlayer.PlayingState:
            self.p.pause()
            self.log_action("video_pause")
        else:
            self.log_action("video_resume")
            self.p.play()

    def log_action(self,action):
        if self.rec:
            self.rec.event(action,self.p.position()/1000,rect=self.canvas.physical())

    def seek(self,ms):
        if self.rec:
            self.rec.event("video_seek",ms/1000,ms/1000,rect=self.canvas.physical())
        self.p.setPosition(ms)

    def record_toggle(self):
        if self.rec:
            self.finish(self.p.position()/1000)
            return
        if not self.app.available() or not self.digest or not self.p.hasVideo():
            self.app.warn("请先连接设备并等待视频载入")
            return
        try:
            self.start()
        except Exception as exc:
            self.app.warn(str(exc))

    def start(self):
        from PySide6.QtMultimedia import QMediaMetaData
        b=self.app.backend
        md=self.p.metaData()
        size=md.value(QMediaMetaData.Resolution)
        fps=md.value(QMediaMetaData.VideoFrameRate)
        if not size or not fps:
            raise ValueError("视频分辨率或帧率不可用")
        self.canvas.size_px=(size.width(),size.height())
        meta=dict(filename=self.path.name,source=str(self.path),duration_s=self.p.duration()/1000,
                  width_px=size.width(),height_px=size.height(),fps=fps,
                  has_audio=self.p.hasAudio(),sha256=self.digest)
        area=b.info["DisplayAreaMm"]
        geo=Geometry(self.app.screen_size(),(area["width"],area["height"]),self.canvas.size_px,self.canvas.physical())
        rid=RunID(subject=self.subject.text(),session=self.session.text(),task=self.task.text())
        self.run=Run(self.root.text(),rid)
        if not self.root.text().strip():
            raise ValueError("请设置数据集路径")
        self.p.pause()
        self.p.setPosition(0)
        self.rec=Recorder(b,self.run,geo,meta,dict(zip(["Sex","Age","Tired","Vision"],
                          (w.text() for w in self.person))),self.app.calibration)
        QSettings().setValue("root",str(self.run.root))
        self.busy(True)
        self.list.clear()
        self.log_action("video_play")
        self.p.play()

    def busy(self,busy):
        self.form.setEnabled(not busy)
        self.app.lock_nav(busy)
        self.open.setEnabled(not busy)
        self.record.setText("停止录制" if busy else "开始录制")
        self.mark_button.setEnabled(busy)
        self.mark_button.setText("开始标记   S")

    def finish(self,t):
        self.p.pause()
        recorder,self.rec=self.rec,None
        self.rec_status.setText("正在校验…")
        self.record.setEnabled(False)
        self.mark_button.setEnabled(False)
        self.job=Job(self)
        self.job.done.connect(self.completed)
        self.job.failed.connect(self.failed)
        self.job.start(lambda:recorder.stop(t))

    def failed(self,error):
        self.busy(False)
        self.record.setEnabled(True)
        self.rec_status.setText("写入失败")
        self.app.warn(error)

    def completed(self,meta):
        self.busy(False)
        self.record.setEnabled(True)
        self.refresh()
        self.rec_status.setText("已保存")
        self.app.saved(self.run,meta)

    def mark(self):
        if not self.rec:
            return
        s=self.p.position()/1000
        seg=self.rec.segments
        try:
            if not seg.active:
                self.rec.event("segment_mark_start",s,seg.start(s),self.note.text(),self.canvas.physical())
                self.mark_button.setText("结束标记   E")
            else:
                self.rec.event("segment_mark_end",s,seg.end(s,note=self.note.text()),self.note.text(),self.canvas.physical())
                self.note.clear()
                self.mark_button.setText("开始标记   S")
                self.refresh()
        except ValueError as exc:
            self.app.warn(str(exc))

    def refresh(self):
        self.list.clear()
        for seg in self.run.segments():
            self.list.addItem(f"{seg['segment_id']}   {seg['start_s']} – {seg['end_s']} s   {seg['name']}")

    def rename(self,item):
        from ..core.segments import SegmentManager
        seg=self.run.segments()[self.list.row(item)]
        name,ok=QInputDialog.getText(self,"时段","名称",text=seg["name"])
        if not ok:
            return
        note,ok=QInputDialog.getText(self,"时段","备注",text=seg["note"])
        if ok:
            SegmentManager(self.run).save(seg["segment_id"],seg["start_s"],seg["end_s"],name,note)
            self.refresh()

    def tick(self,backend):
        if self.rec:
            self.rec_status.setText(f"●  REC   {(now()-self.rec.start)/1e6:.1f} s")
            if self.rec.error or backend.error:
                self.finish(self.p.position()/1000)
        c=self.canvas
        s=backend.last.get("gaze")
        c.gaze=None
        if self.point.isChecked() and s and s.xy:
            offset=c.mapToGlobal(c.rect().topLeft())-c.screen().geometry().topLeft()
            screen=c.screen().geometry()
            c.gaze=(s.xy[0]*screen.width()-offset.x(),s.xy[1]*screen.height()-offset.y())
        c.update()
