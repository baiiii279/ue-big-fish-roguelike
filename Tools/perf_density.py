import argparse
import datetime
import json
import sys
import time
from pathlib import Path

from ue_guard import EnvironmentBusyError, PerformanceEnvironmentMonitor
from ue_session import ROOT, UESession
import perf_baseline

SCHEMA = "bigfish.perf.density.v1"
TARGET_ENEMIES = 150
DENSITY_DURATION = 15.0
SETTLE_SECONDS = 10.0
FRAME_RATE_CAP = 60.0
DEFAULT_BASELINE = ROOT / "docs" / "qa" / "perf-density-baseline-176.json"
DENSITY_TOLERANCE = {
    "avg_fps_drop": 1.0,
    "bad_ratio_increase": 0.01,
    "p95_increase_ms": 1.0,
    "p99_increase_ms": 1.5,
}
SMALL_ENEMY_CLASSES = ("BP_Enemy_Normal_C", "BP_Enemy_Fast_C", "BP_Enemy_Heavy_C")

SETUP_CODE = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg = unreal.get_default_object(unreal.load_class(None, '/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth', 999999.0)
cfg.set_editor_property('BaseXPToLevel', 999999)
gm_bp = unreal.load_asset('/Game/Game/Core/BP_GameMode')
unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(gm_bp, 'Elapsed', True)
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
for key in ('EnemyNormalHealth', 'EnemyFastHealth', 'EnemyHeavyHealth'):
    try:
        cfg.set_editor_property(key, 1000000000.0)
    except Exception:
        pass
for index in range(1, 6):
    try:
        cfg.set_editor_property('SpawnCap%d' % index, 151)
    except Exception:
        pass
cfg.set_editor_property('SpawnBatch3', 1)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('DENSITY_SETUP|ok')
'''

STATE_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
gm = unreal.GameplayStatics.get_game_mode(w) if w else None
if not w or not gm:
    print('DENSITY_STATE|' + json.dumps({'no_game': True}))
else:
    small = 0
    for actor in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        if actor.get_class().get_name() not in ('BP_Enemy_Normal_C', 'BP_Enemy_Fast_C', 'BP_Enemy_Heavy_C'):
            continue
        try:
            tags = [str(tag) for tag in actor.tags]
            if any(tag.startswith('R8MidBoss') for tag in tags):
                continue
        except Exception:
            pass
        small += 1
    item = {
        'no_game': False,
        'active': bool(gm.get_editor_property('bRunActive')),
        'ended': bool(gm.get_editor_property('bRunEnded')),
        'paused': bool(gm.get_editor_property('bManualPaused')),
        'levelup': bool(gm.get_editor_property('bLevelUpOpen')),
        'gate': int(gm.get_editor_property('GateMode')),
        'elapsed': float(gm.get_editor_property('Elapsed')),
        'dilation': float(unreal.GameplayStatics.get_global_time_dilation(w)),
        'small': small,
    }
    try:
        pool = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w)))
        item['pending_enemies'] = int((pool.get('budget') or {}).get('pending_enemies', 0))
    except Exception:
        item['pending_enemies'] = 0
    spawner_cls = unreal.load_class(None, '/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C')
    spawners = [a for a in unreal.GameplayStatics.get_all_actors_of_class(w, spawner_cls) if a and unreal.SystemLibrary.is_valid(a)]
    if spawners:
        spawner = spawners[0]
        try:
            item['spawner_elapsed'] = float(spawner.get_editor_property('Elapsed'))
            item['spawner_total'] = int(spawner.get_editor_property('TotalSpawned'))
            item['spawner_timer'] = float(spawner.get_editor_property('SpawnTimer'))
        except Exception:
            pass
    print('DENSITY_STATE|' + json.dumps(item))
'''

TIMELINE_ISOLATION_CODE = r'''
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
gm = unreal.GameplayStatics.get_game_mode(w)
gm.set_editor_property('Elapsed', -3600.0)
print('DENSITY_TIMELINE|-3600.0')
'''

DILATION_CODE = r'''
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, __VALUE__)
print('DENSITY_DILATION|' + str(__VALUE__))
'''

ARM_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.SystemLibrary.execute_console_command(w, 't.MaxFPS 60')
unreal.SystemLibrary.execute_console_command(w, 'r.VSync 0')
ok = bool(unreal.BigFishRunLibrary.start_perf_capture(w, __DURATION__, 0.0))
print('DENSITY_ARM|' + json.dumps({'ok': ok}))
'''

CAPTURE_CODE = r'''
import unreal
print('DENSITY_CAPTURE|' + unreal.BigFishRunLibrary.get_perf_capture_report())
'''


def bad_frame_ratio(metrics):
    frames = int(metrics.get("frames", 0))
    if frames <= 0:
        return 0.0
    return float(metrics.get("over_20ms", 0)) / float(frames)


def median_metrics(samples):
    keys = ["frames", "sample_seconds", "avg_fps", "p50_ms", "p95_ms", "p99_ms", "max_ms", "over_20ms", "over_33ms", "over_50ms", "over_100ms"]
    result = {}
    for key in keys:
        values = sorted(float(item.get(key, 0.0)) for item in samples)
        middle = len(values) // 2
        if len(values) % 2:
            median = values[middle]
        else:
            median = (values[middle - 1] + values[middle]) / 2.0
        if key in ("frames", "over_20ms", "over_33ms", "over_50ms", "over_100ms"):
            result[key] = int(round(median))
        else:
            result[key] = round(median, 3)
    return result


def density_view(metrics):
    metrics = metrics or {}
    return {
        "frames": int(metrics.get("frames", 0)),
        "avg_fps": float(metrics.get("avg_fps", 0.0)),
        "bad_ratio": bad_frame_ratio(metrics),
        "p95_ms": float(metrics.get("p95_ms", 0.0)),
        "p99_ms": float(metrics.get("p99_ms", 0.0)),
    }


def worst_density_metrics(samples):
    views = [density_view(sample.get("metrics") or {}) for sample in samples]
    if not views:
        return density_view({})
    return {
        "frames": min(item["frames"] for item in views),
        "avg_fps": min(item["avg_fps"] for item in views),
        "bad_ratio": max(item["bad_ratio"] for item in views),
        "p95_ms": max(item["p95_ms"] for item in views),
        "p99_ms": max(item["p99_ms"] for item in views),
    }


def select_best_sample(samples):
    return max(samples, key=lambda sample: float((sample.get("metrics") or {}).get("avg_fps", 0.0)))


def compare_density(metrics, baseline, tolerance=None):
    limits = dict(DENSITY_TOLERANCE)
    if tolerance:
        limits.update(tolerance)
    base = baseline.get("metrics") or {}
    failures = []
    if int(metrics.get("frames", 0)) <= 0:
        failures.append("density_no_frames")
    if int(base.get("frames", 0)) <= 0:
        failures.append("density_baseline_has_no_frames")
    after_avg = float(metrics.get("avg_fps", 0.0))
    base_avg = float(base.get("avg_fps", 0.0))
    if after_avg < base_avg - float(limits["avg_fps_drop"]):
        failures.append(f"density_avg_fps {after_avg} < baseline {base_avg} - {limits['avg_fps_drop']}")
    after_bad = bad_frame_ratio(metrics)
    base_bad = bad_frame_ratio(base)
    if after_bad > base_bad + float(limits["bad_ratio_increase"]):
        failures.append(f"density_bad_ratio {after_bad:.4f} > baseline {base_bad:.4f} + {limits['bad_ratio_increase']:.4f}")
    after_p95 = float(metrics.get("p95_ms", 0.0))
    base_p95 = float(base.get("p95_ms", 0.0))
    if after_p95 > base_p95 + float(limits["p95_increase_ms"]):
        failures.append(f"density_p95_ms {after_p95} > baseline {base_p95} + {limits['p95_increase_ms']}")
    after_p99 = float(metrics.get("p99_ms", 0.0))
    base_p99 = float(base.get("p99_ms", 0.0))
    if after_p99 > base_p99 + float(limits["p99_increase_ms"]):
        failures.append(f"density_p99_ms {after_p99} > baseline {base_p99} + {limits['p99_increase_ms']}")
    return {
        "passed": not failures,
        "failures": failures,
        "tolerance": limits,
        "metrics": metrics,
        "baseline_metrics": base,
        "delta": {
            "avg_fps": round(after_avg - base_avg, 3),
            "bad_ratio": round(after_bad - base_bad, 5),
            "p95_ms": round(after_p95 - base_p95, 3),
            "p99_ms": round(after_p99 - base_p99, 3),
        },
    }


def compare_density_views(after, base, tolerance, label):
    limits = dict(DENSITY_TOLERANCE)
    if tolerance:
        limits.update(tolerance)
    failures = []
    if int(after.get("frames", 0)) <= 0:
        failures.append(f"density_{label}_no_frames")
    if int(base.get("frames", 0)) <= 0:
        failures.append(f"density_{label}_baseline_has_no_frames")
    after_avg = float(after.get("avg_fps", 0.0))
    base_avg = float(base.get("avg_fps", 0.0))
    if after_avg < base_avg - float(limits["avg_fps_drop"]):
        failures.append(f"density_{label}_avg_fps {after_avg} < baseline {base_avg} - {limits['avg_fps_drop']}")
    after_bad = float(after.get("bad_ratio", 0.0))
    base_bad = float(base.get("bad_ratio", 0.0))
    if after_bad > base_bad + float(limits["bad_ratio_increase"]):
        failures.append(f"density_{label}_bad_ratio {after_bad:.4f} > baseline {base_bad:.4f} + {limits['bad_ratio_increase']:.4f}")
    after_p95 = float(after.get("p95_ms", 0.0))
    base_p95 = float(base.get("p95_ms", 0.0))
    if after_p95 > base_p95 + float(limits["p95_increase_ms"]):
        failures.append(f"density_{label}_p95_ms {after_p95} > baseline {base_p95} + {limits['p95_increase_ms']}")
    after_p99 = float(after.get("p99_ms", 0.0))
    base_p99 = float(base.get("p99_ms", 0.0))
    if after_p99 > base_p99 + float(limits["p99_increase_ms"]):
        failures.append(f"density_{label}_p99_ms {after_p99} > baseline {base_p99} + {limits['p99_increase_ms']}")
    return failures


def compare_density_samples(samples, baseline, tolerance=None):
    limits = dict(DENSITY_TOLERANCE)
    if tolerance:
        limits.update(tolerance)
    after_median = density_view(median_metrics([sample.get("metrics") or {} for sample in samples]))
    after_worst = worst_density_metrics(samples)
    baseline_samples = baseline.get("samples") or []
    if baseline_samples:
        baseline_median = density_view(median_metrics([sample.get("metrics") or {} for sample in baseline_samples]))
        baseline_worst = worst_density_metrics(baseline_samples)
    else:
        baseline_median = density_view(baseline.get("metrics") or {})
        baseline_worst = baseline_median
    failures = []
    failures.extend(compare_density_views(after_median, baseline_median, limits, "median"))
    failures.extend(compare_density_views(after_worst, baseline_worst, limits, "worst"))
    return {
        "passed": not failures,
        "failures": failures,
        "tolerance": limits,
        "metrics": after_median,
        "baseline_metrics": baseline_median,
        "median": after_median,
        "worst": after_worst,
        "baseline_median": baseline_median,
        "baseline_worst": baseline_worst,
        "median_delta": {
            "avg_fps": round(after_median["avg_fps"] - baseline_median["avg_fps"], 3),
            "bad_ratio": round(after_median["bad_ratio"] - baseline_median["bad_ratio"], 5),
            "p95_ms": round(after_median["p95_ms"] - baseline_median["p95_ms"], 3),
            "p99_ms": round(after_median["p99_ms"] - baseline_median["p99_ms"], 3),
        },
        "worst_delta": {
            "avg_fps": round(after_worst["avg_fps"] - baseline_worst["avg_fps"], 3),
            "bad_ratio": round(after_worst["bad_ratio"] - baseline_worst["bad_ratio"], 5),
            "p95_ms": round(after_worst["p95_ms"] - baseline_worst["p95_ms"], 3),
            "p99_ms": round(after_worst["p99_ms"] - baseline_worst["p99_ms"], 3),
        },
        "delta": {
            "avg_fps": round(after_median["avg_fps"] - baseline_median["avg_fps"], 3),
            "bad_ratio": round(after_median["bad_ratio"] - baseline_median["bad_ratio"], 5),
            "p95_ms": round(after_median["p95_ms"] - baseline_median["p95_ms"], 3),
            "p99_ms": round(after_median["p99_ms"] - baseline_median["p99_ms"], 3),
        },
    }


def density_invalid_reasons(capture, deltas, state, start_state, end_state):
    reasons = []
    if not capture.get("complete"):
        reasons.append("capture_incomplete")
    if capture.get("aborted"):
        reasons.append("capture_aborted")
    if not capture.get("started") or not deltas:
        reasons.append("no_gameplay_frames")
    if abs(float(capture.get("frame_rate_cap", -1.0)) - FRAME_RATE_CAP) > 0.1:
        reasons.append("frame_rate_cap_mismatch")
    if int(capture.get("vsync", -1)) != 0:
        reasons.append("vsync_enabled")
    if abs(float(state.get("dilation") or 0.0) - 1.0) > 0.001:
        reasons.append("time_dilation_not_normal")
    if int(start_state.get("small", 0)) != TARGET_ENEMIES:
        reasons.append("density_not_150_before_capture")
    if int(end_state.get("small", 0)) != TARGET_ENEMIES:
        reasons.append("density_not_150_after_capture")
    if int(start_state.get("pending_enemies", 0)) != 0 or int(end_state.get("pending_enemies", 0)) != 0:
        reasons.append("pending_enemy_spawns")
    return sorted(set(reasons))


def marked_json(output, marker):
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise RuntimeError(f"Missing {marker} in remote output: {output[-500:]}")


def read_state(session):
    return marked_json(session.run(STATE_CODE), "DENSITY_STATE|")


def read_capture_after_done(session, log_path, offset, timeout):
    perf_baseline.wait_for_log_marker(log_path, perf_baseline.RUN_DONE_MARKER, offset, timeout)
    return marked_json(session.run(CAPTURE_CODE), "DENSITY_CAPTURE|")


def wait_for(session, predicate, timeout, description):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = read_state(session)
        if not last.get("no_game") and predicate(last):
            return last
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {description}: {last}")


def write_report(report, output_path):
    compact = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    print("PERF_DENSITY_REPORT|" + compact, flush=True)
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("PERF_DENSITY_WRITTEN|" + str(path.resolve()), flush=True)
    if report.get("status") == "valid":
        print("PERF_DENSITY_VALID", flush=True)
    elif report.get("status") == "invalid":
        print("PERF_DENSITY_INVALID|" + ",".join(report.get("invalid_reasons", [])), flush=True)
    else:
        print("PERF_DENSITY_ERROR|" + report.get("error", "unknown"), flush=True)
    if report.get("gate") and report.get("status") == "valid":
        if report["gate"].get("passed"):
            print("PERF_DENSITY_PASS", flush=True)
        else:
            print("PERF_DENSITY_FAIL|" + "; ".join(report["gate"].get("failures", [])), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=DENSITY_DURATION)
    parser.add_argument("--output", default="")
    parser.add_argument("--log", default="")
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--no-baseline", action="store_true")
    parser.add_argument("--label", default="")
    parser.add_argument("--editor-timeout", type=float, default=180.0)
    parser.add_argument("--build-timeout", type=float, default=180.0)
    parser.add_argument("--sample-timeout", type=float, default=60.0)
    args = parser.parse_args()
    if args.duration <= 0.0:
        parser.error("--duration must be positive")
    if args.samples < 1:
        parser.error("--samples must be at least 1")
    baseline_path = None if args.no_baseline else Path(args.baseline)
    log_path = Path(args.log) if args.log else ROOT / "Saved" / "Logs" / "BigFishRoguelike.log"
    report = {
        "schema": SCHEMA,
        "status": "error",
        "valid": False,
        "invalid_reasons": [],
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "label": args.label,
        "command": perf_baseline.command_text_for_report("Tools/perf_density.py", sys.argv[1:]),
        "git": perf_baseline.git_info(),
        "environment": perf_baseline.environment_info(UESession().editor),
        "environment_health": {},
        "config": {
            "map": "/Game/Game/Maps/L_Arena",
            "resolution": [1280, 720],
            "offscreen": True,
            "audio": True,
            "time_dilation": 1.0,
            "frame_rate_cap_requested": FRAME_RATE_CAP,
            "vsync": 0,
            "duration_seconds": args.duration,
            "samples": args.samples,
            "target_enemies": TARGET_ENEMIES,
            "settle_seconds": SETTLE_SECONDS,
            "first_frame_excluded": True,
            "spawn_timing": "automatic",
            "manual_spawn_calls": 0,
            "temporary_memory_overrides": {
                "PlayerMaxHealth": 999999.0,
                "BaseXPToLevel": 999999,
                "SpawnCap1_5": 151,
                "SpawnBatch3": 1,
                "GameModeElapsed": -3600.0,
                "EnemyNormalHealth": 1000000000.0,
                "EnemyFastHealth": 1000000000.0,
                "EnemyHeavyHealth": 1000000000.0,
            },
            "saves_assets": False,
        },
        "capture": {},
        "samples": [],
        "metrics": perf_baseline.summarize([]),
        "metrics_median": {},
        "metrics_worst": {},
        "metrics_best": {},
        "density": {},
        "comparison": {},
        "gate": {},
    }
    session = UESession()
    monitor = None
    try:
        if baseline_path is not None and not baseline_path.exists():
            raise RuntimeError(f"Density baseline not found: {perf_baseline.report_path(baseline_path)}")
        session.start(sound=True, wait_seconds=args.editor_timeout, environment_gate=True)
        report["environment_health"] = session.start_environment
        monitor = PerformanceEnvironmentMonitor([session.proc.pid])
        monitor.start()
        session.run(SETUP_CODE)
        state = wait_for(session, lambda item: bool(item.get("active")) and int(item.get("gate", -1)) == 0, 90.0, "run active")
        session.run(TIMELINE_ISOLATION_CODE)
        state = wait_for(session, lambda item: bool(item.get("active")) and float(item.get("elapsed") or 0.0) < 0.0, 5.0, "isolated run timeline")
        build_started = time.time()
        state = wait_for(session, lambda item: int(item.get("small", 0)) >= TARGET_ENEMIES, args.build_timeout, "150 automatically spawned small enemies")
        if int(state.get("small", 0)) != TARGET_ENEMIES:
            raise RuntimeError(f"Automatic spawner produced {state.get('small')} small enemies, expected {TARGET_ENEMIES}")
        report["density"]["auto_spawn"] = {
            "wall_seconds": round(time.time() - build_started, 3),
            "game_elapsed": float(state.get("elapsed", 0.0)),
            "spawner_elapsed": float(state.get("spawner_elapsed", 0.0)),
            "spawner_total": int(state.get("spawner_total", 0)),
            "small": int(state.get("small", 0)),
        }
        settle_target = float(state.get("spawner_elapsed", state.get("elapsed", 0.0))) + SETTLE_SECONDS
        state = wait_for(
            session,
            lambda item: float(item.get("spawner_elapsed", item.get("elapsed", 0.0))) >= settle_target and int(item.get("small", 0)) == TARGET_ENEMIES,
            30.0,
            "high-density steady state",
        )
        arm_code = ARM_CODE.replace("__DURATION__", repr(float(args.duration)))
        sample_reports = []
        all_invalid = []
        for sample_index in range(args.samples):
            start_state = read_state(session)
            before = {
                "small": int(start_state.get("small", 0)),
                "elapsed": float(start_state.get("elapsed", 0.0)),
                "spawner_elapsed": float(start_state.get("spawner_elapsed", 0.0)),
                "spawner_total": int(start_state.get("spawner_total", 0)),
                "pending_enemies": int(start_state.get("pending_enemies", 0)),
            }
            log_offset = log_path.stat().st_size if log_path.exists() else 0
            arm = marked_json(session.run(arm_code), "DENSITY_ARM|")
            if not arm.get("ok"):
                raise RuntimeError("Density perf capture did not arm")
            capture = read_capture_after_done(session, log_path, log_offset, args.sample_timeout)
            end_state = read_state(session)
            deltas = [float(value) for value in capture.get("deltas_ms", [])]
            steady_deltas = deltas[1:] if len(deltas) > 1 else []
            sample = {
                "index": sample_index,
                "capture": capture,
                "metrics": perf_baseline.summarize(steady_deltas),
                "before": before,
                "after": {
                    "small": int(end_state.get("small", 0)),
                    "elapsed": float(end_state.get("elapsed", 0.0)),
                    "spawner_elapsed": float(end_state.get("spawner_elapsed", 0.0)),
                    "spawner_total": int(end_state.get("spawner_total", 0)),
                    "pending_enemies": int(end_state.get("pending_enemies", 0)),
                },
                "deltas_captured": len(deltas),
                "deltas_summarized": len(steady_deltas),
                "excluded_first_frame_ms": round(deltas[0], 4) if deltas else None,
            }
            sample["invalid_reasons"] = density_invalid_reasons(capture, steady_deltas, end_state, start_state, end_state)
            all_invalid.extend(sample["invalid_reasons"])
            sample_reports.append(sample)
        report["samples"] = sample_reports
        report["density"]["samples"] = [
            {key: sample[key] for key in ("index", "before", "after", "deltas_captured", "deltas_summarized", "excluded_first_frame_ms", "invalid_reasons")}
            for sample in sample_reports
        ]
        best_sample = select_best_sample(sample_reports)
        median = median_metrics([sample["metrics"] for sample in sample_reports])
        worst = worst_density_metrics(sample_reports)
        report["metrics"] = median
        report["metrics_median"] = median
        report["metrics_worst"] = worst
        report["metrics_best"] = best_sample["metrics"]
        report["density"]["best_sample"] = best_sample["index"]
        during = monitor.stop()
        monitor = None
        report["environment_health"]["during"] = during
        report["invalid_reasons"] = sorted(set(all_invalid + during.get("invalid_reasons", [])))
        report["valid"] = not report["invalid_reasons"]
        report["status"] = "valid" if report["valid"] else "invalid"
        gate_failures = []
        if baseline_path is not None:
            baseline_report = json.loads(baseline_path.read_text(encoding="utf-8"))
            comparison = compare_density_samples(sample_reports, baseline_report)
            comparison["baseline_path"] = perf_baseline.report_path(baseline_path)
            comparison["baseline_label"] = baseline_report.get("label") or (baseline_report.get("git") or {}).get("commit")
            report["comparison"] = comparison
            gate_failures.extend(comparison.get("failures", []))
        report["gate"] = {
            "passed": report["valid"] and not gate_failures,
            "failures": gate_failures,
            "tolerance": dict(DENSITY_TOLERANCE),
            "samples": args.samples,
            "aggregation": "median vs baseline median and per-metric worst sample vs baseline worst",
        }
    except EnvironmentBusyError as exc:
        report["status"] = "invalid"
        report["valid"] = False
        report["error"] = "environment_busy: " + str(exc)
        report["invalid_reasons"] = list(exc.reasons)
        report["environment_health"] = exc.snapshot
    except Exception as exc:
        report["status"] = "error"
        report["valid"] = False
        report["error"] = str(exc)
        report["invalid_reasons"] = ["error"]
    finally:
        if monitor is not None:
            report["environment_health"]["during"] = monitor.stop()
        session.stop()
    write_report(report, args.output)
    if report["status"] == "valid":
        if (report.get("gate") or {}).get("passed"):
            return 0
        return 3
    if report["status"] == "invalid":
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
