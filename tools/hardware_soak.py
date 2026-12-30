"""Five-minute live device and recorder test with real QVideoSink frame anchors."""
from pathlib import Path
import json
import time
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer
from tobii_video_lab.ui.widgets.video_canvas import VideoCanvas
from tobii_video_lab.backends.tobii_stream_engine import TobiiStreamEngineBackend
from tobii_video_lab.core.coords import Geometry
from tobii_video_lab.core.recorder import Recorder
from tobii_video_lab.storage.bids_loader import Run,RunID
from tobii_video_lab.storage.bids_writer import dump
from tobii_video_lab.media.video_probe import probe
from check_playback import stimulus

if __name__=="__main__":
    root=Path("data")/f"M5-{time.time_ns()}"/"数据"/"被试一"
    print(root,flush=True)
    path=stimulus(root/"stimuli",310).resolve()
    meta=probe(path)
    app=QApplication([])
    c=VideoCanvas()
    c.setWindowTitle("TobiiVideoLab · 5 分钟设备回归")
    c.resize(720,450)
    c.show()
    c.load(path,(640,360))
    c.audio.setMuted(True)
    b=TobiiStreamEngineBackend().start()
    try:
        if not b.ready.wait(8) or b.error:
            raise RuntimeError(b.error)
        app.processEvents()
        screen=c.screen()
        size=tuple(round(v*screen.devicePixelRatio()) for v in (screen.geometry().width(),screen.geometry().height()))
        area=b.info["DisplayAreaMm"]
        run=Run(root,RunID(subject="sub-01",session="ses-01",task="task-stim01"))
        rec=Recorder(b,run,Geometry(size,(area["width"],area["height"]),(640,360),c.physical()),meta)
        c.frame.connect(lambda s:rec.event("frame_changed",s,rect=c.physical()))
        rec.event("video_play",0)
        c.player.play()
        start=time.perf_counter()
        mark=0
        for minute in range(1,6):
            while time.perf_counter()-start<minute*60:
                app.processEvents()
                time.sleep(.005)
                if b.error or rec.error or not c.isVisible():
                    raise RuntimeError(b.error or rec.error or "closed")
                pos=c.player.position()/1000
                if pos>=2 and mark==0:
                    rec.event("segment_mark_start",pos,rec.segments.start(pos))
                    mark=1
                if pos>=12 and mark==1:
                    rec.event("segment_mark_end",pos,rec.segments.end(pos))
                    mark=2
            print(minute,c.frames,b.count,pos,flush=True)
        elapsed=time.perf_counter()-start
        c.player.pause()
        result=rec.stop(pos)
        assert elapsed>=300 and c.frames>8000 and result["Rows"]>8500
        assert len(run.read())==result["Rows"] and run.read("headpose") and run.segments()
        summary=dict(seconds=elapsed,frames=c.frames,position=pos,rows=result["Rows"],
                     hz=result["SamplingFrequency"],valid=result["ValidRatio"],clock=result["ClockSyncSummary"])
        dump(root/"soak.json",summary)
        print("PASS",summary)
    finally:
        c.player.stop()
        b.stop()
