# -*- coding: utf-8 -*-
import base64
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

EXPECTED_URL = "http://127.0.0.1:8001/mcp"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_ue
from formal_defaults import CFG_CDO, MENU_LEVEL
from mcp_ue import Mcp, PropsLease, get_props, is_pie_running, load_level, probe_mcp, ref_path
from round2_check import (
    SLATE,
    actor_loc,
    find_pawn,
    options_of,
    pie_nodes,
    set_actor_loc,
    slate,
    start_and_wait,
    stop_and_settle,
    wait_stopped,
)
from session_log import choose_session, forced_log_path, mark_session, scan_since

OUT_DIR = Path(r"D:\Projects\BigFishRoguelike\Tools\out\art-20261219")
OUT_DIR.mkdir(parents=True, exist_ok=True)
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
REPORT = OUT_DIR / ("101_pie_check_%s.txt" % STAMP)
SAMPLES = OUT_DIR / ("101_pie_samples_%s.json" % STAMP)
SLATE_FILE = OUT_DIR / ("101_pie_slate_%s.txt" % STAMP)
PNG_FILE = OUT_DIR / ("101_pie_levelup_%s.png" % STAMP)

ENEMY_CLASSES = [
    "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
    "/Game/Game/Enemies/BP_Enemy_Fast.BP_Enemy_Fast_C",
    "/Game/Game/Enemies/BP_Enemy_Heavy.BP_Enemy_Heavy_C",
]
PROJECTILE = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
PROJECTILE_CDO = "/Game/Game/Weapons/BP_OpeningProjectile.Default__BP_OpeningProjectile_C"
GEM = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"
GM_PROPS = [
    "Level", "XP", "XPToNext", "bLevelUpOpen", "GateMode", "bRunActive",
    "bManualPaused", "bRunEnded", "Health", "MaxHealth", "Kills", "RunGold",
    "RunDamageBonus",
]
CFG_PROPS = [
    "BaseXPToLevel", "PlayerMaxHealth", "EnemyContactDamage", "EnemyNormalHealth",
    "EnemyFastHealth", "EnemyHeavyHealth", "EnemyMaxHealth", "SpawnInterval1",
    "SpawnBatch1", "SpawnCap1", "OpeningProjectileSpeed",
]


class Evidence:
    def __init__(self):
        self.lines = []
        self.results = []
        self.data = {
            "started": datetime.now().isoformat(timespec="seconds"),
            "mcp_url": EXPECTED_URL,
            "report": str(REPORT),
            "samples": str(SAMPLES),
            "slate": str(SLATE_FILE),
            "png": str(PNG_FILE),
        }

    def say(self, text):
        line = str(text)
        print(line, flush=True)
        self.lines.append(line)
        REPORT.write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def check(self, ok, text):
        self.results.append(bool(ok))
        line = "[%s] %s" % ("PASS" if ok else "FAIL", text)
        self.say(line)
        self.data.setdefault("checks", []).append({"ok": bool(ok), "text": text, "line": line})
        return bool(ok)


def pie_refs(m, class_path):
    return [ref_path(a) for a in m_ue_find(m, class_path) if "UEDPIE" in ref_path(a)]


def m_ue_find(m, class_path):
    from mcp_ue import find_actors
    return find_actors(m, actor_type=class_path)


def gm_state(m, gm):
    got = get_props(m, gm, GM_PROPS)
    return {name: got.get(name) for name in GM_PROPS}


def aim_vector(m, pawn):
    props = get_props(m, pawn, ["AimDirection", "bAimHasBeenSet"])
    aim = props.get("AimDirection") or {}
    if props.get("bAimHasBeenSet"):
        ax, ay = float(aim.get("x") or 0.0), float(aim.get("y") or 0.0)
        length = (ax * ax + ay * ay) ** 0.5
        if length > 1e-4:
            return ax / length, ay / length
    transform = mcp_ue.unwrap(
        m.call(mcp_ue.TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60)
    ) or {}
    yaw = math.radians(float((transform.get("rotation") or {}).get("yaw") or 0.0))
    return math.cos(yaw), math.sin(yaw)


def enemy_map(m):
    out = {}
    for cls in ENEMY_CLASSES:
        for actor in m_ue_find(m, cls):
            rp = ref_path(actor)
            if "UEDPIE" not in rp:
                continue
            props = get_props(m, actor, ["Health", "MaxHealth"])
            if "Health" not in props:
                continue
            out[rp] = {
                "class": cls.rsplit(".", 1)[-1],
                "Health": float(props.get("Health")),
                "MaxHealth": float(props.get("MaxHealth") or 0.0),
            }
    return out


def actor_position(m, ref):
    transform = mcp_ue.unwrap(
        m.call(mcp_ue.TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref}}, 60)
    ) or {}
    loc = transform.get("location") or {}
    return float(loc.get("x", 0.0)), float(loc.get("y", 0.0)), float(loc.get("z", 0.0))


def screenshot(m, snapshot):
    ref = ""
    for line in snapshot.splitlines():
        if line.startswith("window ") and ("预览" in line or "Preview" in line):
            match = re.search(r"\[ref=(\w+)\]", line)
            if match:
                ref = match.group(1)
            break
    if not ref:
        return False, "Snapshot 没有预览窗口 ref"
    shot = m.call(SLATE, "Screenshot", {"ref": ref}, 180)
    if isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data"):
        PNG_FILE.write_bytes(base64.b64decode(shot["data"]))
        return True, str(PNG_FILE)
    return False, "Screenshot 返回空或非图片"


def main():
    if os.environ.get("UE_MCP_URL") != EXPECTED_URL:
        raise SystemExit("UE_MCP_URL 必须是 %s，实际 %r" % (EXPECTED_URL, os.environ.get("UE_MCP_URL")))
    if "--allow-8001" not in sys.argv:
        raise SystemExit("需显式传入 --allow-8001，防止误用 8000 主编辑器")
    if mcp_ue.MCP_URL != EXPECTED_URL:
        raise SystemExit("mcp_ue.MCP_URL 必须是 %s，实际 %s" % (EXPECTED_URL, mcp_ue.MCP_URL))
    ev = Evidence()
    ev.say("verify_101_pie %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    ev.say("worktree=%s mcp=%s forced_log=%s" % (ROOT, EXPECTED_URL, forced_log_path()))
    ok, text = probe_mcp()
    ev.say("PROBE %s" % text)
    if not ok:
        ev.check(False, "8001 MCP 不可用")
        return 2

    m = Mcp(client_name="verify-101-pie")
    m.initialize()
    if is_pie_running(m):
        ev.say("BUSY IsPIERunning=True，不抢局，不启动也不停止 PIE")
        ev.check(False, "PIE 已被占用，未进行验证")
        return 3
    ev.say("PRECHECK IsPIERunning=False")

    baselines = mark_session()
    window_start = time.time()
    lease = None
    started = False
    scan_choice = None
    scan = None
    open_snapshot = ""
    pre_seen_projectiles = set()
    open_seen_projectiles = set()
    post_seen_projectiles = set()
    overrides = {
        "BaseXPToLevel": 1,
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "SpawnProtectSeconds": 0.0,
        "EnemyNormalHealth": 20.0,
        "EnemyFastHealth": 5000.0,
        "EnemyHeavyHealth": 5000.0,
        "EnemyMaxHealth": 5000.0,
        "EnemyWeightNormal": 1.0,
        "EnemyWeightFast": 1.0,
        "EnemyWeightHeavy": 0.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.5,
        "SpawnBatch1": 1,
        "SpawnCap1": 20,
        "OpeningProjectileSpeed": 80.0,
        "OpeningProjectileDamage": 20.0,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "EliteSpawnTotal": 0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
    }
    for i in range(2, 6):
        overrides["SpawnInterval%d" % i] = 99999.0
        overrides["SpawnBatch%d" % i] = 0
        overrides["SpawnCap%d" % i] = 0

    try:
        lease = PropsLease(m, {CFG_CDO: overrides, PROJECTILE_CDO: {"initialLifeSpan": 12.0}})
        lease.enter()
        ev.data["config_before"] = lease.snapshot
        ev.say("LEASE entered keys=%d" % len(overrides))
        ev.say("LEASE readback=%s projectile_cdo=%s" % (
            json.dumps(get_props(m, {"refPath": CFG_CDO}, CFG_PROPS), ensure_ascii=False),
            json.dumps(get_props(m, {"refPath": PROJECTILE_CDO}, ["initialLifeSpan"]), ensure_ascii=False),
        ))

        gm = start_and_wait(m)
        started = True
        ev.say("PIE started gm=%s" % ref_path(gm))
        for _ in range(40):
            state = gm_state(m, gm)
            if state.get("bRunActive"):
                break
            time.sleep(0.25)
        ev.say("RUN_STATE %s" % json.dumps(state, ensure_ascii=False))
        ev.check(state.get("bRunActive") is True, "PIE 对局已开始 bRunActive=True")
        ev.data["gm_at_start"] = state

        pawn = None
        for _ in range(30):
            pawn = find_pawn(m)
            if pawn and "UEDPIE" in ref_path(pawn):
                break
            time.sleep(0.25)
        ev.check(bool(pawn), "PIE 玩家角色存在：%s" % (ref_path(pawn) if pawn else "缺失"))
        if not pawn:
            raise RuntimeError("找不到 PIE 玩家角色")
        ev.data["pawn"] = ref_path(pawn)

        deadline = time.time() + 25.0
        normal_refs = []
        fast_refs = []
        while time.time() < deadline:
            normal_refs = pie_refs(m, ENEMY_CLASSES[0])
            fast_refs = pie_refs(m, ENEMY_CLASSES[1])
            if normal_refs and fast_refs:
                break
            time.sleep(0.4)
        ev.say("SPAWNED normal=%d fast=%d" % (len(normal_refs), len(fast_refs)))
        ev.check(bool(normal_refs and fast_refs), "稳定场景已生成普通怪(1 击)与快速怪(高血量目标)")
        if not normal_refs or not fast_refs:
            raise RuntimeError("等待普通怪/快速怪超时")

        target = fast_refs[0]
        ev.data["target"] = target
        other_refs = [r for r in enemy_map(m) if r != target]
        for idx, other in enumerate(other_refs):
            set_actor_loc(m, {"refPath": other}, {
                "x": -3000.0 + (idx % 5) * 120.0,
                "y": -3000.0 - (idx // 5) * 120.0,
                "z": 100.0,
            })
        ev.say("CLEAR_LANE moved_other_enemies=%d" % len(other_refs))

        ploc = actor_loc(m, pawn)
        fx, fy = aim_vector(m, pawn)
        target_loc = {"x": ploc["x"] + fx * 350.0, "y": ploc["y"] + fy * 350.0, "z": ploc["z"]}
        set_actor_loc(m, {"refPath": target}, target_loc)
        ev.say("TARGET placed=%s forward=(%.2f,%.2f) player=(%.1f,%.1f,%.1f)" % (
            json.dumps(target_loc, ensure_ascii=False), fx, fy, ploc["x"], ploc["y"], ploc["z"]
        ))
        ev.data["target_initial_location"] = target_loc

        samples = []
        first_h = None
        last_h = None
        hit_time = None
        pre_t0 = time.time()
        while time.time() - pre_t0 < 14.0:
            projs = pie_refs(m, PROJECTILE)
            pre_seen_projectiles.update(projs)
            em = enemy_map(m)
            tgt = em.get(target)
            h = tgt["Health"] if tgt else None
            state = gm_state(m, gm)
            sample = {
                "phase": "pre",
                "t": round(time.time() - pre_t0, 3),
                "target_health": h,
                "target_present": tgt is not None,
                "target_location": actor_loc(m, {"refPath": target}),
                "projectiles": len(projs),
                "new_projectiles_total": len(pre_seen_projectiles),
                "gm": state,
            }
            samples.append(sample)
            if h is not None:
                if first_h is None:
                    first_h = h
                if h < first_h - 0.001 and hit_time is None:
                    hit_time = sample["t"]
                last_h = h
            if hit_time is not None and len(pre_seen_projectiles) >= 2:
                break
            time.sleep(0.2)
        ev.data["pre_samples"] = samples
        ev.say("PRE_DAMAGE first_h=%s last_h=%s hit_time=%s distinct_projectiles=%d" % (
            first_h, last_h, hit_time, len(pre_seen_projectiles)
        ))
        ev.check(first_h is not None and last_h is not None and last_h < first_h - 0.001,
                 "面板打开前攻击有效：目标 Health %.0f→%.0f" % (first_h or -1, last_h or -1))
        ev.check(len(pre_seen_projectiles) > 0,
                 "面板打开前观察到新发射投射物：%d 个不同 actor" % len(pre_seen_projectiles))
        if hit_time is None or not pre_seen_projectiles:
            raise RuntimeError("面板打开前未观察到有效攻击/伤害")

        before_open_projs = pie_refs(m, PROJECTILE)
        ev.say("BEFORE_TRIGGER projectiles=%d" % len(before_open_projs))

        normal_refs = pie_refs(m, ENEMY_CLASSES[0])
        live_normals = [r for r, v in enemy_map(m).items() if r in normal_refs and v["Health"] > 0]
        if live_normals:
            normal_refs = live_normals
        if not normal_refs:
            raise RuntimeError("触发升级时没有普通怪")
        normal = normal_refs[0]
        ploc = actor_loc(m, pawn)
        fx, fy = aim_vector(m, pawn)
        set_actor_loc(m, {"refPath": normal}, {"x": ploc["x"] + fx * 250.0, "y": ploc["y"] + fy * 250.0, "z": ploc["z"]})
        gems_before = set(pie_refs(m, GEM))
        ev.say("TRIGGER moved normal=%s to 250 forward; gems_before=%d" % (normal.rsplit(".", 1)[-1], len(gems_before)))
        gem = None
        auto_opened = False
        trigger_state = {}
        gem_deadline = time.time() + 8.0
        while time.time() < gem_deadline:
            trigger_state = gm_state(m, gm)
            if trigger_state.get("bLevelUpOpen"):
                auto_opened = True
                break
            gems_now = set(pie_refs(m, GEM))
            new_gems = sorted(gems_now - gems_before)
            if new_gems:
                gem = new_gems[0]
                break
            if gems_now:
                gem = sorted(gems_now)[0]
                break
            time.sleep(0.1)
        ev.check(auto_opened or bool(gem), "击杀后产生经验宝石并触发/等待拾取：%s trigger_state=%s" % (
            "已自动拾取直接打开面板" if auto_opened else (gem.rsplit(".", 1)[-1] if gem else "未找到"),
            json.dumps(trigger_state, ensure_ascii=False),
        ))
        if not auto_opened:
            if not gem:
                raise RuntimeError("没有新经验宝石，无法触发 XP 升级")
            pawn = find_pawn(m) or pawn
            ploc = actor_loc(m, pawn)
            set_actor_loc(m, {"refPath": gem}, ploc)
        opened = False
        open_state = {}
        for _ in range(40):
            open_state = gm_state(m, gm)
            if open_state.get("bLevelUpOpen"):
                opened = True
                break
            time.sleep(0.1)
        if not opened:
            ev.say("LEVELUP_OPEN opened=False state=%s" % json.dumps(open_state, ensure_ascii=False))
            ev.check(False, "真实 XP 宝石拾取触发三选一：bLevelUpOpen=True")
            raise RuntimeError("XP 拾取后未打开三选一")
        open_t0 = time.time()
        tracked_pre = set(pie_refs(m, PROJECTILE))
        target_loc_detect = actor_loc(m, {"refPath": target})
        tracked_dist = {}
        for pr in tracked_pre:
            try:
                p = actor_position(m, pr)
                tracked_dist[pr] = math.hypot(p[0] - target_loc_detect["x"], p[1] - target_loc_detect["y"])
            except Exception:
                pass
        open_initial = open_state
        open_target_initial = (enemy_map(m).get(target) or {}).get("Health")
        ev.say("LEVELUP_OPEN opened=True state=%s in_flight=%d" % (
            json.dumps(open_state, ensure_ascii=False), len(tracked_pre)
        ))
        ev.check(True, "真实 XP 宝石拾取触发三选一：bLevelUpOpen=True GateMode=%s XP=%s" % (
            open_state.get("GateMode"), open_state.get("XP")
        ))
        ev.data["open_state_initial"] = open_state
        ev.data["open_initial"] = open_initial
        ev.data["open_target_initial"] = open_target_initial
        ev.data["open_projectiles_at_detect"] = sorted(tracked_pre)
        tracked_initial_dist = dict(tracked_dist)
        ev.data["tracked_pre_projectile_initial_dist"] = tracked_initial_dist

        open_samples = []
        settle_until = time.time() + 1.35
        window_until = settle_until + 8.0
        window_start_mono = settle_until
        pre_window_proj = set()
        health_history = {}
        while time.time() < window_until:
            now = time.time()
            projs = pie_refs(m, PROJECTILE)
            open_seen_projectiles.update(projs)
            if now <= window_start_mono:
                pre_window_proj.update(projs)
            em = enemy_map(m)
            for rp, hp in em.items():
                health_history.setdefault(rp, []).append(hp["Health"])
            tgt = em.get(target)
            state = gm_state(m, gm)
            rel_proj = []
            target_loc_now = actor_loc(m, {"refPath": target})
            for pr in tracked_pre:
                if pr in projs:
                    try:
                        p = actor_position(m, pr)
                        d = math.hypot(p[0] - target_loc_now["x"], p[1] - target_loc_now["y"])
                        tracked_dist[pr] = min(tracked_dist.get(pr, 1e9), d)
                        rel_proj.append({
                            "ref": pr.rsplit(".", 1)[-1],
                            "dist": round(d, 1),
                            "pos": [round(p[0], 1), round(p[1], 1)],
                        })
                    except Exception:
                        pass
            sample = {
                "phase": "open",
                "t": round(now - open_t0, 3),
                "in_window": now > window_start_mono,
                "target_health": tgt["Health"] if tgt else None,
                "target_present": tgt is not None,
                "projectiles": len(projs),
                "new_during_open": len(set(projs) - pre_window_proj) if now > window_start_mono else 0,
                "gm": state,
                "tracked_pre_projectiles": rel_proj,
            }
            open_samples.append(sample)
            time.sleep(0.2)
        ev.data["open_samples"] = open_samples
        ev.data["tracked_pre_projectile_min_dist"] = tracked_dist

        open_end_state = gm_state(m, gm)
        ev.data["open_end_state"] = open_end_state
        snap = slate(m)
        SLATE_FILE.write_text(snap, encoding="utf-8")
        win, nodes = pie_nodes(snap)
        buttons = [n for n in nodes if n["kind"] == "button" and n["text"] == "按 1 选择"]
        opts = options_of(m, gm)
        live = {n["text"] for n in nodes if n["kind"] in ("text", "button")}
        ev.say("SLATE win=%s buttons=%s options=%s" % (
            win, [n["text"] for n in buttons], json.dumps(opts, ensure_ascii=False)
        ))
        ev.check(bool(buttons) and "按 1 选择" in live, "Slate 三选一面板可见，有「按 1 选择」按钮")
        shot_ok, shot_msg = screenshot(m, snap)
        ev.check(shot_ok, "三选一 PIE 窗口截图：%s" % shot_msg)
        ev.data["open_same_level_and_locked"] = (
            open_initial.get("Level") == open_end_state.get("Level")
            and open_initial.get("bLevelUpOpen") is True
        )
        ev.check(open_end_state.get("bLevelUpOpen") is True,
                 "面板全程保持打开：bLevelUpOpen=True GateMode=%s Level=%s" % (
                     open_end_state.get("GateMode"), open_end_state.get("Level")
                 ))

        target_healths_open = [hp for hp in health_history.get(target, [])]
        open_drop = (open_target_initial - min(target_healths_open)) if (open_target_initial is not None and target_healths_open) else None
        ev.say("OPEN_TARGET health_initial=%s samples_min=%s max_drop=%s history=%s" % (
            open_target_initial, min(target_healths_open) if target_healths_open else None, open_drop,
            target_healths_open[:12],
        ))
        ev.check(open_drop is not None and open_drop <= 0.001,
                 "升级面板期间目标 Health 不下降：初始 %.0f，最小 %.0f，下降 %.3f" % (
                     open_target_initial if open_target_initial is not None else -1,
                     min(target_healths_open) if target_healths_open else -1,
                     open_drop if open_drop is not None else -1,
                 ))

        any_drop = 0.0
        worst_ref = ""
        for rp, hist in health_history.items():
            if len(hist) >= 2:
                drop = hist[0] - min(hist)
                if drop > any_drop:
                    any_drop = drop
                    worst_ref = rp
        ev.check(any_drop <= 0.001,
                 "升级面板期间所有被采样敌人 Health 不下降：最大下降 %.3f（%s），共 %d 个敌人" % (
                     any_drop, worst_ref.rsplit(".", 1)[-1] if worst_ref else "-", len(health_history)
                 ))

        new_after_settle = open_seen_projectiles - pre_window_proj
        ev.say("OPEN_PROJECTILES pre_window=%d all_seen=%d new_after_settle=%d tracked_pre=%d" % (
            len(pre_window_proj), len(open_seen_projectiles), len(new_after_settle), len(tracked_pre)
        ))
        ev.say("OPEN_TRACKED_MIN_DIST %s" % json.dumps(
            {k.rsplit(".", 1)[-1]: round(v, 1) for k, v in tracked_dist.items()}, ensure_ascii=False
        ))
        ev.check(len(new_after_settle) == 0,
                 "升级面板期间没有新发射投射物（稳定 1.35s 后采样 8s；新 actor=%d）" % len(new_after_settle))
        nearing = any(d <= 140.0 for d in tracked_dist.values())
        ev.check(len(tracked_pre) > 0 and nearing,
                 "面板打开时已有在飞投射物接近目标并消失：初始在飞=%d，初始距离=%s，最近距离=%s" % (
                     len(tracked_pre),
                     [round(v, 1) for v in tracked_initial_dist.values()],
                     round(min(tracked_dist.values()), 1) if tracked_dist else None,
                 ))
        ev.check(open_initial.get("Kills") == open_end_state.get("Kills"),
                 "升级面板期间 Kills 不增加：%s→%s" % (open_initial.get("Kills"), open_end_state.get("Kills")))
        ev.check(open_initial.get("RunGold") == open_end_state.get("RunGold"),
                 "升级面板期间 RunGold 不增加：%s→%s" % (open_initial.get("RunGold"), open_end_state.get("RunGold")))
        ev.check(open_initial.get("XP") == open_end_state.get("XP"),
                 "升级面板期间 XP 不增加：%s→%s" % (open_initial.get("XP"), open_end_state.get("XP")))

        clicked = False
        after_pick = {}
        want_level = (open_end_state.get("Level") or 0) + 1
        for attempt in range(6):
            snap2 = slate(m)
            _w, ns = pie_nodes(snap2)
            btn = next((n for n in ns if n["kind"] == "button" and n["text"] == "按 1 选择"), None)
            if not btn or not btn["ref"]:
                time.sleep(0.4)
                continue
            mcp_ue.unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 60))
            clicked = True
            for _ in range(30):
                time.sleep(0.15)
                after_pick = gm_state(m, gm)
                if after_pick.get("Level") == want_level or not after_pick.get("bLevelUpOpen"):
                    break
            if after_pick.get("Level") == want_level and not after_pick.get("bLevelUpOpen"):
                break
            time.sleep(0.3)
        ev.say("PICK clicked=%s want_level=%s state=%s" % (
            clicked, want_level, json.dumps(after_pick, ensure_ascii=False)
        ))
        ev.check(clicked and after_pick.get("Level") == want_level and not after_pick.get("bLevelUpOpen"),
                 "Slate 点击选卡后离开面板：Level %s→%s bLevelUpOpen=%s GateMode=%s" % (
                     open_end_state.get("Level"), after_pick.get("Level"),
                     after_pick.get("bLevelUpOpen"), after_pick.get("GateMode")
                 ))

        post_t0 = time.time()
        post_initial = gm_state(m, gm)
        post_target_initial = (enemy_map(m).get(target) or {}).get("Health")
        post_samples = []
        post_hit = None
        post_drop_h = None
        while time.time() - post_t0 < 12.0:
            projs = pie_refs(m, PROJECTILE)
            post_seen_projectiles.update(projs)
            em = enemy_map(m)
            tgt = em.get(target)
            h = tgt["Health"] if tgt else None
            state = gm_state(m, gm)
            sample = {
                "phase": "post",
                "t": round(time.time() - post_t0, 3),
                "target_health": h,
                "target_present": tgt is not None,
                "new_projectiles_total": len(post_seen_projectiles - open_seen_projectiles),
                "projectiles": len(projs),
                "gm": state,
            }
            post_samples.append(sample)
            if post_target_initial is not None and h is not None and h < post_target_initial - 0.001:
                post_hit = sample
                post_drop_h = post_target_initial - h
                if len(post_seen_projectiles - open_seen_projectiles) > 0:
                    break
            if time.time() - post_t0 > 2.0 and state.get("bLevelUpOpen"):
                break
            time.sleep(0.2)
        ev.data["post_samples"] = post_samples
        ev.data["post_initial"] = post_initial
        ev.data["post_target_initial"] = post_target_initial
        new_post = post_seen_projectiles - open_seen_projectiles
        ev.say("POST_RECOVERY bLevelUpOpen=%s GateMode=%s Level=%s target_h=%s drop=%s new_projectiles=%d state=%s" % (
            state.get("bLevelUpOpen"), state.get("GateMode"), state.get("Level"),
            post_hit["target_health"] if post_hit else None,
            post_drop_h, len(new_post), json.dumps(state, ensure_ascii=False)
        ))
        ev.check(after_pick.get("GateMode") == 0 and after_pick.get("bLevelUpOpen") is False,
                 "选卡后门控清零：GateMode=0 bLevelUpOpen=False")
        ev.check(len(new_post) > 0, "选卡后恢复新攻击：观察到 %d 个此前未见的投射物 actor" % len(new_post))
        ev.check(post_hit is not None and post_drop_h and post_drop_h > 0.001,
                 "选卡后目标 Health 恢复下降：初始 %s→%s（下降 %s）" % (
                     post_target_initial, post_hit["target_health"] if post_hit else None, post_drop_h
                 ))

    except Exception as exc:
        ev.check(False, "验证异常：%s: %s" % (type(exc).__name__, str(exc)[:600]))
        import traceback
        ev.say(traceback.format_exc())
    finally:
        try:
            if is_pie_running(m):
                stop_and_settle(m)
            else:
                wait_stopped(m)
        except Exception as exc:
            ev.say("STOP_PIE_ERROR %s" % exc)
        try:
            if lease is not None:
                lease.exit()
                ev.data["lease"] = {
                    "restored": lease.restored,
                    "restore_ok": lease.restore_ok,
                    "problems": lease.problems,
                }
                ev.check(lease.restored and lease.restore_ok and not lease.problems,
                         "PropsLease 已还原并读回：%s projectile_cdo=%s" % (
                             json.dumps(get_props(m, {"refPath": CFG_CDO}, CFG_PROPS), ensure_ascii=False),
                             json.dumps(get_props(m, {"refPath": PROJECTILE_CDO}, ["initialLifeSpan"]), ensure_ascii=False),
                         ))
        except Exception as exc:
            ev.say("LEASE_RESTORE_ERROR %s" % exc)
        try:
            if started:
                load_level(m, MENU_LEVEL)
        except Exception as exc:
            ev.say("LOAD_MENU_ERROR %s" % exc)
        try:
            time.sleep(1.0)
            scan_choice = choose_session(baselines, window_start, time.time())
            ev.say("SESSION_LOG %s" % scan_choice.line())
            if scan_choice.grew:
                scan = scan_since(scan_choice.path, scan_choice.baseline_size)
                ev.say("LOG_SCAN %s" % scan.summary())
                for label, lines in (
                    ("BPRuntimeError", scan.bp_error_lines),
                    ("AccessedNone", scan.accessed_lines),
                    ("PIEError", scan.pie_error_lines),
                ):
                    for line in lines[:10]:
                        ev.say("  %s: %s" % (label, line[:500]))
                ev.check(not (scan.bp_error_lines or scan.accessed_lines or scan.pie_error_lines),
                         "PIE 零蓝图运行时错误：蓝图错误=%d AccessedNone=%d PIE错误=%d 总Error=%d" % (
                             len(scan.bp_error_lines), len(scan.accessed_lines),
                             len(scan.pie_error_lines), len(scan.error_lines)
                         ))
            else:
                ev.check(False, "PIE 会话日志未增长（强制路径）：%s" % scan_choice.line())
        except Exception as exc:
            ev.say("LOG_SCAN_ERROR %s" % exc)
        ev.data["results"] = [x["ok"] for x in ev.data.get("checks", [])]
        ev.data["ended"] = datetime.now().isoformat(timespec="seconds")
        ev.data["pass"] = all(ev.results) and len(ev.results) > 0
        SAMPLES.write_text(json.dumps(ev.data, ensure_ascii=False, indent=2), encoding="utf-8")
        passed = sum(1 for x in ev.results if x)
        ev.say("RESULT %s passed=%d failed=%d report=%s samples=%s" % (
            "PASS" if ev.data["pass"] else "FAIL", passed, len(ev.results) - passed,
            REPORT, SAMPLES
        ))
    return 0 if ev.data.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
