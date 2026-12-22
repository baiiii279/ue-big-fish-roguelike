# -*- coding: utf-8 -*-
"""New-project static check. No PIE start/stop, no writes to assets."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "Content"
CONFIG_JSON = ROOT / "设计" / "GameConfig数值.json"
ARENA_MAP = CONTENT / "Game" / "Maps" / "L_Arena.umap"
# ADR-0009: the arena must not carry a placed enemy instance. Instance names look
# like BP_Enemy_Boss_C_0; a bare class reference (BP_Enemy_Boss) is not a placement.
PLACED_ENEMY_RE = re.compile(rb"BP_Enemy_Boss_C_\d+", re.IGNORECASE)
# A real UE package starts and ends with the same magic. Together with a size
# floor this keeps an emptied, truncated or LFS-pointer copy from passing.
MAP_MAGIC = b"\xc1\x83\x2a\x9e"
# 下限只负责拦截断与 LFS 指针，不衡量地图大小。
MAP_MIN_SIZE = 20000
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
    "Content/Game/Characters",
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


def arena_problems(path: Path) -> list[str]:
    """ADR-0009 + package integrity for the arena map.

    Callers pass the map explicitly. main() always passes the real arena, so the
    gate has no way to be pointed at another file.
    """
    name = rel(path)
    if path.is_symlink():
        return ["ADR-0009: %s 是符号链接，地图被换成链接（指向 %s）" % (name, path.resolve())]
    if not path.is_file():
        return ["missing %s" % name]

    data = path.read_bytes()
    problems: list[str] = []
    if len(data) < MAP_MIN_SIZE:
        problems.append(
            "ADR-0009: %s 只有 %d 字节，小于地图下限 %d" % (name, len(data), MAP_MIN_SIZE)
        )
    if len(data) < 8:
        problems.append("ADR-0009: %s 太短，读不出包魔数" % name)
    else:
        if data[:4] != MAP_MAGIC:
            problems.append(
                "ADR-0009: %s 头部魔数 %s，不是 UE 包 %s"
                % (name, data[:4].hex(), MAP_MAGIC.hex())
            )
        if data[-4:] != MAP_MAGIC:
            problems.append(
                "ADR-0009: %s 尾部魔数 %s，不是 UE 包 %s"
                % (name, data[-4:].hex(), MAP_MAGIC.hex())
            )
    for m in PLACED_ENEMY_RE.finditer(data):
        problems.append(
            "ADR-0009: %s has placed enemy instance %s at byte offset %d"
            % (name, m.group().decode("ascii", "replace"), m.start())
        )
    return problems


# Modules that run something on import. Empty today: every Tools script guards its
# work behind __name__ == "__main__". Add a name here only with the reason.
IMPORT_SKIP: dict[str, str] = {"ue_player_uv_extract": "UE 编辑器内 -ExecutePythonScript/remote execution 脚本，顶层 import unreal"}


def import_problems() -> tuple[list[str], list[str]]:
    """Import every Tools/*.py in a child process; a broken import must not ship."""
    tools = ROOT / "Tools"
    passed: list[str] = []
    failed: list[str] = []
    for path in sorted(tools.glob("*.py")):
        module = path.stem
        if module in IMPORT_SKIP:
            continue
        try:
            proc = subprocess.run(
                [sys.executable, "-c", "import %s" % module],
                cwd=str(tools),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            failed.append("%s import 起不来：%s" % (module, str(exc)[:160]))
            continue
        if proc.returncode == 0:
            passed.append(module)
            continue
        lines = [ln for ln in (proc.stderr or "").splitlines() if ln.strip()]
        if lines:
            head = lines[0][:200]
            tail = " | ".join(ln.strip() for ln in lines[-5:])
            detail = "第一行：%s ；最后 5 行：%s" % (head, tail[:600])
        else:
            detail = "exit %d（没有 stderr）" % proc.returncode
        failed.append("%s import 失败：%s" % (module, detail))
    return passed, failed


def main() -> int:
    failed = []
    passed = []

    for folder in REQUIRED_FOLDERS:
        p = ROOT / folder
        if p.is_dir():
            passed.append("folder " + folder)
        else:
            failed.append("missing folder " + folder)

    if not sorted(ROOT.glob("*.uproject")):
        failed.append("missing *.uproject")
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

    adr_problems = arena_problems(ARENA_MAP)
    if adr_problems:
        failed.extend(adr_problems)
    else:
        passed.append("ADR-0009 no placed enemy instance in %s" % rel(ARENA_MAP))

    imported, import_bad = import_problems()
    if import_bad:
        failed.extend(import_bad)
    else:
        passed.append("%d 个 Tools 模块 import 通过" % len(imported))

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
