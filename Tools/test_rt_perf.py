from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import rt_perf as R


def test_summary():
    stats = R.summarize([0.010, 0.020, 0.030, 0.040, 0.050])
    assert stats["frames"] == 5
    assert math.isclose(stats["duration_s"], 0.150, rel_tol=0.0, abs_tol=1e-12)
    assert math.isclose(stats["avg_fps"], 5.0 / 0.150, rel_tol=1e-12)
    assert math.isclose(stats["p50_ms"], 30.0, abs_tol=1e-9)
    assert math.isclose(stats["p95_ms"], 48.0, abs_tol=1e-9)
    assert math.isclose(stats["p99_ms"], 49.6, abs_tol=1e-9)
    assert math.isclose(stats["max_ms"], 50.0, abs_tol=1e-9)
    print("PASS 百分位 p50/p95/p99/max、平均 FPS 与有效时长")


def test_parse_and_offset():
    lines = [
        "[20:00:00][  1]LogTemp: Display: RT_PERF_BEGIN 7",
        "noise line",
        "[20:00:01][ 64]LogTemp: Display: RT_PERF_CHUNK 7 0 2 0.010000 0.020000",
        "[20:00:02][128]LogTemp: Display: RT_PERF_CHUNK 7 2 3 0.030000 0.040000 0.050000",
        "[20:00:03][130]LogTemp: Display: RT_PERF_END 7 5 0.150000",
    ]
    capture = R.parse_capture("\n".join(lines) + "\n")
    assert capture["serial"] == 7
    assert capture["deltas"] == [0.01, 0.02, 0.03, 0.04, 0.05]
    assert capture["ended"] is True and capture["end_frames"] == 5
    old = "[20:00:00][  1]LogTemp: Display: RT_PERF_BEGIN 1\nRT_PERF_END 1 0 0.0\n"
    new = "\n".join(lines) + "\n"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.log"
        path.write_bytes((old + new + "RT_PERF_CHUNK 7 5 1 0.02").encode("utf-8"))
        got = R.read_capture(path, len(old.encode("utf-8")))
        assert got["serial"] == 7 and len(got["deltas"]) == 5
        assert R.read_capture(path, 10 ** 9)["serial"] == 7
    print("PASS 日志前缀、分块连续拼接、偏移读取与半行丢弃")


def test_capture_errors():
    bad = [
        "RT_PERF_BEGIN 1\nRT_PERF_CHUNK 1 0 1 0.016\nRT_PERF_CHUNK 1 2 1 0.016\n",
        "RT_PERF_BEGIN 1\nRT_PERF_CHUNK 1 0 2 0.016\n",
        "RT_PERF_BEGIN 1\nRT_PERF_CHUNK 1 0 1 0.016\nRT_PERF_END 1 2 0.032\n",
        "RT_PERF_BEGIN 1\nRT_PERF_CHUNK 1 0 1 bad\n",
    ]
    for text in bad:
        try:
            R.parse_capture(text)
        except R.CaptureError:
            continue
        raise AssertionError("expected CaptureError")
    print("PASS 缺帧、数量不符、结束帧数不符与坏浮点均明确报错")


def test_validation():
    good = R.summarize([0.0168] * 7201)
    assert not R.validation_problems(good)
    short = R.summarize([0.016] * 7200)
    problems = R.validation_problems(short)
    assert any("不足" in item for item in problems)
    broken = dict(good, p95_ms=1.0, p50_ms=2.0)
    assert any("百分位" in item for item in R.validation_problems(broken))
    print("PASS 120 秒时长门槛与统计一致性校验")


def test_source_wiring():
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    for token in (
        "RecordRunFrameCapture(World, DeltaSeconds);",
        "struct FRunFrameCapture",
        "RT_PERF_BEGIN",
        "RT_PERF_CHUNK",
        "RT_PERF_END",
        "bManualPaused || bLevelUpOpen || GateMode != 0",
        ">= 128",
    ):
        assert token in cpp, token
    runner = (TOOLS / "round2_check.py").read_text(encoding="utf-8")
    assert '"rtperf"' in runner
    assert 'if "rtperf" in phases:' in runner
    assert "phase_realtime_perf(run, m)" in runner
    assert "min_seconds=RT.MIN_DURATION_S" in runner
    assert R.MIN_DURATION_S >= 120.0
    playcheck = (TOOLS / "playcheck.py").read_text(encoding="utf-8")
    assert "test_rt_perf.py" in playcheck
    print("PASS C++ 逐帧采集、Python 阶段注册与 playcheck 接线")


def main():
    tests = [test_summary, test_parse_and_offset, test_capture_errors, test_validation, test_source_wiring]
    for test in tests:
        test()
    print("RT_PERF_FIXTURE PASS tests=%d" % len(tests))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
