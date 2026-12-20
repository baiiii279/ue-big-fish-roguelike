# -*- coding: utf-8 -*-
from __future__ import annotations

import math
import sys
from pathlib import Path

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
