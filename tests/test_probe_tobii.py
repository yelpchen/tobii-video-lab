import ctypes as C
import json
from contextlib import ExitStack

import pytest

from tools import probe_tobii as probe
from tobii_video_lab.backends import _stream_engine as se


def test_425_x64_layout():
    sizes = {se.DeviceInfo: 2048, se.DisplayArea: 36, se.GazePoint: 24, se.Eyes: 40,
             se.HeadPose: 48, se.GazeEye: 80, se.GazeData: 176}
    for data_type, size in sizes.items():
        assert C.sizeof(data_type) == size
    assert se.GazeEye.pupil_mm.offset == 76
    assert se.HeadPose.rotation.offset == 36
    assert se.STREAMS.index("gaze_data") == 5
    assert len(se.STREAMS) == 13


def test_rate_validity_and_offscreen_are_distinct():
    points = [se.GazePoint(0, 1, (0.2, 0.5)), se.GazePoint(30000, 0, (0.1, 0.5)),
              se.GazePoint(60500, 1, (0.3, 1.5))]
    stats = probe.statistics("gaze_point", points, 0.1)
    assert stats["measured_hz"] == pytest.approx(2e6 / 60500)
    assert stats["valid_ratio"] == pytest.approx(2 / 3)
    assert stats["on_screen_ratio_of_valid"] == 0.5
    assert probe.decode("gaze_point", points[2])["position_norm"][1] == 1.5
    assert probe.decode("gaze_point", points[1])["position_norm"] is None


def test_missing_and_invalid_samples():
    empty = probe.statistics("gaze_origin", [], 3)
    assert empty["measured_hz"] is empty["valid_ratio"] is empty["example"] is None
    point = se.GazePoint(123, 1, (float("nan"), 0))
    assert probe.decode("gaze_point", point)["valid"] is False
    stats = probe.statistics("gaze_point", [point, point], 3)
    assert stats["measured_hz"] is None
    assert stats["non_increasing_timestamps"] == 1
    json.dumps(stats, allow_nan=False)


def test_presence_is_an_event():
    stats = probe.statistics("user_presence", [(1, 2), (100, 1)], 3)
    assert stats["measured_hz"] is stats["median_interval_hz"] is None
    assert stats["example"]["status"] == 2


def test_display_area_uses_3d_distances():
    area = se.DisplayArea((0, 0, 0), (6, 0, 0), (0, -4, -3))
    result = probe.display_area(area)
    assert (result["width"], result["height"]) == (6, 5)
    assert result["bottom_right_derived"] == [6, -4, -3]


def test_permission_denied_and_cleanup(monkeypatch):
    released = []

    class Device:
        def subscribe(self, device, name, receive):
            if name == "gaze_data":
                raise se.EngineError(name, 2, "denied")
            assert name == "gaze_point"
            receive(se.GazePoint(1, 1, (0.3, 0.5)))
            receive(se.GazePoint(30001, 1, (0.4, 0.5)))
            return object()

        def call(self, operation, device):
            released.append(operation)

    ticks = iter([0, 3.01, 3.02])
    monkeypatch.setattr(probe, "perf_counter", lambda: next(ticks))
    report = {"stream_supported": {"gaze_data": True, "gaze_point": True, "head_pose": False}}
    with ExitStack() as cleanup:
        probe.measure(Device(), None, report, cleanup, [])
    assert released == ["gaze_point_unsubscribe"]
    assert report["subscriptions"]["head_pose"]["status"] == "unsupported"
    assert report["pupil_diameter"]["status"] == "insufficient_license"
    assert not report["pupil_diameter"]["enabled"]
    assert "gaze_data" not in report["measurements"]


def test_pupil_requires_valid_positive_observation():
    data = se.GazeData()
    data.left.pupil_mm = 3.0
    subscribed = {"status": "subscribed"}
    assert not probe.pupil_status(subscribed, [data])["enabled"]
    data.left.pupil_validity = 1
    assert probe.pupil_status(subscribed, [data])["enabled"]
    data.left.pupil_mm = -1
    assert not probe.pupil_status(subscribed, [data])["enabled"]


def test_empty_enumeration_writes_diagnostic_json(tmp_path, monkeypatch):
    operations = []

    class NoDevice:
        version = se.VERSION

        def call(self, name, *args):
            operations.append(name)

    monkeypatch.setattr(se, "Engine", NoDevice)
    monkeypatch.setattr(probe, "services", lambda: {"Tobii Service": "stopped"})
    output = tmp_path / "探测" / "result.json"
    assert probe.main(["--output", str(output)]) == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    assert operations == ["api_create", "enumerate_local_device_urls", "api_destroy"]
    assert report["status"] == "error"
    assert report["services"]["Tobii Service"] == "stopped"
    assert "Tobii Experience" in report["advice"]
    assert "measurements" not in report
    assert not output.with_suffix(".json.tmp").exists()
