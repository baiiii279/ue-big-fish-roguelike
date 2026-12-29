import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_baseline as baseline
import perf_density as density


def passed_metrics():
    return {
        "steady": {"p95_ms": 18.0, "p99_ms": 22.0, "over_50ms": 0, "frames": 100},
        "cold": {"over_100ms": 0, "over_33ms": 2, "frames": 100},
    }


def pso_signal(hitches=0):
    return {
        "captured": True,
        "total_creations": 0,
        "graphics_hitches": int(hitches),
        "compute_hitches": 0,
        "previously_precached_hitches": 0,
        "suspected_unhealthy_driver_cache_hitches": 0,
        "driver_cache_suspected_unhealthy": False,
    }


def gate_report(metrics=None, pso=None):
    return {
        "metrics": metrics or passed_metrics(),
        "capture": {"pso": pso_signal() if pso is None else pso},
    }


def test_thresholds_are_fixed():
    assert baseline.GATE_THRESHOLDS["steady_p95_ms_max"] == 18.0
    assert baseline.GATE_THRESHOLDS["steady_p99_ms_max"] == 22.0
    assert baseline.GATE_THRESHOLDS["steady_over_50ms_max"] == 0
    assert baseline.GATE_THRESHOLDS["cold_over_100ms_max"] == 0
    assert baseline.GATE_THRESHOLDS["cold_over_33ms_max"] == 2


def test_gate_boundaries_pass():
    assert baseline.gate_failures(passed_metrics()) == []


def test_gate_fails_each_budget():
    cases = [
        ("steady", "p95_ms", 18.001, "steady_p95_ms"),
        ("steady", "p99_ms", 22.001, "steady_p99_ms"),
        ("steady", "over_50ms", 1, "steady_over_50ms"),
        ("cold", "over_100ms", 1, "cold_over_100ms"),
        ("cold", "over_33ms", 3, "cold_over_33ms"),
    ]
    for window, key, value, prefix in cases:
        metrics = passed_metrics()
        metrics[window][key] = value
        failures = baseline.gate_failures(metrics)
        assert len(failures) == 1, (key, failures)
        assert failures[0].startswith(prefix), (key, failures)


def test_summary_and_windows():
    summary = baseline.summarize([10.0, 20.0, 30.0, 40.0, 50.0])
    assert summary["frames"] == 5
    assert summary["sample_seconds"] == 0.15
    assert abs(summary["avg_fps"] - 33.333) < 0.01
    assert summary["p50_ms"] == 30.0
    assert summary["p95_ms"] == 50.0
    assert summary["p99_ms"] == 50.0
    assert summary["max_ms"] == 50.0
    assert summary["over_20ms"] == 3
    assert summary["over_33ms"] == 2
    assert summary["over_50ms"] == 0
    assert summary["over_100ms"] == 0
    cold, steady = baseline.split_windows([600.0, 600.0, 100.0], 1.0)
    assert len(cold) == 1 and len(steady) == 2
    throttled = baseline.throttle_stats([16.0, 333.0, 333.0, 333.0, 16.0])
    assert throttled["longest_run"] == 3
    assert baseline.throttle_stats([16.0, 333.0, 16.0])["longest_run"] == 1
    capture = {"complete": True, "started": True, "frame_rate_cap": 60.0, "vsync": 0, "hit_sounds": {"events": 1, "loaded": 1}}
    reasons = baseline.invalid_reasons(capture, [16.0, 333.0, 333.0], {"bgm_audible": True, "dilation": 1.0}, {"cold": {"frames": 1}, "steady": {"frames": 1}})
    assert "editor_background_throttle" in reasons


def test_material_warning_lines():
    text = "\n".join([
        "normal line",
        "LogMaterial: Warning: /Game/Game/Art/Env/M_Kenney_grass missing usage flag MATUSAGE_INSTANCED_STATIC_MESHES",
        "LogMaterial: Warning: /Game/Game/Characters/MI_MatchedQ_Bailong missing usage flag MATUSAGE_NANITE",
        "LogMaterial: Warning: other missing usage flag without game path",
    ])
    lines = baseline.material_warning_lines(text)
    assert len(lines) == 2
    assert all("/Game/" in line for line in lines)


def log_text(active=True, done=True, flush_before=False, flush_after=False, warning=False, pso_hitches=0, pso_line=True):
    lines = ["editor startup"]
    if warning:
        lines.append("LogMaterial: Warning: /Game/Game/Art/Env/M_Kenney_grass missing usage flag MATUSAGE_INSTANCED_STATIC_MESHES")
    if flush_before:
        lines.append("[x][  7]LogStreaming: Display: FlushAsyncLoading(398): 1 QueuedPackages, 0 AsyncPackages")
    if active:
        lines.append("[x][  8]LogTemp: Display: PERF_CAPTURE_ACTIVE")
    if flush_after:
        lines.append("[x][ 12]LogStreaming: Display: FlushAsyncLoading(399): 1 QueuedPackages, 0 AsyncPackages")
    lines.append("[x][ 13]LogTemp: Display: HITFX sound variant=0")
    if pso_line:
        signal = pso_signal(pso_hitches)
        lines.append("[x][ 399]LogTemp: Display: PERF_PSO_DONE " + json.dumps(signal, separators=(",", ":")))
    if done:
        lines.append("[x][ 400]LogTemp: Display: PERF_CAPTURE_DONE aborted=0 frames=100 sample_seconds=40.0000")
    return "\n".join(lines)


def test_log_window_ignores_prewarm_flush():
    result = baseline.evaluate_log(log_text(flush_before=True))
    assert result["passed"], result
    assert result["active_marker"] and result["done_marker"]
    assert result["sync_flush_lines"] == []


def test_log_fails_sync_flush_after_active():
    result = baseline.evaluate_log(log_text(flush_after=True))
    assert not result["passed"]
    assert "sync_flush_after_run_active" in result["failures"]
    assert len(result["sync_flush_lines"]) == 1


def test_log_fails_missing_markers_and_usage_warning():
    result = baseline.evaluate_log(log_text(active=False))
    assert "run_active_log_marker_missing" in result["failures"]
    result = baseline.evaluate_log(log_text(done=False))
    assert "run_done_log_marker_missing" in result["failures"]
    result = baseline.evaluate_log(log_text(warning=True))
    assert "material_usage_warning" in result["failures"]
    assert len(result["material_warning_lines"]) == 1


def test_log_requires_and_gates_pso_signal():
    missing = baseline.evaluate_log(log_text(pso_line=False))
    assert not missing["passed"]
    assert "pso_log_signal_missing" in missing["failures"]
    hitch = baseline.evaluate_log(log_text(pso_hitches=1))
    assert not hitch["passed"]
    assert "runtime_pso_creation_hitch" in hitch["failures"]
    healthy = baseline.evaluate_log(log_text())
    assert healthy["passed"], healthy
    assert healthy["pso"]["graphics_hitches"] == 0


def test_evaluate_gate_combines_frame_and_log_failures():
    report = gate_report()
    assert baseline.evaluate_gate(report, log_text())["passed"]
    report["metrics"]["steady"]["p95_ms"] = 18.5
    result = baseline.evaluate_gate(report, log_text(flush_after=True))
    assert not result["passed"]
    assert any("steady_p95_ms" in item for item in result["failures"])
    assert "sync_flush_after_run_active" in result["failures"]


def test_gate_requires_and_gates_pso_report():
    missing = baseline.evaluate_gate(gate_report(pso={}), log_text())
    assert not missing["passed"]
    assert "pso_report_signal_missing" in missing["failures"]
    hitch = baseline.evaluate_gate(gate_report(pso=pso_signal(1)), log_text())
    assert not hitch["passed"]
    assert "runtime_pso_creation_hitch" in hitch["failures"]
    assert baseline.evaluate_gate(gate_report(), log_text())["passed"]


def test_portable_paths_and_command_text():
    inside = baseline.ROOT / "docs" / "qa" / "sample.json"
    outside = baseline.ROOT.parent / "sample.log"
    assert baseline.portable_argument(str(inside)) == "docs/qa/sample.json"
    assert baseline.portable_argument(str(outside)) == "sample.log"
    assert baseline.report_path(inside) == "docs/qa/sample.json"
    assert baseline.report_path(baseline.ROOT / "Saved" / "Logs" / "run.log") == "Saved/Logs/run.log"
    command = baseline.command_text_for_report("Tools/perf_baseline.py", ["--output", str(inside), "--log", str(outside)])
    assert command == "python Tools/perf_baseline.py --output docs/qa/sample.json --log sample.log", command
    assert baseline.engine_root_label(Path("D:/UE_5.8/Engine")) == "UE_5.8/Engine"


def test_embedded_probe_scripts_compile():
    for module in (baseline, density):
        for name in dir(module):
            value = getattr(module, name)
            if name.endswith("_CODE") and isinstance(value, str):
                compile(value, module.__name__ + "." + name, "exec")


def density_metrics(avg_fps=59.0, bad=0.02, p95=17.5, p99=20.0, frames=1000):
    return {
        "frames": frames,
        "avg_fps": avg_fps,
        "p50_ms": 16.67,
        "p95_ms": p95,
        "p99_ms": p99,
        "max_ms": 30.0,
        "over_20ms": int(round(bad * frames)),
        "over_33ms": 0,
        "over_50ms": 0,
        "over_100ms": 0,
    }


def density_baseline():
    return {"metrics": density_metrics(avg_fps=59.0, bad=0.02, p95=17.5, p99=20.0, frames=1000)}


def test_density_boundaries_pass():
    result = density.compare_density(density_metrics(), density_baseline())
    assert result["passed"], result


def test_density_fails_regressions():
    baseline_report = density_baseline()
    assert not density.compare_density(density_metrics(avg_fps=57.0), baseline_report)["passed"]
    assert not density.compare_density(density_metrics(bad=0.05), baseline_report)["passed"]
    assert not density.compare_density(density_metrics(p95=19.0), baseline_report)["passed"]
    assert not density.compare_density(density_metrics(p99=23.0), baseline_report)["passed"]
    result = density.compare_density(density_metrics(avg_fps=57.0, bad=0.05), baseline_report)
    prefixes = {item.split(" ")[0] for item in result["failures"]}
    assert {"density_avg_fps", "density_bad_ratio"} <= prefixes, result


def test_density_median_aggregation():
    samples = [
        density_metrics(avg_fps=59.0, bad=0.05, p95=19.0, p99=23.0),
        density_metrics(avg_fps=59.5, bad=0.01, p95=17.4, p99=18.0),
        density_metrics(avg_fps=59.6, bad=0.02, p95=17.6, p99=19.0),
    ]
    median = density.median_metrics(samples)
    assert median["avg_fps"] == 59.5
    assert median["p95_ms"] == 17.6
    assert median["p99_ms"] == 19.0
    assert median["over_20ms"] == 20
    assert median["frames"] == 1000


def density_samples(metrics):
    return [{"index": index, "metrics": item} for index, item in enumerate(metrics)]


def test_density_gate_rejects_worst_outlier_despite_best_sample():
    base = density_baseline()
    base["samples"] = density_samples([density_metrics(avg_fps=59.0, bad=0.02, p95=17.5, p99=20.0) for _ in range(3)])
    after = density_samples([
        density_metrics(avg_fps=59.0, bad=0.02, p95=17.5, p99=20.0),
        density_metrics(avg_fps=59.0, bad=0.10, p95=17.5, p99=20.0),
        density_metrics(avg_fps=60.0, bad=0.0, p95=17.0, p99=18.0),
    ])
    result = density.compare_density_samples(after, base)
    assert not result["passed"]
    assert any(item.startswith("density_worst_bad_ratio") for item in result["failures"]), result
    assert not any(item.startswith("density_median_bad_ratio") for item in result["failures"]), result


def test_density_gate_rejects_median_regression_despite_good_best_sample():
    base = density_baseline()
    base["samples"] = density_samples([density_metrics(avg_fps=59.0, bad=0.02, p95=17.5, p99=20.0) for _ in range(3)])
    after = density_samples([
        density_metrics(avg_fps=59.0, bad=0.10, p95=17.5, p99=20.0),
        density_metrics(avg_fps=59.0, bad=0.12, p95=17.5, p99=20.0),
        density_metrics(avg_fps=60.0, bad=0.0, p95=17.0, p99=18.0),
    ])
    result = density.compare_density_samples(after, base)
    assert not result["passed"]
    assert any(item.startswith("density_median_bad_ratio") for item in result["failures"]), result


def test_density_capture_waits_for_done_log_without_polling():
    class FakeSession:
        def __init__(self):
            self.calls = 0

        def run(self, code):
            self.calls += 1
            return 'DENSITY_CAPTURE|{"complete":true,"aborted":false,"deltas_ms":[]}'

    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "editor.log"
        session = FakeSession()
        log.write_text("startup\n", encoding="utf-8")
        try:
            density.read_capture_after_done(session, log, 0, 0.05)
        except TimeoutError:
            pass
        else:
            raise AssertionError("missing completion marker did not time out")
        assert session.calls == 0, session.calls
        log.write_text("startup\nPERF_CAPTURE_DONE aborted=0 frames=1\n", encoding="utf-8")
        capture = density.read_capture_after_done(session, log, 0, 0.2)
        assert capture["complete"]
        assert session.calls == 1, session.calls


def test_log_marker_wait_uses_byte_offsets():
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "editor.log"
        log.write_text("启动日志\n" * 100, encoding="utf-8")
        offset = log.stat().st_size
        with log.open("a", encoding="utf-8") as handle:
            handle.write("PERF_CAPTURE_DONE aborted=0 frames=1\n")
        text = baseline.wait_for_log_marker(log, baseline.RUN_DONE_MARKER, offset, 0.2)
        assert "PERF_CAPTURE_DONE" in text


def test_density_invalidates_pending_enemy_spawns():
    capture = {"complete": True, "started": True, "frame_rate_cap": 60.0, "vsync": 0}
    state = {"dilation": 1.0, "small": 150, "pending_enemies": 1}
    start = state | {"pending_enemies": 0}
    reasons = density.density_invalid_reasons(capture, [16.0], state, start, state)
    assert "pending_enemy_spawns" in reasons


def test_density_best_sample_selection():
    samples = [
        {"index": 0, "metrics": density_metrics(avg_fps=58.0, bad=0.05)},
        {"index": 1, "metrics": density_metrics(avg_fps=59.5, bad=0.01)},
        {"index": 2, "metrics": density_metrics(avg_fps=59.0, bad=0.02)},
    ]
    assert density.select_best_sample(samples)["index"] == 1


if __name__ == "__main__":
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            function()
            print("PASS", name)
    print("PERF_GATE_TEST_PASS")
