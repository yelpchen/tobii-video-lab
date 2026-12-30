import time
import pytest
from tobii_video_lab.backends.mock_backend import MockGazeBackend
from tobii_video_lab.core.coords import Geometry
from tobii_video_lab.core.recorder import Recorder
from tobii_video_lab.storage.bids_loader import Run,RunID,find_runs
from tobii_video_lab.storage.bids_writer import StreamFile,finalize
from tobii_video_lab.storage.schemas import EVENTS


def capture(root, duration):
    run = Run(root,RunID(subject="sub-01",session="ses-01",task="task-stim01"))
    backend = MockGazeBackend().start()
    assert backend.ready.wait(1)
    rect = (0,0,1920,1080)
    geo = Geometry((1920,1080),(597,336),(1920,1080),rect)
    video = dict(filename="mock",fps=30,duration_s=duration,width_px=1920,height_px=1080,has_audio=False)
    try:
        rec = Recorder(backend,run,geo,video)
        rec.event("video_play",0)
        rec.event("segment_mark_start",0,rec.segments.start(0))
        start = time.perf_counter()
        while (t:=time.perf_counter()-start) < duration:
            rec.event("frame_changed",t)
            time.sleep(.025)
        rec.event("segment_mark_end",t,rec.segments.end(t,"测试"))
        meta = rec.stop(t)
        assert meta["Rows"] >= duration*80 and meta["SamplingFrequency"] == pytest.approx(90,abs=.1)
        assert next(find_runs(root)).id == run.id
        gaze = run.read()
        assert len(gaze) == meta["Rows"] and len(run.read("headpose")) > 0
        assert all(r["device_timestamp_us"] == r["host_monotonic_us"] for r in gaze)
        assert run.segments()[0]["name"] == "测试"
        assert run.read("events")[-1]["trial_type"] == "recording_end"
        assert not list(run.folder.glob("*pupil*"))
        assert not list(run.folder.glob("*.tmp"))
        with pytest.raises(FileExistsError):
            Recorder(backend,run,geo,video)
        print(root,meta["Rows"],meta["SamplingFrequency"],meta["ValidRatio"])
    finally:
        backend.stop()


def test_roundtrip(tmp_path):
    capture(tmp_path/"被试一", .4)


def test_recovery(tmp_path):
    stream = StreamFile(tmp_path/"x_events",EVENTS,{})
    stream.write([0,0,"test",None,None,1,None])
    stream.f.close()
    with stream.tmp.open("ab") as f:
        f.write(b"partial\xe5")
    assert finalize(stream.tmp,True)["Rows"] == 1
    assert "n/a" in (tmp_path/"x_events.tsv").read_text()


def test_mouse():
    b = MockGazeBackend("mouse").start()
    b.mouse = (.2,.4)
    time.sleep(.1)
    b.stop()
    assert b.last["gaze"].xy == (.2,.4)


if __name__ == "__main__":
    from pathlib import Path
    capture(Path("data")/f"M1-{time.time_ns()}",10)

def test_recovery_does_not_overwrite_mismatched_data(tmp_path):
    stream = StreamFile(tmp_path/"x_events",EVENTS,{})
    stream.write([0,0,"test",None,None,1,None])
    stream.f.close()
    existing = tmp_path/"x_events.tsv"
    existing.write_text("previous data")
    with pytest.raises(FileExistsError):
        finalize(stream.tmp,True)
    assert existing.read_text()=="previous data" and stream.tmp.exists()
