import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_ue import Mcp, TS_ACTOR, TS_ASSET, TS_BP, TS_OBJECT, TS_STATICMESH, get_props, is_pie_running, probe_mcp, ref_path, save_assets, set_props, unwrap

TS_TEX = "editor_toolset.toolsets.texture.TextureTools"
TS_MI = "editor_toolset.toolsets.material_instance.MaterialInstanceTools"

FOLDER = "/Game/Game/Player/Dafeiyu_Q"
TEX = FOLDER + "/dafeiyu_q_basecolor.dafeiyu_q_basecolor"
MIC = FOLDER + "/dafeiyu_q_mat.dafeiyu_q_mat"
MESH = FOLDER + "/SM_Player_Dafeiyu_Q.SM_Player_Dafeiyu_Q"
BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
SCALE = 1.2100715185976627
SRC = ROOT / "Tools" / "out" / "art-20261220" / "127_dafeiyu"


def call(m, toolset, tool, args, timeout=120):
    res = unwrap(m.call(toolset, tool, args, timeout))
    print(tool, json.dumps(res, ensure_ascii=False)[:500] if not isinstance(res, str) else res[:500], flush=True)
    return res


def main():
    ok, text = probe_mcp()
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    m = Mcp(client_name="r5-127-import")
    m.initialize()
    if is_pie_running(m):
        print("BUSY IsPIERunning=True", flush=True)
        return 3
    for name in ("dafeiyu_q_grounded.obj", "dafeiyu_q.mtl", "dafeiyu_q_basecolor.jpg"):
        path = SRC / name
        if not path.is_file():
            print("MISSING", path, flush=True)
            return 1

    call(m, TS_TEX, "import_file", {"folder_path": FOLDER, "asset_name": "dafeiyu_q_basecolor", "source_file": str(SRC / "dafeiyu_q_basecolor.jpg")}, 180)
    call(m, TS_TEX, "get_size", {"texture": {"refPath": TEX}}, 60)

    if not unwrap(m.call(TS_ASSET, "exists", {"path": FOLDER + "/dafeiyu_q_mat"}, 30)):
        call(m, TS_MI, "create", {"folder_path": FOLDER, "asset_name": "dafeiyu_q_mat", "parent": {"refPath": "/Game/Game/Characters/M_Q_Char.M_Q_Char"}}, 120)
    call(m, TS_MI, "set_texture_parameter", {"instance": {"refPath": MIC}, "name": "Param", "value": {"refPath": TEX}}, 60)
    call(m, TS_MI, "get_texture_parameter", {"instance": {"refPath": MIC}, "name": "Param"}, 60)

    call(m, TS_STATICMESH, "import_file", {
        "folder_path": FOLDER, "asset_name": "SM_Player_Dafeiyu_Q",
        "source_file": str(SRC / "dafeiyu_q_grounded.obj"),
        "import_materials": False, "import_textures": False, "combine_meshes": True,
    }, 300)
    slots = call(m, TS_STATICMESH, "get_material_slots", {"mesh": {"refPath": MESH}}, 60)
    for slot in slots or []:
        call(m, TS_STATICMESH, "set_material", {"mesh": {"refPath": MESH}, "slot_name": slot, "material": {"refPath": MIC}}, 60)
    call(m, TS_STATICMESH, "generate_lods", {"mesh": {"refPath": MESH}, "triangle_percents": [0.25, 0.08]}, 180)
    call(m, TS_STATICMESH, "set_lod_thresholds", {"mesh": {"refPath": MESH}, "thresholds": [1.0, 0.3, 0.1]}, 60)
    call(m, TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": MESH}}, 60)
    call(m, TS_STATICMESH, "get_lod_count", {"mesh": {"refPath": MESH}}, 60)
    call(m, TS_STATICMESH, "get_bounds", {"mesh": {"refPath": MESH}}, 60)

    cdo = unwrap(m.call(TS_BP, "get_default_object", {"blueprint": {"refPath": BP}}, 120))
    cdo_ref = cdo.get("refPath") if isinstance(cdo, dict) else str(cdo)
    comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo_ref}}, 120)) or []
    template = next((ref_path(c) for c in comps if ref_path(c).endswith(":BodyMesh_GEN_VARIABLE")), "")
    print("COMPONENT", template, flush=True)
    if not template:
        return 1
    variants = (
        {"StaticMesh": {"refPath": MESH}, "OverrideMaterials": [{"refPath": MIC}], "RelativeScale3D": {"x": SCALE, "y": SCALE, "z": SCALE}},
        {"StaticMesh": MESH, "overrideMaterials": [{"refPath": MIC}], "RelativeScale3D": {"x": SCALE, "y": SCALE, "z": SCALE}},
    )
    for vals in variants:
        ok = set_props(m, {"refPath": template}, vals)
        print("SET_BP", ok, flush=True)
        got = get_props(m, {"refPath": template}, ["StaticMesh", "OverrideMaterials", "RelativeScale3D"])
        print("BP_READ", json.dumps(got, ensure_ascii=False)[:700], flush=True)
        if MESH.split(".")[0] in json.dumps(got):
            break
    call(m, TS_BP, "compile_blueprint", {"blueprint": {"refPath": BP}, "warnings_as_errors": False}, 180)
    saved = save_assets(m, [FOLDER + "/dafeiyu_q_basecolor", FOLDER + "/dafeiyu_q_mat", FOLDER + "/SM_Player_Dafeiyu_Q", "/Game/Game/Player/BP_PlayerCharacter"])
    print("SAVED", saved, flush=True)
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
