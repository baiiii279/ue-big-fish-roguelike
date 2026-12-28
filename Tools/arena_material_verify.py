import argparse
import json
import sys
import time
from pathlib import Path

from ue_session import UESession

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "ARENA_MAT|"

ENV_MATERIALS = [
    "woodBark", "leafsGreen", "leafsDark", "woodBarkDark", "grass", "dirt",
    "woodInner", "colorRed", "colorYellow", "wood", "woodDark",
]
OLD_ENV_ASSETS = [
    "/Game/Game/Art/Env/SM_Tree_Default",
    "/Game/Game/Art/Env/SM_Tree_PineTallB",
    "/Game/Game/Art/Env/SM_Rock_SmallA",
    "/Game/Game/Art/Env/SM_Rock_SmallG",
    "/Game/Game/Art/Env/SM_Stump_Round",
    "/Game/Game/Art/Env/SM_Grass",
    "/Game/Game/Art/Env/SM_Flower_RedA",
    "/Game/Game/Art/Env/SM_Flower_YellowA",
    "/Game/Game/Art/Env/SM_Fence_Simple",
] + [f"/Game/Game/Art/Env/M_Kenney_{name}" for name in ENV_MATERIALS]
EXPECTED_DECOR = {
    ("BP_ArenaDecor_C_0", "TreeDefault"): ("SM_HarborDeck", 1),
    ("BP_ArenaDecor_C_0", "TreePineTallB"): ("SM_HarborOcean", 1),
    ("BP_ArenaDecor_C_0", "RockSmallA"): ("SM_HarborCompass", 1),
    ("BP_ArenaDecor_C_0", "RockSmallG"): ("SM_HarborSeal", 48),
    ("BP_ArenaDecor_C_0", "StumpRound"): ("SM_HarborLight", 6),
    ("BP_ArenaDecor_C_0", "Grass"): ("SM_HarborReef", 80),
    ("BP_ArenaDecor_C_0", "FlowerRedA"): ("SM_HarborPennant", 40),
    ("BP_ArenaDecor_C_0", "FlowerYellowA"): ("SM_HarborLight", 6),
    ("BP_ArenaWallSkin_C_0", "WallFence"): ("SM_HarborParapet", 160),
}
EXPECTED_LAYOUT_DIGEST = "fb2dca13f1c9b0f7e692f73ddc1483460395744e5bac3562d8d398ee90199486"

ASSET_CODE = r'''
import hashlib
import json
import unreal


def emit(key, value):
    print("ARENA_MAT|" + json.dumps({"key": key, "value": value}))


env = {}
for name in ["woodBark", "leafsGreen", "leafsDark", "woodBarkDark", "grass", "dirt", "woodInner", "colorRed", "colorYellow", "wood", "woodDark"]:
    material = unreal.load_asset("/Game/Game/Art/Env/M_Kenney_" + name)
    env[name] = bool(material and unreal.MaterialEditingLibrary.has_material_usage(
        material, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES))
emit("env_ism", env)

mi = unreal.load_asset("/Game/Game/Characters/GameRigs/MI_MatchedQ_Bailong")
parent = mi.get_editor_property("parent") if mi else None
static_mesh = unreal.load_asset("/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7")
skinned_mesh = unreal.load_asset("/Game/Game/Characters/GameRigs/SK_Bailong")
emit("bailong", {
    "mi_nanite": bool(mi and unreal.MaterialEditingLibrary.has_material_usage(mi, unreal.MaterialUsage.MATUSAGE_NANITE)),
    "parent_nanite": bool(parent and unreal.MaterialEditingLibrary.has_material_usage(parent, unreal.MaterialUsage.MATUSAGE_NANITE)),
    "static_nanite": bool(static_mesh and static_mesh.get_editor_property("nanite_settings").get_editor_property("enabled")),
    "skinned_nanite": bool(skinned_mesh and skinned_mesh.get_editor_property("nanite_settings").get_editor_property("enabled")),
})

hitflash = unreal.load_asset("/Game/Game/Art/M_HitFlash")
emit("hitflash_nanite", bool(hitflash and unreal.MaterialEditingLibrary.has_material_usage(
    hitflash, unreal.MaterialUsage.MATUSAGE_NANITE)))

registry = unreal.AssetRegistryHelpers.get_asset_registry()
deps = sorted(str(item) for item in registry.get_dependencies(
    "/Game/Game/Maps/L_Arena", unreal.AssetRegistryDependencyOptions()))
emit("map_deps", deps)

world = unreal.load_asset("/Game/Game/Maps/L_Arena")


def vec(value):
    return "%.3f,%.3f,%.3f" % (value.x, value.y, value.z)


def quat(value):
    return "%.4f,%.4f,%.4f,%.4f" % (value.x, value.y, value.z, value.w)


entries = []
hism_usage = []
for actor in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if actor.get_class().get_name() not in ("BP_ArenaDecor_C", "BP_ArenaWallSkin_C"):
        continue
    for comp in actor.get_components_by_class(unreal.HierarchicalInstancedStaticMeshComponent):
        mesh = comp.get_editor_property("static_mesh")
        materials = [m for m in comp.get_materials()]
        rows = []
        for index in range(comp.get_instance_count()):
            transform = comp.get_instance_transform(index, True)
            rows.append(vec(transform.translation) + "|" + quat(transform.rotation) + "|" + vec(transform.scale3d))
        entries.append({
            "actor": actor.get_name(),
            "component": comp.get_name(),
            "mesh": mesh.get_path_name() if mesh else None,
            "count": comp.get_instance_count(),
            "materials": [m.get_path_name() if m else None for m in materials],
            "rows": rows,
        })
        for material in materials:
            if material:
                hism_usage.append([
                    material.get_path_name(),
                    bool(unreal.MaterialEditingLibrary.has_material_usage(
                        material, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)),
                ])

entries.sort(key=lambda entry: (entry["actor"], entry["component"]))
digest = hashlib.sha256()
for entry in entries:
    digest.update((entry["actor"] + "|" + entry["component"] + "|" + str(entry["mesh"]) + "|" + "|".join(entry["materials"]) + "\n").encode())
    for row in entry["rows"]:
        digest.update((row + "\n").encode())
emit("decor_digest", digest.hexdigest())
emit("decor", [{key: value for key, value in entry.items() if key != "rows"} for entry in entries])
emit("hism_usage", hism_usage)
'''

PIE_START_CODE = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level("/Game/Game/Maps/L_Arena")
les.editor_request_begin_play()
'''

PIE_STATE_CODE = r'''
import json
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
print("ARENA_MAT|" + json.dumps({
    "key": "pie",
    "value": {
        "playing": bool(les.is_in_play_in_editor()),
        "world": bool(ues.get_game_world()),
    },
}))
les.editor_request_end_play()
'''


def start_session(timeout):
    session = UESession()
    try:
        session.start(sound=False, wait_seconds=timeout)
    except Exception:
        if session.proc is not None and session.proc.poll() is None:
            session.proc.kill()
        raise
    return session


def parse_output(output):
    results = {}
    for line in output.splitlines():
        if line.startswith(PREFIX):
            payload = json.loads(line[len(PREFIX):])
            results[payload["key"]] = payload["value"]
    return results


def find_warnings(text):
    patterns = [
        "missing usage flag",
        "needed to set usage flag",
        "recompile every editor launch",
        "Default Material will be used in game",
        "缺失使用标记",
    ]
    return [
        line.strip()
        for line in text.splitlines()
        if "/Game/" in line and any(pattern in line for pattern in patterns)
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=float, default=240.0)
    args = parser.parse_args()
    log_path = ROOT / "Saved" / "Logs" / "BigFishRoguelike.log"
    failures = []
    results = {}
    pie = {}
    asset_session = start_session(args.timeout)
    try:
        results = parse_output(asset_session.run(ASSET_CODE))
    finally:
        asset_session.stop()
    pie_session = start_session(args.timeout)
    try:
        pie_session.run(PIE_START_CODE)
        time.sleep(8.0)
        pie = parse_output(pie_session.run(PIE_STATE_CODE)).get("pie", {})
        time.sleep(1.0)
    finally:
        pie_session.stop()
    text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    warnings = find_warnings(text)

    env = results.get("env_ism", {})
    for name in ENV_MATERIALS:
        if not env.get(name):
            failures.append(f"env material M_Kenney_{name} lacks InstancedStaticMeshes usage")
    bailong = results.get("bailong", {})
    if not bailong.get("mi_nanite"):
        failures.append("MI_MatchedQ_Bailong lacks Nanite usage")
    if bailong.get("static_nanite") and not bailong.get("mi_nanite"):
        failures.append("Nanite Bailong mesh uses material without Nanite usage")
    if not results.get("hitflash_nanite"):
        failures.append("M_HitFlash lacks Nanite usage")
    deps = set(results.get("map_deps", []))
    for asset in OLD_ENV_ASSETS:
        if asset in deps:
            failures.append(f"L_Arena still depends on old asset {asset}")
    actual = {
        (entry["actor"], entry["component"]): (
            entry["mesh"].split(".")[-1] if entry["mesh"] else None,
            entry["count"],
        )
        for entry in results.get("decor", [])
    }
    if actual != EXPECTED_DECOR:
        failures.append(f"L_Arena HISM layout differs: {json.dumps({str(key): value for key, value in actual.items()})}")
    if results.get("decor_digest") != EXPECTED_LAYOUT_DIGEST:
        failures.append(f"Harbor layout digest {results.get('decor_digest')} != {EXPECTED_LAYOUT_DIGEST}")
    for material, ok in results.get("hism_usage", []):
        if not ok:
            failures.append(f"HISM material lacks InstancedStaticMeshes usage: {material}")
    if not (pie.get("playing") and pie.get("world")):
        failures.append(f"L_Arena PIE did not start: {pie}")
    if warnings:
        failures.append(f"startup log contains {len(warnings)} material usage warnings")

    print(json.dumps({
        "env_ism": env,
        "bailong": bailong,
        "hitflash_nanite": results.get("hitflash_nanite"),
        "decor_digest": results.get("decor_digest"),
        "decor": results.get("decor"),
        "pie": pie,
        "warnings": warnings[:20],
        "failures": failures,
    }, ensure_ascii=False))
    if failures:
        print("ARENA_MAT_VERIFY_FAIL")
        return 1
    print("ARENA_MAT_VERIFY_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
