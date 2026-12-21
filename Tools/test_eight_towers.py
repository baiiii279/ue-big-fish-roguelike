# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "Tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import balance_model as B
import minimap_check as M
from formal_defaults import FORMAL_CFG

SRC = ROOT / "Source" / "BigFishRoguelike" / "Private"
PUB = ROOT / "Source" / "BigFishRoguelike" / "Public"
RUN_CPP_PATH = SRC / "BigFishRunLibrary.cpp"
RUN_H_PATH = PUB / "BigFishRunLibrary.h"
STATE_H_PATH = PUB / "BigFishRunUpgradeState.h"
TOWER_CPP_PATH = SRC / "BigFishTargetTower.cpp"
WEAPON_H_PATH = PUB / "BigFishWeaponLibrary.h"
WEAPON_CPP_PATH = SRC / "BigFishWeaponLibrary.cpp"
MINIMAP_H_PATH = PUB / "BigFishMinimap.h"
MINIMAP_CPP_PATH = SRC / "BigFishMinimap.cpp"
PROJECTION_H_PATH = PUB / "BigFishMinimapProjection.h"
PLACEMENT_H_PATH = PUB / "BigFishTowerPlacement.h"
OFFLINE = TOOLS / "offline"

RUN_CPP = RUN_CPP_PATH.read_text(encoding="utf-8")
RUN_H = RUN_H_PATH.read_text(encoding="utf-8")
STATE_H = STATE_H_PATH.read_text(encoding="utf-8")
TOWER_CPP = TOWER_CPP_PATH.read_text(encoding="utf-8")
WEAPON_H = WEAPON_H_PATH.read_text(encoding="utf-8")
WEAPON_CPP = WEAPON_CPP_PATH.read_text(encoding="utf-8")
MINIMAP_H = MINIMAP_H_PATH.read_text(encoding="utf-8")
MINIMAP_CPP = MINIMAP_CPP_PATH.read_text(encoding="utf-8")


def cut(text: str, start: str, end: str | None = None) -> str:
    begin = text.find(start)
    if begin < 0:
        return ""
    if end is None:
        return text[begin:]
    finish = text.find(end, begin + len(start))
    return text[begin:finish] if finish >= 0 else text[begin:]


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def find_vcvars() -> str | None:
    candidates = []
    env_path = os.environ.get("BIGFISH_VCVARS64")
    if env_path:
        candidates.append(Path(env_path))
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.is_file():
        try:
            result = subprocess.run(
                [str(vswhere), "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                capture_output=True, text=True, timeout=20,
            )
            for line in result.stdout.splitlines():
                if line.strip():
                    candidates.append(Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat")
        except Exception:
            pass
    for base in (r"C:\Program Files\Microsoft Visual Studio", r"C:\Program Files (x86)\Microsoft Visual Studio", r"D:\VS2022BuildTools"):
        root = Path(base)
        if root.is_dir():
            candidates.extend(root.glob("**/VC/Auxiliary/Build/vcvars64.bat"))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def run_offline_cpp(source_name: str) -> tuple[bool, bool, str]:
    source = OFFLINE / source_name
    vcvars = find_vcvars()
    cl = shutil.which("cl")
    if not source.is_file():
        return False, True, "缺 " + str(source)
    if not vcvars and not cl:
        return True, False, "SKIP 未找到 MSVC"
    with tempfile.TemporaryDirectory(prefix="bigfish_offline_") as temp_name:
        temp = Path(temp_name)
        exe = temp / (source.stem + ".exe")
        compile_line = 'cl /nologo /std:c++17 /EHsc /W4 /I "%s" "%s" /Fe:"%s"' % (PUB, source, exe)
        if vcvars:
            bat = temp / "run.bat"
            bat.write_text("@echo off\r\ncall \"%s\" >nul\r\n%s\r\nif errorlevel 1 exit /b 1\r\n\"%s\"\r\n" % (vcvars, compile_line, exe), encoding="ascii", errors="replace")
            command = ["cmd.exe", "/d", "/c", str(bat)]
        else:
            command = compile_line + ' && "' + str(exe) + '"'
            command = ["cmd.exe", "/d", "/c", command]
        try:
            result = subprocess.run(command, cwd=str(temp), capture_output=True, text=True, errors="replace", timeout=180)
        except Exception as exc:
            return False, True, "C++ 离线测试启动失败：%s" % str(exc)[:200]
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0:
            return False, True, "C++ 离线测试失败 rc=%d\n%s" % (result.returncode, output[-1500:])
        return True, True, output.strip()


def main() -> int:
    passed = 0
    problems: list[str] = []

    def check(ok: bool, label: str) -> None:
        nonlocal passed
        if ok:
            passed += 1
            print("PASS " + label)
        else:
            problems.append(label)
            print("FAIL " + label)

    baseline = B.load_baseline()
    config = B.load_config(baseline)
    times = B.tower_spawn_times(config)
    check(times == [45.0, 120.0, 195.0, 270.0, 345.0, 420.0, 495.0, 570.0],
          "8 tower times derived from First + index * Interval: %s" % times)
    check(int(config["TowerCount"]) == 8 and abs(times[-1] - 570.0) <= 1e-9,
          "model baseline TowerCount=8 and last tower at 9:30")
    check(abs(float(config["FinalBossSpawnTime"]) - 720.0) <= 1e-9,
          "model baseline FinalBossSpawnTime=720 (12:00 clear time)")
    check(int(config["TowerCount"]) == len(times), "schedule has one time per tower")
    check(times[-1] + float(config["TowerSpawnInterval"]) == 645.0,
          "ninth slot would be 10:45, before 12:00 clear")

    for key, want in (
        ("TowerCount", 8),
        ("TowerFirstSpawnTime", 45.0),
        ("TowerSpawnInterval", 75.0),
        ("TowerPlayerMinDistance", 600.0),
        ("TowerEdgeMargin", 300.0),
        ("TowerSpacingMin", 400.0),
        ("TowerHitRadius", 120.0),
        ("TowerRandomSeed", 0),
    ):
        got = FORMAL_CFG.get(key)
        check(got == want, "FORMAL_CFG %s=%s" % (key, want))
    check(float(FORMAL_CFG.get("FinalBossSpawnTime", 0.0)) >= times[-1],
          "FORMAL_CFG boss time covers the tower schedule")
    if abs(float(FORMAL_CFG.get("FinalBossSpawnTime", 0.0)) - 720.0) > 1e-9:
        print("NOTE 本分支未合 #117：FORMAL_CFG.FinalBossSpawnTime=%s；合入 #117 的 720 后清场即 12:00"
              % FORMAL_CFG.get("FinalBossSpawnTime"))

    check("#include \"BigFishTowerPlacement.h\"" in RUN_CPP, "RunLibrary includes pure tower placement header")
    timeline = cut(RUN_CPP, "bool UBigFishRunLibrary::TickTowerTimeline(", "\nFText UBigFishRunLibrary::FormatTowerProgress")
    check(bool(timeline), "TickTowerTimeline body found")
    timeline_flat = flat(timeline)
    for token in (
        "IsCombatBlocked(World)",
        "TowerFirstSpawnTime",
        "TowerSpawnInterval",
        "FinalBossSpawnTime",
        "TowerMaxHealth",
        "TowerHitRadius",
        "TowerPlayerMinDistance",
        "TowerEdgeMargin",
        "TowerSpacingMin",
        "TowerCount",
        "TowerRandomSeed",
        "TowerRunSeed",
        "TowerClass",
        "AArenaWallSkin::HalfExtent",
        "SpawnActorDeferred",
        "InitializeTower",
        "BigFishTowerPlacement::FindLocation(",
        "ExistingPositions",
        "while (State->TowerSpawned < TowerCount)",
        "TowerFirstSpawnTime + State->TowerSpawned * TowerSpawnInterval",
        "Elapsed < NextSpawnTime",
        "Tower->TowerIndex = State->TowerSpawned;",
        "State->TowerSpawned += 1;",
        "Elapsed >= FinalBossSpawnTime",
        "State->bTowersCleared",
        "State->bTowersCleared = true;",
        "ClearWithoutReward()",
    ):
        check(token in timeline_flat, "TickTowerTimeline contains %s" % token)
    check("TowerSpawned > 0" not in timeline_flat and "TowerSpawned = 1;" not in timeline_flat,
          "timeline no longer stops after the first tower")
    check(timeline_flat.find("IsCombatBlocked(World)") < timeline_flat.find("Elapsed >= FinalBossSpawnTime"),
          "combat gate runs before clear/spawn")
    clear_block = cut(timeline, "if (Elapsed >= FinalBossSpawnTime)", "double TowerFirstSpawnTime")
    check(bool(clear_block), "clear block found")
    check("ClearWithoutReward()" in clear_block and "bTowersCleared = true;" in clear_block,
          "clear marks once and calls ClearWithoutReward")
    for forbidden in ("NotifyTowerDefeated", "TowerDefeated", "BeginTowerReward", "AddScore", "RunGold", "Kills", "XP"):
        check(forbidden not in timeline_flat, "timeline/clear does not touch %s" % forbidden)
    for forbidden in ("SetTimer", "GetTimeSeconds", "LifeSpan", "FRandomStream"):
        check(forbidden not in timeline_flat, "timeline does not use %s" % forbidden)
    check(clear_block.find("ClearWithoutReward()") >= 0 and "ClearWithoutReward()" in clear_block[:clear_block.find("bTowersCleared = true;") + 64],
          "clear executes before the cleared flag is written")
    check("bTowersCleared" in STATE_H and "TowerRunSeed" in STATE_H, "subsystem holds cleared flag and per-run seed")

    check("FormatTowerProgress" in RUN_H and "FText FormatTowerProgress(int32 Defeated, int32 Total);" in RUN_H,
          "RunLibrary exposes FText FormatTowerProgress")
    format_body = cut(RUN_CPP, "FText UBigFishRunLibrary::FormatTowerProgress(", "\nbool UBigFishRunLibrary::IsPauseToggleKey")
    check("塔 %d/%d" in format_body and "FText::FromString" in format_body and "FString::Printf" in format_body,
          "FormatTowerProgress formats 塔 x/y in C++")
    check("FMath::Max(0, Total)" in format_body and "FMath::Clamp(Defeated, 0, SafeTotal)" in format_body,
          "FormatTowerProgress guards negative and overrun counts")
    check("GetTowerTotalCount" in WEAPON_H and "GetTowerTotalCount" in WEAPON_CPP,
          "WeaponLibrary exposes HUD total getter")
    total_body = cut(WEAPON_CPP, "int32 UBigFishWeaponLibrary::GetTowerTotalCount(", "\nbool UBigFishWeaponLibrary::FillTowerBuffOptions")
    check("TowerCount" in total_body and "ReadConfigCDO" in total_body, "GetTowerTotalCount reads formal TowerCount from config")

    enum_match = re.search(r"enum class EMinimapMarkerKind\s*:\s*uint8\s*\{(.*?)\};", MINIMAP_H, re.S)
    kinds = re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", enum_match.group(1)) if enum_match else []
    check(kinds == ["Player", "Normal", "Elite", "Boss", "Tower"], "minimap enum appends Tower after existing four kinds: %s" % kinds)
    check("FVector2D MapPosition" in MINIMAP_H and "double CameraYaw = 0.0;" in MINIMAP_H,
          "minimap marker carries MapPosition and view carries CameraYaw")
    check("ProjectWorldToMap" in MINIMAP_H and "BigFishMinimapProjection.h" in MINIMAP_CPP
          and "Camera/CameraComponent.h" in MINIMAP_CPP,
          "minimap uses pure projection header and camera component")
    snapshot = cut(MINIMAP_CPP, "FMinimapView UBigFishMinimapLibrary::BuildMinimapSnapshot(")
    snapshot_flat = flat(snapshot)
    for token in (
        "FindComponentByClass<UCameraComponent>()",
        "Camera->GetComponentRotation().Yaw",
        "BigFishMinimapProjection::ProjectWorldToMap(Location.X, Location.Y, View.CameraYaw, MinimapHalfExtent)",
        "Marker.WorldPosition = FVector2D(Location.X, Location.Y)",
        "Marker.MapPosition = FVector2D(MapPosition.X, MapPosition.Y)",
        "ActorHasTag(TowerTag)",
        "AddMarker(Actor, EMinimapMarkerKind::Tower);",
        "else if (Actor->ActorHasTag(EnemyTag))",
        "AddMarker(Actor, ClassifyEnemy(Actor));",
    ):
        check(token in snapshot_flat, "snapshot contains %s" % token)
    check(snapshot_flat.find("ActorHasTag(TowerTag)") < snapshot_flat.find("ClassifyEnemy(Actor)"),
          "tower tag branch is evaluated before enemy classification")
    tower_branch_start = snapshot_flat.find("if (Actor->ActorHasTag(TowerTag))")
    tower_branch_end = snapshot_flat.find("else if", tower_branch_start)
    tower_branch = snapshot_flat[tower_branch_start:tower_branch_end] if tower_branch_end > tower_branch_start else ""
    check("ClassifyEnemy" not in tower_branch and "EMinimapMarkerKind::Tower" in tower_branch,
          "tower marker branch never calls ClassifyEnemy")

    paint = cut(MINIMAP_CPP, "int32 UMinimapWidget::NativePaint(", "\nFMinimapView UBigFishMinimapLibrary::BuildMinimapSnapshot")
    check(bool(paint) and "Marker.MapPosition" in paint and "Marker.WorldPosition" not in paint,
          "NativePaint draws only normalized MapPosition")
    check(re.search(r'TEXT\s*\(\s*"N"\s*\)', paint) is None, "misleading fixed N label is removed")
    check("EMinimapMarkerKind::Tower" in paint, "NativePaint draws distinct Tower marker")
    check("TowerColor" in paint and "DiamondAngle" in paint, "Tower marker has its own bright color and shape")
    check(PROJECTION_H_PATH.is_file() and PLACEMENT_H_PATH.is_file(), "pure projection and placement headers exist")
    projection_header = PROJECTION_H_PATH.read_text(encoding="utf-8") if PROJECTION_H_PATH.is_file() else ""
    for token in ("std::cos", "std::sin", "RightX = -ForwardY", "RightY = ForwardX", "0.5 + Right / (2.0 * SafeExtent)", "0.5 - Forward / (2.0 * SafeExtent)"):
        check(token in projection_header, "projection pure function contains %s" % token)
    placement_header = PLACEMENT_H_PATH.read_text(encoding="utf-8") if PLACEMENT_H_PATH.is_file() else ""
    for token in ("0x9E3779B9u", "196314165u", "907633515u", "Attempt < 64", "MinSpacing", "PlayerMinDistance", "GridCount"):
        check(token in placement_header, "placement pure function contains %s" % token)

    cases = M.red_cases()
    bad_cases = [c for c in cases if not c["red"] or (c.get("expected_red", True) is False and c["problems"])]
    check(not bad_cases, "minimap static red/green cases all behave (%d cases)" % len(cases))
    for case in bad_cases:
        print("  RED_CASE " + str(case))

    for source_name in ("minimap_projection_test.cpp", "tower_placement_test.cpp"):
        ok, ran, output = run_offline_cpp(source_name)
        if not ran:
            print("SKIP offline C++ %s: %s" % (source_name, output))
            continue
        check(ok, "offline C++ %s" % source_name)
        for line in output.splitlines():
            if line.startswith(("PASS", "FAIL", "TOWER_POSITIONS", "MINIMAP_PROJECTION", "TOWER_PLACEMENT")):
                print("  " + line)

    print("EIGHT_TOWERS %d PASS / %d FAIL" % (passed, len(problems)))
    for problem in problems:
        print("PROBLEM " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
