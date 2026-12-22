# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from mcp_ue import Mcp, TS_ACTOR, TS_ASSET, TS_BP, TS_OBJECT, is_pie_running, probe_mcp, ref_path, save_assets, set_props, unwrap

OUT = ROOT / "Tools" / "out" / "r6_136_cleanup"
RETIRED_WEAPON_NAMES = ("SM_Scythe", "SM_Bullet", "M_Scythe", "M_Bullet", "T_Scythe_BaseColor", "T_Bullet_BaseColor")
RETIRED_PLAYER_NAMES = (
    "M_Player_Dafeiyu",
    "M_Player_Dafeiyu_3D",
    "M_Player_Dafeiyu_Hunyuan",
    "SM_Player_Dafeiyu",
    "SM_Player_Dafeiyu_Hunyuan",
    "T_Player_Dafeiyu",
    "T_Player_Dafeiyu_3D",
    "T_Player_Dafeiyu_Hunyuan_BaseColor",
    "T_Player_Dafeiyu_Hunyuan_MR",
    "T_Player_Dafeiyu_Hunyuan_N",
)
WEAPON_RETIRED = tuple("/Game/Game/Weapons/" + n for n in RETIRED_WEAPON_NAMES)
PLAYER_RETIRED = tuple("/Game/Game/Player/" + n for n in RETIRED_PLAYER_NAMES)
ALL_RETIRED = WEAPON_RETIRED + PLAYER_RETIRED
OLD_SOURCE_FILES = tuple("设计/美术/武器源/" + n for n in ("SM_Scythe.obj", "SM_Bullet.obj", "T_Scythe_BaseColor.png", "T_Bullet_BaseColor.png", "weapon_art_manifest.json", "README.md")) + ("Tools/gen_weapon_models.py",)
BACKUP_FILES = tuple("Tools/out/backup/" + n + ".uasset" for n in RETIRED_WEAPON_NAMES)
FILE_RETIRED = OLD_SOURCE_FILES + BACKUP_FILES
ENEMY_BP = "/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile"
ENEMY_BP_PKG = "/Game/Game/Weapons/BP_EnemyProjectile"
ENEMY_COMPONENT_HINT = "ProjectileMesh"
PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
PLAYER_BP_PKG = "/Game/Game/Player/BP_PlayerCharacter"
NEW_PROJECTILE_MESH = "/Game/Game/Weapons/SM_WhaleProjectile.SM_WhaleProjectile"
NEW_PROJECTILE_MAT = "/Game/Game/Weapons/M_WhaleProjectile.M_WhaleProjectile"
OLD_PROJECTILE_MESH = "/Game/Game/Weapons/SM_Bullet.SM_Bullet"
BP_PROPS = ("StaticMesh", "OverrideMaterials", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "CastShadow", "bVisible", "bGenerateOverlapEvents", "Mobility")


def call(mcp, toolset, tool, args, timeout=120):
    value = unwrap(mcp.call(toolset, tool, args, timeout))
    return value


def asset_exists(mcp, package):
    try:
        return bool(call(mcp, TS_ASSET, "exists", {"path": package}, 60))
    except Exception:
        return False


def norm_package(item):
    if isinstance(item, dict):
        for key in ("refPath", "ref_path", "path", "asset_path", "packageName"):
            if item.get(key):
                item = item[key]
                break
        else:
            return json.dumps(item, ensure_ascii=False, default=str)
    text = str(item)
    return text.split(".", 1)[0]


def asset_list(mcp, tool, package):
    try:
        got = call(mcp, TS_ASSET, tool, {"asset_path": package}, 120)
    except Exception as exc:
        return ["ERROR:" + str(exc)[:180]]
    if isinstance(got, dict):
        got = got.get("returnValue") or got.get("items") or []
    if not isinstance(got, list):
        return [norm_package(got)] if got else []
    return sorted(set(norm_package(item) for item in got if item))


def components(mcp, bp):
    cdo = call(mcp, TS_BP, "get_default_object", {"blueprint": {"refPath": bp}}, 120)
    cdo_ref = ref_path(cdo) if isinstance(cdo, dict) else str(cdo or "")
    if not cdo_ref:
        return [], ""
    comps = call(mcp, TS_ACTOR, "get_components", {"actor": {"refPath": cdo_ref}}, 120) or []
    return [ref_path(item) for item in comps if ref_path(item)], cdo_ref


def find_component(mcp, bp, hint):
    comps, _cdo = components(mcp, bp)
    for comp in comps:
        if hint.lower() in comp.rsplit(":", 1)[-1].lower():
            return comp
    return ""


def props(mcp, ref, keys=BP_PROPS):
    from mcp_ue import get_props
    try:
        return get_props(mcp, {"refPath": ref}, list(keys)) if ref else {}
    except Exception:
        return {}


def scan_properties(mcp, ref, needles):
    try:
        schema = call(mcp, TS_OBJECT, "list_properties", {"instance": {"refPath": ref}}, 60) or {}
    except Exception:
        return {}
    if isinstance(schema, dict):
        keys = list(schema.keys())
    elif isinstance(schema, list):
        keys = [str(item.get("name") if isinstance(item, dict) else item) for item in schema]
    else:
        keys = []
    hits = {}
    for key in keys:
        try:
            value = call(mcp, TS_OBJECT, "get_properties", {"instance": {"refPath": ref}, "properties": [key]}, 30)
        except Exception:
            continue
        text = json.dumps(value, ensure_ascii=False, default=str)
        found = [needle for needle in needles if re.search(re.escape(needle) + r"(?![A-Za-z0-9_])", text)]
        if found:
            hits[key] = found
    return hits


def audit(mcp):
    records = {}
    for package in ALL_RETIRED:
        exists = asset_exists(mcp, package)
        records[package] = {
            "exists": exists,
            "referencers": asset_list(mcp, "get_referencers", package) if exists else [],
            "dependencies": asset_list(mcp, "get_dependencies", package) if exists else [],
        }
    enemy_comp = find_component(mcp, ENEMY_BP, ENEMY_COMPONENT_HINT)
    enemy = {"component": enemy_comp, "props": props(mcp, enemy_comp)}
    enemy_comps, enemy_cdo = components(mcp, ENEMY_BP)
    enemy["all_components"] = enemy_comps
    enemy["cdo"] = enemy_cdo
    enemy["dependencies"] = asset_list(mcp, "get_dependencies", ENEMY_BP_PKG)
    player_comps, player_cdo = components(mcp, PLAYER_BP)
    player = {"components": [], "cdo": player_cdo, "dependencies": asset_list(mcp, "get_dependencies", PLAYER_BP_PKG)}
    needles = list(RETIRED_PLAYER_NAMES)
    for comp in player_comps:
        player["components"].append({"ref": comp, "props": props(mcp, comp, ["StaticMesh", "OverrideMaterials", "Material", "Materials", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "bVisible", "bHiddenInGame"])})
    player_old_hits = [package for package in PLAYER_RETIRED if package in player["dependencies"]]
    for package in PLAYER_RETIRED:
        for ref in records.get(package, {}).get("referencers", []):
            if ref == PLAYER_BP_PKG and PLAYER_BP_PKG not in player_old_hits:
                player_old_hits.append(PLAYER_BP_PKG)
    if player_old_hits:
        player["legacy_hit_components"] = {comp: scan_properties(mcp, comp, needles) for comp in player_comps}
        player["legacy_hit_cdo"] = scan_properties(mcp, player_cdo, needles)
    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "assets": records, "enemy_projectile": enemy, "player_character": player, "player_old_hit": bool(player_old_hits)}


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def file_manifest():
    out = {}
    for rel in FILE_RETIRED:
        path = ROOT / rel
        if path.is_file():
            data = path.read_bytes()
            out[rel] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "mtime": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")}
        else:
            out[rel] = None
    return out


def delete_files():
    removed = []
    for rel in FILE_RETIRED:
        path = (ROOT / rel).resolve()
        if ROOT.resolve() not in path.parents:
            raise RuntimeError("refuse outside repo: %s" % path)
        if path.is_file():
            path.unlink()
            removed.append(rel)
    src_dir = ROOT / "设计" / "美术" / "武器源"
    if src_dir.is_dir() and not any(src_dir.iterdir()):
        src_dir.rmdir()
    return removed


def graph_nodes_with_text(mcp, bp, needle):
    graphs = call(mcp, TS_BP, "list_graphs", {"blueprint": {"refPath": bp}}, 120) or []
    hits = []
    for g in graphs:
        gr = ref_path(g) if isinstance(g, dict) else str(g)
        if not gr:
            continue
        graph_ref = gr if ("." in gr or ":" in gr) else bp + ":" + gr
        try:
            nodes = call(mcp, TS_BP, "find_nodes", {"graph": {"refPath": graph_ref}, "title": "", "entry_points_only": False}, 300) or []
        except Exception:
            continue
        refs = [ref_path(n) for n in nodes if isinstance(n, dict) and ref_path(n)]
        if not refs:
            continue
        try:
            infos = call(mcp, TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900) or []
        except Exception:
            continue
        for info in infos:
            if needle.lower() in json.dumps(info, ensure_ascii=False, default=str).lower():
                hits.append({"graph": gr, "node": info.get("node"), "title": info.get("title"), "type": info.get("type_id") or info.get("type")})
    return hits


def remove_obsolete_portrait(mcp):
    if not asset_exists(mcp, PLAYER_BP_PKG):
        return {"removed": False, "reason": "player blueprint missing"}
    comps, _cdo = components(mcp, PLAYER_BP)
    portrait = next((c for c in comps if c.rsplit(":", 1)[-1].startswith("Portrait")), "")
    if not portrait:
        return {"removed": False, "reason": "no Portrait component"}
    raw_cls = call(mcp, TS_OBJECT, "get_class", {"instance": {"refPath": portrait}}, 60)
    cls = ref_path(raw_cls) if isinstance(raw_cls, dict) else str(raw_cls)
    if "MaterialBillboardComponent" not in cls:
        raise RuntimeError("Portrait component unexpected class: %s" % cls)
    visible = call(mcp, TS_OBJECT, "get_properties", {"instance": {"refPath": portrait}, "properties": ["bVisible", "bHiddenInGame"]}, 30) or {}
    if visible.get("bVisible") is not False:
        raise RuntimeError("Portrait component is visible; refusing automatic removal: %s" % json.dumps(visible, ensure_ascii=False))
    graph_hits = graph_nodes_with_text(mcp, PLAYER_BP, "Portrait")
    if graph_hits:
        raise RuntimeError("Portrait referenced by blueprint graph nodes: %s" % json.dumps(graph_hits, ensure_ascii=False)[:500])
    res = unwrap(mcp.call(TS_ACTOR, "remove_component", {"component": {"refPath": portrait}}, 120))
    if res is not True:
        raise RuntimeError("remove_component Portrait failed: %s" % res)
    call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": PLAYER_BP}, "warnings_as_errors": False}, 180)
    comps2, _cdo2 = components(mcp, PLAYER_BP)
    if any("Portrait" in c.rsplit(":", 1)[-1] for c in comps2):
        raise RuntimeError("Portrait still present after remove_component")
    if not save_assets(mcp, [PLAYER_BP_PKG]):
        raise RuntimeError("save BP_PlayerCharacter failed")
    deps = asset_list(mcp, "get_dependencies", PLAYER_BP_PKG)
    still = [p for p in PLAYER_RETIRED if p in deps]
    if still:
        raise RuntimeError("BP_PlayerCharacter still depends on retired player assets after Portrait removal: %s" % still)
    print("PORTRAIT_REMOVED", portrait, "class=", cls, "visible=", visible.get("bVisible"), "graph_hits=", len(graph_hits), flush=True)
    return {"removed": True, "component": portrait, "class": cls, "visible_before": visible.get("bVisible"), "graph_hits": graph_hits, "dependencies_after": deps}


def restore_config_classref(mcp):
    from formal_defaults import CFG_CDO, CFG_ASSET, FORMAL_CLASS_CFG
    from mcp_ue import get_props
    want = FORMAL_CLASS_CFG["GptFanProjectileClass"]
    got = ref_path(get_props(mcp, {"refPath": CFG_CDO}, ["GptFanProjectileClass"]).get("GptFanProjectileClass"))
    if got == want:
        return {"changed": False, "value": got}
    if not set_props(mcp, {"refPath": CFG_CDO}, {"GptFanProjectileClass": {"refPath": want}}):
        raise RuntimeError("BP_GameConfig.GptFanProjectileClass write failed")
    got2 = ref_path(get_props(mcp, {"refPath": CFG_CDO}, ["GptFanProjectileClass"]).get("GptFanProjectileClass"))
    if got2 != want:
        raise RuntimeError("BP_GameConfig.GptFanProjectileClass readback mismatch: %s" % got2)
    if not save_assets(mcp, [CFG_ASSET]):
        raise RuntimeError("save BP_GameConfig failed")
    print("CONFIG_CLASSREF_REBOUND", got, "->", got2, flush=True)
    return {"changed": True, "before": got, "value": got2}


def apply_cleanup(mcp_url, out_dir=None):
    out_dir = Path(out_dir) if out_dir else OUT
    ok, text = probe_mcp(mcp_url)
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=mcp_url, client_name="r6-136-cleanup")
    mcp.initialize()
    if is_pie_running(mcp):
        print("BUSY IsPIERunning=True", flush=True)
        return 3
    before = audit(mcp)
    before["file_manifest"] = file_manifest()
    save_json(out_dir / "audit_before.json", before)
    print("AUDIT_BEFORE player_old_hit=%s" % before["player_old_hit"], flush=True)
    enemy = before["enemy_projectile"]
    enemy_props = enemy.get("props") or {}
    old_mesh = ref_path(enemy_props.get("StaticMesh"))
    if old_mesh != NEW_PROJECTILE_MESH:
        if old_mesh != OLD_PROJECTILE_MESH:
            raise RuntimeError("BP_EnemyProjectile StaticMesh unexpected: %s" % (old_mesh or "empty"))
        changed = set_props(mcp, {"refPath": enemy["component"]}, {"StaticMesh": {"refPath": NEW_PROJECTILE_MESH}, "OverrideMaterials": [{"refPath": NEW_PROJECTILE_MAT}]})
        if not changed:
            raise RuntimeError("BP_EnemyProjectile mesh/material write failed")
        call(mcp, TS_BP, "compile_blueprint", {"blueprint": {"refPath": ENEMY_BP}, "warnings_as_errors": False}, 180)
        after_props = props(mcp, enemy["component"])
        if ref_path(after_props.get("StaticMesh")) != NEW_PROJECTILE_MESH:
            raise RuntimeError("BP_EnemyProjectile StaticMesh readback failed: %s" % ref_path(after_props.get("StaticMesh")))
        if not any(ref_path(x) == NEW_PROJECTILE_MAT for x in (after_props.get("OverrideMaterials") or [])):
            raise RuntimeError("BP_EnemyProjectile OverrideMaterials readback failed: %s" % after_props.get("OverrideMaterials"))
        for key in ("RelativeLocation", "RelativeRotation", "RelativeScale3D", "CastShadow", "bVisible", "bGenerateOverlapEvents", "Mobility"):
            if json.dumps(enemy_props.get(key), sort_keys=True, default=str) != json.dumps(after_props.get(key), sort_keys=True, default=str):
                raise RuntimeError("BP_EnemyProjectile unexpected change in %s: %s -> %s" % (key, enemy_props.get(key), after_props.get(key)))
        if not save_assets(mcp, [ENEMY_BP_PKG]):
            raise RuntimeError("save BP_EnemyProjectile failed")
        enemy = {"component": enemy["component"], "props": after_props, "all_components": enemy.get("all_components"), "cdo": enemy.get("cdo"), "dependencies": asset_list(mcp, "get_dependencies", ENEMY_BP_PKG)}
        print("ENEMY_PROJECTILE_REWIRED", json.dumps(after_props, ensure_ascii=False, default=str), flush=True)
    else:
        if not any(ref_path(x) == NEW_PROJECTILE_MAT for x in (enemy_props.get("OverrideMaterials") or [])):
            raise RuntimeError("BP_EnemyProjectile already uses new mesh but material is unexpected: %s" % enemy_props.get("OverrideMaterials"))
        if not save_assets(mcp, [ENEMY_BP_PKG]):
            raise RuntimeError("save BP_EnemyProjectile failed")
        print("ENEMY_PROJECTILE_ALREADY_REWIRED", json.dumps(enemy_props, ensure_ascii=False, default=str), flush=True)
    config_ref_result = restore_config_classref(mcp)
    portrait_result = remove_obsolete_portrait(mcp)
    print("PORTRAIT_CLEANUP", json.dumps(portrait_result, ensure_ascii=False, default=str), flush=True)
    predelete = audit(mcp)
    retired_weapon_set = set(WEAPON_RETIRED)
    retired_player_set = set(PLAYER_RETIRED)
    bad_weapon_refs = {}
    bad_player_refs = {}
    for package in WEAPON_RETIRED:
        rec = predelete["assets"].get(package) or {}
        if not rec.get("exists"):
            continue
        bad = [r for r in rec.get("referencers", []) if r not in retired_weapon_set]
        if bad:
            bad_weapon_refs[package] = bad
    for package in PLAYER_RETIRED:
        rec = predelete["assets"].get(package) or {}
        if not rec.get("exists"):
            continue
        bad = [r for r in rec.get("referencers", []) if r not in retired_player_set]
        if bad:
            bad_player_refs[package] = bad
    if bad_weapon_refs or bad_player_refs or predelete.get("player_old_hit"):
        save_json(out_dir / "audit_blocked.json", {"bad_weapon_refs": bad_weapon_refs, "bad_player_refs": bad_player_refs, "audit": predelete})
        print("BLOCKED bad_weapon_refs=%s bad_player_refs=%s player_old_hit=%s" % (json.dumps(bad_weapon_refs, ensure_ascii=False), json.dumps(bad_player_refs, ensure_ascii=False), predelete.get("player_old_hit")), flush=True)
        return 4
    deleted = []
    for package in WEAPON_RETIRED:
        if asset_exists(mcp, package):
            res = call(mcp, TS_ASSET, "delete", {"path": package}, 120)
            deleted.append({"asset": package, "result": res})
            print("DELETE", package, res, flush=True)
    for package in PLAYER_RETIRED:
        if asset_exists(mcp, package):
            res = call(mcp, TS_ASSET, "delete", {"path": package}, 120)
            deleted.append({"asset": package, "result": res})
            print("DELETE", package, res, flush=True)
    removed_files = delete_files()
    after = audit(mcp)
    after["deleted"] = deleted
    after["obsolete_portrait"] = portrait_result
    after["config_classref"] = config_ref_result
    after["removed_files"] = removed_files
    after["files_present_after"] = {rel: (ROOT / rel).exists() for rel in FILE_RETIRED}
    after["enemy_projectile"] = enemy
    save_json(out_dir / "audit_after.json", after)
    still_exists = [package for package in ALL_RETIRED if asset_exists(mcp, package)]
    leftovers = [rel for rel in FILE_RETIRED if (ROOT / rel).exists()]
    print("CLEANUP after_exists=%d leftover_files=%d enemy_mesh=%s" % (len(still_exists), len(leftovers), ref_path(((enemy.get("props") or {}).get("StaticMesh")))), flush=True)
    if still_exists or leftovers:
        print("STILL_EXISTS", still_exists, leftovers, flush=True)
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--mcp-url", default="")
    ap.add_argument("--out-dir", default=str(OUT))
    args = ap.parse_args(argv)
    if not args.mcp_url:
        ap.error("--mcp-url is required")
    if args.apply:
        return apply_cleanup(args.mcp_url, args.out_dir)
    ok, text = probe_mcp(args.mcp_url)
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=args.mcp_url, client_name="r6-136-cleanup-audit")
    mcp.initialize()
    data = audit(mcp)
    data["file_manifest"] = file_manifest()
    out = Path(args.out_dir) / "audit_before.json"
    save_json(out, data)
    print("AUDIT saved", out, "player_old_hit", data.get("player_old_hit"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
