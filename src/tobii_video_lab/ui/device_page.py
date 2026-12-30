from collections import deque
import math
import statistics
from PySide6.QtCore import Qt,QTimer,QPointF
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import QWidget,QVBoxLayout
from .common import box,col,label,card,button,combo
from ..core.clock import now


def distance(sample):
    eyes = [eye[2] for eye in sample.eyes if eye and eye[2]>0] if sample else []
    return statistics.mean(eyes) if eyes else None


class Check(QWidget):
    def __init__(self,app,n):
        super().__init__(app,Qt.Window|Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.app = app
        self.targets = [(x,y) for y in (.15,.5,.85) for x in (.15,.5,.85) if n==9 or
                        (x==.5)==(y==.5)]
        self.results,self.samples = [],[]
        self.since = self.previous = now()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(10)
        self.setScreen(app.screen())
        self.showFullScreen()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:
            self.close()

    def tick(self):
        elapsed = (now()-self.since)/1e6
        b = self.app.backend
        sample = b.last.get("gaze")
        if elapsed>.65 and sample and sample.device != self.previous and sample.xy:
            self.samples.append((sample.xy,distance(sample)))
            self.previous = sample.device
        if elapsed<1.5:
            return
        x,y = self.targets[len(self.results)]
        coords = [(u-x,v-y) for (u,v),_ in self.samples]
        area = b.info["DisplayAreaMm"]
        scales = (self.width()*self.devicePixelRatioF(),self.height()*self.devicePixelRatioF())
        result = dict(target=[x,y],valid_samples=len(coords))
        for unit in ("px","deg"):
            if unit=="px":
                pairs = [(dx*scales[0],dy*scales[1]) for dx,dy in coords]
            else:
                pairs = [(math.degrees(math.atan2(dx*area["width"],d)),
                          math.degrees(math.atan2(dy*area["height"],d)))
                         for (dx,dy),(_,d) in zip(coords,self.samples) if d]
            if pairs:
                center = [statistics.mean(axis) for axis in zip(*pairs)]
                result["accuracy_"+unit] = math.hypot(*center)
                result["precision_"+unit] = math.sqrt(statistics.mean(math.dist(p,center)**2 for p in pairs))
        self.results.append(result)
        self.samples.clear()
        self.since = now()
        if len(self.results) == len(self.targets):
            self.timer.stop()
            self.app.calibration = dict(status="checked",points=self.results,Backend=b.info["Backend"])
            self.app.device.summary.setText("  ·  ".join(
                f"{desc} {statistics.mean(vals):.2f} {unit}" if
                (vals:=[v[key+'_'+unit] for v in self.results if key+'_'+unit in v]) else desc+" n/a"
                for key,desc in [("accuracy","误差"),("precision","精密度")] for unit in ("px","deg")))
            self.close()
        else:
            self.update()

    def paintEvent(self,e):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor("#16283e"))
        p.setRenderHint(QPainter.Antialiasing)
        x,y = self.targets[len(self.results)]
        pt=QPointF(x*self.width(),y*self.height())
        p.setPen(QPen(Qt.white,2))
        p.drawEllipse(pt,18,18)
        p.setBrush(QColor("#49dbc1"))
        p.drawEllipse(pt,5,5)
        p.drawText(24,32,f"请注视圆心    {len(self.results)+1} / {len(self.targets)}    Esc 退出")


class Monitor(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(185)
        self.points=deque(maxlen=60)

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#14283d"))
        p.setPen(QPen(QColor("#254258"),1))
        for n in range(1,8):
            p.drawLine(self.width()*n//8,0,self.width()*n//8,self.height())
            p.drawLine(0,self.height()*n//8,self.width(),self.height()*n//8)
        p.setPen(Qt.NoPen)
        for i,xy in enumerate(self.points):
            if xy:
                p.setBrush(QColor(64,224,194,round(220*(i+1)/len(self.points))))
                radius=9 if i==len(self.points)-1 else 3
                p.drawEllipse(QPointF(xy[0]*self.width(),xy[1]*self.height()),radius,radius)


class History(QWidget):
    """Five seconds of eye distance and head rotation, sampled at the UI timer."""
    def __init__(self):
        super().__init__()
        self.values=deque(maxlen=167)
        self.setFixedHeight(74)

    def add(self,z,r):
        self.values.append((z,*(tuple(math.degrees(a) for a in r) if r else (None,)*3)))
        self.update()

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#547087"))
        p.drawText(0,16,"眼距  mm")
        p.drawText(0,54,"头姿  °")
        for i,color in enumerate(("#068475","#b7613d","#2776be","#7747ae")):
            p.setPen(QPen(QColor(color),1.6))
            last=None
            for j,row in enumerate(self.values):
                if row[i] is None:
                    last=None
                    continue
                y=(row[i]-600)/400 if not i else row[i]/45
                point=QPointF(80+j*(self.width()-80)/166,(18 if not i else 55)-min(1,max(-1,y))*16)
                if last is not None:
                    p.drawLine(last,point)
                last=point


class DevicePage(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.mode=combo("Mock · 合成轨迹","Mock · 鼠标跟随","Tobii Eye Tracker 5")
        self.connect=button("连接设备",app.connect_backend,"primary")
        self.details=label("等待设备")
        self.details.setWordWrap(True)
        self.metrics=[label("—","number") for i in range(3)]
        self.monitor=Monitor()
        self.pose=label("—","muted")
        self.history=History()
        self.summary=label("依次注视全屏目标，按 Esc 退出。验证不会写入设备。","muted")
        layout=QVBoxLayout(self)
        layout.addWidget(card(box(label("采集后端","section"),(self.mode,1),self.connect),self.details))
        layout.addWidget(box(*(card(label(title,"muted"),value) for title,value in
                               zip(["采样率","有效率","双眼平均 Z 距离"],self.metrics))))
        layout.addWidget(card(box(label("实时注视轨迹","section"),1,self.pose),self.monitor,self.history),1)
        layout.addWidget(card(box(label("准确度与精密度验证","section"),1,
                             button("5 点验证",lambda:self.check(5)),button("9 点验证",lambda:self.check(9))),self.summary))

    def check(self,n):
        if self.app.available():
            self.checker=Check(self.app,n)

    def update_data(self,b):
        s=b.last.get("gaze")
        head=b.last.get("head")
        d=distance(s)
        self.monitor.points.append(s.xy if s else None)
        self.monitor.update()
        self.history.add(d,head.rotation if head else None)
        self.metrics[0].setText(f"{getattr(b,'hz',0):.1f} Hz")
        self.metrics[1].setText(f"{b.valid/max(1,b.count):.1%}")
        self.metrics[2].setText(f"{d:.0f} mm" if d else "n/a")
        self.pose.setText("头部旋转 XYZ   "+"   ".join(f"{math.degrees(a):.1f}°" for a in head.rotation)
                          if head and head.rotation else "头姿 n/a")
