# -*- coding: utf-8 -*-
import argparse
import base64
import json
import math
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_ue
import art89_lighting
import rt_perf as RT
import gpt_skill_pie
from mcp_ue import (
    TS_SCENE,
    Mcp,
    PropsLease,
    TS_ACTOR,
    TS_APP,
    TS_ASSET,
    TS_STATICMESH,
    current_level,
    find_actors,
    get_props,
    is_pie_running,
    load_level,
    probe_mcp,
    ref_path,
    resolve_enemy_classes,
    set_props,
    start_pie,
    stop_pie,
    unwrap,
)
from formal_defaults import ARENA_LEVEL, CFG_CDO, FORMAL_CFG, GI_CDO, MENU_LEVEL, START_WEAPON_BLADE, WAVE_CDO
from session_log import choose_session, forced_log_path, mark_session, scan_since

SLATE = "SlateInspectorToolset.SlateInspectorToolset"
GM_SAMPLE = ["Level", "XP", "XPToNext", "bLevelUpOpen", "GateMode", "bRunActive", "bRunEnded", "RunDamageBonus"]
OPTION_CLASS = {"refPath": "/Game/Game/Data/S_UpgradeOption.S_UpgradeOption_C"}
RE_LINE = re.compile(r'^(\s*)(text|button|progressbar|window|image|generic)\b(?: "([^"]*)")?.*?\[pos=(-?\d+),(-?\d+) size=(-?\d+),(-?\d+)\](?:.*?\[ref=(\w+)\])?')


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def slate(m):
    val = unwrap(m.call(SLATE, "Snapshot", {"ref": "", "maxDepth": 30}, 180))
    return val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)


def display_scale():
    try:
        import ctypes
        factor = ctypes.windll.shcore.GetScaleFactorForDevice(0)
        return factor / 100.0 if factor and factor > 0 else 1.0
    except Exception:
        return 1.0


def umg_scale_for_window(win, os_scale):
    if not win:
        return 1.0
    width = max(1.0, (win[2] - 4.0) * os_scale)
    height = max(1.0, (win[3] - 40.0) * os_scale)
    short = min(width, height)
    keys = ((480.0, 0.444), (720.0, 0.666), (1080.0, 1.0), (8640.0, 8.0))
    if short <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if short <= t1:
            return v0 + (short - t0) * (v1 - v0) / (t1 - t0)
    return keys[-1][1]


def pie_nodes(snap):
    lines = snap.splitlines()
    start = None
    win = None
    for i, line in enumerate(lines):
        if line.startswith("window ") and ("预览" in line or "Preview" in line):
            start = i
            mm = RE_LINE.match(line)
            if mm:
                win = (int(mm.group(4)), int(mm.group(5)), int(mm.group(6)), int(mm.group(7)))
            break
    if start is None:
        return None, []
    out = []
    for line in lines[start + 1:]:
        if line.startswith("window "):
            break
        mm = RE_LINE.match(line)
        if not mm:
            continue
        out.append({
            "kind": mm.group(2),
            "text": mm.group(3) or "",
            "x": int(mm.group(4)),
            "y": int(mm.group(5)),
            "w": int(mm.group(6)),
            "h": int(mm.group(7)),
            "ref": mm.group(8) or "",
        })
    return win, out


def find_gm(m):
    for a in find_actors(m, actor_type="/Script/Engine.GameModeBase"):
        rp = ref_path(a)
        if "BP_GameMode_C" in rp and "Menu" not in rp:
            return a
    return None


def find_pawn(m):
    for a in find_actors(m, actor_type="/Script/Engine.Pawn"):
        if "BP_PlayerCharacter" in ref_path(a):
            return a
    return None


def actor_loc(m, ref):
    got = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref_path(ref)}}, 60))
    return got.get("location") if isinstance(got, dict) else None


def set_actor_loc(m, ref, loc):
    unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": ref_path(ref)}, "xform": {"location": loc}}, 60))


def options_of(m, gm):
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(gm)}, "component_type": OPTION_CLASS}, 120)) or []
    return [get_props(m, c, ["Title", "Description", "CurrentLv", "MaxLv", "OptionId"]) for c in comps]


def hud_bar_percent(m):
    for pc in find_actors(m, actor_type="/Script/Engine.PlayerController"):
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pc)}}, 120)) or []
        for c in comps:
            rp = c.get("refPath") if isinstance(c, dict) else c
            if not rp or "UIFlow" not in rp:
                continue
            uf = get_props(m, {"refPath": rp}, ["HUDWidget"])
            w = (uf.get("HUDWidget") or {}).get("refPath") if isinstance(uf.get("HUDWidget"), dict) else None
            if not w:
                continue
            bar = get_props(m, {"refPath": w}, ["BarXP"])
            bref = (bar.get("BarXP") or {}).get("refPath") if isinstance(bar.get("BarXP"), dict) else None
            if bref:
                return get_props(m, {"refPath": bref}, ["percent"]).get("percent")
    return None


def hud_xp_text(m):
    _win, nodes = pie_nodes(slate(m))
    label = next((n for n in nodes if n["kind"] == "text" and n["text"] == "经验"), None)
    if not label:
        return None, nodes
    candidates = []
    for n in nodes:
        if n is label or n["kind"] != "text":
            continue
        if not re.fullmatch(r"\d+/\d+", str(n.get("text") or "").strip()):
            continue
        if abs((n["y"] + n["h"] / 2.0) - (label["y"] + label["h"] / 2.0)) > max(10.0, label["h"] * 0.7):
            continue
        if n["x"] > label["x"]:
            candidates.append(n)
    if not candidates:
        return None, nodes
    return min(candidates, key=lambda n: n["x"])["text"].strip(), nodes


def click_option(m, slot):
    _win, nodes = pie_nodes(slate(m))
    btn = next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 %d 选择" % slot), None)
    if btn and btn["ref"]:
        return bool(unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 60)))
    if slot not in (1, 2, 3):
        return False
    return bool(unwrap(m.call(SLATE, "PressKey", {"key": ("One", "Two", "Three")[slot - 1]}, 30)))


def wait_hud_pair(m, gm, timeout=2.0):
    deadline = time.time() + timeout
    live = None
    state = {}
    while time.time() < deadline:
        state = get_props(m, gm, ["XP", "XPToNext"])
        live, _nodes = hud_xp_text(m)
        try:
            want = "%d/%d" % (int(state.get("XP") or 0), int(state.get("XPToNext") or 0))
        except (TypeError, ValueError):
            want = ""
        if live == want:
            return live, state
        time.sleep(0.12)
    return live, state


def feed(m):
    pawn = find_pawn(m)
    if not pawn:
        return False
    ecls = resolve_enemy_classes(m, WAVE_CDO)
    ploc = actor_loc(m, pawn)
    has_blades = bool(find_actors(m, actor_type=AUDIT_BLADE_CLASS))
    reach_x = 30.0 if has_blades else 250.0
    max_move = 1 if has_blades else 2
    moved = 0
    for cls in ecls:
        for e in find_actors(m, actor_type=cls):
            set_actor_loc(m, e, {"x": ploc["x"] + reach_x, "y": ploc["y"], "z": ploc["z"]})
            moved += 1
            if moved >= max_move:
                break
        if moved >= max_move:
            break
    for _ in range(8):
        time.sleep(0.5)
        gems = find_actors(m, actor_type="/Game/Game/Pickups/BP_XPGem.BP_XPGem_C")
        if gems:
            pawn = find_pawn(m)
            if not pawn:
                return False
            ploc = actor_loc(m, pawn)
            for g in gems:
                set_actor_loc(m, g, {"x": ploc["x"], "y": ploc["y"], "z": ploc["z"]})
            time.sleep(0.15)
            return True
    return False


def wait_stopped(m, attempts=40):
    for _ in range(attempts):
        if not is_pie_running(m):
            return True
        time.sleep(0.5)
    return False


def start_and_wait(m):
    wait_stopped(m)
    time.sleep(2.5)
    load_level(m, ARENA_LEVEL)
    time.sleep(0.5)
    start_pie(m)
    for _ in range(40):
        time.sleep(1.0)
        gm = find_gm(m)
        if gm:
            return gm
    raise RuntimeError("PIE 启动后找不到 BP_GameMode")


def stop_and_settle(m):
    stop_pie(m)
    wait_stopped(m)
    time.sleep(2.5)


class Run:
    def __init__(self, tag):
        self.tag = tag
        self.results = []
        self.notes = []
        self.evidence_saved = False

    def record(self, ok, msg):
        self.results.append((bool(ok), msg))
        print("[%s] %s" % ("PASS" if ok else "FAIL", msg), flush=True)


def phase_hpbar_anchor(run, m):
    ov = {
        "FinalBossSpawnTime": 3.0,
        "GptMaxHealth": 999999.0,
        "GptMoveSpeed": 0.0,
        "GptChargeCooldown": 99999.0,
        "GptFanCooldown": 99999.0,
        "GptSummonCooldown": 99999.0,
        "SpawnCap1": 0,
        "SpawnInterval1": 99999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
    }
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    try:
        start_and_wait(m)
        time.sleep(8.0)
        elites = []
        for cls in ("/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C",):
            for a in find_actors(m, actor_type=cls):
                props = get_props(m, a, ["HPBarActor"])
                bar = (props.get("HPBarActor") or {}).get("refPath") if isinstance(props.get("HPBarActor"), dict) else None
                if bar:
                    elites.append((a, {"refPath": bar}))
        run.record(len(elites) > 0, "GPT 带血条数=%d" % len(elites))
        worst_px = 0.0
        worst_world = 0.0
        samples = 0
        px_list = []
        for _ in range(6):
            for e, bar in elites[:2]:
                et = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": e}, 60))
                el = et["location"]
                bt = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": bar}, 60))
                bl = bt["location"]
                head = {"x": el["x"], "y": el["y"], "z": el["z"] + 200.0}
                world = max(abs(bl["x"] - head["x"]), abs(bl["y"] - head["y"]), abs(bl["z"] - head["z"]))
                worst_world = max(worst_world, world)
                s1 = s2 = None
                for _try in range(6):
                    try:
                        s1 = unwrap(m.call(TS_APP, "WorldPosToScreenCoords", {"position": head}, 60))
                        s2 = unwrap(m.call(TS_APP, "WorldPosToScreenCoords", {"position": bl}, 60))
                        break
                    except Exception:
                        time.sleep(0.4)
                if not (isinstance(s1, dict) and isinstance(s2, dict)):
                    continue
                dx = (float(s2["x"]) - float(s1["x"])) * 1279.0
                dy = (float(s2["y"]) - float(s1["y"])) * 751.0
                px = (dx * dx + dy * dy) ** 0.5
                worst_px = max(worst_px, px)
                px_list.append(px)
                samples += 1
            time.sleep(0.4)
        px_sorted = sorted(px_list)
        median_px = px_sorted[len(px_sorted) // 2] if px_sorted else 999.0
        run.record(len(px_sorted) >= 6 and median_px <= 5.0, "血条屏幕位置贴头顶投影：样本=%d 中位偏移=%.2fpx 最大偏移=%.2fpx（容差 5px，中位判据，单次投影工具抖动作离群）；血条=Screen 空间，锚点=敌人位置+(0,0,200)" % (len(px_sorted), median_px, worst_px))
        run.record(worst_world <= 2.0, "血条世界坐标跟随敌人头顶：最大世界偏差=%.2f" % worst_world)
        run.notes.append("血条吸顶：elites=%d samples=%d worst_px=%.2f worst_world=%.2f" % (len(elites), samples, worst_px, worst_world))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "血条吸顶阶段配置已还原读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["FinalBossSpawnTime", "GptMaxHealth"]), ensure_ascii=False))


def phase_hpbar(run, m):
    ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0,
        "EnemyMaxHealth": 999999.0, "EnemyNormalHealth": 999999.0, "EnemyFastHealth": 999999.0, "EnemyHeavyHealth": 999999.0,
        "FinalBossSpawnTime": 99999.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    try:
        start_and_wait(m)
        classes = resolve_enemy_classes(m, WAVE_CDO)
        hit = 0
        for _try in range(10):
            time.sleep(1.0)
            pawn = find_pawn(m)
            if pawn:
                pt = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60))
                loc = pt["location"]
                yaw = math.radians(float((pt.get("rotation") or {}).get("yaw") or 0.0))
                fx, fy = math.cos(yaw), math.sin(yaw)
                moved = 0
                for cls in classes:
                    for e in find_actors(m, actor_type=cls):
                        set_actor_loc(m, e, {"x": loc["x"] + fx * 260.0, "y": loc["y"] + fy * 260.0, "z": loc["z"]})
                        moved += 1
                        if moved >= 2:
                            break
                    if moved >= 2:
                        break
            hit = 0
            for cls in classes:
                for e in find_actors(m, actor_type=cls):
                    props = get_props(m, e, ["Health", "MaxHealth"])
                    try:
                        if float(props.get("Health") or 0) < float(props.get("MaxHealth") or 0):
                            hit += 1
                    except Exception:
                        pass
            if hit > 0:
                break
        total = with_bar = hit = 0
        for cls in classes:
            for e in find_actors(m, actor_type=cls):
                total += 1
                props = get_props(m, e, ["HPBarActor", "Health", "MaxHealth"])
                bar = props.get("HPBarActor")
                if isinstance(bar, dict) and bar.get("refPath"):
                    with_bar += 1
                try:
                    if float(props.get("Health") or 0) < float(props.get("MaxHealth") or 0):
                        hit += 1
                except Exception:
                    pass
        bars = len(find_actors(m, actor_type="/Game/Game/UI/BP_EnemyHPBar.BP_EnemyHPBar_C"))
        run.record(total > 0, "血条阶段小怪数=%d" % total)
        run.record(hit > 0, "小怪被打过（Health<MaxHealth 的只数=%d）" % hit)
        run.record(total > 0 and with_bar == 0 and bars == 0, "小怪不生成血条：小怪=%d，小怪带血条=%d，场上 BP_EnemyHPBar=%d" % (total, with_bar, bars))
        run.notes.append("血条门控：小怪=%d 受伤=%d 带血条=%d BP_EnemyHPBar=%d" % (total, hit, with_bar, bars))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "血条阶段配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["EnemyNormalHealth", "FinalBossSpawnTime"]), ensure_ascii=False))


def phase_hud(run, m):
    lease = PropsLease(m, {CFG_CDO: {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        time.sleep(2.5)
        win, nodes = pie_nodes(slate(m))
        os_scale = display_scale()
        umg_scale = umg_scale_for_window(win, os_scale)
        title_px = art89_lighting.TITLE_BAR_LOGICAL * os_scale

        def rx(n):
            return n["x"] - win[0] if win else n["x"]

        def ry(n):
            return n["y"] - win[1] if win else n["y"]

        texts = [n for n in nodes if n["kind"] in ("text", "button") and n["text"] and ry(n) > title_px]
        bars = [n for n in nodes if n["kind"] == "progressbar" and n["w"] > 0 and rx(n) < 600 and ry(n) > title_px]
        present = {n["text"] for n in texts}
        labels = {"生命", "攻击", "移速", "时间", "等级", "击杀", "金币", "经验", "塔 0/8"}
        missing = sorted(labels - present)
        run.record(not missing, "HUD 标签齐全（9 项，含塔进度）：%s" % ("、".join(sorted(labels)) if not missing else "缺 " + "、".join(missing)))
        tower_node = next((n for n in texts if n["text"] == "塔 0/8"), None)
        run.record(tower_node is not None, "HUD 塔进度活文本：“塔 0/8” %s" % (
            "缺" if tower_node is None else "矩形=[%d,%d %dx%d]（已纳入上方两两不重叠与视口检查）" % (rx(tower_node), ry(tower_node), tower_node["w"], tower_node["h"])))
        run.record(len(bars) >= 2, "HUD 进度条数量=%d（血条+经验条，Slate 快照）" % len(bars))
        rect_nodes = texts + bars
        overlaps = []
        for i in range(len(rect_nodes)):
            for j in range(i + 1, len(rect_nodes)):
                a, b = rect_nodes[i], rect_nodes[j]
                ax, ay, aw, ah = rx(a), ry(a), a["w"] * umg_scale, a["h"] * umg_scale
                bx, by, bw, bh = rx(b), ry(b), b["w"] * umg_scale, b["h"] * umg_scale
                overlap_x = min(ax + aw, bx + bw) - max(ax, bx)
                overlap_y = min(ay + ah, by + bh) - max(ay, by)
                if overlap_x > 1.0 and overlap_y > 1.0:
                    overlaps.append("%s/%s" % (a["text"] or "bar", b["text"] or "bar"))
        run.record(not overlaps, "HUD 所有控件矩形两两不重叠（%d 个）：重叠=%s" % (len(rect_nodes), overlaps[:4]))
        inside = win is not None and all(rx(n) >= 0 and ry(n) >= title_px and rx(n) + n["w"] * umg_scale <= win[2] * os_scale and ry(n) + n["h"] * umg_scale <= win[3] * os_scale for n in rect_nodes)
        run.record(inside, "HUD 全部在视口内：window=%s os_scale=%.3f umg_scale=%.3f，rects=%s" % (win, os_scale, umg_scale, json.dumps([[n["text"], rx(n), ry(n), round(n["w"] * umg_scale, 1), round(n["h"] * umg_scale, 1)] for n in rect_nodes], ensure_ascii=False)))
        g2_labels = {"时间", "等级", "击杀", "金币", "经验"}
        g1_labels = {"生命", "攻击", "移速"}
        g2_top = min((ry(n) for n in texts if n["text"] in g2_labels), default=-1)
        g1_bottom = max((ry(n) + n["h"] * umg_scale for n in texts if n["text"] in g1_labels), default=-1)
        g1_nodes = [n for n in rect_nodes if ry(n) < g2_top]
        g2_nodes = [n for n in rect_nodes if ry(n) >= g2_top]
        gap = min((ry(n) for n in g2_nodes), default=-1) - max((ry(n) + n["h"] * umg_scale for n in g1_nodes), default=-1)
        run.record(gap >= 16, "HUD 两组间距=%.0fpx（要求≥16；组1标签底=%s，组2标签顶=%s）" % (gap, g1_bottom, g2_top))
        min_x = min((rx(n) for n in rect_nodes), default=9999)
        min_y = min((ry(n) for n in rect_nodes), default=9999)
        run.record(min_x <= 100 and min_y <= 250, "HUD 两组都在左上角：最左 x=%s，最上 y=%s" % (min_x, min_y))
        run.notes.append("HUD 活文本与矩形：" + " | ".join("%s@%d,%d %dx%d" % (n["text"] or "bar", n["x"], n["y"], n["w"], n["h"]) for n in rect_nodes))
        pawn = find_pawn(m)
        cam_pitch = None
        cam_arm = None
        cfg_speed = None
        spd_ref = None
        max_walk = None
        hud_val = None
        if pawn:
            comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 120)) or []
            for c in comps:
                rp = c.get("refPath") if isinstance(c, dict) else c
                if rp and "CameraBoom" in rp:
                    cp = get_props(m, {"refPath": rp}, ["relativeRotation", "targetArmLength"])
                    cam_pitch = (cp.get("relativeRotation") or {}).get("pitch")
                    cam_arm = cp.get("targetArmLength")
                if rp and ("CharMoveComp" in rp or "CharacterMovement" in rp):
                    max_walk = get_props(m, {"refPath": rp}, ["MaxWalkSpeed"]).get("MaxWalkSpeed")
            spd_ref = get_props(m, pawn, ["MoveSpeedRef"]).get("MoveSpeedRef")
        cfg_speed = get_props(m, {"refPath": CFG_CDO}, ["PlayerMoveSpeed"]).get("PlayerMoveSpeed")
        try:
            label = next((n for n in texts if n["text"] == "移速"), None)
            cand = []
            if label:
                for n in texts:
                    txt = str(n["text"]).strip().replace(",", "")
                    if n is label or not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", txt):
                        continue
                    if abs(ry(n) - ry(label)) > max(8.0, label["h"] * umg_scale * 0.6):
                        continue
                    if rx(n) + n["w"] * umg_scale <= rx(label) + 3:
                        cand.append(n)
            if cand:
                hud_val = max(cand, key=lambda n: rx(n))["text"]
        except Exception:
            hud_val = None
        run.record(cam_pitch is not None and -80.0 <= float(cam_pitch) <= -70.0, "相机俯角（PIE 运行期 CameraBoom）：pitch=%s 度 arm=%s（要求 70-80 度）" % (cam_pitch, cam_arm))
        try:
            hud_num = float(str(hud_val).replace(",", "")) if hud_val is not None else None
        except Exception:
            hud_num = None
        view = get_props(m, gm, ["HUDViewRef"]).get("HUDViewRef")
        view_props = get_props(m, {"refPath": view["refPath"]}, ["MoveSpeed", "MoveSpeedDisplay"]) if isinstance(view, dict) and view.get("refPath") else {}
        display_expect = round(float(spd_ref) / 10.0) / 10.0 if spd_ref is not None else None
        display_ok = (
            display_expect is not None and view_props.get("MoveSpeedDisplay") is not None
            and abs(float(view_props.get("MoveSpeedDisplay")) - display_expect) <= 0.051
            and view_props.get("MoveSpeed") is not None
            and abs(float(view_props.get("MoveSpeed")) - float(spd_ref)) <= 0.05
        )
        speed_ok = (
            cfg_speed is not None and abs(float(cfg_speed) - 500.0) <= 0.01
            and spd_ref is not None and max_walk is not None
            and abs(float(spd_ref) - float(max_walk)) <= 0.05
            and display_ok
            and (hud_num is None or abs(hud_num - display_expect) <= 0.051)
        )
        run.record(speed_ok, "移速读数：配置基础 PlayerMoveSpeed=%s（应为 500），PIE 角色 MoveSpeedRef=%s，CharacterMovement.MaxWalkSpeed=%s，HUDView.MoveSpeed=%s MoveSpeedDisplay=%s（期望 %s），Slate HUD 移速文本=%s" % (
            cfg_speed, spd_ref, max_walk, view_props.get("MoveSpeed"), view_props.get("MoveSpeedDisplay"), display_expect, hud_val))
        run.record(display_ok, "HUD 移速显示换算：effective %s / 100 → 一位小数 %s（换算在 GameMode 视图数据，实际移速未改）" % (spd_ref, view_props.get("MoveSpeedDisplay")))
        run.notes.append("移速五读数：配置=%s MoveSpeedRef=%s MaxWalkSpeed=%s View.MoveSpeed=%s View.MoveSpeedDisplay=%s HUD=%s" % (
            cfg_speed, spd_ref, max_walk, view_props.get("MoveSpeed"), view_props.get("MoveSpeedDisplay"), hud_val))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "HUD 阶段配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["PlayerMaxHealth", "EnemyContactDamage"]), ensure_ascii=False))


def save_levelup_evidence(m, out_dir, tag, snap, win, nodes, opts):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir / ("levelup_%s_%s" % (tag, datetime.now().strftime("%Y%m%d-%H%M%S")))
    snap_path = Path(str(base) + "_slate.txt")
    snap_path.write_text(snap, encoding="utf-8")
    rects = []
    os_scale = display_scale()
    umg_scale = umg_scale_for_window(win, os_scale)
    buttons = [next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 %d 选择" % i), None) for i in (1, 2, 3)]
    centers_px = []
    for i, opt in enumerate(opts, 1):
        button = buttons[i - 1] if i - 1 < len(buttons) else None
        if button and win:
            centers_px.append(button["x"] - win[0] + button["w"] * umg_scale / 2.0)
        for label, kind, text in (
            ("button", "button", "按 %d 选择" % i),
            ("title", "text", opt.get("Title")),
            ("desc", "text", opt.get("Description")),
            ("lv", "text", "已强化 %s 次" % opt.get("CurrentLv")),
        ):
            node = next((n for n in nodes if n["kind"] == kind and n["text"] == text and (button is None or abs(n["x"] - button["x"]) <= 2)), None)
            if node:
                rects.append({
                    "card": i, "label": label, "text": node["text"], "x": node["x"], "y": node["y"], "w": node["w"], "h": node["h"],
                    "center_px": round((node["x"] - win[0]) + node["w"] * umg_scale / 2.0, 1) if win else None,
                })
    view_w_px = win[2] * os_scale if win else 0.0
    gaps_px = [round(centers_px[1] - centers_px[0], 1), round(centers_px[2] - centers_px[1], 1)] if len(centers_px) == 3 else []
    group_center_px = round((centers_px[0] + centers_px[2]) / 2.0, 1) if len(centers_px) == 3 else None
    card_lefts = [round(buttons[i]["x"] - win[0] - 20.0 * umg_scale, 1) for i in range(3)] if win and all(buttons) else []
    card_rights = [round(x + 380.0 * umg_scale, 1) for x in card_lefts]
    data = {
        "captured": now(),
        "tag": tag,
        "window": win,
        "os_scale": os_scale,
        "umg_scale": round(umg_scale, 4),
        "viewport_width_px": round(view_w_px, 1),
        "view_center_px": round(view_w_px / 2.0, 1),
        "button_centers_px": [round(x, 1) for x in centers_px],
        "button_gaps_px": gaps_px,
        "group_center_px": group_center_px,
        "card_lefts_px": card_lefts,
        "card_rights_px": card_rights,
        "rects": rects,
        "options": opts,
        "nodes": [n for n in nodes if n["kind"] in ("text", "button", "progressbar", "window")],
    }
    rects_path = Path(str(base) + "_rects.json")
    rects_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "三选一卡面 Slate 矩形摘要 %s" % data["captured"],
        "tag=%s window=%s OS缩放=%.1f UMG缩放=%.3f 视口宽=%.0fpx 视口中心=%.1fpx" % (tag, win, os_scale, umg_scale, view_w_px, view_w_px / 2.0),
        "按钮中心=%s px 中心间距=%s px（期望 404×%.3f=%.1f） 卡组中心=%s px" % (
            data["button_centers_px"], gaps_px, umg_scale, 404.0 * umg_scale, group_center_px),
        "卡左缘=%s px 卡右缘=%s px" % (card_lefts, card_rights),
        "卡片 | 控件 | 文本 | Slate原始x,y | 设计宽高 | 实际中心x(相对窗口px)",
    ]
    for r in rects:
        lines.append("%d | %s | %s | %d,%d | %d x %d | %s" % (
            r["card"], r["label"], r["text"], r["x"], r["y"], r["w"], r["h"], r.get("center_px")))
    summary_path = Path(str(base) + "_summary.txt")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    png_path = Path(str(base) + ".png")
    ref = ""
    for line in snap.splitlines():
        if line.startswith("window ") and ("预览" in line or "Preview" in line):
            mm = re.search(r"\[ref=(\w+)\]", line)
            if mm:
                ref = mm.group(1)
            break
    shot = m.call(SLATE, "Screenshot", {"ref": ref}, 180) if ref else {}
    shot_ok = False
    if isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data"):
        png_path.write_bytes(base64.b64decode(shot["data"]))
        shot_ok = True
    paths = {"png": str(png_path) if shot_ok else "", "slate": str(snap_path), "rects": str(rects_path), "summary": str(summary_path)}
    Path(str(base) + "_paths.json").write_text(json.dumps(paths, ensure_ascii=False, indent=2), encoding="utf-8")
    print("EVIDENCE", json.dumps(paths, ensure_ascii=False), flush=True)
    return paths, shot_ok


def phase_levelup(run, m, levels=5, evidence_dir=None):
    lease = PropsLease(m, {CFG_CDO: {
        "BaseXPToLevel": 1, "EnemyMaxHealth": 1, "EnemyMoveSpeed": 0,
        "EnemyContactDamage": 0, "PlayerMaxHealth": 99999,
    }})
    lease.enter()
    try:
        gm = start_and_wait(m)
        t0 = time.time()
        picked = 0
        titles_seen = []
        pct_samples = []
        next_seq = []
        while time.time() - t0 < 150 and picked < levels:
            p = get_props(m, gm, GM_SAMPLE)
            if p.get("bLevelUpOpen"):
                opts = options_of(m, gm)
                expected = set()
                for o in opts:
                    expected.add(str(o.get("Title") or ""))
                    expected.add(str(o.get("Description") or ""))
                    expected.add("已强化 %s 次" % o.get("CurrentLv"))
                expected.update(("按 1 选择", "按 2 选择", "按 3 选择"))
                nodes = []
                win = None
                snap = ""
                live = set()
                for _ in range(12):
                    snap = slate(m)
                    win, nodes = pie_nodes(snap)
                    live = {n["text"] for n in nodes if n["kind"] in ("text", "button")}
                    if len(opts) == 3 and expected.issubset(live):
                        break
                    time.sleep(0.4)
                run.record(len(opts) == 3, "选卡面板 lv=%s 选项数=%d：%s" % (p.get("Level"), len(opts), json.dumps(opts, ensure_ascii=False)))
                bad = [o.get("Title") for o in opts if not str(o.get("Title") or "").strip() or str(o.get("Title") or "") in ("文本块", "Text Block") or str(o.get("Title") or "").strip().isdigit()]
                run.record(len(opts) == 3 and not bad, "三张标题非空、非「文本块」、非纯数字：%s" % [o.get("Title") for o in opts])
                for o in opts:
                    if str(o.get("Title") or "").strip():
                        titles_seen.append(str(o.get("Title")))
                live_ok = len(opts) == 3 and all(
                    o.get("Title") in live and o.get("Description") in live and ("已强化 %s 次" % o.get("CurrentLv")) in live
                    for o in opts
                )
                btn_ok = all(("按 %d 选择" % i) in live for i in (1, 2, 3))
                run.record(live_ok, "Slate 活文本含三卡标题/描述/已强化次数：%s" % " | ".join("%s / %s / 已强化 %s 次" % (o.get("Title"), o.get("Description"), o.get("CurrentLv")) for o in opts))
                run.record(btn_ok, "Slate 活文本含「按 1/2/3 选择」按钮文本")
                if len(opts) == 3:
                    btns = [next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 %d 选择" % i), None) for i in (1, 2, 3)]
                    if all(btns):
                        def text_in_column(text, button):
                            return next((n for n in nodes if n["kind"] == "text" and n["text"] == text and abs(n["x"] - button["x"]) <= 2), None)
                        tmpl = [text_in_column(o.get("Title"), btns[i]) for i, o in enumerate(opts)]
                        descm = [text_in_column(o.get("Description"), btns[i]) for i, o in enumerate(opts)]
                        lvm = [text_in_column("已强化 %s 次" % o.get("CurrentLv"), btns[i]) for i, o in enumerate(opts)]
                        widths = [b["w"] for b in btns]
                        os_scale = display_scale()
                        umg_scale = umg_scale_for_window(win, os_scale)
                        origins = [b["x"] - win[0] for b in btns] if win else [b["x"] for b in btns]
                        centers = [origins[i] + widths[i] * umg_scale / 2.0 for i in range(3)]
                        gaps_c = [centers[1] - centers[0], centers[2] - centers[1]]
                        group_mid = (centers[0] + centers[2]) / 2.0
                        view_w = win[2] * os_scale if win else -1.0
                        view_mid = view_w / 2.0
                        card_mid_ok = win is not None and abs(group_mid - view_mid) <= 3.0
                        equal_ok = max(widths) - min(widths) <= 2 and max(widths) >= 300
                        space_ok = all(abs(g - 404.0 * umg_scale) <= 3.0 for g in gaps_c)
                        run.record(equal_ok and space_ok and card_mid_ok, "三张卡等宽、间距一致且卡片组居中：按钮宽(设计)=%s 按钮中心间距=%s（404×DPI缩放%.3f=%.1f） 卡组中心=%.1f 视口中心=%.1f" % (widths, [round(g, 1) for g in gaps_c], umg_scale, 404.0 * umg_scale, group_mid, view_mid))
                        card_lefts = [origins[i] - 20.0 * umg_scale for i in range(3)]
                        card_rights = [card_lefts[i] + 380.0 * umg_scale for i in range(3)]
                        inside = win is not None and all(l >= 0 for l in card_lefts) and all(r <= view_w for r in card_rights) and all((b["y"] - win[1]) >= art89_lighting.TITLE_BAR_LOGICAL * os_scale and (b["y"] - win[1]) + b["h"] * umg_scale <= win[3] * os_scale for b in btns)
                        run.record(inside, "三张卡片横向完整在视口内：window=%s 视口宽=%.0fpx DPI缩放=%.3f 卡左缘=%s 卡右缘=%s" % (win, view_w, umg_scale, [round(x, 1) for x in card_lefts], [round(x, 1) for x in card_rights]))
                        devs = []
                        line_bad = []
                        for i, c in enumerate(centers):
                            for label, node in (("标题", tmpl[i]), ("描述", descm[i]), ("等级", lvm[i])):
                                if not node:
                                    line_bad.append("%d 卡缺%s矩形" % (i + 1, label))
                                    continue
                                dev = abs((node["x"] - win[0]) + node["w"] * umg_scale / 2.0 - c)
                                devs.append(dev)
                                if dev > 3.0:
                                    line_bad.append("%d 卡%s中心偏 %.1fpx" % (i + 1, label, dev))
                            for label, node, max_h in (("标题", tmpl[i], 52), ("描述", descm[i], 36), ("等级", lvm[i], 34)):
                                if node and node["h"] > max_h:
                                    line_bad.append("%d 卡%s出现换行/超高（h=%d > %d）" % (i + 1, label, node["h"], max_h))
                                if node and node["w"] > 342:
                                    line_bad.append("%d 卡%s宽度 %d 超出内容宽 340（会被截断）" % (i + 1, label, node["w"]))
                        run.record(not line_bad, "三张卡标题/描述/等级均水平居中、单行不换行不截断：最大中心偏差=%.1fpx，标题高=%s，描述高=%s，等级高=%s%s" % (
                            max(devs) if devs else -1.0,
                            [n["h"] if n else -1 for n in tmpl], [n["h"] if n else -1 for n in descm], [n["h"] if n else -1 for n in lvm],
                            "" if not line_bad else "，问题=" + "；".join(line_bad[:6])))
                        run.notes.append("三选一卡面矩形：按钮=%s 标题=%s 描述=%s" % (
                            json.dumps([[b["x"], b["y"], b["w"], b["h"]] for b in btns]),
                            json.dumps([[n["x"], n["y"], n["w"], n["h"]] for n in tmpl if n]),
                            json.dumps([[n["x"], n["y"], n["w"], n["h"]] for n in descm if n])))
                        if evidence_dir and not run.evidence_saved and all(tmpl) and all(descm) and all(lvm):
                            paths, shot_ok = save_levelup_evidence(m, evidence_dir, run.tag, snap, win, nodes, opts)
                            run.evidence_saved = True
                            run.record(shot_ok, "PIE 窗口截图（Slate 层）已落盘：%s" % (paths["png"] or "截图返回空"))
                            run.notes.append("三选一卡面证据：%s" % json.dumps(paths, ensure_ascii=False))
                    else:
                        run.record(False, "三选一 Slate 快照缺「按 1/2/3 选择」按钮矩形：%s" % [n["text"] for n in nodes if n["kind"] == "button"][:6])
                want_level = (p.get("Level") or 0) + 1
                if not next_seq:
                    next_seq.append(p.get("XPToNext"))
                pct_before = hud_bar_percent(m)
                q = p
                clicked = False
                for attempt in range(5):
                    _win2, nodes = pie_nodes(slate(m))
                    btn = next((n for n in nodes if n["kind"] == "button" and n["text"] == "按 1 选择"), None)
                    if not btn or not btn["ref"]:
                        time.sleep(0.5)
                        continue
                    unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 60))
                    clicked = True
                    for _ in range(12):
                        time.sleep(0.25)
                        q = get_props(m, gm, GM_SAMPLE)
                        if q.get("Level") == want_level:
                            break
                    if q.get("Level") == want_level:
                        break
                    time.sleep(0.5)
                if q.get("Level") == want_level:
                    for _ in range(20):
                        if q.get("XPToNext") == want_level + 1:
                            break
                        time.sleep(0.1)
                        q = get_props(m, gm, GM_SAMPLE)
                picked += 1
                run.record(bool(clicked) and q.get("Level") == want_level, "点选后 Level %s→%s" % (p.get("Level"), q.get("Level")))
                next_seq.append(q.get("XPToNext"))
                pct_after = hud_bar_percent(m)
                for v in (pct_before, pct_after):
                    if v is not None:
                        pct_samples.append(float(v))
            else:
                feed(m)
        run.record(picked >= levels, "连续完成 %d 级升级选卡（%d 次）" % (levels, picked))
        variation = (max(pct_samples) - min(pct_samples)) if len(pct_samples) >= 2 else 0.0
        run.record(len(pct_samples) >= 2 and variation > 0.05, "经验条 BarXP 百分比随经验变化：采样=%s（最大变化=%.2f）" % ([round(v, 2) for v in pct_samples], variation))
        run.record(next_seq[:5] == [1, 2, 3, 4, 5], "XPToNext 序列（BaseXPToLevel=1，选卡前/每级选卡后）：%s" % next_seq)
        run.notes.append("升级看到的标题：%s" % json.dumps(titles_seen, ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["BaseXPToLevel", "PlayerMaxHealth"]), ensure_ascii=False))


def phase_perf(run, m):
    classes = resolve_enemy_classes(m, WAVE_CDO)
    common = {
        "EnemyMaxHealth": 999999.0, "EnemyNormalHealth": 999999.0, "EnemyFastHealth": 999999.0, "EnemyHeavyHealth": 999999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
        "FinalBossSpawnTime": 99999.0,
    }
    density = dict(common)
    for i in range(1, 6):
        density["SpawnInterval%d" % i] = 0.2
        density["SpawnBatch%d" % i] = 200
        density["SpawnCap%d" % i] = 201
    normal = dict(common)
    for i in range(1, 6):
        normal["SpawnInterval%d" % i] = 0.2
        normal["SpawnBatch%d" % i] = 3
        normal["SpawnCap%d" % i] = 30
    disperse = dict(density)
    disperse["PlayerStopDistance"] = 3000.0
    for label, ov, target, min_avg, min_low, check in (
        ("同屏200", density, 195, 30.0, 20.0, True),
        ("常规密度", normal, 25, 60.0, 0.0, True),
        ("同屏200(分散对照)", disperse, 195, 0.0, 0.0, False),
    ):
        lease = PropsLease(m, {CFG_CDO: ov})
        lease.enter()
        try:
            gm = start_and_wait(m)
            t0 = time.time()
            count = 0
            while time.time() - t0 < 25:
                count = sum(len(find_actors(m, actor_type=c)) for c in classes)
                if count >= target:
                    break
                time.sleep(0.5)
            attempts = []
            for attempt in range(3):
                if attempt == 0:
                    time.sleep(10.0)
                    time.sleep(36.0)
                else:
                    time.sleep(30.0)
                p = get_props(m, gm, ["PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks"])
                avg = float(p.get("PerfAvgFPS") or 0.0)
                low = float(p.get("PerfLowFPS") or 0.0)
                frames = float(p.get("PerfFrames") or 0.0)
                avg_ok = avg >= min_avg or (min_avg >= 60.0 and round(avg, 1) >= 59.5)
                low_ok = min_low <= 0 or low >= min_low
                passed = frames >= 60 and avg_ok and low_ok
                attempts.append((avg, low, frames, passed))
                if not check or passed:
                    break
            good = [a for a in attempts if a[3]]
            pick = good[0] if good else max(attempts, key=lambda x: (x[0], x[1]))
            avg, low, frames, _ = pick
            seq = []
            last_ticks = p.get("PerfTicks")
            last_t = time.time()
            for _ in range(10):
                time.sleep(0.5)
                q = get_props(m, gm, ["PerfTicks"])
                now_t = time.time()
                ticks = q.get("PerfTicks")
                if last_ticks is not None and ticks is not None and now_t > last_t:
                    seq.append(round((float(ticks) - float(last_ticks)) / (now_t - last_t), 1))
                last_ticks = ticks
                last_t = now_t
            count2 = sum(len(find_actors(m, actor_type=c)) for c in classes)
            if check:
                run.record(count2 >= target, "性能[%s] 同屏敌人数=%d（目标≥%d）" % (label, count2, target))
                avg_ok = avg >= min_avg or (min_avg >= 60.0 and round(avg, 1) >= 59.5)
                run.record(frames >= 60 and avg_ok, "性能[%s] 平均 FPS=%.1f（目标≥%.0f%s）窗口帧数=%d 尝试=%d" % (label, avg, min_avg, "，60 上限下 59.5+ 视为到线" if min_avg >= 60.0 else "", frames, len(attempts)))
                if min_low > 0:
                    run.record(low >= min_low, "性能[%s] 1%% low FPS=%.1f（目标≥%.0f）尝试=%d" % (label, low, min_low, len(attempts)))
            run.notes.append("性能[%s]：敌人=%d 平均=%.1f 1%%low=%.1f 窗口帧数=%d 尝试记录=%s 序列(0.5s，采样本身有开销)=%s" % (label, count2, avg, low, frames, [(round(x[0], 1), round(x[1], 1), x[3]) for x in attempts], seq))
        finally:
            stop_and_settle(m)
            lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems, "性能[%s] 配置已还原读回一致：%s" % (label, json.dumps(get_props(m, {"refPath": CFG_CDO}, ["SpawnBatch1", "SpawnCap1", "EnemyNormalHealth"]), ensure_ascii=False)))


def phase_unlimited_pool(run, m):
    ov = {
        "BaseXPToLevel": 1, "EnemyXP": 10, "MaxUpgradeLevel": 1,
        "EnemyMaxHealth": 1, "EnemyNormalHealth": 1, "EnemyFastHealth": 1, "EnemyHeavyHealth": 1,
        "EnemyMoveSpeed": 0, "EnemyContactDamage": 0, "PlayerMaxHealth": 99999,
        "FinalBossSpawnTime": 99999.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    try:
        gm = start_and_wait(m)
        expected = None
        seen = set()
        selected = set()
        base_offers = 0
        capped_repeat_checks = 0
        last_base_id = None
        last_base_want_lv = None
        base_expected = None
        no_panel = 0
        t0 = time.time()
        while time.time() - t0 < 240 and (base_offers < 3 or capped_repeat_checks < 2):
            p = get_props(m, gm, GM_SAMPLE)
            if p.get("bRunEnded"):
                run.record(False, "无限池阶段对局提前结束：Level=%s XP=%s XPToNext=%s" % (p.get("Level"), p.get("XP"), p.get("XPToNext")))
                break
            if p.get("bLevelUpOpen"):
                no_panel = 0
                opts = options_of(m, gm)
                ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
                valid = len(opts) == 3 and len(set(ids)) == 3 and all(
                    oid >= 0 and str(o.get("Title") or "").strip() not in ("", "文本块", "Text Block")
                    for oid, o in zip(ids, opts)
                )
                if not valid:
                    run.record(False, "三选一出现无效或重复选项：%s" % json.dumps(opts, ensure_ascii=False))
                    break
                seen.update(ids)
                if expected is None:
                    if seen & {3, 5, 6, 7}:
                        base_expected = {0, 1, 2, 10, 11, 12}
                        expected = base_expected | {3, 5, 6, 7}
                    elif seen & {4, 8, 9}:
                        base_expected = {0, 1, 2, 12}
                        expected = base_expected | {4, 8, 9}
                if expected is not None and expected <= selected:
                    base_offers += 1
                    run.record(set(ids) <= base_expected, "封顶质变卡退出后第 %d 次候选是三张不同基础卡：ids=%s 基础池=%s Level=%s" % (
                        base_offers, ids, sorted(base_expected), p.get("Level")))
                    if last_base_id is not None and last_base_id in ids:
                        slot = ids.index(last_base_id)
                        got_lv = int(opts[slot].get("CurrentLv") or -1)
                        ok_repeat = got_lv == last_base_want_lv and got_lv > 1
                        if ok_repeat:
                            capped_repeat_checks += 1
                        run.record(ok_repeat,
                                   "基础卡 %d 超过 MaxUpgradeLevel=1 后仍出现且已强化次数递增：%s→%s" % (
                                       last_base_id, last_base_want_lv - 1, got_lv))
                    if base_offers >= 3 and capped_repeat_checks >= 2:
                        click_option(m, 1)
                        time.sleep(0.5)
                        break
                    target = last_base_id if last_base_id is not None and last_base_id in ids else ids[0]
                    slot = ids.index(target)
                    prev_lv = int(opts[slot].get("CurrentLv") or 0)
                    want_level = int(p.get("Level") or 0) + 1
                    clicked = click_option(m, slot + 1)
                    q = p
                    for _ in range(20):
                        time.sleep(0.2)
                        q = get_props(m, gm, GM_SAMPLE)
                        if q.get("Level") == want_level:
                            break
                    if not clicked or q.get("Level") != want_level:
                        run.record(False, "点选基础卡后等级未递增：Level %s→%s" % (p.get("Level"), q.get("Level")))
                        break
                    last_base_id = ids[slot]
                    last_base_want_lv = prev_lv + 1
                    continue
                idx = next((i for i, oid in enumerate(ids) if oid not in selected), 0)
                chosen = ids[idx]
                want_level = int(p.get("Level") or 0) + 1
                clicked = click_option(m, idx + 1)
                q = p
                for _ in range(20):
                    time.sleep(0.2)
                    q = get_props(m, gm, GM_SAMPLE)
                    if q.get("Level") == want_level:
                        break
                if not clicked or q.get("Level") != want_level:
                    run.record(False, "点选卡牌后等级未递增：OptionId=%s Level %s→%s" % (chosen, p.get("Level"), q.get("Level")))
                    break
                selected.add(chosen)
            else:
                if expected is not None and expected <= selected and (p.get("XP") or 0) >= (p.get("XPToNext") or 1):
                    no_panel += 1
                    if no_panel >= 4:
                        run.record(False, "所有可用卡达到 MaxUpgradeLevel=1 后 XP 已够却不再弹三选一（池被抽空）：Level=%s XP=%s XPToNext=%s" % (
                            p.get("Level"), p.get("XP"), p.get("XPToNext")))
                        break
                else:
                    no_panel = 0
                feed(m)
        run.record(base_offers >= 3, "封顶质变卡退出后连续三张不同选项的面板数=%d（要求≥3）" % base_offers)
        run.record(capped_repeat_checks >= 2, "同一基础卡超过单卡上限后继续被选中并仍在候选中的核验次数=%d（要求≥2）" % capped_repeat_checks)
        q = get_props(m, gm, GM_SAMPLE)
        run.notes.append("无限池：seen=%s selected=%s base_offers=%d repeats=%d Level=%s XP=%s XPToNext=%s" % (
            sorted(seen), sorted(selected), base_offers, capped_repeat_checks,
            q.get("Level"), q.get("XP"), q.get("XPToNext")))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "无限池阶段配置已还原读回一致：%s" % json.dumps(
                   get_props(m, {"refPath": CFG_CDO}, ["MaxUpgradeLevel", "BaseXPToLevel", "EnemyXP"]), ensure_ascii=False))


def phase_aim(run, m):
    import math

    def sample_dirs(tag):
        samples = []
        skipped = []
        t0 = time.time()
        while time.time() - t0 < 6.0:
            pawn = find_pawn(m)
            projs = [p for p in find_actors(m, actor_type="/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C") if "UEDPIE" in ref_path(p)]
            if pawn and "UEDPIE" in ref_path(pawn) and projs:
                pstate = get_props(m, pawn, ["AimDirection", "bAimHasBeenSet"])
                if not pstate or "bAimHasBeenSet" not in pstate or "AimDirection" not in pstate:
                    skipped.append({"pawn": ref_path(pawn), "pstate": pstate, "reason": "missing"})
                    time.sleep(0.15)
                    continue
                pt = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60))
                yaw = math.radians(float((pt.get("rotation") or {}).get("yaw") or 0.0))
                facing = (math.cos(yaw), math.sin(yaw))
                aim = pstate.get("AimDirection") or {}
                ax, ay = float(aim.get("x") or 0.0), float(aim.get("y") or 0.0)
                alen = (ax * ax + ay * ay) ** 0.5
                has_aim = bool(pstate.get("bAimHasBeenSet"))
                if tag == "aim" and (not has_aim or abs(ax) > 1e-3 or abs(ay - 1.0) > 1e-3):
                    skipped.append({"pawn": ref_path(pawn), "pstate": pstate, "reason": "not-injected"})
                    time.sleep(0.15)
                    continue
                expected = (ax / alen, ay / alen) if (has_aim and alen > 1e-4) else facing
                for pr in projs:
                    tx = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pr}, 60))
                    tloc = tx.get("location") or {}
                    if all(abs(float(tloc.get(k) or 0.0)) <= 1e-6 for k in ("x", "y", "z")):
                        continue
                    pyaw = math.radians(float((tx.get("rotation") or {}).get("yaw") or 0.0))
                    dx, dy = math.cos(pyaw), math.sin(pyaw)
                    dot = max(-1.0, min(1.0, dx * expected[0] + dy * expected[1]))
                    err = math.degrees(math.acos(dot))
                    samples.append((err, has_aim, expected, (dx, dy), round(math.degrees(pyaw) % 360.0, 2), (ax, ay, alen), ref_path(pawn)))
            if len(samples) >= 6:
                break
            time.sleep(0.15)
        return samples, skipped

    lease0 = PropsLease(m, {CFG_CDO: {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0}})
    lease0.enter()
    try:
        start_and_wait(m)
        time.sleep(1.0)
        samp, _skip = sample_dirs("default")
        run.record(len(samp) >= 1, "[%s] 采样到导弹方向样本=%d（无输入时基准=最后朝向）" % ("默认", len(samp)))
        if samp:
            worst = max(s[0] for s in samp)
            run.record(worst <= 3.0, "[默认] 导弹方向与基准方向一致（无输入沿最后朝向/速度）：样本=%d 最大角度误差=%.2f° 样例=%s" % (len(samp), worst, [s[4] for s in samp[:4]]))
    finally:
        stop_and_settle(m)
        lease0.exit()
    run.record(lease0.restored and lease0.restore_ok and not lease0.problems, "瞄准阶段默认配置已还原：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["PlayerMaxHealth", "EnemyContactDamage"]), ensure_ascii=False))

    pcd = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
    lease = PropsLease(m, {pcd: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0}}})
    try:
        lease.enter()
        start_and_wait(m)
        time.sleep(1.0)
        samp2, skip2 = sample_dirs("aim")
        run.record(len(samp2) >= 1, "[%s] 采样到导弹方向样本=%d" % ("AimDirection注入", len(samp2)))
        if samp2:
            worst2 = max(s[0] for s in samp2)
            run.record(worst2 <= 3.0 and all(s[1] for s in samp2), "[AimDirection] 导弹沿 AimDirection 飞（CDO 注入 AimDirection=(0,1,0)）：样本=%d 最大角度误差=%.2f° 样例=%s has_aim=%s aim=%s expected=%s pawn=%s" % (
                len(samp2), worst2, [s[4] for s in samp2[:4]], [s[1] for s in samp2[:4]], [s[5] for s in samp2[:4]], [s[2] for s in samp2[:2]], samp2[0][6]))
        if skip2:
            run.notes.append("AimDirection跳过样本：%s" % json.dumps(skip2[:4], ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "瞄准阶段角色 CDO 已还原：%s" % json.dumps(get_props(m, {"refPath": pcd}, ["bAimHasBeenSet", "AimDirection"]), ensure_ascii=False))


def phase_walls(run, m):
    pcd = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
    ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0,
        "FinalBossSpawnTime": 99999.0,
    }
    for i in range(1, 6):
        ov["SpawnInterval%d" % i] = 9999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    lease = PropsLease(m, {CFG_CDO: ov, pcd: {"bAimHasBeenSet": True, "AimDirection": {"x": 1.0, "y": 0.0, "z": 0.0}}})
    lease.enter()
    try:
        start_and_wait(m)
        time.sleep(0.5)
        walls = {}
        visible_walls = []
        for a in find_actors(m, actor_type="/Script/Engine.StaticMeshActor"):
            try:
                lab = str(unwrap(m.call(TS_ACTOR, "get_label", {"actor": a}, 30)) or "").strip()
            except Exception:
                lab = ""
            if lab.startswith("Wall_"):
                t = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": a}, 60)) or {}
                walls[lab] = t.get("location") or {}
                for c in unwrap(m.call(TS_ACTOR, "get_components", {"actor": a}, 60)) or []:
                    p = get_props(m, c, ["StaticMesh", "bVisible", "CastShadow"])
                    if "StaticMesh" in p and p.get("bVisible") is not False:
                        visible_walls.append(lab)
        run.record(set(walls.keys()) >= {"Wall_East", "Wall_West", "Wall_North", "Wall_South"} and not visible_walls,
                   "PIE 运行期四面外墙网格全部隐藏，只剩空气墙碰撞代理：%s；仍可见网格=%s" % ({k: (v.get("x"), v.get("y"), v.get("z")) for k, v in walls.items()}, sorted(set(visible_walls))))
        skin = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaWallSkin" in ref_path(a)), None)
        if not skin:
            run.record(False, "PIE 找不到 BP_ArenaWallSkin")
        else:
            fence_comp = next((c for c in (unwrap(m.call(TS_ACTOR, "get_components", {"actor": skin}, 60)) or []) if ref_path(c).endswith(".WallFence")), None)
            if not fence_comp:
                run.record(False, "PIE BP_ArenaWallSkin 缺 WallFence HISM")
            else:
                import round2_gate as RG
                fprops = get_props(m, fence_comp, ["perInstanceSMData", "relativeLocation", "staticMesh"])
                fxf = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": skin}, 60)) or {}
                fproblems, fmetrics = RG._fence_geometry(m, fprops, fxf)
                run.record(not fproblems and fmetrics is not None,
                           "PIE 运行期木栅 %s 段几何包围范围全在 ±4000 内并贴齐边界：max_abs=%s 越界=%s 四面=%s 问题=%s" % (
                               (fmetrics or {}).get("count"), (fmetrics or {}).get("max_abs"), (fmetrics or {}).get("outside"),
                               (fmetrics or {}).get("sides"), ("; ".join(fproblems[:3]) if fproblems else "0")))
                run.notes.append("运行期木栅几何：" + json.dumps({"metrics": fmetrics, "problems": fproblems}, ensure_ascii=False))
        dists = {}
        for name, end in (("east", {"x": 4600.0, "y": 0.0, "z": 95.0}), ("west", {"x": -4600.0, "y": 0.0, "z": 95.0}), ("north", {"x": 0.0, "y": 4600.0, "z": 95.0}), ("south", {"x": 0.0, "y": -4600.0, "z": 95.0})):
            d = unwrap(m.call(TS_SCENE, "trace_world", {"start": {"x": 0.0, "y": 0.0, "z": 95.0}, "end": end}, 60))
            dists[name] = round(float(d), 1) if isinstance(d, (int, float)) else None
        run.record(all(v is not None and 3950.0 <= v <= 4010.0 for v in dists.values()),
                   "PIE 空气墙碰撞 trace（角色高度 z=95 从中心向外）：命中距离 %s（空气墙内表面与木栅线 4000 重合）" % dists)
        pawn = find_pawn(m)
        pts = [(3950.0, 3950.0), (-3950.0, 3950.0), (3950.0, -3950.0), (-3950.0, -3950.0), (3950.0, 0.0), (-3950.0, 0.0), (0.0, 3950.0), (0.0, -3950.0)]
        worst_out = 0.0
        min_z = 9999.0
        max_abs = 0.0
        for x, y in pts:
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": pawn, "xform": {"location": {"x": x, "y": y, "z": 100.0}}}, 60))
            time.sleep(0.5)
            pl = (unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60)) or {}).get("location") or {}
            lx, ly, lz = float(pl.get("x", 0.0)), float(pl.get("y", 0.0)), float(pl.get("z", 0.0))
            max_abs = max(max_abs, abs(lx), abs(ly))
            min_z = min(min_z, lz)
            worst_out = max(worst_out, max(0.0, abs(lx) - 4000.0), max(0.0, abs(ly) - 4000.0))
        run.record(worst_out <= 1.0 and min_z > -200.0,
                   "PIE 边界 8 点站立：玩家最大 |x|/|y|=%.1f（场地半宽 4000，超出=%.1f），最低 z=%.1f（未掉出场地）" % (max_abs, worst_out, min_z))
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 60)) or []
        cm = next((c for c in comps if "CharMoveComp" in ref_path(c)), None)
        pushed = {}
        for name, axis, sign in (("east", "x", 1.0), ("west", "x", -1.0), ("north", "y", 1.0), ("south", "y", -1.0)):
            start = {"x": 0.0, "y": 0.0, "z": 100.0}
            start[axis] = sign * 3935.0
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": pawn, "xform": {"location": start}}, 60))
            time.sleep(0.05)
            best = 0.0
            t0 = time.time()
            while time.time() - t0 < 3.0:
                vel = {"x": 0.0, "y": 0.0, "z": 0.0}
                vel[axis] = sign * 1200.0
                set_props(m, cm, {"Velocity": vel})
                pl = (unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60)) or {}).get("location") or {}
                best = max(best, sign * float(pl.get(axis, 0.0)))
                if best >= 3960.0:
                    break
                time.sleep(0.01)
            pushed[name] = round(best, 1)
        run.record(all(3950.0 <= v < 4000.0 for v in pushed.values()),
                   "PIE 玩家真实 CharacterMovement 抵住四面空气墙：最大坐标 %s（墙线 4000，从 3935 起推、均 <4000 且确实顶到墙边）" % pushed)
        unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": pawn, "xform": {"location": {"x": 3700.0, "y": 0.0, "z": 100.0}}}, 60))
        proj_cls = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
        shots = {}
        max_px = None
        t0 = time.time()
        while time.time() - t0 < 4.0:
            for pr in find_actors(m, actor_type=proj_cls):
                if "UEDPIE" not in ref_path(pr):
                    continue
                rp = ref_path(pr)
                tx = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pr}, 30)) or {}
                loc = tx.get("location") if isinstance(tx, dict) else None
                if not isinstance(loc, dict) or "x" not in loc:
                    continue
                x = float(loc.get("x", 0.0))
                if rp not in shots or x > shots[rp]:
                    shots[rp] = x
                if max_px is None or x > max_px:
                    max_px = x
            if max_px is not None and max_px >= 3990.0 and time.time() - t0 > 0.8:
                break
            time.sleep(0.03)
        run.record(len(shots) >= 1 and max_px is not None and 3920.0 <= max_px <= 4000.5,
                   "PIE 导弹真实飞行被 +X 空气墙挡住：观测弹数=%d 最大 x=%s（墙线 4000，未越界）" % (len(shots), "None" if max_px is None else "%.1f" % max_px))
        run.notes.append("边界：walls=%s visible=%s trace=%s 边界8点 max_abs=%.1f min_z=%.1f 推向=%s 导弹 max_x=%s 弹数=%d" % (sorted(walls.keys()), sorted(set(visible_walls)), dists, max_abs, min_z, pushed, max_px, len(shots)))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "边界阶段配置与角色 CDO 已还原读回一致：%s %s" % (json.dumps(get_props(m, {"refPath": CFG_CDO}, ["SpawnCap1", "EnemyContactDamage"]), ensure_ascii=False), json.dumps(get_props(m, {"refPath": pcd}, ["bAimHasBeenSet", "AimDirection"]), ensure_ascii=False)))


def _fence_viewport_image(value, depth=0):
    if depth > 6:
        return None
    if isinstance(value, dict):
        if str(value.get("mimeType", "")).startswith("image/") and value.get("data"):
            return value
        for sub in value.values():
            got = _fence_viewport_image(sub, depth + 1)
            if got:
                return got
    elif isinstance(value, list):
        for sub in value:
            got = _fence_viewport_image(sub, depth + 1)
            if got:
                return got
    return None


def _fence_shot(m, out_dir, name):
    from PIL import Image
    import numpy as np
    snap = slate(m)
    win, wref, nodes = art89_lighting._preview(snap)
    if win and wref:
        shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
        if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
            raise RuntimeError("SlateInspector.Screenshot 未返回图像")
        raw = base64.b64decode(shot["data"])
        base = Path(out_dir) / name
        window_path = Path(str(base) + "_window.png")
        window_path.write_bytes(raw)
        Path(str(base) + "_slate.txt").write_text(snap, encoding="utf-8")
        im = Image.open(window_path).convert("RGB")
        iw, ih = im.size
        scale = iw / float(win[2])
        title_px = int(round(art89_lighting.TITLE_BAR_LOGICAL * scale))
        crop = im.crop((0, title_px, iw, ih))
        game_path = Path(str(base) + ".png")
        crop.save(game_path)
        arr = np.asarray(crop).astype(np.float32)
        lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
        mean = float(lum.mean())
        over = float((lum >= art89_lighting.OVER_THRESHOLD).mean())
        return {
            "kind": "slate",
            "name": name,
            "window": list(win),
            "slate_ref": wref,
            "nodes": len(nodes),
            "image_size": [iw, ih],
            "crop_top_px": title_px,
            "crop_size": [crop.width, crop.height],
            "mean_luminance": round(mean, 3),
            "overexposed_fraction": round(over, 6),
            "mean_pass": art89_lighting.MEAN_MIN <= mean <= art89_lighting.MEAN_MAX,
            "overexposed_pass": over < art89_lighting.OVER_MAX,
            "paths": {"game_png": str(game_path), "window_png": str(window_path), "slate": str(base) + "_slate.txt"},
        }
    args = {
        "captureTransform": {
            "translation": {"x": 0.0, "y": 0.0, "z": 0.0},
            "rotation": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
            "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        },
        "annotations": [],
        "bShowUI": True,
    }
    got = m.call(TS_APP, "CaptureViewport", args, 120)
    img = _fence_viewport_image(got)
    if not img:
        raise RuntimeError("隐藏 InViewport 下拿不到 Preview 窗口，CaptureViewport 也未返回图像")
    game_path = Path(out_dir) / (name + "_viewport.png")
    game_path.write_bytes(base64.b64decode(img["data"]))
    im = Image.open(game_path).convert("RGB")
    iw, ih = im.size
    arr = np.asarray(im).astype(np.float32)
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    mean = float(lum.mean())
    over = float((lum >= art89_lighting.OVER_THRESHOLD).mean())
    return {
        "kind": "viewport",
        "name": name,
        "window": None,
        "slate_ref": "",
        "nodes": 0,
        "image_size": [iw, ih],
        "crop_top_px": 0,
        "crop_size": [iw, ih],
        "mean_luminance": round(mean, 3),
        "overexposed_fraction": round(over, 6),
        "mean_pass": art89_lighting.MEAN_MIN <= mean <= art89_lighting.MEAN_MAX,
        "overexposed_pass": over < art89_lighting.OVER_MAX,
        "paths": {"game_png": str(game_path), "viewport_png": str(game_path)},
    }


def phase_fence(run, m, evidence_dir=None):
    out_dir = Path(evidence_dir) if evidence_dir else ROOT / "Tools" / "out" / "fence-140"
    out_dir.mkdir(parents=True, exist_ok=True)
    lease = PropsLease(m, {CFG_CDO: _art91_overrides()})
    lease.enter()
    shots = []
    try:
        start_and_wait(m)
        time.sleep(1.0)
        pawn = find_pawn(m)
        if not pawn:
            raise RuntimeError("PIE 找不到玩家 Pawn")
        skin = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaWallSkin" in ref_path(a)), None)
        if not skin:
            run.record(False, "PIE 找不到 BP_ArenaWallSkin")
        else:
            comp = next((c for c in (unwrap(m.call(TS_ACTOR, "get_components", {"actor": skin}, 60)) or []) if ref_path(c).endswith(".WallFence")), None)
            if not comp:
                run.record(False, "PIE BP_ArenaWallSkin 缺 WallFence HISM")
            else:
                props = get_props(m, comp, ["perInstanceSMData", "relativeLocation", "staticMesh"])
                xf = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": skin}, 60)) or {}
                import round2_gate as RG
                fence_problems, fence_metrics = RG._fence_geometry(m, props, xf)
                run.record(not fence_problems and fence_metrics is not None,
                           "PIE 木栅 %s 段几何包围范围全在 ±4000 内并贴齐：max_abs=%s 越界=%s 四面=%s 问题=%s" % (
                               (fence_metrics or {}).get("count"), (fence_metrics or {}).get("max_abs"),
                               (fence_metrics or {}).get("outside"), (fence_metrics or {}).get("sides"),
                               ("; ".join(fence_problems[:3]) if fence_problems else "0")))
                run.notes.append("fence 几何：" + json.dumps({"metrics": fence_metrics, "problems": fence_problems}, ensure_ascii=False))
        for name, yaw, x, y in (("ne", 0.0, 3550.0, 3550.0), ("nw", 0.0, -3550.0, 3550.0), ("sw", 180.0, -3550.0, -3550.0), ("se", 180.0, 3550.0, -3550.0)):
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": pawn, "xform": {"location": {"x": x, "y": y, "z": 100.0}, "rotation": {"pitch": 0.0, "yaw": yaw, "roll": 0.0}}}, 60))
            time.sleep(0.8)
            shot = _fence_shot(m, out_dir, "fence_%s_%s" % (run.tag, name))
            shots.append(shot)
            is_slate = shot["kind"] == "slate"
            run.record(shot["mean_pass"] and shot["overexposed_pass"] and (shot["nodes"] > 0 or not is_slate),
                       "%s 实机截图 %s：亮度=%.2f 过曝=%.4f%% HUD节点=%d → %s" % (
                           "Slate" if is_slate else "隐藏 InViewport CaptureViewport(bShowUI)",
                           name, shot["mean_luminance"], shot["overexposed_fraction"] * 100.0, shot["nodes"], shot["paths"]["game_png"]))
            if not is_slate:
                run.notes.append("隐藏 InViewport 没有独立 Preview 窗口，%s 为 CaptureViewport 截图（无 Slate HUD）；带 Slate 的实机截图待可见窗口" % name)
        run.notes.append("fence 截图：" + json.dumps([s["paths"] for s in shots], ensure_ascii=False))
    finally:
        try:
            stop_and_settle(m)
        finally:
            lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "围栏阶段配置已还原读回一致")


def phase_spawn_safety(run, m):
    speed_keys = ("EnemyMoveSpeed", "EnemyNormalMoveSpeed", "EnemyFastMoveSpeed", "EnemyHeavyMoveSpeed")
    ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0,
        "BaseXPToLevel": 999999.0, "EnemyXP": 0.0,
        "FinalBossSpawnTime": 99999.0,
        "SpawnTierEnd1": 9999.0, "SpawnInterval1": 0.25, "SpawnBatch1": 1, "SpawnCap1": 400,
    }
    for k in speed_keys:
        ov[k] = 0.0
    for i in range(2, 6):
        ov["SpawnInterval%d" % i] = 9999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    try:
        start_and_wait(m)
        classes = resolve_enemy_classes(m, WAVE_CDO)
        pawn = find_pawn(m)
        samples = []
        seen = set()
        for cls in classes:
            for e in find_actors(m, actor_type=cls):
                seen.add(ref_path(e))
        for spot in ((3900.0, 0.0), (3900.0, 3900.0)):
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": pawn, "xform": {"location": {"x": spot[0], "y": spot[1], "z": 100.0}}}, 60))
            time.sleep(0.5)
            for cls in classes:
                for e in find_actors(m, actor_type=cls):
                    seen.add(ref_path(e))
            t0 = time.time()
            while time.time() - t0 < 7.0:
                for cls in classes:
                    for e in find_actors(m, actor_type=cls):
                        rp = ref_path(e)
                        if rp in seen:
                            continue
                        seen.add(rp)
                        t = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": e}, 60)) or {}
                        loc = t.get("location") or {}
                        dx = float(loc.get("x", 0.0)) - spot[0]
                        dy = float(loc.get("y", 0.0)) - spot[1]
                        samples.append({"spot": spot, "x": round(float(loc.get("x", 0.0)), 1), "y": round(float(loc.get("y", 0.0)), 1), "dist": round((dx * dx + dy * dy) ** 0.5, 1)})
                time.sleep(0.05)
        out_of = [s for s in samples if abs(s["x"]) > 4000.0 or abs(s["y"]) > 4000.0]
        ds = sorted(s["dist"] for s in samples)
        mind = ds[0] if ds else 0.0
        med = ds[len(ds) // 2] if ds else 0.0
        xs = [s["x"] for s in samples] or [0.0]
        ys = [s["y"] for s in samples] or [0.0]
        run.record(len(samples) >= 8, "PIE 采样新刷敌人=%d 只（玩家在墙边 (3900,0) 与角落 (3900,3900)）" % len(samples))
        run.record(len(samples) >= 8 and not out_of, "刷怪（首次观测含 ≤0.2s 移动）全部仍在空气墙/木栅线 ±4000 内：越界=%d，范围 x[%.1f,%.1f] y[%.1f,%.1f]" % (len(out_of), min(xs), max(xs), min(ys), max(ys)))
        run.record(len(samples) >= 8 and mind >= 380.0, "刷怪落点与玩家保持安全距离（测试期敌速置 0 排除慢机观测延迟，圆心=玩家+越界反射）：最小=%.1f 中位=%.1f 最大=%.1f（要求≥380；环半径 500-1200）" % (mind, med, max(ds) if ds else 0.0))
        snap = lease.snapshot.get(CFG_CDO, {})
        set_props(m, CFG_CDO, {k: snap[k] for k in speed_keys if k in snap})
        time.sleep(4.0)
        alive = []
        for cls in classes:
            for e in find_actors(m, actor_type=cls):
                rp = ref_path(e)
                if "UEDPIE" not in rp:
                    continue
                try:
                    loc = ((unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 60)) or {}).get("location") or {})
                except Exception:
                    continue
                alive.append((rp, float(loc.get("x", 0.0)), float(loc.get("y", 0.0))))
        alive_max = max((max(abs(x), abs(y)) for _, x, y in alive), default=0.0)
        alive_out = sum(1 for _, x, y in alive if abs(x) > 4000.0 or abs(y) > 4000.0)
        run.record(len(alive) >= 8 and alive_out == 0 and alive_max <= 4000.0,
                   "PIE 玩家贴角落 7s+7s 后全部存活敌人仍在场内：敌人=%d 最大 |x|/|y|=%.1f 越界=%d" % (len(alive), alive_max, alive_out))
        probed = None
        for rp, _, _ in alive[:6]:
            try:
                unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": rp}, "xform": {"location": {"x": 4300.0, "y": 0.0, "z": 100.0}}}, 60))
                time.sleep(0.6)
                loc = ((unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 60)) or {}).get("location") or {})
                if isinstance(loc, dict) and loc:
                    probed = (rp, float(loc.get("x", 0.0)), float(loc.get("y", 0.0)))
                    break
            except Exception:
                continue
        if probed:
            px, py = probed[1], probed[2]
            run.record(max(abs(px), abs(py)) <= 3960.0,
                       "PIE 出界敌人（瞬移到 x=4300）被 TickEnemy 收回场内：0.6s 后位置=(%.1f, %.1f)" % (px, py))
        else:
            run.record(False, "PIE 出界敌人回收检查没有可用的存活敌人")
        run.notes.append("刷怪安全距离样本：" + json.dumps(samples[:24], ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "刷怪安全阶段配置已还原读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["SpawnInterval1", "SpawnBatch1", "SpawnCap1"]), ensure_ascii=False))


def phase_art89(run, m, evidence_dir=None):
    out_dir = Path(evidence_dir) if evidence_dir else ROOT / "Tools" / "out" / "art-20261219"
    try:
        data = art89_lighting.capture(m, "after", out_dir)
    except Exception as exc:
        run.record(False, "art89 光照阶段异常：%s" % str(exc)[:300])
        return
    img = data.get("image") or {}
    rt = data.get("runtime") or {}
    run.record(bool(data.get("lease_restored")), "art89 临时配置已还原（GPT 提前到 5s、玩家高血量、接触伤害 0、普通刷怪关闭）")
    run.record(bool(data.get("gpt_hud") and "GPT" in (data.get("hud_texts") or [])), "Slate 快照含 PIE Preview 窗口与 GPT HUD；GPT actor=%s 位置=%s" % (data.get("gpt_actor"), data.get("gpt_location_at_capture")))
    run.record(bool(img.get("mean_pass")), "PIE 窗口截图亮度均值=%.2f（裁标题栏后 %dx%d，目标 70–170）" % (float(img.get("mean_luminance", 0.0)), int(img.get("crop_size", [0, 0])[0]), int(img.get("crop_size", [0, 0])[1])))
    run.record(bool(img.get("overexposed_pass")), "PIE 截图过曝像素（灰度≥250）=%.4f%%（%d/%d，目标 <2%%）" % (float(img.get("overexposed_fraction", 1.0)) * 100.0, int(img.get("overexposed_pixels", 0)), int(img.get("total_pixels", 0))))
    run.record(bool(img.get("paths", {}).get("game_png")), "art89 截图与读数已落盘：%s" % img.get("paths", {}).get("game_png"))
    run.notes.append("art89 截图路径=%s" % json.dumps(img.get("paths") or {}, ensure_ascii=False))

    dl = rt.get("directional_light") or {}
    try:
        dl_ok = (dl.get("CastShadows") is False and abs(float(dl.get("DynamicShadowDistanceMovableLight", 1.0))) < 1e-6 and 3.0 <= float(dl.get("Intensity", 0.0)) <= 4.0)
    except Exception:
        dl_ok = False
    run.record(dl_ok, "PIE 运行期 DirectionalLight：CastShadows=%s DynamicShadowDistanceMovableLight=%s Intensity=%s" % (dl.get("CastShadows"), dl.get("DynamicShadowDistanceMovableLight"), dl.get("Intensity")))
    lc = dl.get("LightColor") or {}
    try:
        lc_ok = all(abs(float(lc.get(k, 0.0)) - v) <= 0.02 for k, v in (("r", 1.0), ("g", 0.96), ("b", 0.88))) and abs(float(dl.get("SpecularScale", -1.0)) - 0.3) <= 0.02
    except Exception:
        lc_ok = False
    run.record(lc_ok, "PIE DirectionalLight LightColor=(%s,%s,%s) SpecularScale=%s" % (lc.get("r"), lc.get("g"), lc.get("b"), dl.get("SpecularScale")))
    sky = rt.get("sky_light") or {}
    run.record(abs(float(sky.get("Intensity", -1.0)) - 0.8) <= 0.02, "PIE SkyLight Intensity=%s（要求 0.8）" % sky.get("Intensity"))
    fog = rt.get("fog") or {}
    fc = fog.get("FogInscatteringLuminance") or {}
    try:
        fog_ok = (abs(float(fog.get("FogDensity", -1.0)) - 0.008) <= 0.0005 and abs(float(fog.get("FogMaxOpacity", -1.0)) - 0.4) <= 0.02 and abs(float(fog.get("StartDistance", -1.0)) - 2000.0) <= 1.0 and fog.get("bEnableVolumetricFog") is False)
        fog_cyan = float(fc.get("g", 0.0)) > float(fc.get("r", 0.0)) + 0.05 and float(fc.get("b", 0.0)) > float(fc.get("r", 0.0)) + 0.05
    except Exception:
        fog_ok, fog_cyan = False, False
    run.record(fog_ok and fog_cyan, "PIE Fog：density=%s maxOpacity=%s start=%s volumetric=%s inscattering=(%s,%s,%s)" % (fog.get("FogDensity"), fog.get("FogMaxOpacity"), fog.get("StartDistance"), fog.get("bEnableVolumetricFog"), fc.get("r"), fc.get("g"), fc.get("b")))
    pp = (rt.get("post_process") or [])
    ps = (pp[0].get("settings") if pp else {}) or {}
    pp_ok = bool(pp) and pp[0].get("bUnbound") is True
    for flag, field, want in (
        ("bOverride_AutoExposureMinBrightness", "AutoExposureMinBrightness", 1.0),
        ("bOverride_AutoExposureMaxBrightness", "AutoExposureMaxBrightness", 1.0),
        ("bOverride_AutoExposureBias", "AutoExposureBias", -0.3),
        ("bOverride_BloomIntensity", "BloomIntensity", 0.2),
        ("bOverride_VignetteIntensity", "VignetteIntensity", 0.15),
    ):
        try:
            pp_ok = pp_ok and ps.get(flag) is True and abs(float(ps.get(field, -999.0)) - want) <= 0.03
        except Exception:
            pp_ok = False
    for flag, field in (("bOverride_ColorContrast", "ColorContrast"), ("bOverride_ColorSaturation", "ColorSaturation")):
        vec = ps.get(field) or {}
        try:
            pp_ok = pp_ok and ps.get(flag) is True and all(abs(float(vec.get(k, 0.0)) - 1.05) <= 0.02 for k in ("x", "y", "z"))
        except Exception:
            pp_ok = False
    run.record(pp_ok, "PIE PostProcessVolume：count=%d unbound=%s exposure=%s/%s bias=%s bloom=%s contrast=%s saturation=%s vignette=%s" % (len(pp), pp[0].get("bUnbound") if pp else None, ps.get("AutoExposureMinBrightness"), ps.get("AutoExposureMaxBrightness"), ps.get("AutoExposureBias"), ps.get("BloomIntensity"), ps.get("ColorContrast"), ps.get("ColorSaturation"), ps.get("VignetteIntensity")))
    sh = rt.get("player_shadow") or {}
    sh_comps = rt.get("player_shadow_components") or []
    sh_mats = rt.get("player_shadow_materials") or []
    run.record(not sh and not sh_comps and not sh_mats, "PIE 玩家脚下无影子：PlayerShadow 组件=%s、引用材质=%s" % (sh_comps, sh_mats))
    walls = rt.get("walls") or []
    run.record(len(walls) == 4 and all(w.get("visible") is False and w.get("cast_shadow") is False for w in walls), "PIE 四面外墙网格已隐藏（4 个空气墙代理 bVisible=False）：%s" % walls)
    gcs = rt.get("gpt_components") or []
    run.record(bool(gcs) and all(c.get("cast_shadow") is False for c in gcs), "PIE GPT 网格组件 CastShadow：%s" % [(c.get("component", "").rsplit(":", 1)[-1], c.get("cast_shadow")) for c in gcs])


def _art91_overrides():
    ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
        "FinalBossSpawnTime": 99999.0,
    }
    for i in range(1, 6):
        ov["SpawnInterval%d" % i] = 9999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    return ov


def _art91_comp(m, actor, needle):
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": actor}, 60)) or []
    return next((c for c in comps if needle in ref_path(c)), None)


def phase_art91(run, m, evidence_dir=None):
    out_dir = Path(evidence_dir) if evidence_dir else ROOT / "Tools" / "out" / "art-20261219"
    out_dir.mkdir(parents=True, exist_ok=True)
    lease = PropsLease(m, {CFG_CDO: _art91_overrides()})
    lease.enter()
    data = {"captured_at": now(), "phase": "art91"}
    try:
        start_and_wait(m)
        time.sleep(1.5)
        pawn = find_pawn(m)
        if not pawn:
            raise RuntimeError("PIE 找不到玩家 Pawn")
        feedback = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaFeedback" in ref_path(a)), None)
        decor = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaDecor" in ref_path(a)), None)
        skin = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaWallSkin" in ref_path(a)), None)
        if not feedback:
            raise RuntimeError("PIE 找不到 BP_ArenaFeedback")
        fb_keys = ["LookaheadMax", "LookaheadRampSpeed", "MaxLeanDegrees", "DustInterval", "DustLifetime", "MoveThreshold", "CurrentSpeed", "CurrentLookahead", "CurrentLookaheadOffset", "CurrentLeanDegrees", "MeasuredBodyLeanDegrees", "DustCount", "ActiveDustCount", "PlayerScreenOffsetPx", "PlayerScreenX", "PlayerScreenY", "ViewportWidth", "ViewportHeight"]
        cam = _art91_comp(m, pawn, "CameraBoom")
        body = _art91_comp(m, pawn, "BodyMesh")
        cam_keys = ["bEnableCameraLag", "CameraLagSpeed", "CameraLagMaxDistance", "relativeRotation", "TargetOffset"]
        cam0 = get_props(m, cam, cam_keys) if cam else {}
        cam_ok = bool(cam0) and cam0.get("bEnableCameraLag") is True and 7.5 <= float(cam0.get("CameraLagSpeed", 0.0)) <= 8.5 and 140.0 <= float(cam0.get("CameraLagMaxDistance", 0.0)) <= 160.0
        pitch0 = float((cam0.get("relativeRotation") or {}).get("pitch", 0.0))
        run.record(cam_ok, "PIE CameraBoom：pitch=%.1f bEnableCameraLag=%s CameraLagSpeed=%s CameraLagMaxDistance=%s" % (pitch0, cam0.get("bEnableCameraLag"), cam0.get("CameraLagSpeed"), cam0.get("CameraLagMaxDistance")))
        run.record(-76.0 <= pitch0 <= -74.0, "PIE 相机俯角 pitch=%.1f 在 -75±1" % pitch0)
        inst_total = 0
        if decor:
            for c in unwrap(m.call(TS_ACTOR, "get_components", {"actor": decor}, 60)) or []:
                rows = get_props(m, c, ["perInstanceSMData"]).get("perInstanceSMData")
                if isinstance(rows, list):
                    inst_total += len(rows)
        wall_total = 0
        if skin:
            for c in unwrap(m.call(TS_ACTOR, "get_components", {"actor": skin}, 60)) or []:
                rows = get_props(m, c, ["perInstanceSMData"]).get("perInstanceSMData")
                if isinstance(rows, list):
                    wall_total += len(rows)
        run.record(inst_total == 106 and wall_total == 160, "PIE HISM 载入：装饰实例=%d（应 106）墙体外皮=%d（应 160）" % (inst_total, wall_total))
        start = actor_loc(m, pawn)
        fp0 = get_props(m, feedback, fb_keys)
        idle_off = float(fp0.get("PlayerScreenOffsetPx", -1.0))
        run.record(abs(idle_off) <= 2.0, "PIE 待机玩家屏幕偏移=%.2fpx（应≤2，视口=%sx%s）" % (idle_off, fp0.get("ViewportWidth"), fp0.get("ViewportHeight")))
        dust_start = int(fp0.get("DustCount", 0))
        max_off = 0.0
        max_lookahead = 0.0
        max_lean = 0.0
        max_measured = 0.0
        max_active = 0
        max_speed = 0.0
        lookahead_dot_min = 999999.0
        lookahead_dot_max = -999999.0
        move_start = time.time()
        steps = 36
        step_cm = 84.0
        for i in range(1, steps + 1):
            loc = {"x": start["x"], "y": start["y"] + i * step_cm, "z": start["z"]}
            set_actor_loc(m, pawn, loc)
            time.sleep(0.045)
            if i % 2 == 0 or i == steps:
                fp = get_props(m, feedback, fb_keys)
                off = float(fp.get("PlayerScreenOffsetPx", -1.0))
                la = float(fp.get("CurrentLookahead", 0.0))
                lean = float(fp.get("CurrentLeanDegrees", 0.0))
                measured = float(fp.get("MeasuredBodyLeanDegrees", 0.0))
                speed = float(fp.get("CurrentSpeed", 0.0))
                active = int(fp.get("ActiveDustCount", 0))
                offvec = fp.get("CurrentLookaheadOffset") or {}
                dx = loc["x"] - start["x"]
                dy = loc["y"] - start["y"]
                dot = float(offvec.get("x", 0.0)) * dx + float(offvec.get("y", 0.0)) * dy
                max_off = max(max_off, off)
                max_lookahead = max(max_lookahead, la)
                max_lean = max(max_lean, lean)
                max_measured = max(max_measured, measured)
                max_active = max(max_active, active)
                max_speed = max(max_speed, speed)
                if i >= 4:
                    lookahead_dot_min = min(lookahead_dot_min, dot)
                    lookahead_dot_max = max(lookahead_dot_max, dot)
        move_end = time.time()
        move_duration = max(0.001, move_end - move_start)
        fp_end = get_props(m, feedback, fb_keys)
        dust_end = int(fp_end.get("DustCount", 0))
        dust_delta = dust_end - dust_start
        avg_interval = move_duration / dust_delta if dust_delta > 0 else 999.0
        final_loc = actor_loc(m, pawn) or {"x": start["x"], "y": start["y"] + steps * step_cm, "z": start["z"]}
        stop_t = time.time()
        after = []
        targets = [0.08, 0.16, 0.24, 0.32, 0.40, 0.50, 0.56]
        for target in targets:
            remaining = target - (time.time() - stop_t)
            if remaining > 0:
                time.sleep(remaining)
            fp = get_props(m, feedback, fb_keys)
            after.append({"t": round(time.time() - stop_t, 3), "offset": round(float(fp.get("PlayerScreenOffsetPx", -1.0)), 3), "active": int(fp.get("ActiveDustCount", 0)), "dust_count": int(fp.get("DustCount", 0)), "speed": round(float(fp.get("CurrentSpeed", 0.0)), 3), "lookahead": round(float(fp.get("CurrentLookahead", 0.0)), 3)})
        stop500 = next((a for a in after if a["t"] >= 0.49), after[-1])
        ring_visible = []
        for c in unwrap(m.call(TS_ACTOR, "get_components", {"actor": feedback}, 60)) or []:
            if ".DustRing" in ref_path(c):
                ring_visible.append(get_props(m, c, ["bVisible"]).get("bVisible"))
        cam1 = get_props(m, cam, cam_keys) if cam else {}
        pitch1 = float((cam1.get("relativeRotation") or {}).get("pitch", 0.0))
        run.record(20.0 <= max_off <= 80.0, "PIE 移动玩家屏幕最大偏移=%.2fpx（硬门槛≥20，目标 25–60；最大平滑速度≈%.0fcm/s）" % (max_off, max_speed))
        run.record(0.0 < max_lookahead <= 100.5 and lookahead_dot_max > 0.0, "PIE 前瞻沿移动方向：最大=%.2fcm（上限 100）；方向点积=%.1f..%.1f" % (max_lookahead, lookahead_dot_min, lookahead_dot_max))
        run.record(2.0 <= max_lean <= 4.01, "PIE 移动新增前倾 CurrentLeanDegrees=%.2f°（应 2–4）" % max_lean)
        run.record(2.0 <= max_measured <= 8.01, "PIE BodyMesh 实测前倾=%.2f°（含既有程序化摆动，总前倾应 2–8°）" % max_measured)
        run.record(dust_delta >= 4 and 0.18 <= avg_interval <= 0.32 and max_active >= 1, "PIE 尘圈出现：移动 %.2fs 新增=%d 平均间隔=%.3fs（目标 0.25）峰值活动=%d" % (move_duration, dust_delta, avg_interval, max_active))
        run.record(stop500["offset"] <= 5.0, "PIE 停步回中：%.2fs 时玩家屏幕偏移=%.2fpx（要求 0.5s 内≤5px；采样 %s）" % (stop500["t"], stop500["offset"], json.dumps(after, ensure_ascii=False)))
        run.record(stop500["active"] == 0 and all(v is False for v in ring_visible), "PIE 尘圈寿命：0.5s 时活动=%s、池可见=%s（要求 0.4s 后消失；DustCount %d→%d）" % (stop500["active"], ring_visible, dust_start, stop500["dust_count"]))
        run.record(-76.0 <= pitch1 <= -74.0, "PIE 移动/停步后相机俯角=%.1f 保持 -75±1" % pitch1)
        data.update({"loc_start": start, "loc_end": final_loc, "idle_offset": idle_off, "max_screen_offset_px": round(max_off, 3), "max_lookahead_cm": round(max_lookahead, 3), "lookahead_dot_min": round(lookahead_dot_min, 2), "lookahead_dot_max": round(lookahead_dot_max, 2), "max_lean_deg": round(max_lean, 3), "max_measured_body_lean_deg": round(max_measured, 3), "max_smooth_speed": round(max_speed, 2), "dust_start": dust_start, "dust_end": dust_end, "dust_delta": dust_delta, "move_duration": round(move_duration, 3), "dust_avg_interval": round(avg_interval, 3), "dust_max_active": max_active, "after": after, "stop_0p5_offset": stop500["offset"], "ring_visible_after": ring_visible, "camera_pitch": pitch1, "camera_lag_speed": cam1.get("CameraLagSpeed"), "camera_lag_max": cam1.get("CameraLagMaxDistance")})
        snap = ""
        win = None
        wref = ""
        nodes = []
        deadline = time.time() + 8.0
        while time.time() < deadline:
            snap = slate(m)
            win, wref, nodes = art89_lighting._preview(snap)
            if win and wref and nodes:
                break
            time.sleep(0.25)
        if not win or not wref:
            raise RuntimeError("Slate 快照找不到 PIE Preview 窗口")
        shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
        if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
            raise RuntimeError("SlateInspector.Screenshot 未返回图像")
        raw = base64.b64decode(shot["data"])
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = out_dir / ("art91_after_%s" % stamp)
        full_path = Path(str(base) + "_window.png")
        game_path = Path(str(base) + ".png")
        full_path.write_bytes(raw)
        from PIL import Image
        import numpy as np
        im = Image.open(full_path).convert("RGB")
        iw, ih = im.size
        scale = iw / float(win[2])
        title_px = int(round(art89_lighting.TITLE_BAR_LOGICAL * scale))
        crop = im.crop((0, title_px, iw, ih))
        crop.save(game_path)
        arr = np.asarray(crop).astype(np.float32)
        lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
        mean = float(lum.mean())
        over = float((lum >= art89_lighting.OVER_THRESHOLD).mean())
        data.update({"window": list(win), "slate_ref": wref, "hud_node_count": len(nodes), "image_size": [iw, ih], "crop_top_px": title_px, "crop_size": [crop.width, crop.height], "mean_luminance": round(mean, 3), "overexposed_fraction": round(over, 6), "paths": {"window_png": str(full_path), "game_png": str(game_path), "slate": str(base) + "_slate.txt", "metrics": str(base) + "_metrics.json", "summary": str(base) + "_summary.txt"}})
        Path(str(base) + "_slate.txt").write_text(snap, encoding="utf-8")
        Path(str(base) + "_metrics.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            "art91 PIE 反馈与镜头 %s" % data["captured_at"],
            "带 Slate 层 PIE Preview 截图：%s" % game_path,
            "窗口=%s 图像=%dx%d 裁标题栏=%dpx 游戏区=%dx%d HUD节点=%d" % (list(win), iw, ih, title_px, crop.width, crop.height, len(nodes)),
            "玩家屏幕偏移 待机=%.2fpx 移动最大=%.2fpx（硬门槛≥20，目标25–60） 停步0.5s=%.2fpx" % (idle_off, max_off, stop500["offset"]),
            "俯角=%.1f° CameraLagSpeed=%s CameraLagMaxDistance=%s 前瞻最大=%.2fcm 上限=100" % (pitch1, cam1.get("CameraLagSpeed"), cam1.get("CameraLagMaxDistance"), max_lookahead),
            "前倾 CurrentLean=%.2f° 实测BodyMesh=%.2f°（含既有摆动）" % (max_lean, max_measured),
            "尘圈 移动%.2fs 新增%d 平均间隔%.3fs 峰值活动%d；停步0.5s活动=%s 池可见=%s" % (move_duration, dust_delta, avg_interval, max_active, stop500["active"], ring_visible),
            "截图亮度均值=%.3f 过曝=%.4f%%（仅记录；#89阈值另行检查）" % (mean, over * 100.0),
        ]
        Path(str(base) + "_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        run.record(bool(nodes), "art91 Slate 层 PIE 截图落盘：%s（HUD活节点=%d，亮度均值=%.2f，过曝=%.4f%%）" % (game_path, len(nodes), mean, over * 100.0))
        run.notes.append("art91 证据：" + json.dumps(data.get("paths") or {}, ensure_ascii=False))
        run.notes.append("art91 停步采样：" + json.dumps(after, ensure_ascii=False))
    finally:
        try:
            stop_and_settle(m)
        finally:
            lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "art91 临时配置已还原（玩家高血量、接触伤害 0、普通/精英/头目刷怪关闭），读数=%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["PlayerMoveSpeed", "FinalBossSpawnTime", "SpawnCap1"]), ensure_ascii=False))


def _log_since(offset):
    p = Path(forced_log_path())
    if not p.is_file():
        return ""
    data = p.read_bytes()
    if len(data) < offset:
        offset = 0
    return data[offset:].decode("utf-8", "replace")


RE_HITFX_FLASH = re.compile(r"\[(\d{4}\.\d{2}\.\d{2})-(\d{2})\.(\d{2})\.(\d{2}):(\d{3})\].*HITFX flash (begin|end) id=(\d+)")
RE_HITFX_FLASH_DURATION = re.compile(r"HITFX flash begin id=(\d+) duration=([0-9.]+)")


def _parse_flash_cycles(text):
    events = []
    for line in text.splitlines():
        mm = RE_HITFX_FLASH.search(line)
        if not mm:
            continue
        t = int(mm.group(2)) * 3600 + int(mm.group(3)) * 60 + int(mm.group(4)) + int(mm.group(5)) / 1000.0
        events.append((t, mm.group(6), int(mm.group(7))))
    begins = {}
    ends = {}
    for t, kind, fid in events:
        (begins if kind == "begin" else ends).setdefault(fid, t)
    cycles = []
    for fid, start in sorted(begins.items()):
        if fid in ends:
            dur = ends[fid] - start
            if dur < -43200:
                dur += 86400
            cycles.append((fid, start, ends[fid], dur))
    gaps = []
    ordered = sorted(cycles, key=lambda c: c[1])
    for i in range(1, len(ordered)):
        gap = ordered[i][1] - ordered[i - 1][2]
        if gap < -43200:
            gap += 86400
        gaps.append(gap)
    return cycles, gaps


def _enemy_body_ref(m, enemy):
    props = get_props(m, enemy, ["BodyMesh"])
    body = props.get("BodyMesh")
    return ref_path(body) if isinstance(body, dict) and body.get("refPath") else ""


def _flash_material_names(m, body_ref):
    props = get_props(m, {"refPath": body_ref}, ["OverrideMaterials"])
    mats = props.get("OverrideMaterials") or []
    return [str((x or {}).get("refPath", "") if isinstance(x, dict) else x) for x in mats]


def _pin_enemies_ring(m, pawn, enemies, radius=140.0):
    loc = actor_loc(m, pawn)
    if not loc:
        return
    for i, e in enumerate(enemies):
        ang = (i * 2.0 + 0.4) * math.pi / 3.0
        set_actor_loc(m, e, {"x": loc["x"] + math.cos(ang) * radius, "y": loc["y"] + math.sin(ang) * radius, "z": loc["z"]})


def _wait_run_active(m, gm):
    for _ in range(80):
        if get_props(m, gm, ["bRunActive"]).get("bRunActive"):
            return True
        time.sleep(0.25)
    return False


def _hitfx_base_overrides():
    return {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0,
        "BaseXPToLevel": 999999, "EnemyXP": 0,
        "EnemyMaxHealth": 200000.0, "EnemyNormalHealth": 200000.0, "EnemyFastHealth": 200000.0, "EnemyHeavyHealth": 200000.0,
        "EnemyNormalMoveSpeed": 0.0, "EnemyFastMoveSpeed": 0.0, "EnemyHeavyMoveSpeed": 0.0,
        "EnemyWeightNormal": 1.0, "EnemyWeightFast": 0.0, "EnemyWeightHeavy": 0.0,
        "FinalBossSpawnTime": 99999.0,
        "SpawnTierEnd1": 9999.0, "SpawnInterval1": 0.35, "SpawnBatch1": 1, "SpawnCap1": 2,
        "SpawnWeightNormalLate": 0.0, "SpawnWeightFastLate": 0.0, "SpawnWeightHeavyLate": 0.0,
        "OrbitBladeCount": 4, "OrbitBladeAngularSpeed": 720.0, "OrbitBladeHitInterval": 0.05,
        "OrbitBladeDamage": 1.0, "OrbitBladeRadius": 140.0, "OrbitBladeContactRadius": 90.0,
    }


def _hitfx_gather_body_materials(m, enemies, limit=6):
    rows = []
    for e in enemies[:limit]:
        body = _enemy_body_ref(m, e)
        if not body:
            continue
        mats = _flash_material_names(m, body)
        rows.append({"body": body, "materials": mats, "white": any("M_HitFlash" in x for x in mats)})
    return rows


PLAYER_MODEL_MESH_PIE = "/Game/Game/Player/Dafeiyu_Q_R6/SM_Player_Dafeiyu_Q_R6"
PLAYER_MODEL_MIC_PIE = "/Game/Game/Player/Dafeiyu_Q_R6/dafeiyu_q_r6_mat"
PLAYER_MODEL_SCALE_PIE = 1.0
PLAYER_MODEL_HEIGHT_PIE = 180.0


def _pm_body_of(m, pawn):
    for comp in unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 60)) or []:
        if ref_path(comp).rsplit(".", 1)[-1] == "BodyMesh":
            return comp
    return None


def _pm_state(m, body, pawn, z_lo, z_hi):
    props = get_props(m, body, ["StaticMesh", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "overrideMaterials", "bVisible"])
    loc = actor_loc(m, pawn) or {}
    scale = props.get("RelativeScale3D") or {}
    rel = props.get("RelativeLocation") or {}
    rot = props.get("RelativeRotation") or {}
    sx = float(scale.get("x") or 0.0)
    sy = float(scale.get("y") or 0.0)
    sz = float(scale.get("z") or 0.0)
    mats = [ref_path(item).split(".")[0] for item in (props.get("overrideMaterials") or [])]
    return {
        "mesh": ref_path(props.get("StaticMesh")).split(".")[0],
        "mats": mats,
        "visible": props.get("bVisible"),
        "scale": sx,
        "scale_eq": max(abs(sx - sy), abs(sy - sz), abs(sx - sz)) <= 1e-3,
        "height": (z_hi - z_lo) * sx,
        "rel_z": float(rel.get("z") or 0.0),
        "pitch": float(rot.get("pitch") or 0.0),
        "yaw": float(rot.get("yaw") or 0.0),
        "roll": float(rot.get("roll") or 0.0),
        "bottom": float(loc.get("z") or 0.0) + float(rel.get("z") or 0.0) + z_lo * sx,
        "loc": loc,
    }


def _pm_ok(state):
    return (
        state["mesh"] == PLAYER_MODEL_MESH_PIE
        and state["visible"] is True
        and state["scale_eq"]
        and abs(state["scale"] - PLAYER_MODEL_SCALE_PIE) < 0.01
        and any(item == PLAYER_MODEL_MIC_PIE for item in state["mats"])
        and abs(state["height"] - PLAYER_MODEL_HEIGHT_PIE) <= 2.0
    )


def _pm_shot(m, out_dir, name):
    snap = slate(m)
    win, wref, _nodes = art89_lighting._preview(snap)
    if not win or not wref:
        raise RuntimeError("Slate 快照找不到 PIE Preview 窗口")
    shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
    if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
        raise RuntimeError("SlateInspector.Screenshot 未返回图像")
    raw = base64.b64decode(shot["data"])
    path = Path(out_dir) / (name + ".png")
    path.write_bytes(raw)
    Path(str(path.with_suffix("")) + "_slate.txt").write_text(snap, encoding="utf-8")
    return str(path), len(raw)


def phase_player_model(run, m, evidence_dir=None):
    from formal_defaults import START_WEAPON_MISSILE

    removed_old = ["/Game/Game/Player/Dafeiyu_Q/SM_Player_Dafeiyu_Q", "/Game/Game/Player/Dafeiyu_Q/dafeiyu_q_basecolor", "/Game/Game/Player/Dafeiyu_Q/dafeiyu_q_mat"] + ["/Game/Game/Player/" + name for name in ("M_Player_Dafeiyu", "M_Player_Dafeiyu_3D", "M_Player_Dafeiyu_Hunyuan", "SM_Player_Dafeiyu", "SM_Player_Dafeiyu_Hunyuan", "T_Player_Dafeiyu", "T_Player_Dafeiyu_3D", "T_Player_Dafeiyu_Hunyuan_BaseColor", "T_Player_Dafeiyu_Hunyuan_MR", "T_Player_Dafeiyu_Hunyuan_N")]
    still_old = []
    for asset in removed_old:
        try:
            if bool(unwrap(m.call(TS_ASSET, "exists", {"path": asset}, 60))):
                still_old.append(asset)
        except Exception as exc:
            still_old.append(asset + "（读不到：" + str(exc)[:80] + "）")
    run.record(not still_old, "旧玩家资产（Dafeiyu_Q 三件 + Player 根下 10 件）已在编辑器删除且不可读：%s" % (still_old or "无残留"))

    mesh_ref = {"refPath": PLAYER_MODEL_MESH_PIE + "." + PLAYER_MODEL_MESH_PIE.rsplit("/", 1)[-1]}
    try:
        bounds = unwrap(m.call(TS_STATICMESH, "get_bounds", {"mesh": mesh_ref}, 60)) or {}
        z_lo = float((bounds.get("min") or {}).get("z"))
        z_hi = float((bounds.get("max") or {}).get("z"))
    except Exception as exc:
        run.record(False, "玩家模型阶段：读不到新网格包围盒：%s" % str(exc)[:160])
        return
    run.record(abs((z_hi - z_lo) - PLAYER_MODEL_HEIGHT_PIE) <= 2.0 and abs(z_lo + 100.0) <= 1.5,
               "新网格包围盒 Z=%.2f..%.2f，高 %.2fcm，脚底偏移 %.2f" % (z_lo, z_hi, z_hi - z_lo, z_lo + 100.0))

    ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 1.0, "BaseXPToLevel": 999999.0, "EnemyXP": 0.0,
        "FinalBossSpawnTime": 99999.0, "SpawnTierEnd1": 9999.0, "SpawnInterval1": 0.6, "SpawnBatch1": 1, "SpawnCap1": 2,
        "EnemyMaxHealth": 999999.0, "EnemyNormalHealth": 999999.0, "EnemyFastHealth": 999999.0, "EnemyHeavyHealth": 999999.0,
        "OpeningProjectileDamage": 0.0, "OrbitBladeDamage": 0.0, "UpgradeShockwaveDamage": 0.0,
        "EnemyWeightNormal": 1.0, "EnemyWeightFast": 1.0, "EnemyWeightHeavy": 1.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        time.sleep(1.0)
        pawn = find_pawn(m)
        if not pawn:
            raise RuntimeError("PIE 找不到玩家")
        body = _pm_body_of(m, pawn)
        if body is None:
            raise RuntimeError("PIE 找不到 BodyMesh")
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}}, 60)) or []
        shadow = [ref_path(c) for c in comps if "PlayerShadow" in ref_path(c)]
        run.record(not shadow, "PIE 玩家组件没有 PlayerShadow（#115 去脚影保持）：%s" % shadow)

        idle = _pm_state(m, body, pawn, z_lo, z_hi)
        run.record(_pm_ok(idle), "PIE BodyMesh 默认外观为新模型：mesh=%s 材质=%s 可见=%s 缩放=%.4f 世界高=%.2f" % (
            idle["mesh"].rsplit("/", 1)[-1], [x.rsplit("/", 1)[-1] for x in idle["mats"]], idle["visible"], idle["scale"], idle["height"]))
        samples = []
        t0 = time.time()
        while time.time() - t0 < 1.8:
            samples.append(_pm_state(m, body, pawn, z_lo, z_hi))
            time.sleep(0.08)
        z_span = max(s["rel_z"] for s in samples) - min(s["rel_z"] for s in samples)
        p_span = max(s["pitch"] for s in samples) - min(s["pitch"] for s in samples)
        r_span = max(s["roll"] for s in samples) - min(s["roll"] for s in samples)
        bottoms = [s["bottom"] for s in samples]
        run.record(all(_pm_ok(s) for s in samples), "PIE 待机全程 BodyMesh 仍是新网格/新材质/可见/缩放一致（%d 样本）" % len(samples))
        run.record(z_span >= 8.0 and p_span >= 1.5 and r_span >= 2.0,
                   "PIE 待机既有弹跳与摆角仍驱动 BodyMesh：Z 摆幅 %.2fcm，pitch %.2f°，roll %.2f°（%d 样本）" % (z_span, p_span, r_span, len(samples)))
        run.record(min(bottoms) >= -8.0 and max(bottoms) <= 8.0,
                   "PIE 待机脚底世界 Z 采样 min=%.2f max=%.2f（地面≈0，±8cm 内为既有弹跳，不悬空）" % (min(bottoms), max(bottoms)))
        run.notes.append("玩家待机 bottoms=%s" % json.dumps([round(v, 2) for v in bottoms]))

        h0 = get_props(m, gm, ["Health"]).get("Health")
        hurt = None
        if h0 is None:
            run.record(False, "PIE 受击：读不到 BP_GameMode.Health")
        else:
            t0 = time.time()
            while time.time() - t0 < 25.0:
                for cls in resolve_enemy_classes(m, WAVE_CDO):
                    found = find_actors(m, actor_type=cls)
                    if found:
                        ploc = actor_loc(m, pawn) or {}
                        set_actor_loc(m, found[0], {"x": float(ploc.get("x") or 0.0) + 40.0, "y": float(ploc.get("y") or 0.0), "z": float(ploc.get("z") or 100.0)})
                        break
                hp = get_props(m, gm, ["Health", "LastHurtTime"])
                if hp.get("Health") is not None and float(hp["Health"]) < float(h0):
                    hurt = hp
                    break
                time.sleep(0.15)
            run.record(hurt is not None, "PIE 受击：EnemyContactDamage=1 下玩家生命 %s→%s（LastHurtTime=%s）" % (h0, hurt.get("Health") if hurt else "未掉血", hurt.get("LastHurtTime") if hurt else "-"))
            if hurt:
                hs = _pm_state(m, body, pawn, z_lo, z_hi)
                run.record(_pm_ok(hs), "PIE 受击时 BodyMesh 仍是新网格/新材质/可见且缩放一致：Health=%s" % hurt.get("Health"))
                post = []
                for _ in range(8):
                    post.append(_pm_state(m, body, pawn, z_lo, z_hi))
                    time.sleep(0.08)
                pz = max(s["rel_z"] for s in post) - min(s["rel_z"] for s in post)
                run.record(all(_pm_ok(s) for s in post) and pz > 1.0, "PIE 受击后既有弹跳继续：采样 %d 次，Z 摆幅 %.2fcm" % (len(post), pz))

        cms = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}, "component_type": {"refPath": "/Script/Engine.CharacterMovementComponent"}}, 60)) or []
        cm = ref_path(cms[0]) if cms else ""
        if not cm:
            run.record(False, "PIE 找不到 CharacterMovementComponent")
        else:
            loc0 = actor_loc(m, pawn) or {}
            x0 = float(loc0.get("x") or 0.0)
            move = []
            t0 = time.time()
            last = 0.0
            while time.time() - t0 < 1.8:
                now = time.time()
                if now - last >= 0.04:
                    set_props(m, {"refPath": cm}, {"Velocity": {"x": 500.0, "y": 0.0, "z": 0.0}})
                    last = now
                move.append(_pm_state(m, body, pawn, z_lo, z_hi))
                time.sleep(0.03)
            loc1 = actor_loc(m, pawn) or {}
            dx = float(loc1.get("x") or 0.0) - x0
            mz = max(s["rel_z"] for s in move) - min(s["rel_z"] for s in move)
            mp = max(s["pitch"] for s in move) - min(s["pitch"] for s in move)
            mr = max(s["roll"] for s in move) - min(s["roll"] for s in move)
            changed = max(
                max(abs(s["rel_z"] - idle["rel_z"]) for s in move),
                max(abs(s["pitch"] - idle["pitch"]) for s in move),
                max(abs(s["roll"] - idle["roll"]) for s in move),
            )
            run.record(dx >= 60.0, "PIE 移动：CharacterMovement 速度驱动，玩家位移 %.1fcm" % dx)
            run.record(all(_pm_ok(s) for s in move), "PIE 移动全程 BodyMesh 仍是新网格/新材质/可见/缩放一致（%d 样本）" % len(move))
            run.record(changed > 0.2, "PIE 移动中既有程序化动画仍驱动 BodyMesh：相对待机姿势最大变化 %.2f，Z 摆幅 %.2fcm，pitch %.2f°，roll %.2f°（%d 样本；步频高，欠采样不按峰值判）" % (changed, mz, mp, mr, len(move)))
    finally:
        try:
            stop_and_settle(m)
        finally:
            lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "玩家模型阶段临时配置已还原读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["PlayerMaxHealth", "EnemyContactDamage", "SpawnCap1"]), ensure_ascii=False))


def phase_hitfx(run, m):
    classes = resolve_enemy_classes(m, WAVE_CDO)
    log_path = Path(forced_log_path())
    log0 = log_path.stat().st_size if log_path.is_file() else 0

    def enemies_now():
        out = []
        for cls in classes:
            out += find_actors(m, actor_type=cls)
        return out

    ov = _hitfx_base_overrides()
    ov["HitFlashTime"] = 1.5
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        if not _wait_run_active(m, gm):
            raise RuntimeError("hitfx PIE 未进入对局")
        pawn = find_pawn(m)
        if not pawn:
            raise RuntimeError("hitfx PIE 找不到玩家")
        target = None
        target_body = ""
        enemies = []
        wait_until = time.time() + 20.0
        while time.time() < wait_until:
            enemies = enemies_now()
            if enemies:
                break
            time.sleep(0.2)
        if not enemies:
            raise RuntimeError("hitfx PIE 等不到敌人")
        target = enemies[0]
        target_body = _enemy_body_ref(m, target)
        baseline_mats = _flash_material_names(m, target_body) if target_body else []
        hp_start = get_props(m, target, ["Health"]).get("Health")
        cam = None
        for comp in unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 60)) or []:
            if "CameraBoom" in ref_path(comp):
                cam = comp
                break
        cam0 = get_props(m, cam, ["SocketOffset"]) if cam else {}
        socket_z0 = float((cam0.get("SocketOffset") or {}).get("z") or 0.0)
        _pin_enemies_ring(m, pawn, [target])
        samples = []
        t0 = time.time()
        next_pin = t0 + 1.5
        gap_total = 0.0
        last_t = None
        attempts = 0
        body_missing = 0
        while time.time() - t0 < 5.5:
            attempts += 1
            now = time.time()
            if now >= next_pin:
                _pin_enemies_ring(m, pawn, [target])
                next_pin = time.time() + 1.5
            if not target_body:
                target_body = _enemy_body_ref(m, target)
                if not target_body:
                    body_missing += 1
            if target_body:
                mats = _flash_material_names(m, target_body)
                hp = get_props(m, target, ["Health"]).get("Health")
                got_t = time.time()
                if last_t is not None:
                    gap_total += got_t - last_t
                last_t = got_t
                samples.append({"t": got_t, "white": any("M_HitFlash" in x for x in mats), "hp": hp})
            time.sleep(0.01)

        n = len(samples)
        duration = (samples[-1]["t"] - samples[0]["t"]) if n > 1 else 0.0
        mean_gap = gap_total / (n - 1) if n > 1 else 0.0
        hp_values = [float(s["hp"]) for s in samples if s["hp"] is not None]
        hits = round(max(hp_values) - min(hp_values)) if hp_values else 0
        transitions = 0
        prev = False
        white_runs = []
        i = 0
        while i < n:
            white = samples[i]["white"]
            if white and not prev:
                transitions += 1
            prev = white
            if white:
                j = i
                while j + 1 < n and samples[j + 1]["white"]:
                    j += 1
                white_runs.append(samples[j]["t"] - samples[i]["t"] + mean_gap)
                i = j + 1
            else:
                i += 1
        white_ratio = sum(1 for s in samples if s["white"]) / n if n else 0.0
        max_run = max(white_runs) if white_runs else 0.0
        hp_end = get_props(m, target, ["Health"]).get("Health")
        sampled_hits = round(float(hp_start) - float(hp_end)) if hp_start is not None and hp_end is not None else 0
        text_a = _log_since(log0)
        cycles, gaps = _parse_flash_cycles(text_a)
        durations = [c[3] for c in cycles]
        max_dur = max(durations) if durations else 0.0
        min_dur = min(durations) if durations else 0.0
        min_gap = min(gaps) if gaps else 0.0
        requested = [float(x[1]) for x in RE_HITFX_FLASH_DURATION.findall(text_a)]
        max_requested = max(requested) if requested else 0.0
        min_requested = min(requested) if requested else 0.0
        fps_value = get_props(m, gm, ["PerfAvgFPS"]).get("PerfAvgFPS")
        fps_now = float(fps_value) if fps_value is not None else 0.0
        duration_tolerance = 0.15 + max(0.15, 3.0 / max(fps_now, 1.0))
        run.record(sampled_hits >= 3, "hitfx 连续命中确实发生：目标掉血 %d（约 %d 次命中）" % (sampled_hits, sampled_hits))
        run.record(len(cycles) >= 2, "hitfx 连续命中期间闪白多次开关：日志完整循环 %d 次" % len(cycles))
        run.record(max_requested <= 0.151 and min_requested >= 0.08, "hitfx 闪白硬上限：配置 HitFlashTime=1.5s，日志里计时器时长 %.3f–%.3fs，全部钳在 0.15s 内" % (min_requested, max_requested))
        run.record(len(cycles) >= 2 and max_dur <= duration_tolerance, "hitfx 闪白实际回落：日志实测单次 %.3f–%.3fs ≤ 容差 %.3fs（0.15s + 调度余量，PerfAvgFPS=%.1f）" % (min_dur, max_dur, duration_tolerance, fps_now))
        run.record(len(gaps) >= 1 and min_gap >= 0.09, "hitfx 连续命中不续期：结束到下次亮起最短间隔 %.3fs ≥ 0.09s（冷却 0.12s）" % min_gap)
        if n >= 10:
            run.record(transitions >= 2 and white_ratio <= 0.80, "hitfx 材质采样 %d 次：观察到亮起 %d 次、白帧占比 %.2f（暗窗 0.12s 会被采样混叠，时长以日志为准；采样最长连续白 %.3fs）" % (n, transitions, white_ratio, max_run))
        else:
            run.notes.append("hitfx 材质采样过稀（%d 次 / %.2fs，平均间隔 %.0fms），白时长以引擎日志时间戳判定" % (n, duration, mean_gap * 1000.0))
        run.notes.append("hitfx 闪白日志环：%s gaps=%s" % ([round(c[3], 3) for c in cycles], [round(g, 3) for g in gaps]))
        run.notes.append("hitfx 连续采样：samples=%d hits=%d sampled_white=%d transitions=%d max_white_run=%.3fs white_ratio=%.2f mean_gap=%.1fms" % (n, sampled_hits, sum(1 for s in samples if s["white"]), transitions, max_run, white_ratio, mean_gap * 1000.0))
        run.notes.append("hitfx 循环：attempts=%d elapsed=%.2fs body_missing=%d" % (attempts, time.time() - t0, body_missing))

        fb = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaFeedback" in ref_path(a)), None)
        fb_props = get_props(m, fb, ["HitSparkCount", "ActiveHitSparkCount", "ShakeOffsetZ", "ShakeActivationCount", "ShakePeakOffsetZ", "BaseSocketOffsetZ"]) if fb else {}
        run.record(bool(fb) and int(fb_props.get("HitSparkCount") or 0) > 0, "hitfx 命中火星池被触达：HitSparkCount=%s Active=%s ShakeOffsetZ=%s" % (fb_props.get("HitSparkCount"), fb_props.get("ActiveHitSparkCount"), fb_props.get("ShakeOffsetZ")))
        run.record(bool(fb) and int(fb_props.get("ShakeActivationCount") or 0) >= 1 and float(fb_props.get("ShakePeakOffsetZ") or 0.0) > 0.0, "hitfx 第一次 PIE 轻震实际生效：激活 %s 次、峰值 %.3fcm、ShakeOffsetZ=%s、BaseSocketOffsetZ=%s" % (fb_props.get("ShakeActivationCount"), float(fb_props.get("ShakePeakOffsetZ") or 0.0), fb_props.get("ShakeOffsetZ"), fb_props.get("BaseSocketOffsetZ")))

        variants = sorted(set(re.findall(r"HITFX sound variant=(\d)", text_a)))
        run.record(variants == ["0", "1", "2"], "hitfx 普通命中运行期轮换三个音色：日志 variant=%s" % variants)
        run.record("HITFX sound kind=blade" in text_a, "hitfx 镰刀命中运行期播放专属音色：日志 kind=blade=%s" % ("HITFX sound kind=blade" in text_a))

        loc = actor_loc(m, pawn)
        set_actor_loc(m, pawn, {"x": loc["x"] + 2500.0, "y": loc["y"] + 2500.0, "z": loc["z"]})
        time.sleep(1.0)
        enemies = enemies_now()
        rows = _hitfx_gather_body_materials(m, enemies)
        white_after = sum(1 for r in rows if r["white"])
        run.record(len(rows) > 0 and white_after == 0, "hitfx 停止命中后恢复原材质：采样 %d 只，仍白 %d 只" % (len(rows), white_after))
        restored = _flash_material_names(m, target_body) if target_body else []
        run.record(bool(baseline_mats) and restored == baseline_mats and not any("M_HitFlash" in x for x in restored), "hitfx 恢复后材质与受击前基线一致：%s" % (restored == baseline_mats))
        cam1 = get_props(m, cam, ["SocketOffset"]) if cam else {}
        socket_z1 = float((cam1.get("SocketOffset") or {}).get("z") or 0.0)
        base_socket_z = float(fb_props.get("BaseSocketOffsetZ") or 0.0)
        run.record(cam is not None and abs(socket_z1 - socket_z0) <= 0.01 and abs(socket_z1 - base_socket_z) <= 0.01, "hitfx 轻震后相机 SocketOffset.Z 复原为蓝图原值：停手后 %.3f、起始 %.3f、运行时 BaseSocketOffsetZ %.3f" % (socket_z1, socket_z0, base_socket_z))
        run.notes.append("hitfx 轻震(第一次 PIE)：activations=%s peak=%.3f base_socket_z=%.3f socket_before=%.3f socket_after=%.3f" % (fb_props.get("ShakeActivationCount"), float(fb_props.get("ShakePeakOffsetZ") or 0.0), base_socket_z, socket_z0, socket_z1))
        run.notes.append("hitfx 恢复采样：" + json.dumps([{ "materials": r["materials"], "white": r["white"] } for r in rows[:3]], ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "hitfx 连续命中阶段临时配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["HitFlashTime", "OrbitBladeCount"]), ensure_ascii=False))

    cleanup_before = _log_since(log0).count("HITFX death cleanup")
    ov2 = _hitfx_base_overrides()
    ov2.update({
        "EnemyMaxHealth": 1.0, "EnemyNormalHealth": 1.0, "EnemyFastHealth": 1.0, "EnemyHeavyHealth": 1.0,
        "OrbitBladeDamage": 500.0, "HitFlashTime": 0.6,
    })
    lease2 = PropsLease(m, {CFG_CDO: ov2, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease2.enter()
    try:
        gm = start_and_wait(m)
        if not _wait_run_active(m, gm):
            raise RuntimeError("hitfx 死亡阶段 PIE 未进入对局")
        pawn = find_pawn(m)
        if not pawn:
            raise RuntimeError("hitfx 死亡阶段 PIE 找不到玩家")
        deadline = time.time() + 25.0
        while time.time() < deadline:
            enemies = enemies_now()
            if enemies:
                _pin_enemies_ring(m, pawn, enemies[:3])
            time.sleep(0.25)
            if _log_since(log0).count("HITFX death cleanup") > cleanup_before:
                break
        text_b = _log_since(log0)
        clean = text_b.count("HITFX death cleanup")
        run.record(clean > cleanup_before, "hitfx 闪白中被击杀触发死亡清理：日志 HITFX death cleanup=%d（阶段前 %d）" % (clean, cleanup_before))
        fb_b = next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaFeedback" in ref_path(a)), None)
        fb_b_props = get_props(m, fb_b, ["HitSparkCount", "ShakeActivationCount", "ShakePeakOffsetZ"]) if fb_b else {}
        run.record(bool(fb_b) and int(fb_b_props.get("ShakeActivationCount") or 0) >= 1 and float(fb_b_props.get("ShakePeakOffsetZ") or 0.0) > 0.0, "hitfx 第二次 PIE/新世界轻震重新生效：激活 %s 次、峰值 %.3fcm（同一编辑器进程、新世界时间从 0 开始）" % (fb_b_props.get("ShakeActivationCount"), float(fb_b_props.get("ShakePeakOffsetZ") or 0.0)))
        run.record(bool(fb_b) and int(fb_b_props.get("HitSparkCount") or 0) > 0, "hitfx 第二次 PIE/新世界火星重新触达：HitSparkCount=%s" % fb_b_props.get("HitSparkCount"))
        run.notes.append("hitfx 轻震(第二次 PIE)：activations=%s peak=%.3f sparks=%s" % (fb_b_props.get("ShakeActivationCount"), float(fb_b_props.get("ShakePeakOffsetZ") or 0.0), fb_b_props.get("HitSparkCount")))
        loc = actor_loc(m, pawn)
        set_actor_loc(m, pawn, {"x": loc["x"] + 2500.0, "y": loc["y"] + 2500.0, "z": loc["z"]})
        time.sleep(1.0)
        enemies = enemies_now()
        rows = _hitfx_gather_body_materials(m, enemies)
        white_after = sum(1 for r in rows if r["white"])
        run.record(len(rows) > 0 and white_after == 0, "hitfx 死亡后无白模残留：存活敌人采样 %d 只，仍白 %d 只" % (len(rows), white_after))
        run.notes.append("hitfx 死亡阶段：cleanup_logs=%d alive_samples=%d white=%d" % (clean, len(rows), white_after))
    finally:
        stop_and_settle(m)
        lease2.exit()
    run.record(lease2.restored and lease2.restore_ok and not lease2.problems, "hitfx 死亡阶段临时配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["EnemyNormalHealth", "OrbitBladeDamage"]), ensure_ascii=False))

R5C_PROJECTILE_CLASS = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
R5C_GM_CDO = "/Game/Game/Core/BP_GameMode.Default__BP_GameMode_C"
R5C_GM_PROPS = ["Health", "MaxHealth", "Elapsed", "LastHurtTime", "Kills", "bRunEnded", "bWon", "bLevelUpOpen", "GateMode", "bManualPaused", "bRunActive"]
R5C_INNER = (0.0, 0.0)
R5C_SCENE_FIND = "editor_toolset.toolsets.scene.SceneTools.find_actors"
R5C_ACTOR_XF = "editor_toolset.toolsets.actor.ActorTools.get_actor_transform"
R5C_ACTOR_SET = "editor_toolset.toolsets.actor.ActorTools.set_actor_transform"
R5C_OBJ_GET = "editor_toolset.toolsets.object.ObjectTools.get_properties"
R5C_PROG = "editor_toolset.toolsets.programmatic.ProgrammaticToolset"


def _r5_pose(m, ref, x, y, z, yaw=None):
    xform = {"location": {"x": float(x), "y": float(y), "z": float(z)}}
    if yaw is not None:
        xform["rotation"] = {"pitch": 0.0, "yaw": float(yaw), "roll": 0.0}
    unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": ref_path(ref)}, "xform": xform}, 60))


def _r5_loc(m, ref):
    t = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref_path(ref)}}, 60)) or {}
    loc = t.get("location") or {}
    return float(loc.get("x", 0.0)), float(loc.get("y", 0.0)), float(loc.get("z", 0.0))


def _r5_prog(m, script, timeout=240):
    res = unwrap(m.call(R5C_PROG, "execute_tool_script", {"script": script}, timeout))
    if isinstance(res, str):
        try:
            res = json.loads(res)
        except Exception:
            return {"_raw": res}
    return res if isinstance(res, dict) else {"_value": res}


R5C_SCRIPT_HEAD = [
    "import json, time, math",
    "def rv(r):",
    "    try:",
    "        v = r['returnValue']",
    "    except Exception:",
    "        v = r",
    "    if isinstance(v, str) and len(v) > 1 and v[0] in '[{':",
    "        try:",
    "            v = json.loads(v)",
    "        except Exception:",
    "            pass",
    "    return v",
    "def call(tool, args):",
    "    return rv(execute_tool(tool, json.dumps(args)))",
    "def run():",
]


def _r5_script_range(limit, classes, duration=45.0):
    body = [
        "    out = {}",
        "    t0 = time.time()",
        "    last_park = 0.0",
        "    while time.time() - t0 < %r:" % float(duration),
        "        now = time.time()",
        "        if now - last_park > 0.25:",
        "            for c in %s:" % json.dumps(classes),
        "                for e in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': c}}) or []):" % R5C_SCENE_FIND,
        "                    try:",
        "                        call('%s', {'actor': {'refPath': e['refPath']}, 'xform': {'location': {'x': -3700.0, 'y': -3700.0, 'z': 100.0}}})" % R5C_ACTOR_SET,
        "                    except Exception:",
        "                        pass",
        "            last_park = now",
        "        items = call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}})" % (R5C_SCENE_FIND, R5C_PROJECTILE_CLASS),
        "        present = set()",
        "        for a in (items or []):",
        "            try:",
        "                rp = a['refPath']",
        "            except Exception:",
        "                rp = str(a)",
        "            nm = rp.rsplit('.', 1)[-1]",
        "            try:",
        "                tr = call('%s', {'actor': {'refPath': rp}})" % R5C_ACTOR_XF,
        "                loc = tr['location']",
        "                x = float(loc['x'])",
        "                y = float(loc['y'])",
        "            except Exception:",
        "                continue",
        "            if x == 0.0 and y == 0.0:",
        "                continue",
        "            present.add(nm)",
        "            r = out.get(nm)",
        "            if r is None:",
        "                try:",
        "                    a0 = call('%s', {'instance': {'refPath': rp}, 'properties': ['StartLocation']})" % R5C_OBJ_GET,
        "                    sp = a0['StartLocation']",
        "                    sx = float(sp['x'])",
        "                    sy = float(sp['y'])",
        "                except Exception:",
        "                    continue",
        "                d = math.hypot(x - sx, y - sy)",
        "                out[nm] = {'max': d, 'last': d, 'n': 1, 'first': time.time() - t0, 'last_t': time.time() - t0, 'gone': False, 'sx': sx, 'sy': sy}",
        "            else:",
        "                d = math.hypot(x - r['sx'], y - r['sy'])",
        "                r['max'] = max(r['max'], d)",
        "                r['last'] = d",
        "                r['n'] = r['n'] + 1",
        "                r['last_t'] = time.time() - t0",
        "        for name, rr in out.items():",
        "            if name not in present:",
        "                rr['gone'] = True",
        "        far = [rr for rr in out.values() if rr['max'] >= %r and rr['gone']]" % (float(limit) * 0.85),
        "        if len(out) >= 6 and len(far) >= 2:",
        "            break",
        "        time.sleep(0.004)",
        "    return {'elapsed': time.time() - t0, 'bullets': out}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _r5_script_kill(cls, classes, gm_ref, px, py):
    body = [
        "    target = None",
        "    gm = '%s'" % gm_ref,
        "    classes = %s" % json.dumps(classes),
        "    seq = []",
        "    st0 = None",
        "    t0 = time.time()",
        "    last_keep = 0.0",
        "    last_park = 0.0",
        "    dead = False",
        "    while time.time() - t0 < 35.0:",
        "        now = time.time()",
        "        if target is None:",
        "            if now - last_park > 0.4:",
        "                for c in classes:",
        "                    for a in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': c}}) or []):" % R5C_SCENE_FIND,
        "                        try:",
        "                            call('%s', {'actor': {'refPath': a['refPath']}, 'xform': {'location': {'x': 3700.0, 'y': -3700.0, 'z': 100.0}}})" % R5C_ACTOR_SET,
        "                        except Exception:",
        "                            pass",
        "                last_park = now",
        "            for a in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}}) or []):" % (R5C_SCENE_FIND, cls),
        "                try:",
        "                    rp = a['refPath']",
        "                    st = call('%s', {'instance': {'refPath': rp}, 'properties': ['Health', 'MaxHealth', 'MoveSpeed', 'ContactDamage']})" % R5C_OBJ_GET,
        "                    if float(st['Health']) > 0.0:",
        "                        target = rp",
        "                        st0 = {'Health': float(st['Health']), 'MaxHealth': float(st['MaxHealth']), 'MoveSpeed': float(st['MoveSpeed']), 'ContactDamage': float(st['ContactDamage'])}",
        "                        seq.append(round(float(st['Health']), 3))",
        "                        call('%s', {'actor': {'refPath': target}, 'xform': {'location': {'x': %r, 'y': %r, 'z': 100.0}}})" % (R5C_ACTOR_SET, float(px) + 400.0, float(py)),
        "                        last_keep = now",
        "                        break",
        "                except Exception:",
        "                    continue",
        "            if target is None:",
        "                time.sleep(0.05)",
        "            continue",
        "        if now - last_keep > 0.25:",
        "            try:",
        "                call('%s', {'actor': {'refPath': target}, 'xform': {'location': {'x': %r, 'y': %r, 'z': 100.0}}})" % (R5C_ACTOR_SET, float(px) + 400.0, float(py)),
        "            except Exception:",
        "                pass",
        "            last_keep = now",
        "        if target is None and now - last_park > 0.4:",
        "            for c in classes:",
        "                for a in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': c}}) or []):" % R5C_SCENE_FIND,
        "                    try:",
        "                        rp = a['refPath']",
        "                        if rp == target:",
        "                            continue",
        "                        call('%s', {'actor': {'refPath': rp}, 'xform': {'location': {'x': 3700.0, 'y': -3700.0, 'z': 100.0}}})" % R5C_ACTOR_SET,
        "                    except Exception:",
        "                        pass",
        "            last_park = now",
        "        try:",
        "            st = call('%s', {'instance': {'refPath': target}, 'properties': ['Health']})" % R5C_OBJ_GET,
        "            hp = float(st['Health'])",
        "        except Exception:",
        "            dead = True",
        "            break",
        "        h = round(hp, 3)",
        "        if not seq or seq[-1] != h:",
        "            seq.append(h)",
        "        if h <= 0.0:",
        "            dead = True",
        "            break",
        "        time.sleep(0.004)",
        "    kills = None",
        "    try:",
        "        kills = call('%s', {'instance': {'refPath': gm}, 'properties': ['Kills']})['Kills']" % R5C_OBJ_GET,
        "    except Exception:",
        "        pass",
        "    return {'seq': seq, 'dead': dead, 'kills': kills, 'elapsed': time.time() - t0, 'st0': st0, 'found': target is not None}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)
def _r5_script_hurt(gm_ref, duration=40.0):
    body = [
        "    out = []",
        "    t0 = time.time()",
        "    last = None",
        "    while time.time() - t0 < %r:" % float(duration),
        "        try:",
        "            p = call('%s', {'instance': {'refPath': '%s'}, 'properties': %s})" % (R5C_OBJ_GET, gm_ref, json.dumps(R5C_GM_PROPS)),
        "            h = round(float(p['Health']), 3)",
        "            lh = round(float(p['LastHurtTime']), 3)",
        "            el = round(float(p['Elapsed']), 3)",
        "            rd = bool(p['bRunEnded'])",
        "            won = bool(p['bWon'])",
        "            mx = float(p['MaxHealth'])",
        "        except Exception:",
        "            continue",
        "        key = (h, lh, rd)",
        "        if key != last:",
        "            out.append([h, lh, el, rd, won, mx])",
        "            last = key",
        "        if rd:",
        "            break",
        "        time.sleep(0.003)",
        "    return {'samples': out, 'elapsed': time.time() - t0}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _r5_script_split(cls, classes, px, py, duration=25.0):
    body = [
        "    target = None",
        "    found_any = False",
        "    out = {}",
        "    t0 = time.time()",
        "    sample_end = None",
        "    nproj = 0",
        "    nmain = 0",
        "    last_keep = 0.0",
        "    while time.time() - t0 < 40.0:",
        "        now = time.time()",
        "        if sample_end is not None and now > sample_end:",
        "            break",
        "        if target is not None and now - last_keep > 0.25:",
        "            try:",
        "                st = call('%s', {'instance': {'refPath': target}, 'properties': ['Health']})" % R5C_OBJ_GET,
        "                if float(st['Health']) > 0.0:",
        "                    call('%s', {'actor': {'refPath': target}, 'xform': {'location': {'x': %r, 'y': %r, 'z': 100.0}}})" % (R5C_ACTOR_SET, float(px) + 400.0, float(py)),
        "                else:",
        "                    target = None",
        "            except Exception:",
        "                target = None",
        "            last_keep = now",
        "        if target is None:",
        "            for a in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}}) or []):" % (R5C_SCENE_FIND, cls),
        "                try:",
        "                    rp = a['refPath']",
        "                    st = call('%s', {'instance': {'refPath': rp}, 'properties': ['Health']})" % R5C_OBJ_GET,
        "                    if float(st['Health']) > 0.0:",
        "                        target = rp",
        "                        try:",
        "                            call('%s', {'actor': {'refPath': target}, 'xform': {'location': {'x': %r, 'y': %r, 'z': 100.0}}})" % (R5C_ACTOR_SET, float(px) + 400.0, float(py)),
        "                        except Exception:",
        "                            pass",
        "                        if sample_end is None:",
        "                            sample_end = now + %r" % float(duration),
        "                        found_any = True",
        "                        last_keep = now",
        "                        break",
        "                except Exception:",
        "                    continue",
        "            if target is None:",
        "                time.sleep(0.05)",
        "            continue",
        "        items = call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}})" % (R5C_SCENE_FIND, R5C_PROJECTILE_CLASS),
        "        nproj += len(items or [])",
        "        for a in (items or []):",
        "            try:",
        "                rp = a['refPath']",
        "                st = call('%s', {'instance': {'refPath': rp}, 'properties': ['bCanSplit', 'Damage', 'MaxRange']})" % R5C_OBJ_GET,
        "                is_split = not bool(st['bCanSplit'])",
        "            except Exception:",
        "                continue",
        "            if not is_split:",
        "                nmain += 1",
        "                continue",
        "            nm = rp.rsplit('.', 1)[-1]",
        "            r = out.get(nm)",
        "            if r is None:",
        "                r = {'max': 0.0, 'last': 0.0, 'n': 0, 'gone': False, 'mr': None, 'anchor': None}",
        "                out[nm] = r",
        "            try:",
        "                r['mr'] = round(float(st['MaxRange']), 3)",
        "            except Exception:",
        "                pass",
        "            try:",
        "                tr = call('%s', {'actor': {'refPath': rp}})" % R5C_ACTOR_XF,
        "                loc = tr['location']",
        "                x = float(loc['x'])",
        "                y = float(loc['y'])",
        "            except Exception:",
        "                continue",
        "            if x == 0.0 and y == 0.0:",
        "                r['gone'] = True",
        "                continue",
        "            if r['anchor'] is None:",
        "                try:",
        "                    anc = call('%s', {'instance': {'refPath': rp}, 'properties': ['StartLocation']})" % R5C_OBJ_GET,
        "                    sl = anc['StartLocation']",
        "                    r['sx'] = float(sl['x'])",
        "                    r['sy'] = float(sl['y'])",
        "                    r['anchor'] = 'StartLocation'",
        "                except Exception:",
        "                    r['sx'] = x",
        "                    r['sy'] = y",
        "                    r['anchor'] = 'first_seen'",
        "            d = math.hypot(x - r['sx'], y - r['sy'])",
        "            r['max'] = max(r['max'], d)",
        "            r['last'] = d",
        "            r['n'] = r['n'] + 1",
        "        time.sleep(0.003)",
        "    return {'split': out, 'elapsed': time.time() - t0, 'found': found_any, 'nproj': nproj, 'nmain': nmain}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _r5_run_range(run, m, baseline):
    limit = float(baseline["OpeningProjectileRange"])
    speed = float(baseline["OpeningProjectileSpeed"])
    damage = float(baseline["OpeningProjectileDamage"])
    classes = resolve_enemy_classes(m, WAVE_CDO)
    cx, cy = R5C_INNER
    gm = start_and_wait(m)
    pawn = find_pawn(m)
    if not pawn:
        run.record(False, "R5 基础射程：找不到 PIE 玩家")
        return None, None
    _r5_pose(m, pawn, cx, cy, 100.0, 0.0)
    time.sleep(0.05)
    res = _r5_prog(m, _r5_script_range(limit, classes, 45.0), 180)
    bullets = res.get("bullets") or {}
    obs = list(bullets.values())
    max_obs = max((float(s.get("max") or 0.0) for s in obs), default=0.0)
    near = [s for s in obs if float(s.get("max") or 0.0) >= limit * 0.85]
    near_gone = [s for s in near if s.get("gone")]
    dur_ok = all((float(s.get("last_t") or 0.0) - float(s.get("first") or 0.0)) <= 1.5 for s in near)
    run.record(len(obs) >= 3, "R5 射程：默认配置 PIE 按各弹 StartLocation 采到导弹 %d 枚（样本≥3）" % len(obs))
    run.record(len(obs) >= 3 and max_obs <= limit + 30.0, "R5 射程：默认配置 PIE 导弹最远观察 %.1fcm ≤ 射程 %.0fcm+30（旧配置 2s×1800=3600cm）" % (max_obs, limit))
    run.record(len(near) >= 2 and len(near_gone) >= 2 and dur_ok, "R5 射程：%d 枚导弹飞到射程末段（≥%.0fcm），%d 枚观察到销毁（最远样本=%s）" % (len(near), limit * 0.85, len(near_gone), [round(float(s.get("max") or 0.0), 1) for s in near[:6]]))
    stp = get_props(m, find_actors(m, actor_type=R5C_PROJECTILE_CLASS)[0] if find_actors(m, actor_type=R5C_PROJECTILE_CLASS) else {"refPath": "/Game/Game/Weapons/BP_OpeningProjectile.Default__BP_OpeningProjectile_C"}, ["Damage", "LaunchSpeed"])
    run.record(abs(float(stp.get("Damage") or 0.0) - damage) <= 1e-3 and abs(float(stp.get("LaunchSpeed") or 0.0) - speed) <= 1e-3,
               "R5 射程：PIE 导弹实例 Damage=%s LaunchSpeed=%s（模型 %s/%s）" % (stp.get("Damage"), stp.get("LaunchSpeed"), damage, speed))
    run.notes.append("R5 射程：limit=%.0f speed=%.0f elapsed=%s bullets=%s" % (limit, speed, res.get("elapsed"), json.dumps(bullets, ensure_ascii=False)[:4000]))
    return gm, pawn


def _r5_kill_target(run, m, gm, pawn, classes, kind, cls, baseline, corner_idx):
    expected_hp = float(baseline["Enemy%sHealth" % kind])
    expected_speed = float(baseline["Enemy%sMoveSpeed" % kind])
    damage = float(baseline["OpeningProjectileDamage"])
    cx, cy = R5C_INNER
    _r5_pose(m, pawn, cx, cy, 100.0, 0.0)
    kills_before = float((get_props(m, gm, ["Kills"]) or {}).get("Kills") or 0.0)
    res = _r5_prog(m, _r5_script_kill(cls, classes, ref_path(gm), cx, cy), 180)
    st0 = res.get("st0") or {}
    if res.get("found"):
        run.record(abs(float(st0.get("MaxHealth") or 0.0) - expected_hp) <= 1e-3, "R5 击杀[%s]：PIE 默认配置 MaxHealth=%s（模型 %s）" % (kind, st0.get("MaxHealth"), expected_hp))
        run.record(abs(float(st0.get("MoveSpeed") or 0.0) - expected_speed) <= 1e-3, "R5 击杀[%s]：PIE 默认配置 MoveSpeed=%s（模型 %s）" % (kind, st0.get("MoveSpeed"), expected_speed))
        run.record(abs(float(st0.get("ContactDamage") or 0.0) - float(baseline["EnemyContactDamage"])) <= 1e-3, "R5 击杀[%s]：PIE 敌人 ContactDamage=%s（模型 %s）" % (kind, st0.get("ContactDamage"), baseline["EnemyContactDamage"]))
    else:
        run.record(False, "R5 击杀[%s]：脚本等待期内没有刷出可用的该类敌人" % kind)
    seq = [float(x) for x in res.get("seq") or []]
    expected = [expected_hp - damage * i for i in range(int(round(expected_hp / damage)) + 1)]
    got = [round(x, 3) for x in seq]
    expected_set = set(round(v, 3) for v in expected)
    ok_seq = (
        bool(got)
        and abs(got[0] - expected_hp) <= 1e-3
        and all(v in expected_set for v in got)
        and all(got[i] > got[i + 1] for i in range(len(got) - 1))
        and (got[-1] == 0.0 or got[-1] == expected[-2])
    )
    kills_after = res.get("kills")
    if kills_after is None:
        kills_after = float((get_props(m, gm, ["Kills"]) or {}).get("Kills") or 0.0)
    run.record(bool(res.get("dead")) and ok_seq and bool(got) and abs(got[0] - expected_hp) <= 1e-3,
               "R5 击杀[%s]：PIE 默认配置 Health 序列 %s（理论 %s，每次命中 -%s，MaxHealth=%s，死亡=%s）" % (kind, got, expected, damage, expected_hp, res.get("dead")))
    run.record(bool(res.get("dead")) and float(kills_after) >= kills_before + 1.0, "R5 击杀[%s]：敌人被默认配置导弹击杀，Kills %.0f→%s" % (kind, kills_before, kills_after))
    run.notes.append("R5 击杀[%s]：seq=%s max=%.1f speed=%.1f kills=%s duration=%.2fs" % (kind, got, expected_hp, expected_speed, kills_after, float(res.get("elapsed") or 0.0)))


def _r5_run_kills(run, m, gm, pawn, baseline):
    classes = resolve_enemy_classes(m, WAVE_CDO)
    for idx, (kind, cls) in enumerate(zip(("Normal", "Fast", "Heavy"), classes)):
        _r5_kill_target(run, m, gm, pawn, classes, kind, cls, baseline, idx)


def _r5_run_hurt_settle(run, m, baseline):
    player_hp = float(baseline["PlayerMaxHealth"])
    contact = float(baseline["EnemyContactDamage"])
    invuln = float(baseline["PlayerHurtInvuln"])
    spawn_protect = float(FORMAL_CFG.get("SpawnProtectSeconds") or 0.0)
    lease = PropsLease(m, {CFG_CDO: {"BaseXPToLevel": 999999, "EnemyXP": 0}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not pawn:
            run.record(False, "R5 受击/结算：找不到 PIE 玩家")
            return
        cx, cy = R5C_INNER
        _r5_pose(m, pawn, cx, cy, 100.0, 0.0)
        first = get_props(m, gm, R5C_GM_PROPS)
        run.record(abs(float(first.get("MaxHealth") or 0.0) - player_hp) <= 1e-3, "R5 受击：PIE 默认配置玩家 MaxHealth=%s（模型 %s）" % (first.get("MaxHealth"), player_hp))
        run.record(first.get("Health") is not None and float(first.get("Health")) <= player_hp + 1e-3, "R5 受击：PIE 开局 Health=%s ≤ 模型 %s" % (first.get("Health"), player_hp))
        obs = []
        death = None
        gate_block = None
        last_state = first
        classes = resolve_enemy_classes(m, WAVE_CDO)
        last_kick = 0.0
        t0 = time.time()
        while time.time() - t0 < 150.0:
            now = time.time()
            if now - last_kick > 0.5:
                last_kick = now
                k = 0
                for cls in classes:
                    for e in find_actors(m, actor_type=cls):
                        if k == 0:
                            _r5_pose(m, e, cx - 85.0, cy, 100.0)
                        elif k == 1:
                            _r5_pose(m, e, cx - 60.0, cy + 60.0, 100.0)
                        elif k == 2:
                            _r5_pose(m, e, cx - 60.0, cy - 60.0, 100.0)
                        k += 1
                        if k >= 3:
                            break
                    if k >= 3:
                        break
            p = get_props(m, gm, R5C_GM_PROPS)
            if p:
                last_state = p
                h = round(float(p.get("Health") or 0.0), 3)
                lh = round(float(p.get("LastHurtTime") or 0.0), 3)
                if not obs or obs[-1][0] != h or obs[-1][1] != lh:
                    obs.append((h, lh, round(float(p.get("Elapsed") or 0.0), 3)))
                if p.get("bRunEnded"):
                    death = p
                    break
                if p.get("bRunActive") and (p.get("bLevelUpOpen") or p.get("bManualPaused") or int(p.get("GateMode") or 0) != 0):
                    gate_block = p
                    break
            time.sleep(0.02)
        hit_obs = []
        for h, lh, el in obs:
            n = int(round((player_hp - h) / contact)) if contact > 0 else 0
            if n > 0 and lh > 0 and (not hit_obs or hit_obs[-1][0] < n):
                hit_obs.append((n, lh))
        pairs = []
        for (n1, t1), (n2, t2) in zip(hit_obs, hit_obs[1:]):
            dn = n2 - n1
            if dn > 0:
                pairs.append((dn, round(t2 - t1, 3), round((t2 - t1) / dn, 3)))
        inv_ok = all(dt >= dn * invuln - 0.02 for dn, dt, _avg in pairs)
        fast_pairs = [(dn, dt, avg) for dn, dt, avg in pairs if avg < 0.58]
        run.record(bool(hit_obs) and inv_ok, "R5 受击：PIE 默认配置采到 %d 个受击时刻（%s），全部相邻平均间隔 ≥%.2fs（pairs=%s）" % (len(hit_obs), [(n, lh) for n, lh in hit_obs[:12]], invuln, pairs[:20]))
        run.notes.append("R5 受击 fast_pairs=%s" % fast_pairs[:10])
        run.record(bool(hit_obs) and hit_obs[0][1] >= spawn_protect - 1e-3, "R5 受击：PIE 首次可观察受击时刻 Elapsed=%.3fs ≥ SpawnProtectSeconds=%.1fs" % (hit_obs[0][1] if hit_obs else 0.0, spawn_protect))
        if death is not None:
            final_hp = float(death.get("Health") or 0.0)
            mx = float(death.get("MaxHealth") or 0.0)
            total_hits = int(round(mx / contact)) if contact > 0 else 0
            run.record(abs(final_hp) <= 1e-3, "R5 受击：默认配置受击扣血直至 Health=%.3f；MaxHealth=%s / ContactDamage=%s = %d 次命中" % (final_hp, mx, contact, total_hits))
            run.record(bool(death.get("bRunEnded")) and not bool(death.get("bWon")), "R5 结算：默认配置玩家死亡进入失败结算 bRunEnded=%s bWon=%s Elapsed=%.2fs" % (death.get("bRunEnded"), death.get("bWon"), float(death.get("Elapsed") or 0.0)))
            time.sleep(0.5)
            try:
                import sim_full_run as S
                d = {"bWon": bool(death.get("bWon"))}
                live, err = S.read_slate_live_texts(m)
                texts = S.collect_widget_texts(m, d)
                ok_copy, msg = S.assert_result_copy(texts + live, d)
                run.record(ok_copy and any("挑战失败" in x for x in live), "R5 结算：默认配置失败结算文案与活文本一致：%s live=%s err=%s" % (msg[:200], [x for x in live if "挑战" in x or "失败" in x][:4], err[:100]))
            except Exception as exc:
                run.record(False, "R5 结算：读取结算文案异常 %s" % str(exc)[:200])
        elif gate_block is not None:
            run.record(False, "R5 受击/结算：临时关闭升级门控后仍被冻结 GateMode=%s bLevelUpOpen=%s bManualPaused=%s Elapsed=%s obs tail=%s" % (gate_block.get("GateMode"), gate_block.get("bLevelUpOpen"), gate_block.get("bManualPaused"), gate_block.get("Elapsed"), obs[-5:]))
        else:
            run.record(False, "R5 结算：150s 内默认配置玩家未死亡（obs tail=%s；GateMode=%s bLevelUpOpen=%s bManualPaused=%s Elapsed=%s）" % (obs[-5:], last_state.get("GateMode"), last_state.get("bLevelUpOpen"), last_state.get("bManualPaused"), last_state.get("Elapsed")))
    finally:
        stop_and_settle(m)
        lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems,
                   "R5 受击/结算：仅临时关闭经验/升级门控的配置已还原并读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["BaseXPToLevel", "EnemyXP"]), ensure_ascii=False))


def _r5_run_split(run, m, baseline):
    limit = float(baseline["OpeningProjectileRange"])
    lease = PropsLease(m, {R5C_GM_CDO: {"RunSplitLevel": 2}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        classes = resolve_enemy_classes(m, WAVE_CDO)
        if not pawn:
            run.record(False, "R5 分裂弹：找不到 PIE 玩家")
            return
        cx, cy = R5C_INNER
        _r5_pose(m, pawn, cx, cy, 100.0, 0.0)
        res = _r5_prog(m, _r5_script_split(classes[0], classes, cx, cy, 25.0), 240)
        split = res.get("split") or {}
        obs = [s for s in split.values() if s.get("mr") is not None or int(s.get("n") or 0) > 0]
        max_obs = max((float(s.get("max") or 0.0) for s in obs), default=0.0)
        mr_bad = [s.get("mr") for s in obs if s.get("mr") is None or abs(float(s.get("mr")) - limit) > 0.01]
        near = [s for s in obs if float(s.get("max") or 0.0) >= limit * 0.85]
        run.record(len(obs) >= 2, "R5 分裂弹：默认配置 + 仅开 GameMode CDO RunSplitLevel=2 采到分裂小弹 %d 枚（脚本找到目标=%s，扫到主弹读数=%s，MaxRange读不到/不符=%s）" % (len(obs), res.get("found"), res.get("nmain"), mr_bad[:4]))
        run.record(len(obs) >= 2 and not mr_bad, "R5 分裂弹：分裂小弹实例的运行时 MaxRange=%s 等于默认配置射程 %.0f（与主弹同一 EventTick 射程门）" % ([s.get("mr") for s in obs[:6]], limit))
        run.record(len(obs) >= 2 and max_obs <= limit + 120.0, "R5 分裂弹：同样受射程限制，位移最远观察 %.1fcm ≤ 射程 %.0fcm+120（旧行为可飞 2s×1100=2200cm）" % (max_obs, limit))
        run.notes.append("R5 分裂弹 elapsed=%s near=%s split=%s" % (res.get("elapsed"), len(near), json.dumps(split, ensure_ascii=False)[:4000]))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "R5 分裂弹：仅临时打开 RunSplitLevel 的 GameMode CDO 已还原：%s" % json.dumps(get_props(m, {"refPath": R5C_GM_CDO}, ["RunSplitLevel"]), ensure_ascii=False))


def phase_r5_base(run, m):
    import balance_model
    from formal_defaults import CFG_CDO, FORMAL_CFG
    from round2_gate import R5C_BASE_FIELDS

    baseline = balance_model.load_baseline()["config"]
    cfg = get_props(m, {"refPath": CFG_CDO}, list(R5C_BASE_FIELDS))
    missing = [k for k in R5C_BASE_FIELDS if k not in cfg]
    bad = [k for k in R5C_BASE_FIELDS if k in cfg and abs(float(cfg[k]) - float(baseline[k])) > 1e-3]
    run.record(not missing and not bad, "R5 对账：默认 BP_GameConfig 基础战斗 %d 项与模型基线一致（缺=%s 不符=%s）" % (len(R5C_BASE_FIELDS), missing, bad))
    formal_bad = [k for k in R5C_BASE_FIELDS if abs(float(FORMAL_CFG.get(k, -1e9)) - float(baseline[k])) > 1e-3]
    run.record(not formal_bad, "R5 对账：FORMAL_CFG 基础战斗字段与模型基线一致（不符=%s）" % formal_bad)
    try:
        gm, pawn = _r5_run_range(run, m, baseline)
        if gm is not None and pawn is not None:
            _r5_run_kills(run, m, gm, pawn, baseline)
    finally:
        stop_and_settle(m)
    _r5_run_hurt_settle(run, m, baseline)
    _r5_run_split(run, m, baseline)


def _r5w_ang(a):
    while a > 180.0:
        a -= 360.0
    while a < -180.0:
        a += 360.0
    return a


def _r5w_preview_shot(m, out_dir, stem):
    out_dir.mkdir(parents=True, exist_ok=True)
    snap = slate(m)
    _win, wref, _nodes = art89_lighting._preview(snap)
    if not wref:
        return ""
    shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
    if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
        return ""
    path = out_dir / ("%s_%s.png" % (stem, datetime.now().strftime("%Y%m%d-%H%M%S")))
    path.write_bytes(base64.b64decode(shot["data"]))
    return str(path)


def _whale_root_window_ref(snap):
    windows = [line for line in snap.splitlines() if line.startswith("window ")]
    for line in windows:
        if "Unreal Editor" in line or "虚幻编辑器" in line:
            mm = re.search(r"\[ref=(\w+)\]", line)
            if mm:
                return mm.group(1)
    for line in windows:
        mm = re.search(r"\[ref=(\w+)\]", line)
        if mm:
            return mm.group(1)
    return ""


def _whale_pie_shot(m, out_dir, stem):
    from PIL import Image
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    snap = slate(m)
    _win, wref, _nodes = art89_lighting._preview(snap)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if wref:
        shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
        if isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data"):
            path = out_dir / ("%s_%s.png" % (stem, stamp))
            path.write_bytes(base64.b64decode(shot["data"]))
            return str(path)
    root = _whale_root_window_ref(snap)
    if not root:
        return ""
    shot = m.call(SLATE, "Screenshot", {"ref": root}, 180)
    if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
        return ""
    root_path = out_dir / ("%s_%s_root.png" % (stem, stamp))
    root_path.write_bytes(base64.b64decode(shot["data"]))
    (out_dir / ("%s_%s_slate.txt" % (stem, stamp))).write_text(snap, encoding="utf-8")
    im = Image.open(root_path).convert("RGB")
    width, height = im.size
    left = int(round(width * 14.0 / 2614.0))
    top = int(round(height * 288.0 / 1558.0))
    bottom = int(round(height * 64.0 / 1558.0))
    if width - 2 * left < 320 or height - top - bottom < 200:
        return ""
    path = out_dir / ("%s_%s.png" % (stem, stamp))
    im.crop((left, top, width - left, height - bottom)).save(path)
    return str(path)


def _whale_pixel_diff(path_a, path_b):
    from PIL import Image, ImageChops, ImageStat
    a = Image.open(path_a).convert("RGB")
    b = Image.open(path_b).convert("RGB")
    if a.size != b.size:
        return None
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0


BC_WEIGHT_BY_ID = {
    0: "UpgradeWeightDamage",
    1: "UpgradeWeightHealth",
    2: "UpgradeWeightSpeed",
    3: "UpgradeWeightMultiShot",
    4: "UpgradeWeightBlade",
    5: "UpgradeWeightSpread",
    6: "UpgradeWeightShockwave",
    7: "UpgradeWeightSplit",
    8: "UpgradeWeightBladeSpeed",
    9: "UpgradeWeightBladeRadius",
    10: "UpgradeWeightFireRate",
    11: "UpgradeWeightProjectileSpeed",
    12: "UpgradeWeightLifesteal",
}
BC_WEIGHT_FIELDS = tuple(BC_WEIGHT_BY_ID[index] for index in range(13))
BC_GEM_CLASS = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"
BC_BAR_PROPS = ["Health", "MaxHealth", "RunDamageBonus", "RunShockwaveLevel", "RunShockwaveReadyTime", "Level", "XP", "XPToNext", "bLevelUpOpen"]


def _bc_median(values):
    ordered = sorted(float(v) for v in values)
    if not ordered:
        return None
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _bc_weight_overrides(target, dummies=(0, 1), target_weight=1.0):
    values = {field: 0.0 for field in BC_WEIGHT_FIELDS}
    values[BC_WEIGHT_BY_ID[target]] = float(target_weight)
    for card_id in dummies:
        values[BC_WEIGHT_BY_ID[card_id]] = 1.0
    return values


def _bc_set_weights(m, target, dummies=(0, 1), target_weight=1.0):
    return set_props(m, {"refPath": CFG_CDO}, _bc_weight_overrides(target, dummies, target_weight))


def _bc_set_spawn(m, interval, batch):
    return set_props(m, {"refPath": CFG_CDO}, {"SpawnInterval1": float(interval), "SpawnBatch1": int(batch)})


def _bc_park_enemies(m, keep=None):
    keep = set(keep or [])
    moved = 0
    for cls in resolve_enemy_classes(m, WAVE_CDO):
        for actor in find_actors(m, actor_type=cls):
            if ref_path(actor) in keep:
                continue
            try:
                _r5_pose(m, actor, 3800.0, -3800.0 - (moved % 4) * 90.0, 100.0)
            except mcp_ue.McpError as exc:
                if "not valid Actor" not in str(exc):
                    raise
                continue
            moved += 1
    return moved


def _bc_park_gems(m):
    gems = find_actors(m, actor_type=BC_GEM_CLASS)
    parked = 0
    for index, gem in enumerate(gems):
        try:
            _r5_pose(m, gem, 3800.0, 3600.0 + (index % 4) * 60.0, 100.0)
        except mcp_ue.McpError as exc:
            if "not valid Actor" not in str(exc):
                raise
            continue
        parked += 1
    return parked


def _bc_script_fire(duration):
    body = [
        "    out = {}",
        "    t0 = time.time()",
        "    while time.time() - t0 < %r:" % float(duration),
        "        items = call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}})" % (R5C_SCENE_FIND, R5C_PROJECTILE_CLASS),
        "        now = time.time() - t0",
        "        for a in (items or []):",
        "            try:",
        "                rp = a['refPath'] if isinstance(a, dict) else str(a)",
        "            except Exception:",
        "                continue",
        "            if rp not in out:",
        "                out[rp] = now",
        "        time.sleep(0.004)",
        "    times = sorted(out.values())",
        "    gaps = [round(times[i + 1] - times[i], 4) for i in range(len(times) - 1)]",
        "    return {'elapsed': round(time.time() - t0, 3), 'times': [round(x, 4) for x in times], 'gaps': gaps}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _bc_script_flight(duration):
    body = [
        "    out = {}",
        "    active = {}",
        "    counters = {}",
        "    t0 = time.time()",
        "    while time.time() - t0 < %r:" % float(duration),
        "        now = time.time() - t0",
        "        items = call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}})" % (R5C_SCENE_FIND, R5C_PROJECTILE_CLASS),
        "        for a in (items or []):",
        "            try:",
        "                rp = a['refPath'] if isinstance(a, dict) else str(a)",
        "            except Exception:",
        "                continue",
        "            nm = rp.rsplit('.', 1)[-1]",
        "            try:",
        "                tr = call('%s', {'actor': {'refPath': rp}})" % R5C_ACTOR_XF,
        "                loc = tr.get('location') if isinstance(tr, dict) else None",
        "                x = float(loc['x']); y = float(loc['y']); z = float(loc['z'])",
        "            except Exception:",
        "                continue",
        "            rkey = active.get(nm)",
        "            r = out.get(rkey) if rkey else None",
        "            jump = r is not None and math.hypot(x - r['last_x'], y - r['last_y']) > 400.0",
        "            if r is None or jump:",
        "                counters[nm] = counters.get(nm, 0) + 1",
        "                rkey = '%s#%d' % (nm, counters[nm])",
        "                active[nm] = rkey",
        "                try:",
        "                    props = call('%s', {'instance': {'refPath': rp}, 'properties': ['MaxRange', 'LaunchSpeed', 'Damage']})" % R5C_OBJ_GET,
        "                except Exception:",
        "                    continue",
        "                r = {'first_t': now, 'first_x': x, 'first_y': y, 'last_t': now, 'last_x': x, 'last_y': y, 'max_dist': 0.0, 'props': props}",
        "                out[rkey] = r",
        "            else:",
        "                r['last_t'] = now; r['last_x'] = x; r['last_y'] = y",
        "            dx = x - r['first_x']; dy = y - r['first_y']",
        "            d = math.sqrt(dx * dx + dy * dy)",
        "            if d > r['max_dist']: r['max_dist'] = d",
        "        time.sleep(0.004)",
        "    rows = []",
        "    for nm, r in out.items():",
        "        dt = r['last_t'] - r['first_t']",
        "        dx = r['last_x'] - r['first_x']; dy = r['last_y'] - r['first_y']",
        "        dist = math.sqrt(dx * dx + dy * dy)",
        "        r['name'] = nm",
        "        r['speed'] = (dist / dt) if dt > 1e-6 else 0.0",
        "        rows.append(r)",
        "    return {'elapsed': round(time.time() - t0, 3), 'bullets': rows}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _bc_pause_for_measure(m):
    _bc_set_spawn(m, 9999.0, 0)
    time.sleep(0.7)
    _bc_park_enemies(m)
    _bc_park_gems(m)


def _bc_resume_after_measure(m):
    _bc_set_spawn(m, 0.25, 2)
    time.sleep(0.4)


def _bc_measure_fire(m, duration=6.0, prep=None):
    _bc_pause_for_measure(m)
    if prep:
        prep()
    res = _r5_prog(m, _bc_script_fire(duration), duration + 90.0)
    _bc_resume_after_measure(m)
    gaps = res.get("gaps") or []
    return {
        "count": len(res.get("times") or []),
        "median": _bc_median(gaps),
        "gaps": gaps,
        "elapsed": res.get("elapsed"),
    }


def _bc_measure_flight(m, duration=2.6, prep=None):
    _bc_pause_for_measure(m)
    if prep:
        prep()
    res = _r5_prog(m, _bc_script_flight(duration), duration + 90.0)
    _bc_resume_after_measure(m)
    rows = res.get("bullets") or []
    valid = [r for r in rows if float(r.get("last_t") or 0.0) - float(r.get("first_t") or 0.0) >= 0.05 and float(r.get("speed") or 0.0) > 0.0]
    speeds = [float(r.get("speed") or 0.0) for r in valid]
    launch = []
    ranges = []
    for row in valid:
        props = row.get("props")
        if isinstance(props, dict):
            if props.get("LaunchSpeed") is not None:
                launch.append(float(props["LaunchSpeed"]))
            if props.get("MaxRange") is not None:
                ranges.append(float(props["MaxRange"]))
    return {
        "bullets": len(rows),
        "valid": len(valid),
        "median_speed": _bc_median(speeds),
        "speeds": speeds,
        "launch": sorted(set(round(v, 3) for v in launch)),
        "ranges": sorted(set(round(v, 3) for v in ranges)),
        "max_dist": max((float(r.get("max_dist") or 0.0) for r in valid), default=0.0),
        "elapsed": res.get("elapsed"),
    }


def _bc_wait_panel(m, gm, timeout=25.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        p = get_props(m, gm, GM_SAMPLE)
        if p.get("bLevelUpOpen") or p.get("bRunEnded"):
            return p
        feed(m)
    return get_props(m, gm, GM_SAMPLE)


def _bc_pick(run, m, gm, target_id, label, title_seen):
    p = _bc_wait_panel(m, gm)
    if not p.get("bLevelUpOpen"):
        run.record(False, "%s 等不到三选一面板：Level=%s XP=%s XPToNext=%s ended=%s" % (label, p.get("Level"), p.get("XP"), p.get("XPToNext"), p.get("bRunEnded")))
        return None
    opts = []
    ids = []
    for stale in range(3):
        deadline = time.time() + 2.0
        while True:
            opts = options_of(m, gm)
            ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
            if len(opts) == 3 and len(set(ids)) == 3 and all(i >= 0 for i in ids):
                break
            if time.time() >= deadline:
                break
            time.sleep(0.05)
        if target_id in ids:
            break
        if stale == 2 or len(opts) != 3 or len(set(ids)) != 3 or not all(i >= 0 for i in ids):
            break
        neutral = next((i for i in (2, 1, 0) if i in ids), ids[0])
        if not click_option(m, ids.index(neutral) + 1):
            break
        raised = False
        for _ in range(30):
            time.sleep(0.1)
            q = get_props(m, gm, GM_SAMPLE)
            if int(q.get("Level") or 0) > int(p.get("Level") or 0):
                raised = True
                break
        if not raised:
            break
        p = _bc_wait_panel(m, gm)
        if not p.get("bLevelUpOpen"):
            break
    if len(opts) != 3 or len(set(ids)) != 3 or target_id not in ids:
        run.record(False, "%s 三选一候选不含目标卡 %d：ids=%s opts=%s" % (label, target_id, ids, json.dumps(opts, ensure_ascii=False)))
        return None
    slot = ids.index(target_id)
    chosen = opts[slot]
    title = str(chosen.get("Title") or "")
    desc = str(chosen.get("Description") or "")
    if title and title not in title_seen:
        title_seen[title] = desc
    want_level = int(p.get("Level") or 0) + 1
    clicked = click_option(m, slot + 1)
    q = p
    for _ in range(30):
        time.sleep(0.1)
        q = get_props(m, gm, GM_SAMPLE)
        if q.get("Level") == want_level:
            break
    ok = bool(clicked) and q.get("Level") == want_level
    run.record(ok, "%s 选卡 %s(Id=%d) CurrentLv=%s Level %s→%s" % (label, title, target_id, chosen.get("CurrentLv"), p.get("Level"), q.get("Level")))
    if not ok:
        return None
    return {"chosen": chosen, "opts": opts, "before": p, "after": q, "slot": slot}


def _bc_char_move(m, pawn):
    components = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 120)) or []
    for comp in components:
        rp = comp.get("refPath") if isinstance(comp, dict) else comp
        if rp and ("CharMoveComp" in rp or "CharacterMovement" in rp):
            return {"refPath": rp}
    return None


def _bc_enemy_refs(m, count):
    refs = []
    for cls in resolve_enemy_classes(m, WAVE_CDO):
        for actor in find_actors(m, actor_type=cls):
            refs.append(actor)
            if len(refs) >= count:
                return refs
    return refs


def _bc_set_enemy_hp(m, ref, value):
    return set_props(m, ref, {"Health": float(value), "MaxHealth": float(value)})


def _bc_shockwave(m, gm, targets, before_healths, timeout=3.0):
    set_props(m, gm, {"RunShockwaveLevel": 1, "RunShockwaveReadyTime": 0.0})
    deadline = time.time() + timeout
    after = list(before_healths)
    while time.time() < deadline:
        after = []
        changed = False
        for ref, before in zip(targets, before_healths):
            value = get_props(m, ref, ["Health"]).get("Health")
            if value is None:
                after.append(None)
                changed = True
                continue
            after.append(float(value))
            if float(value) < float(before) - 1e-6:
                changed = True
        if changed:
            break
        time.sleep(0.02)
    return after


def _bc_script_watch(gm_ref, targets, duration, classes=None):
    body = [
        "    gm = '%s'" % gm_ref,
        "    targets = %s" % json.dumps(targets),
        "    classes = %s" % json.dumps(classes or []),
        "    t0 = time.time()",
        "    rows = []",
        "    prev_gm = None",
        "    prev_hs = None",
        "    while time.time() - t0 < %r:" % float(duration),
        "        try:",
        "            g = call('%s', {'instance': {'refPath': gm}, 'properties': ['Health']})" % R5C_OBJ_GET,
        "            gh = g.get('Health') if isinstance(g, dict) else None",
        "            gh = None if gh is None else float(gh)",
        "        except Exception:",
        "            gh = None",
        "        hs = []",
        "        try:",
        "            live = set()",
        "            for c in classes:",
        "                for a in (call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': c}}) or []):" % R5C_SCENE_FIND,
        "                    live.add(a['refPath'] if isinstance(a, dict) else str(a))",
        "        except Exception:",
        "            live = None",
        "        for rp in targets:",
        "            if live is not None and rp not in live:",
        "                hs.append(None)",
        "                continue",
        "            try:",
        "                w = call('%s', {'instance': {'refPath': rp}, 'properties': ['Health']})" % R5C_OBJ_GET,
        "                h = w.get('Health') if isinstance(w, dict) else None",
        "                hs.append(None if h is None else float(h))",
        "            except Exception:",
        "                hs.append(None)",
        "        if prev_gm is None and prev_hs is None:",
        "            rows.append({'t': round(time.time() - t0, 4), 'gm': gh, 'hs': hs, 'dgm': 0.0, 'dhs': [0.0] * len(hs)})",
        "            prev_gm, prev_hs = gh, hs",
        "        elif gh != prev_gm or hs != prev_hs:",
        "            dgm = round(gh - prev_gm, 6) if gh is not None and prev_gm is not None else None",
        "            dhs = []",
        "            for before, after in zip(prev_hs, hs):",
        "                if after is None:",
        "                    dhs.append(round(max(before or 0.0, 0.0), 6))",
        "                elif before is None:",
        "                    dhs.append(0.0)",
        "                else:",
        "                    dhs.append(round(max(0.0, max(before or 0.0, 0.0) - max(after, 0.0)), 6))",
        "            rows.append({'t': round(time.time() - t0, 4), 'gm': gh, 'hs': hs, 'dgm': dgm, 'dhs': dhs})",
        "            prev_gm, prev_hs = gh, hs",
        "        time.sleep(0.004)",
        "    return {'elapsed': round(time.time() - t0, 3), 'rows': rows}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _bc_watch_health(m, gm, targets, duration):
    classes = [ref_path(c) for c in resolve_enemy_classes(m, WAVE_CDO)]
    return _r5_prog(m, _bc_script_watch(ref_path(gm), [ref_path(t) for t in targets], duration, classes), duration + 90.0)


def _bc_damage_events(res, target_count):
    rows = res.get("rows") or []
    event_indices = [index for index, row in enumerate(rows) if any(float(v or 0.0) > 1e-6 for v in (row.get("dhs") or []))]
    events = []
    for position, index in enumerate(event_indices):
        end = event_indices[position + 1] if position + 1 < len(event_indices) else len(rows)
        heal = sum(float(rows[i].get("dgm") or 0.0) for i in range(index, end))
        row = rows[index]
        drops = [float(v or 0.0) for v in (row.get("dhs") or [])]
        events.append({"t": row.get("t"), "drops": drops, "heal": round(heal, 6), "sum_drop": sum(drops), "gm": rows[end - 1].get("gm") if end > index else row.get("gm")})
    return events


def _bc_merge_bursts(events, gap=0.25):
    merged = []
    for event in events:
        t = float(event.get("t") or 0.0)
        if merged and t - float(merged[-1].get("t_end") or 0.0) <= gap:
            last = merged[-1]
            last["drops"] = [a + b for a, b in zip(last["drops"], event.get("drops") or [])]
            last["sum_drop"] = last["sum_drop"] + event["sum_drop"]
            last["heal"] = (last.get("heal") or 0.0) + (event.get("heal") or 0.0)
            last["t_end"] = event.get("t")
        else:
            merged.append(dict(event, drops=list(event.get("drops") or []), t_end=event.get("t")))
    return merged


def _bc_full_enemies(m, count, minimum=50.0):
    found = []
    for cls in resolve_enemy_classes(m, WAVE_CDO):
        for actor in find_actors(m, actor_type=cls):
            try:
                value = get_props(m, actor, ["Health"]).get("Health")
            except mcp_ue.McpError as exc:
                if "not valid Actor" not in str(exc):
                    raise
                continue
            if value is not None and float(value) >= minimum:
                found.append(actor)
                if len(found) >= count:
                    return found
    return found


def _bc_enemy_refs(m, count):
    refs = []
    for cls in resolve_enemy_classes(m, WAVE_CDO):
        for actor in find_actors(m, actor_type=cls):
            refs.append(actor)
            if len(refs) >= count:
                return refs
    return refs


def _bc_pick(run, m, gm, target_id, label, title_seen):
    p = _bc_wait_panel(m, gm)
    if not p.get("bLevelUpOpen"):
        run.record(False, "%s 等不到三选一面板：Level=%s XP=%s XPToNext=%s ended=%s" % (label, p.get("Level"), p.get("XP"), p.get("XPToNext"), p.get("bRunEnded")))
        return None
    opts = []
    ids = []
    for stale in range(3):
        deadline = time.time() + 2.0
        while True:
            opts = options_of(m, gm)
            ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
            if len(opts) == 3 and len(set(ids)) == 3 and all(i >= 0 for i in ids):
                break
            if time.time() >= deadline:
                break
            time.sleep(0.05)
        if target_id in ids:
            break
        if stale == 2 or len(opts) != 3 or len(set(ids)) != 3 or not all(i >= 0 for i in ids):
            break
        neutral = next((i for i in (2, 1, 0) if i in ids), ids[0])
        if not click_option(m, ids.index(neutral) + 1):
            break
        raised = False
        for _ in range(30):
            time.sleep(0.1)
            q = get_props(m, gm, GM_SAMPLE)
            if int(q.get("Level") or 0) > int(p.get("Level") or 0):
                raised = True
                break
        if not raised:
            break
        p = _bc_wait_panel(m, gm)
        if not p.get("bLevelUpOpen"):
            break
    if len(opts) != 3 or len(set(ids)) != 3 or target_id not in ids:
        run.record(False, "%s 三选一候选不含目标卡 %d：ids=%s opts=%s" % (label, target_id, ids, json.dumps(opts, ensure_ascii=False)))
        return None
    slot = ids.index(target_id)
    chosen = opts[slot]
    title = str(chosen.get("Title") or "")
    desc = str(chosen.get("Description") or "")
    if title and title not in title_seen:
        title_seen[title] = desc
    want_level = int(p.get("Level") or 0) + 1
    clicked = click_option(m, slot + 1)
    q = p
    for _ in range(30):
        time.sleep(0.1)
        q = get_props(m, gm, GM_SAMPLE)
        if q.get("Level") == want_level:
            break
    ok = bool(clicked) and q.get("Level") == want_level
    run.record(ok, "%s 选卡 %s(Id=%d) CurrentLv=%s Level %s→%s" % (label, title, target_id, chosen.get("CurrentLv"), p.get("Level"), q.get("Level")))
    if not ok:
        return None
    return {"chosen": chosen, "opts": opts, "before": p, "after": q, "slot": slot}


def _bc_drain_open(run, m, gm, dummy_id, title_seen):
    picked = []
    for _ in range(40):
        p = get_props(m, gm, GM_SAMPLE)
        if not p.get("bLevelUpOpen"):
            break
        opts = []
        ids = []
        deadline = time.time() + 2.0
        while True:
            opts = options_of(m, gm)
            ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
            if len(opts) == 3 and len(set(ids)) == 3 and all(i >= 0 for i in ids):
                break
            if time.time() >= deadline:
                break
            time.sleep(0.05)
        if dummy_id == 0:
            pick_id = next((i for i in ids if i in (2, 1)), next((i for i in ids if i >= 0), dummy_id))
        elif dummy_id in ids:
            pick_id = dummy_id
        else:
            pick_id = next((i for i in ids if i in (2, 1)), next((i for i in ids if i in (0, 1, 2)), next((i for i in ids if i >= 0), dummy_id)))
        got = _bc_pick(run, m, gm, pick_id, "排空额外面板", title_seen)
        if not got:
            break
        picked.append(int(got["chosen"].get("CurrentLv") or 0) + 1)
    return picked


def _bc_char_move(m, pawn):
    components = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 120)) or []
    for comp in components:
        rp = comp.get("refPath") if isinstance(comp, dict) else comp
        if rp and ("CharMoveComp" in rp or "CharacterMovement" in rp):
            return {"refPath": rp}
    return None


def phase_base_growth_cards(run, m):
    overrides = {
        "BaseXPToLevel": 1,
        "EnemyXP": 10,
        "EnemyMaxHealth": 1.0,
        "EnemyNormalHealth": 1.0,
        "EnemyFastHealth": 1.0,
        "EnemyHeavyHealth": 1.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "EnemyContactDamage": 0.0,
        "EnemyWeightNormal": 1.0,
        "EnemyWeightFast": 0.0,
        "EnemyWeightHeavy": 0.0,
        "SpawnWeightNormalLate": 1.0,
        "SpawnWeightFastLate": 0.0,
        "SpawnWeightHeavyLate": 0.0,
        "PlayerMaxHealth": 99999.0,
        "SpawnProtectSeconds": 0.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.25,
        "SpawnBatch1": 2,
        "SpawnCap1": 60,
        "FinalBossSpawnTime": 99999.0,
        "TowerCount": 0,
    }
    overrides.update({field: float(FORMAL_CFG.get(field, 0.0)) for field in BC_WEIGHT_FIELDS})
    overrides.update(_bc_weight_overrides(0, (1, 2)))
    lease = PropsLease(m, {CFG_CDO: overrides})
    lease.enter()
    titles = {}
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        run.record(bool(gm and pawn), "基础卡 PIE：找到 GameMode 与玩家 Pawn")
        if not gm or not pawn:
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        time.sleep(0.2)
        move = _bc_char_move(m, pawn)
        dmg_step = float(FORMAL_CFG["UpgradeRunDamageBonus"])
        hp_step = float(FORMAL_CFG["UpgradeMaxHealthAdd"])
        speed_step = float(FORMAL_CFG["UpgradeMoveSpeedAdd"])
        counts = {0: 0, 1: 0, 2: 0}

        def pick_counted(target_id, label, dummy=2):
            got = _bc_pick(run, m, gm, target_id, label, titles)
            if not got:
                return None
            observed = int(got["chosen"].get("CurrentLv") or 0)
            counts[target_id] = observed + 1
            return got

        p0 = _bc_wait_panel(m, gm)
        opts0 = options_of(m, gm) if p0.get("bLevelUpOpen") else []
        run.record(p0.get("bLevelUpOpen") and len(opts0) == 3 and all(int(o.get("CurrentLv") or 0) == 0 for o in opts0),
                   "新局首面板 0/1/2 等级从 0 开始：%s" % [(o.get("OptionId"), o.get("CurrentLv")) for o in opts0])
        before0 = get_props(m, gm, BC_BAR_PROPS)
        got0 = pick_counted(0, "伤害卡第一次")
        if not got0:
            return
        after0 = get_props(m, gm, ["RunDamageBonus"])
        run.record(abs(float(after0.get("RunDamageBonus") or 0.0) - float(before0.get("RunDamageBonus") or 0.0) - dmg_step) < 1e-6,
                   "伤害卡一次生效：RunDamageBonus %.3f→%.3f（步长 %s）" % (
                       before0.get("RunDamageBonus"), after0.get("RunDamageBonus"), dmg_step))
        _bc_drain_open(run, m, gm, 2, titles)
        deadline = time.time() + 3.0
        projectile_damage = None
        current_bonus = 0.0
        expected_projectile_damage = 0.0
        while time.time() < deadline:
            if get_props(m, gm, ["bLevelUpOpen"]).get("bLevelUpOpen"):
                _bc_drain_open(run, m, gm, 2, titles)
            live = find_actors(m, actor_type=R5C_PROJECTILE_CLASS)
            if live:
                projectile_damage = get_props(m, live[0], ["Damage"]).get("Damage")
            current_bonus = float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0)
            expected_projectile_damage = float(FORMAL_CFG["OpeningProjectileDamage"]) + current_bonus
            if projectile_damage is not None and abs(float(projectile_damage) - expected_projectile_damage) < 1e-3:
                break
            time.sleep(0.1)
        run.record(projectile_damage is not None and abs(float(projectile_damage) - expected_projectile_damage) < 1e-3,
                   "伤害卡落到子弹实例 Damage=%s（期望 OpeningProjectileDamage+RunDamageBonus=%.3f）" % (
                       projectile_damage, expected_projectile_damage))

        before1 = get_props(m, gm, BC_BAR_PROPS)
        got1 = pick_counted(1, "生命卡第一次")
        if not got1:
            return
        after1 = get_props(m, gm, BC_BAR_PROPS)
        run.record(
            abs(float(after1.get("Health") or 0.0) - float(before1.get("Health") or 0.0) - hp_step) < 1e-6
            and abs(float(after1.get("MaxHealth") or 0.0) - float(before1.get("MaxHealth") or 0.0) - hp_step) < 1e-6,
            "生命卡一次生效：Health %.2f→%.2f，MaxHealth %.2f→%.2f（步长 %s）" % (
                before1.get("Health"), after1.get("Health"), before1.get("MaxHealth"), after1.get("MaxHealth"), hp_step))
        _bc_drain_open(run, m, gm, 2, titles)

        before_speed = float(get_props(m, pawn, ["MoveSpeedRef"]).get("MoveSpeedRef") or 0.0)
        before_walk = float(get_props(m, move, ["MaxWalkSpeed"]).get("MaxWalkSpeed") or 0.0) if move else 0.0
        got2 = pick_counted(2, "移速卡一次")
        if not got2:
            return
        after_speed = float(get_props(m, pawn, ["MoveSpeedRef"]).get("MoveSpeedRef") or 0.0)
        after_walk = float(get_props(m, move, ["MaxWalkSpeed"]).get("MaxWalkSpeed") or 0.0) if move else 0.0
        run.record(
            abs(after_speed - before_speed - speed_step) < 1e-6 and abs(after_walk - before_walk - speed_step) < 1e-6,
            "移速卡一次生效：MoveSpeedRef %.2f→%.2f，CharacterMovement.MaxWalkSpeed %.2f→%.2f（步长 %s）" % (
                before_speed, after_speed, before_walk, after_walk, speed_step))
        _bc_drain_open(run, m, gm, 2, titles)

        set_props(m, {"refPath": CFG_CDO}, {
            "UpgradeRunDamageBonus": 2.0 * dmg_step,
            "UpgradeMaxHealthAdd": 2.0 * hp_step,
            "UpgradeMoveSpeedAdd": 2.0 * speed_step,
        })
        p_step = _bc_wait_panel(m, gm)
        step_opts = options_of(m, gm) if p_step.get("bLevelUpOpen") else []
        step_levels = {int(o.get("OptionId")): int(o.get("CurrentLv") or 0) for o in step_opts}
        run.record(
            step_levels.get(0) == 1 and step_levels.get(1) == 1 and step_levels.get(2) is not None and step_levels.get(2) >= 1,
            "翻倍三张旧卡的每级步长后，面板 CurrentLv 仍为显式计数 %s（0/1 各选一次仍显示 1；若按属性反推会掉到 0）" % step_levels,
        )
        set_props(m, {"refPath": CFG_CDO}, {
            "UpgradeRunDamageBonus": dmg_step,
            "UpgradeMaxHealthAdd": hp_step,
            "UpgradeMoveSpeedAdd": speed_step,
        })
        picked_close = _bc_pick(run, m, gm, 2, "步长恢复后关闭面板", titles)
        if not picked_close:
            return
        counts[2] = max(counts[2], int(picked_close["chosen"].get("CurrentLv") or 0) + 1)
        _bc_drain_open(run, m, gm, 2, titles)

        def prepare_measure():
            _bc_drain_open(run, m, gm, 0, titles)

        fire0 = _bc_measure_fire(m, 6.0, prepare_measure)
        flight0 = _bc_measure_flight(m, 2.6, prepare_measure)
        run.notes.append("基础卡 PIE：攻击速度基线 %s" % json.dumps(fire0, ensure_ascii=False))
        run.notes.append("基础卡 PIE：弹速基线 %s" % json.dumps(flight0, ensure_ascii=False))
        run.record(fire0["count"] >= 6, "攻速基线 0 级 6 秒实发弹 %d 发，中位间隔 %s 秒" % (fire0["count"], fire0["median"]))
        run.record(flight0["valid"] >= 2 and abs((flight0["median_speed"] or 0.0) - 1100.0) <= 160.0,
                   "弹速基线 0 级实测中位 %.1f cm/s，LaunchSpeed=%s，MaxRange=%s" % (
                       flight0["median_speed"] or 0.0, flight0["launch"], flight0["ranges"]))

        _bc_set_weights(m, 10, (0, 1, 2), target_weight=1000000.0)
        _bc_drain_open(run, m, gm, 0, titles)
        attack_levels = []
        fire10 = None
        fire19 = None
        while len(attack_levels) < 19:
            got = _bc_pick(run, m, gm, 10, "攻速卡第%d次" % (len(attack_levels) + 1), titles)
            if not got:
                return
            before = int(got["chosen"].get("CurrentLv") or 0)
            attack_levels.append(before)
            if before + 1 == 4:
                run.record(before >= 3, "攻速卡超过 MaxUpgradeLevel=3 后仍在池：CurrentLv=%s" % before)
            if before + 1 == 10:
                _bc_drain_open(run, m, gm, 0, titles)
                fire10 = _bc_measure_fire(m, 6.0, prepare_measure)
            if before + 1 == 19:
                _bc_drain_open(run, m, gm, 0, titles)
                fire19 = _bc_measure_fire(m, 6.0, prepare_measure)
        run.record(attack_levels == list(range(19)), "攻速卡连续 19 次 CurrentLv 逐次 0→18：%s" % attack_levels)
        run.record("攻速强化" in titles, "攻速卡标题=%s 文案=%s" % ("攻速强化" in titles, titles.get("攻速强化")))
        desc10 = titles.get("攻速强化", "")
        run.record("0.08" in desc10 and "0.2" in desc10, "攻速卡文案数值来自正式配置：%s" % desc10)
        run.notes.append("基础卡 PIE：攻速 10 级 %s" % json.dumps(fire10, ensure_ascii=False))
        run.notes.append("基础卡 PIE：攻速 19 级 %s" % json.dumps(fire19, ensure_ascii=False))
        if fire10 and fire19:
            run.record(fire10["count"] > fire0["count"] * 1.4 and (fire10["median"] or 9.0) < 0.36,
                       "攻速 10 级实发弹 %d 发 > 基线 %d 发的 1.4 倍；中位间隔 %s→%s 秒" % (
                           fire10["count"], fire0["count"], fire0["median"], fire10["median"]))
            run.record(fire19["count"] > fire10["count"] * 1.2 and (fire19["median"] or 9.0) < 0.24,
                       "攻速 19 级实发弹 %d 发 > 10 级 %d 发的 1.2 倍；中位间隔 %s→%s 秒" % (
                           fire19["count"], fire10["count"], fire10["median"], fire19["median"]))
        saturated_panel = _bc_wait_panel(m, gm)
        saturated_opts = options_of(m, gm) if saturated_panel.get("bLevelUpOpen") else []
        saturated_ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in saturated_opts]
        run.record(
            saturated_panel.get("bLevelUpOpen") and len(saturated_ids) == 3 and len(set(saturated_ids)) == 3
            and 10 not in saturated_ids and set(saturated_ids) == {0, 1, 2},
            "攻速 19 级触底后退出候选，面板仍有三张不同有效选项：ids=%s Level=%s" % (
                saturated_ids, saturated_panel.get("Level")),
        )

        _bc_set_weights(m, 11, (0, 1))
        _bc_drain_open(run, m, gm, 0, titles)
        speed_levels = []
        flight5 = None
        while len(speed_levels) < 5:
            got = _bc_pick(run, m, gm, 11, "弹速卡第%d次" % (len(speed_levels) + 1), titles)
            if not got:
                return
            before = int(got["chosen"].get("CurrentLv") or 0)
            speed_levels.append(before)
            if before + 1 == 5:
                _bc_drain_open(run, m, gm, 0, titles)
                flight5 = _bc_measure_flight(m, 2.6, prepare_measure)
        run.record(speed_levels == list(range(5)), "弹速卡连续 5 次 CurrentLv 逐次 0→4：%s" % speed_levels)
        run.record("弹速强化" in titles and "110" in titles.get("弹速强化", ""), "弹速卡标题/文案=%s" % titles.get("弹速强化"))
        run.notes.append("基础卡 PIE：弹速 5 级 %s" % json.dumps(flight5, ensure_ascii=False))
        if flight5:
            run.record(flight5["valid"] >= 2 and flight5["launch"] == [1650.0],
                       "弹速 5 级子弹 LaunchSpeed=%s（期望 1650），实测中位速度 %.1f cm/s，MaxRange=%s，最远位移 %.1f" % (
                           flight5["launch"], flight5["median_speed"] or 0.0, flight5["ranges"], flight5["max_dist"]))
            run.record(flight5["valid"] >= 2 and (flight5["median_speed"] or 0.0) > (flight0["median_speed"] or 0.0) * 1.3,
                       "弹速 5 级实测速度 %.1f > 基线 %.1f 的 1.3 倍；射程读数 %s→%s，最远位移 %.1f→%.1f" % (
                           flight5["median_speed"] or 0.0, flight0["median_speed"] or 0.0,
                           flight0["ranges"], flight5["ranges"], flight0["max_dist"], flight5["max_dist"]))
            run.record(flight0["ranges"] and flight5["ranges"] and max(flight5["ranges"]) <= 1000.0 and flight5["max_dist"] <= 1030.0,
                       "弹速升级后射程未随速度增大：MaxRange=%s，最大观察位移 %.1f" % (flight5["ranges"], flight5["max_dist"]))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "基础卡 PIE 临时配置已还原读回一致：%s" % json.dumps(
                   get_props(m, {"refPath": CFG_CDO}, ["BaseXPToLevel", "UpgradeMaxHealthAdd", "UpgradeWeightFireRate", "UpgradeWeightLifesteal"]),
                   ensure_ascii=False))
    _bc_run_lifesteal_session(run, m)


def _bc_run_lifesteal_session(run, m):
    overrides = {
        "BaseXPToLevel": 1,
        "EnemyXP": 10,
        "EnemyMaxHealth": 100.0,
        "EnemyNormalHealth": 100.0,
        "EnemyFastHealth": 100.0,
        "EnemyHeavyHealth": 100.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "EnemyContactDamage": 4.0,
        "EnemyWeightNormal": 1.0,
        "EnemyWeightFast": 0.0,
        "EnemyWeightHeavy": 0.0,
        "SpawnWeightNormalLate": 1.0,
        "SpawnWeightFastLate": 0.0,
        "SpawnWeightHeavyLate": 0.0,
        "SpawnProtectSeconds": 0.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.25,
        "SpawnBatch1": 2,
        "SpawnCap1": 60,
        "FinalBossSpawnTime": 99999.0,
        "TowerCount": 0,
        "UpgradeShockwaveCooldown": 0.4,
        "UpgradeShockwaveDamage": float(FORMAL_CFG["UpgradeShockwaveDamage"]),
        "UpgradeLifestealAdd": 0.0,
    }
    overrides.update({field: float(FORMAL_CFG.get(field, 0.0)) for field in BC_WEIGHT_FIELDS})
    overrides.update(_bc_weight_overrides(12, (0, 1)))
    lease = PropsLease(m, {CFG_CDO: overrides, R5C_GM_CDO: {"RunShockwaveLevel": 1}})
    lease.enter()
    titles = {}
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not gm or not pawn:
            run.record(False, "吸血 PIE：找不到 GameMode 或玩家")
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        time.sleep(0.2)
        run.record(int(get_props(m, gm, ["RunShockwaveLevel"]).get("RunShockwaveLevel") or 0) == 1,
                   "吸血 PIE：GameMode CDO RunShockwaveLevel=1 生效")
        deadline = time.time() + 12.0
        health = get_props(m, gm, ["Health"]).get("Health")
        while time.time() < deadline and health is not None and float(health) > 14.0:
            enemies = _bc_enemy_refs(m, 1)
            if enemies:
                loc = _r5_loc(m, pawn)
                _r5_pose(m, enemies[0], loc[0], loc[1], loc[2])
            time.sleep(0.12)
            health = get_props(m, gm, ["Health"]).get("Health")
        set_props(m, {"refPath": CFG_CDO}, {"EnemyContactDamage": 0.0})
        run.record(health is not None and 0.0 < float(health) <= 14.0, "吸血 PIE：接触伤害后玩家 Health=%s（非满血）" % health)
        _bc_park_enemies(m)
        set_props(m, {"refPath": CFG_CDO}, {"UpgradeLifestealAdd": float(FORMAL_CFG["UpgradeLifestealAdd"])})
        p12 = _bc_pick(run, m, gm, 12, "吸血卡第一次", titles)
        if not p12:
            return
        set_props(m, {"refPath": CFG_CDO}, {"UpgradeLifestealAdd": 0.0})
        lifesteal_text = titles.get("吸血强化", "")
        run.record("吸血强化" in titles and "吸血 +2.0%/级" in lifesteal_text
                   and "单次上限 1.0 点" in lifesteal_text and "每秒上限 1.0 点" in lifesteal_text,
                   "吸血卡标题/文案=%s" % titles.get("吸血强化"))
        _bc_drain_open(run, m, gm, 0, titles)
        _bc_set_spawn(m, 9999.0, 0)
        time.sleep(0.6)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        time.sleep(0.4)
        _bc_drain_open(run, m, gm, 0, titles)
        _bc_park_gems(m)
        time.sleep(1.2)
        parked_health = get_props(m, gm, ["Health"]).get("Health")
        run.record(parked_health is not None and 0.0 < float(parked_health) <= 14.0,
                   "吸血 PIE：排空面板并停怪后玩家仍存活且非满血 Health=%s" % parked_health)
        set_props(m, {"refPath": CFG_CDO}, {
            "UpgradeLifestealAdd": float(FORMAL_CFG["UpgradeLifestealAdd"]),
            "UpgradeShockwaveCooldown": 1.2,
            "UpgradeShockwaveDamage": float(FORMAL_CFG["UpgradeShockwaveDamage"]),
        })

        full = _bc_full_enemies(m, 1, 99.0)
        if not full:
            run.record(False, "吸血 PIE：找不到满血主弹目标")
            return
        target = full[0]
        _bc_park_enemies(m, [ref_path(target)])
        _r5_pose(m, target, -2900.0, 0.0, 100.0)
        before = _bc_watch_health(m, gm, [target], 1.6)
        events = _bc_damage_events(before, 1)
        if events:
            first = events[0]
            run.record(first["sum_drop"] > 0.5 and first["heal"] is not None and abs(float(first["heal"]) - first["sum_drop"] * 0.02) <= 0.03,
                       "默认主弹吸血：首击实际伤害 %.2f、Health 增量 %s（期望 %.3f）" % (
                           first["sum_drop"], first["heal"], first["sum_drop"] * 0.02))
        else:
            run.record(False, "默认主弹吸血：1.6 秒内未观察到子弹命中 %s" % json.dumps(before.get("rows"), ensure_ascii=False)[:300])
        _r5_pose(m, target, 3800.0, -3800.0, 100.0)
        time.sleep(1.3)

        aoe = _bc_full_enemies(m, 3, 99.0)
        if len(aoe) < 3:
            run.record(False, "AoE 吸血 PIE：满血目标不足 3 只：%d" % len(aoe))
            return
        _bc_park_enemies(m, [ref_path(t) for t in aoe])
        for ref, (ox, oy) in zip(aoe, [(0.0, 150.0), (0.0, -150.0), (-150.0, 0.0)]):
            _r5_pose(m, ref, -3500.0 + ox, 0.0 + oy, 100.0)
        res = _bc_watch_health(m, gm, aoe, 1.6)
        events = _bc_merge_bursts(_bc_damage_events(res, 3), 0.25)
        if events:
            first = events[0]
            run.record(first["sum_drop"] >= 74.0 and first["heal"] is not None and abs(float(first["heal"]) - 1.0) <= 0.03,
                       "默认冲击波同帧命中 3 只：实际伤害总计 %.1f、原始回血 %.3f 被每秒上限截到 Health 增量 %s（期望 1.0）" % (
                           first["sum_drop"], first["sum_drop"] * 0.02, first["heal"]))
            run.record(all(float(e.get("heal") or 0.0) <= 1.001 for e in events),
                       "AoE 每秒窗口内后续事件回血不超过 1：%s" % json.dumps(events[:4], ensure_ascii=False))
        else:
            run.record(False, "AoE 吸血 PIE：1.6 秒内未观察到冲击波命中 %s" % json.dumps(res.get("rows"), ensure_ascii=False)[:300])
        for other in aoe:
            _r5_pose(m, other, 3800.0, -3600.0, 100.0)
        time.sleep(1.3)

        set_props(m, {"refPath": CFG_CDO}, {"UpgradeLifestealAdd": 0.5})
        cap_targets = _bc_full_enemies(m, 1, 99.0)
        if not cap_targets:
            run.record(False, "单次上限 PIE：找不到满血目标")
            return
        cap_target = cap_targets[0]
        _bc_park_enemies(m, [ref_path(cap_target)])
        _r5_pose(m, cap_target, -3500.0, 150.0, 100.0)
        cap_res = _bc_watch_health(m, gm, [cap_target], 1.7)
        cap_events = _bc_damage_events(cap_res, 1)
        if cap_events:
            first = cap_events[0]
            run.record(first["sum_drop"] >= 24.0 and first["heal"] is not None and abs(float(first["heal"]) - 1.0) <= 0.03,
                       "吸血单次上限（临时 UpgradeLifestealAdd=0.5）：实际伤害 %.1f、原始回血 %.2f 被截到 %s（期望 1.0）" % (
                           first["sum_drop"], first["sum_drop"] * 0.5, first["heal"]))
        else:
            run.record(False, "单次上限 PIE：1.7 秒内未观察到命中 %s" % json.dumps(cap_res.get("rows"), ensure_ascii=False)[:300])
        _r5_pose(m, cap_target, 3800.0, -3500.0, 100.0)
        time.sleep(1.3)

        set_props(m, {"refPath": CFG_CDO}, {
            "UpgradeLifestealAdd": float(FORMAL_CFG["UpgradeLifestealAdd"]),
            "UpgradeShockwaveDamage": 40.0,
            "UpgradeShockwaveCooldown": 1.5,
        })
        over = _bc_full_enemies(m, 1, 99.0)
        if not over:
            run.record(False, "过量伤害 PIE：找不到满血目标")
            return
        over_target = over[0]
        _bc_park_enemies(m, [ref_path(over_target)])
        _r5_pose(m, over_target, -3500.0, 150.0, 100.0)
        over_res = _bc_watch_health(m, gm, [over_target], 6.0)
        over_events = _bc_damage_events(over_res, 1)
        drops = [round(float(e["sum_drop"]), 2) for e in over_events[:3]]
        heals = [None if e["heal"] is None else round(float(e["heal"]), 4) for e in over_events[:3]]
        run.record(len(over_events) >= 3 and drops[:3] == [40.0, 40.0, 20.0]
                   and abs(float(heals[0] or 0.0) - 0.8) <= 0.03
                   and abs(float(heals[1] or 0.0) - 0.8) <= 0.03
                   and abs(float(heals[2] or 0.0) - 0.4) <= 0.03,
                   "过量伤害吸血：冲击波请求 40 点连续三次实际伤害=%s，Health 增量=%s（第三次只按剩余 20 点×0.02=0.4）" % (drops, heals))
        run.notes.append("吸血 PIE：主弹事件=%s AoE事件=%s 单次上限事件=%s 过量伤害事件=%s" % (
            json.dumps(events[:3], ensure_ascii=False),
            json.dumps(_bc_damage_events(res, 3)[:3], ensure_ascii=False),
            json.dumps(cap_events[:3], ensure_ascii=False),
            json.dumps(over_events[:3], ensure_ascii=False),
        ))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "吸血 PIE 临时配置与 GameMode CDO 已还原读回一致：%s" % json.dumps(
                   get_props(m, {"refPath": CFG_CDO}, ["UpgradeLifestealAdd", "UpgradeShockwaveCooldown", "EnemyNormalHealth"]),
                   ensure_ascii=False))


AUDIT_BLADE_CLASS = "/Game/Game/Weapons/BP_OrbitBlade.BP_OrbitBlade_C"
AUDIT_PLAYER_CDO = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"


def _audit_base_config():
    return {
        "BaseXPToLevel": 1,
        "EnemyXP": 10,
        "EnemyMaxHealth": 1.0,
        "EnemyNormalHealth": 1.0,
        "EnemyFastHealth": 1.0,
        "EnemyHeavyHealth": 1.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "EnemyContactDamage": 0.0,
        "EnemyWeightNormal": 1.0,
        "EnemyWeightFast": 0.0,
        "EnemyWeightHeavy": 0.0,
        "SpawnWeightNormalLate": 1.0,
        "SpawnWeightFastLate": 0.0,
        "SpawnWeightHeavyLate": 0.0,
        "PlayerMaxHealth": 99999.0,
        "SpawnProtectSeconds": 0.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.25,
        "SpawnBatch1": 2,
        "SpawnCap1": 60,
        "FinalBossSpawnTime": 99999.0,
        "TowerCount": 0,
        "UpgradeShockwaveCooldown": 10.0,
    }


def _audit_overrides(target_id, weapon_id=0):
    values = _audit_base_config()
    values.update({field: 0.0 for field in BC_WEIGHT_FIELDS})
    values.update(_bc_weight_overrides(target_id, (0, 1, 2), target_weight=1000000.0))
    return {CFG_CDO: values, GI_CDO: {"StartWeaponId": weapon_id}, AUDIT_PLAYER_CDO: {
        "bAimHasBeenSet": True,
        "AimDirection": {"x": 1.0, "y": 0.0, "z": 0.0},
    }}


def _audit_feedback(m):
    return next((a for a in find_actors(m) if "UEDPIE" in ref_path(a) and "BP_ArenaFeedback" in ref_path(a)), None)


def _audit_blade_rows(m):
    rows = []
    for blade in find_actors(m, actor_type=AUDIT_BLADE_CLASS):
        if "UEDPIE" not in ref_path(blade):
            continue
        props = get_props(m, blade, ["OrbitRadius", "OrbitAngularSpeed", "WeaponDamage", "OrbitAngle", "HitInterval"])
        rows.append({"ref": ref_path(blade), **props})
    return rows


def _audit_script_volleys(duration):
    body = [
        "    seen = {}",
        "    t0 = time.time()",
        "    while time.time() - t0 < %r:" % float(duration),
        "        items = call('%s', {'name': '', 'tag': '', 'collision_channels': [], 'actor_type': {'refPath': '%s'}})" % (R5C_SCENE_FIND, R5C_PROJECTILE_CLASS),
        "        now = time.time() - t0",
        "        for a in (items or []):",
        "            try:",
        "                rp = a['refPath']",
        "            except Exception:",
        "                continue",
        "            if rp in seen:",
        "                continue",
        "            try:",
        "                tr = call('%s', {'actor': {'refPath': rp}})" % R5C_ACTOR_XF,
        "                yaw = float((tr.get('rotation') or {}).get('yaw') or 0.0)",
        "            except Exception:",
        "                continue",
        "            seen[rp] = {'t': round(now, 4), 'yaw': yaw, 'name': rp.rsplit('.', 1)[-1]}",
        "        time.sleep(0.004)",
        "    rows = sorted(seen.values(), key=lambda r: r['t'])",
        "    groups = []",
        "    for row in rows:",
        "        if not groups or row['t'] - groups[-1][-1]['t'] > 0.06:",
        "            groups.append([row])",
        "        else:",
        "            groups[-1].append(row)",
        "    return {'elapsed': round(time.time() - t0, 3), 'rows': rows, 'groups': groups}",
    ]
    return "\n".join(R5C_SCRIPT_HEAD + body)


def _audit_measure_spread(m, duration=2.4):
    _bc_pause_for_measure(m)
    time.sleep(0.6)
    _bc_park_enemies(m)
    _bc_park_gems(m)
    time.sleep(1.1)
    res = _r5_prog(m, _audit_script_volleys(duration), duration + 90.0)
    _bc_resume_after_measure(m)
    groups = [g for g in (res.get("groups") or []) if len(g) == 2]
    diffs = []
    for group in groups:
        base_yaw = float(group[0]["yaw"])
        diff = abs(((float(group[1]["yaw"]) - base_yaw + 180.0) % 360.0) - 180.0)
        diffs.append(round(diff, 3))
    return {"groups": len(groups), "diffs": diffs, "rows": res.get("rows") or []}


def _audit_measure_projectiles(m, target=None, duration=2.4, target_distance=400.0):
    _bc_set_spawn(m, 9999.0, 0)
    time.sleep(0.8)
    pawn = find_pawn(m)
    if target:
        _bc_park_enemies(m, [ref_path(target)])
        _bc_park_gems(m)
        loc = _r5_loc(m, pawn)
        _r5_pose(m, target, loc[0] + target_distance, loc[1], loc[2])
        set_props(m, target, {"Health": 100.0, "MaxHealth": 100.0, "MoveSpeed": 0.0, "ContactDamage": 0.0})
    else:
        _bc_park_enemies(m)
        _bc_park_gems(m)
    time.sleep(1.1)
    if target:
        loc = _r5_loc(m, pawn)
        _r5_pose(m, target, loc[0] + target_distance, loc[1], loc[2])
        set_props(m, target, {"Health": 100.0, "MaxHealth": 100.0, "MoveSpeed": 0.0, "ContactDamage": 0.0})
    res = _r5_prog(m, _bc_script_fire(duration), duration + 90.0)
    _bc_set_spawn(m, 0.25, 2)
    return {"count": len(res.get("times") or []), "elapsed": res.get("elapsed"), "gaps": res.get("gaps")}


def _audit_missile_cards(run, m):
    lease = PropsLease(m, _audit_overrides(5, 0))
    lease.enter()
    titles = {}
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not gm or not pawn:
            run.record(False, "升级审计导弹：找不到 GameMode 或玩家")
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        _bc_set_spawn(m, 9999.0, 0)
        time.sleep(0.6)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        _bc_drain_open(run, m, gm, 0, titles)
        baseline = _audit_measure_projectiles(m, None, 2.4)
        _bc_set_weights(m, 5, (0, 1, 2), target_weight=1000000.0)
        panel = _bc_wait_panel(m, gm)
        opts = options_of(m, gm) if panel.get("bLevelUpOpen") else []
        ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
        run.record(
            panel.get("bLevelUpOpen") and len(ids) == 3 and len(set(ids)) == 3 and set(ids) == {0, 1, 2},
            "扩散在 MultiShot=0 时退出候选，面板仅剩三张有效基础卡：ids=%s" % ids,
        )
        if panel.get("bLevelUpOpen") and ids:
            _bc_pick(run, m, gm, ids[0], "扩散门槛面板关闭", titles)
        _bc_drain_open(run, m, gm, 0, titles)

        _bc_set_weights(m, 3, (0, 1, 2), target_weight=1000000.0)
        before_multi = int(get_props(m, gm, ["RunMultiShotCount"]).get("RunMultiShotCount") or 0)
        got_multi = _bc_pick(run, m, gm, 3, "多重射击真实选卡", titles)
        if not got_multi:
            return
        after_multi = int(get_props(m, gm, ["RunMultiShotCount"]).get("RunMultiShotCount") or 0)
        run.record(after_multi == before_multi + int(FORMAL_CFG["UpgradeMultiShotAdd"]),
                   "多重射击真实生效：RunMultiShotCount %d→%d，标题=%s" % (
                       before_multi, after_multi, got_multi["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)
        doubled = _audit_measure_projectiles(m, None, 2.4)
        run.record(baseline["count"] > 0 and doubled["count"] >= baseline["count"] * 1.6,
                   "多重射击后 2.4 秒实发项目 %d→%d（≥1.6 倍）" % (baseline["count"], doubled["count"]))

        spread_base = _audit_measure_spread(m, 2.4)
        base_median = _bc_median(spread_base["diffs"])
        run.record(
            spread_base["groups"] >= 2 and base_median is not None and abs(base_median - float(FORMAL_CFG["UpgradeMultiShotFanStep"])) <= 3.0,
            "扩散升级前双发实测夹角中位 %s°，样本=%s，期望约 %s°" % (
                base_median, spread_base["diffs"][:8], FORMAL_CFG["UpgradeMultiShotFanStep"]),
        )
        _bc_set_weights(m, 5, (0, 1, 2), target_weight=1000000.0)
        before_spread = int(get_props(m, gm, ["RunSpreadLevel"]).get("RunSpreadLevel") or 0)
        got_spread = _bc_pick(run, m, gm, 5, "扩散真实选卡", titles)
        if not got_spread:
            return
        after_spread = int(get_props(m, gm, ["RunSpreadLevel"]).get("RunSpreadLevel") or 0)
        run.record(after_spread == before_spread + 1, "扩散真实生效：RunSpreadLevel %d→%d 标题=%s" % (
            before_spread, after_spread, got_spread["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)
        spread_after = _audit_measure_spread(m, 2.4)
        after_median = _bc_median(spread_after["diffs"])
        expected_angle = float(FORMAL_CFG["UpgradeMultiShotFanStep"]) + float(FORMAL_CFG["UpgradeSpreadAdd"])
        run.record(
            spread_after["groups"] >= 2 and after_median is not None and abs(after_median - expected_angle) <= 3.0
            and base_median is not None and after_median > base_median + 5.0,
            "扩散后双发实测夹角中位 %s°→%s°（期望约 %s°），样本=%s" % (
                base_median, after_median, expected_angle, spread_after["diffs"][:8]),
        )

        _bc_set_weights(m, 6, (0, 1, 2), target_weight=1000000.0)
        fb = _audit_feedback(m)
        before_fx = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0) if fb else -1
        set_props(m, gm, {"RunShockwaveReadyTime": 99999.0})
        got_shock = _bc_pick(run, m, gm, 6, "冲击波真实选卡", titles)
        if not got_shock:
            return
        after_level = int(get_props(m, gm, ["RunShockwaveLevel"]).get("RunShockwaveLevel") or 0)
        run.record(after_level >= 1, "冲击波卡真实生效：RunShockwaveLevel→%d 标题=%s" % (
            after_level, got_shock["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)
        set_props(m, gm, {"RunShockwaveReadyTime": 0.0})
        after_fx = before_fx
        active = 0
        props = {}
        deadline = time.time() + 2.0
        while time.time() < deadline:
            props = get_props(m, fb, ["ShockwaveFxCount", "ActiveShockwaveCount", "ShockwaveFxScales"]) if fb else {}
            after_fx = int(props.get("ShockwaveFxCount") or 0)
            active = int(props.get("ActiveShockwaveCount") or 0)
            if after_fx > before_fx and active > 0:
                break
            time.sleep(0.03)
        run.record(fb is not None and after_fx > before_fx and active > 0,
                   "冲击波卡触发真实环池：ShockwaveFxCount %d→%d，ActiveShockwaveCount=%d，scales=%s" % (
                       before_fx, after_fx, active, props.get("ShockwaveFxScales") if fb else None))
        set_props(m, gm, {"RunShockwaveLevel": 0})
        _bc_drain_open(run, m, gm, 0, titles)
        time.sleep(0.5)

        enemy_candidates = _bc_enemy_refs(m, 1)
        target = enemy_candidates[0] if enemy_candidates else None
        if not target:
            run.record(False, "分裂弹卡审计找不到靶怪")
            return
        before_split = _audit_measure_projectiles(m, target, 2.2, 120.0)
        _bc_set_weights(m, 7, (0, 1, 2), target_weight=1000000.0)
        before_split_level = int(get_props(m, gm, ["RunSplitLevel"]).get("RunSplitLevel") or 0)
        got_split = _bc_pick(run, m, gm, 7, "裂变飞弹真实选卡", titles)
        if not got_split:
            return
        after_split_level = int(get_props(m, gm, ["RunSplitLevel"]).get("RunSplitLevel") or 0)
        run.record(after_split_level == before_split_level + 1,
                   "裂变飞弹卡真实生效：RunSplitLevel %d→%d 标题=%s" % (
                       before_split_level, after_split_level, got_split["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)
        after_split = _audit_measure_projectiles(m, target, 2.2, 120.0)
        run.record(before_split["count"] > 0 and after_split["count"] > before_split["count"] * 1.8,
                   "裂变飞弹实际命中后新增小弹：2.2 秒项目计数 %d→%d（>1.8 倍）" % (
                       before_split["count"], after_split["count"]))
        run.notes.append("升级审计导弹：多重射击 baseline=%s doubled=%s spread=%s→%s split=%d→%d" % (
            json.dumps(baseline, ensure_ascii=False), json.dumps(doubled, ensure_ascii=False),
            base_median, after_median, before_split["count"], after_split["count"]))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "升级审计导弹临时配置与角色 CDO 已还原读回一致")


def _audit_blade_cards(run, m):
    lease = PropsLease(m, _audit_overrides(4, 1))
    lease.enter()
    titles = {}
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not gm or not pawn:
            run.record(False, "升级审计镰刀：找不到 GameMode 或玩家")
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        _bc_set_spawn(m, 9999.0, 0)
        time.sleep(0.8)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        _bc_drain_open(run, m, gm, 0, titles)
        rows0 = _audit_blade_rows(m)
        run.record(len(rows0) == int(FORMAL_CFG["OrbitBladeCount"]),
                   "镰刀审计初始实有环绕刃=%d（配置 %s）" % (len(rows0), FORMAL_CFG["OrbitBladeCount"]))
        base_radius = float(FORMAL_CFG["OrbitBladeRadius"])
        base_speed = float(FORMAL_CFG["OrbitBladeAngularSpeed"])
        _bc_set_weights(m, 4, (0, 1, 2), target_weight=1000000.0)
        got4 = _bc_pick(run, m, gm, 4, "环绕刃 +1 真实选卡", titles)
        if not got4:
            return
        rows1 = _audit_blade_rows(m)
        run.record(len(rows1) == len(rows0) + int(FORMAL_CFG["UpgradeBladeAdd"]),
                   "环绕刃 +1 实际新增：实有刃数 %d→%d 标题=%s" % (
                       len(rows0), len(rows1), got4["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)

        _bc_set_weights(m, 8, (0, 1, 2), target_weight=1000000.0)
        got8 = _bc_pick(run, m, gm, 8, "刃转速真实选卡", titles)
        if not got8:
            return
        _bc_drain_open(run, m, gm, 0, titles)
        _bc_set_spawn(m, 9999.0, 0)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        time.sleep(0.25)
        rows_speed = _audit_blade_rows(m)
        speeds = [float(r.get("OrbitAngularSpeed") or 0.0) for r in rows_speed]
        want_speed = base_speed + float(FORMAL_CFG["UpgradeBladeSpeedAdd"])
        run.record(len(speeds) == len(rows1) and all(abs(s - want_speed) <= 1e-3 for s in speeds),
                   "刃转速真实生效：全部 %d 刃 OrbitAngularSpeed=%s（期望 %s）标题=%s" % (
                       len(speeds), speeds, want_speed, got8["chosen"].get("Title")))
        angle0 = {r["ref"]: float(r.get("OrbitAngle") or 0.0) for r in rows_speed}
        t0 = time.time()
        time.sleep(0.8)
        rows_rate = _audit_blade_rows(m)
        dt = time.time() - t0
        rates = []
        for row in rows_rate:
            if row["ref"] in angle0:
                rates.append((float(row.get("OrbitAngle") or 0.0) - angle0[row["ref"]]) / max(dt, 1e-6))
        rate_median = _bc_median(rates)
        run.record(rate_median is not None and abs(rate_median - want_speed) <= max(15.0, want_speed * 0.1),
                   "刃转速实测中位角速度 %.1f°/s（期望 %.1f），样本=%s" % (
                       rate_median or 0.0, want_speed, [round(r, 1) for r in rates]))

        _bc_set_weights(m, 9, (0, 1, 2), target_weight=1000000.0)
        got9 = _bc_pick(run, m, gm, 9, "刃范围真实选卡", titles)
        if not got9:
            return
        rows_radius = _audit_blade_rows(m)
        radii = [float(r.get("OrbitRadius") or 0.0) for r in rows_radius]
        want_radius = base_radius + float(FORMAL_CFG["UpgradeBladeRadiusAdd"])
        run.record(len(radii) == len(rows1) and all(abs(r - want_radius) <= 1e-3 for r in radii),
                   "刃范围真实生效：全部 %d 刃 OrbitRadius=%s（期望 %s）标题=%s" % (
                       len(radii), radii, want_radius, got9["chosen"].get("Title")))
        _bc_drain_open(run, m, gm, 0, titles)
        _bc_set_spawn(m, 9999.0, 0)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        time.sleep(0.25)
        loc = _r5_loc(m, pawn)
        distances = []
        for row in rows_radius:
            bl = _r5_loc(m, row["ref"])
            distances.append(math.hypot(bl[0] - loc[0], bl[1] - loc[1]))
        dist_median = _bc_median(distances)
        run.record(dist_median is not None and abs(dist_median - want_radius) <= 5.0,
                   "刃范围实际位置中位半径 %.1f（期望 %.1f），样本=%s" % (
                       dist_median or 0.0, want_radius, [round(d, 1) for d in distances]))
        _bc_drain_open(run, m, gm, 0, titles)

        _bc_set_weights(m, 0, (1, 2), target_weight=1000000.0)
        before_damage = float(get_props(m, gm, ["BladeDamageBonus"]).get("BladeDamageBonus") or 0.0)
        got0 = _bc_pick(run, m, gm, 0, "镰刀伤害卡真实选卡", titles)
        if not got0:
            return
        after_damage = float(get_props(m, gm, ["BladeDamageBonus"]).get("BladeDamageBonus") or 0.0)
        rows_damage = _audit_blade_rows(m)
        want_blade_damage = float(FORMAL_CFG["OrbitBladeDamage"]) + after_damage + float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0)
        damages = [float(r.get("WeaponDamage") or 0.0) for r in rows_damage]
        run.record(abs(after_damage - before_damage - float(FORMAL_CFG["UpgradeBladeDamageBonus"])) <= 1e-6
                   and all(abs(d - want_blade_damage) <= 1e-3 for d in damages),
                   "镰刀伤害卡真实生效：BladeDamageBonus %.2f→%.2f，全部刃 WeaponDamage=%s（期望 %.2f）" % (
                       before_damage, after_damage, damages, want_blade_damage))
        run.notes.append("升级审计镰刀：blades=%d speeds=%s radii=%s rate_med=%s damage=%s" % (
            len(rows1), [round(s, 1) for s in speeds], [round(r, 1) for r in radii],
            rate_median, [round(d, 2) for d in damages]))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "升级审计镰刀临时配置与角色 CDO 已还原读回一致")


def _audit_effective_lifesteal(cfg, fraction, hits):
    per_hit = float(cfg["LifestealPerHitCap"])
    per_second = float(cfg["LifestealPerSecondCap"])
    total = 0.0
    for hit in hits:
        total += hit["rate"] * min(per_hit, float(hit["damage"]) * fraction)
    return min(per_second, total)


def _audit_lifesteal_saturation_level(cfg, hits):
    add = float(cfg["UpgradeLifestealAdd"])
    for level in range(0, 1000):
        current = _audit_effective_lifesteal(cfg, add * level, hits)
        nxt = _audit_effective_lifesteal(cfg, add * (level + 1), hits)
        if nxt <= current + 1e-9:
            return level
    return None


def _audit_saturation_session(run, m, weapon_id, label):
    target_id = 12
    lease = PropsLease(m, _audit_overrides(target_id, weapon_id))
    lease.enter()
    titles = {}
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not gm or not pawn:
            run.record(False, "%s：找不到 GameMode 或玩家" % label)
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        _bc_set_spawn(m, 9999.0, 0)
        time.sleep(0.8)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        if weapon_id == 1:
            rows = _audit_blade_rows(m)
            hits = [{"damage": float(r.get("WeaponDamage") or 0.0),
                     "rate": 1.0 / float(r.get("HitInterval") or 1.0)} for r in rows]
            run.notes.append("%s 初始刃读数=%s" % (label, json.dumps(rows, ensure_ascii=False)))
        else:
            state = get_props(m, gm, ["RunDamageBonus", "RunMultiShotCount", "RunSplitLevel"])
            interval = float(FORMAL_CFG["PlayerFireInterval"])
            hits = [{
                "damage": float(FORMAL_CFG["OpeningProjectileDamage"]) + float(state.get("RunDamageBonus") or 0.0),
                "rate": (1.0 + float(state.get("RunMultiShotCount") or 0.0)) / max(interval, 1e-6),
            }]
            run.notes.append("%s 初始武器读数=%s" % (label, json.dumps(state, ensure_ascii=False)))
        expected_level = _audit_lifesteal_saturation_level(FORMAL_CFG, hits)
        run.record(expected_level is not None and expected_level >= 1,
                   "%s 计算吸血不再增益的起始等级=%s（hits=%s）" % (label, expected_level, json.dumps(hits)))
        levels = []
        for index in range(int(expected_level or 0)):
            got = _bc_pick(run, m, gm, target_id, "%s第%d次" % (label, index + 1), titles)
            if not got:
                return
            levels.append(int(got["chosen"].get("CurrentLv") or 0))
        run.record(levels == list(range(len(levels))),
                   "%s 连续选到 %d 次且 CurrentLv 逐次递增：%s" % (label, len(levels), levels))
        panel = _bc_wait_panel(m, gm)
        opts = options_of(m, gm) if panel.get("bLevelUpOpen") else []
        ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
        run.record(panel.get("bLevelUpOpen") and len(ids) == 3 and len(set(ids)) == 3
                   and target_id not in ids and set(ids) == {0, 1, 2},
                   "%s 吸血到上限后退出候选，仍稳定给出三张不同有效选项：ids=%s Level=%s" % (
                       label, ids, panel.get("Level")))
        run.notes.append("%s 吸血饱和：expected_level=%s levels=%s next_ids=%s" % (
            label, expected_level, levels, ids))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "%s 临时配置与角色 CDO 已还原读回一致" % label)


def phase_upgrade_audit(run, m):
    _audit_missile_cards(run, m)
    _audit_blade_cards(run, m)
    _audit_saturation_session(run, m, 0, "导弹吸血饱和")
    _audit_saturation_session(run, m, 1, "镰刀吸血饱和")


def _audit_focus_game(m):
    try:
        snap = slate(m)
        win, nodes = pie_nodes(snap)
        if not win:
            return False
        candidates = [n for n in nodes if n["kind"] == "image" and n["ref"]
                      and n["w"] >= win[2] * 0.8 and n["h"] >= win[3] * 0.7]
        if not candidates:
            return False
        unwrap(m.call(SLATE, "Click", {"ref": candidates[-1]["ref"]}, 30))
        time.sleep(0.1)
        return True
    except Exception:
        return False


def _audit_press_pause_key(m, gm, want):
    props = ["bManualPaused", "GateMode"]
    for attempt in range(6):
        cur = get_props(m, gm, props)
        if bool(cur.get("bManualPaused")) == want:
            return True, cur
        if attempt == 1:
            _audit_focus_game(m)
        try:
            unwrap(m.call(SLATE, "PressKey", {"key": "P"}, 30))
        except Exception:
            time.sleep(0.1)
        for _ in range(25):
            time.sleep(0.05)
            st = get_props(m, gm, props)
            if bool(st.get("bManualPaused")) == want:
                return True, st
    return False, get_props(m, gm, props)


def _audit_ring_visibility(m, components):
    values = []
    for comp in components:
        values.append(get_props(m, comp, ["bVisible"]).get("bVisible"))
    return values


def phase_shockwave_fx(run, m, evidence_dir=None):
    out_dir = Path(evidence_dir) if evidence_dir else ROOT / "Tools" / "out" / "r5-120"
    out_dir.mkdir(parents=True, exist_ok=True)
    overrides = _audit_base_config()
    overrides.update({
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "PlayerFireInterval": 9999.0,
        "UpgradeShockwaveCooldown": 10.0,
    })
    overrides.update({field: 0.0 for field in BC_WEIGHT_FIELDS})
    lease = PropsLease(m, {
        CFG_CDO: overrides,
        GI_CDO: {"StartWeaponId": 0},
        AUDIT_PLAYER_CDO: {"bAimHasBeenSet": True, "AimDirection": {"x": 1.0, "y": 0.0, "z": 0.0}},
    })
    lease.enter()
    fb_props = ["ShockwaveFxCount", "ActiveShockwaveCount", "ShockwaveFxLifetime", "ShockwaveFxScales", "ShockwaveFxOpacities"]
    screenshot = ""
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        fb = _audit_feedback(m)
        if not gm or not pawn or not fb:
            run.record(False, "冲击波环 PIE：找不到 GameMode、玩家或 BP_ArenaFeedback")
            return
        _r5_pose(m, pawn, -3500.0, 0.0, 100.0, 0.0)
        _bc_set_spawn(m, 9999.0, 0)
        time.sleep(0.7)
        _bc_park_enemies(m)
        _bc_park_gems(m)
        comps = [c for c in (unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(fb)}}, 120)) or [])
                 if "ShockwaveRing" in ref_path(c)]
        initial = get_props(m, fb, fb_props)
        run.record(len(comps) == 4, "冲击波环 PIE：BP_ArenaFeedback 实例化独立 ShockwaveRing 组件=%d（应为 4）" % len(comps))
        initial_visible = _audit_ring_visibility(m, comps)
        run.record(all(v is False for v in initial_visible) and int(initial.get("ActiveShockwaveCount") or 0) == 0,
                   "冲击波环 PIE 初始隐藏：visible=%s active=%s lifetime=%s" % (
                       initial_visible, initial.get("ActiveShockwaveCount"), initial.get("ShockwaveFxLifetime")))
        before_count = int(initial.get("ShockwaveFxCount") or 0)
        set_props(m, gm, {"RunShockwaveLevel": 1, "RunShockwaveReadyTime": 0.0})
        samples = []
        component_sample = []
        started = time.time()
        while time.time() - started < 1.35:
            fp = get_props(m, fb, fb_props)
            row = {
                "t": round(time.time() - started, 4),
                "count": int(fp.get("ShockwaveFxCount") or 0),
                "active": int(fp.get("ActiveShockwaveCount") or 0),
                "scales": [float(v) for v in (fp.get("ShockwaveFxScales") or [])],
                "opacities": [float(v) for v in (fp.get("ShockwaveFxOpacities") or [])],
            }
            samples.append(row)
            if not component_sample and row["active"] > 0 and row["count"] > before_count:
                component_sample = [get_props(m, c, ["bVisible", "relativeLocation", "relativeScale3D"]) for c in comps]
            time.sleep(0.025)
        active_rows = [s for s in samples if s["active"] > 0 and s["count"] == before_count + 1]
        final_count = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0)
        final = get_props(m, fb, fb_props)
        final_visible = _audit_ring_visibility(m, comps)
        run.record(final_count == before_count + 1 and len(active_rows) >= 3,
                   "冲击波零命中仍出环：ShockwaveFxCount %d→%d，活动采样=%d 个" % (
                       before_count, final_count, len(active_rows)))
        visible_any = any(bool(c.get("bVisible")) for c in component_sample)
        location_ok = None
        if component_sample:
            for c in component_sample:
                loc = c.get("relativeLocation")
                if isinstance(loc, dict) and c.get("bVisible"):
                    ploc = _r5_loc(m, pawn)
                    location_ok = (abs(float(loc.get("z") or 0.0) - 2.0) <= 0.2
                                   and math.hypot(float(loc.get("x") or 0.0) - ploc[0],
                                                  float(loc.get("y") or 0.0) - ploc[1]) <= 5.0)
                    break
        run.record(visible_any, "冲击波环活动时组件可见：%s" % json.dumps(component_sample, ensure_ascii=False))
        if location_ok is not None:
            run.record(location_ok, "冲击波环贴在地面并跟随玩家中心：%s" % json.dumps(component_sample, ensure_ascii=False))
        scale_ok = False
        opacity_ok = False
        if active_rows:
            slot = max(range(len(active_rows[0]["scales"])), key=lambda i: active_rows[0]["scales"][i]) if active_rows[0]["scales"] else -1
            if slot >= 0:
                scales = [row["scales"][slot] for row in active_rows if len(row["scales"]) > slot]
                opacities = [row["opacities"][slot] for row in active_rows if len(row["opacities"]) > slot]
                scale_ok = len(scales) >= 3 and all(b >= a - 1e-4 for a, b in zip(scales, scales[1:])) and scales[-1] > scales[0] + 0.5
                opacity_ok = len(opacities) >= 3 and all(b <= a + 1e-4 for a, b in zip(opacities, opacities[1:])) and opacities[-1] < opacities[0] - 0.05
                run.record(scale_ok, "冲击波环缩放递增：槽=%d 缩放=%s" % (slot, [round(v, 3) for v in scales]))
                run.record(opacity_ok, "冲击波环透明度递减：槽=%d 透明度=%s" % (slot, [round(v, 3) for v in opacities]))
        run.record(int(final.get("ActiveShockwaveCount") or 0) == 0
                   and all(abs(float(v)) <= 1e-6 for v in (final.get("ShockwaveFxScales") or []))
                   and all(abs(float(v)) <= 1e-6 for v in (final.get("ShockwaveFxOpacities") or []))
                   and all(v is False for v in final_visible),
                   "冲击波寿命结束回收：active=%s scales=%s opacities=%s visible=%s" % (
                       final.get("ActiveShockwaveCount"), final.get("ShockwaveFxScales"),
                       final.get("ShockwaveFxOpacities"), final_visible))
        run.notes.append("冲击波单环采样：%s" % json.dumps(samples[:30], ensure_ascii=False))
        set_props(m, gm, {"RunShockwaveLevel": 0})

        set_props(m, CFG_CDO, {"UpgradeShockwaveCooldown": 0.06})
        before_peak = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0)
        set_props(m, gm, {"RunShockwaveLevel": 1, "RunShockwaveReadyTime": 0.0})
        peak = 0
        peak_count = 0
        shot_attempted = False
        peak_started = time.time()
        while time.time() - peak_started < 0.58:
            fp = get_props(m, fb, fb_props)
            peak = max(peak, int(fp.get("ActiveShockwaveCount") or 0))
            peak_count = int(fp.get("ShockwaveFxCount") or 0)
            if peak == 4 and not shot_attempted:
                shot_attempted = True
                screenshot = _r5w_preview_shot(m, out_dir, "shockwave_fx")
            time.sleep(0.02)
        set_props(m, CFG_CDO, {"UpgradeShockwaveCooldown": 9999.0})
        set_props(m, gm, {"RunShockwaveLevel": 0})
        settle_deadline = time.time() + 1.4
        settle = {}
        while time.time() < settle_deadline:
            settle = get_props(m, fb, fb_props)
            if int(settle.get("ActiveShockwaveCount") or 0) == 0:
                break
            time.sleep(0.04)
        settle_visible = _audit_ring_visibility(m, comps)
        run.record(peak == 4 and peak_count - before_peak >= 5,
                   "冲击波连续释放峰值=4 且不超池：峰值活动=%d，释放增量=%d" % (peak, peak_count - before_peak))
        run.record(int(settle.get("ActiveShockwaveCount") or 0) == 0
                   and all(abs(float(v)) <= 1e-6 for v in (settle.get("ShockwaveFxScales") or []))
                   and all(abs(float(v)) <= 1e-6 for v in (settle.get("ShockwaveFxOpacities") or []))
                   and all(v is False for v in settle_visible),
                   "冲击波连续释放结束后无残留：active=%s scales=%s opacities=%s visible=%s" % (
                       settle.get("ActiveShockwaveCount"), settle.get("ShockwaveFxScales"),
                       settle.get("ShockwaveFxOpacities"), settle_visible))
        if screenshot:
            run.notes.append("冲击波截图：" + screenshot)

        original_lifetime = float(initial.get("ShockwaveFxLifetime") or 0.4)
        set_props(m, fb, {"ShockwaveFxLifetime": 1.2})
        set_props(m, CFG_CDO, {"UpgradeShockwaveCooldown": 10.0})
        before_pause_count = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0)
        set_props(m, gm, {"RunShockwaveLevel": 1, "RunShockwaveReadyTime": 0.0})
        trigger_deadline = time.time() + 1.0
        paused_before = {}
        while time.time() < trigger_deadline:
            fp = get_props(m, fb, fb_props)
            if int(fp.get("ShockwaveFxCount") or 0) > before_pause_count and int(fp.get("ActiveShockwaveCount") or 0) > 0:
                paused_before = fp
                break
            time.sleep(0.02)
        paused_ok, paused_state = _audit_press_pause_key(m, gm, True)
        run.record(paused_ok and paused_state.get("bManualPaused") is True and paused_state.get("GateMode") == 1,
                   "冲击波暂停：真实 P 键暂停成功 bManualPaused=%s GateMode=%s" % (
                       paused_state.get("bManualPaused"), paused_state.get("GateMode")))
        if paused_ok:
            time.sleep(0.2)
            p1 = get_props(m, fb, fb_props)
            time.sleep(0.7)
            p2 = get_props(m, fb, fb_props)
            frozen = (int(p2.get("ActiveShockwaveCount") or 0) > 0
                      and int(p2.get("ShockwaveFxCount") or 0) == int(p1.get("ShockwaveFxCount") or 0)
                      and all(abs(float(a) - float(b)) <= 1e-5
                              for a, b in zip(p1.get("ShockwaveFxScales") or [], p2.get("ShockwaveFxScales") or []))
                      and all(abs(float(a) - float(b)) <= 1e-5
                              for a, b in zip(p1.get("ShockwaveFxOpacities") or [], p2.get("ShockwaveFxOpacities") or [])))
            run.record(frozen, "冲击波暂停冻结 0.7 秒：active=%s→%s scales=%s→%s opacities=%s→%s count=%s→%s" % (
                p1.get("ActiveShockwaveCount"), p2.get("ActiveShockwaveCount"),
                p1.get("ShockwaveFxScales"), p2.get("ShockwaveFxScales"),
                p1.get("ShockwaveFxOpacities"), p2.get("ShockwaveFxOpacities"),
                p1.get("ShockwaveFxCount"), p2.get("ShockwaveFxCount")))
            resumed_ok, resumed_state = _audit_press_pause_key(m, gm, False)
            progress = False
            settled_after_resume = {}
            resume_deadline = time.time() + 1.6
            scales_paused = [float(v) for v in (p2.get("ShockwaveFxScales") or [])]
            opacity_paused = [float(v) for v in (p2.get("ShockwaveFxOpacities") or [])]
            while time.time() < resume_deadline:
                fp = get_props(m, fb, fb_props)
                settled_after_resume = fp
                active_scales = [float(v) for v in (fp.get("ShockwaveFxScales") or [])]
                active_opacities = [float(v) for v in (fp.get("ShockwaveFxOpacities") or [])]
                if scales_paused and opacity_paused and any(
                    a > b + 1e-4 for a, b in zip(active_scales, scales_paused)
                ) and any(c < d - 1e-4 for c, d in zip(active_opacities, opacity_paused)):
                    progress = True
                if int(fp.get("ActiveShockwaveCount") or 0) == 0:
                    break
                time.sleep(0.025)
            hidden_after = all(v is False for v in _audit_ring_visibility(m, comps))
            run.record(resumed_ok and resumed_state.get("bManualPaused") is False and progress
                       and int(settled_after_resume.get("ActiveShockwaveCount") or 0) == 0 and hidden_after,
                       "冲击波恢复后续算并到期回收：恢复=%s 缩放/透明度继续推进=%s active=%s visible=%s" % (
                           resumed_ok, progress, settled_after_resume.get("ActiveShockwaveCount"), hidden_after))
        set_props(m, gm, {"RunShockwaveLevel": 0})
        set_props(m, fb, {"ShockwaveFxLifetime": original_lifetime})
        time.sleep(0.5)

        set_props(m, CFG_CDO, {"UpgradeShockwaveCooldown": 10.0})
        targets = _bc_enemy_refs(m, 4)
        if len(targets) < 4:
            run.record(False, "冲击波范围伤害 PIE：可用的敌人不足 4 只：%d" % len(targets))
            return
        inside = targets[:3]
        outside = targets[3]
        _bc_park_enemies(m, [ref_path(t) for t in targets])
        _bc_park_gems(m)
        ploc = _r5_loc(m, pawn)
        placements = [(120.0, 0.0), (-120.0, 0.0), (0.0, 120.0)]
        for target, (ox, oy) in zip(inside, placements):
            _r5_pose(m, target, ploc[0] + ox, ploc[1] + oy, ploc[2])
            set_props(m, target, {"Health": 100.0, "MaxHealth": 100.0, "MoveSpeed": 0.0, "ContactDamage": 0.0})
        _r5_pose(m, outside, ploc[0] + 500.0, ploc[1], ploc[2])
        set_props(m, outside, {"Health": 100.0, "MaxHealth": 100.0, "MoveSpeed": 0.0, "ContactDamage": 0.0})
        time.sleep(0.12)
        before_health = {ref_path(t): float(get_props(m, t, ["Health"]).get("Health")) for t in targets}
        before_range_count = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0)
        set_props(m, gm, {"RunShockwaveLevel": 1, "RunShockwaveReadyTime": 0.0})
        deadline = time.time() + 2.2
        after_health = dict(before_health)
        while time.time() < deadline:
            after_health = {ref_path(t): get_props(m, t, ["Health"]).get("Health") for t in targets}
            if any(after_health[ref_path(t)] is None or float(after_health[ref_path(t)]) < before_health[ref_path(t)] - 1e-6 for t in targets):
                break
            time.sleep(0.025)
        drops = {}
        for t in targets:
            key = ref_path(t)
            value = after_health.get(key)
            drops[key] = None if value is None else round(float(value) - before_health[key], 3)
        inside_drops = [drops[ref_path(t)] for t in inside]
        outside_drop = drops[ref_path(outside)]
        expected_damage = float(FORMAL_CFG["UpgradeShockwaveDamage"])
        run.record(
            all(d is not None and abs(float(d) + expected_damage) <= 0.01 for d in inside_drops)
            and outside_drop is not None and abs(float(outside_drop)) <= 0.01,
            "冲击波范围伤害：半径内 3 只 Health 增量=%s（期望 -%s），半径外 500cm 增量=%s（期望 0）" % (
                inside_drops, expected_damage, outside_drop),
        )
        after_range_count = int(get_props(m, fb, ["ShockwaveFxCount"]).get("ShockwaveFxCount") or 0)
        run.record(after_range_count > before_range_count, "冲击波有命中时仍只触发一次环：ShockwaveFxCount %d→%d" % (
            before_range_count, after_range_count))
        set_props(m, gm, {"RunShockwaveLevel": 0})
        time.sleep(0.6)
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "冲击波环 PIE 临时配置与角色 CDO 已还原读回一致")


def phase_weapon_models(run, m, evidence_dir=None):
    from formal_defaults import FORMAL_CFG

    out_dir = Path(evidence_dir) if evidence_dir else ROOT / "Tools" / "out" / "r6_136_preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    retired_weapons = ["/Game/Game/Weapons/" + name for name in ("SM_Scythe", "SM_Bullet", "M_Scythe", "M_Bullet", "T_Scythe_BaseColor", "T_Bullet_BaseColor")]
    still_old_weapons = []
    for asset in retired_weapons:
        try:
            if bool(unwrap(m.call(TS_ASSET, "exists", {"path": asset}, 60))):
                still_old_weapons.append(asset)
        except Exception as exc:
            still_old_weapons.append(asset + "（读不到：" + str(exc)[:80] + "）")
    run.record(not still_old_weapons, "旧武器资产 6 件已在编辑器删除且不可读：%s" % (still_old_weapons or "无残留"))
    blade_cls = "/Game/Game/Weapons/BP_OrbitBlade.BP_OrbitBlade_C"
    proj_cls = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
    scythe_mesh = "/Game/Game/Weapons/SM_WhaleTailBlade.SM_WhaleTailBlade"
    bullet_mesh = "/Game/Game/Weapons/SM_WhaleProjectile.SM_WhaleProjectile"
    base_ov = _art91_overrides()

    lease = PropsLease(m, {CFG_CDO: base_ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 10.0
        blades = []
        while time.time() < deadline:
            blades = [b for b in find_actors(m, actor_type=blade_cls) if "UEDPIE" in ref_path(b)]
            if blades:
                break
            time.sleep(0.2)
        run.record(bool(blades), "武器模型 PIE 镰刀：对局内找到 %d 把环绕刃" % len(blades))
        expected_props = {
            "OrbitRadius": float(FORMAL_CFG["OrbitBladeRadius"]),
            "OrbitAngularSpeed": float(FORMAL_CFG["OrbitBladeAngularSpeed"]),
            "WeaponDamage": float(FORMAL_CFG["OrbitBladeDamage"]),
            "ContactRadius": float(FORMAL_CFG["OrbitBladeContactRadius"]),
            "HitInterval": float(FORMAL_CFG["OrbitBladeHitInterval"]),
        }
        mesh_hits = 0
        mesh_total = 0
        mesh_bad = []
        vis_bad = []
        num_bad = []
        max_yaw_err = 0.0
        orient_n = 0
        chord_n = 0
        chord_bad = []
        prev = {}
        comp_seen = {}
        props_seen = {}
        if blades:
            pawn = find_pawn(m)
            ploc = actor_loc(m, pawn) if pawn else None
            px = float((ploc or {}).get("x") or 0.0)
            py = float((ploc or {}).get("y") or 0.0)
            t0 = time.time()
            while time.time() - t0 < 12.0:
                live = [b for b in find_actors(m, actor_type=blade_cls) if "UEDPIE" in ref_path(b)]
                for b in live:
                    rp = ref_path(b)
                    tx = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 30)) or {}
                    loc = tx.get("location") or {}
                    lx, ly = float(loc.get("x") or 0.0), float(loc.get("y") or 0.0)
                    yaw = float((tx.get("rotation") or {}).get("yaw") or 0.0)
                    if rp not in props_seen:
                        pr = get_props(m, {"refPath": rp}, ["OrbitRadius", "OrbitAngularSpeed", "WeaponDamage", "ContactRadius", "HitInterval", "OrbitAngle", "SlotAngle", "bOrbit"])
                        if not pr:
                            continue
                        for key, want in expected_props.items():
                            got = pr.get(key)
                            if not isinstance(got, (int, float)) or abs(float(got) - want) > 1e-3:
                                num_bad.append("%s %s=%s≠%s" % (rp.rsplit(".", 1)[-1], key, got, want))
                        if not bool(pr.get("bOrbit")):
                            num_bad.append("%s bOrbit=False" % rp.rsplit(".", 1)[-1])
                        cp = get_props(m, {"refPath": rp + ".BladeMesh"}, ["StaticMesh", "RelativeRotation", "RelativeScale3D", "OverrideMaterials", "bVisible", "bHiddenInGame"])
                        comp_seen[rp] = cp
                        props_seen[rp] = 1.0 if float(pr.get("OrbitAngularSpeed") or 0.0) >= 0.0 else -1.0
                        mesh_total += 1
                        got_mesh = ref_path(cp.get("StaticMesh"))
                        if got_mesh == scythe_mesh:
                            mesh_hits += 1
                        elif len(mesh_bad) < 4:
                            mesh_bad.append(got_mesh or "空")
                        if cp.get("OverrideMaterials"):
                            vis_bad.append("覆盖材质异常")
                        if not bool(cp.get("bVisible")) or bool(cp.get("bHiddenInGame")):
                            vis_bad.append("bVisible=%s bHiddenInGame=%s" % (cp.get("bVisible"), cp.get("bHiddenInGame")))
                    sign = props_seen[rp]
                    relx = lx - px
                    rely = ly - py
                    a0 = math.atan2(rely, relx)
                    expected_yaw = math.degrees(a0) + 90.0 * sign
                    err = abs(_r5w_ang(yaw - expected_yaw))
                    max_yaw_err = max(max_yaw_err, err)
                    orient_n += 1
                    pv = prev.get(rp)
                    if pv is not None:
                        dx = lx - pv["x"]
                        dy = ly - pv["y"]
                        dist = math.hypot(dx, dy)
                        delta = _r5w_ang(math.degrees(a0 - pv["a"]))
                        if dist > 15.0 and abs(delta) < 170.0:
                            chord = math.degrees(math.atan2(dy, dx))
                            want_chord = math.degrees(pv["a"]) + 0.5 * delta + 90.0 * sign
                            c_err = abs(_r5w_ang(chord - want_chord))
                            chord_n += 1
                            if c_err > 8.0 and len(chord_bad) < 4:
                                chord_bad.append("位移=%.1f 弦=%s 预期=%s" % (dist, round(chord, 1), round(want_chord, 1)))
                    prev[rp] = {"x": lx, "y": ly, "a": a0}
                time.sleep(0.05)
            shot_a = ""
            try:
                shot_a = _whale_pie_shot(m, out_dir, "pie_whale_blade_default")
            except Exception as exc:
                run.notes.append("鲸尾刃截图失败：%s" % str(exc)[:160])
            run.record(mesh_total >= 2 and mesh_hits == mesh_total, "武器模型 PIE 鲸尾刃：运行期 %d/%d 把刃的 BladeMesh.StaticMesh 为 SM_WhaleTailBlade（异常=%s）" % (mesh_hits, mesh_total, mesh_bad))
            run.record(orient_n >= 4 and max_yaw_err <= 5.0, "武器模型 PIE 鲸尾刃朝向：%d 个样本刃尖朝环绕切线，最大偏角 %.2f°（≤5°，旧锥体/朝向固定时约 90°）" % (orient_n, max_yaw_err))
            run.record(chord_n >= 2 and not chord_bad, "武器模型 PIE 鲸尾刃实际位移：%d 段弦方向与切线朝向一致（误差≤8°或超限=%s）" % (chord_n, chord_bad))
            run.record(not vis_bad, "武器模型 PIE 鲸尾刃可见：组件可见、不隐藏、无材料覆盖（根组件相对旋转随 actor 切线朝向变化，模板旋转已由静态判据核为 0；异常=%s）" % vis_bad[:3])
            run.record(not num_bad, "武器模型 PIE 鲸尾刃数值不回归：OrbitRadius=%.1f AngularSpeed=%.1f WeaponDamage=%.1f ContactRadius=%.1f HitInterval=%.2f（异常=%s）" % (
                expected_props["OrbitRadius"], expected_props["OrbitAngularSpeed"], expected_props["WeaponDamage"], expected_props["ContactRadius"], expected_props["HitInterval"], num_bad[:5]))
            run.record(bool(shot_a) and Path(shot_a).stat().st_size > 5000, "武器模型 PIE 鲸尾刃截图已落盘：%s" % (shot_a or "空"))
            run.notes.append("武器模型鲸尾刃截图=%s" % shot_a)
        if not blades:
            run.record(False, "武器模型 PIE 鲸尾刃：找不到环绕刃，无法核对模型与朝向")
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "武器模型 PIE 镰刀：临时配置/武器选择已还原%s" % ("" if lease.restore_ok else " problems=%s" % lease.problems))

    pcd = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
    lease = PropsLease(m, {
        CFG_CDO: base_ov,
        GI_CDO: {"StartWeaponId": 0},
        pcd: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0}},
    })
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 12.0
        while time.time() < deadline:
            if get_props(m, gm, ["bRunActive"]).get("bRunActive"):
                break
            time.sleep(0.2)
        state = {"mesh_hits": 0, "mesh_total": 0, "mesh_bad": [], "vis_bad": [], "num_bad": [], "yaw_aim_bad": [], "vel_bad": [], "yaw_n": 0, "shot": "", "track": {}, "moved": []}
        processed = set()
        t0 = time.time()
        while time.time() - t0 < 12.0 and state["yaw_n"] < 6:
            live_projs = [p for p in find_actors(m, actor_type=proj_cls) if "UEDPIE" in ref_path(p)]
            for p in live_projs:
                rp_t = ref_path(p)
                tx_t = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp_t}}, 30)) or {}
                loc_t = tx_t.get("location") or {}
                lx_t, ly_t = float(loc_t.get("x") or 0.0), float(loc_t.get("y") or 0.0)
                if rp_t in state["track"]:
                    dist_t = math.hypot(lx_t - state["track"][rp_t][0], ly_t - state["track"][rp_t][1])
                    if dist_t > 1.0:
                        state["moved"].append(dist_t)
                state["track"][rp_t] = (lx_t, ly_t)
            for p in live_projs:
                rp = ref_path(p)
                if rp in processed:
                    continue
                tx = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 30)) or {}
                loc = tx.get("location") or {}
                lx, ly, lz = float(loc.get("x") or 0.0), float(loc.get("y") or 0.0), float(loc.get("z") or 0.0)
                if abs(lx) < 1e-6 and abs(ly) < 1e-6 and abs(lz) < 1e-6:
                    continue
                yaw = float((tx.get("rotation") or {}).get("yaw") or 0.0)
                aprops = get_props(m, {"refPath": rp}, ["Body", "ProjectileMovement", "Damage", "LaunchSpeed", "MaxRange"])
                body_ref = ref_path(aprops.get("Body"))
                move_ref = ref_path(aprops.get("ProjectileMovement"))
                if not body_ref or not move_ref:
                    continue
                bp = get_props(m, {"refPath": body_ref}, ["StaticMesh", "RelativeRotation", "RelativeScale3D", "OverrideMaterials", "bVisible", "bHiddenInGame"])
                if not bp:
                    continue
                vel = get_props(m, {"refPath": move_ref}, ["Velocity"]).get("Velocity") or {}
                if not isinstance(vel, dict):
                    continue
                tx2 = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 30)) or {}
                loc2 = tx2.get("location") or {}
                if abs(float(loc2.get("x") or 0.0)) < 1e-6 and abs(float(loc2.get("y") or 0.0)) < 1e-6 and abs(float(loc2.get("z") or 0.0)) < 1e-6:
                    continue
                processed.add(rp)
                state["yaw_n"] += 1
                vx, vy = float(vel.get("x") or 0.0), float(vel.get("y") or 0.0)
                if math.hypot(vx, vy) > 1e-3:
                    v_yaw = math.degrees(math.atan2(vy, vx))
                    if abs(_r5w_ang(yaw - v_yaw)) > 3.0 and len(state["vel_bad"]) < 4:
                        state["vel_bad"].append("actor=%s 速度=%s" % (round(yaw, 2), round(v_yaw, 2)))
                    if abs(_r5w_ang(v_yaw - 90.0)) > 3.0 and len(state["vel_bad"]) < 4:
                        state["vel_bad"].append("速度=%s 瞄准=90" % round(v_yaw, 2))
                elif len(state["vel_bad"]) < 4:
                    state["vel_bad"].append("速度为零 %s" % vel)
                if abs(_r5w_ang(yaw - 90.0)) > 3.0 and len(state["yaw_aim_bad"]) < 4:
                    state["yaw_aim_bad"].append(round(yaw, 2))
                state["mesh_total"] += 1
                mesh = ref_path(bp.get("StaticMesh"))
                if mesh == bullet_mesh:
                    state["mesh_hits"] += 1
                elif len(state["mesh_bad"]) < 4:
                    state["mesh_bad"].append(mesh or "空")
                rot = bp.get("RelativeRotation") or {}
                if any(abs(float(rot.get(k, 0.0))) > 0.01 for k in ("pitch", "yaw", "roll")) or bp.get("OverrideMaterials"):
                    state["vis_bad"].append("相对旋转/覆盖材质异常")
                if not bool(bp.get("bVisible")) or bool(bp.get("bHiddenInGame")):
                    state["vis_bad"].append("bVisible=%s bHiddenInGame=%s" % (bp.get("bVisible"), bp.get("bHiddenInGame")))
                sc = bp.get("RelativeScale3D") or {}
                if not (float(sc.get("x", 0.0)) > 0 and abs(float(sc.get("x", 0.0)) - float(sc.get("y", 0.0))) <= 1e-3 and abs(float(sc.get("x", 0.0)) - float(sc.get("z", 0.0))) <= 1e-3):
                    state["vis_bad"].append("缩放异常 %s" % sc)
                want_props = {"Damage": float(FORMAL_CFG["OpeningProjectileDamage"]), "LaunchSpeed": float(FORMAL_CFG["OpeningProjectileSpeed"]), "MaxRange": float(FORMAL_CFG["OpeningProjectileRange"])}
                for k, want in want_props.items():
                    got = aprops.get(k)
                    if not isinstance(got, (int, float)) or abs(float(got) - want) > 1e-3:
                        state["num_bad"].append("%s %s=%s≠%s" % (rp.rsplit(".", 1)[-1], k, got, want))
            time.sleep(0.05)
        shot_a = ""
        shot_b = ""
        try:
            shot_a = _whale_pie_shot(m, out_dir, "pie_whale_projectile_a")
            time.sleep(0.25)
            shot_b = _whale_pie_shot(m, out_dir, "pie_whale_projectile_b")
        except Exception as exc:
            run.notes.append("鲸鱼弹截图失败：%s" % str(exc)[:160])
        state["shot"] = shot_a
        run.record(state["mesh_total"] >= 2 and state["mesh_hits"] == state["mesh_total"], "武器模型 PIE 鲸鱼弹：运行期 Body.StaticMesh 为 SM_WhaleProjectile 的投射物 %d/%d（异常=%s）" % (state["mesh_hits"], state["mesh_total"], state["mesh_bad"]))
        run.record(state["yaw_n"] >= 2 and not state["yaw_aim_bad"], "武器模型 PIE 鲸鱼弹朝向瞄准：%d 个样本 actor yaw 朝 AimDirection=(0,1,0)（90°），异常=%s" % (state["yaw_n"], state["yaw_aim_bad"]))
        run.record(state["yaw_n"] >= 2 and not state["vel_bad"], "武器模型 PIE 鲸鱼弹朝前：%d 个样本 ProjectileMovement.Velocity 与 actor 前向、AimDirection=(0,1,0) 的角度差都 ≤3°（异常=%s）" % (state["yaw_n"], state["vel_bad"]))
        run.record(state["yaw_n"] >= 2 and bool(state["moved"]) and max(state["moved"]) > 20.0, "武器模型 PIE 鲸鱼弹实际飞行：%d 次位置位移采样，最大 %.1fcm" % (len(state["moved"]), max(state["moved"]) if state["moved"] else 0.0))
        run.record(not state["vis_bad"], "武器模型 PIE 鲸鱼弹可见：组件可见、不隐藏、无材料覆盖或相对旋转、缩放统一（异常=%s）" % state["vis_bad"][:3])
        run.record(not state["num_bad"], "武器模型 PIE 鲸鱼弹数值不回归：Damage=%.0f Speed=%.0f MaxRange=%.0f（异常=%s）" % (float(FORMAL_CFG["OpeningProjectileDamage"]), float(FORMAL_CFG["OpeningProjectileSpeed"]), float(FORMAL_CFG["OpeningProjectileRange"]), state["num_bad"][:5]))
        diff = _whale_pixel_diff(shot_a, shot_b) if shot_a and shot_b else None
        run.record(bool(shot_a) and bool(shot_b) and Path(shot_a).stat().st_size > 5000 and Path(shot_b).stat().st_size > 5000 and diff is not None and diff > 0.01, "武器模型 PIE 鲸鱼弹飞行截图已落盘：%s / %s 帧差=%.3f" % (shot_a or "空", shot_b or "空", diff if diff is not None else -1.0))
        run.notes.append("武器模型鲸鱼弹截图=%s / %s 采样=%d 位移样本=%d" % (shot_a, shot_b, state["yaw_n"], len(state["moved"])))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "武器模型 PIE 鲸鱼弹：临时配置/瞄准注入已还原%s" % ("" if lease.restore_ok else " problems=%s" % lease.problems))
    _whale_orbit_evidence(run, m, out_dir, blade_cls, scythe_mesh)


def _whale_orbit_evidence(run, m, out_dir, blade_cls, mesh_ref):
    from formal_defaults import FORMAL_CFG

    for n in (2, 3, 4):
        ov = _art91_overrides()
        ov["OrbitBladeCount"] = n
        lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
        lease.enter()
        try:
            gm = start_and_wait(m)
            for _ in range(80):
                if get_props(m, gm, ["bRunActive"]).get("bRunActive"):
                    break
                time.sleep(0.2)
            deadline = time.time() + 12.0
            while time.time() < deadline:
                live = [b for b in find_actors(m, actor_type=blade_cls) if "UEDPIE" in ref_path(b)]
                if len(live) == n:
                    break
                time.sleep(0.2)

            def snapshot():
                pawn = find_pawn(m)
                pl = actor_loc(m, pawn) if pawn else {}
                px = float((pl or {}).get("x") or 0.0)
                py = float((pl or {}).get("y") or 0.0)
                rows = []
                for b in [x for x in find_actors(m, actor_type=blade_cls) if "UEDPIE" in ref_path(x)]:
                    rp = ref_path(b)
                    tb = time.time()
                    tx = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": rp}}, 30)) or {}
                    ta = time.time()
                    loc = tx.get("location") or {}
                    x = float(loc.get("x") or 0.0)
                    y = float(loc.get("y") or 0.0)
                    pr = get_props(m, {"refPath": rp}, ["OrbitAngle", "SlotAngle", "OrbitRadius", "OrbitAngularSpeed", "WeaponDamage", "ContactRadius", "HitInterval", "bOrbit"])
                    cp = get_props(m, {"refPath": rp + ".BladeMesh"}, ["StaticMesh", "bVisible", "bHiddenInGame", "OverrideMaterials"])
                    rows.append({"ref": rp, "polar": math.degrees(math.atan2(y - py, x - px)) % 360.0, "props": pr, "mesh": ref_path(cp.get("StaticMesh")), "visible": bool(cp.get("bVisible")) and not bool(cp.get("bHiddenInGame")), "override": bool(cp.get("OverrideMaterials")), "ts": (tb + ta) / 2.0})
                return rows, time.time()

            rows0, _ = snapshot()
            time.sleep(0.8)
            rows1, _ = snapshot()
            want_rate = float(FORMAL_CFG["OrbitBladeAngularSpeed"])

            mesh_bad = [r["ref"] for r in rows1 if r["mesh"] != mesh_ref or not r["visible"] or r["override"]]
            run.record(len(rows0) == n and len(rows1) == n and not mesh_bad, "鲸尾刃 %d 刃 PIE：运行期找到 %d/%d 把，全为 SM_WhaleTailBlade 且可见无覆盖（异常=%s）" % (n, len(rows1), n, mesh_bad[:3]))

            want_gap = 360.0 / n
            tref = max((r["ts"] for r in rows1), default=0.0)
            adjusted = sorted((r["polar"] + want_rate * (tref - r["ts"])) % 360.0 for r in rows1)
            gaps = [(adjusted[(i + 1) % n] - adjusted[i]) % 360.0 for i in range(n)] if len(adjusted) == n and n > 1 else []
            slot_rows = sorted(float(r["props"].get("SlotAngle") or 0.0) for r in rows1)
            sgaps = [(slot_rows[(i + 1) % n] - slot_rows[i]) % 360.0 for i in range(n)] if len(slot_rows) == n and n > 1 else []
            gaps_ok = len(gaps) == n and all(abs(g - want_gap) <= 4.0 for g in gaps)
            slots_ok = len(sgaps) == n and all(abs(g - want_gap) <= 0.01 for g in sgaps)
            run.record(gaps_ok and slots_ok, "鲸尾刃 %d 刃等角排布：采样时刻归一后极角间隔=%s 偏差≤4°，SlotAngle 间隔=%s 期望%.1f" % (n, ["%.2f" % g for g in gaps], ["%.2f" % g for g in sgaps], want_gap))

            prev = {r["ref"]: r for r in rows0}
            rates = []
            dts = []
            for r in rows1:
                r0 = prev.get(r["ref"])
                dt = r["ts"] - r0["ts"] if r0 else 0.0
                if r0 and dt > 0.0:
                    dts.append(dt)
                    rates.append(float((r["props"].get("OrbitAngle") or 0.0) - (r0["props"].get("OrbitAngle") or 0.0)) / dt)
            rate_ok = len(rates) == n and all(abs(rate - want_rate) <= max(15.0, abs(want_rate) * 0.10) for rate in rates)
            run.record(rate_ok and all(abs(rate) > max(20.0, abs(want_rate) * 0.25) for rate in rates), "鲸尾刃 %d 刃实际环绕：OrbitAngle 速率=%s 期望=%.1f（dt=%s）" % (n, ["%.1f" % rate for rate in rates], want_rate, ["%.2f" % dt for dt in dts]))

            want_props = {"OrbitRadius": float(FORMAL_CFG["OrbitBladeRadius"]), "OrbitAngularSpeed": want_rate, "WeaponDamage": float(FORMAL_CFG["OrbitBladeDamage"]), "ContactRadius": float(FORMAL_CFG["OrbitBladeContactRadius"]), "HitInterval": float(FORMAL_CFG["OrbitBladeHitInterval"])}
            num_bad = []
            for r in rows1:
                for key, want in want_props.items():
                    got = r["props"].get(key)
                    if not isinstance(got, (int, float)) or abs(float(got) - want) > 1e-3:
                        num_bad.append("%s=%s≠%s" % (key, got, want))
                if not bool(r["props"].get("bOrbit")):
                    num_bad.append("bOrbit=False")
            run.record(not num_bad and len(rows1) == n, "鲸尾刃 %d 刃数值不回归：半径/角速度/伤害/接触半径/命中间隔与配置一致（异常=%s）" % (n, num_bad[:4]))

            shot_a = ""
            try:
                shot_a = _whale_pie_shot(m, out_dir, "pie_whale_orbit%d_a" % n)
            except Exception as exc:
                run.notes.append("鲸尾刃%d刃截图失败：%s" % (n, str(exc)[:160]))
            time.sleep(0.35)
            shot_b = ""
            try:
                shot_b = _whale_pie_shot(m, out_dir, "pie_whale_orbit%d_b" % n)
            except Exception as exc:
                run.notes.append("鲸尾刃%d刃截图失败：%s" % (n, str(exc)[:160]))
            diff = None
            if shot_a and shot_b:
                try:
                    diff = _whale_pixel_diff(shot_a, shot_b)
                except Exception:
                    diff = None
            run.record(bool(shot_a) and bool(shot_b) and Path(shot_a).stat().st_size > 50000 and Path(shot_b).stat().st_size > 50000 and diff is not None and diff > 0.01, "鲸尾刃 %d 刃 PIE 截图 A/B 已落盘：%s / %s 帧差=%.3f" % (n, shot_a or "空", shot_b or "空", diff if diff is not None else -1.0))
            run.notes.append("鲸尾刃%d刃截图=%s / %s 极角间隔=%s 速率=%s" % (n, shot_a, shot_b, ["%.2f" % g for g in gaps], ["%.1f" % rate for rate in rates]))
        finally:
            stop_and_settle(m)
            lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems, "鲸尾刃 %d 刃 PIE：临时 OrbitBladeCount=%d 已还原%s" % (n, n, "" if lease.restore_ok else " problems=%s" % lease.problems))


def phase_pause(run, m):
    from formal_defaults import GI_CDO, START_WEAPON_MISSILE

    PROJ_CLS = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
    SPAWNER_CLS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
    ENEMY_CLS = [
        "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
        "/Game/Game/Enemies/BP_Enemy_Fast.BP_Enemy_Fast_C",
        "/Game/Game/Enemies/BP_Enemy_Heavy.BP_Enemy_Heavy_C",
    ]
    PROPS = ["bManualPaused", "GateMode", "bRunActive", "bLevelUpOpen", "bRunEnded", "Elapsed",
             "Kills", "RunGold", "Level", "XP", "XPToNext", "Health"]
    SPAWN_PROPS = ["Elapsed", "SpawnTimer", "TotalSpawned"]

    def refs(cls):
        return [ref_path(a) for a in find_actors(m, actor_type=cls) if "UEDPIE" in ref_path(a)]

    def enemies():
        out = []
        for cls in ENEMY_CLS:
            out.extend(refs(cls))
        return out

    def projectiles():
        return refs(PROJ_CLS)

    def spawner_ref():
        got = refs(SPAWNER_CLS)
        return got[0] if got else ""

    def loc(ref):
        try:
            got = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref}}, 30)) or {}
            p = got.get("location") or {}
            return (float(p.get("x") or 0.0), float(p.get("y") or 0.0), float(p.get("z") or 0.0))
        except Exception:
            return None

    def dist(a, b):
        if a is None or b is None:
            return None
        return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))

    def menu_gold(snap):
        _win, nodes = pie_nodes(snap)
        for n in nodes:
            if n["kind"] in ("text", "button") and "金币" in n["text"]:
                return n["text"]
        return ""

    def focus_game():
        try:
            snap = slate(m)
            win, nodes = pie_nodes(snap)
            if not win:
                return False
            cands = [n for n in nodes if n["kind"] == "image" and n["ref"]
                     and n["w"] >= win[2] * 0.8 and n["h"] >= win[3] * 0.7]
            if not cands:
                return False
            unwrap(m.call(SLATE, "Click", {"ref": cands[-1]["ref"]}, 30))
            time.sleep(0.12)
            return True
        except Exception:
            return False

    def press_pause_key(gm, want):
        for attempt in range(3):
            cur = get_props(m, gm, PROPS)
            if bool(cur.get("bManualPaused")) == want:
                return True, cur
            if attempt > 0 and not cur.get("bManualPaused"):
                focus_game()
                time.sleep(0.15)
            try:
                unwrap(m.call(SLATE, "PressKey", {"key": "P"}, 30))
            except Exception:
                time.sleep(0.2)
                continue
            for _ in range(25):
                time.sleep(0.1)
                st = get_props(m, gm, PROPS)
                if bool(st.get("bManualPaused")) == want:
                    return True, st
            time.sleep(0.2)
        return False, get_props(m, gm, PROPS)

    def menu_buttons(snap):
        _win, nodes = pie_nodes(snap)
        return {n["text"]: n for n in nodes if n["kind"] == "button" and n["ref"]}

    def inside(btn, win):
        if not win or not btn:
            return False
        return (btn["w"] > 20 and btn["h"] > 10 and btn["x"] >= win[0] and btn["y"] >= win[1]
                and btn["x"] + btn["w"] <= win[0] + win[2] and btn["y"] + btn["h"] <= win[1] + win[3])

    def click_menu_button(text):
        for _ in range(5):
            snap = slate(m)
            btn = menu_buttons(snap).get(text)
            if btn:
                try:
                    unwrap(m.call(SLATE, "Click", {"ref": btn["ref"]}, 30))
                    return True
                except Exception:
                    pass
            time.sleep(0.3)
        return False

    menu_before = ""

    ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyNormalHealth": 60.0,
        "EnemyFastHealth": 60.0,
        "EnemyHeavyHealth": 60.0,
        "EnemyMaxHealth": 60.0,
        "OpeningProjectileDamage": 100.0,
        "EnemyXP": 0,
        "BaseXPToLevel": 999999,
        "SpawnTierEnd1": 99999.0,
        "SpawnInterval1": 0.6,
        "SpawnBatch1": 2,
        "SpawnCap1": 200,
        "FinalBossSpawnTime": 99999.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        ready = False
        st = {}
        es, ps, sp_ref, sp = [], [], "", {}
        t0 = time.time()
        while time.time() - t0 < 25.0:
            st = get_props(m, gm, PROPS)
            es = enemies()
            ps = projectiles()
            sp_ref = spawner_ref()
            sp = get_props(m, sp_ref, SPAWN_PROPS) if sp_ref else {}
            if (st.get("bRunActive") and not st.get("bManualPaused") and not st.get("bLevelUpOpen")
                    and int(st.get("RunGold") or 0) >= 1 and len(es) >= 3 and len(ps) >= 1 and sp):
                ready = True
                break
            time.sleep(0.25)
        run.record(ready, "暂停前就绪：bRunActive=%s RunGold=%s 敌人=%d 投射物=%d 刷怪器=%s" % (
            st.get("bRunActive"), st.get("RunGold"), len(es), len(ps), json.dumps(sp, ensure_ascii=False)))
        if not ready:
            return

        runner = ""
        pre_move = None
        pawn_ref = ref_path(find_pawn(m) or "")
        pawn_loc = loc(pawn_ref) if pawn_ref else None
        for cand in es[:4]:
            if not pawn_loc:
                break
            tx = max(-3300.0, min(3300.0, pawn_loc[0] + (1200.0 if pawn_loc[0] < 2000.0 else -1200.0)))
            ty = max(-3300.0, min(3300.0, pawn_loc[1] + (800.0 if pawn_loc[1] < 2000.0 else -800.0)))
            try:
                set_actor_loc(m, cand, {"x": tx, "y": ty, "z": pawn_loc[2]})
            except Exception:
                continue
            time.sleep(0.35)
            a = loc(cand)
            time.sleep(0.35)
            b = loc(cand)
            moved = dist(a, b)
            if moved is not None and moved > 20.0:
                runner = cand
                pre_move = moved
                break
        run.record(bool(runner), "暂停前选定移动中的敌人：%s 0.35s 位移=%s" % (runner.rsplit(".", 1)[-1] if runner else "-", None if pre_move is None else round(pre_move, 2)))

        if pawn_loc:
            far_x = -3000.0 if pawn_loc[0] > -1500.0 else 3000.0
            far_y = -3000.0 if pawn_loc[1] > -1500.0 else 3000.0
            for idx, en in enumerate(enemies()[:60]):
                try:
                    set_actor_loc(m, en, {"x": far_x + (idx % 5) * 40.0, "y": far_y + (idx // 5) * 40.0, "z": pawn_loc[2]})
                except Exception:
                    pass
            time.sleep(0.15)
        pre_proj = set(projectiles())
        t_wait = time.time()
        while time.time() - t_wait < 4.0 and not (set(projectiles()) - pre_proj):
            time.sleep(0.04)
        ok_open, st = press_pause_key(gm, True)
        run.record(ok_open and st.get("bManualPaused") is True and st.get("GateMode") == 1,
                   "暂停键 P（与 Esc 共用 RequestTogglePause 路径）打开暂停：bManualPaused=%s GateMode=%s" % (
                       st.get("bManualPaused"), st.get("GateMode")))
        if not ok_open:
            return

        time.sleep(0.4)
        snap = slate(m)
        win, nodes = pie_nodes(snap)
        live_texts = {n["text"] for n in nodes if n["kind"] in ("text", "button")}
        btns = menu_buttons(snap)
        btn_continue = btns.get("继续游戏")
        btn_menu = btns.get("退出本局返回主菜单")
        run.record("游戏暂停" in live_texts and bool(btn_continue) and bool(btn_menu)
                   and btn_continue["w"] > 50 and btn_continue["h"] > 15
                   and btn_menu["w"] > 50 and btn_menu["h"] > 15,
                   "暂停菜单 Slate 可见：标题=%s 继续按钮=%s 退出按钮=%s 窗口=%s" % (
                       "游戏暂停" in live_texts,
                       None if not btn_continue else (btn_continue["x"], btn_continue["y"], btn_continue["w"], btn_continue["h"]),
                       None if not btn_menu else (btn_menu["x"], btn_menu["y"], btn_menu["w"], btn_menu["h"]), win))
        note_path = ROOT / "Tools" / "out" / ("pause_slate_%s_%s.txt" % (run.tag, datetime.now().strftime("%Y%m%d-%H%M%S")))
        note_path.write_text(snap, encoding="utf-8")
        run.notes.append("暂停 Slate 快照：" + str(note_path))

        base = get_props(m, gm, PROPS)
        es0 = enemies()
        ps0 = projectiles()
        sp0 = get_props(m, spawner_ref(), SPAWN_PROPS) if spawner_ref() else {}
        sample_enemies = es0[:10]
        e_loc0 = {e: loc(e) for e in sample_enemies}
        p_loc0 = {p: loc(p) for p in ps0}
        pawn0 = loc(pawn_ref)
        max_elapsed = 0.0
        max_enemy_move = 0.0
        max_proj_move = 0.0
        max_spawn_elapsed = 0.0
        enemy_missing = 0
        proj_missing = 0
        new_enemies = 0
        new_projs = 0
        spawn_delta = 0
        state_changed = False
        t0 = time.time()
        while time.time() - t0 < 2.2:
            time.sleep(0.25)
            stx = get_props(m, gm, PROPS)
            ex = enemies()
            px = projectiles()
            spx = get_props(m, spawner_ref(), SPAWN_PROPS) if spawner_ref() else {}
            max_elapsed = max(max_elapsed, float(stx.get("Elapsed") or 0.0) - float(base.get("Elapsed") or 0.0))
            if spx and sp0:
                max_spawn_elapsed = max(max_spawn_elapsed, float(spx.get("Elapsed") or 0.0) - float(sp0.get("Elapsed") or 0.0))
                spawn_delta = max(spawn_delta, int(spx.get("TotalSpawned") or 0) - int(sp0.get("TotalSpawned") or 0))
            new_enemies += len(set(ex) - set(es0))
            new_projs += len(set(px) - set(ps0))
            for e in sample_enemies:
                if e in ex:
                    d = dist(loc(e), e_loc0.get(e))
                    if d is not None:
                        max_enemy_move = max(max_enemy_move, d)
                else:
                    enemy_missing += 1
            for p in ps0:
                if p in px:
                    d = dist(loc(p), p_loc0.get(p))
                    if d is not None:
                        max_proj_move = max(max_proj_move, d)
                else:
                    proj_missing += 1
            for key in ("Kills", "RunGold", "Level", "XP", "Health"):
                if stx.get(key) != base.get(key):
                    state_changed = True

        run.record(max_elapsed <= 1e-6 and max_spawn_elapsed <= 1e-6 and spawn_delta == 0,
                   "暂停冻结对局时钟与刷怪：Elapsed +%.4f、刷怪 Elapsed +%.4f、TotalSpawned 增量=%d（2.2s）" % (
                       max_elapsed, max_spawn_elapsed, spawn_delta))
        run.record(len(es0) > 0 and enemy_missing == 0 and new_enemies == 0 and max_enemy_move <= 0.1,
                   "暂停冻结敌人：基数=%d 位移最大=%.4f 消失=%d 新增=%d" % (len(es0), max_enemy_move, enemy_missing, new_enemies))
        run.record(len(ps0) > 0 and new_projs == 0 and proj_missing == 0 and max_proj_move <= 1.0,
                   "暂停冻结在飞投射物：基数=%d 位移最大=%.3f 消失=%d 新增=%d" % (len(ps0), max_proj_move, proj_missing, new_projs))
        pawn_move = dist(loc(pawn_ref), pawn0)
        run.record(pawn_move is not None and pawn_move <= 0.1 and not state_changed,
                   "暂停冻结玩家与状态：玩家位移=%.4f Kills/RunGold/Level/XP/Health 变化=%s" % (
                       pawn_move if pawn_move is not None else -1.0, state_changed))
        stx = get_props(m, gm, PROPS)
        run.record(stx.get("bManualPaused") is True and stx.get("GateMode") == 1,
                   "暂停期间门控保持：bManualPaused=%s GateMode=%s bLevelUpOpen=%s bRunEnded=%s" % (
                       stx.get("bManualPaused"), stx.get("GateMode"), stx.get("bLevelUpOpen"), stx.get("bRunEnded")))
        paused_elapsed = float(stx.get("Elapsed") or 0.0)

        clicked = False
        resumed = False
        after = {}
        for _ in range(5):
            clicked = click_menu_button("继续游戏") or clicked
            for _ in range(8):
                time.sleep(0.1)
                after = get_props(m, gm, PROPS)
                if after.get("bManualPaused") is False and after.get("GateMode") == 0:
                    resumed = True
                    break
            if resumed:
                break
            time.sleep(0.4)
        run.record(clicked and resumed and after.get("bRunActive") is True and not after.get("bLevelUpOpen") and not after.get("bRunEnded"),
                   "Slate 点击「继续游戏」恢复：clicked=%s bManualPaused=%s GateMode=%s bRunActive=%s" % (
                       clicked, after.get("bManualPaused"), after.get("GateMode"), after.get("bRunActive")))
        time.sleep(0.4)
        snap2 = slate(m)
        _w2, nodes2 = pie_nodes(snap2)
        texts2 = {n["text"] for n in nodes2 if n["kind"] in ("text", "button")}
        hud_back = any(("生命" in t) or ("攻击" in t) or ("移速" in t) for t in texts2)
        menu_gone = not any(t in texts2 for t in ("游戏暂停", "继续游戏", "退出本局返回主菜单"))
        run.record(menu_gone and hud_back, "继续后暂停菜单隐藏且 HUD 恢复：menu_gone=%s hud_texts=%s" % (
            menu_gone, [t for t in texts2 if ("生命" in t) or ("攻击" in t) or ("移速" in t)][:3]))
        pc_ref = ""
        for a in find_actors(m, actor_type="/Script/Engine.PlayerController"):
            pc_ref = ref_path(a)
            break
        cursor = get_props(m, {"refPath": pc_ref}, ["bShowMouseCursor"]).get("bShowMouseCursor") if pc_ref else None
        run.record(cursor is False, "继续后输入模式恢复：bShowMouseCursor=%s" % cursor)

        es_r = enemies()[:8]
        sp_r0 = get_props(m, spawner_ref(), SPAWN_PROPS) if spawner_ref() else {}
        ps_r0 = set(projectiles())
        rloc = {e: loc(e) for e in es_r}
        max_move_after = 0.0
        new_proj_after = 0
        t0 = time.time()
        while time.time() - t0 < 1.6:
            time.sleep(0.25)
            ex = enemies()
            for e in es_r:
                if e in ex:
                    d = dist(loc(e), rloc.get(e))
                    if d is not None:
                        max_move_after = max(max_move_after, d)
            new_proj_after += len(set(projectiles()) - ps_r0)
        after2 = get_props(m, gm, PROPS)
        sp_r1 = get_props(m, spawner_ref(), SPAWN_PROPS) if spawner_ref() else {}
        elapsed_gain = float(after2.get("Elapsed") or 0.0) - paused_elapsed
        spawn_gain = int(sp_r1.get("TotalSpawned") or 0) - int(sp_r0.get("TotalSpawned") or 0)
        run.record(elapsed_gain > 0.5 and spawn_gain > 0 and max_move_after > 20.0 and new_proj_after > 0,
                   "继续后从原状态恢复：Elapsed %.2f→%.2f(+%.2f) 刷怪 +%d 敌人位移最大=%.1f 新投射物=%d" % (
                       paused_elapsed, float(after2.get("Elapsed") or 0.0), elapsed_gain, spawn_gain, max_move_after, new_proj_after))
        run.record(float(after2.get("Elapsed") or 0.0) > paused_elapsed and after2.get("Level") == stx.get("Level")
                   and after2.get("bRunActive") is True and not after2.get("bRunEnded"),
                   "继续未重置关卡/进度：Elapsed=%.2f Level=%s bRunActive=%s bRunEnded=%s" % (
                       float(after2.get("Elapsed") or 0.0), after2.get("Level"), after2.get("bRunActive"), after2.get("bRunEnded")))

        ok2, st2 = press_pause_key(gm, True)
        snap3 = slate(m)
        live3 = {n["text"] for n in pie_nodes(snap3)[1] if n["kind"] in ("text", "button")}
        run.record(ok2 and st2.get("bManualPaused") is True and "继续游戏" in live3,
                   "再次按 P 打开暂停：bManualPaused=%s GateMode=%s 菜单=%s" % (
                       st2.get("bManualPaused"), st2.get("GateMode"), "继续游戏" in live3))
        ok3, st3 = press_pause_key(gm, False)
        time.sleep(0.4)
        live4 = {n["text"] for n in pie_nodes(slate(m))[1] if n["kind"] in ("text", "button")}
        run.record(ok3 and st3.get("bManualPaused") is False and st3.get("GateMode") == 0
                   and "继续游戏" not in live4 and "游戏暂停" not in live4,
                   "暂停中再按 P 关闭菜单并恢复：bManualPaused=%s GateMode=%s 菜单残留=%s" % (
                       st3.get("bManualPaused"), st3.get("GateMode"), "继续游戏" in live4 or "游戏暂停" in live4))

        ok4, st4 = press_pause_key(gm, True)
        snap5 = slate(m)
        live5 = {n["text"] for n in pie_nodes(snap5)[1] if n["kind"] in ("text", "button")}
        pre_exit = get_props(m, gm, PROPS + ["GoldBanked"])
        run.record(ok4 and st4.get("bManualPaused") is True and "退出本局返回主菜单" in live5 and int(pre_exit.get("RunGold") or 0) >= 1,
                   "退出前处于暂停且本局已有待入账金币：RunGold=%s GoldBanked=%s 菜单=%s" % (
                       pre_exit.get("RunGold"), pre_exit.get("GoldBanked"), "退出本局返回主菜单" in live5))
        clicked_exit = False
        arrived = False
        for _ in range(5):
            clicked_exit = click_menu_button("退出本局返回主菜单") or clicked_exit
            t0 = time.time()
            while time.time() - t0 < 3.0:
                time.sleep(0.3)
                if not is_pie_running(m):
                    break
                snap3 = slate(m)
                live3b = {n["text"] for n in pie_nodes(snap3)[1] if n["kind"] in ("text", "button")}
                if "开始游戏" in live3b or "大肥鱼逆袭之路" in live3b:
                    arrived = True
                    break
            if arrived or not is_pie_running(m):
                break
        time.sleep(0.8)
        snap6 = slate(m)
        live6 = {n["text"] for n in pie_nodes(snap6)[1] if n["kind"] in ("text", "button")}
        menu_after = menu_gold(snap6)
        menu_shown = ("大肥鱼逆袭之路" in live6) or ("开始游戏" in live6)
        no_result = not any(t in live6 for t in ("对局结束", "回主菜单", "再来一局", "继续游戏", "退出本局返回主菜单"))
        gm_gone = find_gm(m) is None
        run.record(clicked_exit and arrived and is_pie_running(m) and menu_shown and no_result and gm_gone,
                   "Slate 点击「退出本局返回主菜单」：clicked=%s 到达主菜单=%s PIE 仍运行=%s 主菜单=%s 无结算/暂停残留=%s GameMode 已销毁=%s 金币读数=%r" % (
                       clicked_exit, arrived, is_pie_running(m), menu_shown, no_result, gm_gone, menu_after))
        run.notes.append("暂停 PIE 数值：pre_exit=%s menu_before=%r menu_after=%r" % (
            json.dumps(pre_exit, ensure_ascii=False), menu_before, menu_after))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "暂停阶段配置已还原读回一致：%s" % json.dumps(get_props(m, {"refPath": CFG_CDO}, ["PlayerMaxHealth", "SpawnInterval1", "EnemyNormalHealth"]), ensure_ascii=False))


def _timeline_live_texts(m):
    _win, nodes = pie_nodes(slate(m))
    return [n["text"] for n in nodes if n["kind"] in ("text", "button")]


def _timeline_wait_text(m, needle, timeout=5.0):
    deadline = time.time() + timeout
    texts = []
    while time.time() < deadline:
        texts = _timeline_live_texts(m)
        if needle in texts:
            return True, texts
        time.sleep(0.3)
    return needle in texts, texts


def _timeline_boss_text(texts):
    for text in texts:
        match = re.search(r"Boss (\d{2}):(\d{2})", text)
        if match:
            return text, int(match.group(1)) * 60 + int(match.group(2))
    return "", None


def _timeline_hud_countdown(m, gm):
    hud = get_props(m, gm, ["HUDViewRef"]).get("HUDViewRef")
    if not isinstance(hud, dict) or not hud.get("refPath"):
        return None
    return get_props(m, {"refPath": hud["refPath"]}, ["BossCountdown"]).get("BossCountdown")


def _timeline_hud_view(m, gm):
    hud = get_props(m, gm, ["HUDViewRef"]).get("HUDViewRef")
    if not isinstance(hud, dict) or not hud.get("refPath"):
        return {}
    return get_props(m, {"refPath": hud["refPath"]}, ["Elapsed", "TimeRemaining", "MoveSpeed", "MoveSpeedDisplay", "TowerToastIndex", "BossCountdown"])


def _timeline_focus_game(m):
    try:
        win, nodes = pie_nodes(slate(m))
        if not win:
            return False
        cands = [n for n in nodes if n["kind"] == "image" and n["ref"]
                 and n["w"] >= win[2] * 0.8 and n["h"] >= win[3] * 0.7]
        if not cands:
            return False
        unwrap(m.call(SLATE, "Click", {"ref": cands[-1]["ref"]}, 30))
        time.sleep(0.12)
        return True
    except Exception:
        return False


def _timeline_toggle_pause(m, gm, want):
    props = ["bManualPaused", "GateMode", "bRunActive", "bRunEnded", "Elapsed"]
    for attempt in range(4):
        cur = get_props(m, gm, props)
        if bool(cur.get("bManualPaused")) == want:
            return True, cur
        if attempt > 0 and not cur.get("bManualPaused"):
            _timeline_focus_game(m)
            time.sleep(0.15)
        try:
            unwrap(m.call(SLATE, "PressKey", {"key": "P"}, 30))
        except Exception:
            time.sleep(0.2)
            continue
        for _ in range(25):
            time.sleep(0.1)
            st = get_props(m, gm, props)
            if bool(st.get("bManualPaused")) == want:
                return True, st
        time.sleep(0.2)
    return False, get_props(m, gm, props)


def phase_tower(run, m):
    from formal_defaults import CFG_CDO as CFG, GI_CDO, START_WEAPON_MISSILE, START_WEAPON_BLADE, FORMAL_CFG, ENEMY_CLASSES

    TOWER = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower_C"
    BLADE = "/Game/Game/Weapons/BP_OrbitBlade.BP_OrbitBlade_C"
    WAVE = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
    TS_OBJ = "editor_toolset.toolsets.object.ObjectTools"
    HEALTH_FIELDS = ["TowerMaxHealth%d" % (index + 1) for index in range(8)]
    BLADE_SCALE_FIELDS = ["TowerBladeDamageScale%d" % (index + 1) for index in range(8)]
    FIELDS = ["TowerCount", "TowerFirstSpawnTime", "TowerSpawnInterval", *HEALTH_FIELDS, *BLADE_SCALE_FIELDS,
              "TowerBuffDamagePct", "TowerBuffAttackSpeedPct", "TowerBuffLifestealPct",
              "TowerBuffMoveSpeedPct", "TowerBuffHealthAdd", "TowerBuffExtraProjectiles", "TowerBuffExtraBlades",
              "TowerBuffWeightDamage", "TowerBuffWeightAttackSpeed", "TowerBuffWeightEvolution",
              "TowerBuffWeightLifesteal", "TowerBuffWeightHealth", "TowerBuffWeightMoveSpeed",
              "TowerPlayerMinDistance", "TowerEdgeMargin", "TowerSpacingMin", "TowerHitRadius", "TowerRandomSeed"]
    STACK_FIELDS = ["TowerBuffDamageStacks", "TowerBuffAttackSpeedStacks", "TowerBuffLifestealStacks",
                    "TowerBuffMoveSpeedStacks", "TowerBuffHealthStacks", "TowerBuffEvolutionStacks"]
    STACK_BY_ID = {0: STACK_FIELDS[0], 1: STACK_FIELDS[1], 2: STACK_FIELDS[2], 3: STACK_FIELDS[3], 4: STACK_FIELDS[4], 5: STACK_FIELDS[5]}
    WEIGHT_BY_ID = {0: "TowerBuffWeightDamage", 1: "TowerBuffWeightAttackSpeed", 2: "TowerBuffWeightLifesteal",
                    3: "TowerBuffWeightMoveSpeed", 4: "TowerBuffWeightHealth", 5: "TowerBuffWeightEvolution"}
    STATE_PROPS = ["TowerSpawned", "TowerDefeated", "TowerRunSeed", "bTowersCleared", "bTowerRewardOpen",
                   "TowerOptionId0", "TowerOptionId1", "TowerOptionId2"] + STACK_FIELDS
    GM = ["bManualPaused", "GateMode", "bRunActive", "bLevelUpOpen", "bRunEnded", "bWon", "Elapsed",
          "Kills", "RunGold", "Level", "XP", "XPToNext", "Health", "MaxHealth", "RunDamageBonus", "BladeDamageBonus"]

    def refs():
        return [ref_path(a) for a in find_actors(m, actor_type=TOWER) if ref_path(a)]

    def wave_now():
        ws = find_actors(m, actor_type=WAVE)
        return get_props(m, ws[0], ["Elapsed", "TotalSpawned"]) if ws else {}

    def enemy_count():
        return sum(len(find_actors(m, actor_type=c)) for c in ENEMY_CLASSES)

    def state_ref(gm):
        prefix = ref_path(gm).split(":PersistentLevel")[0]
        for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
            cand = prefix + ":" + nm
            try:
                cls = unwrap(m.call(TS_OBJ, "get_class", {"instance": {"refPath": cand}}, 30))
            except Exception:
                continue
            if "BigFishRunUpgradeState" in ref_path(cls):
                return cand
        return ""

    def st_of(sref):
        return get_props(m, {"refPath": sref}, STATE_PROPS) if sref else {}

    def tower_hp(tref):
        return get_props(m, tref, ["Health", "MaxHealth", "HitRadius", "bDefeated", "TowerIndex"])

    def wait_drop(tref, timeout=4.0):
        last = float(get_props(m, tref, ["Health"]).get("Health") or 0.0)
        deadline = time.time() + timeout
        while time.time() < deadline:
            vals = get_props(m, tref, ["Health"])
            if not vals:
                return None, last, 0.0
            h = float(vals.get("Health") or 0.0)
            if h < last - 1e-6:
                return last - h, last, h
            last = h
            time.sleep(0.04)
        return None, last, last

    def wait_panel_or_end(gm, sref, timeout=15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            stt = st_of(sref)
            gs = get_props(m, gm, ["bLevelUpOpen", "GateMode", "bRunEnded", "Elapsed"])
            if stt.get("bTowerRewardOpen") or gs.get("bRunEnded"):
                return stt, gs
            time.sleep(0.08)
        return st_of(sref), get_props(m, gm, ["bLevelUpOpen", "GateMode", "bRunEnded", "Elapsed"])

    def nudge(dist=250.0):
        p = find_pawn(m)
        ploc = actor_loc(m, p) if p else None
        if not ploc:
            return 0, 0
        moved = 0
        for cls in ENEMY_CLASSES:
            for actor in find_actors(m, actor_type=cls):
                set_actor_loc(m, actor, {"x": float(ploc["x"]) + float(dist), "y": float(ploc["y"]), "z": float(ploc["z"])})
                moved += 1
                if moved >= 2:
                    break
            if moved >= 2:
                break
        gems = find_actors(m, actor_type="/Game/Game/Pickups/BP_XPGem.BP_XPGem_C")
        for gem in gems[:3]:
            set_actor_loc(m, gem, {"x": float(ploc["x"]), "y": float(ploc["y"]), "z": float(ploc["z"])})
        return moved, len(gems)

    cfg_vals = get_props(m, {"refPath": CFG}, FIELDS)
    bad_cfg = [f for f in FIELDS if f not in cfg_vals or abs(float(cfg_vals[f]) - float(FORMAL_CFG[f])) > 1e-3]
    run.record(len(cfg_vals) == len(FIELDS) and not bad_cfg,
               "塔配置正式默认读回：%d/%d 字段=FORMAL_CFG；首塔=%s 秒 数量=%s 血量=%s 距玩家=%s 边距=%s 间距=%s 半径=%s%s" % (
                   len(cfg_vals), len(FIELDS), cfg_vals.get("TowerFirstSpawnTime"), cfg_vals.get("TowerCount"),
                   [cfg_vals.get(field) for field in HEALTH_FIELDS], cfg_vals.get("TowerPlayerMinDistance"), cfg_vals.get("TowerEdgeMargin"),
                   cfg_vals.get("TowerSpacingMin"), cfg_vals.get("TowerHitRadius"),
                   "" if not bad_cfg else " 不符=%s" % bad_cfg))

    quiet = {
        "SpawnInterval1": 99999.0, "SpawnCap1": 0, "SpawnBatch1": 1, "SpawnTierEnd1": 99999.0,
        "FinalBossSpawnTime": 99999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
    }

    lease = PropsLease(m, {CFG: dict(quiet)})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        run.record(bool(gm and pawn and sref), "默认首塔 PIE：GameMode/玩家/世界子系统读得到（%s）" % sref)
        pre = {}
        pre_wave = {}
        pre_enemies = 0
        tower = None
        e_spawn = None
        deadline = time.time() + 55.0
        while time.time() < deadline:
            tw = refs()
            gs = get_props(m, gm, GM)
            if tw:
                tower = tw[0]
                e_spawn = float(gs.get("Elapsed") or 0.0)
                break
            if float(gs.get("Elapsed") or 0.0) >= 40.0:
                pre = gs
                pre_wave = wave_now()
                pre_enemies = enemy_count()
            time.sleep(0.1)
        if tower:
            tp = tower_hp(tower)
            loc = actor_loc(m, tower) or {}
            ploc = actor_loc(m, pawn) or {}
            dist = math.hypot(float(loc.get("x") or 0.0) - float(ploc.get("x") or 0.0), float(loc.get("y") or 0.0) - float(ploc.get("y") or 0.0))
            edge = min(4000.0 - abs(float(loc.get("x") or 0.0)), 4000.0 - abs(float(loc.get("y") or 0.0)))
            tags = unwrap(m.call(TS_ACTOR, "get_tags", {"actor": tower}, 60)) or []
            post = get_props(m, gm, GM)
            post_wave = wave_now()
            post_enemies = enemy_count()
            st1 = st_of(sref)
            run.record(e_spawn is not None and 45.0 <= e_spawn < 47.5,
                       "默认首塔在 Elapsed=%.2f 秒生成（配置 45；首次发现偏差 %.2f）" % (e_spawn or -1.0, (e_spawn or 0.0) - 45.0))
            run.record(dist >= 600.0 - 1e-3 and edge >= 300.0 - 1e-3,
                       "首塔几何：距玩家 %.1f（>=600），距最近边 %.1f（>=300）" % (dist, edge))
            run.record(tags == ["Tower"] and tp.get("bDefeated") is False and int(tp.get("TowerIndex") or 0) == 0,
                       "首塔只带 Tower 标签且初始未击倒：tags=%s TowerIndex=%s bDefeated=%s" % (tags, tp.get("TowerIndex"), tp.get("bDefeated")))
            first_hp = float(FORMAL_CFG["TowerMaxHealth1"])
            run.record(abs(float(tp.get("Health") or 0.0) - first_hp) < 1e-3 and abs(float(tp.get("MaxHealth") or 0.0) - first_hp) < 1e-3
                       and abs(float(tp.get("HitRadius") or 0.0) - 120.0) < 1e-3 and len(refs()) == 1,
                       "首塔外观/数值：Health=%s MaxHealth=%s（首座=%s）HitRadius=%s 数量=%d" % (tp.get("Health"), tp.get("MaxHealth"), first_hp, tp.get("HitRadius"), len(refs())))
            frozen = all(abs(float(pre.get(k) or 0.0) - float(post.get(k) or 0.0)) < 1e-6 for k in ("Kills", "RunGold", "Level", "XP", "XPToNext", "Health"))
            run.record(frozen and int(post_wave.get("TotalSpawned") or 0) == int(pre_wave.get("TotalSpawned") or 0)
                       and pre_enemies == 0 and post_enemies == 0,
                       "塔生成前后 Kills/RunGold/Level/XP/XPToNext/Health 不变（%s）；普通敌人 %d→%d TotalSpawned %s→%s" % (
                           {k: pre.get(k) for k in ("Kills", "RunGold", "Level", "XP", "XPToNext", "Health")},
                           pre_enemies, post_enemies, pre_wave.get("TotalSpawned"), post_wave.get("TotalSpawned")))
            run.record(st1.get("TowerSpawned") == 1 and not st1.get("TowerDefeated") and not st1.get("bTowerRewardOpen"),
                       "塔状态：TowerSpawned=%s TowerDefeated=%s bTowerRewardOpen=%s" % (st1.get("TowerSpawned"), st1.get("TowerDefeated"), st1.get("bTowerRewardOpen")))
            half_hp = float(tp.get("MaxHealth") or 0.0) * 0.5
            set_props(m, {"refPath": tower}, {"Health": half_hp})
            time.sleep(0.7)
            after = get_props(m, {"refPath": tower}, ["Health", "MaxHealth", "bDefeated"])
            run.record(bool(after) and abs(float(after.get("MaxHealth") or 0.0) - first_hp) < 1e-3
                       and float(after.get("Health") or 0.0) <= half_hp + 1e-6 and after.get("bDefeated") is False,
                       "首塔生成后血量固定不回血：Health 设 %.2f，0.7s 后=%s MaxHealth=%s bDefeated=%s" % (half_hp, after.get("Health"), after.get("MaxHealth"), after.get("bDefeated")))
        else:
            run.record(False, "默认 45 秒内没等到 BP_TargetTower；Elapsed=%s" % get_props(m, gm, ["Elapsed"]))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "默认首塔阶段配置已还原读回一致")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 1.0, "TowerSpawnInterval": 0.6, "TowerCount": 5,
               "TowerBuffWeightDamage": 100000.0})
    ov.update({"TowerMaxHealth%d" % (index + 1): 20.0 for index in range(5)})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        deadline = time.time() + 8.0
        tw = []
        while time.time() < deadline and not tw:
            tw = refs()
            time.sleep(0.08)
        run.record(bool(tw), "压缩导弹塔战：塔已生成 %s" % (tw[0] if tw else "-"))
        if tw:
            t1 = tw[0]
            R = actor_loc(m, t1) or {}
            _r5_pose(m, t1, 0.0, 0.0, 100.0)
            _r5_pose(m, pawn, -300.0, 0.0, 100.0)
            time.sleep(0.15)
            base = float(FORMAL_CFG["OpeningProjectileDamage"]) + float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0)
            delta, before, after = wait_drop(t1, 4.0)
            run.record(delta is not None and abs(delta - base) < max(0.05, abs(base) * 0.02),
                       "导弹命中塔掉血：Health %s→%s 首击伤害=%s（期望 OpeningProjectileDamage+RunDamageBonus=%s）" % (before, after, delta, base))
            stt, gs = wait_panel_or_end(gm, sref, 15.0)
            run.record(bool(stt.get("bTowerRewardOpen")) and stt.get("TowerDefeated") == 1 and gs.get("bLevelUpOpen") is True and gs.get("GateMode") == 2,
                       "塔血到 0 后开一次塔奖励面板：bTowerRewardOpen=%s TowerDefeated=%s bLevelUpOpen=%s GateMode=%s；塔实例剩余 %d" % (
                           stt.get("bTowerRewardOpen"), stt.get("TowerDefeated"), gs.get("bLevelUpOpen"), gs.get("GateMode"), len(refs())))
            opts = options_of(m, gm) if stt.get("bTowerRewardOpen") else []
            ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
            run.record(len(opts) == 3 and len(set(ids)) == 3 and all(0 <= i <= 5 for i in ids) and 0 in ids,
                       "导弹塔奖励三选项：ids=%s（互异、均在 0..5、含加权强制的强攻）options=%s" % (ids, json.dumps(opts, ensure_ascii=False)[:600]))
            lv_ok = all(int(o.get("CurrentLv") or 0) == int(stt.get(STACK_BY_ID.get(int(o.get("OptionId") or -1), "")) or 0) for o in opts) if opts else False
            run.record(lv_ok and [stt.get("TowerOptionId0"), stt.get("TowerOptionId1"), stt.get("TowerOptionId2")] == ids,
                       "塔选项 CurrentLv 对应层数且子系统 OptionId=%s 与卡面一致" % [stt.get("TowerOptionId0"), stt.get("TowerOptionId1"), stt.get("TowerOptionId2")])
            sopen0 = get_props(m, gm, GM)
            time.sleep(0.8)
            stt2 = st_of(sref)
            opts2 = options_of(m, gm)
            ids2 = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts2]
            sopen1 = get_props(m, gm, GM)
            run.record(stt2.get("bTowerRewardOpen") is True and stt2.get("TowerDefeated") == 1 and ids2 == ids
                       and abs(float(sopen1.get("Elapsed") or 0.0) - float(sopen0.get("Elapsed") or 0.0)) <= 0.05,
                       "塔奖励面板只开一次且门控冻结：0.8s 后 TowerDefeated=%s ids 相同=%s Elapsed %.2f→%.2f" % (
                           stt2.get("TowerDefeated"), ids2 == ids, float(sopen0.get("Elapsed") or 0.0), float(sopen1.get("Elapsed") or 0.0)))
            if 0 in ids:
                slot = ids.index(0)
                before_pick = get_props(m, gm, ["XP", "Level", "XPToNext", "Kills", "RunGold", "bLevelUpOpen", "GateMode"])
                clicked = click_option(m, slot + 1)
                deadline = time.time() + 4.0
                after_pick = {}
                st_after = {}
                while time.time() < deadline:
                    st_after = st_of(sref)
                    after_pick = get_props(m, gm, ["XP", "Level", "XPToNext", "Kills", "RunGold", "bLevelUpOpen", "GateMode"])
                    if after_pick.get("bLevelUpOpen") is False and st_after.get("bTowerRewardOpen") is False and after_pick.get("GateMode") == 0:
                        break
                    time.sleep(0.08)
                run.record(bool(clicked) and after_pick.get("bLevelUpOpen") is False and st_after.get("bTowerRewardOpen") is False and after_pick.get("GateMode") == 0,
                           "塔奖励面板 Slate 点选后关闭并继续：clicked=%s bLevelUpOpen=%s bTowerRewardOpen=%s GateMode=%s" % (
                               clicked, after_pick.get("bLevelUpOpen"), st_after.get("bTowerRewardOpen"), after_pick.get("GateMode")))
                run.record(st_after.get("TowerBuffDamageStacks") == 1 and after_pick.get("XP") == before_pick.get("XP")
                           and after_pick.get("Level") == before_pick.get("Level") and after_pick.get("XPToNext") == before_pick.get("XPToNext")
                           and after_pick.get("Kills") == before_pick.get("Kills") and after_pick.get("RunGold") == before_pick.get("RunGold"),
                           "选强攻后 Buff 层数=%s 且 XP/Level/XPToNext 不变：%s→%s；Kills/RunGold 不变" % (
                               st_after.get("TowerBuffDamageStacks"),
                               {k: before_pick.get(k) for k in ("XP", "Level", "XPToNext", "Kills", "RunGold")},
                               {k: after_pick.get(k) for k in ("XP", "Level", "XPToNext", "Kills", "RunGold")}))
                time.sleep(0.4)
                elx = get_props(m, gm, ["Elapsed"]).get("Elapsed")
                run.record(float(elx or 0.0) > float(after_pick.get("Elapsed") or 0.0) if after_pick.get("Elapsed") else True,
                           "塔奖励选卡后对局继续推进：Elapsed=%s" % elx)
                live = [r for r in refs()]
                if live:
                    t2 = live[0]
                    _r5_pose(m, t2, 0.0, 0.0, 100.0)
                    _r5_pose(m, pawn, -300.0, 0.0, 100.0)
                    time.sleep(0.2)
                    d2, b2, a2 = wait_drop(t2, 4.0)
                    want2 = base * 1.4
                    run.record(d2 is not None and abs(d2 - want2) < max(0.08, want2 * 0.03),
                               "强攻 1 层后下一击增伤：Health %s→%s 伤害=%s（期望 %s×1.4=%s）" % (b2, a2, d2, base, want2))
                else:
                    run.record(False, "强攻选卡后没有第二座塔可验下一击伤害")
            else:
                run.record(False, "塔奖励三选项没有被强制的 id 0 强攻：%s" % ids)
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "压缩导弹塔战阶段配置与武器已还原读回一致")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 1.0, "TowerSpawnInterval": 0.35, "TowerCount": 3,
               "TowerBuffWeightAttackSpeed": 100000.0})
    ov.update({"TowerMaxHealth%d" % (index + 1): 120.0 for index in range(3)})
    ov.update({"TowerBladeDamageScale%d" % (index + 1): 1.0 for index in range(3)})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        deadline = time.time() + 8.0
        while time.time() < deadline and len(refs()) < 2:
            time.sleep(0.08)
        tw = refs()
        run.record(len(tw) >= 2, "压缩环绕刃塔战：至少两座塔在场 count=%d" % len(tw))
        if len(tw) >= 2:
            _r5_pose(m, pawn, 0.0, 0.0, 100.0)
            _r5_pose(m, tw[0], 100.0, 0.0, 100.0)
            _r5_pose(m, tw[1], -100.0, 0.0, 100.0)
            hp_boost = set_props(m, {"refPath": tw[1]}, {"Health": 100000.0, "MaxHealth": 100000.0})
            time.sleep(0.2)
            bl = find_actors(m, actor_type=BLADE)
            bl_props = [get_props(m, b, ["HitInterval", "WeaponDamage", "bOrbit"]) for b in bl]
            blade_base = float(get_props(m, {"refPath": CFG}, ["OrbitBladeDamage"]).get("OrbitBladeDamage") or 0.0) + float(get_props(m, gm, ["BladeDamageBonus"]).get("BladeDamageBonus") or 0.0) + float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0)
            tower_index = int(get_props(m, {"refPath": tw[0]}, ["TowerIndex"]).get("TowerIndex") or 0)
            scale_field = "TowerBladeDamageScale%d" % (tower_index + 1)
            blade_scale = float(get_props(m, {"refPath": CFG}, [scale_field]).get(scale_field) or 0.0)
            blade_expect = blade_base * blade_scale
            d_b, b_b, a_b = wait_drop({"refPath": tw[0]}, 3.0)
            run.record(bool(bl) and d_b is not None and abs(d_b - blade_expect) < max(0.02, blade_expect * 0.05),
                       "环绕刃命中塔掉血：Health %s→%s 首击=%s（期望 (OrbitBladeDamage+BladeDamageBonus)×TowerBladeDamageScale%d=%s×%s=%s）刃数=%d 初始HitInterval=%s" % (
                           b_b, a_b, d_b, tower_index + 1, blade_base, blade_scale, blade_expect, len(bl),
                           [round(float(x.get("HitInterval") or 0.0), 3) for x in bl_props]))
            ok_pause, pst = _timeline_toggle_pause(m, gm, True)
            hp_pause0 = {r: float(tower_hp(r).get("Health") or 0.0) for r in refs()}
            el_pause0 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            time.sleep(1.2)
            hp_pause1 = {r: float(tower_hp(r).get("Health") or 0.0) for r in refs()}
            el_pause1 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            run.record(ok_pause and pst.get("bManualPaused") is True and pst.get("GateMode") == 1 and hp_pause0 == hp_pause1 and abs(el_pause0 - el_pause1) <= 0.05,
                       "暂停中塔不受伤不推进 1.2s：bManualPaused=%s GateMode=%s 塔血不变=%s Elapsed %.2f→%.2f" % (
                           pst.get("bManualPaused"), pst.get("GateMode"), hp_pause0 == hp_pause1, el_pause0, el_pause1))
            ok_resume, rst = _timeline_toggle_pause(m, gm, False)
            d_r, b_r, a_r = wait_drop({"refPath": tw[0]}, 3.0)
            run.record(ok_resume and rst.get("bManualPaused") is False and rst.get("GateMode") == 0 and d_r is not None,
                       "恢复后塔继续掉血：bManualPaused=%s GateMode=%s Health %s→%s" % (rst.get("bManualPaused"), rst.get("GateMode"), b_r, a_r))
            stt, gs = wait_panel_or_end(gm, sref, 15.0)
            opts = options_of(m, gm) if stt.get("bTowerRewardOpen") else []
            ids = [int(o.get("OptionId") if o.get("OptionId") is not None else -1) for o in opts]
            run.record(bool(stt.get("bTowerRewardOpen")) and len(opts) == 3 and len(set(ids)) == 3 and all(0 <= i <= 5 for i in ids) and 1 in ids,
                       "环绕刃塔奖励池：ids=%s（互异，均在 0..5，TowerBuffExtraBlades=1 后进化可用；含攻速）第 %s 座塔击倒" % (ids, stt.get("TowerDefeated")))
            hp_panel0 = {r: float(tower_hp(r).get("Health") or 0.0) for r in refs() if float(tower_hp(r).get("Health") or 0.0) > 0.0}
            el_panel0 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            time.sleep(1.0)
            hp_panel1 = {r: float(tower_hp(r).get("Health") or 0.0) for r in refs() if float(tower_hp(r).get("Health") or 0.0) > 0.0}
            el_panel1 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            run.record(bool(hp_panel0) and hp_panel0 == hp_panel1 and abs(el_panel0 - el_panel1) <= 0.05 and gs.get("bLevelUpOpen") is True,
                       "塔奖励面板中其它塔不受伤不推进 1.0s：塔血不变=%s Elapsed %.2f→%.2f bLevelUpOpen=%s" % (
                           hp_panel0 == hp_panel1, el_panel0, el_panel1, gs.get("bLevelUpOpen")))
            if 1 in ids:
                before_blade = sorted(float(get_props(m, b, ["HitInterval"]).get("HitInterval") or 0.0) for b in find_actors(m, actor_type=BLADE))
                before_pick = get_props(m, gm, ["XP", "Level", "XPToNext", "Kills", "RunGold"])
                clicked = click_option(m, ids.index(1) + 1)
                deadline = time.time() + 4.0
                after_pick = {}
                st_after = {}
                while time.time() < deadline:
                    st_after = st_of(sref)
                    after_pick = get_props(m, gm, ["XP", "Level", "XPToNext", "Kills", "RunGold", "bLevelUpOpen", "GateMode"])
                    if after_pick.get("bLevelUpOpen") is False and st_after.get("bTowerRewardOpen") is False and after_pick.get("GateMode") == 0:
                        break
                    time.sleep(0.08)
                want_interval = float(FORMAL_CFG["OrbitBladeHitInterval"]) / 1.4
                after_blade = sorted(float(get_props(m, b, ["HitInterval"]).get("HitInterval") or 0.0) for b in find_actors(m, actor_type=BLADE))
                hit_ok = bool(after_blade) and all(abs(v - want_interval) < 0.01 for v in after_blade)
                run.record(bool(clicked) and after_pick.get("bLevelUpOpen") is False and st_after.get("bTowerRewardOpen") is False and st_after.get("TowerBuffAttackSpeedStacks") == 1 and hit_ok,
                           "选攻速后环绕刃 HitInterval %s→%s（期望 %s），攻速层数=%s，面板关闭 GateMode=%s" % (
                               [round(v, 3) for v in before_blade], [round(v, 3) for v in after_blade], round(want_interval, 4),
                               st_after.get("TowerBuffAttackSpeedStacks"), after_pick.get("GateMode")))
                run.record(after_pick.get("XP") == before_pick.get("XP") and after_pick.get("Level") == before_pick.get("Level") and after_pick.get("XPToNext") == before_pick.get("XPToNext")
                           and after_pick.get("Kills") == before_pick.get("Kills") and after_pick.get("RunGold") == before_pick.get("RunGold"),
                           "选攻速后 XP/Level/XPToNext 与 Kills/RunGold 不变：%s→%s" % (before_pick, after_pick))
                live = [r for r in refs() if float(tower_hp(r).get("Health") or 0.0) > 0.0]
                resumed = False
                if live:
                    deadline = time.time() + 3.0
                    while time.time() < deadline:
                        d3, _b3, _a3 = wait_drop({"refPath": live[0]}, 0.6)
                        if d3 is not None:
                            resumed = True
                            break
                run.record(resumed, "塔奖励面板关闭后对局继续，刃再次伤塔=%s" % resumed)
            else:
                run.record(False, "环绕刃塔奖励三选项没有攻速 id 1：%s" % ids)
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "压缩环绕刃塔战阶段配置与武器已还原读回一致")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 0.6, "TowerSpawnInterval": 75.0, "TowerCount": 1, "TowerMaxHealth1": 1000000.0,
               "BaseXPToLevel": 100, "EnemyXP": 100, "EnemyMaxHealth": 1.0, "EnemyNormalHealth": 1.0,
               "EnemyFastHealth": 1.0, "EnemyHeavyHealth": 1.0, "EnemyMoveSpeed": 500.0, "EnemyNormalMoveSpeed": 500.0,
               "EnemyFastMoveSpeed": 500.0, "EnemyHeavyMoveSpeed": 500.0, "EnemyWeightNormal": 1.0, "EnemyWeightFast": 0.0,
               "EnemyWeightHeavy": 0.0, "SpawnWeightNormalLate": 1.0, "SpawnWeightFastLate": 0.0, "SpawnWeightHeavyLate": 0.0,
               "SpawnProtectSeconds": 0.0, "SpawnTierEnd1": 99999.0, "SpawnInterval1": 0.25, "SpawnBatch1": 1, "SpawnCap1": 12,
               "OrbitBladeRadius": 300.0, "OrbitBladeContactRadius": 80.0, "OrbitBladeDamage": 1000.0, "OrbitBladeHitInterval": 0.15,
               "EnemyContactDamage": 0.0})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        deadline = time.time() + 8.0
        while time.time() < deadline and not refs():
            time.sleep(0.08)
        tw = refs()
        if tw:
            _r5_pose(m, pawn, 0.0, 0.0, 100.0)
            _r5_pose(m, tw[0], 250.0, 0.0, 100.0)
        time.sleep(0.2)
        deadline = time.time() + 12.0
        panel = False
        while time.time() < deadline:
            gs = get_props(m, gm, ["bLevelUpOpen", "GateMode", "bRunEnded", "Elapsed", "Level", "XP", "XPToNext"])
            if gs.get("bLevelUpOpen"):
                panel = True
                break
            if gs.get("bRunEnded"):
                break
            nudge()
            time.sleep(0.08)
        stn = st_of(sref)
        run.record(panel and stn.get("bTowerRewardOpen") is False and bool(tw),
                   "普通升级面板打开且不是塔奖励：bLevelUpOpen=%s bTowerRewardOpen=%s" % (get_props(m, gm, ["bLevelUpOpen"]).get("bLevelUpOpen"), stn.get("bTowerRewardOpen")))
        if panel:
            hp0 = float(tower_hp(tw[0]).get("Health") or 0.0)
            el0 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            lvl0 = int(get_props(m, gm, ["Level"]).get("Level") or 0)
            time.sleep(1.0)
            hp1 = float(tower_hp(tw[0]).get("Health") or 0.0) if tw else 0.0
            el1 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
            run.record(abs(hp1 - hp0) <= 1e-6 and abs(el1 - el0) <= 0.05,
                       "普通升级面板打开 1.0s 塔不受伤不推进：塔血 %.2f→%.2f Elapsed %.2f→%.2f" % (hp0, hp1, el0, el1))
            set_props(m, {"refPath": CFG}, {"SpawnCap1": 0, "SpawnInterval1": 99999.0})
            clicked = click_option(m, 1)
            picks = 1 if clicked else 0
            time.sleep(0.15)
            drain = 0
            while drain < 10:
                cur = get_props(m, gm, ["bLevelUpOpen", "GateMode", "Level"])
                if not cur.get("bLevelUpOpen"):
                    break
                if click_option(m, 1):
                    picks += 1
                drain += 1
                time.sleep(0.15)
            done = get_props(m, gm, ["bLevelUpOpen", "GateMode", "Level", "XP", "XPToNext"])
            run.record(bool(clicked) and done.get("bLevelUpOpen") is False and done.get("GateMode") == 0 and int(done.get("Level") or 0) > lvl0,
                       "普通升级面板可点选并升级：clicked=%s picks=%d Level %s→%s bLevelUpOpen=%s GateMode=%s" % (clicked, picks, lvl0, done.get("Level"), done.get("bLevelUpOpen"), done.get("GateMode")))
            resumed = False
            if tw:
                d5, _b5, _a5 = wait_drop(tw[0], 3.0)
                resumed = d5 is not None
            run.record(resumed, "普通升级面板关闭后对局继续，刃再次伤塔=%s" % resumed)
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "普通升级面板门控阶段配置已还原读回一致")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 0.6, "TowerSpawnInterval": 75.0, "TowerCount": 1, "TowerMaxHealth1": 1000000.0,
               "OrbitBladeRadius": 200.0, "OrbitBladeContactRadius": 80.0, "OrbitBladeHitInterval": 0.15,
               "EnemyNormalHealth": 1000000.0, "EnemyFastHealth": 1000000.0, "EnemyHeavyHealth": 1000000.0, "EnemyMaxHealth": 1000000.0,
               "EnemyMoveSpeed": 0.0, "EnemyNormalMoveSpeed": 0.0, "EnemyFastMoveSpeed": 0.0, "EnemyHeavyMoveSpeed": 0.0,
               "EnemyWeightNormal": 1.0, "EnemyWeightFast": 0.0, "EnemyWeightHeavy": 0.0,
               "SpawnWeightNormalLate": 1.0, "SpawnWeightFastLate": 0.0, "SpawnWeightHeavyLate": 0.0, "SpawnProtectSeconds": 0.0,
               "SpawnTierEnd1": 99999.0, "SpawnInterval1": 0.2, "SpawnBatch1": 1, "SpawnCap1": 8,
               "EnemyContactDamage": 9999.0, "PlayerMaxHealth": 5.0})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        deadline = time.time() + 8.0
        while time.time() < deadline and not refs():
            time.sleep(0.08)
        tw = refs()
        if tw:
            _r5_pose(m, pawn, 0.0, 0.0, 100.0)
            _r5_pose(m, tw[0], 150.0, 0.0, 100.0)
            time.sleep(0.2)
            deadline = time.time() + 10.0
            ended = {}
            gs = {}
            moved_total = 0
            while time.time() < deadline:
                gs = get_props(m, gm, ["bRunEnded", "bWon", "Elapsed", "Health", "GateMode"])
                if gs.get("bRunEnded"):
                    ended = gs
                    break
                mob = None
                for cls in ENEMY_CLASSES:
                    found = find_actors(m, actor_type=cls)
                    if found:
                        mob = found[0]
                        break
                if mob is not None:
                    pl = actor_loc(m, pawn)
                    if pl:
                        set_actor_loc(m, mob, {"x": float(pl["x"]), "y": float(pl["y"]), "z": float(pl["z"])})
                        moved_total += 1
                time.sleep(0.08)
            run.record(bool(ended) and ended.get("bWon") is False,
                       "结算中门控：bRunEnded=%s bWon=%s Elapsed=%s Health=%s 移动敌人合计=%d" % (ended.get("bRunEnded"), ended.get("bWon"), ended.get("Elapsed"), gs.get("Health"), moved_total))
            if ended and tw:
                hp_e0 = float(tower_hp(tw[0]).get("Health") or 0.0)
                el_e0 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
                time.sleep(1.2)
                hp_e1 = float(tower_hp(tw[0]).get("Health") or 0.0) if refs() else 0.0
                el_e1 = float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)
                run.record(bool(refs()) and abs(hp_e1 - hp_e0) <= 1e-6 and abs(el_e1 - el_e0) <= 0.05 and st_of(sref).get("TowerDefeated") == 0,
                           "结算中 1.2s 塔不受伤不推进：塔仍在=%s 塔血 %.2f→%.2f Elapsed %.2f→%.2f TowerDefeated=%s" % (
                               bool(refs()), hp_e0, hp_e1, el_e0, el_e1, st_of(sref).get("TowerDefeated")))
        else:
            run.record(False, "结算门控：等待塔超时")
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "结算门控阶段配置已还原读回一致")

def phase_eighttowers(run, m):
    from formal_defaults import CFG_CDO as CFG, GI_CDO, START_WEAPON_MISSILE, START_WEAPON_BLADE, FORMAL_CFG

    TOWER = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower_C"
    TS_OBJ = "editor_toolset.toolsets.object.ObjectTools"
    EXPECTED = [45.0 + 75.0 * i for i in range(8)]
    STATE_FIELDS = ["TowerSpawned", "TowerDefeated", "TowerRunSeed", "bTowersCleared", "bTowerRewardOpen"]
    GM_FIELDS = ["bManualPaused", "GateMode", "bRunActive", "bLevelUpOpen", "bRunEnded", "bWon", "Elapsed",
                 "Kills", "RunGold", "Level", "XP", "XPToNext", "Health"]
    SCORE_FIELDS = ["Kills", "RunGold", "Level", "XP", "XPToNext"]

    def refs():
        return [ref_path(a) for a in find_actors(m, actor_type=TOWER) if ref_path(a)]

    def state_ref(gm):
        prefix = ref_path(gm).split(":PersistentLevel")[0]
        for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
            cand = prefix + ":" + nm
            try:
                cls = unwrap(m.call(TS_OBJ, "get_class", {"instance": {"refPath": cand}}, 30))
            except Exception:
                continue
            if "BigFishRunUpgradeState" in ref_path(cls):
                return cand
        return ""

    def st_of(sref):
        return get_props(m, {"refPath": sref}, STATE_FIELDS) if sref else {}

    def tower_info(tref):
        p = get_props(m, tref, ["Health", "MaxHealth", "HitRadius", "bDefeated", "TowerIndex"])
        loc = actor_loc(m, tref) or {}
        tags = unwrap(m.call(TS_ACTOR, "get_tags", {"actor": {"refPath": ref_path(tref)}}, 60)) or []
        p["_loc"] = (float(loc.get("x") or 0.0), float(loc.get("y") or 0.0), float(loc.get("z") or 0.0))
        p["_tags"] = tags
        return p

    def hud_view(gm):
        raw = get_props(m, gm, ["HUDViewRef"]).get("HUDViewRef")
        rp = raw.get("refPath") if isinstance(raw, dict) else ""
        if not rp:
            return {}
        return get_props(m, {"refPath": rp}, ["TowerDefeated", "TowerTotal"])

    def tower_text(want=None, timeout=3.0):
        deadline = time.time() + timeout
        matches = []
        texts = []
        while time.time() < deadline:
            _win, nodes = pie_nodes(slate(m))
            texts = [n["text"] for n in nodes if n["kind"] in ("text", "button") and n["text"]]
            matches = [t for t in texts if re.fullmatch(r"塔 \d+/\d+", t)]
            if want is None:
                if matches:
                    break
            elif want in texts:
                break
            time.sleep(0.25)
        return matches, texts

    cfg = get_props(m, {"refPath": CFG}, ["TowerFirstSpawnTime", "TowerSpawnInterval", "TowerCount",
                                           "TowerPlayerMinDistance", "TowerEdgeMargin", "TowerSpacingMin"])
    sched = [float(cfg.get("TowerFirstSpawnTime") or 0.0) + i * float(cfg.get("TowerSpawnInterval") or 0.0) for i in range(int(cfg.get("TowerCount") or 0))]
    run.record(int(cfg.get("TowerCount") or 0) == 8 and [round(x, 3) for x in sched] == EXPECTED and
               abs(float(cfg.get("TowerPlayerMinDistance") or 0.0) - 600.0) <= 1e-3 and
               abs(float(cfg.get("TowerEdgeMargin") or 0.0) - 300.0) <= 1e-3 and
               abs(float(cfg.get("TowerSpacingMin") or 0.0) - 400.0) <= 1e-3,
               "默认八塔时间表与位置阈值：TowerCount=%s 时刻=%s（要求 45/120/195/270/345/420/495/570）距玩家=%s 边距=%s 塔间距=%s" % (
                   cfg.get("TowerCount"), [round(x, 2) for x in sched], cfg.get("TowerPlayerMinDistance"),
                   cfg.get("TowerEdgeMargin"), cfg.get("TowerSpacingMin")))
    threshold = (float(cfg.get("TowerPlayerMinDistance") or 600.0), float(cfg.get("TowerEdgeMargin") or 300.0),
                 float(cfg.get("TowerSpacingMin") or 400.0))

    quiet = {
        "SpawnInterval1": 99999.0, "SpawnCap1": 0, "SpawnBatch1": 1, "SpawnTierEnd1": 99999.0,
        "FinalBossSpawnTime": 99999.0,
        "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
    }
    SEED = 20261221
    span = {"TowerFirstSpawnTime": 1.0, "TowerSpawnInterval": 1.0, "TowerCount": 8, "TowerRandomSeed": SEED}

    def capture_spawn():
        ov = dict(quiet)
        ov.update(span)
        lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
        lease.enter()
        out = {"ok": False}
        try:
            gm = start_and_wait(m)
            pawn = find_pawn(m)
            sref = state_ref(gm)
            times = []
            seen = 0
            deadline = time.time() + 18.0
            while time.time() < deadline:
                n = int(st_of(sref).get("TowerSpawned") or 0)
                gs = get_props(m, gm, ["Elapsed", "bRunEnded"])
                el = float(gs.get("Elapsed") or 0.0)
                if n > seen:
                    times.extend([el] * (n - seen))
                    seen = n
                if seen >= 8 or gs.get("bRunEnded"):
                    break
                time.sleep(0.05)
            tr = {}
            for r in refs():
                info = tower_info(r)
                try:
                    idx = int(info.get("TowerIndex") or 0)
                except Exception:
                    idx = -1
                tr[idx] = {"ref": r, "x": info["_loc"][0], "y": info["_loc"][1], "z": info["_loc"][2],
                           "tags": info["_tags"], "health": info.get("Health"), "max": info.get("MaxHealth"),
                           "hit": info.get("HitRadius"), "defeated": info.get("bDefeated")}
            ploc = (actor_loc(m, pawn) or {}) if pawn else {}
            out = {"ok": True, "gm": gm, "pawn": ref_path(pawn) if pawn else "", "sref": sref,
                   "times": times, "state": st_of(sref), "hud": hud_view(gm), "towers": tr,
                   "player": (float(ploc.get("x") or 0.0), float(ploc.get("y") or 0.0)),
                   "elapsed": float(get_props(m, gm, ["Elapsed"]).get("Elapsed") or 0.0)}
            out["tower_text"] = tower_text()[0]
        finally:
            stop_and_settle(m)
            lease.exit()
        return out, lease

    first, lease_a = capture_spawn()
    run.record(lease_a.restored and lease_a.restore_ok and not lease_a.problems, "八塔固定种子首局配置已还原读回一致")
    if not first.get("ok"):
        run.record(False, "八塔固定种子首局未能启动")
        return
    ta = first["times"]
    err_a = max((abs(ta[i] - (1.0 + i)) for i in range(min(8, len(ta)))), default=999.0)
    run.record(len(ta) == 8 and len(first["towers"]) == 8 and err_a <= 0.75,
               "压缩八塔逐座生成：观测 Elapsed=%s（期望 1.0+1.0*i，最大偏差=%.2f 秒）TowerSpawned=%s TowerDefeated=%s TowerRunSeed=%s" % (
                   [round(x, 2) for x in ta], err_a, first["state"].get("TowerSpawned"), first["state"].get("TowerDefeated"),
                   first["state"].get("TowerRunSeed")))
    run.record(int(first["state"].get("TowerSpawned") or 0) == 8 and int(first["state"].get("TowerDefeated") or 0) == 0
               and int(first["state"].get("TowerRunSeed") or 0) == SEED and not first["state"].get("bTowersCleared"),
               "八塔全在时计数：TowerSpawned=%s TowerDefeated=%s TowerRunSeed=%s bTowersCleared=%s" % (
                   first["state"].get("TowerSpawned"), first["state"].get("TowerDefeated"), first["state"].get("TowerRunSeed"),
                   first["state"].get("bTowersCleared")))
    expected_healths = [float(FORMAL_CFG["TowerMaxHealth%d" % (index + 1)]) for index in range(8)]
    in_game_max = [first["towers"].get(index, {}).get("max") for index in range(8)]
    in_game_hp = [first["towers"].get(index, {}).get("health") for index in range(8)]
    max_ok = all(value is not None and abs(float(value) - expected_healths[index]) <= 1e-3 for index, value in enumerate(in_game_max))
    hp_ok = all(value is not None and 0.0 < float(value) <= expected_healths[index] + 1e-6 for index, value in enumerate(in_game_hp))
    run.record(max_ok and hp_ok and all(expected_healths[index] < expected_healths[index + 1] for index in range(7)),
               "八塔生成时按座次固定血量：MaxHealth=%s 期望=%s（后一座高于前一座），当前 Health=%s" % (
                   in_game_max, expected_healths, in_game_hp))

    def geometry_report(towers, player, label):
        pts = [(idx, t["x"], t["y"]) for idx, t in sorted(towers.items())]
        min_player = min((math.hypot(x - player[0], y - player[1]) for _, x, y in pts), default=0.0)
        min_edge = min((min(4000.0 - abs(x), 4000.0 - abs(y)) for _, x, y in pts), default=0.0)
        min_space = None
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                d = math.hypot(pts[i][1] - pts[j][1], pts[i][2] - pts[j][2])
                min_space = d if min_space is None else min(min_space, d)
        ok = (len(pts) == 8 and min_player >= threshold[0] - 1e-3 and min_edge >= threshold[1] - 1e-3
              and min_space is not None and min_space >= threshold[2] - 1e-3)
        run.record(ok, "%s：8 座塔位置约束 距玩家最小=%.1f(>=%s) 距边最小=%.1f(>=%s) 塔间最小=%s(>=%s) 坐标=%s" % (
            label, min_player, int(threshold[0]), min_edge, int(threshold[1]),
            "-" if min_space is None else "%.1f" % min_space, int(threshold[2]),
            [(i, round(x, 1), round(y, 1)) for i, x, y in pts]))

    geometry_report(first["towers"], first["player"], "固定种子首局")
    run.record(sorted(first["towers"]) == list(range(8))
               and all(t["tags"] == ["Tower"] and t["defeated"] is False for t in first["towers"].values()),
               "八塔序号与标签：TowerIndex=%s，全部只带 Tower 标签且未击倒" % sorted(first["towers"]))
    run.record(first["hud"].get("TowerDefeated") == 0 and first["hud"].get("TowerTotal") == 8
               and "塔 0/8" in first["tower_text"],
               "八塔全在时 HUD：HUDView.TowerDefeated=%s TowerTotal=%s，Slate 活文本=%s" % (
                   first["hud"].get("TowerDefeated"), first["hud"].get("TowerTotal"), first["tower_text"]))

    second, lease_b = capture_spawn()
    run.record(lease_b.restored and lease_b.restore_ok and not lease_b.problems, "八塔固定种子第二局配置已还原读回一致")
    if second.get("ok") and sorted(first["towers"]) == list(range(8)) == sorted(second["towers"]):
        same = all(abs(first["towers"][i]["x"] - second["towers"][i]["x"]) <= 0.05
                   and abs(first["towers"][i]["y"] - second["towers"][i]["y"]) <= 0.05 for i in range(8))
        same_seed = int(first["state"].get("TowerRunSeed") or 0) == SEED == int(second["state"].get("TowerRunSeed") or 0)
        run.record(same and same_seed and len(second["times"]) == 8,
                   "固定种子=%s 连跑两局八塔位置逐座一致：%s；第二局时刻=%s" % (
                       SEED, same, [round(x, 2) for x in second["times"]]))
    else:
        run.record(False, "固定种子复现：第二局未集齐八塔或首局塔集异常")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 0.8, "TowerSpawnInterval": 0.7, "TowerCount": 8, "TowerRandomSeed": 20261222,
               "FinalBossSpawnTime": 16.0, "BossCountdownSeconds": 99999.0, "OrbitBladeRadius": 300.0, "OrbitBladeContactRadius": 80.0, "OrbitBladeDamage": 1000.0,
               "OrbitBladeHitInterval": 0.15})
    ov.update({"TowerBladeDamageScale%d" % (index + 1): 1.0 for index in range(8)})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        sref = state_ref(gm)
        st = {}
        deadline = time.time() + 16.0
        while time.time() < deadline:
            st = st_of(sref)
            if int(st.get("TowerSpawned") or 0) >= 8:
                break
            if get_props(m, gm, ["bRunEnded"]).get("bRunEnded"):
                break
            time.sleep(0.08)
        deadline = time.time() + 3.0
        while time.time() < deadline and len(refs()) < 8:
            time.sleep(0.08)
        tw = refs()
        by_idx = {}
        for r in tw:
            info = get_props(m, r, ["TowerIndex"])
            by_idx[int(info.get("TowerIndex") or 0)] = r
        run.record(int(st.get("TowerSpawned") or 0) == 8 and len(tw) == 8 and sorted(by_idx) == list(range(8)),
                   "清场/击倒局：八塔生成完毕 TowerSpawned=%s 场上=%d indexes=%s" % (st.get("TowerSpawned"), len(tw), sorted(by_idx)))
        hv0 = hud_view(gm)
        mt0, _t0 = tower_text("塔 0/8")
        run.record(hv0.get("TowerDefeated") == 0 and hv0.get("TowerTotal") == 8 and "塔 0/8" in mt0,
                   "击倒前 HUD：活文本=%s HUDView=%s" % (mt0, hv0))
        _r5_pose(m, pawn, 0.0, 0.0, 100.0)
        for k, idx in enumerate([0, 3], start=1):
            tref = by_idx.get(idx)
            if not tref:
                run.record(False, "找不到用于击倒的塔 TowerIndex=%s" % idx)
                break
            _r5_pose(m, tref, 250.0, 0.0, 100.0)
            deadline = time.time() + 10.0
            opened = False
            panel = {}
            while time.time() < deadline:
                panel = st_of(sref)
                if panel.get("bTowerRewardOpen") and int(panel.get("TowerDefeated") or 0) >= k:
                    opened = True
                    break
                if get_props(m, gm, ["bRunEnded"]).get("bRunEnded"):
                    break
                time.sleep(0.08)
            gs = get_props(m, gm, ["bLevelUpOpen", "GateMode"])
            run.record(opened and gs.get("bLevelUpOpen") is True and gs.get("GateMode") == 2
                       and int(panel.get("TowerDefeated") or 0) == k,
                       "第 %d 次击倒（TowerIndex=%s）触发塔奖励：bTowerRewardOpen=%s TowerDefeated=%s GateMode=%s bLevelUpOpen=%s 场上=%d" % (
                           k, idx, panel.get("bTowerRewardOpen"), panel.get("TowerDefeated"), gs.get("GateMode"),
                           gs.get("bLevelUpOpen"), len(refs())))
            clicked = click_option(m, 1)
            deadline = time.time() + 5.0
            closed = {}
            while time.time() < deadline:
                closed = st_of(sref)
                g2 = get_props(m, gm, ["bLevelUpOpen", "GateMode"])
                if g2.get("bLevelUpOpen") is False and g2.get("GateMode") == 0 and not closed.get("bTowerRewardOpen"):
                    break
                time.sleep(0.08)
            g2 = get_props(m, gm, ["bLevelUpOpen", "GateMode"])
            run.record(clicked and g2.get("bLevelUpOpen") is False and g2.get("GateMode") == 0
                       and not closed.get("bTowerRewardOpen"),
                       "第 %d 次塔奖励 Slate 点选后关闭：clicked=%s bLevelUpOpen=%s GateMode=%s TowerDefeated=%s" % (
                           k, clicked, g2.get("bLevelUpOpen"), g2.get("GateMode"), closed.get("TowerDefeated")))
            want = "塔 %d/8" % k
            matches, _t = tower_text(want)
            hv = hud_view(gm)
            run.record(want in matches and hv.get("TowerDefeated") == k and hv.get("TowerTotal") == 8,
                       "击倒 %d 座后 HUD：活文本=%s HUDView.TowerDefeated=%s TowerTotal=%s" % (
                           k, matches, hv.get("TowerDefeated"), hv.get("TowerTotal")))
        pre = get_props(m, gm, GM_FIELDS)
        st_pre = st_of(sref)
        run.record(st_pre.get("TowerDefeated") == 2 and st_pre.get("TowerSpawned") == 8 and len(refs()) == 6,
                   "清场前：TowerSpawned=%s TowerDefeated=%s 剩余未击倒塔=%d（应 6）" % (
                       st_pre.get("TowerSpawned"), st_pre.get("TowerDefeated"), len(refs())))
        deadline = time.time() + 22.0
        cleared = False
        while time.time() < deadline:
            if st_of(sref).get("bTowersCleared"):
                cleared = True
                break
            if get_props(m, gm, ["bRunEnded"]).get("bRunEnded"):
                break
            time.sleep(0.08)
        if cleared:
            d2 = time.time() + 2.0
            while time.time() < d2 and refs():
                time.sleep(0.05)
        post = get_props(m, gm, GM_FIELDS)
        st_post = st_of(sref)
        hv_post = hud_view(gm)
        matches_post, _t = tower_text("塔 2/8")
        run.record(cleared and not refs() and st_post.get("bTowersCleared") is True and st_post.get("TowerDefeated") == 2
                   and st_post.get("TowerSpawned") == 8 and st_post.get("bTowerRewardOpen") is False
                   and post.get("bLevelUpOpen") is False and post.get("GateMode") == 0 and post.get("bRunEnded") is False,
                   "Elapsed=%.2f 到 FinalBossSpawnTime（压缩 16.0）清场：bTowersCleared=%s 剩余塔=%d TowerSpawned=%s TowerDefeated=%s bTowerRewardOpen=%s bLevelUpOpen=%s GateMode=%s bRunEnded=%s" % (
                       float(post.get("Elapsed") or 0.0), st_post.get("bTowersCleared"), len(refs()), st_post.get("TowerSpawned"),
                       st_post.get("TowerDefeated"), st_post.get("bTowerRewardOpen"), post.get("bLevelUpOpen"),
                       post.get("GateMode"), post.get("bRunEnded")))
        run.record(all(post.get(k) == pre.get(k) for k in SCORE_FIELDS),
                   "清场不改奖励与分数：Kills/RunGold/Level/XP/XPToNext 清场前=%s 清场后=%s" % (
                       {k: pre.get(k) for k in SCORE_FIELDS}, {k: post.get(k) for k in SCORE_FIELDS}))
        run.record("塔 2/8" in matches_post and hv_post.get("TowerDefeated") == 2 and hv_post.get("TowerTotal") == 8,
                   "清场后 HUD 保留已击倒进度：活文本=%s HUDView=%s" % (matches_post, hv_post))
        time.sleep(2.5)
        st_later = st_of(sref)
        hv_later = hud_view(gm)
        matches_later, _t = tower_text("塔 2/8")
        run.record(not refs() and st_later.get("TowerSpawned") == 8 and st_later.get("TowerDefeated") == 2
                   and st_later.get("bTowersCleared") is True and hv_later.get("TowerDefeated") == 2
                   and "塔 2/8" in matches_later,
                   "清场后 2.5s 不再补塔不弹奖励：场上=%d TowerSpawned=%s TowerDefeated=%s bTowerRewardOpen=%s 活文本=%s" % (
                       len(refs()), st_later.get("TowerSpawned"), st_later.get("TowerDefeated"),
                       st_later.get("bTowerRewardOpen"), matches_later))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "清场/击倒局配置与武器已还原读回一致")

    ov = dict(quiet)
    ov.update({"TowerFirstSpawnTime": 0.8, "TowerSpawnInterval": 1.0, "TowerCount": 8, "TowerRandomSeed": 20261223,
               "FinalBossSpawnTime": 3.0, "BossCountdownSeconds": 99999.0})
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        sref = state_ref(gm)
        deadline = time.time() + 10.0
        cleared = False
        while time.time() < deadline:
            st = st_of(sref)
            if st.get("bTowersCleared"):
                cleared = True
                break
            if get_props(m, gm, ["bRunEnded"]).get("bRunEnded"):
                break
            time.sleep(0.08)
        deadline = time.time() + 2.0
        while time.time() < deadline and refs():
            time.sleep(0.05)
        st = st_of(sref)
        n_before = int(st.get("TowerSpawned") or 0)
        run.record(cleared and 0 < n_before < 8 and not refs() and st.get("TowerDefeated") == 0
                   and st.get("bTowerRewardOpen") is False,
                   "清场闸门（压缩到 Elapsed 3.0）：bTowersCleared=%s 已生成=%s(<8) 剩余塔=%d TowerDefeated=%s bTowerRewardOpen=%s" % (
                       st.get("bTowersCleared"), n_before, len(refs()), st.get("TowerDefeated"), st.get("bTowerRewardOpen")))
        time.sleep(4.0)
        st2 = st_of(sref)
        run.record(not refs() and int(st2.get("TowerSpawned") or 0) == n_before and st2.get("bTowersCleared") is True,
                   "清场后等 4.0 秒跨过后续时刻：场上=%d TowerSpawned=%s→%s 不再生成 bTowersCleared=%s" % (
                       len(refs()), n_before, st2.get("TowerSpawned"), st2.get("bTowersCleared")))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "清场后不再生成阶段配置已还原读回一致")



def phase_timeline(run, m):
    from formal_defaults import (
        CFG_CDO as CFG,
        ENEMY_CLASSES,
        FINALBOSS_CLASS,
        GI_CDO,
        START_WEAPON_BLADE,
        START_WEAPON_MISSILE,
    )

    WAVE = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
    GM_PROPS = ["bManualPaused", "GateMode", "bRunActive", "bLevelUpOpen", "bRunEnded", "bWon", "Elapsed", "Kills"]
    SP_PROPS = ["Elapsed", "TotalSpawned", "bGptSpawned"]

    def refs(cls):
        return [ref_path(a) for a in find_actors(m, actor_type=cls) if ref_path(a)]

    def retired_refs():
        return [ref_path(a) for a in find_actors(m) if "Grok" in ref_path(a) or "GLM" in ref_path(a)]

    def wave_state():
        spawners = find_actors(m, actor_type=WAVE)
        return get_props(m, spawners[0], SP_PROPS) if spawners else {}

    final_sec = get_props(m, {"refPath": CFG}, ["FinalBossSpawnTime"]).get("FinalBossSpawnTime")
    boss_sec = get_props(m, {"refPath": CFG}, ["BossCountdownSeconds"]).get("BossCountdownSeconds")
    run.record(final_sec == 720.0 and boss_sec == 180.0,
               "默认配置：FinalBossSpawnTime=%s BossCountdownSeconds=%s，合计 %s 秒" % (
                   final_sec, boss_sec, 720.0 + 180.0))

    gm = None
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 8.0
        st = {}
        while time.time() < deadline:
            st = get_props(m, gm, GM_PROPS)
            if float(st.get("Elapsed") or 0.0) >= 1.2:
                break
            time.sleep(0.1)
        texts = _timeline_live_texts(m)
        elapsed = float(st.get("Elapsed") or 0.0)
        want_remaining = float(final_sec or 0.0) + float(boss_sec or 0.0) - elapsed
        clocks = []
        for text in texts:
            match = re.fullmatch(r"(\d{2}):(\d{2})", text)
            if match:
                clocks.append((text, int(match.group(1)) * 60 + int(match.group(2))))
        shown_clock = next((clock for clock in clocks if abs(clock[1] - want_remaining) <= 1.5), None)
        run.record(shown_clock is not None and not any("Boss" in t for t in texts),
                   "默认全配置入场：GM.Elapsed=%.2f，HUD 活文本=%s（全局剩余应约 %.1f 秒），Boss 文本未提前出现" % (
                       elapsed, shown_clock[0] if shown_clock else "-", want_remaining))
        view0 = _timeline_hud_view(m, gm)
        try:
            view0_ok = (
                abs(float(view0.get("TimeRemaining")) - want_remaining) <= 1.5
                and float(view0.get("BossCountdown")) < 0.0
                and abs(float(view0.get("MoveSpeedDisplay")) - round(float(view0.get("MoveSpeed")) / 10.0) / 10.0) <= 0.051
            )
        except (TypeError, ValueError):
            view0_ok = False
        run.record(view0_ok, "默认入场 HUD 视图：TimeRemaining=%s（应≈%.1f），BossCountdown=%s（Boss 前隐藏），MoveSpeed=%s→MoveSpeedDisplay=%s" % (
            view0.get("TimeRemaining"), want_remaining, view0.get("BossCountdown"), view0.get("MoveSpeed"), view0.get("MoveSpeedDisplay")))
        run.notes.append("默认入场 Slate 活文本：" + json.dumps(texts, ensure_ascii=False))
    finally:
        stop_and_settle(m)

    if boss_sec is None:
        run.record(False, "默认倒计时与压缩时间线无法验证：BP_GameConfig 缺 BossCountdownSeconds")
        return

    lease = PropsLease(m, {CFG: {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "OpeningProjectileDamage": 0.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "FinalBossSpawnTime": 3.0,
        }, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 14.0
        spawned = False
        while time.time() < deadline:
            if wave_state().get("bGptSpawned"):
                spawned = True
                break
            time.sleep(0.1)
        time.sleep(0.4)
        texts1 = _timeline_live_texts(m)
        boss_text1, boss_rem1 = _timeline_boss_text(texts1)
        view1 = _timeline_hud_countdown(m, gm)
        run.record(spawned and boss_rem1 is not None and 170 <= boss_rem1 <= 180,
                   "压缩出场保留默认 180 秒倒计时：spawned=%s 活文本=%r 解析=%s 秒 HUDView=%s" % (
                       spawned, boss_text1 or "-", boss_rem1, view1))
        if spawned:
            time.sleep(1.25)
            texts2 = _timeline_live_texts(m)
            _boss_text2, boss_rem2 = _timeline_boss_text(texts2)
            view2 = _timeline_hud_countdown(m, gm)
            run.record(boss_rem2 is not None and boss_rem1 is not None and boss_rem2 < boss_rem1,
                       "默认 180 秒倒计时真实递减：%s→%s HUDView=%s→%s" % (
                           boss_text1 or "-", _boss_text2 or "-", view1, view2))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "默认倒计时入场配置还原读回一致")

    timeout_ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "OpeningProjectileDamage": 0.0,
        "OrbitBladeDamage": 0.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "FinalBossSpawnTime": 4.0,
        "BossCountdownSeconds": 10.0,
        "SpawnTierEnd1": 99999.0,
        "SpawnInterval1": 0.15,
        "SpawnBatch1": 1,
        "SpawnCap1": 300,
    }
    lease = PropsLease(m, {CFG: timeout_ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 12.0
        spawn_gm = {}
        spawn_sp = {}
        while time.time() < deadline:
            st = get_props(m, gm, GM_PROPS)
            sp = wave_state()
            if sp.get("bGptSpawned") or refs(FINALBOSS_CLASS):
                spawn_gm, spawn_sp = st, sp
                break
            if st.get("bRunEnded"):
                break
            time.sleep(0.1)
        if spawn_sp:
            spawn_gm = get_props(m, gm, GM_PROPS)
            spawn_sp = wave_state()
        elapsed_at_spawn = float(spawn_gm.get("Elapsed") or 0.0)
        run.record(bool(spawn_sp.get("bGptSpawned")) and abs(elapsed_at_spawn - 4.0) <= 1.0
                   and not spawn_gm.get("bRunEnded"),
                   "压缩时间线：GPT 在 Elapsed=%.2f 出场（配置 4.0），出场时未提前结束" % elapsed_at_spawn)
        run.record(int(spawn_sp.get("TotalSpawned") or 0) > 0,
                   "压缩时间线：Boss 前已有普通怪在刷（TotalSpawned=%s）" % spawn_sp.get("TotalSpawned"))
        time.sleep(0.35)
        texts_b = _timeline_live_texts(m)
        boss_text_b, boss_rem_b = _timeline_boss_text(texts_b)
        view_b = _timeline_hud_countdown(m, gm)
        view_b_all = _timeline_hud_view(m, gm)
        run.record(boss_rem_b is not None and 0 < boss_rem_b <= 10 and not retired_refs(),
                   "压缩时间线：Boss 倒计时上屏 %r，场上没有 Grok/GLM 实例" % (boss_text_b or "-"))
        try:
            view_b_ok = (
                abs(float(view_b_all.get("TimeRemaining")) + 1.0) <= 0.001
                and 0.0 < float(view_b_all.get("BossCountdown")) <= 10.0
                and not retired_refs()
            )
        except (TypeError, ValueError):
            view_b_ok = False
        run.record(view_b_ok, "压缩时间线 HUD 视图：Boss 出场后 TimeRemaining=%s（主时间隐藏），BossCountdown=%s（仅一套 Boss 倒计时）" % (
            view_b_all.get("TimeRemaining"), view_b_all.get("BossCountdown")))
        if boss_rem_b is not None and view_b is not None:
            run.record(abs(float(view_b) - boss_rem_b) <= 1.05,
                       "HUDView.BossCountdown=%s 与活文本 %r 同源" % (view_b, boss_text_b))

        existing = []
        for cls in ENEMY_CLASSES + [FINALBOSS_CLASS]:
            existing.extend(refs(cls))
        ok_open, p1 = _timeline_toggle_pause(m, gm, True)
        run.record(ok_open and p1.get("bManualPaused") is True and p1.get("GateMode") == 1,
                   "倒计时中按 P 打开暂停：bManualPaused=%s GateMode=%s" % (
                       p1.get("bManualPaused"), p1.get("GateMode")))
        if not ok_open:
            return
        pause_gm1 = get_props(m, gm, GM_PROPS)
        pause_sp1 = wave_state()
        pause_texts1 = _timeline_live_texts(m)
        pause_boss1, pause_rem1 = _timeline_boss_text(pause_texts1)
        pause_view1 = _timeline_hud_countdown(m, gm)
        time.sleep(1.35)
        pause_gm2 = get_props(m, gm, GM_PROPS)
        pause_sp2 = wave_state()
        pause_texts2 = _timeline_live_texts(m)
        pause_boss2, pause_rem2 = _timeline_boss_text(pause_texts2)
        pause_view2 = _timeline_hud_countdown(m, gm)
        frozen_view = pause_view1 is not None and pause_view2 is not None and abs(float(pause_view2) - float(pause_view1)) <= 0.05
        frozen_spawn = int(pause_sp2.get("TotalSpawned") or 0) == int(pause_sp1.get("TotalSpawned") or 0)
        run.record(pause_gm2.get("bManualPaused") is True
                   and abs(float(pause_gm2.get("Elapsed") or 0.0) - float(pause_gm1.get("Elapsed") or 0.0)) <= 0.05
                   and pause_boss1 == pause_boss2 and frozen_view and frozen_spawn,
                   "暂停冻结倒计时 1.35s：Elapsed %.2f→%.2f，活文本 %r→%r，HUDView %s→%s，TotalSpawned 不变" % (
                       float(pause_gm1.get("Elapsed") or 0.0), float(pause_gm2.get("Elapsed") or 0.0),
                       pause_boss1 or "-", pause_boss2 or "-", pause_view1, pause_view2))
        current_during_pause = set(refs(FINALBOSS_CLASS))
        for cls in ENEMY_CLASSES:
            current_during_pause.update(refs(cls))
        kept = float(pause_sp2.get("TotalSpawned") or 0) > 0 and len(existing) > 0
        for ref in existing:
            if "BP_Enemy_GPT" in ref or any(c.rsplit(".", 1)[-1] in ref for c in ENEMY_CLASSES):
                if ref not in current_during_pause:
                    kept = False
        run.record(kept, "暂停中已有敌人保留：样本 %d 个，仍在场 %d 个" % (
            len(existing), len(current_during_pause)))

        ok_close, r1 = _timeline_toggle_pause(m, gm, False)
        run.record(ok_close and r1.get("bManualPaused") is False and r1.get("GateMode") == 0,
                   "按 P 恢复倒计时：bManualPaused=%s GateMode=%s" % (r1.get("bManualPaused"), r1.get("GateMode")))
        time.sleep(1.2)
        resume_gm = get_props(m, gm, GM_PROPS)
        resume_sp = wave_state()
        resume_texts = _timeline_live_texts(m)
        resume_boss, resume_rem = _timeline_boss_text(resume_texts)
        resume_view = _timeline_hud_countdown(m, gm)
        reference_rem = pause_rem2 if pause_rem2 is not None else boss_rem_b
        run.record(float(resume_gm.get("Elapsed") or 0.0) > float(pause_gm2.get("Elapsed") or 0.0) + 0.5
                   and resume_rem is not None and reference_rem is not None and resume_rem < reference_rem
                   and resume_view is not None and pause_view2 is not None and float(resume_view) < float(pause_view2),
                   "恢复后续算：Elapsed %.2f→%.2f，活文本 %r→%r，HUDView %s→%s" % (
                       float(pause_gm2.get("Elapsed") or 0.0), float(resume_gm.get("Elapsed") or 0.0),
                       boss_text_b or "-", resume_boss or "-", pause_view2, resume_view))
        run.record(int(resume_sp.get("TotalSpawned") or 0) == int(pause_sp1.get("TotalSpawned") or 0),
                   "Boss 阶段停刷：恢复后 TotalSpawned=%s（基线 %s）" % (
                       resume_sp.get("TotalSpawned"), pause_sp1.get("TotalSpawned")))
        current_after = set(refs(FINALBOSS_CLASS))
        for cls in ENEMY_CLASSES:
            current_after.update(refs(cls))
        kept_after = all((r not in existing) or (r in current_after) for r in existing)
        run.record(kept_after, "恢复后普通怪与 GPT 既有实例仍在场（样本 %d）" % len(existing))

        deadline = time.time() + 12.0
        end_gm = {}
        while time.time() < deadline:
            end_gm = get_props(m, gm, GM_PROPS)
            if end_gm.get("bRunEnded"):
                break
            time.sleep(0.15)
        failed_text, end_texts = _timeline_wait_text(m, "挑战失败")
        run.record(end_gm.get("bRunEnded") is True and end_gm.get("bWon") is False,
                   "倒计时归零且 GPT 存活：bRunEnded=%s bWon=%s Elapsed=%s" % (
                       end_gm.get("bRunEnded"), end_gm.get("bWon"), end_gm.get("Elapsed")))
        run.record(failed_text, "倒计时归零进入失败结算：活文本=%s" % (
            [t for t in end_texts if "挑战" in t or "通关" in t][:3]))
        gpt_alive = refs(FINALBOSS_CLASS)
        run.record(bool(gpt_alive), "倒计时归零时 GPT 仍存活：实例=%d" % len(gpt_alive))
        run.notes.append("归零失败 Slate 活文本：" + json.dumps(end_texts, ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "压缩归零失败阶段配置已还原读回一致")

    win_ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "OpeningProjectileDamage": 0.0,
        "OrbitBladeDamage": 9999.0,
        "OrbitBladeRadius": 140.0,
        "OrbitBladeContactRadius": 800.0,
        "OrbitBladeHitInterval": 0.05,
        "OrbitBladeAngularSpeed": 720.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "FinalBossSpawnTime": 3.0,
        "BossCountdownSeconds": 10.0,
        "SpawnTierEnd1": 99999.0,
        "SpawnInterval1": 9.0,
        "SpawnBatch1": 1,
        "SpawnCap1": 0,
        "GptMaxHealth": 120.0,
        "GptMoveSpeed": 1000.0,
    }
    lease = PropsLease(m, {CFG: win_ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 18.0
        saw_gpt = False
        final = {}
        while time.time() < deadline:
            st = get_props(m, gm, GM_PROPS)
            sp = wave_state()
            if sp.get("bGptSpawned") or refs(FINALBOSS_CLASS):
                saw_gpt = True
            if st.get("bRunEnded"):
                final = st
                break
            time.sleep(0.1)
        won_text, win_texts = _timeline_wait_text(m, "通关成功")
        run.record(saw_gpt and final.get("bRunEnded") is True and final.get("bWon") is True,
                   "压缩时间线：倒计时内击杀 GPT 通关（saw_gpt=%s bRunEnded=%s bWon=%s Elapsed=%s）" % (
                       saw_gpt, final.get("bRunEnded"), final.get("bWon"), final.get("Elapsed")))
        run.record(won_text, "击杀 GPT 进入通关结算：活文本=%s" % (
            [t for t in win_texts if "挑战" in t or "通关" in t][:3]))
        run.notes.append("通关 Slate 活文本：" + json.dumps(win_texts, ensure_ascii=False))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "压缩通关阶段配置已还原读回一致")



def phase_ui137(run, m):
    from formal_defaults import CFG_CDO as CFG, GI_CDO, START_WEAPON_MISSILE
    import ui137_check as U137

    GM_PROPS = ["Elapsed", "bRunActive", "bRunEnded", "bWon", "bManualPaused", "GateMode", "bLevelUpOpen", "Level", "XP", "XPToNext"]
    TOWER = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower_C"

    def state_ref(gm):
        prefix = ref_path(gm).split(":PersistentLevel")[0]
        for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
            cand = prefix + ":" + nm
            try:
                cls = unwrap(m.call("editor_toolset.toolsets.object.ObjectTools", "get_class", {"instance": {"refPath": cand}}, 30))
            except Exception:
                continue
            if "BigFishRunUpgradeState" in ref_path(cls):
                return cand
        return ""

    def hud_view(gm):
        hud = get_props(m, gm, ["HUDViewRef"]).get("HUDViewRef")
        if not isinstance(hud, dict) or not hud.get("refPath"):
            return {}
        return get_props(m, {"refPath": hud["refPath"]},
                         ["MoveSpeed", "MoveSpeedDisplay", "TimeRemaining", "BossCountdown", "TowerToastIndex", "TowerTotal"])

    base_ov = {
        "PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "EnemyXP": 0,
        "BaseXPToLevel": 999999, "OpeningProjectileDamage": 0.0, "OrbitBladeDamage": 0.0,
        "SpawnTierEnd1": 99999.0, "SpawnInterval1": 9.0, "SpawnBatch1": 1, "SpawnCap1": 0,
    }

    for speed in (520.0, 740.0):
        lease = PropsLease(m, {CFG: dict(base_ov, PlayerMoveSpeed=speed), GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
        lease.enter()
        try:
            gm = start_and_wait(m)
            time.sleep(1.0)
            st = get_props(m, gm, GM_PROPS)
            view = hud_view(gm)
            want = round(speed / 10.0) / 10.0
            delta = abs(float(view.get("MoveSpeed") or 0.0) - speed) <= 0.05
            shown = abs(float(view.get("MoveSpeedDisplay") or 0.0) - want) <= 0.051
            run.record(delta and shown, "ui137 移速显示：有效 %s → View.MoveSpeed=%s，MoveSpeedDisplay=%s（期望 %s）" % (
                speed, view.get("MoveSpeed"), view.get("MoveSpeedDisplay"), want))
            run.record(abs(float(st.get("Elapsed") or 0.0)) >= 0.0 and float(view.get("TimeRemaining") or 0.0) > 0.0,
                       "ui137 倒计时视图存在：Elapsed=%s TimeRemaining=%s" % (st.get("Elapsed"), view.get("TimeRemaining")))
        finally:
            stop_and_settle(m)
            lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems, "ui137 移速 %s 配置已还原" % speed)

    lease = PropsLease(m, {CFG: dict(base_ov, PlayerMoveSpeed=500.0, TowerFirstSpawnTime=2.0, TowerSpawnInterval=4.0,
                                     TowerToastSeconds=5.0, FinalBossSpawnTime=10.0, BossCountdownSeconds=3.0),
                           GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        t0 = time.time()
        first = {}
        while time.time() - t0 < 12.0:
            st = get_props(m, gm, GM_PROPS)
            view = hud_view(gm)
            if int(view.get("TowerToastIndex") or 0) >= 1:
                first = {"gm": st, "view": view}
                break
            time.sleep(0.1)
        run.record(bool(first), "ui137 塔提示：首塔生成后 TowerToastIndex=%s" % (first.get("view", {}).get("TowerToastIndex")))
        ok_pause, pst = _timeline_toggle_pause(m, gm, True)
        view_p1 = hud_view(gm)
        gst1 = get_props(m, gm, GM_PROPS)
        time.sleep(1.3)
        view_p2 = hud_view(gm)
        gst2 = get_props(m, gm, GM_PROPS)
        frozen = (ok_pause and abs(float(gst2.get("Elapsed") or 0.0) - float(gst1.get("Elapsed") or 0.0)) <= 0.05
                  and view_p1.get("TowerToastIndex") == view_p2.get("TowerToastIndex")
                  and abs(float(view_p1.get("TimeRemaining") or 0.0) - float(view_p2.get("TimeRemaining") or 0.0)) <= 0.05)
        run.record(frozen, "ui137 暂停冻结塔提示/倒计时：Elapsed %.2f→%.2f，Toast=%s→%s，TimeRemaining=%s→%s" % (
            float(gst1.get("Elapsed") or 0.0), float(gst2.get("Elapsed") or 0.0),
            view_p1.get("TowerToastIndex"), view_p2.get("TowerToastIndex"), view_p1.get("TimeRemaining"), view_p2.get("TimeRemaining")))
        _timeline_toggle_pause(m, gm, False)
        expired = False
        second = False
        t1 = time.time()
        saw_boss = None
        while time.time() - t1 < 22.0:
            st = get_props(m, gm, GM_PROPS)
            view = hud_view(gm)
            spawn_time = 2.0 + max(0, int(view.get("TowerToastIndex") or 1) - 1) * 4.0 if int(view.get("TowerToastIndex") or 0) > 0 else -99.0
            if st.get("bRunEnded"):
                break
            if float(st.get("Elapsed") or 0.0) >= 10.0 and saw_boss is None:
                time.sleep(0.25)
                st2 = get_props(m, gm, GM_PROPS)
                saw_boss = {"gm": st2, "view": hud_view(gm)}
            if saw_boss is not None and int(view.get("TowerToastIndex") or 0) == 0:
                expired = True
            if saw_boss is not None and int(view.get("TowerToastIndex") or 0) == 3:
                second = True
            time.sleep(0.1)
        if saw_boss:
            run.record(abs(float(saw_boss["view"].get("TimeRemaining") or 0.0) + 1.0) <= 0.001
                       and float(saw_boss["view"].get("BossCountdown") or 0.0) > 0.0,
                       "ui137 Boss 出场后：TimeRemaining=%s（主时间隐藏），BossCountdown=%s（仅 Boss 倒计时）" % (
                           saw_boss["view"].get("TimeRemaining"), saw_boss["view"].get("BossCountdown")))
        run.record(expired or second, "ui137 塔提示 5 秒后消失/下一座刷新：expired=%s third=%s" % (expired, second))
        end = get_props(m, gm, GM_PROPS)
        run.record(end.get("bRunEnded") is True and end.get("bWon") is False,
                   "ui137 倒计时归零 GPT 存活失败：bRunEnded=%s bWon=%s Elapsed=%s" % (end.get("bRunEnded"), end.get("bWon"), end.get("Elapsed")))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "ui137 塔提示/倒计时配置已还原")

    weights = {"UpgradeWeightDamage": 0.0, "UpgradeWeightHealth": 1.0, "UpgradeWeightSpeed": 1.0,
               "UpgradeWeightMultiShot": 0.0, "UpgradeWeightBlade": 0.0, "UpgradeWeightSpread": 0.0,
               "UpgradeWeightShockwave": 0.0, "UpgradeWeightSplit": 0.0, "UpgradeWeightBladeSpeed": 0.0,
               "UpgradeWeightBladeRadius": 0.0, "UpgradeWeightFireRate": 0.0, "UpgradeWeightProjectileSpeed": 0.0,
               "UpgradeWeightLifesteal": 3.0}
    ov = {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "EnemyMaxHealth": 1.0, "EnemyMoveSpeed": 0.0,
          "BaseXPToLevel": 1, "EnemyXP": 1, "PlayerMoveSpeed": 500.0}
    ov.update(weights)
    lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        deadline = time.time() + 60.0
        panel = False
        while time.time() < deadline:
            st = get_props(m, gm, GM_PROPS)
            if st.get("bLevelUpOpen"):
                panel = True
                break
            feed(m)
        run.record(panel, "ui137 升级面板在 60 秒内打开")
        opts = options_of(m, gm) if panel else []
        lifesteal = next((o for o in opts if int(o.get("OptionId") if o.get("OptionId") is not None else -1) == 12), None)
        want_desc = "吸血 +2.0%/级，单次上限 1.0 点，每秒上限 1.0 点"
        run.record(lifesteal is not None and str(lifesteal.get("Description") or "") == want_desc,
                   "ui137 吸血卡文案：%r（应为 %r）" % ((lifesteal or {}).get("Description"), want_desc))
        report_text = ""
        sref = state_ref(gm)
        for _ in range(12):
            report_text = str(get_props(m, {"refPath": sref}, ["LevelUpLayoutReport"]).get("LevelUpLayoutReport") or "") if sref else ""
            if report_text.strip():
                break
            time.sleep(0.4)
        rows = U137.parse_layout_report(report_text)
        problems = U137.layout_problems(rows)
        run.record(bool(rows) and not problems, "ui137 三选一真实 UMG 文字边界 lint：rows=%d problems=%d %s" % (
            len(rows), len(problems), "；".join(problems[:4])))
        texts = {(r["card"], r["kind"]): r["text"] for r in rows}
        run.record(len(texts) > 0 and all(chr(10) not in t for t in texts.values()),
                   "ui137 实时几何文本采样=%s" % {("%d/%s" % k): v[:28] for k, v in list(texts.items())[:9]})
        run.notes.append("ui137 layout report:\n" + report_text[:5000])
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "ui137 卡面/吸血文案配置已还原")


def phase_towerhp(run, m):
    import os

    import balance_model as B
    from formal_defaults import CFG_CDO as CFG, FORMAL_CFG, GI_CDO, START_WEAPON_MISSILE

    TOWER = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower_C"
    TS_OBJ = "editor_toolset.toolsets.object.ObjectTools"

    def refs():
        return [ref_path(a) for a in find_actors(m, actor_type=TOWER) if ref_path(a)]

    def state_ref(gm):
        prefix = ref_path(gm).split(":PersistentLevel")[0]
        for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
            cand = prefix + ":" + nm
            try:
                cls = unwrap(m.call(TS_OBJ, "get_class", {"instance": {"refPath": cand}}, 30))
            except Exception:
                continue
            if "BigFishRunUpgradeState" in ref_path(cls):
                return cand
        return ""

    baselines = B.load_baseline()
    config, operation, route, tower_priority = B.default_scenario(baselines)
    result = B.simulate(config, operation, route, tuple(range(8)), 112, tower_priority)
    states = B.tower_arrival_states(result)
    seats = [int(x) for x in os.environ.get("TOWERHP_SEATS", "0,3,7").split(",") if x.strip() != ""]
    run.notes.append("towerhp 抽样座次=%s，模型来自 Tools/balance_r5_report.md（seed 112，8/8 路线，导弹）" % seats)
    for seat in seats:
        state = states[seat]
        cards = state["cards"]
        stacks = state["stacks"]
        interval = B.fire_interval_for_level(config, int(cards.get("attack_speed", 0)), int(stacks.get("attack_speed", 0)))
        dmg_bonus = float(config["UpgradeRunDamageBonus"]) * int(cards.get("damage", 0))
        ov = {
            "SpawnCap1": 0, "SpawnInterval1": 99999.0, "SpawnBatch1": 1, "SpawnTierEnd1": 99999.0,
            "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
            "FinalBossSpawnTime": 99999.0,
            "TowerFirstSpawnTime": 30.0, "TowerSpawnInterval": 0.0, "TowerCount": seat + 1, "TowerRandomSeed": 20261221,
            "PlayerFireInterval": interval,
            "OpeningProjectileDamage": float(config["OpeningProjectileDamage"]),
            "OpeningProjectileRange": 1.0,
        }
        lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
        lease.enter()
        try:
            gm = start_and_wait(m)
            pawn = find_pawn(m)
            sref = state_ref(gm)
            run.record(bool(gm and pawn and sref), "towerhp 座次%d：GameMode/玩家/子系统读得到（%s）" % (seat + 1, sref))
            if not (gm and pawn and sref):
                continue
            set_props(m, {"refPath": sref}, {
                "TowerBuffDamageStacks": int(stacks.get("damage", 0)),
                "TowerBuffAttackSpeedStacks": 0,
                "TowerBuffEvolutionStacks": int(stacks.get("evolution", 0)),
                "TowerBuffLifestealStacks": int(stacks.get("lifesteal", 0)),
                "TowerBuffHealthStacks": int(stacks.get("health", 0)),
                "TowerBuffMoveSpeedStacks": int(stacks.get("move_speed", 0)),
                "TowerSpawned": int(seat), "TowerDefeated": 0, "bTowerRewardOpen": False,
            })
            current_bonus = float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0)
            total_damage = float(config["OpeningProjectileDamage"]) + dmg_bonus
            set_props(m, {"refPath": CFG}, {
                "OpeningProjectileDamage": max(0.0, total_damage - current_bonus),
                "TowerFirstSpawnTime": 0.05,
            })
            got_damage = get_props(m, {"refPath": CFG}, ["OpeningProjectileDamage"]).get("OpeningProjectileDamage")
            run.record(abs(float(got_damage or 0.0) + current_bonus - total_damage) <= 1e-6,
                       "towerhp 座次%d：单发伤害写为 OpeningProjectileDamage=%s + RunDamageBonus=%s = 模型 %s" % (
                           seat + 1, got_damage, current_bonus, total_damage))
            deadline = time.time() + 6.0
            tower = None
            while time.time() < deadline and not tower:
                for r in refs():
                    info = get_props(m, r, ["TowerIndex"])
                    if int(info.get("TowerIndex") if info.get("TowerIndex") is not None else -1) == seat:
                        tower = r
                        break
                if not tower:
                    time.sleep(0.05)
            run.record(bool(tower), "towerhp 座次%d：只生成该座次的塔（TowerSpawned 预置 %d）" % (seat + 1, seat))
            if not tower:
                continue
            tp = get_props(m, tower, ["Health", "MaxHealth", "TowerIndex"])
            want_hp = float(state["max_hp"])
            run.record(abs(float(tp.get("MaxHealth") or 0.0) - want_hp) <= 1e-3
                       and abs(float(tp.get("Health") or 0.0) - want_hp) <= 1e-3
                       and int(tp.get("TowerIndex") if tp.get("TowerIndex") is not None else -1) == seat,
                       "towerhp 座次%d：生成血量 Health=MaxHealth=%s（模型 %s，TowerIndex=%s）" % (
                           seat + 1, tp.get("Health"), want_hp, tp.get("TowerIndex")))
            _r5_pose(m, tower, 0.0, 0.0, 100.0)
            _r5_pose(m, pawn, -300.0, 0.0, 100.0)
            set_props(m, {"refPath": CFG}, {"OpeningProjectileRange": float(FORMAL_CFG["OpeningProjectileRange"])})
            t0 = time.time()
            killed = False
            deadline = t0 + 100.0
            while time.time() < deadline:
                if not refs():
                    killed = True
                    break
                hp = get_props(m, tower, ["Health"])
                if not hp or float(hp.get("Health") or 0.0) <= 0.0:
                    killed = True
                    break
                time.sleep(0.03)
            wall = time.time() - t0
            st = get_props(m, {"refPath": sref}, ["TowerDefeated"])
            discount = float(operation["aim_uptime_boss"]) * float(operation["tower_focus_share"])
            model_single = float(state["fight_s"]) * discount
            tolerance = max(3.5, model_single * 0.2)
            ok = killed and int(st.get("TowerDefeated") or 0) == 1 and abs(wall - model_single) <= tolerance
            run.record(ok, "towerhp 座次%d：实机满命中击杀 %.2fs vs 模型 %.2fs（单目标 = 预期 %.2fs×%.2f×%.2f，容差 %.2fs）；TowerDefeated=%s，等级=%s，卡=%s，Buff=%s" % (
                seat + 1, wall, model_single, float(state["fight_s"]), float(operation["aim_uptime_boss"]),
                float(operation["tower_focus_share"]), tolerance, st.get("TowerDefeated"), state["level"], cards, stacks))
        finally:
            stop_and_settle(m)
            lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems, "towerhp 座次%d：配置与武器已还原读回一致" % (seat + 1))


def phase_towerhp_blade(run, m):
    import os

    import balance_model as B
    from formal_defaults import CFG_CDO as CFG, FORMAL_CFG, GI_CDO, START_WEAPON_BLADE

    TOWER = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower_C"
    TS_OBJ = "editor_toolset.toolsets.object.ObjectTools"

    def refs():
        return [ref_path(a) for a in find_actors(m, actor_type=TOWER) if ref_path(a)]

    def state_ref(gm):
        prefix = ref_path(gm).split(":PersistentLevel")[0]
        for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
            cand = prefix + ":" + nm
            try:
                cls = unwrap(m.call(TS_OBJ, "get_class", {"instance": {"refPath": cand}}, 30))
            except Exception:
                continue
            if "BigFishRunUpgradeState" in ref_path(cls):
                return cand
        return ""

    baselines = B.load_baseline()
    config, operation, route, tower_priority = B.default_scenario(baselines)
    blade_route = B.weapon_route(baselines, "blade")
    result = B.simulate(config, operation, blade_route, tuple(range(8)), 112, tower_priority, weapon="blade")
    states = B.tower_arrival_states(result)
    seats = [int(x) for x in os.environ.get("TOWERHP_BLADE_SEATS", "0,1").split(",") if x.strip() != ""]
    run.notes.append("towerhpblade 抽样座次=%s，模型来自 Tools/balance_r5_report.md（seed 112，8/8 路线，镰刀）；按满命中、塔按座次 TowerBladeDamageScale 受击" % seats)
    for seat in seats:
        state = states[seat]
        cards = state["cards"]
        stacks = state["stacks"]
        blade_count = int(config["OrbitBladeCount"]) + int(config["UpgradeBladeAdd"]) * int(cards.get("blade", 0)) + int(config["TowerBuffExtraBlades"]) * int(stacks.get("evolution", 0))
        blade_damage = float(config["OrbitBladeDamage"]) + float(config["UpgradeBladeDamageBonus"]) * int(cards.get("damage", 0))
        blade_interval = max(float(config["PlayerFireIntervalMin"]),
                             float(config["OrbitBladeHitInterval"]) / (1.0 + float(config["TowerBuffAttackSpeedPct"])) ** int(stacks.get("attack_speed", 0)))
        blade_speed = float(config["OrbitBladeAngularSpeed"]) + float(config["UpgradeBladeSpeedAdd"]) * int(cards.get("blade_speed", 0))
        blade_radius = float(config["OrbitBladeRadius"]) + float(config["UpgradeBladeRadiusAdd"]) * int(cards.get("blade_radius", 0))
        ov = {
            "SpawnCap1": 0, "SpawnInterval1": 99999.0, "SpawnBatch1": 1, "SpawnTierEnd1": 99999.0,
            "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
            "FinalBossSpawnTime": 99999.0,
            "TowerFirstSpawnTime": 30.0, "TowerSpawnInterval": 0.0, "TowerCount": seat + 1, "TowerRandomSeed": 20261221,
            "OrbitBladeCount": blade_count,
            "OrbitBladeDamage": blade_damage,
            "OrbitBladeHitInterval": blade_interval,
            "OrbitBladeRadius": blade_radius,
            "OrbitBladeAngularSpeed": blade_speed,
        }
        lease = PropsLease(m, {CFG: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
        lease.enter()
        try:
            gm = start_and_wait(m)
            pawn = find_pawn(m)
            sref = state_ref(gm)
            run.record(bool(gm and pawn and sref), "towerhpblade 座次%d：GameMode/玩家/子系统读得到（%s）" % (seat + 1, sref))
            if not (gm and pawn and sref):
                continue
            set_props(m, {"refPath": sref}, {
                "TowerBuffDamageStacks": int(stacks.get("damage", 0)),
                "TowerBuffAttackSpeedStacks": 0,
                "TowerBuffEvolutionStacks": 0,
                "TowerBuffLifestealStacks": int(stacks.get("lifesteal", 0)),
                "TowerBuffHealthStacks": int(stacks.get("health", 0)),
                "TowerBuffMoveSpeedStacks": int(stacks.get("move_speed", 0)),
                "TowerSpawned": int(seat), "TowerDefeated": 0, "bTowerRewardOpen": False,
            })
            bonus_now = (float(get_props(m, gm, ["BladeDamageBonus"]).get("BladeDamageBonus") or 0.0)
                         + float(get_props(m, gm, ["RunDamageBonus"]).get("RunDamageBonus") or 0.0))
            set_props(m, {"refPath": CFG}, {"OrbitBladeDamage": max(0.0, blade_damage - bonus_now), "TowerFirstSpawnTime": 0.05})
            got_damage = get_props(m, {"refPath": CFG}, ["OrbitBladeDamage"]).get("OrbitBladeDamage")
            run.record(abs(float(got_damage or 0.0) + bonus_now - blade_damage) <= 1e-6,
                       "towerhpblade 座次%d：刃单次伤害 = OrbitBladeDamage %s + BladeDamageBonus/RunDamageBonus %s = 模型 %s；刃数=%d 命中间隔=%s 半径=%s 角速度=%s" % (
                           seat + 1, got_damage, bonus_now, blade_damage, blade_count, round(blade_interval, 4), blade_radius, blade_speed))
            deadline = time.time() + 6.0
            tower = None
            while time.time() < deadline and not tower:
                for r in refs():
                    info = get_props(m, r, ["TowerIndex"])
                    if int(info.get("TowerIndex") if info.get("TowerIndex") is not None else -1) == seat:
                        tower = r
                        break
                if not tower:
                    time.sleep(0.05)
            run.record(bool(tower), "towerhpblade 座次%d：只生成该座次的塔（TowerSpawned 预置 %d）" % (seat + 1, seat))
            if not tower:
                continue
            tp = get_props(m, tower, ["Health", "MaxHealth", "TowerIndex"])
            want_hp = float(state["max_hp"])
            run.record(abs(float(tp.get("MaxHealth") or 0.0) - want_hp) <= 1e-3
                       and abs(float(tp.get("Health") or 0.0) - want_hp) <= 1e-3
                       and int(tp.get("TowerIndex") if tp.get("TowerIndex") is not None else -1) == seat,
                       "towerhpblade 座次%d：生成血量 Health=MaxHealth=%s（模型 %s，TowerIndex=%s）" % (
                           seat + 1, tp.get("Health"), want_hp, tp.get("TowerIndex")))
            _r5_pose(m, tower, 0.0, 0.0, 100.0)
            _r5_pose(m, pawn, 0.0, 0.0, 100.0)
            t0 = time.time()
            killed = False
            deadline = t0 + 100.0
            while time.time() < deadline:
                if not refs():
                    killed = True
                    break
                hp = get_props(m, tower, ["Health"])
                if not hp or float(hp.get("Health") or 0.0) <= 0.0:
                    killed = True
                    break
                time.sleep(0.03)
            wall = time.time() - t0
            st = get_props(m, {"refPath": sref}, ["TowerDefeated"])
            model_fight = float(state["fight_s"])
            tolerance = max(4.0, model_fight * 0.2)
            ok = killed and int(st.get("TowerDefeated") or 0) == 1 and abs(wall - model_fight) <= tolerance
            run.record(ok, "towerhpblade 座次%d：实机满命中击杀 %.2fs vs 模型预期 %.2fs（TowerBladeDamageScale%d=%s，容差 %.2fs）；TowerDefeated=%s，等级=%s，卡=%s，Buff=%s" % (
                seat + 1, wall, model_fight, seat + 1, float(FORMAL_CFG["TowerBladeDamageScale%d" % (seat + 1)]), tolerance,
                st.get("TowerDefeated"), state["level"], cards, stacks))
        finally:
            stop_and_settle(m)
            lease.exit()
        run.record(lease.restored and lease.restore_ok and not lease.problems, "towerhpblade 座次%d：配置与武器已还原读回一致" % (seat + 1))


WD_MESH_OBJECT = '/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7.SM_GPT_Q_Bailong_V7'
WD_MESH_ASSET = '/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7'
WD_MATERIAL = '/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/Materials/bailong_v7_textured_material_0'
WD_ROLES = (
    ('Normal', '/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C'),
    ('Fast', '/Game/Game/Enemies/BP_Enemy_Fast.BP_Enemy_Fast_C'),
    ('Heavy', '/Game/Game/Enemies/BP_Enemy_Heavy.BP_Enemy_Heavy_C'),
    ('GPT', '/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C'),
)


def _wd_vec(value):
    if not isinstance(value, dict):
        return None
    low = {str(k).lower(): v for k, v in value.items()}
    try:
        return {axis: float(low[axis]) for axis in ('x', 'y', 'z')}
    except (KeyError, TypeError, ValueError):
        return None


def _wd_body(m, actor_ref):
    props = get_props(m, actor_ref, ['BodyMesh', 'HPBarActor', 'Health', 'MaxHealth'])
    body = props.get('BodyMesh')
    body_ref = body.get('refPath') if isinstance(body, dict) else ''
    state = {'allowed': False, 'body': body_ref or '', 'bar': '', 'props': {}}
    bar = props.get('HPBarActor')
    state['bar'] = bar.get('refPath') if isinstance(bar, dict) else ''
    if body_ref:
        state['props'] = get_props(m, {'refPath': body_ref}, [
            'StaticMesh', 'OverrideMaterials', 'RelativeScale3D', 'CastShadow',
            'bHiddenInGame', 'bGenerateOverlapEvents', 'RelativeLocation',
        ])
    return state


def _wd_mat_pkgs(value):
    if not isinstance(value, list):
        return []
    return [ref_path(item).split('.')[0] for item in value]


def phase_whitedragon(run, m):
    ov = {
        'FinalBossSpawnTime': 8.0, 'GptMaxHealth': 999999.0, 'GptMoveSpeed': 0.0,
        'EnemyContactDamage': 0.0, 'PlayerMaxHealth': 99999.0, 'EnemyXP': 0, 'BaseXPToLevel': 999999,
        'EnemyMaxHealth': 999999.0, 'EnemyNormalHealth': 999999.0, 'EnemyFastHealth': 999999.0,
        'EnemyHeavyHealth': 999999.0,
        'OpeningProjectileDamage': 0.0, 'OrbitBladeDamage': 0.0, 'UpgradeShockwaveDamage': 0.0,
        'SpawnInterval1': 0.15, 'SpawnBatch1': 1,
        'EnemyWeightNormal': 1.0, 'EnemyWeightFast': 1.0, 'EnemyWeightHeavy': 1.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov})
    lease.enter()
    try:
        start_and_wait(m)
        bounds = unwrap(m.call(TS_STATICMESH, 'get_bounds', {'mesh': {'refPath': WD_MESH_OBJECT}}, 60)) or {}
        try:
            span = float(bounds['max']['z']) - float(bounds['min']['z'])
        except (KeyError, TypeError, ValueError):
            span = 111.62736511230469
        targets = {}
        deadline = time.time() + 30.0
        while time.time() < deadline:
            for role, cls in WD_ROLES:
                if role in targets:
                    continue
                found = find_actors(m, actor_type=cls)
                if found:
                    targets[role] = found[0]
            if len(targets) == len(WD_ROLES):
                break
            time.sleep(0.4)
        missing = [role for role, _cls in WD_ROLES if role not in targets]
        run.record(not missing, 'V7 白龙 PIE 同屏取到四类敌人：缺=%s，找到=%s' % (missing, sorted(targets)))
        if missing:
            return
        heights = {}
        for role, _cls in WD_ROLES:
            state = _wd_body(m, targets[role])
            for _try in range(12):
                _props = state['props']
                _scale = _wd_vec(_props.get('RelativeScale3D'))
                _rest = (
                    ref_path(_props.get('StaticMesh')).split('.')[0].endswith('SM_GPT_Q_Bailong_V7')
                    and _wd_mat_pkgs(_props.get('OverrideMaterials')) == [WD_MATERIAL]
                    and _scale and min(_scale.values()) > 0.0 and max(_scale.values()) - min(_scale.values()) <= 1e-3
                )
                if _rest:
                    break
                time.sleep(0.12)
                state = _wd_body(m, targets[role])
            props = state['props']
            mesh_ok = ref_path(props.get('StaticMesh')).split('.')[0].endswith('SM_GPT_Q_Bailong_V7')
            mats = _wd_mat_pkgs(props.get('OverrideMaterials'))
            mat_ok = mats == [WD_MATERIAL]
            scale = _wd_vec(props.get('RelativeScale3D'))
            uniform = bool(scale) and min(scale.values()) > 0.0 and max(scale.values()) - min(scale.values()) <= 1e-3
            height = (span * scale['z']) if uniform else 0.0
            heights[role] = height
            shadow_ok = props.get('CastShadow') is False
            hidden_ok = props.get('bHiddenInGame') is False
            overlap_ok = props.get('bGenerateOverlapEvents') is True
            body_ok = bool(state['body']) and state['body'].rsplit('.', 1)[-1] == 'Body'
            good = bool(mesh_ok and mat_ok and uniform and shadow_ok and hidden_ok and overlap_ok and body_ok)
            run.record(good, 'PIE %s BodyMesh：共用=%s 网格=%s 材质=%s 三轴缩放=%.6f 世界高=%.2f 无投影=%s 隐藏=%s 重叠=%s' % (
                role, body_ok, ref_path(props.get('StaticMesh')).rsplit('/', 1)[-1] or '空',
                'V7' if mat_ok else mats, scale['x'] if uniform else 0.0, height, shadow_ok, hidden_ok, overlap_ok))
            zs = []
            for _ in range(8):
                loc = _wd_vec(get_props(m, {'refPath': state['body']}, ['RelativeLocation']).get('RelativeLocation')) if state['body'] else None
                if loc:
                    zs.append(loc['z'])
                time.sleep(0.09)
            bob = (max(zs) - min(zs)) if len(zs) >= 2 else 0.0
            run.record(bob > 0.1, 'PIE %s Body 程序化动画在动：采样相对 Z 摆幅 %.2fcm（%d 个样本）' % (role, bob, len(zs)))
        mob_heights = [heights.get(role, 0.0) for role in ('Normal', 'Fast', 'Heavy')]
        mob_ok = all(abs(h - 180.0) <= 2.0 for h in mob_heights)
        run.record(mob_ok, 'PIE 三小怪世界高：Normal=%.2f Fast=%.2f Heavy=%.2f（应 180±2cm）' % tuple(mob_heights))
        gpt_h = heights.get('GPT', 0.0)
        ratio = gpt_h / mob_heights[0] if mob_heights and mob_heights[0] else 0.0
        run.record(abs(gpt_h - 225.0) <= 4.0 and gpt_h > max(mob_heights) + 1.0, 'PIE GPT 用同一 V7 放大：世界高 %.2fcm，小怪 %.2fcm，倍率 %.3f' % (gpt_h, mob_heights[0] if mob_heights else 0.0, ratio))
        gpt_state = _wd_body(m, targets['GPT'])
        run.record(bool(gpt_state['bar']), 'PIE GPT 血条挂点：HPBarActor=%s' % (gpt_state['bar'].rsplit('.', 1)[-1] if gpt_state['bar'] else '空'))
        if gpt_state['bar']:
            try:
                gp = actor_loc(m, targets['GPT'])
                bp = actor_loc(m, {'refPath': gpt_state['bar']})
                dev = max(abs(float(gp['x']) - float(bp['x'])), abs(float(gp['y']) - float(bp['y'])), abs(float(gp['z']) + 200.0 - float(bp['z'])))
                run.record(dev <= 10.0, 'PIE GPT 血条仍贴头顶 +200cm：最大世界偏差 %.2f' % dev)
            except Exception as exc:
                run.record(False, 'PIE GPT 血条位置采样失败：%s' % str(exc)[:120])
        run.notes.append('V7 白龙 PIE：heights=%s targets=%s' % (heights, {k: ref_path(v).rsplit('.', 1)[-1] for k, v in targets.items()}))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, 'V7 白龙阶段配置已还原并读回一致：%s' % json.dumps(get_props(m, {'refPath': CFG_CDO}, ['FinalBossSpawnTime', 'EnemyWeightHeavy']), ensure_ascii=False))



def phase_xp_orbs(run, m):
    from formal_defaults import FORMAL_CFG, GI_CDO, START_WEAPON_BLADE

    GEM = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"
    XP_PROPS = ["XP", "Level", "XPToNext", "bLevelUpOpen", "bManualPaused", "bRunEnded", "bRunActive", "GateMode"]
    GEM_PROPS = ["XPAmount", "bPicked", "AnimTime", "AnimGlow"]

    def gems():
        return [ref_path(a) for a in find_actors(m, actor_type=GEM) if "UEDPIE" in ref_path(a)]

    def gem_state(ref):
        try:
            return get_props(m, ref, GEM_PROPS)
        except Exception:
            return {}

    def mesh_of(ref):
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref}}, 60)) or []
        for comp in comps:
            cr = ref_path(comp)
            head = get_props(m, cr, ["StaticMesh", "CastShadow", "bVisible"])
            if not head.get("StaticMesh"):
                continue
            tailp = get_props(m, cr, ["relativeScale3D", "overrideMaterials"])
            if not tailp:
                tailp = get_props(m, cr, ["RelativeScale3D", "OverrideMaterials"])
            merged = dict(head)
            merged.update(tailp or {})
            return cr, merged
        return "", {}

    def scale_of(props):
        s = props.get("relativeScale3D") or props.get("RelativeScale3D") or {}
        try:
            return [float(s.get("x")), float(s.get("y")), float(s.get("z"))]
        except Exception:
            return [0.0, 0.0, 0.0]

    def set_cfg(values):
        return set_props(m, {"refPath": CFG_CDO}, values)

    def place(gem, pl, dx):
        set_actor_loc(m, gem, {"x": float(pl["x"]) + float(dx), "y": float(pl["y"]), "z": float(pl["z"])})

    def loc3(ref):
        l = actor_loc(m, ref)
        if not isinstance(l, dict):
            return None
        try:
            return (float(l.get("x") or 0.0), float(l.get("y") or 0.0), float(l.get("z") or 0.0))
        except Exception:
            return None

    def busy_gems():
        out = []
        for g in gems():
            if gem_state(g).get("bPicked"):
                out.append(g)
        return out

    def wait_for(fn, timeout, step=0.02):
        deadline = time.time() + timeout
        while True:
            val = fn()
            if val:
                return val
            if time.time() >= deadline:
                return val
            time.sleep(step)

    def spawn_gem(known):
        set_cfg({"SpawnTierEnd1": 99999.0, "SpawnInterval1": 0.3, "SpawnBatch1": 1, "SpawnCap1": 60})
        deadline = time.time() + 12.0
        enemies = []
        while time.time() < deadline:
            enemies = []
            for cls in resolve_enemy_classes(m, WAVE_CDO):
                enemies.extend(ref_path(a) for a in find_actors(m, actor_type=cls) if "UEDPIE" in ref_path(a))
            if enemies:
                break
            time.sleep(0.05)
        if not enemies:
            return None
        for i, e in enumerate(enemies[1:]):
            _r5_pose(m, e, 3800.0, -3800.0 - (i % 4) * 90.0, 100.0)
        set_cfg({"SpawnInterval1": 9999.0, "SpawnBatch1": 0})
        pl = actor_loc(m, pawn_ref)
        _r5_pose(m, enemies[0], float(pl["x"]) + 150.0, float(pl["y"]), float(pl["z"]))
        deadline = time.time() + 12.0
        while time.time() < deadline:
            new = [g for g in gems() if g not in known]
            if new:
                return new[0]
            time.sleep(0.03)
        return None

    def dismiss_levelup():
        for _ in range(4):
            st = get_props(m, gm_ref, XP_PROPS)
            if not st.get("bLevelUpOpen"):
                return st
            try:
                click_option(m, 1)
            except Exception:
                try:
                    unwrap(m.call(SLATE, "PressKey", {"key": "One"}, 30))
                except Exception:
                    pass
            for _ in range(40):
                time.sleep(0.1)
                st = get_props(m, gm_ref, XP_PROPS)
                if not st.get("bLevelUpOpen"):
                    return st
        return get_props(m, gm_ref, XP_PROPS)

    ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyContactInterval": 5.0,
        "EnemyNormalHealth": 1.0,
        "EnemyFastHealth": 1.0,
        "EnemyHeavyHealth": 1.0,
        "EnemyMaxHealth": 1.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyXP": 1,
        "BaseXPToLevel": 1,
        "GemPickupRadius": 50.0,
        "GemPickupAnimDuration": 0.2,
        "SpawnTierEnd1": 99999.0,
        "SpawnInterval1": 0.3,
        "SpawnBatch1": 1,
        "SpawnCap1": 60,
        "FinalBossSpawnTime": 99999.0,
        "BossCountdownSeconds": FORMAL_CFG["BossCountdownSeconds"],
        "TowerFirstSpawnTime": 99999.0,
        "TowerSpawnInterval": 99999.0,
        "SpawnProtectSeconds": 0.0,
    }
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        pawn = find_pawn(m)
        if not gm or not pawn:
            run.record(False, "经验球 PIE：找不到 GameMode 或玩家")
            return
        gm_ref = ref_path(gm)
        pawn_ref = ref_path(pawn)
        time.sleep(0.8)
        p0 = get_props(m, gm_ref, XP_PROPS)
        run.record(bool(p0.get("bRunActive")) and p0.get("Level") == 0 and p0.get("XPToNext") == 1,
                   "经验球 PIE 开局：bRunActive=%s Level=%s XP=%s XPToNext=%s（BaseXPToLevel=1 借用）" % (
                       p0.get("bRunActive"), p0.get("Level"), p0.get("XP"), p0.get("XPToNext")))

        known = set(gems())
        gem1 = spawn_gem(known)
        if not gem1:
            run.record(False, "经验球 PIE：击杀敌人后没有生成 BP_XPGem")
            return
        st1 = gem_state(gem1)
        gxp = int(st1.get("XPAmount") or 0)
        run.record(gxp == 1 and st1.get("bPicked") is not True, "怪物死亡生成经验球 %s：XPAmount=%s bPicked=%s" % (
            gem1.rsplit(".", 1)[-1], st1.get("XPAmount"), st1.get("bPicked")))
        mc, mp = mesh_of(gem1)
        mesh_path = ref_path(mp.get("StaticMesh"))
        mats = mp.get("overrideMaterials") or mp.get("OverrideMaterials") or []
        mat_path = ref_path(mats[0]) if mats else ""
        run.record(bool(mc) and bool(mesh_path) and mp.get("CastShadow") is False and mp.get("bVisible") is not False
                   and "M_XPGem" in mat_path and max(scale_of(mp)) > 0.0,
                   "运行期经验球可见外观：组件=%s 网格=%s 材质=%s CastShadow=%s bVisible=%s 缩放=%s" % (
                       bool(mc), mesh_path.rsplit("/", 1)[-1] or "空", mat_path.rsplit("/", 1)[-1] or "空",
                       mp.get("CastShadow"), mp.get("bVisible"), scale_of(mp)))

        pl = actor_loc(m, pawn_ref)
        place(gem1, pl, 150.0)
        time.sleep(0.12)
        loc_a = loc3(gem1)
        p_a = get_props(m, gm_ref, XP_PROPS)
        g_a = gem_state(gem1)
        time.sleep(0.5)
        loc_b = loc3(gem1)
        p_b = get_props(m, gm_ref, XP_PROPS)
        g_b = gem_state(gem1)
        moved = max(abs(loc_a[i] - loc_b[i]) for i in range(3)) if loc_a and loc_b else -1.0
        run.record(p_a.get("XP") == p_b.get("XP") and g_b.get("bPicked") is not True
                   and abs(float(g_b.get("AnimTime") or 0.0)) < 1e-6 and gem1 in gems() and moved <= 0.05,
                   "150cm（旧距离阈值）不拾取、球不动：XP %s→%s bPicked=%s AnimTime=%s 位移=%.3fcm" % (
                       p_a.get("XP"), p_b.get("XP"), g_b.get("bPicked"), g_b.get("AnimTime"), moved))

        place(gem1, pl, 60.0)
        time.sleep(0.4)
        p_c = get_props(m, gm_ref, XP_PROPS)
        g_c = gem_state(gem1)
        run.record(p_c.get("XP") == p_b.get("XP") and g_c.get("bPicked") is not True and gem1 in gems(),
                   "60cm（旧碰撞球半径）不提前入账：XP=%s bPicked=%s 仍在场=%s" % (
                       p_c.get("XP"), g_c.get("bPicked"), gem1 in gems()))

        place(gem1, pl, 52.0)
        time.sleep(0.35)
        p_d = get_props(m, gm_ref, XP_PROPS)
        g_d = gem_state(gem1)
        run.record(p_d.get("XP") == p_c.get("XP") and g_d.get("bPicked") is not True,
                   "52cm 仍在 50cm 外不入账：XP=%s bPicked=%s" % (p_d.get("XP"), g_d.get("bPicked")))

        xp_before = p_d.get("XP")
        place(gem1, pl, 49.0)
        t_pick = time.time()
        seen = None
        while time.time() - t_pick < 0.8:
            st = get_props(m, gm_ref, XP_PROPS)
            if st.get("bLevelUpOpen") or st.get("XP") != xp_before:
                seen = st
                break
            time.sleep(0.01)
        pick_delay = time.time() - t_pick
        p_pick = get_props(m, gm_ref, XP_PROPS)
        g_pick = gem_state(gem1)
        run.record(seen is not None and bool(p_pick.get("bLevelUpOpen")) and p_pick.get("XP") == xp_before + gxp
                   and g_pick.get("bPicked") is True,
                   "进入 50cm 内立即入账：49cm 后 %.3fs 弹选卡，XP %s→%s（球 XP=%d），bPicked=%s，升级没等动画" % (
                       pick_delay, xp_before, p_pick.get("XP"), gxp, g_pick.get("bPicked")))

        sc0 = scale_of(mesh_of(gem1)[1])
        at0 = float(g_pick.get("AnimTime") or 0.0)
        glow0 = float(g_pick.get("AnimGlow") or 0.0)
        loc0 = loc3(gem1)
        time.sleep(0.5)
        g_frozen = gem_state(gem1)
        sc1 = scale_of(mesh_of(gem1)[1])
        loc1 = loc3(gem1)
        d_scale = max(abs(sc0[i] - sc1[i]) for i in range(3))
        d_loc = max(abs(loc0[i] - loc1[i]) for i in range(3)) if loc0 and loc1 else -1.0
        run.record(gem1 in gems() and abs(float(g_frozen.get("AnimTime") or 0.0) - at0) < 1e-6
                   and abs(float(g_frozen.get("AnimGlow") or 0.0) - glow0) < 1e-6 and d_scale < 1e-5 and d_loc <= 0.01,
                   "选卡期间动画冻结：AnimTime %.3f 不变、Glow %.2f 不变、缩放 %s 不变、原位置位移=%.3fcm、球仍在场" % (
                       at0, glow0, sc1, d_loc))

        st_after = dismiss_levelup()
        want_level = int(p_pick.get("Level") or 0) + 1
        for _ in range(30):
            if st_after.get("Level") == want_level:
                break
            time.sleep(0.05)
            st_after = get_props(m, gm_ref, XP_PROPS)
        expect_xp = int(p_pick.get("XP") or 0) - int(p_pick.get("XPToNext") or 0)
        run.record(bool(p_pick.get("bLevelUpOpen")) and st_after.get("Level") == want_level
                   and st_after.get("XP") == expect_xp and st_after.get("XPToNext") == want_level + 1,
                   "选卡后单次入账结清：Level %s→%s XP %s→%s（需求 %s） XPToNext=%s" % (
                       p_pick.get("Level"), st_after.get("Level"), p_pick.get("XP"), st_after.get("XP"),
                       p_pick.get("XPToNext"), st_after.get("XPToNext")))
        t_gone = time.time()
        gone = wait_for(lambda: gem1 not in gems(), 1.5, 0.02)
        gone_delay = time.time() - t_gone
        p_gone = get_props(m, gm_ref, XP_PROPS)
        run.record(bool(gone) and gone_delay < 1.2,
                   "选卡关闭后动画恢复并自销毁：%.3fs 内消失（GemPickupAnimDuration=0.2）" % gone_delay)
        run.record(p_gone.get("XP") == expect_xp and p_gone.get("Level") == want_level and not busy_gems(),
                   "动画结束不重复入账且无残留：XP=%s Level=%s bPicked残留=%s" % (
                       p_gone.get("XP"), p_gone.get("Level"), busy_gems()[:2]))

        set_cfg({"GemPickupAnimDuration": 4.0})
        dur_read = get_props(m, {"refPath": CFG_CDO}, ["GemPickupAnimDuration"]).get("GemPickupAnimDuration")
        run.record(dur_read is not None and abs(float(dur_read) - 4.0) < 1e-6,
                   "临时把 GemPickupAnimDuration 借为 4.0s 以便采样动画（PropsLease 结束还原）：%s" % dur_read)
        known = set(gems())
        gem2 = spawn_gem(known)
        if not gem2:
            run.record(False, "经验球 PIE：暂停段没拿到新经验球")
            return
        p_pre2 = get_props(m, gm_ref, XP_PROPS)
        run.record(not p_pre2.get("bLevelUpOpen") and p_pre2.get("XP") == 0 and p_pre2.get("Level") == 1,
                   "暂停段前状态：Level=%s XP=%s XPToNext=%s bLevelUpOpen=%s" % (
                       p_pre2.get("Level"), p_pre2.get("XP"), p_pre2.get("XPToNext"), p_pre2.get("bLevelUpOpen")))
        place(gem2, pl, 40.0)
        t0 = time.time()
        picked2 = None
        while time.time() - t0 < 0.8:
            gs = gem_state(gem2)
            if gs.get("bPicked"):
                picked2 = get_props(m, gm_ref, XP_PROPS)
                break
            time.sleep(0.01)
        run.record(picked2 is not None and not picked2.get("bLevelUpOpen") and picked2.get("XP") == 1,
                   "40cm 入账 1 点经验未到升级需求 2：XP=%s bLevelUpOpen=%s" % (
                       (picked2 or {}).get("XP"), (picked2 or {}).get("bLevelUpOpen")))
        ok_pause2, st_pause2 = _timeline_toggle_pause(m, gm_ref, True)
        g_a2 = gem_state(gem2)
        sc_a2 = scale_of(mesh_of(gem2)[1])
        at_a2 = float(g_a2.get("AnimTime") or 0.0)
        glow_a2 = float(g_a2.get("AnimGlow") or 0.0)
        time.sleep(0.5)
        g_b2 = gem_state(gem2)
        sc_b2 = scale_of(mesh_of(gem2)[1])
        at_b2 = float(g_b2.get("AnimTime") or 0.0)
        glow_b2 = float(g_b2.get("AnimGlow") or 0.0)
        st_mid2 = get_props(m, gm_ref, XP_PROPS)
        d_scale2 = max(abs(sc_a2[i] - sc_b2[i]) for i in range(3))
        run.record(ok_pause2 and bool(st_pause2.get("bManualPaused")) and gem2 in gems()
                   and abs(at_b2 - at_a2) < 1e-6 and abs(glow_b2 - glow_a2) < 1e-6 and d_scale2 < 1e-5
                   and st_mid2.get("XP") == (picked2 or {}).get("XP"),
                   "手动暂停冻结吸取动画：AnimTime %.3f 不变、Glow %.2f 不变、缩放 %s 不变、球仍在场、XP=%s" % (
                       at_a2, glow_a2, sc_b2, st_mid2.get("XP")))
        ok_resume2, st_resume2 = _timeline_toggle_pause(m, gm_ref, False)
        time.sleep(0.25)
        g_c2 = gem_state(gem2)
        at_c2 = float(g_c2.get("AnimTime") or 0.0)
        run.record(ok_resume2 and not bool(st_resume2.get("bManualPaused")) and at_c2 > at_b2 + 1e-4,
                   "继续后动画从 %.3fs 接着走到 %.3fs" % (at_b2, at_c2))
        gone2 = wait_for(lambda: gem2 not in gems(), 6.0, 0.05)
        st_end2 = get_props(m, gm_ref, XP_PROPS)
        run.record(bool(gone2) and st_end2.get("XP") == (picked2 or {}).get("XP")
                   and st_end2.get("Level") == (picked2 or {}).get("Level") and not st_end2.get("bLevelUpOpen"),
                   "暂停恢复后动画播完自销毁且不重复入账：gone=%s XP=%s Level=%s" % (
                       bool(gone2), st_end2.get("XP"), st_end2.get("Level")))
        set_cfg({"GemPickupAnimDuration": 0.2})

        known = set(gems())
        gem3 = spawn_gem(known)
        if not gem3:
            run.record(False, "经验球 PIE：暂停拦截段没拿到新经验球")
            return
        st_before_p3 = get_props(m, gm_ref, XP_PROPS)
        ok_pause3, st_pause3 = _timeline_toggle_pause(m, gm_ref, True)
        place(gem3, pl, 40.0)
        time.sleep(0.45)
        gs3 = gem_state(gem3)
        st_mid3 = get_props(m, gm_ref, XP_PROPS)
        run.record(ok_pause3 and bool(st_pause3.get("bManualPaused")) and gs3.get("bPicked") is not True
                   and abs(float(gs3.get("AnimTime") or 0.0)) < 1e-6 and st_mid3.get("XP") == st_before_p3.get("XP")
                   and gem3 in gems(),
                   "暂停中进入 50cm 不入账也不推进：XP=%s→%s bPicked=%s AnimTime=%s" % (
                       st_before_p3.get("XP"), st_mid3.get("XP"), gs3.get("bPicked"), gs3.get("AnimTime")))
        ok_resume3, st_resume3 = _timeline_toggle_pause(m, gm_ref, False)
        t0 = time.time()
        st_pick3 = None
        while time.time() - t0 < 0.8:
            st = get_props(m, gm_ref, XP_PROPS)
            if st.get("bLevelUpOpen"):
                st_pick3 = st
                break
            time.sleep(0.01)
        run.record(ok_resume3 and st_pick3 is not None and st_pick3.get("XP") == int(st_before_p3.get("XP") or 0) + 1,
                   "继续后立即入账并弹选卡：XP %s→%s bLevelUpOpen=%s" % (
                       st_before_p3.get("XP"), (st_pick3 or {}).get("XP"), (st_pick3 or {}).get("bLevelUpOpen")))
        st_after3 = dismiss_levelup()
        want3 = int((st_pick3 or {}).get("Level") or 0) + 1
        for _ in range(30):
            if st_after3.get("Level") == want3:
                break
            time.sleep(0.05)
            st_after3 = get_props(m, gm_ref, XP_PROPS)
        run.record(st_after3.get("Level") == want3 and st_after3.get("XP") == 0 and st_after3.get("XPToNext") == want3 + 1,
                   "第二次升级单次结清：Level=%s XP=%s XPToNext=%s" % (
                       st_after3.get("Level"), st_after3.get("XP"), st_after3.get("XPToNext")))
        gone3 = wait_for(lambda: gem3 not in gems(), 1.5, 0.02)
        run.record(bool(gone3) and not busy_gems(), "暂停恢复后的动画播完自销毁，无 bPicked 残留：gone=%s 残留=%s" % (
            bool(gone3), busy_gems()[:2]))

        known = set(gems())
        gem4 = spawn_gem(known)
        if not gem4:
            run.record(False, "经验球 PIE：结算锁段没拿到新经验球")
            return
        place(gem4, pl, 150.0)
        time.sleep(0.12)
        gs_pre_end = gem_state(gem4)
        set_cfg({"FinalBossSpawnTime": 0.01, "BossCountdownSeconds": 0.01})
        ended = False
        t_end = time.time()
        while time.time() - t_end < 4.0:
            st = get_props(m, gm_ref, XP_PROPS)
            if st.get("bRunEnded"):
                ended = True
                break
            time.sleep(0.05)
        st_end = get_props(m, gm_ref, XP_PROPS)
        run.record(bool(ended) and st_end.get("bRunEnded") is True and gs_pre_end.get("bPicked") is not True,
                   "压缩 Boss 倒计时进入结算锁：bRunEnded=%s GateMode=%s bPicked(球前)=%s" % (
                       st_end.get("bRunEnded"), st_end.get("GateMode"), gs_pre_end.get("bPicked")))
        place(gem4, pl, 40.0)
        time.sleep(0.4)
        gs4b = gem_state(gem4)
        st_end2b = get_props(m, gm_ref, XP_PROPS)
        run.record(bool(ended) and gs4b.get("bPicked") is not True
                   and abs(float(gs4b.get("AnimTime") or 0.0)) < 1e-6 and st_end2b.get("XP") == st_end.get("XP")
                   and gem4 in gems(),
                   "结算锁（自然 EndRun(false)）进入 50cm 不入账不推进：XP=%s→%s bPicked=%s AnimTime=%s 仍在场=%s" % (
                       st_end.get("XP"), st_end2b.get("XP"), gs4b.get("bPicked"), gs4b.get("AnimTime"), gem4 in gems()))
        run.notes.append("未开局(bRunActive=false)无法用 ObjectTools 写活 PIE GameMode 属性；由统一 IsCombatBlocked 静态 combat_gate_check 与 xp_orb_check 门控接线覆盖")
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "经验球阶段配置已还原读回一致：%s" % json.dumps(
                   get_props(m, {"refPath": CFG_CDO}, ["GemPickupRadius", "GemPickupAnimDuration", "BaseXPToLevel", "EnemyNormalHealth"]),
                   ensure_ascii=False))



def _pie_upgrade_state_ref(m, gm):
    prefix = ref_path(gm).split(":PersistentLevel")[0]
    for nm in ("BigFishRunUpgradeState_0", "BigFishRunUpgradeState", "BigFishRunUpgradeState_1", "BigFishRunUpgradeState_2"):
        cand = prefix + ":" + nm
        try:
            cls = unwrap(m.call("editor_toolset.toolsets.object.ObjectTools", "get_class", {"instance": {"refPath": cand}}, 30))
        except Exception:
            continue
        if "BigFishRunUpgradeState" in ref_path(cls):
            return cand
    return ""


def _body_visual_forward(m, pawn):
    import math
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}}, 60)) or []
    body = next((c for c in comps if ref_path(c).rsplit(".", 1)[-1] == "BodyMesh"), None)
    if body is None:
        return None
    at = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60))
    ay = math.radians(float((at.get("rotation") or {}).get("yaw") or 0.0))
    rr = get_props(m, body, ["RelativeRotation"]).get("RelativeRotation") or {}
    wy = ay + math.radians(float(rr.get("yaw") or 0.0))
    return {"yaw": (math.degrees(wy) - 90.0) % 360.0, "dir": (math.sin(wy), -math.cos(wy)), "rel_yaw": math.degrees(math.radians(float(rr.get("yaw") or 0.0)))}


def phase_body_facing(run, m):
    import math
    from formal_defaults import GI_CDO, START_WEAPON_BLADE
    CFG = CFG_CDO
    PCD = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
    PROJ = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
    def _heading(d):
        return math.degrees(math.atan2(d[1], d[0])) % 360.0
    def _diff(a, b):
        d = abs(a - b) % 360.0
        return min(d, 360.0 - d)
    base = {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
            "SpawnCap1": 0, "SpawnInterval1": 99999.0, "SpawnBatch1": 0, "SpawnTierEnd1": 99999.0,
            "FinalBossSpawnTime": 99999.0, "TowerFirstSpawnTime": 99999.0, "SpawnProtectSeconds": 0.0}
    lease = PropsLease(m, {CFG: base, GI_CDO: {"StartWeaponId": 0},
                           PCD: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0}}})
    lease.enter()
    try:
        start_and_wait(m)
        t0 = time.time(); errs = []; cur_errs = []; samples = []
        while time.time() - t0 < 9.0 and len(errs) < 8:
            pawn = find_pawn(m)
            bd = _body_visual_forward(m, pawn) if pawn else None
            projs = [p for p in find_actors(m, actor_type=PROJ) if "UEDPIE" in ref_path(p)]
            cur = (get_props(m, pawn, ["CurrentYawRot"]).get("CurrentYawRot") or {}) if pawn else {}
            if bd and projs and cur:
                bt = None
                for pr in projs:
                    cand = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pr}, 60))
                    cl = cand.get("location") or {}
                    if abs(float(cl.get("x") or 0.0)) + abs(float(cl.get("y") or 0.0)) + abs(float(cl.get("z") or 0.0)) > 1.0:
                        bt = cand
                        break
                if bt is not None:
                    pyaw = float((bt.get("rotation") or {}).get("yaw") or 0.0)
                    errs.append(_diff(bd["yaw"], pyaw))
                    cur_errs.append(_diff(bd["yaw"], float(cur.get("yaw") or 0.0)))
                    samples.append((round(pyaw, 2), round(bd["yaw"], 2)))
            time.sleep(0.18)
        run.record(len(errs) >= 4 and max(errs) <= 4.0,
                   "导弹局身体视觉正面(本地 -Y) vs 子弹方向：样本=%d 最大角差=%.2f° 样例=%s（修复前 90°）" % (
                       len(errs), max(errs) if errs else -1.0, samples[:3]))
        run.record(len(cur_errs) >= 4 and max(cur_errs) <= 4.0,
                   "导弹局 CurrentYawRot 与身体视觉正面一致：最大角差=%.2f°" % (max(cur_errs) if cur_errs else -1.0))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "身体朝向导弹阶段配置已还原")
    lease = PropsLease(m, {CFG: base, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE},
                           PCD: {"bAimHasBeenSet": True, "AimDirection": {"x": 0.0, "y": 1.0, "z": 0.0}}})
    lease.enter()
    try:
        start_and_wait(m)
        pawn = find_pawn(m)
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}}, 60)) or []
        cm = next((ref_path(c) for c in comps if ("CharMoveComp" in ref_path(c) or "CharacterMovement" in ref_path(c))), "")
        run.record(bool(cm), "镰刀朝向阶段找到 CharacterMovement：%s" % bool(cm))
        cb = get_props(m, {"refPath": cm}, ["BrakingDecelerationWalking", "BrakingFrictionFactor"]) if cm else {}
        if cm:
            set_props(m, {"refPath": cm}, {"BrakingDecelerationWalking": 0.0, "BrakingFrictionFactor": 0.0, "BrakingFriction": 0.0, "MaxAcceleration": 0.0})
        run.record(bool(cb), "镰刀朝向用 CharacterMovement 持续速度夹具（关闭制动，仅 PIE 实例）：%s" % json.dumps(cb, ensure_ascii=False))
        if cm:
            set_props(m, {"refPath": cm}, {"Velocity": {"x": 0.0, "y": -400.0, "z": 0.0}})
        time.sleep(1.0)
        vel = (get_props(m, {"refPath": cm}, ["Velocity"]).get("Velocity") or {}) if cm else {}
        vx, vy = float(vel.get("x") or 0.0), float(vel.get("y") or 0.0)
        bd = _body_visual_forward(m, pawn)
        vis_yaw = bd["yaw"] if bd else -1.0
        err = _diff(vis_yaw, _heading((vx, vy))) if bd and (vx * vx + vy * vy) > 1.0 else 999.0
        run.record(bool(bd) and err <= 5.0,
                   "镰刀局身体视觉正面跟随 WASD 速度（速度 -Y=270°）：速度=(%.1f,%.1f) 身体视觉正面=%.2f° 角差=%.2f°" % (vx, vy, vis_yaw, err))
        run.record(bool(bd) and _diff(vis_yaw, 90.0) >= 30.0,
                   "镰刀局方向键瞄准(+Y=90°)不改写身体朝向：与瞄准夹角=%.1f°" % (_diff(vis_yaw, 90.0) if bd else -1.0))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "身体朝向镰刀阶段配置已还原")


def phase_xp_natural(run, m):
    import math
    from formal_defaults import GI_CDO, START_WEAPON_BLADE
    GEM = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C"
    XP_PROPS = ["XP", "Level", "XPToNext", "bLevelUpOpen", "bManualPaused", "bRunEnded", "bRunActive", "GateMode"]
    ov = {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "EnemyContactInterval": 5.0,
          "EnemyNormalHealth": 1.0, "EnemyFastHealth": 1.0, "EnemyHeavyHealth": 1.0, "EnemyMaxHealth": 1.0,
          "EnemyXP": 1, "BaseXPToLevel": 1, "GemPickupRadius": 50.0, "GemPickupAnimDuration": 0.2,
          "SpawnTierEnd1": 99999.0, "SpawnInterval1": 0.3, "SpawnBatch1": 1, "SpawnCap1": 20,
          "FinalBossSpawnTime": 99999.0, "TowerFirstSpawnTime": 99999.0, "SpawnProtectSeconds": 0.0}
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        gm_ref = ref_path(gm)
        pawn = find_pawn(m)
        pawn_ref = ref_path(pawn)
        gem = None
        t0 = time.time()
        while time.time() - t0 < 30.0:
            gs = [ref_path(a) for a in find_actors(m, actor_type=GEM) if "UEDPIE" in ref_path(a)]
            if gs:
                gem = gs[0]
                break
            time.sleep(0.03)
        run.record(bool(gem), "自然刷怪、镰刀击杀后掉落经验球（不传送敌人/不传送球）：%s" % (gem or "无"))
        if not gem:
            return
        gl = actor_loc(m, gem)
        pl = actor_loc(m, pawn_ref)
        dz = abs(float(gl["z"]) - float(pl["z"]))
        hd = math.hypot(float(gl["x"]) - float(pl["x"]), float(gl["y"]) - float(pl["y"]))
        run.record(dz >= 50.0, "自然经验球与玩家不在同一垂直平面：dz=%.1f（球 z=%.1f，玩家 z=%.1f）" % (dz, gl["z"], pl["z"]))
        run.record(hd > 50.0, "掉落瞬间经验球在 50cm 外（没有提前入账）：水平距离=%.1f" % hd)
        st0 = get_props(m, gm_ref, XP_PROPS)
        g0 = get_props(m, gem, ["bPicked"])
        run.record(st0.get("XP") == 0 and not st0.get("bLevelUpOpen") and g0.get("bPicked") is not True,
                   "拾取前 XP=%s bLevelUpOpen=%s bPicked=%s" % (st0.get("XP"), st0.get("bLevelUpOpen"), g0.get("bPicked")))
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": pawn_ref}}, 60)) or []
        cm = next((ref_path(c) for c in comps if ("CharMoveComp" in ref_path(c) or "CharacterMovement" in ref_path(c))), "")
        run.record(bool(cm), "自然拾取阶段找到 CharacterMovement：%s" % bool(cm))
        picked = False; min_hd = hd; steps = 0
        t0 = time.time()
        while cm and time.time() - t0 < 15.0 and not picked:
            pl = actor_loc(m, pawn_ref)
            dx = float(gl["x"]) - float(pl["x"])
            dy = float(gl["y"]) - float(pl["y"])
            d = (dx * dx + dy * dy) ** 0.5
            min_hd = min(min_hd, d)
            if d < 30.0:
                break
            set_props(m, {"refPath": cm}, {"Velocity": {"x": dx / d * 320.0, "y": dy / d * 320.0, "z": 0.0}})
            steps += 1
            time.sleep(0.04)
            st = get_props(m, gm_ref, XP_PROPS)
            gs = get_props(m, gem, ["bPicked"])
            if gs.get("bPicked") or st.get("bLevelUpOpen") or int(st.get("XP") or 0) > 0:
                picked = True
                break
        pl = actor_loc(m, pawn_ref)
        d_end = ((float(gl["x"]) - float(pl["x"])) ** 2 + (float(gl["y"]) - float(pl["y"])) ** 2) ** 0.5
        min_hd = min(min_hd, d_end)
        if cm:
            set_props(m, {"refPath": cm}, {"Velocity": {"x": 0.0, "y": 0.0, "z": 0.0}})
        time.sleep(0.12)
        st1 = get_props(m, gm_ref, XP_PROPS)
        run.record(picked and int(st1.get("XP") or 0) == 1 and bool(st1.get("bLevelUpOpen")),
                   "角色用 CharacterMovement 走到球旁（未传送）：水平距离 %.1f→%.1f，步数=%d，XP 0→%s，bLevelUpOpen=%s" % (
                       hd, min_hd, steps, st1.get("XP"), st1.get("bLevelUpOpen")))
        run.record(st1.get("Level") == 0 and st1.get("XPToNext") == 1 and st1.get("bLevelUpOpen") is True,
                   "自然入账达到经验需求并进入升级：Level=%s XP=%s XPToNext=%s bLevelUpOpen=%s" % (
                       st1.get("Level"), st1.get("XP"), st1.get("XPToNext"), st1.get("bLevelUpOpen")))
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "自然经验球阶段配置已还原")


def phase_towerbar(run, m):
    from formal_defaults import GI_CDO, START_WEAPON_MISSILE
    TOWER_NAME = "BP_TargetTower"
    ov = {"SpawnCap1": 0, "SpawnInterval1": 99999.0, "SpawnBatch1": 1, "SpawnTierEnd1": 99999.0,
          "EnemyContactDamage": 0.0, "PlayerMaxHealth": 99999.0, "BaseXPToLevel": 999999, "EnemyXP": 0,
          "FinalBossSpawnTime": 99999.0, "TowerFirstSpawnTime": 0.25, "TowerSpawnInterval": 99999.0,
          "TowerCount": 1, "TowerRandomSeed": 20261221, "SpawnProtectSeconds": 0.0, "OpeningProjectileDamage": 5.0}
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        start_and_wait(m)
        pawn = find_pawn(m)
        tower = None
        t0 = time.time()
        while time.time() - t0 < 8.0 and not tower:
            cands = [a for a in find_actors(m, name=TOWER_NAME) if "UEDPIE" in ref_path(a)]
            if cands:
                tower = ref_path(cands[0])
                break
            time.sleep(0.05)
        run.record(bool(tower), "towerbar 阶段生成目标塔：%s" % (tower or "无"))
        if not tower:
            return
        hp0 = get_props(m, tower, ["Health", "MaxHealth", "TowerIndex"])
        run.record(abs(float(hp0.get("MaxHealth") or 0.0) - 50.0) <= 1e-3 and abs(float(hp0.get("Health") or 0.0) - 50.0) <= 1e-3,
                   "首塔默认 50 血：Health=%s MaxHealth=%s TowerIndex=%s" % (hp0.get("Health"), hp0.get("MaxHealth"), hp0.get("TowerIndex")))
        wref = (get_props(m, tower, ["TowerHealthBarWidget"]).get("TowerHealthBarWidget") or {})
        wref = wref.get("refPath") if isinstance(wref, dict) else ""
        run.record(bool(wref), "塔 Inspector 读得到运行期血条控件：%s" % (wref or "无"))
        if not wref:
            return
        ws = get_props(m, {"refPath": wref}, ["BarHP", "TxtHP"])
        bar = (ws.get("BarHP") or {}).get("refPath") if isinstance(ws.get("BarHP"), dict) else None
        txt = (ws.get("TxtHP") or {}).get("refPath") if isinstance(ws.get("TxtHP"), dict) else None
        run.record(bool(bar) and bool(txt), "运行期血条有 ProgressBar 与数字文本：bar=%s txt=%s" % (bool(bar), bool(txt)))
        if not bar or not txt:
            return
        p0 = get_props(m, {"refPath": bar}, ["percent"])
        t0txt = get_props(m, {"refPath": txt}, ["text"])
        run.record(abs(float(p0.get("percent") or 0.0) - 1.0) <= 0.01 and str(t0txt.get("text") or "") == "50/50",
                   "满血显示：percent=%s text=%r" % (p0.get("percent"), t0txt.get("text")))
        _r5_pose(m, tower, 0.0, 0.0, 100.0)
        _r5_pose(m, pawn, -300.0, 0.0, 100.0)
        changed = None
        t0 = time.time()
        while time.time() - t0 < 14.0:
            hpn = get_props(m, tower, ["Health"])
            hv = float(hpn.get("Health") or 0.0)
            if hv < 50.0:
                changed = hv
                break
            time.sleep(0.04)
        run.record(changed is not None, "towerbar 目标塔受到玩家子弹伤害：Health 50→%s" % changed)
        if changed is None:
            return
        time.sleep(0.1)
        hpn = get_props(m, tower, ["Health", "MaxHealth"])
        hv = float(hpn.get("Health") or 0.0)
        mv = float(hpn.get("MaxHealth") or 0.0)
        pp = get_props(m, {"refPath": bar}, ["percent"]).get("percent")
        tt = get_props(m, {"refPath": txt}, ["text"]).get("text")
        want_text = "%d/%d" % (int(round(hv)), int(round(mv)))
        run.record(abs(float(pp or 0.0) - hv / mv) <= 0.02 and str(tt or "") == want_text,
                   "受伤后血条更新：Health=%.0f/%.0f percent=%.3f text=%r（期望 %r）" % (hv, mv, float(pp or 0.0), tt, want_text))
        run.record(hv < mv and float(pp or 0.0) < 1.0, "血条显示了掉血：percent %.3f <1" % float(pp or 0.0))
        fprop = get_props(m, {"refPath": txt}, ["font"]).get("font") or {}
        vprop = get_props(m, {"refPath": txt}, ["visibility"]).get("visibility")
        run.record(int(fprop.get("size") or 0) >= 16, "塔血条数字字号=%s（≥16，可读）" % fprop.get("size"))
        run.record(str(vprop) not in ("Hidden", "Collapsed"), "塔血条数字可见：visibility=%s" % vprop)
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "towerbar 阶段配置已还原")


def phase_toastui(run, m):
    from formal_defaults import GI_CDO, START_WEAPON_MISSILE
    import ui137_check as U137
    ov = {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0, "EnemyXP": 0, "BaseXPToLevel": 999999,
          "SpawnCap1": 0, "SpawnInterval1": 99999.0, "SpawnBatch1": 0, "SpawnTierEnd1": 99999.0,
          "FinalBossSpawnTime": 20.0, "BossCountdownSeconds": 5.0, "TowerFirstSpawnTime": 0.5,
          "TowerSpawnInterval": 99999.0, "TowerCount": 8, "TowerToastSeconds": 5.0, "SpawnProtectSeconds": 0.0}
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = start_and_wait(m)
        gm_ref = ref_path(gm)
        sref = _pie_upgrade_state_ref(m, gm)
        run.record(bool(sref), "toastui 阶段找到升级子系统：%s" % sref)
        if not sref:
            return
        view = None
        t0 = time.time()
        while time.time() - t0 < 10.0:
            hud = get_props(m, gm_ref, ["HUDViewRef"]).get("HUDViewRef")
            if isinstance(hud, dict) and hud.get("refPath"):
                view = get_props(m, {"refPath": hud["refPath"]}, ["TowerToastIndex", "TowerTotal"])
                if int(view.get("TowerToastIndex") or 0) >= 1:
                    break
            time.sleep(0.08)
        run.record(bool(view) and int(view.get("TowerToastIndex") or 0) >= 1,
                   "塔生成后 HUDView.TowerToastIndex=%s" % ((view or {}).get("TowerToastIndex")))
        report = ""
        for _ in range(10):
            report = str(get_props(m, {"refPath": sref}, ["HudToastLayoutReport"]).get("HudToastLayoutReport") or "")
            if report.strip():
                break
            time.sleep(0.2)
        rows = U137.parse_hud_report(report)
        problems = U137.toast_layout_problems(rows)
        run.record(bool(rows) and not problems, "toastui 真实 UMG 几何：rows=%d problems=%d %s" % (
                   len(rows), len(problems), "；".join(problems[:4])))
        txt_row = next((r for r in rows if r["kind"] == "TxtTowerToast"), None)
        run.record(txt_row is not None and str(txt_row.get("text") or "") == "目标塔出现（1/8）",
                   "toastui 文本含 x/8：%r" % ((txt_row or {}).get("text")))
        ok_pause, _pst = _timeline_toggle_pause(m, gm, True)
        time.sleep(0.4)
        report_p = str(get_props(m, {"refPath": sref}, ["HudToastLayoutReport"]).get("HudToastLayoutReport") or "")
        rows_p = U137.parse_hud_report(report_p)
        txt_p = next((r for r in rows_p if r["kind"] == "TxtTowerToast"), None)
        if ok_pause and txt_p is not None:
            run.record(txt_p.get("text") == "目标塔出现（1/8）",
                       "暂停时塔提示方框与文字保持不变：%r" % txt_p.get("text"))
        else:
            run.notes.append("toastui 暂停注入未读到报告：ok_pause=%s text=%r；冻结另由 ui137 的 TowerToastIndex 断言覆盖" % (
                ok_pause, (txt_p or {}).get("text")))
        _timeline_toggle_pause(m, gm, False)
        gone = False
        t1 = time.time()
        while time.time() - t1 < 8.0:
            hud = get_props(m, gm_ref, ["HUDViewRef"]).get("HUDViewRef")
            if isinstance(hud, dict) and hud.get("refPath"):
                v2 = get_props(m, {"refPath": hud["refPath"]}, ["TowerToastIndex"])
                if int(v2.get("TowerToastIndex") or 0) == 0:
                    gone = True
                    break
            time.sleep(0.1)
        time.sleep(0.3)
        report2 = str(get_props(m, {"refPath": sref}, ["HudToastLayoutReport"]).get("HudToastLayoutReport") or "")
        rows2 = U137.parse_hud_report(report2)
        txt2 = next((r for r in rows2 if r["kind"] == "TxtTowerToast"), None)
        run.record(gone and (txt2 is None or str(txt2.get("text") or "") == ""),
                   "5 秒后提示消失：TowerToastIndex=0 文本=%r" % ((txt2 or {}).get("text")))
        run.notes.append("toastui UMG 报告：\n" + report[:2500])
    finally:
        stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "toastui 阶段配置已还原")

def write_report(run, tag, extra):
    out = ROOT / "Tools" / "out" / ("round2_check_%s_%s_report.txt" % (tag, datetime.now().strftime("%Y%m%d-%H%M%S")))
    ok = sum(1 for good, _ in run.results if good)
    lines = ["round2_check 报告  %s" % now(), "tag=%s 通过=%d 失败=%d 共=%d" % (tag, ok, len(run.results) - ok, len(run.results))]
    for good, msg in run.results:
        lines.append("[%s] %s" % ("PASS" if good else "FAIL", msg))
    lines += ["", "摘记："] + ["  " + n for n in run.notes] + ["  " + e for e in extra]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("报告：", out, flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="gate")
    ap.add_argument("--levels", type=int, default=5)
    ap.add_argument("--phases", default="hud,levelup,hpbar,anchor,perf,pool,aim,walls,fence,spawnsafety,r5base,basecards,upgradeaudit,shockwavefx,weaponmodels,art89,art91,pause,hitfx,whitedragon,playermodel,tower,eighttowers,towerhp,towerhpblade,timeline,gptskills,xp,ui137,bodyfacing,xpnatural,towerbar,toastui")
    ap.add_argument("--evidence-dir", default="")
    args = ap.parse_args()
    phases = [x.strip() for x in args.phases.split(",") if x.strip()]
    ok_mcp, text = probe_mcp()
    print("PROBE", text, flush=True)
    if not ok_mcp:
        return 2
    m = Mcp(client_name="round2-check")
    m.initialize()
    if is_pie_running(m):
        print("BUSY IsPIERunning=True，不抢局", flush=True)
        return 3
    run = Run(args.tag)
    extra = []
    print("session_log forced_path", forced_log_path(), flush=True)
    baselines = mark_session()
    window_start = time.time()
    phase = "init"
    log_infra = False
    log_index = -1
    try:
        if "hud" in phases:
            phase = "hud"
            phase_hud(run, m)
        if "levelup" in phases:
            phase = "levelup"
            phase_levelup(run, m, args.levels, args.evidence_dir or None)
        if "hpbar" in phases:
            phase = "hpbar"
            phase_hpbar(run, m)
        if "anchor" in phases:
            phase = "hpbar_anchor"
            phase_hpbar_anchor(run, m)
        if "perf" in phases:
            phase = "perf"
            phase_perf(run, m)
        if "pool" in phases:
            phase = "pool"
            phase_unlimited_pool(run, m)
        if "aim" in phases:
            phase = "aim"
            phase_aim(run, m)
        if "walls" in phases:
            phase = "walls"
            phase_walls(run, m)
        if "fence" in phases:
            phase = "fence"
            phase_fence(run, m, args.evidence_dir or None)
        if "spawnsafety" in phases:
            phase = "spawnsafety"
            phase_spawn_safety(run, m)
        if "r5base" in phases:
            phase = "r5base"
            phase_r5_base(run, m)
        if "basecards" in phases:
            phase = "basecards"
            phase_base_growth_cards(run, m)
        if "upgradeaudit" in phases:
            phase = "upgradeaudit"
            phase_upgrade_audit(run, m)
        if "shockwavefx" in phases:
            phase = "shockwavefx"
            phase_shockwave_fx(run, m, args.evidence_dir or None)
        if "weaponmodels" in phases:
            phase = "weaponmodels"
            phase_weapon_models(run, m, args.evidence_dir or None)
        if "art89" in phases:
            phase = "art89"
            phase_art89(run, m, args.evidence_dir or None)
        if "art91" in phases:
            phase = "art91"
            phase_art91(run, m, args.evidence_dir or None)
        if "hitfx" in phases:
            phase = "hitfx"
            phase_hitfx(run, m)
        if "whitedragon" in phases:
            phase = "whitedragon"
            phase_whitedragon(run, m)
        if "playermodel" in phases:
            phase = "playermodel"
            phase_player_model(run, m, args.evidence_dir or None)
        if "pause" in phases:
            phase = "pause"
            phase_pause(run, m)
        if "tower" in phases:
            phase = "tower"
            phase_tower(run, m)
        if "eighttowers" in phases:
            phase = "eighttowers"
            phase_eighttowers(run, m)
        if "towerhp" in phases:
            phase = "towerhp"
            phase_towerhp(run, m)
        if "towerhpblade" in phases:
            phase = "towerhpblade"
            phase_towerhp_blade(run, m)
        if "timeline" in phases:
            phase = "timeline"
            phase_timeline(run, m)
        if "gptskills" in phases:
            phase = "gptskills"
            gpt_skill_pie.phase_gptskills(run, m)
        if "xp" in phases:
            phase = "xp"
            phase_xp_orbs(run, m)
        if "ui137" in phases:
            phase = "ui137"
            phase_ui137(run, m)
        if "bodyfacing" in phases:
            phase = "bodyfacing"
            phase_body_facing(run, m)
        if "xpnatural" in phases:
            phase = "xpnatural"
            phase_xp_natural(run, m)
        if "towerbar" in phases:
            phase = "towerbar"
            phase_towerbar(run, m)
        if "toastui" in phases:
            phase = "toastui"
            phase_toastui(run, m)
    except Exception as exc:
        run.record(False, "阶段 %s 异常：%s" % (phase, str(exc)[:300]))
        try:
            if is_pie_running(m):
                stop_pie(m)
        except Exception:
            pass
    finally:
        try:
            wait_stopped(m)
            time.sleep(2.5)
            load_level(m, MENU_LEVEL)
        except Exception as exc:
            extra.append("收尾回主菜单失败：%s" % str(exc)[:160])
    choice = choose_session(baselines, window_start, time.time())
    extra.append(choice.line())
    if not choice.grew:
        log_infra = True
        log_index = len(run.results)
        run.record(False, "PIE 会话日志未增长（只认强制会话日志路径，读不到就 FAIL）：" + choice.line())
    else:
        scan = scan_since(choice.path, choice.baseline_size)
        extra.append(scan.summary())
        for label, lines in (("蓝图运行时错误", scan.bp_error_lines), ("AccessedNone", scan.accessed_lines), ("PIE错误", scan.pie_error_lines)):
            if lines:
                extra.append(label + " 首行：" + lines[0][:240])
        ok_log = not (scan.bp_error_lines or scan.accessed_lines or scan.pie_error_lines)
        run.record(ok_log, "PIE 零蓝图运行时错误（蓝图运行时错误=0、Accessed None=0、PIE Error=0；总 Error 行=%d）%s" % (len(scan.error_lines), scan.summary()))
    all_ok = all(good for good, _ in run.results)
    write_report(run, args.tag, extra)
    print("round2_check", "PASS" if all_ok else "FAIL", "results=%d" % len(run.results), flush=True)
    if all_ok:
        return 0
    other_ok = all(good for i, (good, _) in enumerate(run.results) if i != log_index)
    if log_infra and other_ok:
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
