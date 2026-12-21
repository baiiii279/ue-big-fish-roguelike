# -*- coding: utf-8 -*-
"""Offline contract check for the #123 GPT boss skills. Reads source only."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Source" / "BigFishRoguelike"
RUN_CPP = SRC / "Private" / "BigFishRunLibrary.cpp"
RUN_H = SRC / "Public" / "BigFishRunLibrary.h"
PROJECTILE_H = SRC / "Public" / "BigFishEnemyProjectile.h"
PROJECTILE_CPP = SRC / "Private" / "BigFishEnemyProjectile.cpp"
WARNING_H = SRC / "Public" / "BigFishGptSkillWarning.h"
WARNING_CPP = SRC / "Private" / "BigFishGptSkillWarning.cpp"

MODEL_FIELDS = (
    "GptFanVolley",
    "GptFanCooldown",
    "GptFanDamage",
    "GptFanWindup",
    "GptChargeCooldown",
    "GptChargeDamage",
    "GptChargeSpeed",
    "GptChargeWindup",
    "GptChargeDuration",
    "GptSummonCooldown",
    "GptSummonCount",
    "GptSummonTotal",
    "GptSummonHealth",
    "GptEnrageHealthRatio",
    "GptEnrageCooldownScale",
)
EXTRA_DOUBLE_FIELDS = (
    "GptFanSpreadDeg",
    "GptFanProjectileSpeed",
    "GptFanProjectileRange",
    "GptFanProjectileRadius",
    "GptSkillRecover",
    "GptSummonWindup",
    "GptSummonRadius",
)
EXTRA_CLASS_FIELDS = (
    "GptFanProjectileClass",
    "GptSummonEnemyClass",
    "GptWarningActorClass",
)
INT_FIELDS = ("GptFanVolley", "GptSummonCount", "GptSummonTotal")
DOUBLE_FIELDS = tuple(f for f in MODEL_FIELDS if f not in INT_FIELDS) + EXTRA_DOUBLE_FIELDS


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def block(text: str, marker: str) -> str:
    start = text.find(marker)
    if start < 0:
        return ""
    brace = text.find("{", start)
    if brace < 0:
        return ""
    depth = 0
    for idx in range(brace, len(text)):
        if text[idx] == "{":
            depth += 1
        elif text[idx] == "}":
            depth -= 1
            if depth == 0:
                return text[brace:idx + 1]
    return ""


def skill_section(run_cpp: str) -> str:
    start = run_cpp.find("enum class EGptSkillPhase")
    end = run_cpp.find("void UBigFishRunLibrary::TickEnemy(")
    return run_cpp[start:end] if start >= 0 and end > start else ""


def main() -> int:
    problems: list[str] = []
    run_cpp = read(RUN_CPP)
    run_h = read(RUN_H)
    projectile_h = read(PROJECTILE_H)
    projectile_cpp = read(PROJECTILE_CPP)
    warning_h = read(WARNING_H)
    warning_cpp = read(WARNING_CPP)

    for path in (RUN_CPP, RUN_H, PROJECTILE_H, PROJECTILE_CPP, WARNING_H, WARNING_CPP):
        if not path.is_file():
            problems.append("missing source: %s" % path.relative_to(ROOT))

    tick = block(run_cpp, "void UBigFishRunLibrary::TickEnemy(")
    tick_flat = flat(tick)
    gate_at = tick_flat.find("if (IsCombatBlocked(Enemy)) { return; }")
    skill_at = tick_flat.find("TickGptSkillState(")
    if gate_at < 0:
        problems.append("TickEnemy lost the IsCombatBlocked(Enemy) early return")
    if skill_at < 0:
        problems.append("TickEnemy never advances the GPT skill state")
    if gate_at >= 0 and skill_at >= 0 and skill_at < gate_at:
        problems.append("GPT skill state advances before the combat gate")
    if "if (bFinalBoss)" not in tick_flat or "Info->FinalBossProperty->GetPropertyValue_InContainer(Enemy)" not in tick_flat:
        problems.append("TickGptSkillState is not gated on the cached reflected bFinalBoss flag")
    if "SweepGptSkillStates();" not in tick_flat:
        problems.append("TickEnemy does not clean up dead boss skill states")
    if "if (BossPhase != EGptSkillPhase::Idle)" not in tick_flat:
        problems.append("active boss skill phases do not bypass normal chase logic")
    if "ApplyGenericEnemyContact(" not in tick_flat:
        problems.append("generic contact damage is not applied through the shared helper")
    if "ClampEnemyToArena(" not in tick_flat:
        problems.append("arena clamp is not shared with the skill branch")

    if "static TMap<TWeakObjectPtr<AActor>, FGptSkillState>" not in flat(skill_section(run_cpp)):
        problems.append("GPT skill state is not stored in a TMap keyed by actor weak pointer")
    if "struct FGptSkillState" not in skill_section(run_cpp):
        problems.append("missing FGptSkillState definition")

    section = skill_section(run_cpp)
    for field in DOUBLE_FIELDS:
        if not re.search(r"ReadGptDouble\(ConfigCDO, TEXT\(\"%s\"\)" % re.escape(field), section):
            problems.append("config double not read by reflection: %s" % field)
    for field in INT_FIELDS:
        if not re.search(r"ReadGptInt\(ConfigCDO, TEXT\(\"%s\"\)" % re.escape(field), section):
            problems.append("config int not read by reflection: %s" % field)
    for field in EXTRA_CLASS_FIELDS:
        if not re.search(r"ReadGptClass\(ConfigCDO, TEXT\(\"%s\"\)" % re.escape(field), section):
            problems.append("config class not read by reflection: %s" % field)
    if "UE_LOG(LogTemp, Error, TEXT(\"GPT_SKILL" not in section:
        problems.append("missing-field warnings are not logged at Error level")
    if "Cfg.bFanValid = bFanOk;" not in section or "Cfg.bChargeValid = bChargeOk;" not in section or "Cfg.bSummonValid = bSummonOk;" not in section:
        problems.append("missing config fields do not disable the affected skill")

    class_reader = flat(block(section, "UClass* ReadGptClass("))
    class_at = class_reader.find("FindFProperty<FClassProperty>")
    soft_class_at = class_reader.find("FindFProperty<FSoftClassProperty>")
    object_at = class_reader.find("FindFProperty<FObjectPropertyBase>")
    if class_at < 0 or soft_class_at < 0 or object_at < 0:
        problems.append("ReadGptClass must keep FClassProperty, FSoftClassProperty and an FObjectPropertyBase fallback")
    elif not (class_at < soft_class_at < object_at):
        problems.append("ReadGptClass fallback order must be FClassProperty, FSoftClassProperty, FObjectPropertyBase")
    if "Cast<UClass>(Object)" not in class_reader or "Object->GetClass()" not in class_reader:
        problems.append("ReadGptClass object fallback must accept UClass objects and otherwise use Object->GetClass()")

    for forbidden in ("GetTimeSeconds", "SetTimer", "FTimerHandle", "InitialLifeSpan", "FPlatformTime", "GetGameTimeSinceCreation"):
        if forbidden in section:
            problems.append("skill timing must not use world clock or engine timers: %s" % forbidden)
    for notify in ("NotifyGPTSpawned", "NotifyGPTHealth", "NotifyGPTDefeated"):
        if notify in section:
            problems.append("boss skill section must not touch the boss HP or kill chain directly: %s" % notify)
    if "CallApplyPlayerDamage(GameMode, State.ChargeDamage)" not in section:
        problems.append("charge damage does not route through the existing ApplyPlayerDamage bridge")

    if "bEnraged = true" not in flat(section) or "EnrageRate = 1.0 /" not in section:
        problems.append("enrage latch or cooldown rate is missing")
    if "FVector::Dist" not in section or "Rate" not in section:
        problems.append("charge displacement or scaled cooldown step is missing")
    if "bChargeHit" not in section:
        problems.append("charge single-hit latch is missing")
    if "SummonTotal" not in section or "SummonedTotal" not in section:
        problems.append("summon cap is missing")

    if "class BIGFISHROGUELIKE_API ABigFishGptSkillWarning" not in warning_h:
        problems.append("warning actor header does not expose the readable-warning interface")
    if "OnGptWarningStarted" not in warning_h or "OnGptWarningUpdated" not in warning_h or "OnGptWarningEnded" not in warning_h:
        problems.append("warning actor has no presentation events for the editor-owned asset")
    warning_ctor = block(warning_cpp, "ABigFishGptSkillWarning::ABigFishGptSkillWarning(")
    if "PrimaryActorTick.bCanEverTick = false;" not in warning_ctor:
        problems.append("warning actor must not tick on world time")
    if "OnGptWarningEnded();" not in warning_cpp or "Destroy();" not in warning_cpp:
        problems.append("warning actor cannot finish and clean itself up")

    if "class BIGFISHROGUELIKE_API ABigFishEnemyProjectile" not in projectile_h:
        problems.append("missing native enemy projectile actor")
    proj_tick = block(projectile_cpp, "void ABigFishEnemyProjectile::Tick(")
    proj_flat = flat(proj_tick)
    blocked_at = proj_flat.find("if (UBigFishRunLibrary::IsCombatBlocked(this)) { return; }")
    move_at = proj_flat.find("SetActorLocation(")
    if blocked_at < 0:
        problems.append("enemy projectile does not freeze behind the combat gate")
    if blocked_at >= 0 and move_at >= 0 and move_at < blocked_at:
        problems.append("enemy projectile moves before the combat gate check")
    if "ApplyPlayerDamageFromWorld(this, Damage)" not in proj_tick:
        problems.append("enemy projectile hit does not route through ApplyPlayerDamage")
    if "Destroy();" not in proj_tick or "MaxRange" not in proj_tick:
        problems.append("enemy projectile has no single-hit or max-range cleanup")
    if "HitRadius" not in projectile_h or "Traveled" not in projectile_h:
        problems.append("enemy projectile does not expose config-driven hit and range state")
    if "static void ApplyPlayerDamageFromWorld(UObject* WorldContextObject, double Damage);" not in flat(run_h):
        problems.append("run library has no shared player-damage bridge for the enemy projectile")

    problems = list(dict.fromkeys(problems))
    print("GPT_SKILL_CHECK fields=%d problems=%d" % (len(DOUBLE_FIELDS) + len(INT_FIELDS) + len(EXTRA_CLASS_FIELDS), len(problems)), flush=True)
    for item in problems:
        print(" - " + item, flush=True)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
