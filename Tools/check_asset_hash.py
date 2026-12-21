# -*- coding: utf-8 -*-
"""资产字节基线：record 记基线，backup/restore 做文件级还原，verify 只读比对。"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "Tools" / "out" / "asset-baseline.json"
BACKUP_DIR = ROOT / "Tools" / "out" / "backup"

ASSETS = [
    "Content/Game/Art/Env/SM_GptSkillFan.uasset",
    "Content/Game/Art/Env/SM_GptSkillLane.uasset",
    "Content/Game/Audio/SFX/S_SFX_BladeHit.uasset",
    "Content/Game/Audio/SFX/S_SFX_BossHit.uasset",
    "Content/Game/Audio/SFX/S_SFX_HitB.uasset",
    "Content/Game/Audio/SFX/S_SFX_HitC.uasset",
    "Content/Game/Audio/SFX/S_SFX_Shockwave.uasset",
    "Content/Game/Core/BP_GameMode.uasset",
    "Content/Game/Core/BP_PlayerController.uasset",
    "Content/Game/Data/BP_GameConfig.uasset",
    "Content/Game/Data/S_HUDView.uasset",
    "Content/Game/Enemies/BP_EnemyBase.uasset",
    "Content/Game/Enemies/BP_Enemy_GPT.uasset",
    "Content/Game/Enemies/BP_GptSkillWarning.uasset",
    "Content/Game/Pickups/BP_XPGem.uasset",
    "Content/Game/Pickups/M_XPGem.uasset",
    "Content/Game/Player/BP_PlayerCharacter.uasset",
    "Content/Game/Player/Dafeiyu_Q/SM_Player_Dafeiyu_Q.uasset",
    "Content/Game/Player/Dafeiyu_Q/dafeiyu_q_basecolor.uasset",
    "Content/Game/Player/Dafeiyu_Q/dafeiyu_q_mat.uasset",
    "Content/Game/Player/Dafeiyu_Q_R6/SM_Player_Dafeiyu_Q_R6.uasset",
    "Content/Game/Player/Dafeiyu_Q_R6/dafeiyu_q_r6_basecolor.uasset",
    "Content/Game/Player/Dafeiyu_Q_R6/dafeiyu_q_r6_mat.uasset",
    "Content/Game/Towers/BP_TargetTower.uasset",
    "Content/Game/UI/AC_UIFlow.uasset",
    "Content/Game/UI/WBP_HUD.uasset",
    "Content/Game/UI/WBP_LevelUp.uasset",
    "Content/Game/UI/WBP_Pause.uasset",
    "Content/Game/Waves/BP_WaveSpawner.uasset",
    "Content/Game/Weapons/BP_EnemyProjectile.uasset",
    "Content/Game/Weapons/BP_OpeningProjectile.uasset",
    "Content/Game/Weapons/BP_OrbitBlade.uasset",
    "Content/Game/Weapons/BP_WeaponBase.uasset",
    "Content/Game/Weapons/M_Bullet.uasset",
    "Content/Game/Weapons/M_Scythe.uasset",
    "Content/Game/Weapons/M_WhaleProjectile.uasset",
    "Content/Game/Weapons/M_WhaleTailBlade.uasset",
    "Content/Game/Weapons/SM_Bullet.uasset",
    "Content/Game/Weapons/SM_Scythe.uasset",
    "Content/Game/Weapons/SM_WhaleProjectile.uasset",
    "Content/Game/Weapons/SM_WhaleTailBlade.uasset",
    "Content/Game/Weapons/T_Bullet_BaseColor.uasset",
    "Content/Game/Weapons/T_Scythe_BaseColor.uasset",
    "Content/Game/Weapons/T_WhaleProjectile_BaseColor.uasset",
    "Content/Game/Weapons/T_WhaleProjectile_Emissive.uasset",
    "Content/Game/Weapons/T_WhaleTailBlade_BaseColor.uasset",
    "Content/Game/Weapons/T_WhaleTailBlade_Emissive.uasset",
]

EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_INFRA = 2


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def measure(rel_path: str) -> dict:
    abs_path = ROOT / rel_path
    if not abs_path.is_file():
        raise FileNotFoundError(rel_path)
    stat = abs_path.stat()
    return {
        "sha256": sha256_of(abs_path),
        "size_bytes": stat.st_size,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds"),
    }


def manifest_digest(assets: dict, cdo_fields: dict | None) -> str:
    canon = json.dumps(
        {
            "assets": {
                k: {
                    "sha256": v.get("sha256"),
                    "size_bytes": v.get("size_bytes"),
                    "backup_path": v.get("backup_path"),
                    "backup_sha256": v.get("backup_sha256"),
                }
                for k, v in assets.items()
            },
            "cdo_fields": cdo_fields or {},
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest().upper()


def write_baseline(payload: dict) -> None:
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    with BASELINE.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")


def read_baseline_json():
    if not BASELINE.is_file():
        return None
    try:
        with BASELINE.open("r", encoding="utf-8-sig") as fh:
            payload = json.load(fh)
    except UnicodeDecodeError as exc:
        print("FAIL baseline unreadable: %s" % exc)
        return None
    except json.JSONDecodeError as exc:
        print("FAIL baseline unreadable: %s" % exc)
        return None
    if not isinstance(payload, dict):
        print("FAIL baseline is not a json object")
        return None
    return payload


def check_digest(baseline: dict) -> bool:
    assets = baseline.get("assets")
    stored = baseline.get("manifest_sha256")
    if not isinstance(assets, dict) or not assets:
        print("FAIL baseline has no assets map")
        return False
    if not stored:
        print("FAIL baseline has no manifest_sha256, cannot prove it was not edited")
        return False
    actual = manifest_digest(assets, baseline.get("cdo_fields"))
    if actual != stored:
        print("FAIL baseline tampered: manifest_sha256 expected %s got %s" % (stored, actual))
        return False
    return True


def load_verified_baseline():
    baseline = read_baseline_json()
    if baseline is None:
        return None
    if not check_digest(baseline):
        return None
    return baseline


def compare(targets, baseline) -> list:
    assets = baseline["assets"]
    problems = []
    for rel_path in targets:
        entry = assets.get(rel_path)
        if not isinstance(entry, dict):
            problems.append("%s: not in baseline" % rel_path)
            print("FAIL %s not in baseline" % rel_path)
            continue
        try:
            actual = measure(rel_path)
        except FileNotFoundError:
            problems.append("%s: file missing" % rel_path)
            print("FAIL %s file missing" % rel_path)
            continue
        want_hash = entry.get("sha256")
        want_size = entry.get("size_bytes")
        if actual["sha256"] != want_hash:
            problems.append("%s: sha256 %s != %s" % (rel_path, actual["sha256"], want_hash))
            print("FAIL %s sha256 got %s want %s" % (rel_path, actual["sha256"], want_hash))
            print(
                "     基线录制 %s（资产时间 %s），基线 %s 字节，当前 %d 字节"
                % (
                    baseline.get("generated_at", "?"),
                    entry.get("mtime", "?"),
                    want_size,
                    actual["size_bytes"],
                )
            )
        elif actual["size_bytes"] != want_size:
            problems.append("%s: size %d != %s" % (rel_path, actual["size_bytes"], want_size))
            print("FAIL %s size got %d want %s" % (rel_path, actual["size_bytes"], want_size))
            print(
                "     基线录制 %s（资产时间 %s），基线 %s 字节，当前 %d 字节"
                % (
                    baseline.get("generated_at", "?"),
                    entry.get("mtime", "?"),
                    want_size,
                    actual["size_bytes"],
                )
            )
        else:
            print("OK   %s sha256=%s size=%d" % (rel_path, actual["sha256"], actual["size_bytes"]))
    for rel_path in sorted(set(assets) - set(targets)):
        problems.append("%s: in baseline but not checked this run" % rel_path)
        print("FAIL %s in baseline but not checked this run, cover it or the check shrank" % rel_path)
    return problems


def targets_of(args) -> list:
    return list(dict.fromkeys(list(ASSETS) + list(getattr(args, "asset", None) or [])))


def report(problems: list, checked: int, baseline) -> int:
    if checked == 0:
        print("FAIL no assets checked, refusing to call this a pass")
        return EXIT_INFRA
    if problems:
        print("RESULT FAIL problems=%d" % len(problems))
        return EXIT_MISMATCH
    print("RESULT PASS checked=%d manifest=%s" % (checked, baseline.get("manifest_sha256")))
    return EXIT_OK


def cmd_record(args) -> int:
    targets = targets_of(args)
    old = read_baseline_json()
    if old is not None and not check_digest(old):
        print("NOTE overwriting a baseline that does not match its own manifest")
    if old is not None and not args.force:
        print("REFUSE baseline already exists: %s" % BASELINE.relative_to(ROOT).as_posix())
        assets = old.get("assets") or {}
        for rel_path, entry in sorted(assets.items()):
            if isinstance(entry, dict):
                print("  would overwrite %s sha256=%s size=%s" % (rel_path, entry.get("sha256"), entry.get("size_bytes")))
        print("  pass --force only when you intend to move the restore baseline")
        return EXIT_INFRA
    keep_cdo = (old or {}).get("cdo_fields") or {}

    assets = {}
    for rel_path in targets:
        try:
            assets[rel_path] = measure(rel_path)
        except FileNotFoundError:
            print("FAIL missing asset: %s" % rel_path)
            return EXIT_INFRA
        print("record %s sha256=%s size=%d" % (rel_path, assets[rel_path]["sha256"], assets[rel_path]["size_bytes"]))

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "assets": assets,
        "cdo_fields": keep_cdo,
        "manifest_sha256": manifest_digest(assets, keep_cdo),
    }
    write_baseline(payload)
    print("baseline written: %s" % BASELINE.relative_to(ROOT).as_posix())
    print("manifest_sha256 %s" % payload["manifest_sha256"])
    print("NOTE byte pin reset, run backup again before any value experiment")
    if not keep_cdo:
        print("cdo_fields empty: record CDO readings with MCP as side evidence, not as a verdict")
    else:
        print("NOTE kept cdo_fields: %s" % json.dumps(keep_cdo, sort_keys=True, ensure_ascii=False))
    return EXIT_OK


def cmd_verify(args) -> int:
    baseline = load_verified_baseline()
    if baseline is None:
        return EXIT_INFRA
    targets = targets_of(args)
    problems = compare(targets, baseline)
    if not baseline.get("cdo_fields"):
        print("NOTE cdo_fields empty, byte evidence only")
    return report(problems, len(targets), baseline)


def cmd_backup(args) -> int:
    baseline = load_verified_baseline()
    if baseline is None:
        return EXIT_INFRA
    targets = targets_of(args)
    problems = compare(targets, baseline)
    if problems:
        print("REFUSE backup: current assets do not match baseline, fix or record first")
        return EXIT_INFRA
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    for rel_path in targets:
        src = ROOT / rel_path
        dst = BACKUP_DIR / Path(rel_path).name
        shutil.copy2(src, dst)
        entry = baseline["assets"][rel_path]
        entry["backup_path"] = dst.relative_to(ROOT).as_posix()
        entry["backup_sha256"] = sha256_of(dst)
        print("backup %s -> %s sha256=%s" % (rel_path, entry["backup_path"], entry["backup_sha256"]))
    baseline["manifest_sha256"] = manifest_digest(baseline["assets"], baseline.get("cdo_fields"))
    write_baseline(baseline)
    print("RESULT BACKUP ok files=%d manifest=%s" % (len(targets), baseline["manifest_sha256"]))
    return EXIT_OK


def cmd_restore(args) -> int:
    baseline = load_verified_baseline()
    if baseline is None:
        return EXIT_INFRA
    targets = targets_of(args)
    backup_root = BACKUP_DIR.resolve()
    for rel_path in targets:
        entry = baseline["assets"].get(rel_path)
        if not isinstance(entry, dict) or not entry.get("backup_path"):
            print("FAIL %s has no backup in baseline, run backup first" % rel_path)
            return EXIT_INFRA
        src = (ROOT / entry["backup_path"]).resolve()
        if backup_root != src.parent:
            print("FAIL %s backup_path outside %s: %s" % (rel_path, BACKUP_DIR.relative_to(ROOT).as_posix(), entry["backup_path"]))
            return EXIT_INFRA
        if not src.is_file():
            print("FAIL backup file missing: %s" % entry["backup_path"])
            return EXIT_INFRA
        got = sha256_of(src)
        if got != entry.get("backup_sha256"):
            print("FAIL backup file altered: %s sha256 %s != %s" % (entry["backup_path"], got, entry.get("backup_sha256")))
            return EXIT_INFRA
        shutil.copy2(src, ROOT / rel_path)
        print("restore %s <- %s" % (rel_path, entry["backup_path"]))
    problems = compare(targets, baseline)
    return report(problems, len(targets), baseline)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="asset byte baseline: record / backup / restore / verify")
    sub = parser.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="write sha256 + size baseline")
    rec.add_argument("--asset", action="append", help="extra repo-relative path, repeatable")
    rec.add_argument("--force", action="store_true", help="overwrite an existing baseline")
    rec.set_defaults(func=cmd_record)

    ver = sub.add_parser("verify", help="recompute and compare against baseline, read-only")
    ver.add_argument("--asset", action="append", help="extra repo-relative path, repeatable")
    ver.set_defaults(func=cmd_verify)

    bak = sub.add_parser("backup", help="copy assets into Tools/out/backup and pin them in baseline")
    bak.add_argument("--asset", action="append", help="extra repo-relative path, repeatable")
    bak.set_defaults(func=cmd_backup)

    res = sub.add_parser("restore", help="copy pinned backups back and compare")
    res.add_argument("--asset", action="append", help="extra repo-relative path, repeatable")
    res.set_defaults(func=cmd_restore)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
