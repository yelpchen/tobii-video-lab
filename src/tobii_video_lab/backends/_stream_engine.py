"""Minimal ctypes ABI for the installed Windows x64 Stream Engine 4.25.0.3.

Stream IDs and structure layouts follow the companion Tobii.StreamEngine.Net
interop types. Older 2.x headers differ even in device_create and wait signatures.
"""
import ctypes as C
from pathlib import Path

DLL = Path(r"C:\Program Files\Tobii\Tobii EyeX\tobii_stream_engine.dll")
VERSION = "4.25.0.3"
STORE_OR_TRANSFER = 2
TIMED_OUT = 6
INSUFFICIENT_LICENSE = 2
STREAMS = (
    "gaze_point", "gaze_origin", "eye_position_normalized", "user_presence",
    "head_pose", "gaze_data", "digital_syncport", "diagnostics_image",
    "user_position_guide", "wearable_consumer", "wearable_advanced",
    "wearable_foveated_gaze", "responsive_gaze_point",
)
CALIBRATION = {1: "calibration_2d", 2: "calibration_3d", 4: "calibration_per_eye"}

Handle = C.c_void_p
Int = C.c_int
Float = C.c_float
Time = C.c_int64
Vec2 = Float * 2
Vec3 = Float * 3
Version = Int * 4
UrlReceiver = C.CFUNCTYPE(None, C.c_char_p, Handle)
FrequencyReceiver = C.CFUNCTYPE(None, Float, Handle)
PresenceCallback = C.CFUNCTYPE(None, Int, Time, Handle)


class DeviceInfo(C.Structure):
    _fields_ = [(name, C.c_char * size) for name, size in (
        ("serial_number", 256), ("model", 256), ("generation", 256),
        ("firmware_version", 256), ("integration_id", 128),
        ("hw_calibration_version", 128), ("hw_calibration_date", 128),
        ("lot_id", 128), ("integration_type", 256), ("runtime_build_version", 256),
    )]

    def as_dict(self):
        return {name: getattr(self, name).decode("utf-8", "replace") or None
                for name, _ in self._fields_}


class DisplayArea(C.Structure):
    _fields_ = [("top_left", Vec3), ("top_right", Vec3), ("bottom_left", Vec3)]


class GazePoint(C.Structure):
    _fields_ = [("timestamp_us", Time), ("validity", Int), ("position", Vec2)]


class Eyes(C.Structure):
    _fields_ = [("timestamp_us", Time), ("left_validity", Int), ("left", Vec3),
                ("right_validity", Int), ("right", Vec3)]


class HeadPose(C.Structure):
    _fields_ = [("timestamp_us", Time), ("position_validity", Int), ("position", Vec3),
                ("rotation_validity", Int * 3), ("rotation", Vec3)]


class GazeEye(C.Structure):
    _fields_ = [("origin_validity", Int), ("origin_mm", Vec3),
                ("position_validity", Int), ("position_norm", Vec3),
                ("gaze_validity", Int), ("gaze_mm", Vec3), ("gaze_norm", Vec2),
                ("center_validity", Int), ("center_mm", Vec3),
                ("pupil_validity", Int), ("pupil_mm", Float)]


class GazeData(C.Structure):
    _fields_ = [("timestamp_tracker_us", Time), ("timestamp_us", Time),
                ("left", GazeEye), ("right", GazeEye)]


SAMPLES = {
    "gaze_point": GazePoint, "gaze_origin": Eyes, "eye_position_normalized": Eyes,
    "user_presence": None, "head_pose": HeadPose, "gaze_data": GazeData,
    "user_position_guide": Eyes, "responsive_gaze_point": GazePoint,
}


class EngineError(RuntimeError):
    def __init__(self, operation, code, message):
        self.operation, self.code = operation, code
        super().__init__(f"{operation} [{code}] {message}")


class Engine:
    def __init__(self, path=DLL):
        if C.sizeof(Handle) != 8:
            raise RuntimeError("请使用 x64 Python")
        self.lib = C.CDLL(str(path.resolve(strict=True)))
        self.bind("error_message", Int, result=C.c_char_p)
        self.bind("get_api_version", C.POINTER(Version))
        version = Version()
        self.call("get_api_version", C.byref(version))
        self.version = ".".join(map(str, version))
        if self.version != VERSION:
            raise RuntimeError(f"未核验的 Stream Engine ABI {self.version}，需要 {VERSION}")
        self.bind("api_create", C.POINTER(Handle), Handle, Handle)
        self.bind("api_destroy", Handle)
        self.bind("enumerate_local_device_urls", Handle, UrlReceiver, Handle)
        self.bind("device_create", Handle, C.c_char_p, Int, C.POINTER(Handle))
        self.bind("device_destroy", Handle)
        self.bind("get_device_info", Handle, C.POINTER(DeviceInfo))
        self.bind("get_display_area", Handle, C.POINTER(DisplayArea))
        self.bind("stream_supported", Handle, Int, C.POINTER(Int))
        self.bind("capability_supported", Handle, Int, C.POINTER(Int))
        self.bind("enumerate_output_frequencies", Handle, FrequencyReceiver, Handle)
        self.bind("get_output_frequency", Handle, C.POINTER(Float))
        self.bind("wait_for_callbacks", Int, C.POINTER(Handle))
        self.bind("device_process_callbacks", Handle)

    def bind(self, name, *types, result=Int):
        func = getattr(self.lib, "tobii_" + name)
        func.argtypes, func.restype = types, result

    def call(self, name, *args):
        code = getattr(self.lib, "tobii_" + name)(*args)
        if code and not (name == "wait_for_callbacks" and code == TIMED_OUT):
            message = self.lib.tobii_error_message(code).decode("utf-8", "replace")
            raise EngineError(name, code, message)

    def subscribe(self, device, name, receive):
        # Copy only. The caller retains the callback until the device is released.
        sample = SAMPLES[name]
        if sample is None:
            callback = PresenceCallback(lambda status, ts, _: receive((ts, status)))
        else:
            callback_type = C.CFUNCTYPE(None, C.POINTER(sample), Handle)
            callback = callback_type(lambda ptr, _: receive(sample.from_buffer_copy(ptr.contents)))
        self.bind(name + "_subscribe", Handle, type(callback), Handle)
        self.bind(name + "_unsubscribe", Handle)
        self.call(name + "_subscribe", device, callback, None)
        return callback
