from abc import ABC, abstractmethod
from dataclasses import dataclass
from threading import Event, Thread
from ..core.clock import now


@dataclass(frozen=True)
class Sample:
    kind: str
    device: int
    host: int
    offset: int
    xy: tuple | None = None
    eyes: tuple = (None, None)
    presence: int = 0
    position: tuple | None = None
    rotation: tuple | None = None
    pupils: tuple | None = None


class TrackerBackend(ABC):
    def __init__(self):
        self.info = {}
        self.error = None
        self.ready = Event()
        self.stop_event = Event()
        self.sink = None
        self.last = {}
        self.count = self.valid = 0

    def start(self):
        self.worker = Thread(target=self._run, daemon=True)
        self.worker.start()
        return self

    def _run(self):
        try:
            self.run()
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.ready.set()

    def emit(self, sample):
        self.last[sample.kind] = sample
        if sample.kind == "gaze":
            self.count += 1
            self.valid += sample.xy is not None
            if self.count == 1:
                self.first = now()
            self.hz = (self.count-1)*1e6/max(now()-self.first, 1)
        sink = self.sink
        if sink:
            sink(sample)

    def stop(self):
        self.stop_event.set()
        self.worker.join(3)
        if self.worker.is_alive():
            raise TimeoutError("设备线程未结束")

    @abstractmethod
    def run(self): ...
