# -*- coding: utf-8 -*-
"""New-project static check. No PIE start/stop, no writes to assets."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "Content"
CONFIG_JSON = ROOT / "设计" / "GameConfig数值.json"
KEY_CHECKS = {
    "BaseXPToLevel": 5,
    "RunDuration": 480,
    "PlayerMaxHealth": 100,
    "bAutoWalkTest": False,
    "ProjectileRange": 1000,
}
REQUIRED_FOLDERS = [
    "Content/Game/Core",
    "Content/Game/Data",
    "Content/Game/Enemies",
    "Content/Game/Maps",
    "Content/Game/Player",
    "Content/Game/UI",
    "Content/Game/Weapons",
    "Content/Game/Pickups",
    "Content/Tests",
    "Tools",
    "设计",
]
FORBIDDEN_BYTE_STRINGS = [
    b"TestFunc",
    b"_TmpStructProbe",
    b"_TmpForceResave",
]
EXPECTED_ASSET_STEMS = [
    "BP_GameConfig",
    "S_UpgradeOption",
    "S_LevelUpView",
    "S_HUDView",
    "S_ResultView",
    "S_MenuView",
    "S_BossHPView",
    "GI_GameInstance",
    "AC_UIFlow",
    "BP_MenuGameMode",
    "BP_GameMode",
    "BP_PlayerController",
    "BP_WaveSpawner",
    "BP_SaveGame",
    "BP_PlayerCharacter",
    "BP_DummyEnemy",
    "BP_OpeningProjectile",
    "BP_XPGem",
    "L_MainMenu",
    "L_Arena",
]


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def main() -> int:
    failed = []
    passed = []

    for folder in REQUIRED_FOLDERS:
        p = ROOT / folder
        if p.is_dir():
            passed.append("folder " + folder)
        else:
            failed.append("missing folder " + folder)

    if not (ROOT / "ue课设新.uproject").is_file():
        failed.append("missing ue课设新.uproject")
    else:
        passed.append("uproject")

    if not CONFIG_JSON.is_file():
        failed.append("missing 设计/GameConfig数值.json")
        values = {}
    else:
        doc = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
        values = doc.get("values") or {}
        for key, expected in KEY_CHECKS.items():
            actual = values.get(key)
            if actual == expected:
                passed.append("config %s=%s" % (key, expected))
            else:
                failed.append("config %s expected %s got %s" % (key, expected, actual))
        count = len(values)
        if count >= 130:
            passed.append("config value count %d" % count)
        else:
            failed.append("config value count too small: %d" % count)

    leftover_hits = []
    game_assets = []
    if CONTENT.is_dir():
        for p in CONTENT.rglob("*"):
            if p.suffix.lower() in {".uasset", ".umap"}:
                game_assets.append(p)
                data = p.read_bytes()
                for needle in FORBIDDEN_BYTE_STRINGS:
                    if needle in data:
                        leftover_hits.append("%s contains %s" % (rel(p), needle.decode("ascii")))
    if leftover_hits:
        failed.extend(leftover_hits)
    else:
        passed.append("no TestFunc or tmp probe residue in Content")

    present_stems = {p.stem for p in game_assets}
    missing = [name for name in EXPECTED_ASSET_STEMS if name not in present_stems]
    if missing:
        failed.append("architecture assets not created yet: " + ", ".join(missing))
    else:
        passed.append("architecture asset files present")

    print("check_cleanup")
    for line in passed:
        print("PASS", line)
    for line in failed:
        print("FAIL", line)
    print("RESULT", "FAIL" if failed else "PASS", "pass=%d fail=%d" % (len(passed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
