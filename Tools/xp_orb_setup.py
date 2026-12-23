# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "Tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "Tools"))

import formal_defaults as F
from mcp_ue import (
    Mcp,
    TS_ACTOR,
    TS_ASSET,
    TS_BP,
    TS_OBJECT,
    TS_STATICMESH,
    get_props,
    is_dirty,
    is_pie_running,
    probe_mcp,
    ref_path,
    save_assets,
    set_props,
    unwrap,
)

GEM_BP = "/Game/Game/Pickups/BP_XPGem.BP_XPGem"
GEM_CDO = "/Game/Game/Pickups/BP_XPGem.Default__BP_XPGem_C"
GEM_ASSET_PATH = "/Game/Game/Pickups/BP_XPGem"
CFG_BP = "/Game/Game/Data/BP_GameConfig.BP_GameConfig"
CFG_ASSET_PATH = "/Game/Game/Data/BP_GameConfig"
MAT_FOLDER = "/Game/Game/Pickups"
MAT_NAME = "M_XPGem"
MAT_ASSET_PATH = MAT_FOLDER + "/" + MAT_NAME
MAT_REF = MAT_ASSET_PATH + "." + MAT_NAME
TS_MAT = "editor_toolset.toolsets.material.MaterialTools"
MESH_COMPONENT = "GemMesh"
MESH_ASSET = "/Engine/BasicShapes/Sphere.Sphere"
RADIUS_FIELD = "GemPickupRadius"
DURATION_FIELD = "GemPickupAnimDuration"
GLOW_PARAM = "Glow"

CONFIG_DEFAULTS = {RADIUS_FIELD: 50.0, DURATION_FIELD: 0.2}
GEM_VARS = (("AnimTime", "float"), ("AnimGlow", "float"), ("StartScale", "Vector"))


def log(*args):
    print(*args, flush=True)


def call(mcp, toolset, tool, args, timeout=120):
    return unwrap(mcp.call(toolset, tool, args, timeout))


def bp_infos(mcp, graph_name):
    ref = {"refPath": GEM_BP + ":" + graph_name}
    nodes = call(mcp, TS_BP, "find_nodes", {"graph": ref, "title": "", "entry_points_only": False}, 300) or []
    refs = [n.get("refPath") for n in nodes if isinstance(n, dict) and n.get("refPath")]
    if not refs:
        return []
    infos = call(mcp, TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900) or []
    return [i for i in infos if isinstance(i, dict)]


def tail(tid):
    return str(tid or "").split("|")[-1]


def pin_by_name(info, name, direction):
    key = "output_pins" if direction == "output" else "input_pins"
    for p in (info or {}).get(key) or []:
        if str(p.get("name")) == name:
            return p
    return None


def pin_desc(pin):
    pid = pin.get("pin_id") if pin else None
    if not isinstance(pid, dict):
        return None
    return {
        "node": {"refPath": str((pid.get("node") or {}).get("refPath") or pid.get("node_ref") or "")},
        "direction": str(pid.get("direction")),
        "index_id": int(pid.get("index_id")),
    }


def ensure_config(mcp):
    vars_ = call(mcp, TS_BP, "list_variables", {"blueprint": {"refPath": CFG_BP}}, 120) or []
    names = [str(v) for v in vars_]
    missing = [k for k in CONFIG_DEFAULTS if k not in names]
    for k in missing:
        call(mcp, TS_BP, "add_variable", {"blueprint": {"refPath": CFG_BP}, "name": k, "type_name": "float"}, 120)
        log("config add_variable", k)
    if missing:
        call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": CFG_BP}, "warnings_as_errors": False}, 300)
    ok = set_props(mcp, {"refPath": F.CFG_CDO}, dict(CONFIG_DEFAULTS))
    got = get_props(mcp, {"refPath": F.CFG_CDO}, list(CONFIG_DEFAULTS))
    log("config set", ok, json.dumps(got, ensure_ascii=False))
    bad = [k for k, want in CONFIG_DEFAULTS.items() if not F.num_eq(got.get(k), want)]
    if bad:
        raise RuntimeError("BP_GameConfig 写入后读回不符: %s" % bad)


def ensure_material(mcp):
    if not call(mcp, TS_ASSET, "exists", {"path": MAT_ASSET_PATH}, 60):
        created = call(mcp, TS_MAT, "create_material", {"folder_path": MAT_FOLDER, "asset_name": MAT_NAME}, 120)
        log("material created", ref_path(created) if isinstance(created, dict) else created)
        time.sleep(0.3)
    exprs = call(mcp, TS_MAT, "get_expressions", {"material_or_function": {"refPath": MAT_REF}}, 60) or []
    classes = {}
    for e in exprs:
        er = ref_path(e)
        cls = call(mcp, TS_OBJECT, "get_class", {"instance": {"refPath": er}}, 60)
        classes[er] = str(cls)
    log("material expressions", json.dumps({k.rsplit(":", 1)[-1]: v for k, v in classes.items()}, ensure_ascii=False))
    needed = ("Constant3Vector", "ScalarParameter", "Multiply")
    have = set()
    for er, cls in classes.items():
        for n in needed:
            if n in cls:
                have.add(n)
    if have != set(needed):
        for er in list(classes):
            try:
                call(mcp, TS_MAT, "delete_expression", {"material_or_function": {"refPath": MAT_REF}, "expression": {"refPath": er}}, 60)
            except Exception as exc:
                log("delete_expression warn", str(exc)[:120])
        cv = ref_path(call(mcp, TS_MAT, "add_expression", {"material_or_function": {"refPath": MAT_REF}, "expression_class": {"refPath": "/Script/Engine.MaterialExpressionConstant3Vector"}, "x": -760, "y": -120}, 90))
        sp = ref_path(call(mcp, TS_MAT, "add_expression", {"material_or_function": {"refPath": MAT_REF}, "expression_class": {"refPath": "/Script/Engine.MaterialExpressionScalarParameter"}, "x": -760, "y": 120}, 90))
        mul = ref_path(call(mcp, TS_MAT, "add_expression", {"material_or_function": {"refPath": MAT_REF}, "expression_class": {"refPath": "/Script/Engine.MaterialExpressionMultiply"}, "x": -420, "y": 0}, 90))
        log("material expressions added", cv.rsplit(":", 1)[-1], sp.rsplit(":", 1)[-1], mul.rsplit(":", 1)[-1])
    else:
        cv = sp = mul = ""
        for er, cls in classes.items():
            if "Constant3Vector" in cls:
                cv = er
            elif "ScalarParameter" in cls:
                sp = er
            elif "Multiply" in cls:
                mul = er

    cv_props = {"constant": {"r": 0.10, "g": 0.95, "b": 1.0, "a": 1.0}}
    if not set_props(mcp, {"refPath": cv}, cv_props):
        raise RuntimeError("M_XPGem Constant3Vector 写入失败")
    sp_ok = False
    for sp_props in (
        {"parameterName": GLOW_PARAM, "defaultValue": 1.0, "bUseCustomPrimitiveData": True, "primitiveDataIndex": 0},
        {"ParameterName": GLOW_PARAM, "DefaultValue": 1.0, "bUseCustomPrimitiveData": True, "PrimitiveDataIndex": 0},
        {"parameterName": GLOW_PARAM, "defaultValue": 1.0, "bUseCustomPrimitiveData": True, "PrimitiveDataIndex": 0},
    ):
        if not set_props(mcp, {"refPath": sp}, sp_props):
            continue
        got_sp = get_props(mcp, {"refPath": sp}, ["parameterName", "defaultValue", "bUseCustomPrimitiveData", "primitiveDataIndex"])
        if not got_sp:
            got_sp = get_props(mcp, {"refPath": sp}, ["ParameterName", "DefaultValue", "bUseCustomPrimitiveData", "PrimitiveDataIndex"])
        log("scalar param readback", json.dumps(got_sp, ensure_ascii=False)[:500])
        name = str(got_sp.get("parameterName") or got_sp.get("ParameterName") or "")
        custom = got_sp.get("bUseCustomPrimitiveData")
        if custom is None:
            custom = got_sp.get("UseCustomPrimitiveData")
        if name == GLOW_PARAM and custom is True:
            sp_ok = True
            break
    if not sp_ok:
        raise RuntimeError("M_XPGem Glow 标量参数/CustomPrimitiveData 写入失败")

    def outs(ref):
        return call(mcp, TS_MAT, "get_expression_output_names", {"expression": {"refPath": ref}}, 60) or []

    def ins(ref):
        return call(mcp, TS_MAT, "get_expression_input_names", {"expression": {"refPath": ref}}, 60) or []

    mul_inputs = [str(x) for x in ins(mul)]
    cv_out = [str(x) for x in outs(cv)] or [""]
    sp_out = [str(x) for x in outs(sp)] or [""]
    mul_out = [str(x) for x in outs(mul)] or [""]
    log("pins", json.dumps({"mul_in": mul_inputs, "cv_out": cv_out, "sp_out": sp_out, "mul_out": mul_out}, ensure_ascii=False))
    a_name = "A" if "A" in mul_inputs else (mul_inputs[0] if mul_inputs else "A")
    b_name = "B" if "B" in mul_inputs else (mul_inputs[1] if len(mul_inputs) > 1 else "B")
    out0 = cv_out[0]
    out1 = sp_out[0]
    call(mcp, TS_MAT, "connect_expressions", {"from_expression": {"refPath": cv}, "from_output_name": out0, "to_expression": {"refPath": mul}, "to_input_name": a_name}, 90)
    call(mcp, TS_MAT, "connect_expressions", {"from_expression": {"refPath": sp}, "from_output_name": out1, "to_expression": {"refPath": mul}, "to_input_name": b_name}, 90)
    call(mcp, TS_MAT, "connect_to_output", {"expression": {"refPath": mul}, "output_name": mul_out[0], "material_property": "MP_EmissiveColor"}, 90)
    call(mcp, TS_MAT, "connect_to_output", {"expression": {"refPath": cv}, "output_name": out0, "material_property": "MP_BaseColor"}, 90)
    call(mcp, TS_MAT, "recompile", {"material_or_function": {"refPath": MAT_REF}}, 120)
    log("material wired")


def find_component(mcp, cdo):
    comps = call(mcp, TS_ACTOR, "get_components", {"actor": {"refPath": cdo}}, 120) or []
    for c in comps:
        cr = ref_path(c)
        if cr.endswith(":" + MESH_COMPONENT + "_GEN_VARIABLE") or cr.endswith("." + MESH_COMPONENT) or cr.endswith(":" + MESH_COMPONENT):
            return cr
    return ""


def ensure_mesh_component(mcp):
    call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": GEM_BP}, "warnings_as_errors": False}, 300)
    cdo = ref_path(call(mcp, TS_BP, "get_default_object", {"blueprint": {"refPath": GEM_BP}}, 120))
    ref = find_component(mcp, cdo)
    if not ref:
        added = call(mcp, TS_ACTOR, "add_component", {"owner": {"refPath": GEM_BP}, "component_type": {"refPath": "/Script/Engine.StaticMeshComponent"}, "name": MESH_COMPONENT}, 120)
        log("add_component", ref_path(added))
        call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": GEM_BP}, "warnings_as_errors": False}, 300)
        cdo = ref_path(call(mcp, TS_BP, "get_default_object", {"blueprint": {"refPath": GEM_BP}}, 120))
        ref = find_component(mcp, cdo)
    if not ref:
        raise RuntimeError("BP_XPGem 找不到 GemMesh 组件")
    mesh_ok = False
    for vals in (
        {"StaticMesh": {"refPath": MESH_ASSET}, "OverrideMaterials": [{"refPath": MAT_REF}], "RelativeScale3D": {"x": 0.36, "y": 0.36, "z": 0.36}, "RelativeLocation": {"x": 0.0, "y": 0.0, "z": -10.0}, "CastShadow": False},
        {"staticMesh": {"refPath": MESH_ASSET}, "overrideMaterials": [{"refPath": MAT_REF}], "relativeScale3D": {"x": 0.36, "y": 0.36, "z": 0.36}, "relativeLocation": {"x": 0.0, "y": 0.0, "z": -10.0}, "castShadow": False},
    ):
        if set_props(mcp, ref, vals):
            got = get_props(mcp, ref, ["StaticMesh", "CastShadow"])
            if "Sphere" in json.dumps(got, ensure_ascii=False) and got.get("CastShadow") is False:
                mesh_ok = True
                break
    if not mesh_ok:
        raise RuntimeError("GemMesh 网格/材质/不投影设置失败")
    coll_ok = False
    for key in ("BodyInstance", "bodyInstance"):
        try:
            ok = call(mcp, TS_OBJECT, "set_properties", {"instance": {"refPath": ref}, "values": json.dumps({key: {"collisionEnabled": "NoCollision", "collisionProfileName": "NoCollision"}}, ensure_ascii=False)}, 60)
        except Exception:
            continue
        if not ok:
            continue
        got = get_props(mcp, ref, ["bodyInstance"])
        body = got.get("bodyInstance") if isinstance(got.get("bodyInstance"), dict) else got
        if isinstance(body, dict) and (body.get("collisionEnabled") == "NoCollision" or body.get("CollisionEnabled") == "NoCollision"):
            coll_ok = True
            break
    log("mesh component", ref.rsplit(":", 1)[-1], "mesh_ok", mesh_ok, "collision_no", coll_ok)
    if not coll_ok:
        raise RuntimeError("GemMesh 碰撞未设为 NoCollision")
    return ref


def ensure_gem_vars(mcp):
    vars_ = [str(v) for v in (call(mcp, TS_BP, "list_variables", {"blueprint": {"refPath": GEM_BP}}, 120) or [])]
    missing = [(n, t) for n, t in GEM_VARS if n not in vars_]
    for n, t in missing:
        call(mcp, TS_BP, "add_variable", {"blueprint": {"refPath": GEM_BP}, "name": n, "type_name": t}, 120)
        log("gem add_variable", n, t)
    if missing:
        call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": GEM_BP}, "warnings_as_errors": False}, 300)


def reset_graphs(mcp):
    ev = bp_infos(mcp, "EventGraph")
    for info in ev:
        tid = str(info.get("type_id") or "")
        keep = tid in ("AddEvent|EventBeginPlay", "AddEvent|EventTick")
        if keep:
            continue
        call(mcp, TS_BP, "delete_node", {"node": {"refPath": ref_path(info.get("node"))}}, 120)
    ap = bp_infos(mcp, "ApplyPickup")
    for info in ap:
        tid = str(info.get("type_id") or "")
        if tid == "|ApplyPickup" or tail(tid) == "ApplyPickup":
            continue
        call(mcp, TS_BP, "delete_node", {"node": {"refPath": ref_path(info.get("node"))}}, 120)
    log("graphs reset")


def type_candidates(mcp, graph_name, filt):
    return [str(x) for x in (call(mcp, TS_BP, "find_node_types", {"graph": {"refPath": GEM_BP + ":" + graph_name}, "type_id_filter": filt, "context_pins": []}, 90) or [])]


def pick(mcp, graph_name, name, prefer=()):
    cands = type_candidates(mcp, graph_name, name)
    exact = [c for c in cands if tail(c) == name]
    for p in prefer:
        for c in exact:
            if c.startswith(p):
                return c
    if exact:
        return exact[0]
    if cands:
        return cands[0]
    return "|" + name


def build_dsl(mcp):
    ev = "EventGraph"
    ids = {
        "GetbPicked": pick(mcp, ev, "GetbPicked", ("Variables|Default|", "Variables|", "|")),
        "SetbPicked": pick(mcp, ev, "SetbPicked", ("Variables|Default|", "Variables|", "|")),
        "GetAnimTime": pick(mcp, ev, "GetAnimTime", ("Variables|Default|", "Variables|", "|")),
        "SetAnimTime": pick(mcp, ev, "SetAnimTime", ("Variables|Default|", "Variables|", "|")),
        "GetAnimGlow": pick(mcp, ev, "GetAnimGlow", ("Variables|Default|", "Variables|", "|")),
        "SetAnimGlow": pick(mcp, ev, "SetAnimGlow", ("Variables|Default|", "Variables|", "|")),
        "GetStartScale": pick(mcp, ev, "GetStartScale", ("Variables|Default|", "Variables|", "|")),
        "SetStartScale": pick(mcp, ev, "SetStartScale", ("Variables|Default|", "Variables|", "|")),
        "GetGemMesh": pick(mcp, ev, "GetGemMesh", ("Variables|Default|", "Variables|", "Components|", "|")),
        "SetXPAmount": pick(mcp, ev, "SetXPAmount", ("Variables|Default|", "Variables|XP|", "Variables|", "|")),
        "SetXP": pick(mcp, ev, "SetXP", ("Variables|Default|", "Variables|", "|")),
        "GetXP": pick(mcp, ev, "GetXP", ("Variables|Default|", "Variables|", "|")),
        "GetXPAmount": pick(mcp, ev, "GetXPAmount", ("Variables|Default|", "Variables|", "|")),
        "ApplyPickup": pick(mcp, ev, "ApplyPickup", ("CallFunction|", "|")),
        "TryConsume": pick(mcp, ev, "TryConsumePendingLevelUps", ("Class|BPGameMode|", "|")),
        "GetRelativeScale3D": pick(mcp, ev, "GetRelativeScale3D", ("Transformation|", "|")),
        "SetRelativeScale3D": pick(mcp, ev, "SetRelativeScale3D", ("Transformation|", "|")),
        "SetCustomPrimitiveDataFloat": pick(mcp, ev, "SetCustomPrimitiveDataFloat", ("Rendering|Material|", "|")),
        "GetClassDefaults": pick(mcp, ev, "GetClassDefaults", ("Class|", "|")),
        "GetGameConfigClass": pick(mcp, ev, "GetGameConfigClass", ("Class|BPGameMode|", "Class|")),
        "MakeVector": pick(mcp, ev, "MakeVector", ("Math|Vector|", "|")),
    }
    picked_cands = type_candidates(mcp, ev, "Picked")
    for c in picked_cands:
        if tail(c) == "GetPicked":
            ids["GetbPicked"] = c
        elif tail(c) == "SetPicked":
            ids["SetbPicked"] = c
    if not ids["GetbPicked"].endswith("GetPicked") or not ids["SetbPicked"].endswith("SetPicked"):
        raise RuntimeError("找不到 bPicked 的 GetPicked/SetPicked 节点类型：%s" % picked_cands[:12])
    log("resolved ids", json.dumps(ids, ensure_ascii=False))

    beginplay = """(event EventBeginPlay
  (bind _asbp_game_mode (Utilities|Casting|CastToBP_GameMode (Game|GetGameMode)))
  (bind _asbp_game_config (Utilities|Casting|CastToBP_GameConfigClass ({GetGameConfigClass} _asbp_game_mode)))
  (bind _cfg_defaults ({GetClassDefaults} _asbp_game_config))
  ({SetXPAmount} 0)
  ({SetAnimTime} 0.0)
  ({SetAnimGlow} 0.0)
  (bind _gem ( {GetGemMesh} ))
  (bind _startscale ({GetRelativeScale3D} _gem))
  ({SetStartScale} _startscale)
  ({SetCustomPrimitiveDataFloat} _gem 0 1.0))
"""
    tick = """(event EventTick (DeltaSeconds)
  (if (BigFish|Run|IsCombatBlocked)
    (else
      (if ({GetbPicked})
        (bind _t (+ ({GetAnimTime}) DeltaSeconds))
        ({SetAnimTime} _t)
        (if (>= _t 0.2)
          (Actor|DestroyActor)
          (else
            (bind _alpha (/ _t 0.2))
            (bind _inv (- 1.0 _alpha))
            (bind _start ({GetStartScale}))
            (bind _sx (* (.x _start) _inv))
            (bind _sy (* (.y _start) _inv))
            (bind _sz (* (.z _start) _inv))
            ({SetRelativeScale3D} ({GetGemMesh}) ({MakeVector} :X _sx :Y _sy :Z _sz))
            (bind _glow (+ 1.0 (* _alpha 5.0)))
            ({SetAnimGlow} _glow)
            ({SetCustomPrimitiveDataFloat} ({GetGemMesh}) 0 _glow)))
        (else
          (Utilities|Casting|CastToBP_PlayerCharacter (Game|GetPlayerPawn 0)
            (:then
              (if (<= (Transformation|GetHorizontalDistanceTo :OtherActor _asbp_player_character) 50.0)
                ({ApplyPickup})))
            (:CastFailed)))))))
"""
    pickup = """(fn ApplyPickup ()
  (if ({GetbPicked})
    (else
      ({SetbPicked} true)
      ({SetAnimTime} 0.0)
      (bind _asbp_game_mode (Utilities|Casting|CastToBP_GameMode (Game|GetGameMode)))
      ({SetXP} (+ ({GetXP} _asbp_game_mode) ({GetXPAmount})) _asbp_game_mode)
      ({TryConsume} _asbp_game_mode)
      (Audio|PlaySound2D "/Game/Game/Audio/SFX/S_SFX_XPPickup.S_SFX_XPPickup"))))
"""
    dsl_ev = (beginplay + tick).format(**ids)
    dsl_ap = pickup.format(**ids)
    return dsl_ev, dsl_ap, ids


def connect(mcp, out_pin, in_pin):
    if not out_pin or not in_pin:
        raise RuntimeError("缺引脚")
    call(mcp, TS_BP, "connect_pins", {"output_pin": pin_desc(out_pin), "input_pin": pin_desc(in_pin)}, 120)


def wire_config_defaults(mcp):
    ev = bp_infos(mcp, "EventGraph")
    by = {ref_path(i.get("node")): i for i in ev}
    gd = next((i for i in ev if tail(i.get("type_id")) == "GetClassDefaults"), None)
    if gd is None:
        raise RuntimeError("EventGraph 找不到 GetClassDefaults 节点")
    gd_ref = ref_path(gd.get("node"))
    le = next((i for i in ev if "<=" in str(i.get("type_id") or "")), None)
    ge = next((i for i in ev if ">=" in str(i.get("type_id") or "")), None)
    div = next((i for i in ev if "float/float" in str(i.get("type_id") or "") or "Divide" in str(i.get("type_id") or "")), None)
    setxp = next((i for i in ev if str(i.get("type_id") or "").endswith("SetXPAmount")), None)
    if le is None or ge is None or div is None or setxp is None:
        raise RuntimeError("EventGraph 定位不到比较/除法/SetXPAmount 节点 le=%s ge=%s div=%s setxp=%s" % (bool(le), bool(ge), bool(div), bool(setxp)))

    def gd_out(name):
        return pin_by_name(gd, name, "output")

    for field, target_nodes in ((RADIUS_FIELD, [le]), (DURATION_FIELD, [ge, div])):
        src = gd_out(field)
        if not src:
            raise RuntimeError("GetClassDefaults 缺输出引脚 %s: %s" % (field, [p.get("name") for p in gd.get("output_pins") or []]))
        for node in target_nodes:
            dst = pin_by_name(node, "B", "input")
            if not dst:
                raise RuntimeError("节点 %s 缺 B 输入：%s" % (node.get("type_id"), [p.get("name") for p in node.get("input_pins") or []]))
            was = dst.get("connected_pins") or []
            if was:
                log("replace existing connection on", tail(node.get("type_id")), "B <-", was[0].get("node"))
            connect(mcp, src, dst)
    enemy_xp = gd_out("EnemyXP")
    dst = pin_by_name(setxp, "XPAmount", "input")
    if not dst:
        cands = [p for p in setxp.get("input_pins") or [] if p.get("type_id") != "Exec"]
        dst = cands[0] if cands else None
    connect(mcp, enemy_xp, dst)
    log("config defaults wired: radius-><=.B duration->>=.B,/B EnemyXP->SetXPAmount")


def verify_wiring(mcp):
    ev = bp_infos(mcp, "EventGraph")
    by = {ref_path(i.get("node")): i for i in ev}
    gd = next((i for i in ev if tail(i.get("type_id")) == "GetClassDefaults"), None)
    problems = []
    if gd is None:
        return ["缺 GetClassDefaults"]
    gd_ref = ref_path(gd.get("node"))
    for needle, field, pin_name in (("<=", RADIUS_FIELD, "B"), (">=", DURATION_FIELD, "B"), ("float/float", DURATION_FIELD, "B")):
        node = next((i for i in ev if needle in str(i.get("type_id") or "")), None)
        if node is None:
            problems.append("缺 %s 节点" % needle)
            continue
        pin = pin_by_name(node, pin_name, "input")
        conns = (pin or {}).get("connected_pins") or []
        ok = False
        for c in conns:
            if ref_path(c.get("node")) != gd_ref:
                continue
            op = pin_by_name(gd, field, "output")
            if op and (op.get("pin_id") or {}).get("index_id") == c.get("index_id"):
                ok = True
        if not ok:
            problems.append("%s.%s 没接 GetClassDefaults.%s" % (tail(node.get("type_id")), pin_name, field))
    setxp = next((i for i in ev if str(i.get("type_id") or "").endswith("SetXPAmount")), None)
    if setxp:
        pin = pin_by_name(setxp, "XPAmount", "input")
        conns = (pin or {}).get("connected_pins") or []
        op = pin_by_name(gd, "EnemyXP", "output")
        ok = any(ref_path(c.get("node")) == gd_ref and op and (op.get("pin_id") or {}).get("index_id") == c.get("index_id") for c in conns)
        if not ok:
            problems.append("SetXPAmount 没接 GetClassDefaults.EnemyXP")
    else:
        problems.append("缺 SetXPAmount")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mcp-url", default=None)
    ap.add_argument("--graphs-only", action="store_true")
    args = ap.parse_args(argv)
    url = args.mcp_url or "http://127.0.0.1:8139/mcp"
    ok, text = probe_mcp(url, 2.0)
    log("PROBE", text)
    if not ok:
        return 2
    if ":8000/" in url:
        log("REFUSE default port 8000")
        return 2
    m = Mcp(url=url, client_name="r6-139-xp-orb-setup")
    m.initialize(60)
    if is_pie_running(m):
        log("REFUSE PIE running")
        return 3
    ensure_config(m)
    if not args.graphs_only:
        ensure_material(m)
        ensure_mesh_component(m)
        ensure_gem_vars(m)
    save_assets(m, [CFG_ASSET_PATH])
    log("cfg saved dirty=", is_dirty(m, CFG_ASSET_PATH))
    reset_graphs(m)
    dsl_ev, dsl_ap, ids = build_dsl(m)
    log("=== EventGraph DSL ===")
    log(dsl_ev)
    log("=== ApplyPickup DSL ===")
    log(dsl_ap)
    call(m, TS_BP, "write_graph_dsl", {"graph": {"refPath": GEM_BP + ":EventGraph"}, "code": dsl_ev}, 300)
    call(m, TS_BP, "write_graph_dsl", {"graph": {"refPath": GEM_BP + ":ApplyPickup"}, "code": dsl_ap}, 300)
    wire_config_defaults(m)
    call(m, TS_BP, "compile_blueprint", {"blueprint": {"refPath": GEM_BP}, "warnings_as_errors": False}, 300)
    problems = verify_wiring(m)
    log("wiring problems", json.dumps(problems, ensure_ascii=False))
    if problems:
        return 1
    saved = save_assets(m, [GEM_ASSET_PATH, CFG_ASSET_PATH, MAT_ASSET_PATH])
    dirty = is_dirty(m, GEM_ASSET_PATH)
    log("SAVE", saved, "dirty", dirty)
    if not saved or dirty:
        return 1
    from xp_orb_check import static_check
    probs = static_check(m)
    for p in probs:
        log("STATIC FAIL", p)
    log("XP_ORB_STATIC", "PASS" if not probs else "FAIL", "problems=%d" % len(probs))
    return 0 if not probs else 1


if __name__ == "__main__":
    raise SystemExit(main())
