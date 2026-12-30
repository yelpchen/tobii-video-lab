from pathlib import Path
import time
import json
import numpy as np
from tools.check_playback import stimulus
from tobii_video_lab.backends.mock_backend import MockGazeBackend
from tobii_video_lab.core.recorder import Recorder
from tobii_video_lab.core.coords import Geometry
from tobii_video_lab.storage.bids_loader import Run,RunID
from tobii_video_lab.storage.exporters import batch
from tobii_video_lab.media.video_probe import probe
from tobii_video_lab.analysis import aoi
from tobii_video_lab.analysis.heatmap import generate
from tobii_video_lab.media.compositor import compose
from tobii_video_lab.media.frame_cache import Track


def demo(root,full=True):
    path=stimulus(root/"stimuli",4)
    video=probe(path)
    geo=Geometry((1920,1080),(597,336),(640,360),(0,0,1920,1080))
    runs=[]
    for i in (1,2):
        for j in (1,2):
            run=Run(root,RunID(subject=f"sub-0{i}",session=f"ses-0{j}",task="task-stim01"))
            runs.append(run)
            b=MockGazeBackend()
            trajectory=b.trajectory
            def shifted(t):
                p=trajectory(t*(1+.03*i+.08*j))
                return (p[0]+.05*(j-1),p[1]+.02*(i-1)) if p else None
            b.trajectory=shifted
            b.start()
            assert b.ready.wait(2)
            try:
                rec=Recorder(b,run,geo,video)
                rec.event("video_play",0)
                rec.event("segment_mark_start",0,rec.segments.start(0))
                start=time.perf_counter()
                while (s:=time.perf_counter()-start)<(4 if full else 1.4):
                    rec.event("frame_changed",s)
                    time.sleep(.025)
                rec.event("segment_mark_end",s,rec.segments.end(min(4,s),"测试时段"))
                rec.stop(s)
            finally:
                b.stop()
            aoi.save(run,[dict(name="left",points=[[0,0],[320,0],[320,360],[0,360]],start=0,end=4),
                          dict(name="right",points=[[320,0],[640,0],[640,360],[320,360]],start=0,end=4)])
            if full:
                track=Track(run)
                generate(track,0,4,weighted=True,save=True,segment="seg-001")
                compose(track,run.visual/(run.id.prefix+"_desc-overlay_video.mp4"))
            print("captured",run.id.prefix,flush=True)
    path=batch(runs,dict(method="I-VT",threshold=30,minimum=60),["ses-01","ses-02"])
    assert "data:image/png;base64," in path.read_text(encoding="utf-8")
    assert np.isfinite(np.load(path.parent/"difference.npy")).all()
    assert len(list(root.rglob("*.html")))==5
    for ext in ("svg","png","pdf"):
        assert len(list(root.rglob("figures/*."+ext)))==5
    for run in runs:
        qc=json.loads(next(run.deriv.glob("*qc_eyetrack.json")).read_text())
        assert qc["metrics"]["fixation_count"]>0 and qc["metrics"]["saccade_count"]>0
        assert next(run.deriv.glob("*prolab_physio.tsv")).stat().st_size>300
    print("PASS",path)


def test_two_conditions(tmp_path):
    demo(tmp_path/"双条件",False)


if __name__=="__main__":
    demo(Path("data")/f"M4-{time.time_ns()}")
