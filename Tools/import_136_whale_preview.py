# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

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

TS_TEX = "editor_toolset.toolsets.texture.TextureTools"
TS_MAT = "editor_toolset.toolsets.material.MaterialTools"

FOLDER = "/Game/Game/Weapons"
SRC = ROOT / "设计" / "美术" / "武器候选" / "R6_136_鲸尾武器"
OUT = ROOT / "Tools" / "out" / "r6_136_preview"
REPORT = OUT / "import_report.json"

MESH_FILES = {
    "SM_WhaleTailBlade": "SM_WhaleTailBlade_Candidate.obj",
    "SM_WhaleProjectile": "SM_WhaleProjectile_Candidate.obj",
}
TEXTURES = {
    "T_WhaleTailBlade_BaseColor": "T_WhaleTailBlade_Candidate_BaseColor.png",
    "T_WhaleTailBlade_Emissive": "T_WhaleTailBlade_Candidate_Emissive.png",
    "T_WhaleProjectile_BaseColor": "T_WhaleProjectile_Candidate_BaseColor.png",
    "T_WhaleProjectile_Emissive": "T_WhaleProjectile_Candidate_Emissive.png",
}
MATERIALS = {
    "M_WhaleTailBlade": {
        "base": "T_WhaleTailBlade_BaseColor",
        "emissive": "T_WhaleTailBlade_Emissive",
        "roughness": 0.34,
        "metallic": 0.10,
        "emissive_strength": 1.5,
    },
    "M_WhaleProjectile": {
        "base": "T_WhaleProjectile_BaseColor",
        "emissive": "T_WhaleProjectile_Emissive",
        "roughness": 0.30,
        "metallic": 0.05,
        "emissive_strength": 1.3,
    },
}
MESH_SPECS = {
    "SM_WhaleTailBlade": {
        "material": "M_WhaleTailBlade",
        "triangles": 3828,
        "min": (-79.5, -46.07, -7.39),
        "max": (88.0, 46.07, 7.39),
        "legacy_mesh": "SM_Scythe",
    },
    "SM_WhaleProjectile": {
        "material": "M_WhaleProjectile",
        "triangles": 3928,
        "min": (-30.0, -7.42, -7.8),
        "max": (32.0, 7.42, 7.8),
        "legacy_mesh": "SM_Bullet",
    },
}
BOUNDS_TOLERANCE = 0.25
BP_SPECS = (
    ("/Game/Game/Weapons/BP_WeaponBase.BP_WeaponBase", "BladeMesh", "/Game/Game/Weapons/SM_WhaleTailBlade.SM_WhaleTailBlade"),
    ("/Game/Game/Weapons/BP_OrbitBlade.BP_OrbitBlade", "BladeMesh", "/Game/Game/Weapons/SM_WhaleTailBlade.SM_WhaleTailBlade"),
    ("/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile", "Body_GEN_VARIABLE", "/Game/Game/Weapons/SM_WhaleProjectile.SM_WhaleProjectile"),
)
LEGACY_ASSETS = (
    "Content/Game/Weapons/SM_Scythe.uasset",
    "Content/Game/Weapons/SM_Bullet.uasset",
    "Content/Game/Weapons/M_Scythe.uasset",
    "Content/Game/Weapons/M_Bullet.uasset",
    "Content/Game/Weapons/T_Scythe_BaseColor.uasset",
    "Content/Game/Weapons/T_Bullet_BaseColor.uasset",
)
LEGACY_SOURCES = (
    "设计/美术/武器源/SM_Scythe.obj",
    "设计/美术/武器源/SM_Bullet.obj",
    "设计/美术/武器源/T_Scythe_BaseColor.png",
    "设计/美术/武器源/T_Bullet_BaseColor.png",
    "设计/美术/武器源/README.md",
)
ALL_NEW = tuple(MESH_FILES) + tuple(TEXTURES) + tuple(MATERIALS)


def asset_path(name):
    return FOLDER + "/" + name


def obj_ref(name):
    p = asset_path(name)
    return p + "." + name


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def legacy_hashes():
    return {rel: sha256_file(ROOT / rel) for rel in tuple(LEGACY_ASSETS) + tuple(LEGACY_SOURCES)}


def verify_candidates():
    sums = {}
    for line in (SRC / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if "  " in line:
            digest, name = line.split("  ", 1)
            sums[name.strip()] = digest.strip()
    for fname in tuple(MESH_FILES.values()) + tuple(TEXTURES.values()):
        path = SRC / fname
        if not path.is_file():
            raise RuntimeError("缺候选文件：%s" % fname)
        if sha256_file(path) != sums.get(fname):
            raise RuntimeError("候选哈希不符：%s" % fname)


def call(mcp, toolset, tool, args, timeout=120):
    result = unwrap(mcp.call(toolset, tool, args, timeout))
    text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
    print(tool, text[:600], flush=True)
    return result


def _output_names(mcp, expr):
    return [str(x) for x in (call(mcp, TS_MAT, "get_expression_output_names", {"expression": {"refPath": expr}}, 60) or [])]


def _input_names(mcp, expr):
    return [str(x) for x in (call(mcp, TS_MAT, "get_expression_input_names", {"expression": {"refPath": expr}}, 60) or [])]


def _pick_output(names, preferred):
    for name in preferred:
        if name in names:
            return name
    return names[0] if names else ""


def _add_expr(mcp, mat, expression_class, x, y):
    res = call(mcp, TS_MAT, "add_expression", {
        "material_or_function": {"refPath": mat},
        "expression_class": {"refPath": expression_class},
        "x": x,
        "y": y,
    }, 90)
    ref = ref_path(res)
    if not ref:
        raise RuntimeError("add_expression 没返回引用：%s" % expression_class)
    return ref


def _connect_expression(mcp, src, dst, dst_input, preferred=("RGB",)):
    outs = _output_names(mcp, src)
    out = _pick_output(outs, preferred)
    call(mcp, TS_MAT, "connect_expressions", {
        "from_expression": {"refPath": src},
        "from_output_name": out,
        "to_expression": {"refPath": dst},
        "to_input_name": dst_input,
    }, 90)


def _connect_output(mcp, expr, material_property, preferred=("RGB",)):
    outs = _output_names(mcp, expr)
    out = _pick_output(outs, preferred)
    call(mcp, TS_MAT, "connect_to_output", {
        "expression": {"refPath": expr},
        "output_name": out,
        "material_property": material_property,
    }, 90)


def _set_texture(mcp, expr, texture):
    ok = set_props(mcp, {"refPath": expr}, {"texture": {"refPath": obj_ref(texture)}})
    got = get_props(mcp, {"refPath": expr}, ["texture"]).get("texture")
    if not ok or asset_path(texture) not in ref_path(got):
        raise RuntimeError("TextureSample 贴图写入失败：%s" % texture)


def _set_constant(mcp, expr, value):
    if not set_props(mcp, {"refPath": expr}, {"r": float(value)}):
        raise RuntimeError("Constant 写入失败：%s" % expr)
    got = get_props(mcp, {"refPath": expr}, ["r"]).get("r")
    if got is None or abs(float(got) - float(value)) > 1e-4:
        raise RuntimeError("Constant 读回不符：%s=%s 应=%s" % (expr, got, value))


def create_material(mcp, name, spec):
    mat = obj_ref(name)
    call(mcp, TS_MAT, "create_material", {"folder_path": FOLDER, "asset_name": name}, 120)
    time.sleep(0.3)
    ts_base = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionTextureSample", -760, -260)
    _set_texture(mcp, ts_base, spec["base"])
    _connect_output(mcp, ts_base, "MP_BaseColor", ("RGB",))
    ts_emissive = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionTextureSample", -760, 80)
    _set_texture(mcp, ts_emissive, spec["emissive"])
    mul = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionMultiply", -420, 60)
    strength = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionConstant", -760, 380)
    _set_constant(mcp, strength, spec["emissive_strength"])
    mul_inputs = _input_names(mcp, mul)
    if len(mul_inputs) < 2:
        raise RuntimeError("Multiply 输入不足：%s" % mul_inputs)
    _connect_expression(mcp, ts_emissive, mul, mul_inputs[0], ("RGB",))
    _connect_expression(mcp, strength, mul, mul_inputs[1], ("",))
    _connect_output(mcp, mul, "MP_EmissiveColor", ("",))
    rough = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionConstant", -420, 420)
    _set_constant(mcp, rough, spec["roughness"])
    _connect_output(mcp, rough, "MP_Roughness", ("",))
    metal = _add_expr(mcp, mat, "/Script/Engine.MaterialExpressionConstant", -420, 560)
    _set_constant(mcp, metal, spec["metallic"])
    _connect_output(mcp, metal, "MP_Metallic", ("",))
    call(mcp, TS_MAT, "recompile", {"material_or_function": {"refPath": mat}}, 120)
    time.sleep(0.3)
    return mat


def verify_material(mcp, name, spec):
    mat = obj_ref(name)
    exprs = call(mcp, TS_MAT, "get_expressions", {"material_or_function": {"refPath": mat}}, 60) or []
    classes = {}
    props = {}
    for e in exprs:
        er = ref_path(e)
        cls = call(mcp, TS_OBJECT, "get_class", {"instance": {"refPath": er}}, 60)
        cls_path = ref_path(cls) if isinstance(cls, dict) else str(cls)
        short = cls_path.rsplit("/", 1)[-1].rsplit(".", 1)[-1]
        if short.startswith("MaterialExpression"):
            short = short[len("MaterialExpression"):]
        classes[er] = short
        if "TextureSample" in classes[er]:
            props[er] = get_props(mcp, {"refPath": er}, ["texture"])
        elif classes[er] == "Constant":
            props[er] = get_props(mcp, {"refPath": er}, ["r"])
    def source(prop):
        got = call(mcp, TS_MAT, "get_property_input", {"material": {"refPath": mat}, "material_property": prop}, 60) or {}
        return ref_path(got.get("expression"))
    def texture_of(expr):
        return ref_path((props.get(expr) or {}).get("texture")).split(".", 1)[0]
    def upstream(seed):
        seen = set()
        todo = [seed] if seed else []
        while todo:
            cur = todo.pop()
            if not cur or cur in seen:
                continue
            seen.add(cur)
            rows = call(mcp, TS_MAT, "get_expression_inputs", {"material_or_function": {"refPath": mat}, "expression": {"refPath": cur}}, 60) or []
            for row in rows:
                if isinstance(row, dict):
                    nxt = ref_path(row.get("expression"))
                    if nxt and nxt != "None":
                        todo.append(nxt)
        return seen
    base_src = source("MP_BaseColor")
    if "TextureSample" not in classes.get(base_src, "") or texture_of(base_src) != asset_path(spec["base"]):
        raise RuntimeError("%s MP_BaseColor 没直连基色 TextureSample（%s）" % (name, base_src))
    emis_src = source("MP_EmissiveColor")
    up = upstream(emis_src)
    emis_samples = [r for r in up if "TextureSample" in classes.get(r, "") and texture_of(r) == asset_path(spec["emissive"])]
    if not emis_samples:
        raise RuntimeError("%s MP_EmissiveColor 上游没有自发光贴图采样（%s）" % (name, emis_src))
    consts = [float((props.get(r) or {}).get("r")) for r in up if classes.get(r) == "Constant" and (props.get(r) or {}).get("r") is not None]
    if not any(abs(v - float(spec["emissive_strength"])) <= 0.02 for v in consts):
        raise RuntimeError("%s 自发光强度常量不符：%s" % (name, consts))
    rough_src = source("MP_Roughness")
    metal_src = source("MP_Metallic")
    if classes.get(rough_src) != "Constant" or abs(float((props.get(rough_src) or {}).get("r", -1)) - float(spec["roughness"])) > 0.02:
        raise RuntimeError("%s Roughness 不是 Constant %.2f" % (name, spec["roughness"]))
    if classes.get(metal_src) != "Constant" or abs(float((props.get(metal_src) or {}).get("r", -1)) - float(spec["metallic"])) > 0.02:
        raise RuntimeError("%s Metallic 不是 Constant %.2f" % (name, spec["metallic"]))
    return {"expressions": len(exprs), "classes": sorted(set(classes.values())), "base": spec["base"], "emissive": spec["emissive"], "roughness": spec["roughness"], "metallic": spec["metallic"], "emissive_strength": spec["emissive_strength"]}


def check_existing_new(mcp):
    existing = []
    for name in ALL_NEW:
        if unwrap(mcp.call(TS_ASSET, "exists", {"path": asset_path(name)}, 60)):
            existing.append(asset_path(name))
    return existing


def import_textures(mcp):
    out = {}
    for name, fname in TEXTURES.items():
        call(mcp, TS_TEX, "import_file", {"folder_path": FOLDER, "asset_name": name, "source_file": str(SRC / fname)}, 180)
        time.sleep(0.2)
        size = call(mcp, TS_TEX, "get_size", {"texture": {"refPath": obj_ref(name)}}, 60) or {}
        cls = call(mcp, TS_ASSET, "get_asset_class", {"asset_path": asset_path(name)}, 60)
        if str(cls) != "Texture2D" or int(size.get("x") or 0) != 1024 or int(size.get("y") or 0) != 1024:
            raise RuntimeError("贴图回读不符：%s %s %s" % (name, cls, size))
        out[name] = {"class": str(cls), "size": size, "source": fname, "sha256": sha256_file(SRC / fname)}
    return out


def import_meshes(mcp):
    out = {}
    for name, fname in MESH_FILES.items():
        spec = MESH_SPECS[name]
        call(mcp, TS_STATICMESH, "import_file", {
            "folder_path": FOLDER,
            "asset_name": name,
            "source_file": str(SRC / fname),
            "import_materials": False,
            "import_textures": False,
            "combine_meshes": True,
        }, 300)
        time.sleep(1.0)
        mesh = obj_ref(name)
        tris = call(mcp, TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": mesh}}, 60)
        lods = call(mcp, TS_STATICMESH, "get_lod_count", {"mesh": {"refPath": mesh}}, 60)
        bounds = call(mcp, TS_STATICMESH, "get_bounds", {"mesh": {"refPath": mesh}}, 60) or {}
        if not bounds.get("isValid"):
            raise RuntimeError("%s 包围盒无效" % name)
        lo, hi = bounds.get("min") or {}, bounds.get("max") or {}
        vals_lo = tuple(float(lo.get(k)) for k in "xyz")
        vals_hi = tuple(float(hi.get(k)) for k in "xyz")
        if int(tris or 0) != int(spec["triangles"]):
            raise RuntimeError("%s 三角面 %s 应=%s" % (name, tris, spec["triangles"]))
        if any(abs(a - b) > BOUNDS_TOLERANCE for a, b in zip(vals_lo + vals_hi, tuple(spec["min"]) + tuple(spec["max"]))):
            raise RuntimeError("%s 包围盒不符：%s..%s 应=%s..%s" % (name, vals_lo, vals_hi, spec["min"], spec["max"]))
        slots = call(mcp, TS_STATICMESH, "get_material_slots", {"mesh": {"refPath": mesh}}, 60) or []
        slots = [str(s) for s in slots]
        if len(slots) != 1:
            raise RuntimeError("%s 材料槽数=%d 应=1：%s" % (name, len(slots), slots))
        for slot in slots:
            call(mcp, TS_STATICMESH, "set_material", {"mesh": {"refPath": mesh}, "slot_name": slot, "material": {"refPath": obj_ref(spec["material"])}}, 60)
            got = ref_path(call(mcp, TS_STATICMESH, "get_material", {"mesh": {"refPath": mesh}, "slot_name": slot}, 60))
            if asset_path(spec["material"]) not in got:
                raise RuntimeError("%s 材料槽 %s 赋值回读=%s" % (name, slot, got))
        out[name] = {"source": fname, "sha256": sha256_file(SRC / fname), "triangles": int(tris), "lods": int(lods or 0), "bounds": bounds, "slots": slots, "material": spec["material"]}
    return out


def component_template(mcp, bp, comp):
    cdo = unwrap(mcp.call(TS_BP, "get_default_object", {"blueprint": {"refPath": bp}}, 120))
    cdo_ref = ref_path(cdo)
    comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo_ref}}, 120)) or []
    target = next((ref_path(c) for c in comps if ref_path(c).endswith(":" + comp)), "")
    if not target:
        raise RuntimeError("%s 找不到组件模板 %s（CDO=%s）" % (bp.rsplit("/", 1)[-1], comp, cdo_ref))
    return target


BP_KEYS = ["StaticMesh", "OverrideMaterials", "RelativeRotation", "RelativeScale3D", "RelativeLocation", "bVisible", "bHiddenInGame"]


def wire_blueprints(mcp):
    out = {}
    for bp, comp, mesh in BP_SPECS:
        template = component_template(mcp, bp, comp)
        before = get_props(mcp, {"refPath": template}, BP_KEYS)
        if not before:
            raise RuntimeError("组件模板属性读不到：%s.%s" % (bp, comp))
        if not set_props(mcp, {"refPath": template}, {"StaticMesh": {"refPath": mesh}}):
            raise RuntimeError("StaticMesh 写入失败：%s.%s" % (bp, comp))
        call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 180)
        time.sleep(0.5)
        after = get_props(mcp, {"refPath": template}, BP_KEYS)
        if ref_path(after.get("StaticMesh")) != mesh:
            raise RuntimeError("StaticMesh 读回不符：%s.%s -> %s 应=%s" % (bp, comp, ref_path(after.get("StaticMesh")), mesh))
        if after.get("OverrideMaterials"):
            raise RuntimeError("组件模板出现材料覆盖：%s.%s %s" % (bp, comp, after.get("OverrideMaterials")))
        for key in ("RelativeRotation", "RelativeScale3D", "RelativeLocation", "bVisible", "bHiddenInGame"):
            if json.dumps(after.get(key), sort_keys=True, ensure_ascii=False) != json.dumps(before.get(key), sort_keys=True, ensure_ascii=False):
                raise RuntimeError("%s.%s 改动了 %s：%s -> %s" % (bp, comp, key, before.get(key), after.get(key)))
        out[bp] = {"component": template, "before": before, "after": after}
    return out


def reset_components_for_replace(mcp):
    for bp, comp, _mesh in BP_SPECS:
        template = component_template(mcp, bp, comp)
        name = "SM_WhaleProjectile" if "OpeningProjectile" in bp else "SM_WhaleTailBlade"
        legacy = "SM_Bullet" if "OpeningProjectile" in bp else "SM_Scythe"
        if asset_path(name) in ref_path(get_props(mcp, {"refPath": template}, ["StaticMesh"]).get("StaticMesh")):
            set_props(mcp, {"refPath": template}, {"StaticMesh": {"refPath": asset_path(legacy) + "." + legacy}})
            call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 180)


def apply(mcp_url, replace=False):
    verify_candidates()
    ok, text = probe_mcp(mcp_url)
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=mcp_url, client_name="r6-136-whale-preview-import")
    mcp.initialize()
    if is_pie_running(mcp):
        print("BUSY IsPIERunning=True，拒绝导入", flush=True)
        return 3
    old_hashes = legacy_hashes()
    existing = check_existing_new(mcp)
    if existing and not replace:
        raise RuntimeError("新资产名已存在，未覆盖：%s；确需重导时加 --replace" % existing)
    if existing and replace:
        reset_components_for_replace(mcp)
        for path in existing:
            print("DELETE_NEW", path, flush=True)
            call(mcp, TS_ASSET, "delete", {"path": path}, 120)
        time.sleep(1.0)
    report = {"candidate_dir": str(SRC.relative_to(ROOT)), "assets": {}}
    report["textures"] = import_textures(mcp)
    report["materials"] = {}
    for name, spec in MATERIALS.items():
        create_material(mcp, name, spec)
        report["materials"][name] = verify_material(mcp, name, spec)
    report["meshes"] = import_meshes(mcp)
    report["blueprints"] = wire_blueprints(mcp)
    save_list = [asset_path(n) for n in ALL_NEW] + [bp.rsplit(".", 1)[0] for bp, _c, _m in BP_SPECS]
    if not save_assets(mcp, save_list):
        raise RuntimeError("save_assets 未确认保存")
    report["saved"] = save_list
    report["dirty_after"] = {n: bool(is_dirty(mcp, asset_path(n))) for n in ALL_NEW}
    report["dirty_after"].update({bp: bool(is_dirty(mcp, bp.rsplit(".", 1)[0])) for bp, _c, _m in BP_SPECS})
    if any(report["dirty_after"].values()):
        raise RuntimeError("保存后仍有脏资产：%s" % [k for k, v in report["dirty_after"].items() if v])
    after_hashes = legacy_hashes()
    changed_legacy = [rel for rel in old_hashes if old_hashes[rel] != after_hashes.get(rel)]
    report["legacy_unchanged"] = not changed_legacy
    report["legacy_hashes"] = after_hashes
    if changed_legacy:
        raise RuntimeError("旧武器资产或源被改动：%s" % changed_legacy)
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("IMPORT_136 PASS", REPORT, flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="R6 #136 preview: import whale-tail blade and whale projectile without touching legacy assets")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--mcp-url", default="")
    args = ap.parse_args(argv)
    if args.apply:
        if not args.mcp_url:
            ap.error("--apply requires --mcp-url")
        return apply(args.mcp_url, args.replace)
    print("python Tools/import_136_whale_preview.py --apply --mcp-url http://127.0.0.1:8136/mcp")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
