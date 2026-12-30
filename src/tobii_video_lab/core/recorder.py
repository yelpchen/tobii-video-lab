from dataclasses import replace
from queue import SimpleQueue, Empty
from threading import Thread
from statistics import mean
from datetime import datetime, timezone
from .clock import ClockSync, now
from .segments import SegmentManager
from ..storage.bids_writer import check_stimulus, initialize, StreamFile, finalize, dump
from ..storage.schemas import GAZE, HEAD, PUPIL, EVENTS


class Recorder:
    def __init__(self, backend, run, geometry, video, person=None, calibration=None):
        from ..settings import defaults
        self.flush_us=defaults()["recording"]["flush_interval_s"]*1e6
        self.backend, self.run, self.geometry = backend, run, geometry
        self.video = video
        if not backend.ready.is_set() or backend.error:
            raise RuntimeError(backend.error or "设备尚未就绪")
        if any(run.folder.glob(run.id.prefix+"_*")):
            raise FileExistsError("任务已存在，请更改会话或任务编号")
        check_stimulus(run.root, run.id, video)
        run.folder.mkdir(parents=True, exist_ok=True)
        initialize(run.root, run.id, video, person or {})
        self.queue, self.clock = SimpleQueue(), ClockSync()
        self.segments = SegmentManager(run)
        self.meta = dict(backend.info, TaskName=run.id.task, TaskDescription="Video viewing",
             StartTime=0, RecordingStartUTC=datetime.now(timezone.utc).isoformat(),
             ScreenResolutionPx=geometry.screen, VideoRectScreenPx=geometry.rect, VideoMetadata=video,
             CoordinateSystem="Tracker display, physical px from top left, right/down positive. "
             "Angles about video center from mean valid eye z. Per-row video_rect is x,y,w,h.",
             CalibrationSummary=calibration or {"status":"not_checked"})
        dump(run.path("calibration.json"),dict(self.meta["CalibrationSummary"],
             ScreenResolutionPx=geometry.screen,DisplayAreaMm=self.meta["DisplayAreaMm"]))
        self.files = {}
        for name, fields in (("gaze",GAZE),("events",EVENTS)):
            self.open(name,fields)
        self.error = self.presence = None
        self.frame_checks = self.frame_mismatch = self.max_delta = 0
        self.start = now()
        self.event("recording_start",0)
        if calibration:
            self.event("calibration_check",0,calibration.get("status"))
        self.thread = Thread(target=self._write,daemon=True)
        self.thread.start()
        backend.sink = self.queue.put

    def open(self, kind, names):
        suffix = kind if kind == "events" else kind+"_eyetrack"
        self.files[kind] = StreamFile(self.run.path(suffix),names,self.meta)

    def event(self, kind, s, value=None, note=None, rect=None):
        tick = self.clock.mark(kind, s, rect or self.geometry.rect)
        if kind != "frame_changed":
            self.queue.put([(tick-self.start)/1e6,0,kind,value,s,tick,note])

    def _sample(self, d):
        tick = d.device+d.offset
        s, rect = self.clock.lookup(tick)
        if rect is None:
            return
        base = [d.device,d.host,s]
        if d.kind == "head":
            if "headpose" not in self.files:
                self.open("headpose",HEAD)
            self.files["headpose"].write(base+[* (d.position or [None]*3),int(bool(d.position)),
                                                *(d.rotation or [None]*3),int(bool(d.rotation))])
        elif d.kind == "pupil":
            if "pupil" not in self.files:
                self.open("pupil",PUPIL)
            self.files["pupil"].write(base+list(d.pupils))
        else:
            if self.presence != d.presence and d.presence:
                self.files["events"].write([(d.host-self.start)/1e6,0,
                    "user_present" if d.presence == 2 else "user_away",d.presence,s,d.host,None])
            self.presence = d.presence
            distances = [eye[2] for eye in d.eyes if eye and eye[2] > 0]
            mapped = replace(self.geometry,rect=rect).project(d.xy,mean(distances) if distances else None)
            frame = int(s*self.video["fps"]+1e-5) if s is not None else None
            if frame is not None:
                pts = self.clock.presented(tick)
                if pts is not None:
                    presented = round(pts*self.video["fps"])
                    difference = abs(frame-presented)
                    self.frame_checks += 1
                    self.max_delta = max(self.max_delta, difference)
                    if difference>1:
                        self.frame_mismatch += 1
                        frame = presented
            self.files["gaze"].write([d.device,d.host,d.offset,s,frame,*(d.xy or (None,None)),*mapped,
                int(d.xy is not None),d.presence,*(d.eyes[0] or [None]*3),*(d.eyes[1] or [None]*3),
                *(int(bool(eye)) for eye in d.eyes),*rect])

    def _write(self):
        from collections import deque
        waiting = deque()
        last = now()
        try:
            while True:
                try:
                    item = self.queue.get(timeout=0.05)
                    if item is not None:
                        waiting.append((now(),item))
                except Empty:
                    item = False
                while waiting and (item is None or now()-waiting[0][0] > 100000):
                    data = waiting.popleft()[1]
                    if isinstance(data,list):
                        self.files["events"].write(data)
                    else:
                        self._sample(data)
                if item is None:
                    break
                if now()-last >= self.flush_us:
                    for stream in self.files.values():
                        stream.flush()
                    last = now()
        except Exception as exc:
            self.error = exc
        finally:
            for stream in self.files.values():
                stream.f.close()

    def stop(self, seconds):
        self.backend.sink = None
        if self.segments.active and seconds > self.segments.active[1]:
            self.event("segment_mark_end",seconds,self.segments.end(seconds), "auto")
        self.event("recording_end",seconds)
        self.queue.put(None)
        self.thread.join()
        if self.error:
            raise self.error
        dump(self.run.path("clock.json"),dict(columns=["host_us","action","video_s","rect_px","playing"],
                                               anchors=self.clock.anchors))
        import json
        side = self.run.path("gaze_eyetrack.json")
        meta = json.loads(side.read_text(encoding="utf-8"))
        meta["FrameSyncSummary"] = dict(ComparedSamples=self.frame_checks,
             AdjustedBeyondOneFrame=self.frame_mismatch, MaxDifferenceFrames=self.max_delta)
        dump(side, meta)
        results = {name:finalize(f.tmp) for name,f in self.files.items()}
        with (self.run.root/"README.md").open("a",encoding="utf-8") as f:
            f.write(f"\n- {self.run.id.prefix} · {self.meta['Backend']} · {results['gaze']['Rows']} samples\n")
        return results["gaze"]
