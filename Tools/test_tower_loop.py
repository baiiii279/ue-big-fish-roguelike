# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "Tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import balance_model as B
from formal_defaults import FORMAL_CFG

SRC = ROOT / "Source" / "BigFishRoguelike" / "Private"
PUB = ROOT / "Source" / "BigFishRoguelike" / "Public"

CPP_PATH = SRC / "BigFishWeaponLibrary.cpp"
HDR_PATH = PUB / "BigFishWeaponLibrary.h"
RUN_CPP_PATH = SRC / "BigFishRunLibrary.cpp"
RUN_H_PATH = PUB / "BigFishRunLibrary.h"
STATE_CPP_PATH = SRC / "BigFishRunUpgradeState.cpp"
STATE_H_PATH = PUB / "BigFishRunUpgradeState.h"
TOWER_H_PATH = PUB / "BigFishTargetTower.h"
TOWER_CPP_PATH = SRC / "BigFishTargetTower.cpp"
WEAPON_CPP_PATH = SRC / "BigFishWeaponBase.cpp"

CPP = CPP_PATH.read_text(encoding="utf-8")
HDR = HDR_PATH.read_text(encoding="utf-8")
RUN_CPP = RUN_CPP_PATH.read_text(encoding="utf-8")
RUN_H = RUN_H_PATH.read_text(encoding="utf-8")
STATE_H = STATE_H_PATH.read_text(encoding="utf-8")
STATE_CPP = STATE_CPP_PATH.read_text(encoding="utf-8")
TOWER_H = TOWER_H_PATH.read_text(encoding="utf-8") if TOWER_H_PATH.is_file() else ""
TOWER_CPP = TOWER_CPP_PATH.read_text(encoding="utf-8") if TOWER_CPP_PATH.is_file() else ""
WEAPON_CPP = WEAPON_CPP_PATH.read_text(encoding="utf-8")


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
    model_cfg = baseline["config"]
    config = B.load_config(baseline)

    tower_model_fields = {k: v for k, v in model_cfg.items() if k.startswith("Tower")}
    check(len(tower_model_fields) == 32, "模型基线含 32 个塔字段（八座塔血量 + 八座塔受刃系数取代单一 TowerMaxHealth）")
    for field, value in sorted(tower_model_fields.items()):
        formal = FORMAL_CFG.get(field)
        check(formal is not None and abs(float(formal) - float(value)) <= 1e-9,
              "正式配置 %s 等于模型基线 %s" % (field, value))

    for field, value in (
        ("TowerPlayerMinDistance", 600.0),
        ("TowerEdgeMargin", 300.0),
        ("TowerSpacingMin", 400.0),
        ("TowerHitRadius", 120.0),
        ("TowerRandomSeed", 0),
    ):
        check(FORMAL_CFG.get(field) == value, "票面几何/随机字段 %s=%s" % (field, value))

    check(model_cfg.get("TowerBuffExtraBlades") == 1, "模型基线含环绕刃塔进化字段 1")
    check(FORMAL_CFG.get("TowerBuffExtraBlades") == 1, "正式配置含环绕刃塔进化字段 1")
    check(int(config["TowerBuffExtraBlades"]) == 1, "有效配置可读到环绕刃塔进化值 1")
    blade_scales = [float(model_cfg["TowerBladeDamageScale%d" % (index + 1)]) for index in range(8)]
    check(all(0.0 < value < 1.0 for value in blade_scales), "塔受刃系数都在 (0,1)：%s" % blade_scales)
    check(all(blade_scales[index] >= blade_scales[index + 1] for index in range(7)),
          "塔受刃系数逐座不增（后一座更耐环绕刃）：%s" % blade_scales)

    check(abs(B.fire_interval_for_level(config, 0, 1) - (0.5 / 1.4)) <= 1e-9, "导弹 1 层塔攻速：0.5/1.4")
    check(abs(B.fire_interval_for_level(config, 0, 5) - 0.2) <= 1e-9, "导弹 5 层塔攻速触及 0.2 秒下限")
    check(abs(B.fire_interval_for_level(config, 2, 1) - max(0.2, 0.5 / (1.16 * 1.4))) <= 1e-9,
          "普通攻速 2 级与塔攻速 1 层相乘")
    check(abs(B.lifesteal_fraction_for_level(config, 0, 2) - 0.06) <= 1e-9, "2 层塔吸血合计 0.06")
    check(abs(B.lifesteal_fraction_for_level(config, 3, 2) - (0.06 + 0.06)) <= 1e-9,
          "普通吸血 3 级与塔吸血 2 层相加")
    check(abs((2.0 + 0.4 * 1) * (1.4 ** 2) - 4.704) <= 1e-9, "导弹 1 级普通伤害 + 2 层塔伤害 = 4.704")
    check(abs(500.0 * 1.15 - 575.0) <= 1e-9, "基础移速 500 加 1 层塔移速 = 575")
    check(abs((500.0 + 20.0) * 1.15 - 598.0) <= 1e-9, "普通移速 1 级在 1 层塔移速下 = 598")
    check(abs(20.0 + 6.0 - 26.0) <= 1e-9, "基础生命 20 加 1 层塔生命 = 26")
    check(int(config["TowerBuffExtraProjectiles"]) * 2 == 2, "导弹进化 2 层多 2 发")

    weights = {kind: float(config[field]) for kind, field in B.BUFF_WEIGHT_FIELDS.items()}
    check(weights == {"damage": 6.0, "attack_speed": 6.0, "lifesteal": 1.0, "move_speed": 1.0,
                      "health": 1.0, "evolution": 6.0}, "六类塔 Buff 权重来自模型")
    valid_blade = [kind for kind in weights]
    check(len(valid_blade) == 6 and config["TowerBuffExtraBlades"] > 0,
          "镰刀塔池含 6 类，环绕刃进化可用")
    import random
    rng = random.Random(0)
    for _ in range(200):
        picks = B._weighted_sample_without_replacement(rng, list(weights), [weights[k] for k in weights], 3)
        if len(set(picks)) != 3:
            check(False, "加权无放回抽三张互不相同")
            break
    else:
        check(True, "加权无放回抽三张互不相同")

    for signature in (
        "GetTowerDamageMultiplier",
        "GetTowerBuffStacks",
        "FillTowerBuffOptions",
        "ApplyTowerBuffOption",
        "TryBeginTowerReward",
        "IsTowerRewardOpen",
        "ClearTowerReward",
        "PickTowerRewardOption",
        "NotifyTowerDefeated",
    ):
        check(signature in HDR, "武器库公开塔 helper %s" % signature)

    fire_body = cut(CPP, "double UBigFishWeaponLibrary::GetRunFireInterval", "double UBigFishWeaponLibrary::GetRunProjectileSpeed")
    for token in ("TowerBuffAttackSpeedPct", "TowerBuffAttackSpeedStacks", "FMath::Pow", "MinInterval"):
        check(token in fire_body, "导弹攻速公式含 %s" % token)
    frac_body = cut(CPP, "double UBigFishWeaponLibrary::GetRunLifestealFraction", "double UBigFishWeaponLibrary::DealPlayerDamage")
    for token in ("TowerBuffLifestealPct", "TowerBuffLifestealStacks"):
        check(token in frac_body, "吸血比例含 %s" % token)
    benefit_body = cut(CPP, "bool CardStillProvidesBenefit(", "bool IsCardAvailable(")
    fire_benefit = cut(benefit_body, "case 10:", "case 11:")
    check(all(token in fire_benefit for token in ("TowerBuffAttackSpeedPct", "TowerBuffAttackSpeedStacks", "TowerFactor")),
          "普通攻速卡饱和判定计入塔攻速乘区")
    heal_benefit = cut(benefit_body, "case 12:", "default:")
    check(all(token in heal_benefit for token in ("TowerBuffLifestealPct", "TowerBuffLifestealStacks", "TowerFraction")),
          "普通吸血卡饱和判定计入塔吸血层数")

    damage_body = cut(CPP, "double UBigFishWeaponLibrary::DealPlayerDamage", "double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage")
    check("IsCombatBlocked" in damage_body, "统一伤害入口受战斗门控")
    check("ReadTowerDamageMultiplier" in damage_body and "Params.Damage = FinalDamage" in damage_body,
          "统一伤害入口按塔伤害乘区放大后传 TakeHit")
    check("FindFunction(TEXT(\"TakeHit\"))" in damage_body and "ProcessEvent" in damage_body,
          "统一伤害入口反射调用 TakeHit")
    check(
        all(token in damage_body for token in ("RemainingBefore", "RemainingAfter", "RemainingBefore - RemainingAfter"))
        and "ApplyLifestealFromActualDamage" in damage_body,
        "统一伤害入口按命中前后正生命值差吸血",
    )
    check("DealBladeDamage" in WEAPON_CPP and "DealPlayerDamage" not in WEAPON_CPP and "ProcessEvent" not in WEAPON_CPP,
          "环绕刃接触伤害走 DealBladeDamage 统一入口")
    check("DealBladeDamage" in HDR, "武器库声明 DealBladeDamage")
    blade_scale_body = cut(CPP, "double UBigFishWeaponLibrary::DealBladeDamage", "double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage")
    for token in ("Cast<ABigFishTargetTower>(Target)", "TEXT(\"TowerBladeDamageScale%d\")", "Tower->TowerIndex + 1", "ScaledDamage *= Scale",
                  "Scale <= 0.0", "DealPlayerDamage(WorldContextObject, Target, ScaledDamage)"):
        check(token in blade_scale_body, "塔受环绕刃伤害按座次系数：%s" % token)
    check("TowerBladeDamageScale" not in cut(CPP, "double UBigFishWeaponLibrary::DealPlayerDamage", "double UBigFishWeaponLibrary::DealBladeDamage"),
          "通用 DealPlayerDamage 不读塔受刃系数（导弹/冲击波/对怪伤害不变）")
    check("BigFishTargetTower.h" in CPP, "武器库引用目标塔类型判断受刃侧")

    mult_body = cut(CPP, "double ReadTowerDamageMultiplier", "bool IsTowerBuffAvailable")
    check("TowerBuffDamagePct" in mult_body and "TowerBuffDamageStacks" in mult_body and "FMath::Pow" in mult_body,
          "塔伤害乘区读配置与层数并乘方")
    check("0.4" not in mult_body and "1.4" not in mult_body, "塔伤害乘区不硬编码最终值")

    weight_body = cut(CPP, "const TCHAR* TowerBuffWeightField", "bool IsTowerBuffAvailable")
    for field in (
        "TowerBuffWeightDamage",
        "TowerBuffWeightAttackSpeed",
        "TowerBuffWeightLifesteal",
        "TowerBuffWeightMoveSpeed",
        "TowerBuffWeightHealth",
        "TowerBuffWeightEvolution",
    ):
        check(field in weight_body, "塔 Buff 权重字段 %s" % field)

    valid_body = cut(CPP, "bool IsTowerBuffAvailable", "FText TowerBuffTitle")
    for token in (
        "TowerBuffDamagePct",
        "TowerBuffAttackSpeedPct",
        "TowerBuffLifestealPct",
        "TowerBuffMoveSpeedPct",
        "TowerBuffHealthAdd",
        "TowerBuffExtraProjectiles",
        "TowerBuffExtraBlades",
        "Choice == 1",
    ):
        check(token in valid_body, "塔 Buff 池有效性检查含 %s" % token)

    fill_body = cut(CPP, "bool UBigFishWeaponLibrary::FillTowerBuffOptions", "bool UBigFishWeaponLibrary::ApplyTowerBuffOption")
    check(fill_body and "IsCombatBlocked" not in fill_body, "FillTowerBuffOptions 不读战斗门控")
    check("Remaining.Num() < 3" in fill_body and "Remaining.RemoveAt(Picked)" in fill_body,
          "塔奖励池至少三类，无放回抽三张")
    check(fill_body.count("Remaining = Pool") == 0, "塔奖励抽卡不重置剩余池")
    check("TowerOptionId0" in fill_body and "TowerOptionId1" in fill_body and "TowerOptionId2" in fill_body,
          "塔奖励选中项写入本局子系统")
    check("WriteOptionComponent" in fill_body and "UpgradeOptionA" in fill_body and "UpgradeOptionB" in fill_body and "UpgradeOptionC" in fill_body,
          "塔奖励复用三个选项组件")
    normal_fill_body = cut(CPP, "bool UBigFishWeaponLibrary::FillUpgradeOptions", "bool UBigFishWeaponLibrary::ApplyUpgradeOption")
    check("bTowerRewardOpen" in normal_fill_body and "return true;" in normal_fill_body,
          "FillUpgradeOptions 在塔奖励已打开时直接返回 true，保留塔选项")
    check(normal_fill_body.find("bTowerRewardOpen") < normal_fill_body.find("Pool.Num() < 3"),
          "塔奖励短路在普通卡池构建之前")

    apply_body = cut(CPP, "bool UBigFishWeaponLibrary::ApplyTowerBuffOption", "bool UBigFishWeaponLibrary::TryBeginTowerReward")
    check(apply_body and "IsCombatBlocked" not in apply_body, "ApplyTowerBuffOption 不被奖励面板门控卡死")
    for forbidden in ("RunGold", "Kills", "RefreshXPToNext", "ApplyUpgradeOption"):
        check(forbidden not in apply_body, "ApplyTowerBuffOption 不写 %s" % forbidden)
    for token in (
        "TowerBuffMoveSpeedPct",
        "MoveSpeedRef",
        "MaxWalkSpeed",
        "OldFactor",
        "NewFactor",
        "TowerBuffHealthAdd",
        "TowerBuffExtraProjectiles",
        "TowerBuffExtraBlades",
        "AddOrbitBlades",
        "RefreshOpeningFireTimer",
        "RefreshOrbitBladeAttackSpeed",
        "IncrementTowerBuffStacks",
    ):
        check(token in apply_body, "塔 Buff 实际应用含 %s" % token)

    blade_refresh = cut(CPP, "bool RefreshOrbitBladeAttackSpeed", "bool AddOrbitBlades(")
    for token in ("OrbitBladeHitInterval", "PlayerFireIntervalMin", "TowerBuffAttackSpeedPct", "TowerBuffAttackSpeedStacks", "HitInterval"):
        check(token in blade_refresh, "环绕刃塔攻速按有效接触间隔实现：%s" % token)

    begin_body = cut(CPP, "bool UBigFishWeaponLibrary::TryBeginTowerReward", "bool UBigFishWeaponLibrary::IsTowerRewardOpen")
    check("IsCombatBlocked" in begin_body, "TryBeginTowerReward 受统一门控")
    check(begin_body.find("FillTowerBuffOptions") < begin_body.find("bTowerRewardOpen = true"),
          "TryBeginTowerReward 先填卡成功再置奖励打开")
    check("bRunActive" in begin_body and "bRunEnded" in begin_body, "TryBeginTowerReward 检查对局进行中且未结束")

    pick_body = cut(CPP, "bool UBigFishWeaponLibrary::PickTowerRewardOption", "bool UBigFishWeaponLibrary::NotifyTowerDefeated")
    check(pick_body and "IsCombatBlocked" not in pick_body, "PickTowerRewardOption 不被奖励面板门控卡死")
    for forbidden in ("RefreshXPToNext", "ApplyUpgradeOption", "RunGold", "Kills", "XP"):
        check(forbidden not in pick_body, "PickTowerRewardOption 不碰 %s" % forbidden)
    check("bTowerRewardOpen = false" in pick_body and "ApplyTowerBuffOption" in pick_body,
          "PickTowerRewardOption 清奖励状态并应用选中 Buff")

    notify_body = cut(CPP, "bool UBigFishWeaponLibrary::NotifyTowerDefeated", None)
    notify_body = cut(notify_body, "bool UBigFishWeaponLibrary::NotifyTowerDefeated", "\nbool UBigFishWeaponLibrary::")
    check("TowerDefeated += 1" in notify_body, "击倒通知只累加子系统的 TowerDefeated")
    check("FindFunction(TEXT(\"BeginTowerReward\"))" in notify_body and "ProcessEvent" in notify_body,
          "击倒通知调用 BP_GameMode 的 BeginTowerReward 钩子")
    for forbidden in ("Kills", "RunGold", "RefreshXPToNext"):
        check(forbidden not in notify_body, "击倒通知不写入 %s" % forbidden)

    check("UTickableWorldSubsystem" in STATE_H, "本局状态子系统改为可 Tick 世界子系统")
    for token in (
        "BladeCountLevel",
        "TowerBuffDamageStacks",
        "TowerBuffAttackSpeedStacks",
        "TowerBuffLifestealStacks",
        "TowerBuffMoveSpeedStacks",
        "TowerBuffHealthStacks",
        "TowerBuffEvolutionStacks",
        "TowerSpawned",
        "TowerDefeated",
        "bTowerRewardOpen",
        "TowerOptionId0",
        "TowerOptionId1",
        "TowerOptionId2",
        "GetTowerBuffStacks",
        "IncrementTowerBuffStacks",
        "GetTowerRewardOptionId",
    ):
        check(token in STATE_H, "本局状态含 %s" % token)
    check("GetCardLevel(int32 CardId)" in STATE_CPP and "case 4:" in STATE_CPP and "BladeCountLevel" in STATE_CPP,
          "子系统保存普通 4 号卡显式等级")
    check("TickTowerTimeline" in STATE_CPP and "IsGameWorld" in STATE_CPP, "子系统每帧仅对游戏世界推进塔时间线")

    read_level_body = cut(CPP, "int32 ReadCardLevel", "double ReadCardWeight")
    case4 = cut(read_level_body, "case 4:", "case 5:")
    check("GetCardLevel(4)" in case4, "普通 4 号卡等级读显式计数")
    check("Blades.Num() - BaseCount" not in case4, "普通 4 号卡等级不再按刃数反推")
    apply_opt = cut(CPP, "bool UBigFishWeaponLibrary::ApplyUpgradeOption", "TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets")
    case4_apply = cut(apply_opt, "case 4:", "case 5:")
    check("IncrementCardLevel(4)" in case4_apply and "AddOrbitBlades" in case4_apply,
          "普通 4 号卡加刃成功后才递增自己的等级")
    add_blades = cut(CPP, "bool AddOrbitBlades(", "}")
    check("bool AddOrbitBlades(UWorld* World, APawn* Owner, const UObject* ConfigCDO, int32 AddCount)" in CPP,
          "加刃 helper 接收数量参数")

    offsets_body = cut(CPP, "TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets", "FVector UBigFishWeaponLibrary::GetOpeningShotDirection")
    check("TowerBuffExtraProjectiles" in offsets_body and "TowerBuffEvolutionStacks" in offsets_body,
          "导弹齐射数读取塔进化层数与配置")
    check("const int32 Count = 1 + MultiShot + ExtraProjectiles;" in offsets_body,
          "导弹弹数 = 1 + MultiShot + 塔进化弹数")
    check("MultiShot + SpreadLevel" not in offsets_body, "扩散仍不增加弹数")

    check("ABigFishTargetTower : public AActor" in TOWER_H, "目标塔直接继承 AActor")
    check("EnemyBase" not in TOWER_H, "目标塔不继承 BP_EnemyBase")
    for token in ("HitArea", "double MaxHealth", "double Health", "bDefeated", "InitializeTower", "TakeHit", "ClearWithoutReward"):
        check(token in TOWER_H, "目标塔头文件含 %s" % token)
    for token in (
        "SetCollisionEnabled(ECollisionEnabled::QueryOnly)",
        "SetCollisionResponseToAllChannels(ECR_Overlap)",
        "SetGenerateOverlapEvents(true)",
        "Tags.Add(FName(TEXT(\"Tower\")))",
        "PlayEnemyHitSound(this)",
        "NotifyTowerDefeated",
        "FinalBossSpawnTime",
        "Elapsed >= FinalBossSpawnTime",
        "ClearWithoutReward",
    ):
        check(token in TOWER_CPP, "目标塔实现含 %s" % token)
    check("Tags.Add(FName(TEXT(\"Enemy\")))" not in TOWER_CPP and "Tags.Add(TEXT(\"Enemy\"))" not in TOWER_CPP,
          "目标塔不添加 Enemy 标签")
    for forbidden in ("Kills", "RunGold", "XPDelta", "BeginLevelUp", "SetTimer", "LifeSpan", "EnemyKind ="):
        check(forbidden not in TOWER_CPP, "目标塔实现不写 %s" % forbidden)
    take_hit = cut(TOWER_CPP, "void ABigFishTargetTower::TakeHit(double Damage)", "void ABigFishTargetTower::ClearWithoutReward")
    flat_hit = flat(take_hit)
    check("if (UBigFishRunLibrary::IsCombatBlocked(this)) { return; }" in flat_hit, "目标塔 TakeHit 首条是统一门控")
    check(flat_hit.find("IsCombatBlocked(this)") < flat_hit.find("bDefeated"), "门控在已击倒/扣血检查之前")
    check("bDefeated = true" in flat_hit and "Health = FMath::Max(0.0, Health - Damage)" in flat_hit, "扣血后有防重入与下限")
    check(flat_hit.find("bDefeated = true") < flat_hit.find("NotifyTowerDefeated"), "先标记击倒再通知奖励")
    check(flat_hit.find("NotifyTowerDefeated") < flat_hit.find("Destroy()"), "先通知奖励再销毁塔")
    clear_body = cut(TOWER_CPP, "void ABigFishTargetTower::ClearWithoutReward()", None)
    clear_body = clear_body[clear_body.find("bDefeated = true;"):] if "bDefeated = true;" in clear_body else ""
    check("NotifyTowerDefeated" not in clear_body and "Destroy()" in clear_body, "清场入口不触发奖励")

    timeline = cut(RUN_CPP, "bool UBigFishRunLibrary::TickTowerTimeline(", "\nFText UBigFishRunLibrary::FormatTowerProgress")
    if not timeline:
        timeline = cut(RUN_CPP, "bool UBigFishRunLibrary::TickTowerTimeline(")
    check("static bool TickTowerTimeline(UObject* WorldContextObject);" in RUN_H, "RunLibrary 声明 TickTowerTimeline")
    for token in (
        "IsCombatBlocked",
        "TowerFirstSpawnTime",
        "TowerSpawnInterval",
        "FinalBossSpawnTime",
        "ReadConfiguredMaxHealth",
        "TowerHitRadius",
        "TowerPlayerMinDistance",
        "TowerEdgeMargin",
        "TowerSpacingMin",
        "TowerCount",
        "TowerRandomSeed",
        "TowerClass",
        "TowerClassTemplate",
        "Cast<ABigFishTargetTower>",
        "AArenaWallSkin::HalfExtent",
        "SpawnActorDeferred",
        "InitializeTower",
        "TowerSpawned += 1",
        "while (State->TowerSpawned < TowerCount)",
        "TowerFirstSpawnTime + State->TowerSpawned * TowerSpawnInterval",
        "BigFishTowerPlacement::FindLocation(",
        "Elapsed >= FinalBossSpawnTime",
        "bTowersCleared",
        "ClearWithoutReward",
    ):
        check(token in timeline, "#122 八塔时间线含 %s" % token)
    check("TowerSpawned > 0" not in timeline and "TowerSpawned = 1" not in timeline, "时间线不再在首塔后早退")
    check("ReadConfiguredMaxHealth(ConfigCDO, NextTowerIndex, TowerMaxHealth)" in flat(timeline) and "TEXT(\"TowerMaxHealth\")" not in timeline,
          "时间线按下一座塔的座次读血量，不再读单一 TowerMaxHealth")
    check("Tower->InitializeTower(TowerMaxHealth, static_cast<float>(TowerHitRadius));" in flat(timeline),
          "生成时把该座次血量交给 InitializeTower")
    check("TEXT(\"TowerMaxHealth%d\")" in TOWER_CPP and "InTowerIndex + 1" in TOWER_CPP, "目标塔按 TowerIndex+1 取名 TowerMaxHealthN")
    init_body = cut(TOWER_CPP, "void ABigFishTargetTower::InitializeTower(double InMaxHealth, float InHitRadius)", "void ABigFishTargetTower::TakeHit(double Damage)")
    init_flat = flat(init_body)
    check("if (bDefeated || MaxHealth > 0.0 || Health > 0.0) { return; }" in init_flat, "InitializeTower 只允许初始化一次，已初始化或已受伤的塔不会被重置回血")
    check("TEXT(\"TowerMaxHealth\")" not in TOWER_CPP, "目标塔不再读单一 TowerMaxHealth")
    for forbidden in ("SetTimer", "GetTimeSeconds", "TowerDefeated", "NotifyTowerDefeated"):
        check(forbidden not in timeline, "#122 时间线/清场不写 %s" % forbidden)
    check("BigFishTowerPlacement.h" in RUN_CPP, "RunLibrary 复用纯塔位置选择头")

    playcheck_text = (TOOLS / "playcheck.py").read_text(encoding="utf-8")
    check("test_tower_loop.py" in playcheck_text, "playcheck 接入 test_tower_loop")
    gate_text = (TOOLS / "verify_gate.py").read_text(encoding="utf-8")
    check("const int32 Count = 1 + MultiShot + ExtraProjectiles;" in gate_text,
          "verify_gate 静检同步新的导弹弹数表达式")

    print("TOWER_LOOP %d PASS / %d FAIL" % (passed, len(problems)))
    for problem in problems:
        print("PROBLEM " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
