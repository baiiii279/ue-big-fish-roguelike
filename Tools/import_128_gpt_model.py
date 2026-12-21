from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "设计" / "美术" / "Q版AI娘" / "3D" / "GPT_Q_Bailong_R5"
BASE_BODY_SUFFIX = ":Body_GEN_VARIABLE"
TS_TEX = "editor_toolset.toolsets.texture.TextureTools"
TS_MI = "editor_toolset.toolsets.material_instance.MaterialInstanceTools"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def preflight(source: Path):
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "offline-prepared-not-imported":
        raise ValueError("manifest status must be offline-prepared-not-imported")
    for key in ("obj", "mtl", "basecolor", "normal"):
        entry = manifest["files"][key]
        path = source / entry["name"]
        if not path.is_file():
            raise ValueError("missing " + entry["name"])
        if path.stat().st_size != entry["bytes"]:
            raise ValueError("size mismatch " + entry["name"])
        if digest(path) != entry["sha256"]:
            raise ValueError("sha256 mismatch " + entry["name"])

    mtl_lines = (source / manifest["files"]["mtl"]["name"]).read_text(encoding="ascii").splitlines()
    material = manifest["mesh"]["material"]
    if "newmtl " + material not in mtl_lines:
        raise ValueError("MTL material name mismatch")
    referenced = set()
    for line in mtl_lines:
        if line.startswith(("map_Kd ", "map_Bump ", "norm ")):
            referenced.add(line.split()[-1])
    expected = {manifest["files"]["basecolor"]["name"], manifest["files"]["normal"]["name"]}
    if referenced != expected:
        raise ValueError("MTL texture references mismatch")

    counts = {"v": 0, "vt": 0, "vn": 0, "f": 0}
    directives = set()
    with (source / manifest["files"]["obj"]["name"]).open("rb") as handle:
        for raw in handle:
            kind = raw.split(b" ", 1)[0]
            if kind in (b"v", b"vt", b"vn", b"f"):
                counts[kind.decode()] += 1
            elif kind in (b"mtllib", b"usemtl"):
                directives.add(raw.decode("ascii", errors="replace").strip())
    if ("mtllib " + manifest["files"]["mtl"]["name"]) not in directives or ("usemtl " + material) not in directives:
        raise ValueError("OBJ material header mismatch: %r" % directives)
    mesh = manifest["mesh"]
    if counts != {"v": mesh["vertices"], "vt": mesh["uv_coords"], "vn": mesh["normals"], "f": mesh["triangles"]}:
        raise ValueError("OBJ counts mismatch: %r" % counts)
    return manifest


def object_ref(package_path: str) -> str:
    return package_path + "." + package_path.rsplit("/", 1)[-1]


def pre_import_problems(props) -> list[str]:
    from gpt_r5_model_check import V7_MESH_PACKAGE
    from mcp_ue import ref_path

    problems = []
    props = props or {}
    got_mesh = ref_path(props.get("StaticMesh")).split(".")[0]
    if got_mesh != V7_MESH_PACKAGE:
        problems.append("Body StaticMesh is %s, expected old V7 mesh" % (got_mesh.rsplit("/", 1)[-1] or "empty"))
    if props.get("CastShadow") is not False:
        problems.append("Body CastShadow must be explicitly false, got %r" % (props.get("CastShadow"),))
    return problems


def call(mcp, toolset, tool, args, timeout=120):
    from mcp_ue import unwrap

    result = unwrap(mcp.call(toolset, tool, args, timeout))
    print(tool, json.dumps(result, ensure_ascii=False)[:500] if not isinstance(result, str) else result[:500], flush=True)
    return result


def own_body_template(mcp, blueprint: str, suffix: str) -> str:
    from mcp_ue import TS_ACTOR, TS_BP, ref_path, unwrap

    cdo = unwrap(mcp.call(TS_BP, "get_default_object", {"blueprint": {"refPath": blueprint}}, 120))
    cdo_ref = ref_path(cdo)
    components = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo_ref}}, 120)) or []
    templates = [ref_path(component) for component in components if isinstance(component, dict)]
    package_prefix = blueprint.split(".")[0] + "."
    own = [item for item in templates if item.startswith(package_prefix) and item.endswith(suffix)]
    if len(own) != 1:
        raise RuntimeError("expected one own Body template, got %r" % own)
    return own[0]


def apply_import(mcp, manifest, source: Path):
    from gpt_r5_model_check import IMPORTED_LOD0_TRIANGLES
    from mcp_ue import (
        TS_ACTOR, TS_ASSET, TS_BP, TS_STATICMESH,
        get_props, is_dirty, is_pie_running, probe_mcp, ref_path, save_assets, set_props, truthy, unwrap,
    )

    cfg = manifest["import"]
    folder = cfg["folder"]
    mesh_package = folder + "/" + cfg["mesh"]
    tex_package = folder + "/" + cfg["basecolor_texture"]
    mic_package = folder + "/" + cfg["material_instance"]
    blueprint = cfg["bp_enemy_gpt"]

    existing = []
    for package in (tex_package, mic_package, mesh_package):
        if truthy(unwrap(mcp.call(TS_ASSET, "exists", {"path": package}, 30))):
            existing.append(package)
    if existing:
        print("ABORT target assets already exist; remove them in the dedicated editor before rerun:", existing, flush=True)
        return 4

    if is_dirty(mcp, blueprint.split(".")[0]):
        print("ABORT BP_Enemy_GPT has unsaved changes; save or reload it before import", flush=True)
        return 4

    def sibling_bodies():
        snap = {}
        for name in ("Grok", "GLM"):
            bp = "/Game/Game/Enemies/BP_Enemy_%s.BP_Enemy_%s" % (name, name)
            template_ref = own_body_template(mcp, bp, cfg["body_template_suffix"])
            snap[name] = get_props(mcp, {"refPath": template_ref}, ["StaticMesh", "OverrideMaterials", "CastShadow"])
        return snap

    siblings_before = sibling_bodies()
    for name, snap in siblings_before.items():
        if not snap or not snap.get("StaticMesh"):
            raise RuntimeError("BP_Enemy_%s Body readback empty" % name)
    print("SIBLINGS_BEFORE", json.dumps(siblings_before, ensure_ascii=False), flush=True)

    base_template = own_body_template(mcp, "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase", BASE_BODY_SUFFIX)
    base_before = get_props(mcp, {"refPath": base_template}, ["StaticMesh"])
    print("BP_BASE_BEFORE", json.dumps(base_before, ensure_ascii=False), flush=True)

    call(mcp, TS_TEX, "import_file", {
        "folder_path": folder,
        "asset_name": cfg["basecolor_texture"],
        "source_file": str(source / manifest["files"]["basecolor"]["name"]),
    }, 180)
    call(mcp, TS_TEX, "get_size", {"texture": {"refPath": object_ref(tex_package)}}, 60)
    call(mcp, TS_MI, "create", {
        "folder_path": folder,
        "asset_name": cfg["material_instance"],
        "parent": {"refPath": cfg["material_parent"]},
    }, 120)
    call(mcp, TS_MI, "set_texture_parameter", {
        "instance": {"refPath": object_ref(mic_package)},
        "name": cfg["material_parameter"],
        "value": {"refPath": object_ref(tex_package)},
    }, 60)
    call(mcp, TS_MI, "get_texture_parameter", {
        "instance": {"refPath": object_ref(mic_package)},
        "name": cfg["material_parameter"],
    }, 60)

    call(mcp, TS_STATICMESH, "import_file", {
        "folder_path": folder,
        "asset_name": cfg["mesh"],
        "source_file": str(source / manifest["files"]["obj"]["name"]),
        "import_materials": cfg["import_materials"],
        "import_textures": cfg["import_textures"],
        "combine_meshes": cfg["combine_meshes"],
    }, 300)
    slots = call(mcp, TS_STATICMESH, "get_material_slots", {"mesh": {"refPath": object_ref(mesh_package)}}, 60)
    slots = [str(slot) for slot in slots] if isinstance(slots, list) else []
    if len(slots) != 1:
        raise RuntimeError("expected one material slot, got %r" % slots)
    call(mcp, TS_STATICMESH, "set_material", {
        "mesh": {"refPath": object_ref(mesh_package)},
        "slot_name": slots[0],
        "material": {"refPath": object_ref(mic_package)},
    }, 60)
    call(mcp, TS_STATICMESH, "generate_lods", {
        "mesh": {"refPath": object_ref(mesh_package)},
        "triangle_percents": cfg["triangle_percents"],
    }, 180)
    call(mcp, TS_STATICMESH, "set_lod_thresholds", {
        "mesh": {"refPath": object_ref(mesh_package)},
        "thresholds": cfg["lod_thresholds"],
    }, 60)
    tris = int(call(mcp, TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": object_ref(mesh_package)}}, 60))
    lod_count = int(call(mcp, TS_STATICMESH, "get_lod_count", {"mesh": {"refPath": object_ref(mesh_package)}}, 60))
    bounds = call(mcp, TS_STATICMESH, "get_bounds", {"mesh": {"refPath": object_ref(mesh_package)}}, 60)
    if tris != IMPORTED_LOD0_TRIANGLES:
        raise RuntimeError("LOD0 triangle count mismatch: %d (expected %d)" % (tris, IMPORTED_LOD0_TRIANGLES))
    if lod_count != cfg["lod_count"]:
        raise RuntimeError("LOD count mismatch: %d" % lod_count)
    z_lo = float(bounds["min"]["z"])
    z_hi = float(bounds["max"]["z"])
    if abs(z_lo) > 0.5:
        raise RuntimeError("mesh not grounded: min.z=%f" % z_lo)
    scale = cfg["world_height"] / (z_hi - z_lo)
    if abs(scale - cfg["uniform_scale"]) > 0.005:
        raise RuntimeError("unexpected uniform scale from imported bounds: %f" % scale)

    template = own_body_template(mcp, blueprint, cfg["body_template_suffix"])
    props = get_props(mcp, {"refPath": template}, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "CastShadow"])
    print("BP_GPT_BEFORE", json.dumps(props, ensure_ascii=False), flush=True)
    before_problems = pre_import_problems(props)
    if before_problems:
        raise RuntimeError("BP_Enemy_GPT Body preconditions failed: " + "; ".join(before_problems))
    variants = (
        {
            "StaticMesh": {"refPath": object_ref(mesh_package)},
            "OverrideMaterials": [{"refPath": object_ref(mic_package)}],
            "RelativeScale3D": {"x": scale, "y": scale, "z": scale},
        },
        {
            "StaticMesh": object_ref(mesh_package),
            "overrideMaterials": [{"refPath": object_ref(mic_package)}],
            "RelativeScale3D": {"x": scale, "y": scale, "z": scale},
        },
    )
    got = {}
    for values in variants:
        print("SET_BP", set_props(mcp, {"refPath": template}, values), flush=True)
        got = get_props(mcp, {"refPath": template}, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "CastShadow"]) or {}
        print("BP_GPT_AFTER", json.dumps(got, ensure_ascii=False), flush=True)
        mesh_got = ref_path(got.get("StaticMesh")).split(".")[0]
        materials = json.dumps(got.get("OverrideMaterials"), ensure_ascii=False)
        size = got.get("RelativeScale3D") or {}
        if mesh_got == mesh_package and object_ref(mic_package) in materials and all(
            abs(float(size.get(axis, 0.0)) - scale) < 1e-6 for axis in ("x", "y", "z")
        ):
            break
    else:
        raise RuntimeError("BP_Enemy_GPT Body readback mismatch")
    if got.get("CastShadow") is not False:
        raise RuntimeError("BP_Enemy_GPT Body CastShadow must stay explicitly false")
    base_after = get_props(mcp, {"refPath": base_template}, ["StaticMesh"])
    if json.dumps(base_after, sort_keys=True) != json.dumps(base_before, sort_keys=True):
        raise RuntimeError("BP_EnemyBase Body changed unexpectedly")
    siblings_after = sibling_bodies()
    if json.dumps(siblings_after, sort_keys=True) != json.dumps(siblings_before, sort_keys=True):
        raise RuntimeError("BP_Enemy_Grok / BP_Enemy_GLM Body changed unexpectedly")

    call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": blueprint}, "warnings_as_errors": False}, 180)
    saved = save_assets(mcp, [tex_package, mic_package, mesh_package, blueprint.split(".")[0]])
    print("SAVED", saved, flush=True)
    if not saved:
        return 5
    from gpt_r5_model_check import gpt_r5_model_check

    problems = gpt_r5_model_check(mcp, manifest)
    if problems:
        for text in problems:
            print("FAIL", text, flush=True)
        print("GPT_IMPORT saved but readback failed; assets were not deleted.", flush=True)
        return 6
    print("GPT_IMPORT APPLIED and readback passed", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--mcp-url")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    args = parser.parse_args()
    source = args.source.resolve()
    manifest = preflight(source)
    print("GPT_IMPORT preflight ok files=4 triangles=%d status=%s" % (manifest["mesh"]["triangles"], manifest["license_status"]), flush=True)
    if not args.apply:
        print("GPT_IMPORT mode=dry-run; no editor connection", flush=True)
        return 0
    if not args.mcp_url:
        parser.error("--apply requires an explicit --mcp-url for the dedicated editor")

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mcp_ue import Mcp, is_pie_running, probe_mcp

    ok, text = probe_mcp(args.mcp_url, timeout=2.0)
    print("PROBE", args.mcp_url, text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=args.mcp_url, client_name="r5-128-import")
    mcp.initialize()
    if is_pie_running(mcp):
        print("BUSY IsPIERunning=True", flush=True)
        return 3
    try:
        return apply_import(mcp, manifest, source)
    except Exception as exc:
        print("GPT_IMPORT FAILED", type(exc).__name__, str(exc), flush=True)
        print("Any already-created assets were not deleted. Inspect and clean them in the dedicated editor before rerun.", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
