from __future__ import annotations

import math
from pathlib import Path

MARKER = "RT_PERF_"
MIN_DURATION_S = 120.0


class CaptureError(ValueError):
    pass


def _message(line):
    index = line.find(MARKER)
    if index < 0:
        return ""
    return line[index:].strip()


def parse_capture(text):
    capture = None
    for raw in text.splitlines():
        msg = _message(raw)
        if not msg:
            continue
        parts = msg.split()
        tag = parts[0]
        try:
            if tag == "RT_PERF_BEGIN":
                if len(parts) != 2:
                    raise CaptureError("RT_PERF_BEGIN 格式错误：%s" % msg[:160])
                capture = {
                    "serial": int(parts[1]),
                    "deltas": [],
                    "ended": False,
                    "end_frames": None,
                    "end_duration_s": None,
                }
            elif tag == "RT_PERF_CHUNK":
                if capture is None:
                    continue
                if len(parts) < 5:
                    raise CaptureError("RT_PERF_CHUNK 缺字段：%s" % msg[:160])
                serial = int(parts[1])
                first = int(parts[2])
                count = int(parts[3])
                values = [float(value) for value in parts[4:]]
                if serial != capture["serial"]:
                    continue
                if count != len(values):
                    raise CaptureError("RT_PERF_CHUNK 数量不符：count=%d values=%d" % (count, len(values)))
                if first != len(capture["deltas"]):
                    raise CaptureError("RT_PERF_CHUNK 帧序号不连续：first=%d expected=%d" % (first, len(capture["deltas"])))
                capture["deltas"].extend(values)
            elif tag == "RT_PERF_END":
                if capture is None:
                    continue
                if len(parts) != 4:
                    raise CaptureError("RT_PERF_END 格式错误：%s" % msg[:160])
                serial = int(parts[1])
                count = int(parts[2])
                if serial != capture["serial"]:
                    continue
                if count != len(capture["deltas"]):
                    raise CaptureError("RT_PERF_END 帧数不符：end=%d parsed=%d" % (count, len(capture["deltas"])))
                capture["ended"] = True
                capture["end_frames"] = count
                capture["end_duration_s"] = float(parts[3])
        except ValueError as exc:
            if isinstance(exc, CaptureError):
                raise
            raise CaptureError("RT_PERF 数值格式错误：%s" % msg[:160]) from exc
    return capture


def read_capture(path, offset=0):
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return None
    offset = max(0, int(offset))
    if len(data) < offset:
        offset = 0
    chunk = data[offset:]
    if not chunk:
        return None
    if not chunk.endswith(b"\n"):
        cut = chunk.rfind(b"\n")
        if cut < 0:
            return None
        chunk = chunk[: cut + 1]
    return parse_capture(chunk.decode("utf-8", "replace"))


def percentile(sorted_values, fraction):
    if not sorted_values:
        raise ValueError("empty samples")
    if fraction <= 0.0:
        return float(sorted_values[0])
    if fraction >= 1.0:
        return float(sorted_values[-1])
    rank = (len(sorted_values) - 1) * float(fraction)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    weight = rank - low
    return float(sorted_values[low]) + (float(sorted_values[high]) - float(sorted_values[low])) * weight


def summarize(deltas):
    values = [float(value) for value in deltas]
    if not values:
        raise ValueError("no frame samples")
    if any(not math.isfinite(value) or value <= 0.0 for value in values):
        raise ValueError("frame deltas must be positive finite seconds")
    ordered = sorted(values)
    duration = math.fsum(ordered)
    return {
        "frames": len(ordered),
        "duration_s": duration,
        "avg_fps": len(ordered) / duration,
        "p50_ms": percentile(ordered, 0.50) * 1000.0,
        "p95_ms": percentile(ordered, 0.95) * 1000.0,
        "p99_ms": percentile(ordered, 0.99) * 1000.0,
        "max_ms": ordered[-1] * 1000.0,
    }


def validation_problems(stats, min_duration_s=MIN_DURATION_S):
    problems = []
    frames = int(stats.get("frames") or 0)
    duration = float(stats.get("duration_s") or 0.0)
    avg_fps = float(stats.get("avg_fps") or 0.0)
    values = {key: float(stats.get(key) or 0.0) for key in ("p50_ms", "p95_ms", "p99_ms", "max_ms")}
    if frames <= 0:
        problems.append("frames 必须大于 0")
    if not math.isfinite(duration) or duration <= 0.0:
        problems.append("duration_s 必须是正有限数")
    elif duration + 1e-6 < float(min_duration_s):
        problems.append("有效对局时长 %.3fs 不足 %.1fs" % (duration, float(min_duration_s)))
    if not math.isfinite(avg_fps) or avg_fps <= 0.0:
        problems.append("avg_fps 必须是正有限数")
    elif frames > 0 and duration > 0.0:
        want = frames / duration
        if abs(avg_fps - want) > max(1e-5, abs(want) * 1e-5):
            problems.append("avg_fps 与 frames/duration_s 不一致")
    if any(not math.isfinite(value) or value < 0.0 for value in values.values()):
        problems.append("百分位或最大尖峰不是非负有限数")
    elif not (values["p50_ms"] <= values["p95_ms"] <= values["p99_ms"] <= values["max_ms"]):
        problems.append("百分位必须满足 p50≤p95≤p99≤max")
    return problems


def format_stats(stats):
    return (
        "帧数=%d 有效时长=%.3fs 平均FPS=%.2f p50=%.2fms p95=%.2fms p99=%.2fms 最大尖峰=%.2fms"
        % (
            int(stats["frames"]),
            float(stats["duration_s"]),
            float(stats["avg_fps"]),
            float(stats["p50_ms"]),
            float(stats["p95_ms"]),
            float(stats["p99_ms"]),
            float(stats["max_ms"]),
        )
    )
