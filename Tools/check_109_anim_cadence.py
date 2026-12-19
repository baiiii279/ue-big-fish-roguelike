# -*- coding: utf-8 -*-
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

EXPECTED_URL = os.environ.get("UE_MCP_URL") or "http://127.0.0.1:8001/mcp"
if not EXPECTED_URL.startswith("http://127.0.0.1:") or EXPECTED_URL.endswith(":8000/mcp"):
    raise SystemExit("UE_MCP_URL 必须是专用本地 MCP（不得用主编辑器 8000），实际 %r" % EXPECTED_URL)
os.environ["UE_MCP_URL"] = EXPECTED_URL

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_ue
from formal_defaults import CFG_CDO, WAVE_CDO
from mcp_ue import Mcp, PropsLease, get_props, is_pie_running, probe_mcp, unwrap
from round2_check import resolve_enemy_classes, start_and_wait, stop_and_settle, find_gm

PROG_TS = "editor_toolset.toolsets.programmatic.ProgrammaticToolset"
OBJ_TS = "editor_toolset.toolsets.object.ObjectTools"


def make_inline_script(enemy_ref, gm_ref, count):
    lines = [
        "import json, time",
        "def _props(ref, name):",
        "    res = execute_tool('" + OBJ_TS + ".get_properties', json.dumps({'instance': {'refPath': ref}, 'properties': [name]}))",
        "    if isinstance(res, dict) and 'returnValue' in res:",
        "        res = res['returnValue']",
        "    return res if isinstance(res, dict) else {}",
        "def run():",
        "    out = []",
        "    for _ in range(" + str(count) + "):",
        "        e = _props(" + json.dumps(enemy_ref) + ", 'AnimPhase')",
        "        g = _props(" + json.dumps(gm_ref) + ", 'PerfTicks')",
        "        out.append([g.get('PerfTicks'), e.get('AnimPhase')])",
        "        time.sleep(0.001)",
        "    return {'samples': out}",
        "",
    ]
    return "\n".join(lines)


def analyze(samples, dt_source=""):
    rows = []
    for s in samples:
        try:
            t = float(s[0])
            p = float(s[1])
            wall = float(s[2]) if len(s) > 2 else None
        except Exception:
            continue
        if math.isfinite(t) and math.isfinite(p):
            rows.append((t, p, wall))
    if len(rows) < 3:
        return {"samples": len(rows), "passed": False, "reason": "too few samples"}
    changed_count = 0
    max_unchanged_ticks = 0
    violations = []
    dts = []
    unchanged = 0
    for idx in range(1, len(rows)):
        dt = rows[idx][0] - rows[idx - 1][0]
        changed = abs(rows[idx][1] - rows[idx - 1][1]) > 1e-7
        dts.append(dt)
        if changed:
            changed_count += 1
        else:
            unchanged += 1
        if dt >= 2 and not changed:
            violations.append({"i": idx, "dt": dt, "phase": rows[idx][1]})
        if not changed:
            max_unchanged_ticks = max(max_unchanged_ticks, dt)
    dt_counts = {}
    for d in dts:
        key = str(int(d)) if abs(d - round(d)) < 1e-6 else ("%.2f" % d)
        dt_counts[key] = dt_counts.get(key, 0) + 1
    span_ticks = rows[-1][0] - rows[0][0]
    samples_n = len(rows) - 1
    elapsed = None
    if rows[0][2] is not None and rows[-1][2] is not None:
        elapsed = rows[-1][2] - rows[0][2]
    return {
        "samples": len(rows),
        "span_frames": round(span_ticks, 2),
        "dt_histogram": dt_counts,
        "phase_changes": changed_count,
        "phase_unchanged": unchanged,
        "changed_fraction": round(changed_count / max(1, samples_n), 4),
        "mean_frames_per_sample": round(span_ticks / max(1, samples_n), 3),
        "elapsed_seconds": round(elapsed, 3) if elapsed is not None else None,
        "phase_changes_per_frame": round(changed_count / span_ticks, 4) if span_ticks > 0 else None,
        "observed_changes_per_second": round(changed_count / elapsed, 2) if elapsed else None,
        "max_unchanged_frame_span": round(max_unchanged_ticks, 2),
        "unchanged_when_dt_ge_2": len(violations),
        "violation_examples": violations[:3],
        "passed": (
            changed_count >= 100
            and round(changed_count / max(1, samples_n), 4) >= 0.85
            and span_ticks > 30
            and (span_ticks / max(1, samples_n)) <= 3.0
        ),
    }


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Tools" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report = out_dir / ("109_perf_anim_cadence_%s.json" % stamp)
    ok_probe, text = probe_mcp()
    print("PROBE %s" % text, flush=True)
    if not ok_probe:
        return 2
    m = Mcp(client_name="check-109-anim-cadence")
    m.initialize()
    if is_pie_running(m):
        print("BUSY IsPIERunning=True，不抢局", flush=True)
        return 3

    ov = {
        "EnemyMaxHealth": 999999.0, "EnemyNormalHealth": 999999.0, "EnemyFastHealth": 999999.0, "EnemyHeavyHealth": 999999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
        "OpeningProjectileDamage": 0.0,
        "EliteSpawnStartTime": 99999.0, "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0, "FinalBossSpawnTime": 99999.0,
        "SpawnInterval1": 0.5, "SpawnBatch1": 1, "SpawnCap1": 8, "SpawnTierEnd1": 9999.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    data = {"started": datetime.now().isoformat(timespec="seconds"), "inline": None, "client": None}
    try:
        gm = start_and_wait(m)
        classes = resolve_enemy_classes(m, WAVE_CDO)
        enemy_ref = ""
        t0 = time.time()
        while time.time() - t0 < 30 and not enemy_ref:
            for c in classes:
                got = mcp_ue.find_actors(m, actor_type=c)
                if got:
                    enemy_ref = mcp_ue.ref_path(got[0])
                    break
            if not enemy_ref:
                time.sleep(0.4)
        if not enemy_ref:
            raise RuntimeError("30s 内没有生成敌人")
        print("ENEMY %s" % enemy_ref, flush=True)
        time.sleep(2.0)
        gm_ref = mcp_ue.ref_path(gm)

        inline_res = unwrap(m.call(PROG_TS, "execute_tool_script", {"script": make_inline_script(enemy_ref, gm_ref, 240)}, 180))
        if isinstance(inline_res, str):
            inline_res = json.loads(inline_res)
        inline_samples = (inline_res or {}).get("samples", [])
        inline_ticks = [float(s[0]) for s in inline_samples if s and s[0] is not None]
        inline_span = (max(inline_ticks) - min(inline_ticks)) if inline_ticks else 0.0
        data["inline"] = {"samples": len(inline_samples), "frame_span": inline_span}
        print("INLINE samples=%d frame_span=%.2f" % (len(inline_samples), inline_span), flush=True)

        samples = []
        if inline_span >= 30:
            data["inline"]["analysis"] = analyze(inline_samples, "inline")
            print("INLINE_ANALYSIS %s" % json.dumps(data["inline"]["analysis"], ensure_ascii=False), flush=True)
        else:
            t0 = time.time()
            for _ in range(600):
                e = get_props(m, {"refPath": enemy_ref}, ["AnimPhase"])
                g = get_props(m, {"refPath": gm_ref}, ["PerfTicks"])
                if "AnimPhase" in e and "PerfTicks" in g:
                    samples.append([g.get("PerfTicks"), e.get("AnimPhase"), round(time.time() - t0, 4)])
                if len(samples) >= 180 or time.time() - t0 > 25.0:
                    break
            data["client"] = analyze(samples)
            print("CLIENT_ANALYSIS %s" % json.dumps(data["client"], ensure_ascii=False), flush=True)

        inline_ok = bool(data["inline"].get("analysis", {}).get("passed")) if data["inline"].get("analysis") else False
        client_ok = bool((data.get("client") or {}).get("passed"))
        data["passed"] = inline_ok or client_ok
        data["enemy"] = enemy_ref
    except Exception as exc:
        import traceback
        data["passed"] = False
        data["error"] = "%s: %s" % (type(exc).__name__, exc)
        print(traceback.format_exc(), flush=True)
    finally:
        try:
            if is_pie_running(m):
                stop_and_settle(m)
        except Exception as exc:
            print("STOP_ERROR %s" % exc)
        lease.exit()
        data["lease_restored"] = bool(lease.restored and lease.restore_ok and not lease.problems)
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print("RESULT %s report=%s lease_restored=%s" % ("PASS" if data.get("passed") and data.get("lease_restored") else "FAIL", report, data.get("lease_restored")), flush=True)
    return 0 if data.get("passed") and data.get("lease_restored") else 1


if __name__ == "__main__":
    raise SystemExit(main())
