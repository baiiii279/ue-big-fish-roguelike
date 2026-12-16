import sys, json, time, math, datetime
sys.path.insert(0, r"D:\Projects\BigFishRoguelike\Tools")
from mcp_ue import (Mcp, unwrap, TS_ACTOR, is_pie_running, start_pie, stop_pie, find_actors,
                    ref_path, as_ref, current_level, load_level, get_props)
from formal_defaults import ARENA_LEVEL, PAWN_CLASS, ELITE_CLASS, ENEMY_CLASSES

OUT_DIR = r"D:\Projects\BigFishRoguelike\Tools\out"
WAIT_MAX = float(sys.argv[1]) if len(sys.argv) > 1 else 180.0
SAMPLE_S = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
FAR_X = 3000.0


def main():
    m = Mcp(client_name="dev-enemy-motion"); m.initialize()
    if is_pie_running(m):
        print("ABORT PIE running"); sys.exit(3)
    if "L_Arena" not in (current_level(m) or ""):
        load_level(m, ARENA_LEVEL)
    start_pie(m)
    try:
        t0 = time.time()
        while not find_actors(m, actor_type=PAWN_CLASS) and time.time() - t0 < 40:
            time.sleep(0.3)
        pl = as_ref(find_actors(m, actor_type=PAWN_CLASS)[0])

        def xf(ref):
            return unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": ref}, 60))

        def move(ref, x, y, z):
            return unwrap(m.call(TS_ACTOR, "set_actor_transform",
                                 {"actor": ref, "xform": {"location": {"x": x, "y": y, "z": z},
                                                          "rotation": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
                                                          "scale": {"x": 1.0, "y": 1.0, "z": 1.0}}}, 60))

        grok = None
        tw = time.time()
        while time.time() - tw < WAIT_MAX:
            a = find_actors(m, actor_type=ELITE_CLASS)
            if a:
                grok = as_ref(a[0]); break
            time.sleep(0.8)
        if not grok:
            print("NO GROK"); sys.exit(4)
        print("grok %s waited %.1fs" % (ref_path(a[0]), time.time() - tw))
        print("grok vars", json.dumps(get_props(m, grok, ["ChargeSpeed", "ChargeDuration", "ChargeCooldown", "MoveSpeed"]), ensure_ascii=False))

        minions = []
        for cls in ENEMY_CLASSES:
            got = find_actors(m, actor_type=cls)
            if got:
                r = as_ref(got[0])
                minions.append((cls.rsplit(".", 1)[-1], r,
                                get_props(m, r, ["MoveSpeed"]).get("MoveSpeed")))
        print("minions", json.dumps([(n, v) for n, _, v in minions], ensure_ascii=False))

        move(pl, FAR_X, 0.0, 100.0)
        pp = xf(pl)["location"]
        print("player ->", json.dumps(pp, ensure_ascii=False))

        g_rows, mn_rows, t_start, mi = [], [], time.time(), 0
        while time.time() - t_start < SAMPLE_S:
            tt = time.time() - t_start
            g = xf(grok)
            gl = g["location"]
            dx, dy = pp["x"] - gl["x"], pp["y"] - gl["y"]
            want = math.degrees(math.atan2(dy, dx)) - 90.0
            err = (g["rotation"]["yaw"] - want + 180.0) % 360.0 - 180.0
            g_rows.append([tt, gl["x"], gl["y"], math.hypot(dx, dy), g["rotation"]["yaw"], err])
            if mi % 6 == 0 and minions:
                for name, r, base in minions:
                    try:
                        t = xf(r)
                    except Exception:
                        continue
                    ml = t["location"]
                    mdx, mdy = pp["x"] - ml["x"], pp["y"] - ml["y"]
                    mw = math.degrees(math.atan2(mdy, mdx)) - 90.0
                    mn_rows.append([name, base, tt, ml["x"], ml["y"], t["rotation"]["yaw"],
                                    (t["rotation"]["yaw"] - mw + 180.0) % 360.0 - 180.0])
            mi += 1
    finally:
        stop_pie(m)

    raw_g = g_rows
    n_all = len(g_rows)
    g_rows = [r for r in g_rows if not (abs(r[1]) < 1e-3 and abs(r[2]) < 1e-3)]
    print("\n=== GROK motion (frames=%d live=%d span=%.2fs) ===" % (n_all, len(g_rows), g_rows[-1][0]))
    dts = sorted(g_rows[i][0] - g_rows[i - 1][0] for i in range(1, len(g_rows)))
    print("dt p50=%.4f p95=%.4f max=%.4f" % (dts[len(dts) // 2], dts[int(len(dts) * .95)], dts[-1]))
    raw = [0.0] + [(g_rows[i - 1][3] - g_rows[i][3]) / max(1e-6, g_rows[i][0] - g_rows[i - 1][0])
                   for i in range(1, len(g_rows))]
    W = 5
    sm = []
    for i in range(len(raw)):
        a, b = max(0, i - W), min(len(raw), i + W + 1)
        seg = [raw[j] for j in range(a, b)]
        sm.append(sum(seg) / len(seg))
    print("v_rad(smoothed) p50=%.1f p90=%.1f max=%.1f" % (
        sorted(sm)[len(sm) // 2], sorted(sm)[int(len(sm) * .9)], max(sm)))

    bins = [s for s in sm if s >= 700]
    print("frames with v>=700: %d (%.1f%%)" % (len(bins), 100.0 * len(bins) / len(sm)))
    segs, cur = [], None
    for i, v in enumerate(sm):
        if v >= 700:
            if cur is None:
                cur = [g_rows[i][0], g_rows[i][0], i]
            cur[1] = g_rows[i][0]; cur[2] = i
        else:
            if cur and g_rows[i][0] - cur[1] < 0.15:
                continue
            if cur:
                segs.append(cur); cur = None
    if cur:
        segs.append(cur)
    merged = []
    for s in segs:
        if merged and s[0] - merged[-1][1] < 0.15:
            merged[-1][1] = s[1]; merged[-1][2] = s[2]
        else:
            merged.append(list(s))
    print("\ncharge segments (v>=700):")
    prev_start = None
    for s in merged:
        dur = s[1] - s[0]
        idx0 = next(i for i, r in enumerate(g_rows) if r[0] >= s[0])
        idx1 = next(i for i, r in enumerate(g_rows) if r[0] >= s[1])
        d_dist = g_rows[idx0][3] - g_rows[idx1][3]
        avg = d_dist / dur if dur > 1e-6 else 0.0
        per = "" if prev_start is None else " period=%.3fs" % (s[0] - prev_start)
        print("  t=[%.3f,%.3f] dur=%.3fs radial=%.1f avg_speed=%.1f%s" % (s[0], s[1], dur, d_dist, avg, per))
        prev_start = s[0]

    out_base = [r for i, r in enumerate(g_rows) if not any(s[0] - 0.05 <= r[0] <= s[1] + 0.05 for s in merged)]
    if out_base:
        ob = sorted((g_rows[i - 1][3] - g_rows[i][3]) / max(1e-6, g_rows[i][0] - g_rows[i - 1][0])
                    for i in range(1, len(g_rows))
                    if not any(s[0] - 0.05 <= g_rows[i][0] <= s[1] + 0.05 for s in merged))
        print("outside-window radial speed p50=%.1f p95=%.1f" % (ob[len(ob) // 2], ob[int(len(ob) * .95)]))

    print("\n=== GROK facing ===")
    errs = [abs(r[5]) for r in g_rows[1:]]
    print("samples=%d mean_abs=%.2fdeg max_abs=%.2fdeg  (want offset -90 from dir-to-player)" % (
        len(errs), sum(errs) / len(errs), max(errs)))

    print("\n=== MINIONS motion ===")
    by = {}
    for r in mn_rows:
        by.setdefault(r[0], []).append(r)
    for name, rs in by.items():
        rs = [r for r in rs if not (abs(r[3]) < 1e-3 and abs(r[4]) < 1e-3)]
        if len(rs) < 2:
            continue
        base = rs[0][1]
        sp = []
        for i in range(1, len(rs)):
            dt = rs[i][2] - rs[i - 1][2]
            if dt > 1e-6:
                sp.append(math.hypot(rs[i][3] - rs[i - 1][3], rs[i][4] - rs[i - 1][4]) / dt)
        sp.sort()
        if not sp:
            continue
        over = [v for v in sp if base and v > base * 1.35]
        print("  %s base=%s n=%d spd p50=%.1f p95=%.1f max=%.1f over1.35x=%d" % (
            name, base, len(sp), sp[len(sp) // 2], sp[int(len(sp) * .95)], sp[-1], len(over)))
        e = [abs(r[6]) for r in rs]
        print("    facing mean_abs=%.2f max_abs=%.2f" % (sum(e) / len(e), max(e)))

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = OUT_DIR + r"\enemy_motion_" + stamp + ".json"
    json.dump({"grok_raw": raw_g, "grok_live": g_rows, "minions": mn_rows}, open(out_path, "w"))
    print("\njson -> " + out_path)


if __name__ == "__main__":
    main()
