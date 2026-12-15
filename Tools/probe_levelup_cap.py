# -*- coding: utf-8 -*-
import json, sys, time, os, re, hashlib
sys.path.insert(0, "Tools")
import mcp_ue
from formal_defaults import CFG_CDO, WAVE_CDO

SLATE = "SlateInspectorToolset.SlateInspectorToolset"
ARENA = "/Game/Game/Maps/L_Arena"
MENU = "/Game/Game/Maps/L_MainMenu"
OPT_C = {"refPath": "/Game/Game/Data/S_UpgradeOption.S_UpgradeOption_C"}
FIELDS = ("UpgradeRunDamageBonus", "UpgradeMaxHealthAdd", "UpgradeMoveSpeedAdd")
GM_FIELDS = ["Level", "XP", "XPToNext", "bLevelUpOpen", "RunDamageBonus", "MaxHealth",
             "Health", "bRunActive", "Kills", "RunGold", "GateMode"]
CFG_ASSET = "Content/Game/Data/BP_GameConfig.uasset"


def xform(m, a, fn="get_actor_transform", loc=None):
    args = {"actor": a}
    if loc is not None:
        args["xform"] = {"location": loc}
    return mcp_ue.unwrap(m.call(mcp_ue.TS_ACTOR, fn, args, 120))


def snap(m):
    s = mcp_ue.unwrap(m.call(SLATE, "Snapshot", {"ref": "", "maxDepth": 30}, 180))
    return s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)


def opt_buttons(txt):
    out, lines = {}, txt.splitlines()
    for i, ln in enumerate(lines):
        for f in FIELDS:
            if ln.strip().startswith('text "%s"' % f):
                for j in range(i + 1, min(i + 8, len(lines))):
                    mm = re.search(r"button .*\[ref=(\w+)\]", lines[j])
                    if mm:
                        out[f] = mm.group(1)
                        break
    return out


def gmv(m, gm):
    return mcp_ue.get_props(m, gm, GM_FIELDS)


def nopt(m, gm):
    c = mcp_ue.unwrap(m.call(mcp_ue.TS_ACTOR, "get_components",
                             {"actor": gm, "component_type": OPT_C}, 120))
    return len(c) if isinstance(c, list) else -1


def nall(m, gm):
    c = mcp_ue.unwrap(m.call(mcp_ue.TS_ACTOR, "get_components", {"actor": gm}, 120))
    return len(c) if isinstance(c, list) else -1


def find_pawn(m):
    for a in mcp_ue.find_actors(m, actor_type="/Script/Engine.Pawn"):
        if "BP_PlayerCharacter" in mcp_ue.ref_path(a):
            return a
    return None


def feed(m, ecls):
    pawn = find_pawn(m)
    if not pawn:
        return False
    ploc = xform(m, pawn).get("location")
    moved = 0
    for cls in ecls:
        for e in mcp_ue.find_actors(m, actor_type=cls):
            xform(m, e, "set_actor_transform",
                  {"x": ploc["x"] + 300.0, "y": ploc["y"], "z": ploc["z"]})
            moved += 1
            if moved >= 2:
                break
        if moved >= 2:
            break
    for _ in range(10):
        time.sleep(1.0)
        gems = mcp_ue.find_actors(m, actor_type="/Game/Game/Pickups/BP_XPGem.BP_XPGem_C")
        if gems:
            pawn = find_pawn(m)
            ploc = xform(m, pawn).get("location")
            for g in gems:
                xform(m, g, "set_actor_transform", ploc)
            return True
    return False


def fhash(p):
    b = open(p, "rb").read()
    return len(b), hashlib.sha256(b).hexdigest()[:16]


def main():
    cap = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    tag = sys.argv[2] if len(sys.argv) > 2 else ("cap%d" % cap)
    out = "Tools/out/_tmp_probe_cap_%s_lv%%d.txt" % tag
    postcap = "Tools/out/_tmp_probe_cap_%s_postcap.txt" % tag

    m = mcp_ue.Mcp(client_name="probe-levelup-cap")
    m.initialize()
    print("TAG", tag, "CAP_OVERRIDE", cap or "(none, use formal)")
    print("PIE_RUNNING_BEFORE", mcp_ue.is_pie_running(m))
    print("GATELOCK", os.path.exists("Tools/out/.gate.lock"))
    print("CFG_FILE_BEFORE size=%d sha16=%s" % fhash(CFG_ASSET))
    ecls = mcp_ue.resolve_enemy_classes(m, WAVE_CDO)
    print("ENEMY_CLASSES", ecls)
    print("LEVEL_LOAD", mcp_ue.load_level(m, ARENA))

    ov = {CFG_CDO: {"BaseXPToLevel": 1, "EnemyMaxHealth": 1, "EnemyMoveSpeed": 0}}
    if cap:
        ov[CFG_CDO]["MaxUpgradeLevel"] = cap
    lease = mcp_ue.PropsLease(m, ov)
    lease.enter()
    print("LEASE_IN", mcp_ue.get_props(m, {"refPath": CFG_CDO},
          ["BaseXPToLevel", "EnemyMaxHealth", "EnemyMoveSpeed", "MaxUpgradeLevel"]))
    t0 = time.time()
    try:
        mcp_ue.start_pie(m)
        for _ in range(25):
            time.sleep(1)
            if mcp_ue.is_pie_running(m):
                break
        gm = None
        for _ in range(30):
            for a in mcp_ue.find_actors(m, actor_type="/Script/Engine.GameModeBase"):
                rp = mcp_ue.ref_path(a)
                if "BP_GameMode_C" in rp and "Menu" not in rp:
                    gm = a
                    break
            if gm:
                break
            time.sleep(1)
        print("PIE", bool(gm), "OPT0", nopt(m, gm), "ALLCOMP0", nall(m, gm), flush=True)
        for step in range(1, 9):
            opened = False
            tries = 25 if step <= 4 else 6
            for _ in range(tries):
                p = gmv(m, gm)
                if p.get("bLevelUpOpen"):
                    opened = True
                    break
                feed(m, ecls)
            if not opened:
                print("step=%d NO_PANEL t=%5.1f OPT=%d ALL=%d %s" % (
                    step, time.time() - t0, nopt(m, gm), nall(m, gm), gmv(m, gm)), flush=True)
                break
            txt = snap(m)
            gets = opt_buttons(txt)
            p = gmv(m, gm)
            print("step=%d t=%5.1f Level=%s XP=%s XPToNext=%s OPT=%d ALL=%d DMG=%s MaxHP=%s HP=%s Kills=%s Gold=%s GateMode=%s btns=%s" % (
                step, time.time() - t0, p.get("Level"), p.get("XP"), p.get("XPToNext"),
                nopt(m, gm), nall(m, gm), p.get("RunDamageBonus"), p.get("MaxHealth"),
                p.get("Health"), p.get("Kills"), p.get("RunGold"), p.get("GateMode"), gets), flush=True)
            open(out % step, "w", encoding="utf-8").write(txt)
            pick = FIELDS[(step - 1) % 3]
            ref = gets.get(pick)
            if not ref:
                print("  NO_REF_FOR", pick, flush=True)
                break
            mcp_ue.unwrap(m.call(SLATE, "Click", {"ref": ref}, 120))
            time.sleep(1.0)
            q = gmv(m, gm)
            print("  CLICK %s -> Level=%s XP=%s LVopen=%s OPT=%d ALL=%d DMG=%s MaxHP=%s HP=%s MoveSpdRef=%s active=%s" % (
                pick, q.get("Level"), q.get("XP"), q.get("bLevelUpOpen"), nopt(m, gm), nall(m, gm),
                q.get("RunDamageBonus"), q.get("MaxHealth"), q.get("Health"),
                mcp_ue.get_props(m, find_pawn(m), ["MoveSpeedRef"]).get("MoveSpeedRef"),
                q.get("bRunActive")), flush=True)
            if q.get("bRunActive") is False:
                print("  RUN_ENDED", q, flush=True)
                break
        print("-- post-cap probe", flush=True)
        for i in range(4):
            time.sleep(2.0)
            p = gmv(m, gm)
            alive = sum(len(mcp_ue.find_actors(m, actor_type=c)) for c in ecls)
            print("   t+%ds Level=%s XP=%s XPToNext=%s LVopen=%s OPT=%d ALL=%d active=%s alive=%d GateMode=%s" % (
                2 * (i + 1), p.get("Level"), p.get("XP"), p.get("XPToNext"), p.get("bLevelUpOpen"),
                nopt(m, gm), nall(m, gm), p.get("bRunActive"), alive, p.get("GateMode")), flush=True)
            feed(m, ecls)
        txt = snap(m)
        open(postcap, "w", encoding="utf-8").write(txt)
        print("   slate_has_option_title:", any(f in txt for f in FIELDS))
        print("   slate_has_LevelUp_token:", "LevelUp" in txt)
        pawn = find_pawn(m)
        print("   pawn_alive:", bool(pawn), "MoveSpeedRef:",
              mcp_ue.get_props(m, pawn, ["MoveSpeedRef"]).get("MoveSpeedRef") if pawn else None)
    finally:
        print("STOP", mcp_ue.stop_pie(m))
        print("LEASE_EXIT", lease.exit(), "PROBLEMS", lease.problems)
        print("LEASE_READBACK", mcp_ue.get_props(m, {"refPath": CFG_CDO},
              ["BaseXPToLevel", "EnemyMaxHealth", "EnemyMoveSpeed", "MaxUpgradeLevel"]))
        print("LEVEL_BACK", mcp_ue.load_level(m, MENU))
        print("CFG_FILE_AFTER size=%d sha16=%s" % fhash(CFG_ASSET))
        print("CFG_is_dirty", mcp_ue.is_dirty(m, "/Game/Game/Data/BP_GameConfig.BP_GameConfig"))


if __name__ == "__main__":
    main()