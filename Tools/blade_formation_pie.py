# -*- coding: utf-8 -*-
"""#105 R4-E PIE probe: blade polygon formation, add/upgrade re-arrange, damage cadence, facing."""
from __future__ import annotations

import base64
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import blade_formation_check as bfc
import mcp_ue
from mcp_ue import TS_ACTOR, TS_OBJECT, get_props, is_pie_running, ref_path, unwrap
from formal_defaults import (
    CFG_CDO,
    ENEMY_CLASSES,
    FORMAL_CFG,
    GI_CDO,
    ORBIT_BLADE_CLASS,
    PROJECTILE_CLASS,
    START_WEAPON_BLADE,
    START_WEAPON_MISSILE,
)
import round2_check as r2

OUT_DIR = ROOT / "Tools" / "out" / "art-20261219"
OUT_DIR.mkdir(parents=True, exist_ok=True)
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
REPORT = OUT_DIR / ("105_pie_%s.txt" % STAMP)
SAMPLES = OUT_DIR / ("105_pie_samples_%s.json" % STAMP)
SLATE_FILE = OUT_DIR / ("105_pie_slate_%s.txt" % STAMP)
PNG_FILE = OUT_DIR / ("105_pie_blades_%s.png" % STAMP)
SLATE = "SlateInspectorToolset.SlateInspectorToolset"
GEM_CLASS = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"
PLAYER_CDO = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
BLADE_PROPS = ["SlotAngle", "OrbitAngle", "OrbitAngularSpeed", "OrbitRadius", "WeaponDamage",
               "HitInterval", "ContactRadius", "bOrbit"]
GM_PROPS = ["Level", "XP", "XPToNext", "bLevelUpOpen", "GateMode", "bRunActive", "bRunEnded",
            "RunDamageBonus", "RunBladeSpeedBonus", "RunBladeRadiusBonus"]

SAMPLE = {"stamp": STAMP, "phases": []}


class PieReport(bfc.Report):
    def __init__(self):
        super().__init__("blade_formation_pie")
        self.lines = []

    def say(self, text):
        super().say(text)
        REPORT.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def pie_actors(m, cls):
    return [a for a in mcp_ue.find_actors(m, actor_type=cls) if "UEDPIE" in ref_path(a)]


def pie_blades(m):
    return pie_actors(m, ORBIT_BLADE_CLASS)


def tt(m, ref):
    got = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref_path(ref)}}, 60))
    return got if isinstance(got, dict) else {}


def loc_of(m, ref):
    return tt(m, ref).get("location") or {}


def yaw_of(m, ref):
    return num((tt(m, ref).get("rotation") or {}).get("yaw"), 0.0)


def gm_state(m, gm):
    return get_props(m, gm, GM_PROPS)


def read_health(m, ref):
    for key in ("health", "Health"):
        got = get_props(m, ref, [key])
        if key in got and isinstance(got.get(key), (int, float)):
            return float(got[key])
    return None


def blade_rows(m):
    pawn = r2.find_pawn(m)
    pl = loc_of(m, pawn) if pawn else {}
    rows = []
    for b in pie_blades(m):
        p = get_props(m, b, BLADE_PROPS)
        loc = loc_of(m, b)
        polar = None
        if pl and loc:
            polar = math.degrees(math.atan2(float(loc["y"]) - float(pl["y"]),
                                            float(loc["x"]) - float(pl["x"]))) % 360.0
        rows.append({
            "ref": ref_path(b),
            "slot": num(p.get("SlotAngle")), "orbit": num(p.get("OrbitAngle")),
            "speed": num(p.get("OrbitAngularSpeed")), "radius": num(p.get("OrbitRadius")),
            "damage": num(p.get("WeaponDamage")), "hit_interval": num(p.get("HitInterval")),
            "contact": num(p.get("ContactRadius")), "bOrbit": p.get("bOrbit"),
            "polar": polar, "loc": loc,
        })
    return rows


def check_formation(rep, label, rows, want_n, tag):
    n = len(rows)
    rep.ok(n == want_n, "%s blade count=%d want=%d" % (label, n, want_n))
    if n != want_n or n < 2:
        return
    angs = sorted(r["polar"] for r in rows if r["polar"] is not None)
    if len(angs) != n:
        rep.ok(False, label + " polar angles unreadable")
        return
    gaps = [(angs[(i + 1) % n] - angs[i]) % 360.0 for i in range(n)]
    want = 360.0 / n
    rep.ok(all(abs(g - want) <= 2.0 for g in gaps),
           "%s n=%d polar gaps=%s (want %.1f +-2) polars=%s" % (
               label, n, ["%.2f" % g for g in gaps], want, ["%.2f" % a for a in angs]))
    slots = sorted(r["slot"] for r in rows if r["slot"] is not None)
    sgaps = [(slots[(i + 1) % n] - slots[i]) % 360.0 for i in range(n)]
    rep.ok(len(slots) == n and all(abs(g - want) <= 0.01 for g in sgaps),
           "%s SlotAngle gaps=%s (want %.1f)" % (label, ["%.2f" % g for g in sgaps], want))
    speeds = [r["speed"] for r in rows if r["speed"] is not None]
    rep.ok(len(speeds) == n and (max(speeds) - min(speeds)) <= 1e-3,
           "%s OrbitAngularSpeed equal: %s" % (label, speeds))
    orbits = [r["orbit"] for r in rows if r["orbit"] is not None]
    if len(orbits) == n:
        spread = max(orbits) - min(orbits)
        rep.ok(spread <= 2.0, "%s frozen OrbitAngle spread=%.2f deg (<=2; no phase misalignment) values=%s" % (
            label, spread, ["%.2f" % a for a in orbits]))
    SAMPLE["phases"].append({"label": tag, "n": n, "gaps": gaps, "rows": rows})


def check_rates(m, rep, label, want_speed):
    blades = pie_blades(m)
    if not blades:
        rep.ok(False, label + " no blades for rate check")
        return
    a0, t0 = {}, {}
    for b in blades:
        rp = ref_path(b)
        a0[rp] = num(get_props(m, b, ["OrbitAngle"]).get("OrbitAngle"), 0.0)
        t0[rp] = time.time()
    time.sleep(0.9)
    rates = []
    for b in blades:
        rp = ref_path(b)
        a1 = num(get_props(m, b, ["OrbitAngle"]).get("OrbitAngle"), 0.0)
        t1 = time.time()
        rates.append((a1 - a0[rp]) / (t1 - t0[rp]))
    spread = max(rates) - min(rates)
    mean = sum(rates) / len(rates)
    tol = max(15.0, want_speed * 0.1)
    rep.ok(spread <= tol, "%s measured angular rates=%s spread=%.1f<=%.1f" % (
        label, ["%.1f" % r for r in rates], spread, tol))
    rep.ok(abs(mean - want_speed) <= tol, "%s mean rate=%.1f want=%.1f +-%.1f" % (label, mean, want_speed, tol))
    SAMPLE["phases"].append({"label": label + "_rates", "rates": rates, "want": want_speed})


def enemies(m):
    out = []
    for cls in ENEMY_CLASSES:
        out.extend(pie_actors(m, cls))
    return out


def wait_enemy(m, timeout=5.0, exclude=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        es = [e for e in enemies(m) if ref_path(e) != exclude]
        if es:
            return es[0]
        time.sleep(0.2)
    return None


def kill_for_levelup(m, gm, timeout=20.0, exclude=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = gm_state(m, gm)
        if st.get("bLevelUpOpen"):
            return True
        blades = pie_blades(m)
        e = wait_enemy(m, 1.5, exclude=exclude)
        if e and blades:
            bl = loc_of(m, blades[0])
            try:
                r2.set_actor_loc(m, e, {"x": bl["x"], "y": bl["y"], "z": bl["z"]})
            except Exception:
                pass
        t1 = time.time()
        while time.time() - t1 < 2.5:
            st = gm_state(m, gm)
            if st.get("bLevelUpOpen"):
                break
            time.sleep(0.15)
        pawn = r2.find_pawn(m)
        pl = loc_of(m, pawn) if pawn else None
        if pl:
            for g in pie_actors(m, GEM_CLASS):
                try:
                    r2.set_actor_loc(m, g, pl)
                except Exception:
                    pass
        if gm_state(m, gm).get("bLevelUpOpen"):
            return True
        time.sleep(0.2)
    return False


def click_first_option(m, rep, label):
    for _ in range(30):
        snap = r2.slate(m)
        _win, nodes = r2.pie_nodes(snap)
        btn = next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 1 选择"), None)
        if btn and btn.get("ref"):
            SLATE_FILE.write_text(snap, encoding="utf-8")
            try:
                unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 60))
            except Exception as exc:
                rep.say("%s click error: %s" % (label, exc))
            return True
        time.sleep(0.4)
    rep.ok(False, label + " did not find option button 按 1 选择")
    return False


def take_screenshot(m):
    try:
        snap = r2.slate(m)
        win_ref = ""
        for line in snap.splitlines():
            if line.startswith("window ") and ("预览" in line or "Preview" in line):
                import re
                mm = re.search(r"\[ref=(\w+)\]", line)
                if mm:
                    win_ref = mm.group(1)
                break
        if not win_ref:
            return ""
        shot = m.call(SLATE, "Screenshot", {"ref": win_ref}, 180)
        if isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data"):
            PNG_FILE.write_bytes(base64.b64decode(shot["data"]))
            return str(PNG_FILE)
    except Exception as exc:
        return "screenshot error: %s" % exc
    return ""


def measure_damage(m, rep, label, dummy, n, speed, window=6.0):
    dmg = None
    rows = blade_rows(m)
    if rows:
        dmg = rows[0]["damage"]
    if dmg is None:
        dmg = 8.0
    dummy_ref = ref_path(dummy)
    pawn = r2.find_pawn(m)
    ploc = loc_of(m, pawn) if pawn else {}
    corner = {"x": 3800.0, "y": 3800.0, "z": float(ploc.get("z", 0.0) or 0.0)}

    def clear_others():
        moved = 0
        for e in enemies(m):
            if ref_path(e) == dummy_ref:
                continue
            try:
                r2.set_actor_loc(m, e, corner)
                moved += 1
            except Exception:
                pass
        return moved

    moved0 = clear_others()
    rep.say("%s clear_other_enemies moved=%d corner=3800,3800" % (label, moved0))
    h0 = read_health(m, dummy)
    if h0 is None:
        rep.ok(False, label + " dummy health unreadable")
        return
    t0 = time.time()
    prev = h0
    events = []
    drops = 0
    bad = 0
    loop_i = 0
    moved_mid = 0
    while time.time() - t0 < window:
        loop_i += 1
        if loop_i % 20 == 0:
            moved_mid += clear_others()
        h = read_health(m, dummy)
        if h is None:
            break
        if h < prev - 1e-5:
            drop = prev - h
            k = round(drop / dmg)
            events.append({"t": round(time.time() - t0, 3), "drop": round(drop, 3), "hits": k})
            if k >= 1 and abs(drop - dmg * k) <= 0.02:
                drops += k
            else:
                bad += 1
        prev = h
        time.sleep(0.03)
    elapsed = time.time() - t0
    total = (h0 - prev) if prev is not None else 0.0
    hits = total / dmg if dmg else 0.0
    rep.ok(len(events) > 0 and hits > 0.5 and bad == 0,
           "%s hits=%.1f in %.1fs (%.2f/s; per blade %.2f/s; %.2f hits/blade/rev) events=%d bad=%d dmg=%.1f" % (
               label, hits, elapsed, hits / elapsed if elapsed else 0.0,
               hits / elapsed / n if elapsed and n else 0.0,
               (hits / n) / (elapsed * speed / 360.0) if elapsed and n and speed else 0.0,
               len(events), bad, dmg))
    if len(events) >= 2:
        gaps = [events[i + 1]["t"] - events[i]["t"] for i in range(len(events) - 1)]
        rep.say("%s mean gap=%.3fs min=%.3fs max=%.3fs n_events=%d" % (
            label, sum(gaps) / len(gaps), min(gaps), max(gaps), len(events)))
    SAMPLE["phases"].append({"label": label + "_damage", "dmg": dmg, "hits": hits, "elapsed": elapsed,
                             "rate": hits / elapsed if elapsed else 0.0,
                             "per_blade_rate": hits / elapsed / n if elapsed and n else 0.0,
                             "hits_per_blade_rev": (hits / n) / (elapsed * speed / 360.0) if elapsed and n and speed else 0.0,
                             "cleared_others": moved0, "cleared_mid": moved_mid,
                             "events": events[:40]})


def movement_comp(m, pawn):
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}}, 120)) or []
    for c in comps:
        rp = c.get("refPath") if isinstance(c, dict) else str(c)
        if rp and ("CharMoveComp" in rp or "CharacterMovement" in rp):
            return rp
    return ""


def yaw_rot(m, pawn):
    got = get_props(m, pawn, ["CurrentYawRot"])
    return num((got.get("CurrentYawRot") or {}).get("yaw"), None)


def try_slate_facing(m, rep, pawn):
    """Official SlateInspector only: click preview image to focus, then repeated PressKey S."""
    SLATE = "SlateInspectorToolset.SlateInspectorToolset"
    try:
        snap = r2.slate(m)
        lines = snap.splitlines()
        win_ref = ""
        img_ref = ""
        in_preview = False
        for line in lines:
            if line.startswith("window ") and "Preview" in line:
                in_preview = True
                mm = re.search(r"\[ref=(\w+)\]", line)
                if mm:
                    win_ref = mm.group(1)
                continue
            if in_preview:
                if line.startswith("window "):
                    break
                if img_ref == "" and line.strip().startswith("image ") and "[ref=" in line:
                    mm = re.search(r"\[ref=(\w+)\]", line)
                    if mm:
                        img_ref = mm.group(1)
        rep.say("SLATE_PREVIEW win_ref=%s img_ref=%s" % (win_ref, img_ref))
        if not win_ref:
            rep.say("MANUAL_NOT_VERIFIED no Preview window in Slate snapshot; real movement input stays a manual play item")
            return
        if img_ref:
            try:
                unwrap(m.call(SLATE, "Click", {"ref": img_ref}, 60))
            except Exception as exc:
                rep.say("SLATE_PREVIEW click failed: %s" % exc)
        comp = movement_comp(m, pawn)
        v0 = get_props(m, comp, ["Velocity"]) if comp else {}
        p0 = loc_of(m, pawn)
        yaw0 = yaw_rot(m, pawn)
        yaws = []
        vels = []
        presses = 0
        t0 = time.time()
        while time.time() - t0 < 1.5:
            try:
                unwrap(m.call(SLATE, "PressKey", {"key": "S"}, 30))
                presses += 1
            except Exception as exc:
                rep.say("SLATE PressKey failed: %s" % exc)
                break
            y = yaw_rot(m, pawn)
            if y is not None:
                yaws.append(y)
            if comp and presses % 4 == 0:
                vels.append(get_props(m, comp, ["Velocity"]).get("Velocity"))
        time.sleep(1.0)
        y_stop = yaw_rot(m, pawn)
        v_after = get_props(m, comp, ["Velocity"]) if comp else {}
        p1 = loc_of(m, pawn)
        rep.say("SLATE_PRESS presses=%d yaw0=%s yaws=%s vels=%s" % (
            presses, yaw0, ["%.1f" % y for y in yaws[-8:]], json.dumps(vels[:4], ensure_ascii=False)))
        rep.say("SLATE_PRESS_STOP y_stop=%s vel=%s actor_yaw=%.2f pos0=%s pos1=%s" % (
            y_stop, json.dumps(v_after, ensure_ascii=False), yaw_of(m, pawn),
            json.dumps(p0, ensure_ascii=False), json.dumps(p1, ensure_ascii=False)))
        moved = any(isinstance(v, dict) and (abs(num(v.get("x"), 0.0)) + abs(num(v.get("y"), 0.0))) > 10.0 for v in vels)
        if yaws and moved:
            rep.ok(abs(yaws[-1] - 180.0) <= 12.0,
                   "blade facing follows horizontal velocity (-X from Slate PressKey S): yaw=%.1f want=180 +-12" % yaws[-1])
            if y_stop is not None:
                rep.ok(abs(y_stop - yaws[-1]) <= 12.0,
                       "blade facing holds last direction after stopping: %.1f -> %.1f" % (yaws[-1], y_stop))
        else:
            rep.say("MANUAL_NOT_VERIFIED Slate PressKey S did not produce readable horizontal velocity; real movement input stays a manual play item")
        SAMPLE["phases"].append({"label": "slate_facing", "presses": presses, "yaw0": yaw0, "yaws": yaws,
                                 "y_stop": y_stop, "vels": vels[:10], "vel_after": v_after,
                                 "pos0": p0, "pos1": p1, "moved": moved})
    except Exception as exc:
        import traceback
        rep.say("SLATE EXC %s" % traceback.format_exc()[:600])
        rep.say("MANUAL_NOT_VERIFIED slate PressKey facing attempt failed: %s" % exc)


def blade_phase(m, rep):
    overrides = {
        "BaseXPToLevel": 1, "EnemyXP": 1,
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "SpawnProtectSeconds": 0.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0, "EnemyFastMoveSpeed": 0.0, "EnemyHeavyMoveSpeed": 0.0,
        "EnemyMaxHealth": 4.0, "EnemyNormalHealth": 4.0, "EnemyFastHealth": 4.0, "EnemyHeavyHealth": 4.0,
        "EnemyWeightNormal": 1.0, "EnemyWeightFast": 0.0, "EnemyWeightHeavy": 0.0,
        "SpawnTierEnd1": 9999.0, "SpawnInterval1": 2.0, "SpawnBatch1": 1, "SpawnCap1": 40,
        "EliteSpawnStartTime": 99999.0, "EliteSpawnIntervalTime": 99999.0, "EliteSpawnTotal": 0,
        "MidBossSpawnTime": 99999.0, "FinalBossSpawnTime": 99999.0,
        "OrbitBladeCount": 2, "UpgradeBladeAdd": 1, "OrbitBladeDamage": 8.0,
        "UpgradeBladeSpeedAdd": 60.0,
        "UpgradeWeightDamage": 0.0, "UpgradeWeightHealth": 0.0, "UpgradeWeightSpeed": 0.0,
        "UpgradeWeightMultiShot": 0.0, "UpgradeWeightBlade": 1.0, "UpgradeWeightSpread": 0.0,
        "UpgradeWeightShockwave": 0.0, "UpgradeWeightSplit": 0.0,
        "UpgradeWeightBladeSpeed": 0.0, "UpgradeWeightBladeRadius": 0.0,
        "UpgradeWeightFireRate": 0.0, "UpgradeWeightProjectileSpeed": 0.0, "UpgradeWeightLifesteal": 0.0,
    }
    missing = [k for k in overrides if k not in FORMAL_CFG]
    if missing:
        rep.say("override keys not in FORMAL_CFG: %s" % missing)
    lease = mcp_ue.PropsLease(m, {
        CFG_CDO: overrides,
        GI_CDO: {"StartWeaponId": START_WEAPON_BLADE},
        PLAYER_CDO: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0},
                     "CurrentYawRot": {"pitch": 0.0, "yaw": 135.0, "roll": 0.0}},
    })
    lease.enter()
    try:
        gm = r2.start_and_wait(m)
        for _ in range(60):
            if gm_state(m, gm).get("bRunActive"):
                break
            time.sleep(0.25)
        st = gm_state(m, gm)
        rep.say("RUN_STATE %s" % json.dumps(st, ensure_ascii=False))
        rep.ok(st.get("bRunActive") is True, "blade PIE run active")
        for _ in range(40):
            if len(pie_blades(m)) == 2 and r2.find_pawn(m):
                break
            time.sleep(0.25)
        pawn = r2.find_pawn(m)
        rep.ok(bool(pawn), "PIE pawn found")
        props = get_props(m, pawn, ["AimDirection", "bAimHasBeenSet", "CurrentYawRot"])
        rep.say("PAWN_AIM %s" % json.dumps(props, ensure_ascii=False))
        rep.ok(props.get("bAimHasBeenSet") is True, "arrow-equivalent aim state injected (bAimHasBeenSet=True, AimDirection=(0,1,0))")
        time.sleep(1.2)
        yaw_rest = num((get_props(m, pawn, ["CurrentYawRot"]).get("CurrentYawRot") or {}).get("yaw"), None)
        actor_yaw = yaw_of(m, pawn)
        rep.say("BLADE_REST yaw=%s actor_yaw=%s" % (yaw_rest, actor_yaw))
        rep.ok(yaw_rest is not None and abs(yaw_rest - 135.0) <= 3.0,
               "blade at rest holds injected last facing CurrentYawRot.Yaw=%.2f (want 135; actor forward=%.2f; aim=+Y 90)" % (
                   yaw_rest if yaw_rest is not None else -999, actor_yaw))
        SAMPLE["phases"].append({"label": "rest_facing", "yaw": yaw_rest, "actor_yaw": actor_yaw, "aim": props})

        check_rates(m, rep, "initial", 180.0)
        try_slate_facing(m, rep, pawn)
        time.sleep(0.5)

        before_refs = set(ref_path(e) for e in enemies(m))
        hi_ok = mcp_ue.set_props(m, {"refPath": CFG_CDO}, {
            "EnemyNormalHealth": 500000.0, "EnemyFastHealth": 500000.0,
            "EnemyHeavyHealth": 500000.0, "EnemyMaxHealth": 500000.0})
        rep.say("ENEMY_HP_HIGH set=%s" % hi_ok)
        dummy = None
        t0 = time.time()
        while time.time() - t0 < 25.0 and dummy is None:
            for e in enemies(m):
                if ref_path(e) in before_refs:
                    continue
                h = read_health(m, e)
                if h is not None and h > 1000.0:
                    dummy = e
                    break
            time.sleep(0.3)
        lo_ok = mcp_ue.set_props(m, {"refPath": CFG_CDO}, {
            "EnemyNormalHealth": 4.0, "EnemyFastHealth": 4.0,
            "EnemyHeavyHealth": 4.0, "EnemyMaxHealth": 4.0})
        rep.say("ENEMY_HP_LOW set=%s" % lo_ok)
        dummy_ref = ref_path(dummy) if dummy else ""
        if rep.ok(bool(dummy), "high-HP dummy spawned via GameConfig (health=%s)" % (read_health(m, dummy) if dummy else None)):
            pl = loc_of(m, pawn)
            r2.set_actor_loc(m, dummy, {"x": float(pl["x"]) + 140.0, "y": float(pl["y"]), "z": float(pl["z"])})
            time.sleep(0.4)
            measure_damage(m, rep, "n2_180", dummy, 2, 180.0)

        def report_options(tag, want_kind):
            opts = r2.options_of(m, gm)
            titles = [str(o.get("Title") or "") for o in opts]
            rep.say("%s OPTIONS %s" % (tag, json.dumps(opts, ensure_ascii=False)))
            rep.ok(len(opts) == 3 and all(want_kind in t for t in titles),
                   "%s offers %s card only: %s" % (tag, want_kind, titles))
            return titles

        def open_panel(tag):
            opened = kill_for_levelup(m, gm, 20.0, exclude=dummy_ref)
            rep.ok(opened, tag + " level-up panel opened")
            if opened:
                time.sleep(0.35)
            return opened

        def wait_pick(step, want_n):
            ok = False
            for attempt in range(3):
                for _ in range(30):
                    st2 = gm_state(m, gm)
                    if not st2.get("bLevelUpOpen") and len(pie_blades(m)) == want_n:
                        ok = True
                        break
                    time.sleep(0.15)
                if ok:
                    break
                snap = r2.slate(m)
                _win, nodes = r2.pie_nodes(snap)
                btn = next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 1 选择"), None)
                if btn and btn.get("ref"):
                    try:
                        unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 60))
                    except Exception as exc:
                        rep.say("retry click %s error: %s" % (step, exc))
                    rep.say("RETRY_CLICK %s attempt=%d" % (step, attempt + 1))
                time.sleep(0.4)
            st2 = gm_state(m, gm)
            rep.ok(ok and len(pie_blades(m)) == want_n and not st2.get("bLevelUpOpen"),
                   "%s after picking option: blades=%d Level=%s bLevelUpOpen=%s" % (
                       step, len(pie_blades(m)), st2.get("Level"), st2.get("bLevelUpOpen")))
            if ok:
                time.sleep(0.15)

        if open_panel("n2"):
            report_options("n2", "环绕刃")
            check_formation(rep, "n2_frozen", blade_rows(m), 2, "n2")
            click_first_option(m, rep, "n2_add")
            wait_pick("add1", 3)
            check_rates(m, rep, "add1", 180.0)
            if dummy and read_health(m, dummy) is not None:
                measure_damage(m, rep, "n3_180", dummy, 3, 180.0)

            if open_panel("n3"):
                report_options("n3", "环绕刃")
                check_formation(rep, "n3_frozen", blade_rows(m), 3, "n3")
                click_first_option(m, rep, "n3_add")
                wait_pick("add2", 4)
                check_rates(m, rep, "add2", 180.0)
                if dummy and read_health(m, dummy) is not None:
                    measure_damage(m, rep, "n4_180", dummy, 4, 180.0)

        if len(pie_blades(m)) == 4:
            png = take_screenshot(m)
            rep.say("SCREENSHOT %s" % png)
            SAMPLE["screenshot"] = png
            set_props_ok = mcp_ue.set_props(m, {"refPath": CFG_CDO}, {
                "UpgradeWeightBlade": 0.0, "UpgradeWeightBladeSpeed": 1.0,
                "UpgradeWeightLifesteal": 0.0,
            })
            rep.say("WEIGHT_SWITCH blade->speed %s" % set_props_ok)
            if open_panel("n4"):
                report_options("n4", "刃转速")
                check_formation(rep, "n4_frozen", blade_rows(m), 4, "n4")
                click_first_option(m, rep, "speed")
                for _ in range(60):
                    st2 = gm_state(m, gm)
                    if not st2.get("bLevelUpOpen") and abs(num(st2.get("RunBladeSpeedBonus"), 0.0) or 0.0) > 1.0:
                        break
                    time.sleep(0.15)
                time.sleep(0.3)
                rows = blade_rows(m)
                speeds = [r["speed"] for r in rows]
                rep.ok(len(speeds) == 4 and all(abs((s or 0.0) - 240.0) <= 0.01 for s in speeds),
                       "speed upgrade applies to all blades: OrbitAngularSpeed=%s want=240" % speeds)
                check_rates(m, rep, "speed240", 240.0)
                if dummy and read_health(m, dummy) is not None:
                    measure_damage(m, rep, "n4_240", dummy, 4, 240.0)
                if open_panel("n4_240"):
                    report_options("n4_240", "刃转速")
                    check_formation(rep, "n4_240_frozen", blade_rows(m), 4, "n4_240")
        rates180 = {}
        for ph in SAMPLE["phases"]:
            if ph.get("label") in ("n2_180_damage", "n3_180_damage", "n4_180_damage"):
                rates180[ph["label"]] = ph.get("per_blade_rate")
        vals = [v for v in rates180.values() if v]
        if len(vals) >= 2:
            rep.ok(max(vals) <= min(vals) * 1.3 + 0.02,
                   "per-blade hit frequency unchanged across blade counts at 180 deg/s: %s" % json.dumps(rates180))
        SAMPLE["gm_end"] = gm_state(m, gm)
    finally:
        r2.stop_and_settle(m)
        lease.exit()
        rep.ok(lease.restored and lease.restore_ok and not lease.problems,
               "blade-phase CDO lease restored: %s" % json.dumps(lease.problems, ensure_ascii=False))
        SAMPLE["blade_lease_problems"] = lease.problems


def missile_phase(m, rep):
    overrides = {
        "BaseXPToLevel": 999999, "EnemyXP": 0,
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0,
        "EliteSpawnStartTime": 99999.0, "EliteSpawnIntervalTime": 99999.0, "EliteSpawnTotal": 0,
        "MidBossSpawnTime": 99999.0, "FinalBossSpawnTime": 99999.0,
        "EnemyMoveSpeed": 0.0, "EnemyNormalMoveSpeed": 0.0, "EnemyFastMoveSpeed": 0.0, "EnemyHeavyMoveSpeed": 0.0,
        "SpawnTierEnd1": 9999.0, "SpawnInterval1": 2.0, "SpawnCap1": 10,
    }
    lease = mcp_ue.PropsLease(m, {
        CFG_CDO: overrides,
        GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE},
        PLAYER_CDO: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0}},
    })
    lease.enter()
    try:
        gm = r2.start_and_wait(m)
        for _ in range(60):
            if gm_state(m, gm).get("bRunActive"):
                break
            time.sleep(0.25)
        pawn = None
        for _ in range(40):
            pawn = r2.find_pawn(m)
            if pawn:
                break
            time.sleep(0.25)
        if not rep.ok(bool(pawn), "missile phase pawn found"):
            return
        time.sleep(1.5)
        pstate = get_props(m, pawn, ["AimDirection", "bAimHasBeenSet", "CurrentYawRot"])
        rep.say("MISSILE_PAWN %s" % json.dumps(pstate, ensure_ascii=False))
        rep.ok(pstate.get("bAimHasBeenSet") is True, "missile phase AIM injected bAimHasBeenSet=True AimDirection=(0,1,0)")
        yaw = num((pstate.get("CurrentYawRot") or {}).get("yaw"), None)
        rep.ok(yaw is not None and abs(yaw - 90.0) <= 5.0,
               "missile facing follows AimDirection: CurrentYawRot.Yaw=%s want=90 +-5" % yaw)
        samples = []
        t0 = time.time()
        while time.time() - t0 < 4.0 and len(samples) < 8:
            projs = pie_actors(m, PROJECTILE_CLASS)
            for pr in projs:
                y = yaw_of(m, pr)
                if abs(y - 90.0) <= 8.0 or abs(y - 270.0) <= 8.0:
                    samples.append(y)
            time.sleep(0.2)
        rep.ok(len(samples) >= 1 and all(abs(y - 90.0) <= 8.0 for y in samples),
               "opening projectiles fly along AimDirection +Y: yaws=%s" % ["%.1f" % y for y in samples[:8]])
        SAMPLE["phases"].append({"label": "missile_aim", "yaw": yaw, "proj_yaws": samples[:8]})
    finally:
        r2.stop_and_settle(m)
        lease.exit()
        rep.ok(lease.restored and lease.restore_ok and not lease.problems,
               "missile-phase CDO lease restored: %s" % json.dumps(lease.problems, ensure_ascii=False))
        SAMPLE["missile_lease_problems"] = lease.problems


def main(out_path=""):
    bfc.require_8001()
    rep = PieReport()
    rep.say("blade_formation_pie %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    rep.say("worktree=%s mcp=%s" % (ROOT, mcp_ue.MCP_URL))
    ok, text = mcp_ue.probe_mcp()
    rep.say("PROBE %s" % text)
    if not ok:
        return 2
    m = mcp_ue.Mcp(client_name="blade-formation-pie")
    m.initialize()
    if is_pie_running(m):
        rep.say("BUSY IsPIERunning=True; not touching PIE")
        rep.finish()
        return 3
    if (ROOT / "Tools" / "out" / ".gate.lock").exists():
        rep.say("BUSY gate lock held; not starting PIE")
        rep.finish()
        return 3
    rep.say("PRECHECK IsPIERunning=False gate_lock=free")
    try:
        blade_phase(m, rep)
        missile_phase(m, rep)
    except Exception as exc:
        import traceback
        rep.say("EXCEPTION %s" % exc)
        rep.say(traceback.format_exc()[:2000])
        rep.problems.append("exception: %s" % exc)
    SAMPLE["finished"] = datetime.now().isoformat(timespec="seconds")
    SAMPLES.write_text(json.dumps(SAMPLE, ensure_ascii=False, indent=1), encoding="utf-8")
    code = rep.finish()
    if out_path:
        Path(out_path).write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return code
