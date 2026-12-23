# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "Tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "Tools"))

from mcp_ue import (
    TS_ACTOR,
    TS_ASSET,
    TS_BP,
    TS_OBJECT,
    TS_STATICMESH,
    get_props,
    ref_path,
    unwrap,
)

import formal_defaults as F

GEM_BP = "/Game/Game/Pickups/BP_XPGem.BP_XPGem"
GEM_CDO = "/Game/Game/Pickups/BP_XPGem.Default__BP_XPGem_C"
CFG_CDO = F.CFG_CDO
GEM_MATERIAL = "/Game/Game/Pickups/M_XPGem"
RADIUS_FIELD = "GemPickupRadius"
DURATION_FIELD = "GemPickupAnimDuration"
GLOW_PARAM = "Glow"
MAT_TOOLS = "editor_toolset.toolsets.material.MaterialTools"


def _infos(mcp, bp, graph):
    graph_ref = {"refPath": bp + ":" + graph}
    nodes = unwrap(mcp.call(TS_BP, "find_nodes", {"graph": graph_ref, "title": "", "entry_points_only": False}, 300)) or []
    refs = [n.get("refPath") for n in nodes if isinstance(n, dict)]
    if not refs:
        return []
    infos = unwrap(mcp.call(TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900)) or []
    return [i for i in infos if isinstance(i, dict)]


def _tail(tid):
    return str(tid or "").split("|")[-1]


def _pin(info, name, direction):
    key = "output_pins" if direction == "output" else "input_pins"
    for pin in (info or {}).get(key) or []:
        if str(pin.get("name")) == name:
            return pin
    return None


def _pin_ref(pin):
    conns = (pin or {}).get("connected_pins") or []
    if not conns:
        return "", None
    c = conns[0]
    return str((c.get("node") or {}).get("refPath") or ""), c.get("index_id")


def _output_pin(by, node_ref, index_id):
    info = by.get(node_ref)
    if not info:
        return None
    for pin in info.get("output_pins") or []:
        if (pin.get("pin_id") or {}).get("index_id") == index_id:
            return pin
    return None


def _exec_targets(info, pin_name=None):
    out = []
    for pin in (info or {}).get("output_pins") or []:
        if pin.get("type_id") != "Exec":
            continue
        if pin_name is not None and str(pin.get("name")) != pin_name:
            continue
        for c in pin.get("connected_pins") or []:
            ref = str((c.get("node") or {}).get("refPath") or "")
            if ref:
                out.append(ref)
    return out


def _reachable(by, start_refs):
    seen = set()
    stack = [r for r in start_refs if r]
    while stack:
        ref = stack.pop()
        if ref in seen:
            continue
        seen.add(ref)
        stack.extend(_exec_targets(by.get(ref)))
    return seen


def _config_outputs(infos):
    out = {}
    for ref, info in infos.items():
        if _tail(info.get("type_id")) != "GetClassDefaults":
            continue
        for pin in info.get("output_pins") or []:
            name = str(pin.get("name") or "")
            if name in (RADIUS_FIELD, DURATION_FIELD):
                out.setdefault(name, []).append((ref, pin.get("pin_id", {}).get("index_id")))
    return out


def _connected_from_config(by, infos, target_ref, target_pin_name, field):
    pin = _pin(by.get(target_ref), target_pin_name, "input")
    src, idx = _pin_ref(pin)
    src_info = by.get(src)
    if not src_info or _tail(src_info.get("type_id")) != "GetClassDefaults":
        return False, "未接 BP_GameConfig 的 %s（来源节点=%s）" % (field, (src_info or {}).get("type_id") or src or "空")
    out_pin = _output_pin(by, src, idx)
    if out_pin is None or str(out_pin.get("name")) != field:
        return False, "来源引脚应为 %s，实际 %s" % (field, (out_pin or {}).get("name"))
    return True, ""


def _gem_config_outputs(mcp, infos):
    cfg = _config_outputs(infos)
    return cfg


def static_check(mcp):
    problems = []
    radius = F.FORMAL_CFG.get(RADIUS_FIELD)
    duration = F.FORMAL_CFG.get(DURATION_FIELD)
    if radius is None or not F.num_eq(radius, 50.0):
        problems.append("formal_defaults 缺 %s=50（现为 %r）" % (RADIUS_FIELD, radius))
    if duration is None or not (0.05 <= float(duration or 0.0) <= 0.6):
        problems.append("formal_defaults 缺短促的 %s（现为 %r）" % (DURATION_FIELD, duration))
    try:
        got = get_props(mcp, {"refPath": CFG_CDO}, [RADIUS_FIELD, DURATION_FIELD])
    except Exception as exc:
        got = {}
        problems.append("BP_GameConfig.CDO 读取失败：%s" % str(exc)[:120])
    if got:
        if not F.num_eq(got.get(RADIUS_FIELD), 50.0):
            problems.append("BP_GameConfig.%s=%r 应为 50" % (RADIUS_FIELD, got.get(RADIUS_FIELD)))
        if not F.num_eq(got.get(DURATION_FIELD), duration or 0.0):
            problems.append("BP_GameConfig.%s=%r 与正式值 %r 不符" % (DURATION_FIELD, got.get(DURATION_FIELD), duration))

    try:
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": GEM_CDO}}, 60)) or []
    except Exception as exc:
        comps = []
        problems.append("BP_XPGem 组件读取失败：%s" % str(exc)[:120])
    mesh_comps = []
    for comp in comps:
        cname = ref_path(comp).rsplit(":", 1)[-1]
        props = get_props(mcp, comp, ["StaticMesh", "CastShadow", "bVisible"])
        if props.get("StaticMesh"):
            tail_props = get_props(mcp, comp, ["RelativeScale3D", "OverrideMaterials", "RelativeLocation"])
            if not tail_props:
                tail_props = get_props(mcp, comp, ["relativeScale3D", "overrideMaterials", "relativeLocation"])
            merged = dict(props)
            merged.update(tail_props or {})
            mesh_comps.append((cname, comp, merged))
    if len(mesh_comps) != 1:
        problems.append("BP_XPGem 可见网格组件应恰好 1 个（现为 %d）" % len(mesh_comps))
    mesh_name = ""
    mesh_path = ""
    for cname, comp, props in mesh_comps:
        mesh_name = cname
        mesh_path = ref_path(props.get("StaticMesh"))
        if props.get("CastShadow") is not False:
            problems.append("BP_XPGem.%s.CastShadow=%r 应为 false（不投影）" % (cname, props.get("CastShadow")))
        if props.get("bVisible") is False:
            problems.append("BP_XPGem.%s 不可见" % cname)
        scale = props.get("RelativeScale3D") or props.get("relativeScale3D") or {}
        try:
            vals = [float(scale.get(k) or 0.0) for k in ("x", "y", "z")]
        except Exception:
            vals = [0.0, 0.0, 0.0]
        if min(vals) <= 0.0:
            problems.append("BP_XPGem.%s 缩放非正：%s" % (cname, scale))
        rel = props.get("RelativeLocation") or props.get("relativeLocation") or {}
        rel_z = float(rel.get("z") or 0.0)
        half = 50.0 * vals[2]
        if rel_z < half - 1.0:
            problems.append("BP_XPGem.%s 球心 z=%.1f 低于半径 %.1f，自然掉落在地面时埋进地面" % (cname, rel_z, half))
        mats = props.get("OverrideMaterials") or props.get("overrideMaterials") or []
        mat_path = ref_path(mats[0]) if mats else ""
        if not mat_path:
            problems.append("BP_XPGem.%s 没有指定材质" % cname)
        elif mat_path.split(".")[0] != GEM_MATERIAL:
            problems.append("BP_XPGem.%s 材质是 %s，应为 %s" % (cname, mat_path.rsplit("/", 1)[-1], GEM_MATERIAL.rsplit("/", 1)[-1]))
    if mesh_path:
        try:
            tris = unwrap(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": mesh_path}}, 60))
            if int(tris or 0) <= 0:
                problems.append("BP_XPGem 网格 %s 没有三角面" % mesh_path.rsplit("/", 1)[-1])
        except Exception as exc:
            problems.append("BP_XPGem 网格三角面读不到：%s" % str(exc)[:120])

    mat_ref = GEM_MATERIAL + "." + GEM_MATERIAL.rsplit("/", 1)[-1]
    try:
        exists = bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": GEM_MATERIAL}, 60)))
    except Exception:
        exists = False
    if not exists:
        problems.append("缺材质资产 %s" % GEM_MATERIAL)
    else:
        try:
            exprs = unwrap(mcp.call(MAT_TOOLS, "get_expressions", {"material_or_function": {"refPath": mat_ref}}, 60)) or []
            glow_found = False
            scalar = False
            for expr in exprs:
                er = ref_path(expr)
                try:
                    names = unwrap(mcp.call(TS_OBJECT, "list_properties", {"instance": {"refPath": er}}, 60)) or {}
                except Exception:
                    names = {}
                if "parameterName" in names:
                    val = get_props(mcp, {"refPath": er}, ["parameterName"]).get("parameterName")
                    if str(val) == GLOW_PARAM:
                        glow_found = True
                        scalar = True
                if "constant" in names:
                    scalar = scalar or False
            if not scalar:
                problems.append("%s 没有可驱动变亮的标量参数 %s" % (GEM_MATERIAL.rsplit("/", 1)[-1], GLOW_PARAM))
            elif not glow_found:
                problems.append("%s 缺标量参数 %s" % (GEM_MATERIAL.rsplit("/", 1)[-1], GLOW_PARAM))
            emissive = unwrap(mcp.call(MAT_TOOLS, "get_property_input", {"material": {"refPath": mat_ref}, "material_property": "MP_EmissiveColor"}, 60)) or {}
            expr_ref = emissive.get("expression") if isinstance(emissive, dict) else None
            if not expr_ref or str(expr_ref) in ("None", "") or (isinstance(expr_ref, dict) and not expr_ref.get("refPath")):
                problems.append("%s 没有接 EmissiveColor（变得不亮）" % GEM_MATERIAL.rsplit("/", 1)[-1])
        except Exception as exc:
            problems.append("%s 材质图读取失败：%s" % (GEM_MATERIAL.rsplit("/", 1)[-1], str(exc)[:140]))

    try:
        ev = _infos(mcp, GEM_BP, "EventGraph")
        ap = _infos(mcp, GEM_BP, "ApplyPickup")
    except Exception as exc:
        return problems + ["BP_XPGem 图读取失败：%s" % str(exc)[:160]]
    ev_by = {ref_path(i.get("node")): i for i in ev}
    ap_by = {ref_path(i.get("node")): i for i in ap}
    ev_types = [str(i.get("type_id") or "") for i in ev]
    ap_types = [str(i.get("type_id") or "") for i in ap]
    if any("EventActorBeginOverlap" in t for t in ev_types) or any("EventActorBeginOverlap" in t for t in ap_types):
        problems.append("BP_XPGem 仍有碰撞重叠拾取事件（60cm 分支没删）")
    for t in ev_types + ap_types:
        if any(k in t for k in ("AddSphereCollision", "SetSphereRadius", "SetCollisionResponseToAllChannels")):
            problems.append("BP_XPGem 仍在运行时创建/配置碰撞球：%s" % _tail(t))
    for i in ev:
        for pin in i.get("input_pins") or []:
            try:
                v = float(str(pin.get("value") or "").strip())
            except Exception:
                continue
            if abs(v - 150.0) < 1e-6 or abs(v - 60.0) < 1e-6:
                if str(pin.get("name")) in ("B", "InSphereRadius", "Radius"):
                    problems.append("BP_XPGem 仍保留旧阈值字面量 %s=%s" % (pin.get("name"), v))

    if any(_tail(i.get("type_id")) == "GetDistanceTo" for i in ev if isinstance(i, dict)):
        problems.append("BP_XPGem.EventGraph 仍用三维 GetDistanceTo（敌人在 z=0、玩家 z=100 时距离 100>50，永远捡不起来）")
    dist_nodes = [ref for ref, i in ev_by.items() if _tail(i.get("type_id")) == "GetHorizontalDistanceTo"]
    if len(dist_nodes) != 1:
        problems.append("BP_XPGem.EventGraph 距离比较应恰好 1 条 GetHorizontalDistanceTo（现为 %d）" % len(dist_nodes))
    compare_nodes = []
    for ref, info in ev_by.items():
        tid = str(info.get("type_id") or "")
        if "<=" in tid or "<=" in _tail(tid):
            a_ref, _ = _pin_ref(_pin(info, "A", "input"))
            if a_ref in dist_nodes:
                compare_nodes.append((ref, info))
    if len(compare_nodes) != 1:
        problems.append("BP_XPGem.EventGraph 到玩家的距离比较应恰好 1 处（现为 %d）" % len(compare_nodes))
    else:
        cref, cinfo = compare_nodes[0]
        ok, why = _connected_from_config(ev_by, ev, cref, "B", RADIUS_FIELD)
        if not ok:
            problems.append("自动入账阈值不是配置 %s：%s" % (RADIUS_FIELD, why))
    config_outs = _config_outputs(ev_by)
    if RADIUS_FIELD not in config_outs:
        problems.append("BP_XPGem.EventGraph 没有读 BP_GameConfig.%s" % RADIUS_FIELD)
    if DURATION_FIELD not in config_outs:
        problems.append("BP_XPGem.EventGraph 没有读 BP_GameConfig.%s" % DURATION_FIELD)
    else:
        dur_pins = set()
        for oref, oidx in config_outs[DURATION_FIELD]:
            dur_pins.add((oref, oidx))
        used = False
        for ref, info in ev_by.items():
            for pin in info.get("input_pins") or []:
                src, idx = _pin_ref(pin)
                if (src, idx) in dur_pins:
                    used = True
        if not used:
            problems.append("BP_XPGem 动画时长没有接到 %s 配置引脚" % DURATION_FIELD)

    gate_nodes = [ref for ref, i in ev_by.items() if "IsCombatBlocked" in str(i.get("type_id") or "")]
    if not gate_nodes:
        problems.append("BP_XPGem.EventGraph 没有 IsCombatBlocked 门控")
    tick_nodes = [ref for ref, i in ev_by.items() if _tail(i.get("type_id")) == "EventTick"]
    gate_ok = False
    gate_seen = False
    active_needles = ("SetbPicked", "SetXP", "SetRelativeScale3D", "SetCustomPrimitiveDataFloat", "SetScalarParameterValue", "DestroyActor", "SetAnimTime", "SetAnimGlow")
    if gate_nodes and tick_nodes:
        tick = ev_by[tick_nodes[0]]
        tick_then = _exec_targets(tick, "then")
        for ref, info in ev_by.items():
            if _tail(info.get("type_id")) != "Branch":
                continue
            cond_src, _ = _pin_ref(_pin(info, "Condition", "input"))
            if cond_src not in gate_nodes:
                continue
            gate_seen = True
            then_reach = _reachable(ev_by, _exec_targets(info, "then"))
            else_reach = _reachable(ev_by, _exec_targets(info, "else"))
            then_active = [r for r in then_reach if any(n in str(ev_by[r].get("type_id") or "") for n in active_needles)]
            need = ["SetRelativeScale3D", "DestroyActor"]
            has_need = all(any(n in str(ev_by[r].get("type_id") or "") for r in else_reach) for n in need)
            has_tick = ref in _reachable(ev_by, tick_then)
            if not then_active and has_need and has_tick:
                gate_ok = True
                break
    if gate_nodes and not gate_seen:
        problems.append("IsCombatBlocked 的结果没有控制 EventTick 的 Branch")
    elif gate_nodes and not gate_ok:
        problems.append("门控冻结接线不完整：IsCombatBlocked 为真时仍可入账/推进动画，或为假时走不到动画")
    if tick_nodes:
        tick_reach = _reachable(ev_by, _exec_targets(ev_by[tick_nodes[0]], "then"))
        for needle in ("SetRelativeScale3D", "DestroyActor"):
            if not any(needle in str(ev_by[r].get("type_id") or "") for r in tick_reach):
                problems.append("BP_XPGem.EventGraph 动画缺 %s（应在 Tick 门控之后）" % needle)
        if not any("AnimTime" in str(ev_by[r].get("type_id") or "") for r in tick_reach):
            problems.append("BP_XPGem.EventGraph 没有推进 AnimTime 的动画计时")
        if not any(("SetCustomPrimitiveDataFloat" in str(ev_by[r].get("type_id") or "")) or ("SetScalarParameterValue" in str(ev_by[r].get("type_id") or "")) for r in tick_reach):
            problems.append("BP_XPGem.EventGraph 动画没有驱动材质变亮")
    if any("DestroyActor" in t for t in ap_types):
        problems.append("ApplyPickup 仍立即销毁经验球（吸取动画被跳过）")
    if not any("PlaySound2D" in t for t in ap_types):
        problems.append("ApplyPickup 缺经验入账音效")
    # 重复入账守卫：ApplyPickup 必须先判 bPicked，true 直接返回，else 才 SetbPicked→SetXP
    guard_ok = False
    for ref, info in ap_by.items():
        if _tail(info.get("type_id")) != "Branch":
            continue
        cond_src, _ = _pin_ref(_pin(info, "Condition", "input"))
        cond_tid = str((ap_by.get(cond_src) or {}).get("type_id") or "")
        if "bPicked" not in cond_tid and _tail(cond_tid) not in ("GetPicked", "GetbPicked"):
            continue
        then_reach = _reachable(ap_by, _exec_targets(info, "then"))
        else_reach = _reachable(ap_by, _exec_targets(info, "else"))
        then_xp = [r for r in then_reach if _tail(ap_by[r].get("type_id")) == "SetXP"]
        else_xp = [r for r in else_reach if _tail(ap_by[r].get("type_id")) == "SetXP"]
        has_flag = any(_tail(ap_by[r].get("type_id")) in ("SetbPicked", "SetPicked") for r in else_reach)
        if not then_xp and else_xp and has_flag:
            guard_ok = True
            break
    if not guard_ok:
        problems.append("ApplyPickup 缺 bPicked 单次入账守卫（Branch 判 bPicked，true 不加经验，false 先置位再加）")
    ap_xp = [r for r in ap_by if _tail(ap_by[r].get("type_id")) == "SetXP"]
    if len(ap_xp) != 1:
        problems.append("ApplyPickup 的 SetXP 应恰好 1 处（现为 %d），避免多条加经验路径" % len(ap_xp))
    return problems


def main():
    from mcp_ue import Mcp

    m = Mcp(client_name="xp-orb-static")
    m.initialize()
    probs = static_check(m)
    for p in probs:
        print("FAIL", p)
    print("XP_ORB_STATIC", "PASS" if not probs else "FAIL", "problems=%d" % len(probs))
    return 0 if not probs else 1


if __name__ == "__main__":
    raise SystemExit(main())
