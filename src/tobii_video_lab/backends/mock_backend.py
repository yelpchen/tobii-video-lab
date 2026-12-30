import math
from .base import Sample, TrackerBackend
from ..core.clock import now


class MockGazeBackend(TrackerBackend):
    def __init__(self, mode="synthetic", hz=90):
        super().__init__()
        self.mode, self.rate = mode, hz
        self.mouse = None

    @staticmethod
    def trajectory(t):
        points = [(0.32, 0.4), (0.63, 0.47), (0.51, 0.68), (0.73, 0.38), (0.44, 0.5)]
        index = int(t/0.6)
        phase = (t-index*0.6)
        blend = (1-math.cos(math.pi*max(0, (phase-0.54)/0.06)))/2
        if 3.1 <= t % 4 < 3.25:
            return None
        return tuple(a+(b-a)*blend+0.0006*math.sin(t*43+i)
                     for i, (a, b) in enumerate(zip(points[index % 5], points[(index+1) % 5])))

    def run(self):
        self.info = dict(Backend="mock", Mode=self.mode, Manufacturer="n/a",
                         ManufacturersModelName="Mock", DeviceSerialNumber="n/a",
                         NominalSamplingFrequency=self.rate, StreamEngineVersion="n/a",
                         DisplayAreaMm=dict(width=597, height=336),
                         SupportedStreams=dict(gaze_point=True, gaze_origin=True,
                                               head_pose=True, user_presence=True, gaze_data=False),
                         PupilDiameter="unsupported")
        self.ready.set()
        start = now()
        i = 0
        while not self.stop_event.is_set():
            tick = start+round(i*1e6/self.rate)
            if self.stop_event.wait(max(0, (tick-now())/1e6)):
                break
            t = i/self.rate
            x, z = 12*math.sin(t), 620+10*math.cos(t)
            xy = self.mouse if self.mode == "mouse" else self.trajectory(t)
            eyes = ((x-32, 60, z), (x+32, 60, z)) if xy else (None, None)
            self.emit(Sample("gaze", tick, tick, 0, xy, eyes, 2))
            self.emit(Sample("head", tick, tick, 0, position=(x, 53, z), rotation=(0, x/300, 0)))
            i += 1
