"""M0 hardware probe. No simulated input, device reconfiguration or calibration."""
import argparse
import ctypes as C
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tobii_video_lab.backends import _stream_engine as se  # noqa: E402

DURATION = 3.0


def vector(values, valid):
    return list(values) if valid == 1 and all(map(math.isfinite, values)) else None


def decode(name, sample):
    if name == "user_presence":
        ts, status = sample
        return {"timestamp_us": ts, "status": status, "valid": status in (1, 2)}
    record = {"timestamp_us": sample.timestamp_us}
    if isinstance(sample, se.GazePoint):
        xy = vector(sample.position, sample.validity)
        record.update(position_norm=xy, valid=xy is not None,
                      on_screen=all(0 <= v <= 1 for v in xy) if xy is not None else None)
    elif isinstance(sample, se.Eyes):
        left = vector(sample.left, sample.left_validity)
        right = vector(sample.right, sample.right_validity)
        record.update(left=left, right=right, units="mm" if name == "gaze_origin" else "normalized",
                      valid=left is not None or right is not None)
    elif isinstance(sample, se.HeadPose):
        position = vector(sample.position, sample.position_validity)
        rotation = [v if ok == 1 and math.isfinite(v) else None
                    for v, ok in zip(sample.rotation, sample.rotation_validity)]
        record.update(position_mm=position, rotation_rad=rotation,
                      valid=position is not None and None not in rotation)
    elif isinstance(sample, se.GazeData):
        record.update(timestamp_tracker_us=sample.timestamp_tracker_us, valid=False)
        for side in ("left", "right"):
            eye = getattr(sample, side)
            xy = vector(eye.gaze_norm, eye.gaze_validity)
            pupil = eye.pupil_mm
            if eye.pupil_validity != 1 or not math.isfinite(pupil) or pupil <= 0:
                pupil = None
            record[side] = {"gaze_norm": xy, "pupil_diameter_mm": pupil}
            record["valid"] |= xy is not None
    return record


def statistics(name, samples, elapsed):
    rows = [decode(name, sample) for sample in samples]
    valid = [row for row in rows if row["valid"]]
    delta = [b["timestamp_us"] - a["timestamp_us"] for a, b in zip(rows, rows[1:])]
    positive = [d for d in delta if d > 0]
    periodic = name != "user_presence"
    result = {
        "kind": "periodic" if periodic else "event",
        "count": len(rows), "valid_count": len(valid),
        "valid_ratio": len(valid) / len(rows) if rows else None,
        "measured_hz": len(delta) * 1e6 / sum(delta)
        if periodic and delta and len(delta) == len(positive) else None,
        "median_interval_hz": 1e6 / median(positive) if periodic and positive else None,
        "callbacks_per_second": len(rows) / elapsed,
        "non_increasing_timestamps": len(delta) - len(positive),
        "example": next(iter(valid or rows), None),
    }
    if name in ("gaze_point", "responsive_gaze_point"):
        inside = sum(row["on_screen"] for row in valid)
        result.update(on_screen_count=inside,
                      on_screen_ratio_of_valid=inside / len(valid) if valid else None)
    return result


def display_area(area):
    a, b, c = list(area.top_left), list(area.top_right), list(area.bottom_left)
    width, height = math.dist(a, b), math.dist(a, c)
    if not (0 < width < math.inf and 0 < height < math.inf):
        raise ValueError("无效显示区域")
    return {"top_left": a, "top_right": b, "bottom_left": c,
            "bottom_right_derived": [y + z - x for x, y, z in zip(a, b, c)],
            "width": width, "height": height}


def metadata(engine, device, report):
    errors = report["query_errors"] = {}

    def query(name, *args):
        try:
            engine.call(name, device, *args)
            return True
        except se.EngineError as exc:
            errors[name] = str(exc)
            return False

    area = se.DisplayArea()
    report["display_area_mm"] = None
    if query("get_display_area", C.byref(area)):
        try:
            report["display_area_mm"] = display_area(area)
        except ValueError as exc:
            errors["get_display_area"] = str(exc)
    freqs = []
    receiver = se.FrequencyReceiver(lambda hz, _: freqs.append(hz))
    report["output_frequencies_hz"] = (
        freqs if query("enumerate_output_frequencies", receiver, None) else None
    )
    hz = se.Float()
    report["current_output_frequency_hz"] = (
        hz.value if query("get_output_frequency", C.byref(hz)) else None
    )
    for key, method, entries in [
        ("stream_supported", "stream_supported", enumerate(se.STREAMS)),
        ("calibration_capabilities", "capability_supported", se.CALIBRATION.items()),
    ]:
        flags = report[key] = {}
        for idx, name in entries:
            result = se.Int()
            try:
                engine.call(method, device, idx, C.byref(result))
                flags[name] = bool(result.value)
            except se.EngineError as exc:
                flags[name] = None
                errors[name] = str(exc)


def pupil_status(subscription, samples):
    result = {"enabled": False, "source": "gaze_data"}
    if subscription["status"] != "subscribed":
        return dict(result, status=subscription["status"])
    count = sum(any(decode("gaze_data", s)[side]["pupil_diameter_mm"] is not None
                    for side in ("left", "right")) for s in samples)
    return dict(result, valid_count=count, enabled=count > 0,
                status="observed" if count else "no_valid_samples")


def measure(engine, device, report, cleanup, callbacks):
    subscriptions = report["subscriptions"] = {}
    buffers = {}
    for name, supported in report["stream_supported"].items():
        if not supported:
            subscriptions[name] = {"status": "unsupported" if supported is False else "unknown"}
        elif name not in se.SAMPLES:
            subscriptions[name] = {"status": "not_probed"}
        else:
            samples = []
            try:
                callback = engine.subscribe(device, name, samples.append)
            except se.EngineError as exc:
                status = "insufficient_license" if exc.code == se.INSUFFICIENT_LICENSE else "failed"
                subscriptions[name] = {"status": status, "code": exc.code, "error": str(exc)}
                continue
            callbacks.append(callback)
            cleanup.callback(engine.call, name + "_unsubscribe", device)
            subscriptions[name] = {"status": "subscribed"}
            buffers[name] = samples

    start = perf_counter()
    while buffers and perf_counter() - start < DURATION:
        engine.call("wait_for_callbacks", 1, C.byref(device))
        if perf_counter() - start >= DURATION:
            break
        engine.call("device_process_callbacks", device)
    elapsed = perf_counter() - start
    report["elapsed_s"] = elapsed
    report["measurements"] = {name: statistics(name, samples, min(elapsed, DURATION))
                              for name, samples in buffers.items()}
    report["pupil_diameter"] = pupil_status(subscriptions["gaze_data"], buffers.get("gaze_data", []))
    if report["measurements"].get("gaze_point", {}).get("measured_hz") is None:
        raise RuntimeError("未获取可计算采样率的注视点时间戳，请检查连接和订阅权限")


def probe(report, serial):
    engine = se.Engine()
    report["dll_version"] = engine.version
    api = se.Handle()
    callbacks = []
    with ExitStack() as cleanup:
        engine.call("api_create", C.byref(api), None, None)
        cleanup.callback(engine.call, "api_destroy", api)
        urls = report["device_urls"] = []
        receiver = se.UrlReceiver(lambda url, _: urls.append(url.decode("utf-8", "replace")))
        engine.call("enumerate_local_device_urls", api, receiver, None)
        if not urls:
            raise RuntimeError("未枚举到 Tobii 设备")
        if len(urls) > 1 and not serial:
            raise RuntimeError("发现多台设备，请用 --serial 指定序列号")
        for url in urls:
            device = se.Handle()
            with ExitStack() as session:
                engine.call("device_create", api, url.encode(), se.STORE_OR_TRANSFER, C.byref(device))
                session.callback(engine.call, "device_destroy", device)
                info = se.DeviceInfo()
                engine.call("get_device_info", device, C.byref(info))
                if serial and info.as_dict()["serial_number"] != serial:
                    continue
                report.update(device_url=url, device=info.as_dict())
                metadata(engine, device, report)
                measure(engine, device, report, session, callbacks)
                return
        raise RuntimeError("未找到指定序列号的设备")


def services():
    result = {}
    for name in ("Tobii Service", "TobiiGeneric", "TobiiIS5LEYETRACKER5"):
        try:
            check = subprocess.run(["sc.exe", "query", name], capture_output=True, timeout=4)
            result[name] = {"exit_code": check.returncode,
                            "details": check.stdout.decode("mbcs", "replace").strip()}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result[name] = {"error": str(exc)}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="Only sample the matching tracker")
    parser.add_argument("--output", type=Path, default=ROOT / "hardware_probe.json")
    args = parser.parse_args(argv)
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "backend": "tobii_stream_engine", "dll_path": str(se.DLL),
        "python": platform.python_version(), "architecture": platform.machine(),
        "field_of_use": "store_or_transfer", "requested_duration_s": DURATION,
    }
    try:
        probe(report, args.serial)
        report["status"] = "ok"
    except (OSError, RuntimeError, AttributeError) as exc:
        report.update(status="error", error=str(exc), services=services(),
                      advice="请检查 USB、Tobii Experience 设备状态、Tobii Service 和 "
                             "TobiiIS5LEYETRACKER5 服务，确认系统驱动与 DLL 版本。")
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(payload + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(f"{report['status']}  {args.output}")
    if report["status"] != "ok":
        print(report["error"], report["advice"], file=sys.stderr)
        return 1
    for name, stats in report["measurements"].items():
        print(name, stats["count"], "Hz", stats["measured_hz"], "valid", stats["valid_ratio"])
    print("pupil_diameter", report["pupil_diameter"]["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
