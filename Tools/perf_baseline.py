import argparse
import datetime
import json
import math
import platform
import socket
import subprocess
import sys
import time
from pathlib import Path

from ue_guard import EnvironmentBusyError, PerformanceEnvironmentMonitor
from ue_session import ROOT, UESession

SCHEMA = "bigfish.perf.baseline.v1"
FRAME_RATE_CAP = 60.0
THROTTLE_LOW_MS = 250.0
THROTTLE_HIGH_MS = 500.0
THROTTLE_MIN_RUN = 2
RUN_ACTIVE_MARKER = "PERF_CAPTURE_ACTIVE"
RUN_DONE_MARKER = "PERF_CAPTURE_DONE"
PSO_LOG_MARKER = "PERF_PSO_DONE "
GATE_THRESHOLDS = {
    "steady_p95_ms_max": 18.0,
    "steady_p99_ms_max": 22.0,
    "steady_over_50ms_max": 0,
    "cold_over_100ms_max": 0,
    "cold_over_33ms_max": 2,
}
MATERIAL_WARNING_PATTERNS = (
    "missing usage flag",
    "needed to set usage flag",
    "recompile every editor launch",
    "default material will be used in game",
    "缺失使用标记",
)

SETUP_CODE = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg = unreal.get_default_object(unreal.load_class(None, '/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth', 999999.0)
cfg.set_editor_property('BaseXPToLevel', 999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('PERF_SETUP|ok')
'''

STATE_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
gm = unreal.GameplayStatics.get_game_mode(w) if w else None
if not w:
    print('PERF_STATE|' + json.dumps({'no_world': True, 'no_game': True}))
elif not gm:
    print('PERF_STATE|' + json.dumps({'no_world': False, 'no_game': True}))
else:
    item = {'no_world': False, 'no_game': False}
    for name, key, kind in (
        ('Elapsed', 'elapsed', float),
        ('bRunActive', 'active', bool),
        ('bRunEnded', 'ended', bool),
        ('bManualPaused', 'paused', bool),
        ('bLevelUpOpen', 'levelup', bool),
        ('GateMode', 'gate', int),
        ('Health', 'health', float),
        ('MaxHealth', 'max_health', float),
    ):
        try:
            item[key] = kind(gm.get_editor_property(name))
        except Exception:
            item[key] = None
    try:
        item['dilation'] = float(unreal.GameplayStatics.get_global_time_dilation(w))
        item['bgm_audible'] = bool(unreal.BigFishRunLibrary.is_sound_audibly_playing(w, 'S_BGM_Loop'))
        item['audible_sounds'] = int(unreal.BigFishRunLibrary.get_audible_sound_count(w))
    except Exception as exc:
        item['audio_error'] = str(exc)[:200]
    print('PERF_STATE|' + json.dumps(item, ensure_ascii=False))
'''

START_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
if not w:
    print('PERF_START|' + json.dumps({'ok': False, 'error': 'no_game_world'}))
else:
    unreal.GameplayStatics.set_global_time_dilation(w, 1.0)
    unreal.SystemLibrary.execute_console_command(w, 't.MaxFPS 60')
    unreal.SystemLibrary.execute_console_command(w, 'r.VSync 0')
    ok = bool(unreal.BigFishRunLibrary.start_perf_capture(w, __DURATION__, __COLD__))
    print('PERF_START|' + json.dumps({'ok': ok}))
'''

CAPTURE_CODE = r'''
import json
import unreal
print('PERF_CAPTURE|' + unreal.BigFishRunLibrary.get_perf_capture_report())
'''


def summarize(deltas_ms):
    values = sorted(float(value) for value in deltas_ms)
    count = len(values)
    if count == 0:
        return {
            "frames": 0,
            "sample_seconds": 0.0,
            "avg_fps": 0.0,
            "p50_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
            "max_ms": 0.0,
            "over_20ms": 0,
            "over_33ms": 0,
            "over_50ms": 0,
            "over_100ms": 0,
        }
    total_ms = sum(values)

    def percentile(fraction):
        return values[max(0, math.ceil(fraction * count) - 1)]

    return {
        "frames": count,
        "sample_seconds": round(total_ms / 1000.0, 3),
        "avg_fps": round(count * 1000.0 / total_ms, 3) if total_ms > 0.0 else 0.0,
        "p50_ms": round(percentile(0.50), 3),
        "p95_ms": round(percentile(0.95), 3),
        "p99_ms": round(percentile(0.99), 3),
        "max_ms": round(values[-1], 3),
        "over_20ms": sum(1 for value in values if value > 20.0),
        "over_33ms": sum(1 for value in values if value > 33.0),
        "over_50ms": sum(1 for value in values if value > 50.0),
        "over_100ms": sum(1 for value in values if value > 100.0),
    }


def split_windows(deltas_ms, cold_seconds):
    cold = []
    steady = []
    cold_limit_ms = float(cold_seconds) * 1000.0
    elapsed_ms = 0.0
    for value in deltas_ms:
        elapsed_ms += float(value)
        if elapsed_ms <= cold_limit_ms:
            cold.append(float(value))
        else:
            steady.append(float(value))
    return cold, steady


def throttle_stats(deltas_ms):
    current = 0
    longest = 0
    frames = 0
    for value in deltas_ms:
        if THROTTLE_LOW_MS <= float(value) <= THROTTLE_HIGH_MS:
            current += 1
            frames += 1
            longest = max(longest, current)
        else:
            current = 0
    return {
        "frames": frames,
        "longest_run": longest,
        "window_low_ms": THROTTLE_LOW_MS,
        "window_high_ms": THROTTLE_HIGH_MS,
        "min_run": THROTTLE_MIN_RUN,
    }


def invalid_reasons(capture, deltas_ms, state, windows):
    reasons = []
    if not capture.get("complete"):
        reasons.append("capture_incomplete")
    if capture.get("aborted"):
        reasons.append("capture_aborted")
    if not capture.get("started") or not deltas_ms:
        reasons.append("no_gameplay_frames")
    if throttle_stats(deltas_ms)["longest_run"] >= THROTTLE_MIN_RUN:
        reasons.append("editor_background_throttle")
    if abs(float(capture.get("frame_rate_cap", -1.0)) - FRAME_RATE_CAP) > 0.1:
        reasons.append("frame_rate_cap_mismatch")
    if int(capture.get("vsync", -1)) != 0:
        reasons.append("vsync_enabled")
    if abs(float(state.get("dilation") or 0.0) - 1.0) > 0.001:
        reasons.append("time_dilation_not_normal")
    if not state.get("bgm_audible"):
        reasons.append("audio_device_not_active")
    hit_sounds = capture.get("hit_sounds") or {}
    if int(hit_sounds.get("events", 0)) <= 0:
        reasons.append("no_hit_sound_observed")
    if int(hit_sounds.get("loaded", 0)) < int(hit_sounds.get("events", 0)):
        reasons.append("hit_sound_not_loaded")
    if windows.get("cold", {}).get("frames", 0) == 0:
        reasons.append("no_cold_frames")
    if windows.get("steady", {}).get("frames", 0) == 0:
        reasons.append("no_steady_frames")
    return sorted(set(reasons))


def gate_failures(metrics):
    failures = []
    steady = metrics.get("steady") or {}
    cold = metrics.get("cold") or {}
    if float(steady.get("p95_ms", 0.0)) > GATE_THRESHOLDS["steady_p95_ms_max"]:
        failures.append(f"steady_p95_ms {steady.get('p95_ms')} > {GATE_THRESHOLDS['steady_p95_ms_max']}")
    if float(steady.get("p99_ms", 0.0)) > GATE_THRESHOLDS["steady_p99_ms_max"]:
        failures.append(f"steady_p99_ms {steady.get('p99_ms')} > {GATE_THRESHOLDS['steady_p99_ms_max']}")
    if int(steady.get("over_50ms", 0)) > GATE_THRESHOLDS["steady_over_50ms_max"]:
        failures.append(f"steady_over_50ms {steady.get('over_50ms')} > {GATE_THRESHOLDS['steady_over_50ms_max']}")
    if int(cold.get("over_100ms", 0)) > GATE_THRESHOLDS["cold_over_100ms_max"]:
        failures.append(f"cold_over_100ms {cold.get('over_100ms')} > {GATE_THRESHOLDS['cold_over_100ms_max']}")
    if int(cold.get("over_33ms", 0)) > GATE_THRESHOLDS["cold_over_33ms_max"]:
        failures.append(f"cold_over_33ms {cold.get('over_33ms')} > {GATE_THRESHOLDS['cold_over_33ms_max']}")
    return failures


def material_warning_lines(text):
    lines = []
    for line in text.splitlines():
        lowered = line.lower()
        if "/Game/" in line and any(pattern in lowered for pattern in MATERIAL_WARNING_PATTERNS):
            lines.append(line.strip())
    return lines


def pso_gate_failures(signal, prefix=""):
    if not isinstance(signal, dict) or not signal.get("captured"):
        return [prefix + "signal_missing"]
    failures = []
    if int(signal.get("graphics_hitches", 0)) > 0 or int(signal.get("compute_hitches", 0)) > 0:
        failures.append("runtime_pso_creation_hitch")
    if bool(signal.get("driver_cache_suspected_unhealthy")):
        failures.append("pso_driver_cache_suspected_unhealthy")
    return failures


def evaluate_log(text):
    lines = text.splitlines()
    warnings = material_warning_lines(text)
    start = next((index for index, line in enumerate(lines) if RUN_ACTIVE_MARKER in line), None)
    end = None
    if start is not None:
        end = next((index for index in range(start + 1, len(lines)) if RUN_DONE_MARKER in lines[index]), None)
    window = lines[start:end + 1] if start is not None and end is not None else []
    sync = [line.strip() for line in window if "FlushAsyncLoading" in line]
    hit_index = next((index for index, line in enumerate(window) if "HITFX sound variant=" in line or "HITFX sound kind=" in line), None)
    first_hit = window[hit_index].strip() if hit_index is not None else ""
    first_hit_flush = [window[index].strip() for index in range(hit_index)] if hit_index is not None else []
    pso_line = next((line for line in reversed(window) if PSO_LOG_MARKER in line), None)
    pso = None
    pso_failures = []
    if pso_line is None:
        pso_failures.append("pso_log_signal_missing")
    else:
        try:
            pso = json.loads(pso_line.split(PSO_LOG_MARKER, 1)[1].strip())
        except (TypeError, ValueError):
            pso_failures.append("pso_log_signal_invalid")
        else:
            pso_failures.extend(pso_gate_failures(pso, "pso_log_"))
    failures = []
    if warnings:
        failures.append("material_usage_warning")
    if start is None:
        failures.append("run_active_log_marker_missing")
    if end is None:
        failures.append("run_done_log_marker_missing")
    if sync:
        failures.append("sync_flush_after_run_active")
    failures.extend(pso_failures)
    return {
        "passed": not failures,
        "failures": failures,
        "material_warning_lines": warnings,
        "sync_flush_lines": sync,
        "first_hit_line": first_hit,
        "first_hit_flush_lines": first_hit_flush,
        "active_marker": start is not None,
        "done_marker": end is not None,
        "window_lines": len(window),
        "pso": pso,
    }


def evaluate_gate(report, log_text):
    failures = gate_failures(report.get("metrics") or {})
    log = evaluate_log(log_text)
    pso = (report.get("capture") or {}).get("pso")
    failures = failures + pso_gate_failures(pso, "pso_report_") + log["failures"]
    failures = list(dict.fromkeys(failures))
    return {
        "passed": not failures,
        "failures": failures,
        "thresholds": dict(GATE_THRESHOLDS),
        "log": log,
        "pso": pso,
    }


def command_text(arguments):
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def portable_argument(value, root=ROOT):
    raw = str(value)
    path = Path(raw)
    if not path.is_absolute():
        return raw.replace("\\", "/")
    try:
        return path.resolve().relative_to(Path(root).resolve()).as_posix()
    except (OSError, ValueError):
        return path.name


def report_path(path, root=ROOT):
    return portable_argument(path, root)


def command_text_for_report(script, arguments, root=ROOT):
    path_options = {"--output", "--log", "--baseline"}
    normalized = []
    expects_path = False
    for argument in arguments:
        if expects_path:
            normalized.append(portable_argument(argument, root))
            expects_path = False
            continue
        option, separated, value = argument.partition("=")
        if separated and option in path_options:
            normalized.append(option + "=" + portable_argument(value, root))
        elif argument in path_options:
            normalized.append(argument)
            expects_path = True
        else:
            normalized.append(argument)
    return ("python " + script + " " + " ".join(normalized)).rstrip()


def engine_root_label(engine_root):
    path = Path(engine_root)
    return path.parent.name + "/" + path.name


def powershell_lines(command):
    output = command_text(["powershell", "-NoProfile", "-NonInteractive", "-Command", command])
    return [line.strip() for line in output.splitlines() if line.strip()]


def environment_info(editor):
    engine_root = Path(editor).resolve().parents[2]
    version = {}
    try:
        version = json.loads((engine_root / "Build" / "Build.version").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        pass
    gpu = powershell_lines("Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name")
    cpu = powershell_lines("Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name")
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "hostname": socket.gethostname(),
        "cpu": cpu[0] if cpu else platform.processor(),
        "gpu": gpu,
        "engine_root": engine_root_label(engine_root),
        "engine_version": f"{version.get('MajorVersion', 0)}.{version.get('MinorVersion', 0)}.{version.get('PatchVersion', 0)}",
        "engine_branch": version.get("BranchName", ""),
        "engine_changelist": version.get("Changelist", 0),
    }


def git_info():
    return {
        "commit": command_text(["git", "-C", str(ROOT), "rev-parse", "HEAD"]),
        "branch": command_text(["git", "-C", str(ROOT), "rev-parse", "--abbrev-ref", "HEAD"]),
        "dirty": bool(command_text(["git", "-C", str(ROOT), "status", "--porcelain"])),
    }


def marked_json(output, marker):
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise RuntimeError(f"Missing {marker} in remote output: {output[-500:]}")


def read_state(session):
    return marked_json(session.run(STATE_CODE), "PERF_STATE|")


def write_report(report, output_path):
    compact = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    print("PERF_BASELINE_REPORT|" + compact, flush=True)
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("PERF_BASELINE_WRITTEN|" + str(path.resolve()), flush=True)
    if report.get("status") == "valid":
        print("PERF_BASELINE_VALID", flush=True)
    elif report.get("status") == "invalid":
        print("PERF_BASELINE_INVALID|" + ",".join(report.get("invalid_reasons", [])), flush=True)
    else:
        print("PERF_BASELINE_ERROR|" + report.get("error", "unknown"), flush=True)
    gate = report.get("gate")
    if gate and report.get("status") == "valid":
        if gate.get("passed"):
            print("PERF_BASELINE_PASS", flush=True)
        else:
            print("PERF_BASELINE_FAIL|" + "; ".join(gate.get("failures", [])), flush=True)


def wait_for_log_marker(log_path, marker, offset, timeout):
    deadline = time.time() + timeout
    marker_bytes = marker.encode("utf-8")
    while time.time() < deadline:
        try:
            data = Path(log_path).read_bytes()
        except OSError:
            data = b""
        if marker_bytes in data[offset:]:
            return data[offset:].decode("utf-8", errors="replace")
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for log marker {marker}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=40.0)
    parser.add_argument("--cold", type=float, default=10.0)
    parser.add_argument("--output", default="")
    parser.add_argument("--log", default="")
    parser.add_argument("--editor-timeout", type=float, default=180.0)
    parser.add_argument("--sample-timeout", type=float, default=180.0)
    args = parser.parse_args()
    if args.duration <= 0.0 or args.cold < 0.0 or args.cold >= args.duration:
        parser.error("--cold must be >= 0 and less than --duration")
    session = UESession()
    report = {
        "schema": SCHEMA,
        "status": "error",
        "valid": False,
        "invalid_reasons": [],
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "command": command_text_for_report("Tools/perf_baseline.py", sys.argv[1:]),
        "git": git_info(),
        "environment": environment_info(session.editor),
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
            "cold_seconds": args.cold,
            "steady_seconds": round(args.duration - args.cold, 3),
            "temporary_memory_overrides": {"PlayerMaxHealth": 999999.0, "BaseXPToLevel": 999999},
            "saves_assets": False,
            "gate_gameplay_thresholds": True,
            "first_active_frame_excluded": True,
        },
        "audio": {},
        "capture": {},
        "metrics": {"all": summarize([]), "cold": summarize([]), "steady": summarize([])},
        "gate": {},
    }
    log_path = Path(args.log) if args.log else ROOT / "Saved" / "Logs" / "BigFishRoguelike.log"
    monitor = None
    try:
        session.start(sound=True, wait_seconds=args.editor_timeout, environment_gate=True)
        report["environment_health"] = session.start_environment
        monitor = PerformanceEnvironmentMonitor([session.proc.pid])
        monitor.start()
        session.run(SETUP_CODE)
        deadline = time.time() + args.sample_timeout
        state = {}
        while time.time() < deadline:
            state = read_state(session)
            if not state.get("no_game"):
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("Arena PIE did not start")
        start_code = START_CODE.replace("__DURATION__", repr(float(args.duration))).replace("__COLD__", repr(float(args.cold)))
        log_offset = log_path.stat().st_size if log_path.exists() else 0
        start_result = marked_json(session.run(start_code), "PERF_START|")
        if not start_result.get("ok"):
            raise RuntimeError("Perf capture did not arm: " + json.dumps(start_result))
        wait_for_log_marker(log_path, RUN_DONE_MARKER, log_offset, args.sample_timeout)
        capture = marked_json(session.run(CAPTURE_CODE), "PERF_CAPTURE|")
        state = read_state(session)
        during = monitor.stop()
        monitor = None
        report["environment_health"]["during"] = during
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        deltas = [float(value) for value in capture.get("deltas_ms", [])]
        cold, steady = split_windows(deltas, args.cold)
        windows = {"all": summarize(deltas), "cold": summarize(cold), "steady": summarize(steady)}
        report["capture"] = capture
        report["metrics"] = windows
        report["audio"] = {
            "enabled": True,
            "bgm_audible": bool(state.get("bgm_audible")),
            "audible_sounds": state.get("audible_sounds"),
            "hit_sounds": capture.get("hit_sounds", {}),
        }
        report["windows"] = {
            "cold": f"first {args.cold} s of captured gameplay by cumulative frame end time",
            "steady": f"remaining {round(args.duration - args.cold, 3)} s after cold window",
            "excluded": "pre-run, map load, prewarm/activation warmup frame, gates, level-up, manual pause and run end",
        }
        report["diagnostics"] = {"throttle": throttle_stats(deltas), "final_state": state}
        report["config"]["frame_rate_cap_actual"] = capture.get("frame_rate_cap")
        report["config"]["vsync_actual"] = capture.get("vsync")
        report["config"]["time_dilation_actual"] = state.get("dilation")
        report["config"]["sample_seconds_actual"] = windows["all"]["sample_seconds"]
        report["invalid_reasons"] = sorted(set(invalid_reasons(capture, deltas, state, windows) + during.get("invalid_reasons", [])))
        report["valid"] = not report["invalid_reasons"]
        report["status"] = "valid" if report["valid"] else "invalid"
        report["gate"] = evaluate_gate(report, log_text)
        report["gate"]["log"]["log_path"] = report_path(log_path)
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
