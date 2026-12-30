import ctypes as C
from contextlib import ExitStack
from math import dist, isfinite
from queue import SimpleQueue
from . import _stream_engine as se
from .base import Sample, TrackerBackend
from ..core.clock import now


def vector(v, ok):
    return tuple(v) if ok == 1 and all(map(isfinite, v)) else None


class TobiiStreamEngineBackend(TrackerBackend):
    def run(self):
        e = se.Engine()
        e.bind("system_clock", se.Handle, C.POINTER(se.Time))
        api, dev = se.Handle(), se.Handle()
        callbacks, urls, q = [], [], SimpleQueue()
        with ExitStack() as cleanup:
            e.call("api_create", C.byref(api), None, None)
            cleanup.callback(e.call, "api_destroy", api)
            e.call("enumerate_local_device_urls", api, se.UrlReceiver(lambda u, _: urls.append(u)), None)
            if len(urls) != 1:
                raise RuntimeError("请连接一台眼动仪并检查 Tobii Experience 或使用 Mock")
            e.call("device_create", api, urls[0], se.STORE_OR_TRANSFER, C.byref(dev))
            cleanup.callback(e.call, "device_destroy", dev)
            info, area, hz = se.DeviceInfo(), se.DisplayArea(), se.Float()
            for method, target in [('get_device_info', info), ('get_display_area', area),
                                   ('get_output_frequency', hz)]:
                e.call(method, dev, C.byref(target))
            a, b, c = map(list, (area.top_left, area.top_right, area.bottom_left))
            supported, status = {}, {}
            for i, name in enumerate(se.STREAMS):
                flag = se.Int()
                try:
                    e.call("stream_supported", dev, i, C.byref(flag))
                    supported[name] = bool(flag.value)
                except se.EngineError:
                    supported[name] = None
            for name in ("gaze_origin", "head_pose", "user_presence", "gaze_data", "gaze_point"):
                if not supported[name]:
                    status[name] = "unsupported"
                    continue
                try:
                    cb = e.subscribe(dev, name, lambda data, n=name: q.put((n, data, now())))
                    callbacks.append(cb)
                    cleanup.callback(e.call, name+"_unsubscribe", dev)
                    status[name] = "subscribed"
                except se.EngineError as exc:
                    status[name] = "insufficient_license" if exc.code == 2 else str(exc)
            if status["gaze_point"] != "subscribed":
                raise RuntimeError(status["gaze_point"])
            self.info = dict(Backend="tobii_stream_engine", Manufacturer="Tobii AB",
                             ManufacturersModelName="Tobii Eye Tracker 5" if info.generation == b"IS5"
                             else info.model.decode(), DeviceSerialNumber=info.serial_number.decode(),
                             StreamEngineVersion=e.version, Firmware=info.firmware_version.decode(),
                             SupportedStreams=supported, Subscriptions=status,
                             NominalSamplingFrequency=hz.value, PupilDiameter=status["gaze_data"],
                             DisplayAreaMm=dict(width=dist(a, b), height=dist(a, c), top_left=a,
                             top_right=b, bottom_left=c, bottom_right=[y+z-x for x,y,z in zip(a,b,c)]))
            eyes, origin_time, presence = (None, None), 0, 0
            refresh, last = 0, now()
            while not self.stop_event.is_set():
                if now() >= refresh:
                    clock = se.Time()
                    before = now()
                    e.call("system_clock", api, C.byref(clock))
                    offset = (before+now())//2-clock.value
                    refresh = now()+1_000_000
                    self.ready.set()
                e.call("wait_for_callbacks", 1, C.byref(dev))
                e.call("device_process_callbacks", dev)
                if now()-last > 2_000_000:
                    raise RuntimeError("超过 2 秒未收到注视点，请检查 USB 和 Tobii 服务")
                while not q.empty():
                    name, d, host = q.get()
                    if name == "user_presence":
                        presence = d[1]
                        continue
                    ts = d.timestamp_us
                    if name == "gaze_origin":
                        eyes = vector(d.left, d.left_validity), vector(d.right, d.right_validity)
                        origin_time = ts
                    elif name == "head_pose":
                        self.emit(Sample("head", ts, host, offset,
                            position=vector(d.position, d.position_validity),
                            rotation=vector(d.rotation, all(d.rotation_validity))))
                    elif name == "gaze_data":
                        pupils = tuple(eye.pupil_mm if eye.pupil_validity == 1 and
                                       0 < eye.pupil_mm < float("inf") else None for eye in (d.left,d.right))
                        if any(pupils):
                            self.emit(Sample("pupil", ts, host, offset, pupils=pupils))
                    elif name == "gaze_point":
                        last = now()
                        self.emit(Sample("gaze", ts, host, offset, vector(d.position, d.validity),
                                         eyes if abs(ts-origin_time) < 80000 else (None, None), presence))
