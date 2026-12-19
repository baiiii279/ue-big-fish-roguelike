# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import math
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_ue
from formal_defaults import (
    CFG_CDO,
    GI_CDO,
    PROJECTILE_CLASS,
    START_WEAPON_BLADE,
    START_WEAPON_MISSILE,
)
from mcp_ue import TS_ACTOR, TS_BP, get_props, ref_path, unwrap

PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
PLAYER_CDO = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
WEAPON_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
WEAPON_HDR = ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishWeaponLibrary.h"

MOVE_KEYS = {"W", "S", "A", "D"}
AIM_KEYS = {"Up", "Down", "Left", "Right"}
KEY_CODES = {
    "W": (0x57, 0x11, False),
    "A": (0x41, 0x1E, False),
    "S": (0x53, 0x1F, False),
    "D": (0x44, 0x20, False),
    "Up": (0x26, 0x48, True),
    "Down": (0x28, 0x50, True),
    "Left": (0x25, 0x4B, True),
    "Right": (0x27, 0x4D, True),
}


def _graph_infos(mcp, graph_path):
    nodes = unwrap(
        mcp.call(
            TS_BP,
            "find_nodes",
            {"graph": {"refPath": graph_path}, "title": "", "entry_points_only": False},
            300,
        )
    ) or []
    refs = [str(n.get("refPath", "")) for n in nodes if isinstance(n, dict) and n.get("refPath")]
    if not refs:
        return []
    infos = unwrap(mcp.call(TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900)) or []
    return [i for i in infos if isinstance(i, dict)]


def _tail(tid):
    return str(tid or "").split("|")[-1]


def _node_ref(info):
    return str((info or {}).get("node", {}).get("refPath", ""))


def _pin(info, direction, name):
    for pin in info.get(direction) or []:
        if pin.get("name") == name:
            return pin
    return {}


def _pin_value(info, name):
    pin = _pin(info, "input_pins", name)
    return str(pin.get("value") if pin.get("value") is not None else pin.get("default_value") or "")


def _sources(info, include_exec=False):
    out = []
    for pin in info.get("input_pins") or []:
        if str(pin.get("type_id") or "") == "Exec" and not include_exec:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                out.append(src)
    return out


def _upstream_nodes(by, ref, include_exec=False):
    seen = set()
    stack = [ref]
    while stack:
        cur = stack.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        for src in _sources(by.get(cur) or {}, include_exec):
            if src not in seen:
                stack.append(src)
    return seen


def _input_keys(by, refs):
    keys = set()
    for ref in refs:
        info = by.get(ref) or {}
        if _tail(info.get("type_id")) == "IsInputKeyDown":
            keys.add(_pin_value(info, "Key"))
    return keys


def _downstream_nodes(by, ref):
    seen = set()
    stack = []
    for pin in (by.get(ref) or {}).get("output_pins") or []:
        for conn in pin.get("connected_pins") or []:
            dst = str((conn.get("node") or {}).get("refPath", ""))
            if dst:
                stack.append(dst)
    while stack:
        cur = stack.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        for pin in (by.get(cur) or {}).get("output_pins") or []:
            for conn in pin.get("connected_pins") or []:
                dst = str((conn.get("node") or {}).get("refPath", ""))
                if dst and dst not in seen:
                    stack.append(dst)
    return seen


def _data_keys(by, info):
    return _input_keys(by, _upstream_nodes(by, _node_ref(info)))


def _function_body(text, needle):
    pos = text.find(needle)
    if pos < 0:
        return ""
    brace = text.find("{", pos)
    if brace < 0:
        return ""
    depth = 0
    for idx in range(brace, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[pos:idx + 1]
    return ""


def _exec_branch_keys(by, ref):
    keys = set()
    seen = set()
    queue = [ref]
    while queue:
        cur = queue.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        info = by.get(cur) or {}
        if _tail(info.get("type_id")) == "Branch":
            keys.update(_data_keys(by, info))
        for src in _sources(info, include_exec=True):
            if src not in seen:
                queue.append(src)
    return keys


def static_check(mcp):
    problems = []
    infos = _graph_infos(mcp, PLAYER_BP + ":EventGraph")
    by = {_node_ref(i): i for i in infos}
    if not infos:
        return ["BP_PlayerCharacter:EventGraph 读不到节点"]

    moves = [i for i in infos if _tail(i.get("type_id")) == "AddMovementInput"]
    move_keys = set()
    for info in moves:
        keys = _data_keys(by, info)
        move_keys.update(keys)
        if not keys:
            problems.append("AddMovementInput 的移动输入没有连到任何方向键")
        if keys - MOVE_KEYS:
            problems.append("AddMovementInput 的移动输入混入非 WASD 键：%s" % sorted(keys - MOVE_KEYS))
    if moves and move_keys != MOVE_KEYS:
        problems.append("WASD 移动输入集合 %s，应为 %s" % (sorted(move_keys), sorted(MOVE_KEYS)))

    aim_sets = [i for i in infos if _tail(i.get("type_id")) == "SetAimDirection"]
    aim_keys = set()
    for info in aim_sets:
        keys = _data_keys(by, info)
        aim_keys.update(keys)
        if not keys:
            problems.append("SetAimDirection 的瞄准向量没有连到任何方向键")
        if keys - AIM_KEYS:
            problems.append("SetAimDirection 的瞄准向量混入非箭头键：%s" % sorted(keys - AIM_KEYS))
    if len(aim_sets) != 1:
        problems.append("SetAimDirection 节点数为 %d，应为 1" % len(aim_sets))
    elif aim_keys != AIM_KEYS:
        problems.append("方向键瞄准输入集合 %s，应为 %s" % (sorted(aim_keys), sorted(AIM_KEYS)))

    aim_flag_sets = [i for i in infos if _tail(i.get("type_id")) == "SetbAimHasBeenSet"]
    if len(aim_flag_sets) != 1:
        problems.append("SetbAimHasBeenSet 节点数为 %d，应为 1" % len(aim_flag_sets))
    else:
        flag = aim_flag_sets[0]
        if _pin_value(flag, "bAimHasBeenSet").strip().lower() != "true":
            problems.append("SetbAimHasBeenSet 的值不是 true")
        branch_keys = _exec_branch_keys(by, _node_ref(flag))
        if branch_keys != AIM_KEYS:
            problems.append("bAimHasBeenSet 的置位条件经过的按键 %s，应只来自箭头键 %s" % (
                sorted(branch_keys), sorted(AIM_KEYS)))

    hdr = WEAPON_HDR.read_text(encoding="utf-8-sig")
    cpp = WEAPON_CPP.read_text(encoding="utf-8-sig")
    if "GetWeaponFacingDirection(UObject* WorldContextObject, APawn* Owner, FVector AimDirection, bool bAimHasBeenSet)" not in hdr:
        problems.append("BigFishWeaponLibrary.h 的 GetWeaponFacingDirection 签名不符")
    body = _function_body(cpp, "FVector UBigFishWeaponLibrary::GetWeaponFacingDirection")
    if not body:
        problems.append("BigFishWeaponLibrary.cpp 找不到 GetWeaponFacingDirection")
    else:
        aim_pos = body.find("if (bAimHasBeenSet)")
        blade_pos = body.find("== 1")
        if "ReadWeaponChoice(" not in body or blade_pos < 0:
            problems.append("朝向函数没有按武器选择分叉")
        blade_body = body[blade_pos:aim_pos] if blade_pos >= 0 and aim_pos > blade_pos else ""
        if "Owner->GetVelocity()" not in blade_body or "return Velocity / Speed;" not in blade_body:
            problems.append("镰刀分支没有按水平速度朝向")
        if "return Forward;" not in blade_body:
            problems.append("镰刀分支停步没有保留当前朝向")
        if aim_pos < 0:
            problems.append("导弹分支缺少 if (bAimHasBeenSet)")
        else:
            missile_body = body[aim_pos:]
            if "return Aim / AimLength;" not in missile_body:
                problems.append("导弹分支 bAimHasBeenSet 时没有使用 AimDirection")
            if "return Forward;" not in missile_body:
                problems.append("导弹分支未设置瞄准时没有回退当前朝向")
            if "GetVelocity()" in missile_body:
                problems.append("导弹分支未设置瞄准时仍回退速度，WASD 会改写子弹朝向")

    fire_infos = _graph_infos(mcp, PLAYER_BP + ":FireOpeningShot")
    fire_by = {_node_ref(i): i for i in fire_infos}
    facing_nodes = [i for i in fire_infos if _tail(i.get("type_id")) == "GetWeaponFacingDirection"]
    if len(facing_nodes) != 1:
        problems.append("FireOpeningShot 基准方向没有统一走 GetWeaponFacingDirection（节点数 %d）" % len(facing_nodes))
    else:
        info = facing_nodes[0]
        a = _pin(info, "input_pins", "AimDirection")
        b = _pin(info, "input_pins", "bAimHasBeenSet")
        a_src = [(c.get("node") or {}).get("refPath", "") for c in a.get("connected_pins") or []]
        b_src = [(c.get("node") or {}).get("refPath", "") for c in b.get("connected_pins") or []]
        if not a_src or _tail((fire_by.get(a_src[0]) or {}).get("type_id")) != "GetAimDirection":
            problems.append("FireOpeningShot 基准方向的 AimDirection 不是读玩家瞄准备份")
        if not b_src or _tail((fire_by.get(b_src[0]) or {}).get("type_id")) != "GetbAimHasBeenSet":
            problems.append("FireOpeningShot 基准方向的 bAimHasBeenSet 不是读玩家瞄准备份")
        outs = []
        for pin in info.get("output_pins") or []:
            for conn in pin.get("connected_pins") or []:
                outs.append(str((conn.get("node") or {}).get("refPath", "")))
        reachable = _downstream_nodes(fire_by, _node_ref(info))
        if not any(_tail((fire_by.get(r) or {}).get("type_id")) == "MakeRotFromX" for r in reachable):
            problems.append("FireOpeningShot 基准方向没有接到发射旋转")
        if len(outs) < 2:
            problems.append("FireOpeningShot 基准方向没有同时接到发射位置偏移")
    if any("GetVelocity" in str(i.get("type_id") or "") for i in fire_infos):
        problems.append("FireOpeningShot 仍直接读速度作为子弹方向")
    if any(_tail(i.get("type_id")) == "SelectVector" for i in fire_infos):
        problems.append("FireOpeningShot 仍有选择速度/朝向的旧 SelectVector 后备")

    print(
        "INPUT_FACING_STATIC move=%s aim=%s facing_moves=%s fallback=%s problems=%d"
        % (sorted(move_keys), "".join(sorted(aim_keys)), "GetVelocity" in body[body.find("if (bAimHasBeenSet)"):] if body else "?",
           "Forward" in body[body.find("if (bAimHasBeenSet)"):] if body else "?", len(problems)),
        flush=True,
    )
    return problems


def _editor_pid():
    port = urlsplit(mcp_ue.MCP_URL).port or 8000
    out = subprocess.check_output(["netstat", "-ano", "-p", "tcp"], text=True, errors="replace")
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "TCP" and parts[1].endswith(":" + str(port)) and parts[3] == "LISTENING":
            try:
                return int(parts[4])
            except ValueError:
                pass
    return 0


def _preview_window(pid, timeout=8.0):
    if os.name != "nt":
        return 0, ""
    user32 = ctypes.windll.user32
    found = []
    cb_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if int(owner.value) == int(pid):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if "Preview" in buf.value or "预览" in buf.value:
                    found.append((int(hwnd), buf.value))
        return True

    deadline = time.time() + timeout
    while time.time() < deadline:
        found.clear()
        user32.EnumWindows(cb_type(callback), 0)
        if found:
            return found[0]
        time.sleep(0.15)
    return 0, ""


def _post_key(hwnd, key, down):
    if not hwnd:
        return False
    vk, scan, extended = KEY_CODES[key]
    lparam = 1 | (scan << 16)
    if extended:
        lparam |= 1 << 24
    if not down:
        lparam |= 0xC0000000
    return bool(ctypes.windll.user32.PostMessageW(int(hwnd), 0x0100 if down else 0x0101, vk, lparam))


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _yaw(value):
    return (float(value) + 180.0) % 360.0 - 180.0


def _yaw_error(a, b):
    return abs(_yaw(float(a) - float(b)))


def _vec_error(a, b):
    a = a or {}
    b = b or {}
    return max(abs(_num(a.get(k)) - _num(b.get(k))) for k in ("x", "y", "z"))


def _actor_transform(mcp, ref):
    got = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": {"refPath": ref_path(ref)}}, 60))
    return got if isinstance(got, dict) else {}


def _loc(mcp, ref):
    return _actor_transform(mcp, ref).get("location") or {}


def _actor_yaw(mcp, ref):
    rot = _actor_transform(mcp, ref).get("rotation") or {}
    return _num(rot.get("yaw"), None)


def _movement_component(mcp, pawn):
    comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": ref_path(pawn)}}, 120)) or []
    for comp in comps:
        rp = comp.get("refPath") if isinstance(comp, dict) else str(comp)
        if rp and ("CharMoveComp" in rp or "CharacterMovement" in rp):
            return rp
    return ""


def _sample(mcp, pawn, comp):
    state = get_props(mcp, pawn, ["AimDirection", "bAimHasBeenSet", "CurrentYawRot"])
    vel = get_props(mcp, comp, ["Velocity"]).get("Velocity") if comp else {}
    loc = _loc(mcp, pawn)
    return {
        "loc": loc,
        "yaw": _num((state.get("CurrentYawRot") or {}).get("yaw"), 0.0),
        "aim": state.get("AimDirection") or {},
        "has_aim": bool(state.get("bAimHasBeenSet")),
        "vel": vel or {},
    }


def _projectiles(mcp):
    return [a for a in mcp_ue.find_actors(mcp, actor_type=PROJECTILE_CLASS) if "UEDPIE" in ref_path(a)]


def _projectile_refs(mcp):
    return {ref_path(a) for a in _projectiles(mcp)}


def _new_projectile_yaws(mcp, before):
    yaws = []
    for actor in _projectiles(mcp):
        if ref_path(actor) in before:
            continue
        transform = _actor_transform(mcp, actor)
        loc = transform.get("location") or {}
        if all(abs(_num(loc.get(k))) <= 1e-6 for k in ("x", "y", "z")):
            continue
        rot = transform.get("rotation") or {}
        y = _num(rot.get("yaw"), None)
        if y is not None:
            yaws.append(y)
    return yaws


def _hold(mcp, hwnd, pawn, comp, key, seconds, ready=None):
    samples = []
    proj_yaws = []
    if not _post_key(hwnd, key, True):
        return samples, proj_yaws, False
    try:
        if ready is not None:
            deadline = time.time() + 2.5
            while time.time() < deadline:
                if ready(_sample(mcp, pawn, comp)):
                    break
                time.sleep(0.12)
        time.sleep(0.45)
        before_proj = _projectile_refs(mcp)
        time.sleep(max(0.1, seconds - 0.45))
        samples.append(_sample(mcp, pawn, comp))
        proj_yaws.extend(_new_projectile_yaws(mcp, before_proj))
        shot_deadline = time.time() + 6.0
        while not proj_yaws and time.time() < shot_deadline:
            time.sleep(0.2)
            proj_yaws.extend(_new_projectile_yaws(mcp, before_proj))
        time.sleep(0.2)
        samples.append(_sample(mcp, pawn, comp))
        proj_yaws.extend(_new_projectile_yaws(mcp, before_proj))
    finally:
        _post_key(hwnd, key, False)
    return samples, sorted(set(round(y, 1) for y in proj_yaws)), True


def _wait_settle(mcp, pawn, comp, seconds=0.8):
    time.sleep(seconds)
    return _sample(mcp, pawn, comp)


def _record_projectile_dirs(run, yaws, want_yaw, label, tolerance=6.0):
    if not yaws:
        run.notes.append(label + "：窗口内未采到新子弹，跳过方向断言")
        return
    run.record(all(_yaw_error(y, want_yaw) <= tolerance for y in yaws),
               label + "：%s" % sorted(set(yaws))[:10])


def _start_scene(mcp, run, weapon, aim_set, aim):
    overrides = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyXP": 0,
        "BaseXPToLevel": 999999,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "EliteSpawnTotal": 0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 9999.0,
        "SpawnCap1": 0,
    }
    lease = mcp_ue.PropsLease(mcp, {
        CFG_CDO: overrides,
        GI_CDO: {"StartWeaponId": weapon},
        PLAYER_CDO: {
            "bAimHasBeenSet": aim_set,
            "AimDirection": aim,
            "CurrentYawRot": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
        },
    })
    return lease


def _wait_pawn(mcp, timeout=12.0):
    import round2_check as r2
    deadline = time.time() + timeout
    while time.time() < deadline:
        pawn = r2.find_pawn(mcp)
        if pawn:
            return pawn
        time.sleep(0.2)
    return None


def _missile_phase(run, m, pid):
    lease = _start_scene(m, run, START_WEAPON_MISSILE, False, {"x": 0.0, "y": 1.0, "z": 0.0})
    lease.enter()
    try:
        import round2_check as r2
        r2.start_and_wait(m)
        pawn = _wait_pawn(m)
        run.record(bool(pawn), "[导弹/未设瞄准] PIE 玩家存在")
        if not pawn:
            return
        comp = _movement_component(m, pawn)
        hwnd, title = _preview_window(pid)
        run.record(bool(hwnd), "[导弹/未设瞄准] 找到本编辑器 PIE 预览窗口：%s" % (title or "无"))
        if not hwnd:
            return
        time.sleep(1.2)
        rest = _sample(m, pawn, comp)
        run.record(_yaw_error(rest["yaw"], 0.0) <= 4.0,
                   "[导弹/未设瞄准] AimDirection=(0,1,0) 但标志未设，角色保持当前朝向 yaw=%.1f（应≈0）" % rest["yaw"])
        run.record(not rest["has_aim"] and _vec_error(rest["aim"], {"x": 0.0, "y": 1.0, "z": 0.0}) <= 1e-3,
                   "[导弹/未设瞄准] 初始 bAimHasBeenSet=False，AimDirection 保持注入值")
        rest_proj = _new_projectile_yaws(m, set())
        _record_projectile_dirs(run, rest_proj, 0.0, "[导弹/未设瞄准] 静止子弹沿当前朝向 +X", 5.0)

        samples, proj_yaws, posted = _hold(
            m, hwnd, pawn, comp, "S", 1.3, lambda s: _num(s["vel"].get("x")) < -50.0)
        run.record(posted and len(samples) >= 1, "[导弹/未设瞄准] 真实按键 S 按下并采样 %d 帧" % len(samples))
        if samples:
            moved_x = _num(samples[-1]["loc"].get("x")) - _num(rest["loc"].get("x"))
            run.record(moved_x < -120.0,
                       "[导弹/未设瞄准] S 让玩家沿 -X 移动 %.1f（WASD 只产生移动）" % moved_x)
            worst_yaw = max(_yaw_error(s["yaw"], 0.0) for s in samples)
            run.record(worst_yaw <= 4.0,
                       "[导弹/未设瞄准] S 移动时角色仍面朝当前朝向 0，最大偏转 %.1f°" % worst_yaw)
            run.record(all(not s["has_aim"] for s in samples)
                       and all(_vec_error(s["aim"], {"x": 0.0, "y": 1.0, "z": 0.0}) <= 1e-3 for s in samples),
                       "[导弹/未设瞄准] S 不改写 AimDirection 或 bAimHasBeenSet")
            _record_projectile_dirs(run, proj_yaws, 0.0, "[导弹/未设瞄准] S 移动时新子弹仍沿当前朝向 +X")
        after_s = _wait_settle(m, pawn, comp, 0.9)
        run.record(_yaw_error(after_s["yaw"], 0.0) <= 4.0,
                   "[导弹/未设瞄准] 松开 S 停步仍保持当前朝向 yaw=%.1f" % after_s["yaw"])
        run.record(abs(_num(after_s["vel"].get("x"))) + abs(_num(after_s["vel"].get("y"))) < 5.0,
                   "[导弹/未设瞄准] 松开 S 后速度归零：%s" % after_s["vel"])

        before_a = _sample(m, pawn, comp)
        samples, proj_yaws, posted = _hold(
            m, hwnd, pawn, comp, "A", 1.2, lambda s: _num(s["vel"].get("y")) < -50.0)
        run.record(posted and len(samples) >= 1, "[导弹/未设瞄准] 真实按键 A 按下并采样 %d 帧" % len(samples))
        if samples:
            moved_y = _num(samples[-1]["loc"].get("y")) - _num(before_a["loc"].get("y"))
            run.record(moved_y < -100.0,
                       "[导弹/未设瞄准] A 让玩家沿 -Y 移动 %.1f（WASD 只产生移动）" % moved_y)
            run.record(all(not s["has_aim"] for s in samples)
                       and all(_vec_error(s["aim"], {"x": 0.0, "y": 1.0, "z": 0.0}) <= 1e-3 for s in samples),
                       "[导弹/未设瞄准] A 不改写 AimDirection 或 bAimHasBeenSet")
            worst_yaw = max(_yaw_error(s["yaw"], 0.0) for s in samples)
            run.record(worst_yaw <= 4.0,
                       "[导弹/未设瞄准] A 移动时角色仍面朝当前朝向 0，最大偏转 %.1f°" % worst_yaw)
            _record_projectile_dirs(run, proj_yaws, 0.0, "[导弹/未设瞄准] A 移动时新子弹仍沿当前朝向 +X")
        after_a = _wait_settle(m, pawn, comp, 0.8)
        run.record(_yaw_error(after_a["yaw"], 0.0) <= 4.0,
                   "[导弹/未设瞄准] 松开 A 停步仍保持当前朝向 yaw=%.1f" % after_a["yaw"])

        before_arrow = _sample(m, pawn, comp)
        samples, proj_yaws, posted = _hold(
            m, hwnd, pawn, comp, "Left", 1.2,
            lambda s: s["has_aim"] and _vec_error(s["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3)
        run.record(posted and len(samples) >= 1, "[导弹/瞄准] 真实按键 Left 按下并采样 %d 帧" % len(samples))
        if samples:
            max_move = max(max(abs(_num(s["loc"].get("x")) - _num(before_arrow["loc"].get("x"))),
                               abs(_num(s["loc"].get("y")) - _num(before_arrow["loc"].get("y")))) for s in samples)
            run.record(max_move <= 1.0, "[导弹/瞄准] 左方向键不移动玩家，最大位移 %.3f" % max_move)
            last = samples[-1]
            run.record(last["has_aim"] and _vec_error(last["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3,
                       "[导弹/瞄准] Left 写入 AimDirection=(0,-1,0) 且 bAimHasBeenSet=True：%s has=%s" % (last["aim"], last["has_aim"]))
            run.record(_yaw_error(last["yaw"], -90.0) <= 5.0,
                       "[导弹/瞄准] 角色面朝最后瞄准 -Y，yaw=%.1f" % last["yaw"])
            _record_projectile_dirs(run, proj_yaws, -90.0, "[导弹/瞄准] 左方向键瞄准后新子弹沿 -Y")
        after_arrow = _wait_settle(m, pawn, comp, 0.8)
        run.record(after_arrow["has_aim"] and _vec_error(after_arrow["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3,
                   "[导弹/瞄准] 松开 Left 后保留 AimDirection 与 bAimHasBeenSet")
        run.record(_yaw_error(after_arrow["yaw"], -90.0) <= 5.0,
                   "[导弹/瞄准] 松开 Left 后角色保留最后瞄准朝向 yaw=%.1f" % after_arrow["yaw"])

        def arrow_round(key, aim_vec, want_yaw):
            before_key = _sample(m, pawn, comp)
            samples, proj_yaws, posted = _hold(
                m, hwnd, pawn, comp, key, 1.2,
                lambda s: s["has_aim"] and _vec_error(s["aim"], aim_vec) <= 1e-3)
            run.record(posted and len(samples) >= 1,
                       "[导弹/瞄准] 真实按键 %s 按下并采样 %d 帧" % (key, len(samples)))
            if samples:
                max_move = max(max(abs(_num(s["loc"].get("x")) - _num(before_key["loc"].get("x"))),
                                   abs(_num(s["loc"].get("y")) - _num(before_key["loc"].get("y")))) for s in samples)
                run.record(max_move <= 1.0,
                           "[导弹/瞄准] %s 方向键不移动玩家，最大位移 %.3f" % (key, max_move))
                last = samples[-1]
                run.record(last["has_aim"] and _vec_error(last["aim"], aim_vec) <= 1e-3,
                           "[导弹/瞄准] %s 写入 AimDirection=%s 且 bAimHasBeenSet=True：%s has=%s" % (
                               key, aim_vec, last["aim"], last["has_aim"]))
                run.record(_yaw_error(last["yaw"], want_yaw) <= 5.0,
                           "[导弹/瞄准] %s 后角色面朝最后瞄准 yaw≈%s，实测 %.1f" % (key, want_yaw, last["yaw"]))
                _record_projectile_dirs(run, proj_yaws, want_yaw, "[导弹/瞄准] %s 后新子弹沿瞄准方向" % key)
            after_key = _wait_settle(m, pawn, comp, 0.8)
            run.record(after_key["has_aim"] and _vec_error(after_key["aim"], aim_vec) <= 1e-3
                       and _yaw_error(after_key["yaw"], want_yaw) <= 5.0,
                       "[导弹/瞄准] 松开 %s 后保留 AimDirection 与朝向 yaw=%.1f" % (key, after_key["yaw"]))

        arrow_round("Right", {"x": 0.0, "y": 1.0, "z": 0.0}, 90.0)
        arrow_round("Up", {"x": 1.0, "y": 0.0, "z": 0.0}, 0.0)
        arrow_round("Down", {"x": -1.0, "y": 0.0, "z": 0.0}, 180.0)

        before_w = _sample(m, pawn, comp)
        samples, proj_yaws, posted = _hold(
            m, hwnd, pawn, comp, "W", 1.2, lambda s: _num(s["vel"].get("x")) > 50.0)
        run.record(posted and len(samples) >= 1, "[导弹/瞄准] 真实按键 W 按下并采样 %d 帧" % len(samples))
        if samples:
            moved_x = _num(samples[-1]["loc"].get("x")) - _num(before_w["loc"].get("x"))
            run.record(moved_x > 100.0, "[导弹/瞄准] W 让玩家沿 +X 移动 %.1f" % moved_x)
            run.record(all(s["has_aim"] and _vec_error(s["aim"], {"x": -1.0, "y": 0.0, "z": 0.0}) <= 1e-3 for s in samples),
                       "[导弹/瞄准] W 移动不改写 AimDirection 或 bAimHasBeenSet")
            worst_yaw = max(_yaw_error(s["yaw"], 180.0) for s in samples)
            run.record(worst_yaw <= 5.0,
                       "[导弹/瞄准] W 移动时角色面朝最后瞄准 -X，最大偏转 %.1f°" % worst_yaw)
            _record_projectile_dirs(run, proj_yaws, 180.0, "[导弹/瞄准] W 移动时新子弹仍沿最后瞄准 -X")
        after_w = _wait_settle(m, pawn, comp, 0.8)
        run.record(_yaw_error(after_w["yaw"], 180.0) <= 5.0 and after_w["has_aim"],
                   "[导弹/瞄准] 松开 W 后仍保留最后瞄准朝向 yaw=%.1f" % after_w["yaw"])
    finally:
        r2.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "[导弹] CDO 覆盖已还原：%s" % lease.problems)


def _blade_phase(run, m, pid):
    lease = _start_scene(m, run, START_WEAPON_BLADE, True, {"x": 0.0, "y": 1.0, "z": 0.0})
    lease.enter()
    try:
        import round2_check as r2
        r2.start_and_wait(m)
        pawn = _wait_pawn(m)
        run.record(bool(pawn), "[镰刀] PIE 玩家存在")
        if not pawn:
            return
        comp = _movement_component(m, pawn)
        hwnd, title = _preview_window(pid)
        run.record(bool(hwnd), "[镰刀] 找到本编辑器 PIE 预览窗口：%s" % (title or "无"))
        if not hwnd:
            return
        time.sleep(1.2)
        rest = _sample(m, pawn, comp)
        run.record(_yaw_error(rest["yaw"], 0.0) <= 4.0,
                   "[镰刀] 静止且 AimDirection=(0,1,0) 时镰刀角色保持当前朝向 yaw=%.1f（应≈0）" % rest["yaw"])
        run.record(rest["has_aim"], "[镰刀] 方向键瞄准状态独立存在，bAimHasBeenSet=True")
        samples, _proj, posted = _hold(
            m, hwnd, pawn, comp, "S", 1.3, lambda s: _num(s["vel"].get("x")) < -50.0)
        run.record(posted and len(samples) >= 1, "[镰刀] 真实按键 S 按下并采样 %d 帧" % len(samples))
        if samples:
            moved_x = _num(samples[-1]["loc"].get("x")) - _num(rest["loc"].get("x"))
            run.record(moved_x < -120.0, "[镰刀] S 让玩家沿 -X 移动 %.1f" % moved_x)
            yaw = samples[-1]["yaw"]
            run.record(_yaw_error(yaw, 180.0) <= 5.0,
                       "[镰刀] S 移动时角色/镰刀朝向速度 -X（yaw≈180），实测 yaw=%.1f" % yaw)
            run.record(all(s["has_aim"] and _vec_error(s["aim"], {"x": 0.0, "y": 1.0, "z": 0.0}) <= 1e-3 for s in samples),
                       "[镰刀] S 不改写 AimDirection 或 bAimHasBeenSet")
        after_s = _wait_settle(m, pawn, comp, 0.9)
        run.record(_yaw_error(after_s["yaw"], 180.0) <= 4.0,
                   "[镰刀] 松开 S 停步保留最后朝向 yaw=%.1f" % after_s["yaw"])

        before_arrow = _sample(m, pawn, comp)
        samples, _proj, posted = _hold(
            m, hwnd, pawn, comp, "Left", 1.2,
            lambda s: s["has_aim"] and _vec_error(s["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3)
        run.record(posted and len(samples) >= 1, "[镰刀] 真实按键 Left 按下并采样 %d 帧" % len(samples))
        if samples:
            max_move = max(max(abs(_num(s["loc"].get("x")) - _num(before_arrow["loc"].get("x"))),
                               abs(_num(s["loc"].get("y")) - _num(before_arrow["loc"].get("y")))) for s in samples)
            run.record(max_move <= 1.0, "[镰刀] 左方向键不移动玩家，最大位移 %.3f" % max_move)
            last = samples[-1]
            run.record(last["has_aim"] and _vec_error(last["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3,
                       "[镰刀] Left 仍只更新 AimDirection 与 bAimHasBeenSet：%s" % last["aim"])
            worst_yaw = max(_yaw_error(s["yaw"], 180.0) for s in samples)
            run.record(worst_yaw <= 4.0,
                       "[镰刀] 方向键不改写镰刀朝向，Left 全程 yaw≈180，最大偏差 %.1f°" % worst_yaw)
        after_arrow = _wait_settle(m, pawn, comp, 0.7)
        run.record(_yaw_error(after_arrow["yaw"], 180.0) <= 4.0,
                   "[镰刀] 松开 Left 后镰刀朝向仍为 yaw=%.1f" % after_arrow["yaw"])

        before_d = _sample(m, pawn, comp)
        samples, _proj, posted = _hold(
            m, hwnd, pawn, comp, "D", 1.3, lambda s: _num(s["vel"].get("y")) > 50.0)
        run.record(posted and len(samples) >= 1, "[镰刀] 真实按键 D 按下并采样 %d 帧" % len(samples))
        if samples:
            moved_y = _num(samples[-1]["loc"].get("y")) - _num(before_d["loc"].get("y"))
            run.record(moved_y > 100.0, "[镰刀] D 让玩家沿 +Y 移动 %.1f" % moved_y)
            yaw = samples[-1]["yaw"]
            run.record(_yaw_error(yaw, 90.0) <= 5.0,
                       "[镰刀] D 移动时角色/镰刀朝向 +Y（yaw≈90），实测 yaw=%.1f" % yaw)
            run.record(all(s["has_aim"] and _vec_error(s["aim"], {"x": 0.0, "y": -1.0, "z": 0.0}) <= 1e-3 for s in samples),
                       "[镰刀] D 不改写方向键 AimDirection / bAimHasBeenSet")
        after_d = _wait_settle(m, pawn, comp, 0.9)
        run.record(_yaw_error(after_d["yaw"], 90.0) <= 4.0,
                   "[镰刀] 松开 D 停步保留最后朝向 yaw=%.1f" % after_d["yaw"])
        run.record(abs(_num(after_d["vel"].get("x"))) + abs(_num(after_d["vel"].get("y"))) < 5.0,
                   "[镰刀] 松开 D 后速度归零：%s" % after_d["vel"])
    finally:
        r2.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "[镰刀] CDO 覆盖已还原：%s" % lease.problems)


def pie_phase(run, m):
    if os.name != "nt":
        run.record(False, "[输入与朝向] 真实按键注入仅支持 Windows，当前平台未验")
        return
    pid = _editor_pid()
    run.record(bool(pid), "[输入与朝向] 从 MCP 监听端口找到本编辑器 PID=%s" % pid)
    if not pid:
        return
    _missile_phase(run, m, pid)
    _blade_phase(run, m, pid)


def main():
    import mcp_ue as ue
    m = ue.Mcp(client_name="input-facing-check")
    m.initialize()
    if "--pie" in sys.argv:
        import round2_check as r2
        run = r2.Run("input-facing")
        pie_phase(run, m)
        r2.write_report(run, "input-facing", [])
        return 0 if all(ok for ok, _ in run.results) else 1
    probs = static_check(m)
    for text in probs:
        print("FAIL " + text)
    return 0 if not probs else 1


if __name__ == "__main__":
    raise SystemExit(main())
