from dataclasses import dataclass
from pathlib import Path
import os
import subprocess
from time import perf_counter
from threading import Event
import cv2
import numpy as np
from .video_probe import ffmpeg,probe
from ..analysis.heatmap import density,blend


@dataclass
class Layers:
    gaze: bool=True
    trail_ms: float=350
    ripple: bool=True
    window_s: float=0
    hud: bool=True


def render(track,frame,t,options):
    rows=track.span(t-max(.15,options.trail_ms/1000,options.window_s),t+.00001)
    w,h=track.size
    radius=max(5,w//100)
    if options.window_s and len(rows):
        points=rows[rows[:,0]>=t-options.window_s,1:3]
        small=(max(1,w//4),max(1,h//4))
        heat=density(small,points*np.array(small)/track.size,max(2,w/100))
        frame=blend(frame,cv2.resize(heat,(w,h)))[0]
    if options.trail_ms:
        trail=rows[rows[:,0]>=t-options.trail_ms/1000]
        for i,(a,b) in enumerate(zip(trail,trail[1:])):
            if b[0]-a[0] < .08:
                f=(i+1)/len(trail)
                cv2.line(frame,tuple(a[1:3].astype(int)),tuple(b[1:3].astype(int)),
                         (int(230*(1-f)),int(125+120*f),255),max(1,int(radius*f/2)),cv2.LINE_AA)
    visible=len(rows)>0 and t-rows[-1,0]<.055
    if visible:
        center=tuple(rows[-1,1:3].astype(int))
        if options.gaze:
            cv2.circle(frame,center,radius,(51,72,255),-1,cv2.LINE_AA)
            cv2.circle(frame,center,radius,(255,255,255),2,cv2.LINE_AA)
        recent=rows[rows[:,0]>=t-.15]
        if options.ripple and len(recent)>1 and np.ptp(recent[:,1:3],axis=0).max()<4*radius:
            cv2.circle(frame,center,int(radius*(1.5+t*3%1)),(255,255,255),1,cv2.LINE_AA)
    if options.hud:
        recent=track.span(t-1,t+.001,False)
        ratio=f"{recent[:,3].mean():.0%}" if len(recent) else "n/a"
        badge=" ".join(s["segment_id"] for s in track.segments if float(s["start_s"])<=t<float(s["end_s"]))
        msg=f"{t:06.2f}s   valid {ratio}   on_video {int(visible)}   {badge}"
        cv2.rectangle(frame,(0,0),(min(w,480),31),(34,26,16),-1)
        cv2.putText(frame,msg,(9,21),cv2.FONT_HERSHEY_SIMPLEX,.52,(245,250,250),1,cv2.LINE_AA)
    return frame


def compose(track,output,a=0,b=None,options=None,progress=None,cancel=None):
    output=Path(output)
    if track.path.resolve()==output.resolve():
        raise ValueError("不能覆盖源视频")
    b=track.duration if b is None else b
    if not 0<=a<b<=track.duration+.001:
        raise ValueError("时间范围无效")
    output.parent.mkdir(exist_ok=True,parents=True)
    temp=output.with_suffix(".part.mp4")
    w,h=track.size
    fps=track.fps
    total=max(1,round((b-a)*fps))
    options=options or Layers()
    cancel=cancel or Event()
    from ..settings import defaults
    crf=str(defaults()["export"]["crf"])
    args=[ffmpeg(),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","bgr24",
          "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-ss",str(a),"-t",str(b-a),"-i",str(track.path),
          "-map","0:v:0","-map","1:a?","-c:v","libx264","-preset","veryfast","-crf",crf,
          "-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-pix_fmt","yuv420p","-c:a","aac",
          "-movflags","+faststart",str(temp)]
    cap=cv2.VideoCapture(str(track.path))
    cap.set(cv2.CAP_PROP_POS_FRAMES,round(a*fps))
    start=perf_counter()
    try:
        with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.PIPE,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as p:
            try:
                for i in range(total):
                    if cancel.is_set():
                        raise InterruptedError("导出已取消")
                    ok,frame=cap.read()
                    if not ok:
                        break
                    p.stdin.write(render(track,frame,a+i/fps,options).tobytes())
                    if progress and i%5==0:
                        rate=(i+1)/max(perf_counter()-start,.001)
                        progress(int((i+1)*99/total),f"{rate:.1f} fps    剩余 {(total-i-1)/rate:.0f} 秒")
                p.stdin.close()
                error=p.stderr.read()
                if p.wait():
                    raise RuntimeError(error.decode(errors="replace"))
            finally:
                if p.poll() is None:
                    p.kill()
        info=probe(temp)
        if not (info["h264"] and info["yuv420p"] and abs(info["duration_s"]-(b-a))<.2 and
                abs(info["fps"]-fps)<.02 and (not track.video["has_audio"] or info["has_audio"]) and
                info["width_px"]==w+w%2 and info["height_px"]==h+h%2):
            raise ValueError("输出编码、音轨、分辨率或时长校验失败")
        if cancel.is_set():
            raise InterruptedError("导出已取消")
        temp.replace(output)
        return output
    finally:
        cap.release()
        temp.unlink(missing_ok=True)
