from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

DEFAULT_SOURCE = ROOT / "设计" / "美术" / "Q版AI娘" / "3D" / "GPT_Q_Bailong_R5"
V7_MESH_PACKAGE = "/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7"
EXPECTED_IMPORT = {
    "folder": "/Game/Game/Characters/GPT_Q_Bailong_R5",
    "mesh": "SM_GPT_Q_Bailong_R5",
    "basecolor_texture": "T_GPT_Q_Bailong_R5_BaseColor",
    "material_instance": "MIC_GPT_Q_Bailong_R5",
    "material_parent": "/Game/Game/Characters/M_Q_Char.M_Q_Char",
    "material_parameter": "Param",
    "bp_enemy_gpt": "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT",
    "body_template_suffix": ":Body_0_GEN_VARIABLE",
    "triangle_percents": [0.25, 0.08],
    "lod_thresholds": [1.0, 0.3, 0.1],
    "lod_count": 3,
    "world_height": 180.0,
}
EXPECTED_TRIANGLES = 149999
IMPORTED_LOD0_TRIANGLES = 149866
HEIGHT_TOLERANCE = 2.0
SCALE_TOLERANCE = 0.005
FOOT_TOLERANCE = 0.5
SCALE_EQUAL_TOLERANCE = 1e-3


def _get(data, name):
    if not isinstance(data, dict):
        return None
    wanted = str(name).lower()
    for key, value in data.items():
        if str(key).lower() == wanted:
            return value
    return None


def _floats_equal(got, want, tolerance=1e-6):
    try:
        return len(got) == len(want) and all(abs(float(a) - float(b)) <= tolerance for a, b in zip(got, want))
    except (TypeError, ValueError):
        return False


def load_manifest(source=DEFAULT_SOURCE):
    return json.loads((Path(source) / "manifest.json").read_text(encoding="utf-8"))


def asset_paths(manifest):
    cfg = manifest["import"]
    folder = cfg["folder"]
    return {
        "texture": folder + "/" + cfg["basecolor_texture"],
        "material_instance": folder + "/" + cfg["material_instance"],
        "mesh": folder + "/" + cfg["mesh"],
        "blueprint": cfg["bp_enemy_gpt"].split(".")[0],
    }


def offline_problems(manifest, source=DEFAULT_SOURCE):
    problems = []
    cfg = manifest.get("import") or {}
    for key in ("folder", "mesh", "basecolor_texture", "material_instance", "material_parent", "material_parameter", "bp_enemy_gpt", "body_template_suffix"):
        if cfg.get(key) != EXPECTED_IMPORT[key]:
            problems.append("manifest.import.%s=%r，应为 %r" % (key, cfg.get(key), EXPECTED_IMPORT[key]))
    for key in ("triangle_percents", "lod_thresholds"):
        if not _floats_equal(cfg.get(key) or [], EXPECTED_IMPORT[key]):
            problems.append("manifest.import.%s=%r，应为 %r" % (key, cfg.get(key), EXPECTED_IMPORT[key]))
    if int(cfg.get("lod_count") or 0) != EXPECTED_IMPORT["lod_count"]:
        problems.append("manifest.import.lod_count=%r，应为 %d" % (cfg.get("lod_count"), EXPECTED_IMPORT["lod_count"]))
    if not _floats_equal([cfg.get("world_height") or 0.0], [EXPECTED_IMPORT["world_height"]]):
        problems.append("manifest.import.world_height=%r，应为 %.1f" % (cfg.get("world_height"), EXPECTED_IMPORT["world_height"]))
    mesh = manifest.get("mesh") or {}
    if int(mesh.get("triangles") or 0) != EXPECTED_TRIANGLES:
        problems.append("manifest.mesh.triangles=%r，应为 %d" % (mesh.get("triangles"), EXPECTED_TRIANGLES))
    try:
        lo = float(mesh["bounds_min"][2])
        hi = float(mesh["bounds_max"][2])
        implied = EXPECTED_IMPORT["world_height"] / (hi - lo)
        stated = float(cfg.get("uniform_scale"))
        if abs(implied - stated) > SCALE_TOLERANCE:
            problems.append("manifest uniform_scale %.6f 与 bounds 推算 %.6f 不符" % (stated, implied))
    except (KeyError, IndexError, TypeError, ValueError):
        problems.append("manifest mesh bounds 或 import.uniform_scale 读不出")
    folder_name = (cfg.get("folder") or "").rsplit("/", 1)[-1]
    if folder_name and not (ROOT / "Content" / "Game" / "Characters" / folder_name / "README.md").is_file():
        problems.append("Content/Game/Characters/%s 缺 README.md" % folder_name)
    return problems


def _package_of(value):
    from mcp_ue import ref_path

    return ref_path(value).split(".")[0]


def gpt_r5_model_check(mcp, manifest=None, source=DEFAULT_SOURCE):
    from import_128_gpt_model import object_ref, own_body_template
    from mcp_ue import TS_ASSET, TS_STATICMESH, McpError, get_props, ref_path, unwrap

    TS_TI = "editor_toolset.toolsets.texture.TextureTools"
    TS_MI = "editor_toolset.toolsets.material_instance.MaterialInstanceTools"
    manifest = manifest or load_manifest(source)
    problems = offline_problems(manifest, source)
    cfg = manifest["import"]
    paths = asset_paths(manifest)
    names = {key: paths[key].rsplit("/", 1)[-1] for key in paths}
    tex, mic, mesh, blueprint_pkg = paths["texture"], paths["material_instance"], paths["mesh"], paths["blueprint"]
    mesh_ref = {"refPath": object_ref(mesh)}

    def exists(path):
        return bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": path}, 120)))

    present = {}
    for key in ("texture", "material_instance", "mesh", "blueprint"):
        try:
            present[key] = exists(paths[key])
        except McpError as exc:
            present[key] = False
            problems.append("%s 存在性读不到：%s" % (names[key], str(exc)[:120]))
    if not present["texture"]:
        problems.append("%s 不存在（baseColor 没导入或没保存）" % names["texture"])
    if not present["material_instance"]:
        problems.append("%s 不存在（材质实例没导入或没保存）" % names["material_instance"])
    if not present["mesh"]:
        problems.append("%s 不存在（模型没导入或没保存）" % names["mesh"])
    if not present["blueprint"]:
        problems.append("BP_Enemy_GPT 不存在")

    if present["texture"]:
        try:
            size = unwrap(mcp.call(TS_TI, "get_size", {"texture": {"refPath": object_ref(tex)}}, 60)) or {}
            want_w = int(manifest["files"]["basecolor"]["width"])
            want_h = int(manifest["files"]["basecolor"]["height"])
            got_w = int(size.get("x") or 0)
            got_h = int(size.get("y") or 0)
            if (got_w, got_h) != (want_w, want_h):
                problems.append("%s 尺寸 %dx%d，应为导入的 %dx%d" % (names["texture"], got_w, got_h, want_w, want_h))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s 尺寸读不到：%s" % (names["texture"], str(exc)[:120]))

    if present["material_instance"]:
        try:
            cls = unwrap(mcp.call(TS_ASSET, "get_asset_class", {"asset_path": mic}, 60))
        except McpError as exc:
            cls = ""
            problems.append("%s 类型读不到：%s" % (names["material_instance"], str(exc)[:120]))
        if str(cls) != "MaterialInstanceConstant":
            problems.append("%s 是 %s，应为 MaterialInstanceConstant" % (names["material_instance"], cls or "空"))
        parent = _package_of(_get(get_props(mcp, {"refPath": object_ref(mic)}, ["Parent"]), "Parent"))
        if parent != cfg["material_parent"].split(".")[0]:
            problems.append("%s 的父材质是 %s，应为 Characters/M_Q_Char" % (names["material_instance"], parent.rsplit("/", 1)[-1] or "空"))
        try:
            param = _package_of(unwrap(mcp.call(TS_MI, "get_texture_parameter", {"instance": {"refPath": object_ref(mic)}, "name": cfg["material_parameter"]}, 60)))
        except McpError as exc:
            param = ""
            problems.append("%s 的 Param 贴图读不到：%s" % (names["material_instance"], str(exc)[:120]))
        if param != tex:
            problems.append("%s 的 Param 贴图是 %s，应为 %s" % (names["material_instance"], param.rsplit("/", 1)[-1] or "空", names["texture"]))

    slots = []
    tris = None
    lods = None
    z_lo = z_hi = 0.0
    bounds_ok = False
    if present["mesh"]:
        try:
            raw_slots = unwrap(mcp.call(TS_STATICMESH, "get_material_slots", {"mesh": mesh_ref}, 120)) or []
            slots = [str(item) for item in raw_slots] if isinstance(raw_slots, list) else []
        except McpError as exc:
            problems.append("%s 材质槽读不到：%s" % (names["mesh"], str(exc)[:120]))
        if len(slots) != 1:
            problems.append("%s 材质槽数 %d，应恰好 1 个（%r）" % (names["mesh"], len(slots), slots))
        for slot in slots:
            try:
                assigned = _package_of(unwrap(mcp.call(TS_STATICMESH, "get_material", {"mesh": mesh_ref, "slot_name": slot}, 120)))
            except McpError as exc:
                assigned = ""
                problems.append("%s 槽 %s 材质读不到：%s" % (names["mesh"], slot, str(exc)[:120]))
            if assigned != mic:
                problems.append("%s 槽 %s 的材质是 %s，应为 %s" % (names["mesh"], slot, assigned.rsplit("/", 1)[-1] or "空", names["material_instance"]))
        try:
            tris = int(unwrap(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": mesh_ref}, 120)))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s 三角面数读不到：%s" % (names["mesh"], str(exc)[:120]))
        if tris is not None and tris != IMPORTED_LOD0_TRIANGLES:
            problems.append("%s LOD0 面数 %d，应为 %d" % (names["mesh"], tris, IMPORTED_LOD0_TRIANGLES))
        try:
            lods = int(unwrap(mcp.call(TS_STATICMESH, "get_lod_count", {"mesh": mesh_ref}, 120)))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s LOD 数读不到：%s" % (names["mesh"], str(exc)[:120]))
        if lods is not None and lods != int(cfg["lod_count"]):
            problems.append("%s LOD 只有 %d 级，应为 %d 级" % (names["mesh"], lods, int(cfg["lod_count"])))
        try:
            got_thresholds = [float(item) for item in unwrap(mcp.call(TS_STATICMESH, "get_lod_thresholds", {"mesh": mesh_ref}, 60))]
            if not _floats_equal(got_thresholds, cfg["lod_thresholds"]):
                problems.append("%s LOD 阈值 %r，应为 %r" % (names["mesh"], got_thresholds, cfg["lod_thresholds"]))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s LOD 阈值读不到或格式不对：%s" % (names["mesh"], str(exc)[:120]))
        try:
            bounds = unwrap(mcp.call(TS_STATICMESH, "get_bounds", {"mesh": mesh_ref}, 120)) or {}
            z_lo = float((bounds.get("min") or {}).get("z"))
            z_hi = float((bounds.get("max") or {}).get("z"))
            bounds_ok = True
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s 包围盒读不到：%s" % (names["mesh"], str(exc)[:120]))
        if bounds_ok and abs(z_lo) > FOOT_TOLERANCE:
            problems.append("%s 脚底不在 Z=0（min.z=%.3f）" % (names["mesh"], z_lo))

    if present["blueprint"]:
        template = ""
        try:
            template = own_body_template(mcp, cfg["bp_enemy_gpt"], cfg["body_template_suffix"])
        except Exception as exc:
            problems.append("BP_Enemy_GPT 自己的 Body 组件模板读不到：%s" % str(exc)[:160])
        if template:
            props = get_props(mcp, {"refPath": template}, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "CastShadow"])
            if not props:
                problems.append("BP_Enemy_GPT 的 Body 模板属性读不到")
            else:
                got_mesh = _package_of(_get(props, "StaticMesh"))
                if got_mesh != mesh:
                    problems.append("BP_Enemy_GPT Body 的 StaticMesh 是 %s，应为 %s" % (got_mesh.rsplit("/", 1)[-1] or "空", names["mesh"]))
                overrides = _get(props, "OverrideMaterials")
                got_mats = [_package_of(item) for item in overrides] if isinstance(overrides, list) else []
                if got_mats != [mic]:
                    problems.append("BP_Enemy_GPT Body 的 OverrideMaterials 是 %s，应为 [%s]" % ([item.rsplit("/", 1)[-1] for item in got_mats], names["material_instance"]))
                scale = _get(props, "RelativeScale3D") or {}
                try:
                    sx = float(scale.get("x"))
                    sy = float(scale.get("y"))
                    sz = float(scale.get("z"))
                except (AttributeError, TypeError, ValueError):
                    sx = sy = sz = 0.0
                    problems.append("BP_Enemy_GPT Body 缩放读不到")
                else:
                    if max(abs(sx - sy), abs(sy - sz), abs(sx - sz)) > SCALE_EQUAL_TOLERANCE:
                        problems.append("BP_Enemy_GPT Body 三轴缩放不等（%.4f/%.4f/%.4f）" % (sx, sy, sz))
                    if sx <= 0.0:
                        problems.append("BP_Enemy_GPT Body 缩放非正")
                    elif abs(sx - float(cfg["uniform_scale"])) > SCALE_TOLERANCE:
                        problems.append("BP_Enemy_GPT Body 缩放 %.6f，应约 %.6f" % (sx, float(cfg["uniform_scale"])))
                    if bounds_ok and sx > 0.0:
                        height = (z_hi - z_lo) * sx
                        if abs(height - float(cfg["world_height"])) > HEIGHT_TOLERANCE:
                            problems.append("BP_Enemy_GPT 世界高度 %.2f，应约 %.0f" % (height, float(cfg["world_height"])))
                if _get(props, "CastShadow") is not False:
                    problems.append("BP_Enemy_GPT Body 的 CastShadow 应为 false，现为 %r" % (_get(props, "CastShadow"),))
        try:
            got = mcp.call(TS_ASSET, "get_referencers", {"asset_path": V7_MESH_PACKAGE}, 120)
            refs = [_package_of(item) for item in got] if isinstance(got, list) else []
            if blueprint_pkg in refs:
                problems.append("BP_Enemy_GPT 仍引用旧网格 SM_GPT_Q_Bailong_V7")
        except McpError as exc:
            problems.append("SM_GPT_Q_Bailong_V7 引用者读不到：%s" % str(exc)[:120])

    for key in ("texture", "material_instance", "mesh", "blueprint"):
        if not present[key]:
            continue
        try:
            dirty = bool(unwrap(mcp.call(TS_ASSET, "is_dirty", {"asset_path": paths[key]}, 60)))
        except McpError as exc:
            problems.append("%s is_dirty 读不到：%s" % (names[key], str(exc)[:120]))
            continue
        if dirty:
            problems.append("%s 保存后仍 dirty" % names[key])

    print("GPT_R5_CHECK mesh=%s slots=%s tris=%s lods=%s problems=%d" % (names["mesh"] if present.get("mesh") else "missing", slots, tris if tris is not None else "?", lods if lods is not None else "?", len(problems)), flush=True)
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="#128 GPT R5 外观只读门禁")
    ap.add_argument("--offline", action="store_true", help="只校验 manifest、期望路径和离线包记录，不连编辑器")
    ap.add_argument("--mcp-url", default="")
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    args = ap.parse_args()
    source = args.source.resolve()
    manifest = load_manifest(source)
    if args.offline:
        problems = offline_problems(manifest, source)
        for text in problems:
            print("FAIL", text)
        print("GPT_R5_OFFLINE", "PASS" if not problems else "FAIL", "paths=%d problems=%d" % (len(asset_paths(manifest)), len(problems)))
        return 0 if not problems else 1
    if not args.mcp_url:
        ap.error("online check requires an explicit --mcp-url for the dedicated editor")
    from mcp_ue import Mcp, probe_mcp

    ok, text = probe_mcp(args.mcp_url)
    print("PROBE", args.mcp_url, text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=args.mcp_url, client_name="r5-128-gpt-r5-check")
    mcp.initialize()
    problems = gpt_r5_model_check(mcp, manifest, source)
    for text in problems:
        print("FAIL", text)
    print("GPT_R5_CHECK", "PASS" if not problems else "FAIL", "problems=%d" % len(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
