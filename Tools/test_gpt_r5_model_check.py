import contextlib
import copy
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gpt_r5_model_check as check

MANIFEST = check.load_manifest(check.DEFAULT_SOURCE)
PATHS = check.asset_paths(MANIFEST)
PARENT_REF = {"refPath": MANIFEST["import"]["material_parent"]}
TEX_REF = {"refPath": PATHS["texture"] + "." + PATHS["texture"].rsplit("/", 1)[-1]}
MIC_REF = {"refPath": PATHS["material_instance"] + "." + PATHS["material_instance"].rsplit("/", 1)[-1]}
BODY_TEMPLATE = "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C:Body_0_GEN_VARIABLE"
SCALE = float(MANIFEST["import"]["uniform_scale"])
DEFAULT_BODY = {
    "StaticMesh": {"refPath": PATHS["mesh"] + "." + PATHS["mesh"].rsplit("/", 1)[-1]},
    "OverrideMaterials": [MIC_REF],
    "RelativeScale3D": {"x": SCALE, "y": SCALE, "z": SCALE},
    "CastShadow": False,
}
OLD_MATERIAL = "/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/bailong_v7_textured_material.bailong_v7_textured_material"


class FakeMcp:
    def __init__(self, overrides=None):
        self.overrides = overrides or {}

    def call(self, toolset, tool, args, timeout):
        if tool in self.overrides:
            value = self.overrides[tool]
            return value(args) if callable(value) else copy.deepcopy(value)
        if tool == "exists":
            return True
        if tool == "get_default_object":
            return {"refPath": "/Game/Game/Enemies/BP_Enemy_GPT.Default__BP_Enemy_GPT_C"}
        if tool == "get_components":
            return [
                {"refPath": BODY_TEMPLATE},
                {"refPath": "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C:Body_0_GEN_VARIABLE"},
            ]
        if tool == "get_properties":
            instance = args["instance"]["refPath"]
            if "MIC_GPT_Q_Bailong_R5" in instance:
                return {"Parent": PARENT_REF}
            if "BP_Enemy_GPT" in instance:
                return copy.deepcopy(DEFAULT_BODY)
            raise AssertionError("unexpected get_properties " + instance)
        if tool == "get_asset_class":
            return "MaterialInstanceConstant"
        if tool == "get_size":
            return {"x": 4096, "y": 4096}
        if tool == "get_texture_parameter":
            return TEX_REF
        if tool == "get_material_slots":
            return ["hunyuan_gpt_q_bailong_r5_150k_mat"]
        if tool == "get_material":
            return MIC_REF
        if tool == "get_triangle_count":
            return 149866
        if tool == "get_lod_count":
            return 3
        if tool == "get_lod_thresholds":
            return [1.0, 0.3, 0.1]
        if tool == "get_bounds":
            return {"min": {"z": MANIFEST["mesh"]["bounds_min"][2]}, "max": {"z": MANIFEST["mesh"]["bounds_max"][2]}}
        if tool == "get_referencers":
            return [
                "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
                "/Game/Game/Enemies/BP_Enemy_Boss.BP_Enemy_Boss_C",
            ]
        if tool == "is_dirty":
            return False
        raise AssertionError("unexpected call %s %s" % (toolset, tool))


def body_props(changes=None, drop=()):
    changes = changes or {}

    def handler(args):
        if "MIC_GPT_Q_Bailong_R5" in args["instance"]["refPath"]:
            return {"Parent": PARENT_REF}
        value = copy.deepcopy(DEFAULT_BODY)
        value.update(changes)
        for key in drop:
            value.pop(key, None)
        return value

    return handler


def parent_props(value):
    def handler(args):
        if "MIC_GPT_Q_Bailong_R5" in args["instance"]["refPath"]:
            return {"Parent": {"refPath": value}}
        return copy.deepcopy(DEFAULT_BODY)

    return handler


def exists_except(key):
    bad = PATHS[key]
    return lambda args: args["path"] != bad


def run(overrides=None):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        return check.gpt_r5_model_check(FakeMcp(overrides), MANIFEST)


def main():
    failures = 0

    def expect(name, condition):
        nonlocal failures
        if not condition:
            print("FAIL", name)
            failures += 1

    want_paths = {
        "texture": "/Game/Game/Characters/GPT_Q_Bailong_R5/T_GPT_Q_Bailong_R5_BaseColor",
        "material_instance": "/Game/Game/Characters/GPT_Q_Bailong_R5/MIC_GPT_Q_Bailong_R5",
        "mesh": "/Game/Game/Characters/GPT_Q_Bailong_R5/SM_GPT_Q_Bailong_R5",
        "blueprint": "/Game/Game/Enemies/BP_Enemy_GPT",
    }
    expect("expected asset paths come from manifest", PATHS == want_paths)
    expect("targets do not touch Grok, GLM or V7", all(not any(token in path for token in ("Grok_Q", "GLM_Q", "Bailong_V7")) for path in PATHS.values()))
    expect("offline manifest check passes", check.offline_problems(MANIFEST) == [])
    expect("offline manifest keeps 149999 OBJ faces", check.EXPECTED_TRIANGLES == 149999)
    expect("UE readback expects 149866 LOD0 triangles", check.IMPORTED_LOD0_TRIANGLES == 149866)
    tampered = copy.deepcopy(MANIFEST)
    tampered["import"]["folder"] = "/Game/Game/Characters/Grok_Q"
    expect("offline manifest check rejects a foreign folder", bool(check.offline_problems(tampered)))
    tampered = copy.deepcopy(MANIFEST)
    tampered["mesh"]["triangles"] = 150000
    expect("offline manifest check rejects a wrong triangle count", bool(check.offline_problems(tampered)))
    tampered = copy.deepcopy(MANIFEST)
    tampered["import"]["lod_thresholds"] = [1.0, 0.5, 0.1]
    expect("offline manifest check rejects wrong LOD thresholds", bool(check.offline_problems(tampered)))
    expect("clean readback passes", run() == [])

    cases = [
        ("missing texture", {"exists": exists_except("texture")}, "不存在"),
        ("missing material instance", {"exists": exists_except("material_instance")}, "不存在"),
        ("missing mesh", {"exists": exists_except("mesh")}, "不存在"),
        ("old V7 body mesh", {"get_properties": body_props({"StaticMesh": {"refPath": check.V7_MESH_PACKAGE + ".SM_GPT_Q_Bailong_V7"}})}, "StaticMesh"),
        ("body without material override", {"get_properties": body_props({"OverrideMaterials": []})}, "OverrideMaterials"),
        ("body with old material override", {"get_properties": body_props({"OverrideMaterials": [{"refPath": OLD_MATERIAL}]})}, "OverrideMaterials"),
        ("non-uniform body scale", {"get_properties": body_props({"RelativeScale3D": {"x": SCALE, "y": SCALE * 0.9, "z": SCALE}})}, "三轴缩放"),
        ("wrong uniform body scale", {"get_properties": body_props({"RelativeScale3D": {"x": 1.0, "y": 1.0, "z": 1.0}})}, "缩放"),
        ("body cast shadow enabled", {"get_properties": body_props({"CastShadow": True})}, "CastShadow"),
        ("body cast shadow missing", {"get_properties": body_props(drop=("CastShadow",))}, "CastShadow"),
        ("lod count not three", {"get_lod_count": 2}, "LOD"),
        ("lod0 triangle count is still the offline OBJ count", {"get_triangle_count": 149999}, "LOD0 面数"),
        ("lod thresholds changed", {"get_lod_thresholds": [1.0, 0.3, 0.2]}, "LOD 阈值"),
        ("texture size changed", {"get_size": {"x": 2048, "y": 4096}}, "尺寸"),
        ("mesh still on old material", {"get_material": {"refPath": OLD_MATERIAL}}, "的材质是"),
        ("material instance parent changed", {"get_properties": parent_props("/Game/Game/Characters/M_Other.M_Other")}, "父材质"),
        ("material instance param changed", {"get_texture_parameter": {"refPath": "/Game/Game/Characters/GPT_Q_Bailong_V7/T_old.T_old"}}, "Param"),
        ("material instance class changed", {"get_asset_class": "StaticMesh"}, "MaterialInstanceConstant"),
        ("mesh has two material slots", {"get_material_slots": ["slot_a", "slot_b"]}, "材质槽数"),
        ("mesh foot below zero", {"get_bounds": {"min": {"z": 1.0}, "max": {"z": 104.0}}}, "脚底"),
        ("BP_Enemy_GPT still references V7", {"get_referencers": [PATHS["blueprint"] + ".BP_Enemy_GPT_C"]}, "仍引用"),
        ("mesh asset still dirty", {"is_dirty": lambda args: args["asset_path"] == PATHS["mesh"]}, "dirty"),
        ("texture asset still dirty", {"is_dirty": lambda args: args["asset_path"] == PATHS["texture"]}, "dirty"),
    ]
    for name, overrides, fragment in cases:
        problems = run(overrides)
        expect(name, any(fragment in text for text in problems))
    print("GPT_R5_CHECK_TEST failures=%d" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
