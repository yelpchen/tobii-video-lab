from bisect import bisect_right
from threading import RLock
from time import perf_counter_ns


def now():
    return perf_counter_ns() // 1000


class ClockSync:
    def __init__(self):
        self.anchors = []
        self.lock = RLock()

    def mark(self, kind, seconds, rect, host=None):
        with self.lock:
            tick = now() if host is None else host
            prior = self.anchors and self.anchors[-1][4]
            active = kind in ('video_play', 'video_resume') or (
                bool(prior) and kind not in ('video_pause', 'video_end', 'recording_end'))
            self.anchors.append((tick, kind, seconds, tuple(rect), active))
            return tick

    def presented(self, tick):
        """Return the most recent sink PTS within the current playback segment."""
        with self.lock:
            i = bisect_right(self.anchors, tick, key=lambda a:a[0])-1
            while i>=0:
                _, action, seconds, _, active = self.anchors[i]
                if not active or action in ("video_play","video_resume","video_seek"):
                    break
                if action=="frame_changed":
                    return seconds
                i-=1
        return None

    def lookup(self, tick):
        with self.lock:
            i = bisect_right(self.anchors, tick, key=lambda a: a[0])-1
            if i < 0:
                return None, None
            t, kind, s, rect, active = self.anchors[i]
            if not active:
                return None, rect
            if i+1 < len(self.anchors):
                end, action, target, *_ = self.anchors[i+1]
                if action != 'video_seek' and 0 <= target-s < (end-t)/1e6+0.15:
                    return s+(target-s)*(tick-t)/(end-t), rect
            return s+min((tick-t)/1e6, 0.1), rect
