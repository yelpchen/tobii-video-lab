from pathlib import Path
import cv2
import numpy as np
from ..storage.bids_writer import sha256


class Track:
    def __init__(self,run,source=None):
        self.run=run
        self.meta=run.meta()
        self.video=self.meta["VideoMetadata"]
        self.path=Path(source or self.video.get("source",self.video["filename"]))
        if not self.path.is_file():
            self.path=run.root/"stimuli"/self.video["filename"]
        if not self.path.is_file():
            raise FileNotFoundError(self.video["filename"])
        if self.video.get("sha256") and sha256(self.path)!=self.video["sha256"]:
            raise ValueError("视频校验失败，原始刺激文件已更改")
        self.size=(self.video["width_px"],self.video["height_px"])
        self.duration=self.video["duration_s"]
        self.fps=self.video["fps"]
        self.rows=run.read()
        self.events=run.read("events")
        self.segments=run.segments()
        self.names="video_time_s gaze_video_x_px gaze_video_y_px validity on_video vdx_deg vdy_deg device_timestamp_us origin_left_z_mm origin_right_z_mm video_rect_w_px video_rect_h_px".split()
        raw=np.array([[float(r[k]) if r[k]!="n/a" else np.nan for k in self.names]
                      for r in self.rows],dtype=float).reshape(-1,len(self.names))
        self.raw=raw
        shown=raw[np.isfinite(raw[:,0])]
        self.data=shown[np.argsort(shown[:,0],kind="stable")]
        self.t=self.data[:,0]
        self.good=self.data[(self.data[:,3]==1)&(self.data[:,4]==1)]
        self.g=self.good[:,0]

    def span(self,a,b,valid=True):
        data,t=(self.good,self.g) if valid else (self.data,self.t)
        i,j=np.searchsorted(t,[a,b])
        return data[i:j]

    def frame(self,t):
        cap=cv2.VideoCapture(str(self.path))
        try:
            cap.set(cv2.CAP_PROP_POS_FRAMES,max(0,min(round(t*self.fps),int(cap.get(cv2.CAP_PROP_FRAME_COUNT))-1)))
            ok,frame=cap.read()
            if not ok:
                raise ValueError("无法解码视频帧")
            return frame
        finally:
            cap.release()

    def background(self,a,b,mode):
        w,h=self.size
        if mode in ("黑色","透明"):
            return np.zeros((h,w,3),np.uint8)
        if mode=="关键帧":
            frames=[cv2.resize(self.frame(t),(max(1,w//3),max(1,h//3))) for t in np.linspace(a,b,9)]
            return cv2.resize(np.vstack([np.hstack(frames[i:i+3]) for i in (0,3,6)]),(w,h))
        if mode=="平均帧":
            cap=cv2.VideoCapture(str(self.path))
            cap.set(cv2.CAP_PROP_POS_FRAMES,int(a*self.fps))
            total=np.zeros((h,w,3),np.float64)
            count=0
            try:
                for _ in range(max(1,round((b-a)*self.fps))):
                    ok,frame=cap.read()
                    if not ok:
                        break
                    total+=frame
                    count+=1
            finally:
                cap.release()
            if not count:
                raise ValueError("区间内无可解码帧")
            return np.uint8(total/count)
        return self.frame({"起始帧":a,"结束帧":max(a,b-1/self.fps)}.get(mode,(a+b)/2))
