import sys, json, time, math, datetime
sys.path.insert(0, r"D:\Projects\BigFishRoguelike\Tools")
from mcp_ue import (Mcp, unwrap, TS_ACTOR, TS_OBJECT, is_pie_running, start_pie, stop_pie,
                    find_actors, as_ref, ref_path, current_level, load_level, get_props)
from formal_defaults import ARENA_LEVEL, PAWN_CLASS, ENEMY_CLASSES

OUT_DIR = r"D:\Projects\BigFishRoguelike\Tools\out"
IDLE_S = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
WALK_S = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
FAR = 4000.0


def pick_body(m, actor_ref):
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": actor_ref}, 120))
    names = [(c.get("refPath") or "").split(".")[-1] for c in comps]
    for c, n in zip(comps, names):
        if n == "BodyMesh":
            return {"refPath": c["refPath"]}, n
    for c, n in zip(comps, names):
        if n.startswith("Body"):
            return {"refPath": c["refPath"]}, n
    return None, ",".join(names)


def sample(m, comp):
    v = unwrap(m.call(TS_OBJECT, "get_properties", {"instance": comp,
                    "properties": ["RelativeLocation", "RelativeRotation", "RelativeScale3D"]}, 120))
    loc = v.get("RelativeLocation") or {}
    rot = v.get("RelativeRotation") or {}
    sc = v.get("RelativeScale3D") or {}
    return [loc.get("x", 0.0), loc.get("y", 0.0), loc.get("z", 0.0),
            rot.get("pitch", 0.0), rot.get("yaw", 0.0), rot.get("roll", 0.0),
            sc.get("x", 1.0), sc.get("y", 1.0), sc.get("z", 1.0)]


def run_series(m, comp, seconds):
    rows = []
    t0 = time.time()
    while time.time() - t0 < seconds:
        try:
            rows.append([round(time.time() - t0, 4)] + sample(m, comp))
        except Exception as e:
            print("sample err", str(e)[:120])
            break
    return rows


def summarize(rows, label):
    if len(rows) < 5:
        print("%s: samples=%d too few" % (label, len(rows)))
        return None
    zs = [r[3] for r in rows]
    zmax, zmin = max(zs), min(zs)
    mean = sum(zs) / len(zs)
    piv = [i for i in range(1, len(rows) - 1)
           if (zs[i] - zs[i - 1]) > 0 and (zs[i] - zs[i + 1]) >= 0 and zs[i] > mean]
    periods = [rows[piv[i]][0] - rows[piv[i - 1]][0] for i in range(1, len(piv))
               if 0.02 < rows[piv[i]][0] - rows[piv[i - 1]][0] < 5.0]
    period = sorted(periods)[len(periods) // 2] if periods else 0.0
    out = {"label": label, "samples": len(rows), "span": rows[-1][0] - rows[0][0],
           "z_min": zmin, "z_max": zmax, "z_amp": (zmax - zmin) / 2.0,
           "period_p50": period, "freq_hz": (1.0 / period) if period > 1e-6 else 0.0,
           "pitch_span": max(r[4] for r in rows) - min(r[4] for r in rows),
           "yaw_span": max(r[5] for r in rows) - min(r[5] for r in rows),
           "roll_span": max(r[6] for r in rows) - min(r[6] for r in rows),
           "scalez_span": max(r[9] for r in rows) - min(r[9] for r in rows)}
    print("%s: samples=%d span=%.2fs z_span=%.2fcm amp=%.2f period=%.3fs freq=%.2fHz "
          "pitch=%.2f yaw=%.2f roll=%.2f scalez=%.3f" % (
              label, out["samples"], out["span"], zmax - zmin, out["z_amp"], period,
              out["freq_hz"], out["pitch_span"], out["yaw_span"], out["roll_span"],
              out["scalez_span"]))
    return out


def main():
    m = Mcp(client_name="dev-anim"); m.initialize()
    if is_pie_running(m):
        print("ABORT PIE running"); sys.exit(3)
    if "L_Arena" not in (current_level(m) or ""):
        load_level(m, ARENA_LEVEL)
    start_pie(m)
    result = {}
    try:
        t0 = time.time()
        while not find_actors(m, actor_type=PAWN_CLASS) and time.time() - t0 < 40:
            time.sleep(0.3)
        pl = as_ref(find_actors(m, actor_type=PAWN_CLASS)[0])
        pcomp, pname = pick_body(m, pl)
        result["player_comp"] = pname
        time.sleep(1.5)
        idle_rows = run_series(m, pcomp, IDLE_S)
        result["idle"] = summarize(idle_rows, "PLAYER idle")
        result["idle_rows"] = idle_rows

        unwrap(m.call(TS_ACTOR, "set_actor_transform",
                      {"actor": pl, "xform": {"location": {"x": FAR, "y": 0.0, "z": 100.0},
                                              "rotation": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
                                              "scale": {"x": 1.0, "y": 1.0, "z": 1.0}}}, 60))

        en = None
        tw = time.time()
        while time.time() - tw < 90 and not en:
            for cls in ENEMY_CLASSES:
                got = find_actors(m, actor_type=cls)
                if got:
                    en = as_ref(got[0])
                    break
            if not en:
                time.sleep(0.5)
        if en:
            ecomp, ename = pick_body(m, en)
            result["enemy_comp"] = ename
            result["enemy"] = ref_path(en)
            walk_rows, blends = [], []
            t0 = time.time()
            while time.time() - t0 < WALK_S:
                try:
                    walk_rows.append([round(time.time() - t0, 4)] + sample(m, ecomp))
                except Exception as e:
                    print("sample err", str(e)[:120])
                    break
                if len(walk_rows) % 4 == 0:
                    try:
                        blends.append(get_props(m, en, ["AnimBlend", "AnimPhase"]).get("AnimBlend"))
                    except Exception:
                        pass
            result["walk"] = summarize(walk_rows, "ENEMY walk")
            result["walk_rows"] = walk_rows
            result["blend_samples"] = blends
            print("blend samples:", blends)
        else:
            print("NO ENEMY")
    finally:
        stop_pie(m)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    p = OUT_DIR + r"\anim_" + stamp + ".json"
    json.dump(result, open(p, "w"), ensure_ascii=False)
    print("json -> " + p)


if __name__ == "__main__":
    main()