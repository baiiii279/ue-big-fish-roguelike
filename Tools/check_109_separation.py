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
from round2_check import resolve_enemy_classes, start_and_wait, stop_and_settle

PROG_TS = "editor_toolset.toolsets.programmatic.ProgrammaticToolset"
ACTOR_TS = "editor_toolset.toolsets.actor.ActorTools"


def fetch_locations(m, refs):
    script_lines = [
        "import json",
        "def run():",
        "    refs = " + json.dumps(refs),
        "    out = []",
        "    for r in refs:",
        "        try:",
        "            res = execute_tool('" + ACTOR_TS + ".get_actor_transform', json.dumps({'actor': {'refPath': r}}))",
        "            t = res.get('returnValue') if isinstance(res, dict) else res",
        "            loc = (t or {}).get('location') or {}",
        "            out.append({'ref': r, 'x': loc.get('x'), 'y': loc.get('y'), 'z': loc.get('z')})",
        "        except Exception as exc:",
        "            out.append({'ref': r, 'error': str(exc)[:200]})",
        "    return {'items': out}",
        "",
    ]
    res = unwrap(m.call(PROG_TS, "execute_tool_script", {"script": "\n".join(script_lines)}, 300))
    if isinstance(res, str):
        res = json.loads(res)
    return [it for it in (res or {}).get("items", []) if isinstance(it, dict)]


def stats(items, radius):
    pts = []
    bad = []
    for it in items:
        if "error" in it:
            bad.append(it)
            continue
        try:
            x, y, z = float(it["x"]), float(it["y"]), float(it["z"])
        except Exception:
            bad.append(it)
            continue
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            bad.append(it)
            continue
        pts.append((x, y, it["ref"]))
    n = len(pts)
    min_d = None
    min_pair = None
    under = 0
    zeros = 0
    near_zero = 0
    for i in range(n):
        xi, yi, ri = pts[i]
        for j in range(i + 1, n):
            xj, yj, rj = pts[j]
            d = math.hypot(xi - xj, yi - yj)
            if d < 1e-4:
                zeros += 1
                near_zero += 1
            if d < radius * 0.9 - 0.01:
                under += 1
            if min_d is None or d < min_d:
                min_d = d
                min_pair = [ri, rj]
    return {
        "count": n,
        "bad": len(bad),
        "bad_examples": bad[:2],
        "min_planar_distance": round(min_d, 3) if min_d is not None else None,
        "min_pair": min_pair,
        "pairs_below_90pct": under,
        "zero_distance_pairs": zeros,
        "max_abs_x": round(max((abs(p[0]) for p in pts), default=0.0), 1),
        "max_abs_y": round(max((abs(p[1]) for p in pts), default=0.0), 1),
        "points": pts,
    }


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Tools" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report = out_dir / ("109_perf_separation_%s.json" % stamp)
    lines = []

    def say(text):
        print(text, flush=True)
        lines.append(text)

    ok_probe, text = probe_mcp()
    say("PROBE %s" % text)
    if not ok_probe:
        return 2
    m = Mcp(client_name="check-109-separation")
    m.initialize()
    if is_pie_running(m):
        say("BUSY IsPIERunning=True，不抢局")
        return 3

    common = {
        "EnemyMaxHealth": 999999.0, "EnemyNormalHealth": 999999.0, "EnemyFastHealth": 999999.0, "EnemyHeavyHealth": 999999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
        "EliteSpawnStartTime": 99999.0, "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0, "FinalBossSpawnTime": 99999.0,
    }
    density = dict(common)
    for i in range(1, 6):
        density["SpawnInterval%d" % i] = 0.2
        density["SpawnBatch%d" % i] = 200
        density["SpawnCap%d" % i] = 201

    lease = PropsLease(m, {CFG_CDO: density})
    lease.enter()
    data = {"started": datetime.now().isoformat(timespec="seconds"), "snapshots": []}
    try:
        gm = start_and_wait(m)
        classes = resolve_enemy_classes(m, WAVE_CDO)
        t0 = time.time()
        count = 0
        while time.time() - t0 < 30:
            count = sum(len(mcp_ue.find_actors(m, actor_type=c)) for c in classes)
            if count >= 195:
                break
            time.sleep(0.5)
        say("SPAWN count=%d waited=%.1fs" % (count, time.time() - t0))
        time.sleep(22.0)

        refs = []
        for c in classes:
            for a in mcp_ue.find_actors(m, actor_type=c):
                refs.append(mcp_ue.ref_path(a))
        say("ENEMY_REFS %d" % len(refs))
        sample_props = get_props(m, {"refPath": refs[0]}, ["SeparationRadius", "SeparationSpeed", "SeparationDamping", "PlayerStopDistance", "PlayerApproachBand"])
        say("SEPARATION_PROPS %s" % json.dumps(sample_props, ensure_ascii=False))
        radius = float(sample_props.get("SeparationRadius") or 100.0)
        speed = float(sample_props.get("SeparationSpeed") or 160.0)
        prev = {}
        for idx in range(3):
            items = fetch_locations(m, refs)
            st = stats(items, radius)
            pts = st.pop("points")
            if prev:
                moves = []
                for x, y, ref in pts:
                    if ref in prev:
                        px, py = prev[ref]
                        moves.append(math.hypot(x - px, y - py))
                st["max_move_from_prev"] = round(max(moves), 2) if moves else None
            st["t"] = round(time.time() - t0, 2)
            data["snapshots"].append(st)
            say("SNAPSHOT %d %s" % (idx, json.dumps(st, ensure_ascii=False)))
            prev = {ref: (x, y) for x, y, ref in pts}
            if idx < 2:
                time.sleep(1.2)
        data["radius"] = radius
        data["speed"] = speed
        data["passed"] = bool(
            len(data["snapshots"]) == 3
            and all(s["count"] >= 195 and s["bad"] == 0 and s["pairs_below_90pct"] == 0 and s["zero_distance_pairs"] == 0 for s in data["snapshots"])
            and all(s["max_abs_x"] <= 4001.0 and s["max_abs_y"] <= 4001.0 for s in data["snapshots"])
        )
        say("RESULT %s radius=%s threshold=%.1f" % ("PASS" if data["passed"] else "FAIL", radius, radius * 0.9))
    except Exception as exc:
        import traceback
        say("ERROR %s: %s" % (type(exc).__name__, exc))
        say(traceback.format_exc())
        data["passed"] = False
    finally:
        try:
            if is_pie_running(m):
                stop_and_settle(m)
        except Exception as exc:
            say("STOP_ERROR %s" % exc)
        lease.exit()
        data["lease_restored"] = bool(lease.restored and lease.restore_ok and not lease.problems)
        data["lease_problems"] = list(lease.problems)
        say("LEASE_RESTORED %s" % data["lease_restored"])
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines.append("report=%s" % report)
        print("report", report, flush=True)
    return 0 if data.get("passed") and data.get("lease_restored") else 1


if __name__ == "__main__":
    raise SystemExit(main())
