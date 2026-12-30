import os
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QPolygonF,QPen,QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLineEdit,QTabWidget,QProgressBar
from .widgets.video_canvas import VideoCanvas
from .common import box,col,card,button,label,combo,number,scroll,Job
from .heatmap_page import check,qimage
from ..storage.bids_loader import find_runs
from ..analysis import aoi
from ..settings import defaults


class AnalysisPage(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.track=self.report=None
        self.pending=[]
        self.areas=[]
        self.name=label("请先在回放页载入记录","section")
        self.canvas=VideoCanvas()
        self.canvas.clicked.connect(self.click)
        self.canvas.overlay=self.draw
        self.t=number()
        self.t.valueChanged.connect(self.frame)
        self.shape=combo("矩形 · 两角","多边形 · 逐点")
        self.id=QLineEdit("AOI-1")
        self.a=number()
        self.b=number()
        self.area=combo()
        self.area.activated.connect(self.pick)
        self.help=label("在画面点击顶点，再保存区域。动态区域需在后续时刻按相同顺序绘制等量顶点，添加关键帧。","muted")
        self.help.setWordWrap(True)
        self.tabs=QTabWidget()
        self.tabs.setFixedWidth(355)
        self.tabs.addTab(scroll(col(card(label("区域名称","muted"),self.id,self.shape,
            label("有效时间窗   /   秒","muted"),box(self.a,self.b),
            box(button("撤销",self.undo),button("清空草图",self.clear)),
            button("保存新区域",self.add,"primary"),self.area,
            box(button("添加关键帧",self.keyframe),button("移除区域",self.remove)),self.help),1)),"AOI 编辑")
        self.method=combo("I-VT","I-DT")
        cfg=defaults()["analysis"]
        self.threshold=number(cfg["ivt"]["velocity_deg_s"],1000,1)
        self.duration=number(cfg["ivt"]["min_fixation_ms"],5000,10)
        self.method.activated.connect(lambda i:self.duration.setValue(cfg["idt"]["min_fixation_ms"] if i else cfg["ivt"]["min_fixation_ms"]))
        self.dispersion=number(cfg["idt"]["dispersion_deg"],45)
        self.gap=number(cfg["max_interpolation_gap_ms"],1000,5)
        self.merge=number(cfg["ivt"]["merge_gap_ms"],1000,5)
        self.angle=number(cfg["ivt"]["merge_distance_deg"],10)
        self.smooth=check("Savitzky–Golay 平滑")
        self.compare=check("批量比较相同任务的两种条件")
        self.group1,self.group2=combo(),combo()
        self.test=combo("Wilcoxon","Mann-Whitney U","paired t","Welch t")
        self.tabs.addTab(scroll(col(card(self.method,box(label("速度阈值  °/s"),self.threshold),
                box(label("最短注视  ms"),self.duration),box(label("离散度  °"),self.dispersion),
                box(label("插值上限  ms"),self.gap),box(label("合并间隔  ms"),self.merge),
                box(label("合并距离  °"),self.angle),self.smooth),
                card(self.compare,box(self.group1,self.group2),self.test),1)),"事件与统计")
        self.start=button("生成分析报告",self.analyze,"primary")
        self.open=button("打开报告",self.open_report)
        self.open.setEnabled(False)
        self.progress=QProgressBar()
        self.progress.setValue(0)
        self.message=label("输出质控、事件、AOI、Pro Lab 格式、图表及独立 HTML","muted")
        self.message.setWordWrap(True)
        layout=QVBoxLayout(self)
        layout.addWidget(box((col(box((self.name,1),label("预览时间  s"),self.t),
                (self.canvas,1),self.message,self.progress,box(self.start,self.open)),1),self.tabs))

    def load(self):
        track=self.app.replay.track
        if not track:
            self.track=None
            self.open.setEnabled(False)
            self.name.setText("请先在回放页载入记录")
            return
        if self.track is not track:
            self.track=track
            self.name.setText(track.run.id.prefix)
            self.open.setEnabled(False)
            self.report=None
            self.areas=aoi.load(track.run)
            self.canvas.size_px=track.size
            self.refresh()
            self.t.setMaximum(track.duration)
            self.a.setMaximum(track.duration)
            self.b.setMaximum(track.duration)
            self.a.setValue(0)
            self.b.setValue(track.duration)
            groups=sorted({r.id.session for r in find_runs(track.run.root) if r.id.task==track.run.id.task})
            for index,w in enumerate((self.group1,self.group2)):
                w.clear()
                w.addItems(groups)
                w.setCurrentIndex(min(index,len(groups)-1))
        self.t.setValue(self.app.replay.p.position()/1000)
        self.frame()

    def frame(self):
        if self.track:
            self.canvas.image=qimage(self.track.frame(self.t.value()))
            self.canvas.update()

    def pick(self,i):
        r=self.areas[i]
        self.a.setValue(r["start"])
        self.b.setValue(r["end"])
        self.clear()

    def click(self,x,y):
        if self.track:
            if self.shape.currentIndex()==0 and len(self.pending)>=2:
                self.clear()
            self.pending.append([x,y])
            self.canvas.update()

    def points(self):
        if self.shape.currentIndex()==0 and len(self.pending)==2:
            (x,y),(u,v)=self.pending
            return [[x,y],[u,y],[u,v],[x,v]]
        return self.pending.copy()

    def draw(self,p,rect):
        if not self.track:
            return
        w,h=self.track.size
        for area in [*self.areas,None]:
            if area and not area["start"]<=self.t.value()<=area["end"]:
                continue
            points=self.points() if area is None else aoi.polygon(area,self.t.value())
            if not len(points):
                continue
            vertices=QPolygonF([QPointF(rect.x()+x*rect.width()/w,rect.y()+y*rect.height()/h) for x,y in points])
            p.setPen(QPen(QColor("#fabc47" if area is None else "#56f3da"),2))
            p.setBrush(QColor(10,189,172,40))
            p.drawPolygon(vertices)
            for pt in vertices:
                p.drawEllipse(pt,3,3)
            if area:
                p.drawText(vertices[0],area["name"])

    def clear(self):
        self.pending.clear()
        self.canvas.update()

    def undo(self):
        if self.pending:
            self.pending.pop()
            self.canvas.update()

    def refresh(self):
        self.area.clear()
        self.area.addItems([a["name"] for a in self.areas])
        self.area.setCurrentIndex(len(self.areas)-1)
        self.id.setText(f"AOI-{len(self.areas)+1}")
        self.clear()

    def store(self,areas):
        try:
            aoi.save(self.track.run,areas)
            self.areas=areas
            self.refresh()
        except Exception as exc:
            self.app.warn(str(exc))

    def add(self):
        if self.track:
            self.store([*self.areas,dict(name=self.id.text().strip(),points=self.points(),
                      start=self.a.value(),end=self.b.value(),keyframes=[])])

    def keyframe(self):
        i=self.area.currentIndex()
        if i<0:
            return
        area=self.areas[i]
        if len(self.points())!=len(area["points"]) or not area["start"]<self.t.value()<area["end"]:
            self.app.warn("顶点数量须一致，关键帧须在时间窗内")
            return
        frames=[f for f in area["keyframes"] if f["t"]!=self.t.value()]
        frames.append(dict(t=self.t.value(),points=self.points()))
        areas=self.areas.copy()
        areas[i]=dict(area,keyframes=frames)
        self.store(areas)
        self.area.setCurrentIndex(i)

    def remove(self):
        i=self.area.currentIndex()
        if i>=0:
            self.store(self.areas[:i]+self.areas[i+1:])

    def analyze(self):
        if not self.track:
            self.app.warn("请先在回放页载入数据")
            return
        runs=[self.track.run]
        groups=None
        if self.compare.isChecked():
            ref=runs[0]
            groups=[self.group1.currentText(),self.group2.currentText()]
            if groups[0]==groups[1]:
                self.app.warn("请选择不同的条件")
                return
            runs=[r for r in find_runs(ref.root) if r.id.task==ref.id.task and r.id.session in groups
                  and r.meta()["Backend"]==self.track.meta["Backend"]]
        method=self.test.currentText()
        params=dict(method=self.method.currentText(),threshold=self.threshold.value(),minimum=self.duration.value(),
            dispersion=self.dispersion.value(),smooth=self.smooth.isChecked(),max_gap=self.gap.value(),
            merge_gap=self.merge.value(),merge_deg=self.angle.value())
        self.setEnabled(False)
        self.app.lock_nav(True)
        self.job=Job(self)
        self.job.progress.connect(self.update_status)
        self.job.done.connect(self.complete)
        self.job.failed.connect(self.failure)
        source=self.track.path
        def execute():
            from ..storage.exporters import batch
            return batch(runs,params,groups,method,self.job.progress.emit,source)
        self.job.start(execute)

    def update_status(self,n,text):
        self.progress.setValue(n)
        self.message.setText(text)

    def failure(self,error):
        self.setEnabled(True)
        self.app.lock_nav(False)
        self.update_status(0,error)

    def complete(self,path):
        self.failure("")
        self.report=path.resolve()
        self.open.setEnabled(True)
        self.update_status(100,"报告和分析数据已保存至 derivatives")

    def open_report(self):
        if self.report:
            os.startfile(self.report)
