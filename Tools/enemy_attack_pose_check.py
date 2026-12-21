from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp"
PURE_H = ROOT / "Source" / "BigFishRoguelike" / "Private" / "EnemyAttackPose.h"


def block(text: str, marker: str) -> str:
    start = text.find(marker)
    if start < 0:
        return ""
    brace = text.find("{", start)
    if brace < 0:
        return ""
    depth = 0
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def main() -> int:
    problems: list[str] = []
    cpp = RUN_CPP.read_text(encoding="utf-8")
    pure = PURE_H.read_text(encoding="utf-8") if PURE_H.is_file() else ""
    if "EvaluateEnemyAttackPose" not in pure:
        problems.append("missing pure pose evaluator header")
    if '#include "EnemyAttackPose.h"' not in cpp:
        problems.append("BigFishRunLibrary.cpp does not include EnemyAttackPose.h")

    anim = block(cpp, "void TickEnemyAnim(")
    anim_flat = flat(anim)
    if "DeltaSeconds *= 2.0; AdvanceEnemyAttackPose(Enemy, DeltaSeconds);" not in anim_flat:
        problems.append("timed attack pause must advance only on the existing doubled animation cadence")
    if "Body->SetRelativeLocation_Direct(FVector(0.0, 0.0, Bob + AttackPose.LocationZ));" not in anim_flat:
        problems.append("attack Z offset is not added to the existing bob")
    if "Body->SetRelativeRotation_Direct(FRotator(Pitch + AttackPose.Pitch, Yaw + AttackPose.Yaw, Roll + AttackPose.Roll));" not in anim_flat:
        problems.append("attack rotation is not added to the existing pose")
    if "FVector(1.0 + Grow, 1.0 + Grow, 1.0 - Squash)" not in anim_flat or "SetRelativeScale3D_Direct(HitState->BaseScale)" not in anim_flat:
        problems.append("existing hit squash and base scale restore were changed")
    if "AttackPose.Scale" in anim:
        problems.append("attack pose must not write scale")

    for name, marker in (
        ("clear", "void ClearEnemyAttackPose("),
        ("sync", "void SyncEnemyAttackPose("),
        ("trigger", "void TriggerEnemyAttackPose("),
        ("drive", "void DriveTimedEnemyAttackPose("),
        ("advance", "void AdvanceEnemyAttackPose("),
        ("current", "FEnemyAttackPoseSample CurrentEnemyAttackPose("),
        ("sweep", "void SweepDestroyedEnemyAttackPoses("),
    ):
        if not block(cpp, marker):
            problems.append("missing attack pose helper: " + name)
    for marker in ("void SyncEnemyAttackPose(", "void TriggerEnemyAttackPose("):
        if "SetRelativeScale3D" in block(cpp, marker) or "SetMaterial(" in block(cpp, marker):
            problems.append("attack pose state must leave scale and material to the hit layer")

    restore = block(cpp, "void RestoreHitFlash(")
    flash = block(cpp, "void UBigFishRunLibrary::BeginEnemyHitFlash(")
    if "Body->SetMaterial(0, Original);" not in restore or "Body->SetMaterial(0, Flash);" not in flash:
        problems.append("hit flash material replacement or restore chain is missing")
    if "Body->GetMaterial(0)" not in flash:
        problems.append("hit flash no longer saves the original material from slot 0")

    style = block(cpp, "EEnemyAttackPoseStyle GptAttackPoseStyle(")
    for phase in ("FanWindup", "ChargeWindup", "SummonWindup", "Charging", "FanRecover", "ChargeRecover", "SummonRecover"):
        if "EGptSkillPhase::" + phase not in style:
            problems.append("GPT attack style missing phase: " + phase)
    if flat(style).count("return EEnemyAttackPoseStyle::Cast;") != 1 or flat(style).count("return EEnemyAttackPoseStyle::Lunge;") != 1 or flat(style).count("return EEnemyAttackPoseStyle::Contact;") != 1:
        problems.append("GPT phase style mapping is not grouped as windup cast, charging lunge, recover follow-through")

    tick = block(cpp, "void UBigFishRunLibrary::TickEnemy(")
    tick_flat = flat(tick)
    if "TickGptSkillState(Enemy, GameMode, World, Player, *Info, DeltaSeconds)" not in tick:
        problems.append("GPT skill state hook is missing from TickEnemy")
    sync_call = "SyncEnemyAttackPose(Enemy, GptAttackPoseStyle(BossPhase), SkillState->PhaseRemaining, SkillState->PhaseDuration);"
    if sync_call not in tick_flat:
        problems.append("GPT active phase does not sync attack pose from skill state")
    if "if (BossPhase == EGptSkillPhase::Idle) { ClearEnemyAttackPose(Enemy); }" not in tick_flat:
        problems.append("GPT idle does not clear attack pose")
    if "EndGptSkillState(AActor* Enemy)" not in cpp or "ClearEnemyAttackPose(Enemy);" not in block(cpp, "void EndGptSkillState("):
        problems.append("GPT death cleanup does not clear attack pose")
    if "SweepDestroyedEnemyAttackPoses();" not in tick:
        problems.append("dead actor attack pose sweep is missing")

    grok_gate = "const bool bChargeActive = bMoving && BaseMoveSpeed > 0.0 && ChargeSpeed > BaseMoveSpeed && Speed > BaseMoveSpeed;"
    grok_drive = "DriveTimedEnemyAttackPose(Enemy, bChargeActive, EEnemyAttackPoseStyle::Lunge, Info->ChargeDuration.Get(Enemy));"
    if grok_gate not in tick_flat or grok_drive not in tick_flat:
        problems.append("Grok elite charge window is not wired to the lunge pose")
    if "Info.ChargeSpeed.Resolve(Class, TEXT(\"ChargeSpeed\"));" not in cpp or "Info.MoveSpeed.Resolve(Class, TEXT(\"MoveSpeed\"));" not in cpp:
        problems.append("Grok charge pose does not use cached reflected speed fields")

    contact = block(cpp, "bool ApplyGenericEnemyContact(")
    contact_flat = flat(contact)
    if "bool bApplied = false;" not in contact_flat or "CallApplyPlayerDamage(GameMode, ContactDamage); bApplied = true;" not in contact_flat or "return bApplied;" not in contact_flat:
        problems.append("contact pose trigger does not prove that contact damage was actually applied")
    glm_gate = "if (bContactAttack && !bFinalBoss && Info->MidBossProperty && Info->MidBossProperty->GetPropertyValue_InContainer(Enemy))"
    glm_trigger = "TriggerEnemyAttackPose(Enemy, EEnemyAttackPoseStyle::Contact, ContactAttackPoseDuration);"
    if glm_gate not in tick_flat or glm_trigger not in tick_flat:
        problems.append("GLM contact attack is not wired to the contact pose")
    if 'Info.MidBossProperty = FindFProperty<FBoolProperty>(Class, TEXT("bMidBoss"));' not in cpp:
        problems.append("GLM bMidBoss flag is not cached by reflection")

    print("ENEMY_ATTACK_POSE_CHECK hooks=3 problems=%d" % len(problems), flush=True)
    for item in problems:
        print(" - " + item, flush=True)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
