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

CPP_PATH = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
HDR_PATH = ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishWeaponLibrary.h"
STATE_H_PATH = ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishRunUpgradeState.h"
STATE_CPP_PATH = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunUpgradeState.cpp"
WEAPON_CPP_PATH = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp"

CPP = CPP_PATH.read_text(encoding="utf-8")
HDR = HDR_PATH.read_text(encoding="utf-8")
STATE_H = STATE_H_PATH.read_text(encoding="utf-8") if STATE_H_PATH.is_file() else ""
STATE_CPP = STATE_CPP_PATH.read_text(encoding="utf-8") if STATE_CPP_PATH.is_file() else ""
WEAPON_CPP = WEAPON_CPP_PATH.read_text(encoding="utf-8")


def cut(text: str, start: str, end: str | None = None) -> str:
    begin = text.find(start)
    if begin < 0:
        return ""
    if end is None:
        return text[begin:]
    finish = text.find(end, begin + len(start))
    return text[begin:finish] if finish >= 0 else text[begin:]


def heal_window(config: dict, hits: list[tuple[float, float]], level: int, hp: float, max_hp: float) -> list[float]:
    fraction = B.lifesteal_fraction_for_level(config, level)
    per_second = float(config["LifestealPerSecondCap"])
    window_start: float | None = None
    window_healed = 0.0
    healed: list[float] = []
    for now, actual in hits:
        if fraction <= 0.0 or actual <= 0.0:
            healed.append(0.0)
            continue
        if window_start is None or now < window_start or now - window_start >= 1.0:
            window_start = now
            window_healed = 0.0
        per_hit = B.lifesteal_per_hit(config, actual, fraction)
        allowed = min(per_hit, max(0.0, per_second - window_healed), max(0.0, max_hp - hp))
        hp += allowed
        window_healed += allowed
        healed.append(allowed)
    return healed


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

    config = B.load_config(B.load_baseline())

    for field in (
        "PlayerFireIntervalMin",
        "UpgradeFireRateAdd",
        "UpgradeProjectileSpeedAdd",
        "UpgradeLifestealAdd",
        "LifestealPerHitCap",
        "LifestealPerSecondCap",
    ):
        check(FORMAL_CFG.get(field) == config[field], "正式配置 %s 等于模型值 %s" % (field, config[field]))
    for field in ("UpgradeRunDamageBonus", "UpgradeMaxHealthAdd", "UpgradeMoveSpeedAdd"):
        check(FORMAL_CFG.get(field) == config[field], "旧基础卡步长 %s 等于模型值 %s" % (field, config[field]))
    for field in ("UpgradeWeightFireRate", "UpgradeWeightProjectileSpeed", "UpgradeWeightLifesteal"):
        check(FORMAL_CFG.get(field) == 3.0, "新基础卡权重 %s 已配置为 3" % field)

    low = heal_window(config, [(0.0, 2.0)], 1, 10.0, 20.0)
    check(abs(low[0] - 0.04) <= 1e-9, "默认导弹 1 级吸血命中 2 点回 0.04")
    aoe = heal_window(config, [(0.0, 2.0)] * 10, 13, 10.0, 20.0)
    check(abs(sum(aoe) - 1.0) <= 1e-9, "13 级同帧十次 AoE 命中合计只回 1 点")
    check(abs(aoe[0] - 0.52) <= 1e-9 and abs(aoe[1] - 0.48) <= 1e-9, "AoE 前两次命中用满每秒上限")
    capped = heal_window(config, [(0.0, 2.0), (0.1, 2.0)], 50, 10.0, 20.0)
    check(abs(capped[0] - 1.0) <= 1e-9 and capped[1] == 0.0, "50 级单次吸血不超过 1，同秒第二次不再回")
    overkill = heal_window(config, [(0.0, 1.0)], 25, 10.0, 20.0)
    check(abs(overkill[0] - 0.5) <= 1e-9, "吸血按剩余生命的实际伤害 1 点计算，不按请求伤害")
    full = heal_window(config, [(0.0, 2.0)], 50, 20.0, 20.0)
    check(full[0] == 0.0, "满血时不产生吸血回复")
    near_full = heal_window(config, [(0.0, 2.0)], 13, 19.8, 20.0)
    check(abs(near_full[0] - 0.2) <= 1e-9, "血量只差 0.2 时单次回血被剩余生命夹到 0.2")
    reset = heal_window(config, [(0.0, 2.0), (0.5, 2.0), (1.0, 2.0)], 50, 10.0, 20.0)
    check(abs(reset[0] - 1.0) <= 1e-9 and reset[1] == 0.0 and abs(reset[2] - 1.0) <= 1e-9, "每秒窗口满 1 秒后重置")

    base_ids = ["CardId == 0", "CardId == 1", "CardId == 2", "CardId == 10", "CardId == 11", "CardId == 12"]
    base_card_body = cut(CPP, "bool IsBaseAttributeCard", "int32 ReadCardLevel")
    check(all(token in base_card_body for token in base_ids), "基础卡集合含 0/1/2/10/11/12")
    state_h = STATE_H
    for field in (
        "DamageLevel",
        "HealthLevel",
        "MoveSpeedLevel",
        "FireRateLevel",
        "ProjectileSpeedLevel",
        "LifestealLevel",
    ):
        check(field in state_h, "本局计数状态含 %s" % field)
    check("LifestealWindowStart" in state_h and "LifestealWindowHealed" in state_h, "吸血窗口状态按世界隔离")
    check("GetCardLevel" in state_h and "IncrementCardLevel" in state_h, "本局计数提供读取与递增")

    weight_body = cut(CPP, "double ReadCardWeight", "bool IsCardAvailable")
    for field in (
        "UpgradeWeightDamage",
        "UpgradeWeightHealth",
        "UpgradeWeightSpeed",
        "UpgradeWeightMultiShot",
        "UpgradeWeightBlade",
        "UpgradeWeightSpread",
        "UpgradeWeightShockwave",
        "UpgradeWeightSplit",
        "UpgradeWeightBladeSpeed",
        "UpgradeWeightBladeRadius",
        "UpgradeWeightFireRate",
        "UpgradeWeightProjectileSpeed",
        "UpgradeWeightLifesteal",
    ):
        check(field in weight_body, "卡池权重读取 %s" % field)

    pool_body = cut(CPP, "bool UBigFishWeaponLibrary::FillUpgradeOptions", "bool UBigFishWeaponLibrary::ApplyUpgradeOption")
    check("CardId <= 12" in pool_body, "普通升级卡池遍历到 12 号")
    check("ReadCardWeight(ConfigCDO, CardId)" in pool_body, "卡池按配置权重过滤")
    check("Pool.Num() < 3" in pool_body and pool_body.count("Remaining = Pool") == 1, "仍保持池至少三张且无放回抽三张")

    available_body = cut(CPP, "bool IsCardAvailable", "FText CardTitle")
    check("CardId > 12" in available_body, "卡可用性上界为 12")
    gate = re.search(r"if\s*\(([^)]*CardId == 10[^)]*)\)\s*\{?\s*return Choice == 0;", available_body)
    check(gate is not None and "CardId == 11" in gate.group(1), "攻速与弹速卡只给导弹武器")
    check("CardId == 12" not in available_body, "吸血卡不按武器门控")

    title_body = cut(CPP, "FText CardTitle", "FString FormatStep")
    check("case 10:" in title_body and "case 11:" in title_body and "case 12:" in title_body, "三张新卡有标题分支")
    check("攻速强化" in title_body and "弹速强化" in title_body and "吸血强化" in title_body, "三张新卡有中文标题")

    desc_body = cut(CPP, "FText CardDescription", "bool WriteStringField")
    for field in (
        "UpgradeFireRateAdd",
        "PlayerFireIntervalMin",
        "UpgradeProjectileSpeedAdd",
        "UpgradeLifestealAdd",
        "LifestealPerHitCap",
        "LifestealPerSecondCap",
    ):
        check(field in desc_body, "新卡文案数值从配置读 %s" % field)

    read_level_body = cut(CPP, "int32 ReadCardLevel", "double ReadCardWeight")
    check("GetCardLevel(CardId)" in read_level_body, "基础卡等级读本局显式计数")
    check("GetWeaponDamageUpgradeLevel(World)" not in read_level_body, "0 号等级不再按伤害加成反推")
    check("MaxHealth - BaseHealth" not in read_level_body and "Speed - BaseSpeed" not in read_level_body, "1/2 号等级不再按属性差反推")

    damage_level_body = cut(CPP, "int32 UBigFishWeaponLibrary::GetWeaponDamageUpgradeLevel", "bool UBigFishWeaponLibrary::AddWeaponDamageUpgrade")
    check("GetCardLevel(0)" in damage_level_body, "伤害卡等级读显式计数")

    add_damage_body = cut(CPP, "bool UBigFishWeaponLibrary::AddWeaponDamageUpgrade", "bool UBigFishWeaponLibrary::CanStartLevelUp")
    check("IncrementCardLevel(0)" in add_damage_body, "伤害卡成功生效后才递增本局计数")

    apply_body = cut(CPP, "bool UBigFishWeaponLibrary::ApplyUpgradeOption", "TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets")
    for card_id in (10, 11, 12):
        check(re.search(r"case\s+%d\s*:" % card_id, apply_body) is not None, "ApplyUpgradeOption 有 %d 号分支" % card_id)
    case10 = cut(apply_body, "case 10:", "case 11:")
    case11 = cut(apply_body, "case 11:", "case 12:")
    case12 = cut(apply_body, "case 12:", "default:")
    check("UpgradeFireRateAdd" in case10 and "PlayerFireIntervalMin" in case10, "10 号先校验攻速配置")
    check("IncrementCardLevel(10)" in case10 and "RefreshOpeningFireTimer" in case10, "10 号递增计数并刷新开火计时器")
    check("OpeningProjectileSpeed" in case11 and "UpgradeProjectileSpeedAdd" in case11, "11 号先校验弹速配置")
    check("IncrementCardLevel(11)" in case11, "11 号递增本局计数")
    check("UpgradeLifestealAdd" in case12 and "LifestealPerHitCap" in case12 and "LifestealPerSecondCap" in case12, "12 号先校验吸血比例与两个上限")
    check("IncrementCardLevel(12)" in case12, "12 号递增本局计数")
    check("IncrementCardLevel(1)" in apply_body and "IncrementCardLevel(2)" in apply_body, "生命/移速卡递增本局计数")

    for signature in (
        "GetRunFireInterval",
        "GetRunProjectileSpeed",
        "GetRunLifestealFraction",
        "GetRunUpgradeLevel",
        "DealPlayerDamage",
        "ApplyLifestealFromActualDamage",
        "ApplyRunProjectileSpeed",
        "RefreshOpeningFireTimer",
    ):
        check(signature in HDR, "公开 helper %s" % signature)

    fire_body = cut(CPP, "double UBigFishWeaponLibrary::GetRunFireInterval", "double UBigFishWeaponLibrary::GetRunProjectileSpeed")
    check(
        all(token in fire_body for token in ("PlayerFireInterval", "UpgradeFireRateAdd", "PlayerFireIntervalMin", "FMath::Max")),
        "攻速公式使用配置基数、每级增量和下限夹取",
    )
    speed_body = cut(CPP, "double UBigFishWeaponLibrary::GetRunProjectileSpeed", "double UBigFishWeaponLibrary::GetRunLifestealFraction")
    check(
        "OpeningProjectileSpeed" in speed_body and "UpgradeProjectileSpeedAdd" in speed_body,
        "弹速 helper 用基础弹速加等级增量",
    )
    frac_body = cut(CPP, "double UBigFishWeaponLibrary::GetRunLifestealFraction", "double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage")
    check("UpgradeLifestealAdd" in frac_body, "吸血 helper 读每级吸血比例")

    damage_body = cut(CPP, "double UBigFishWeaponLibrary::DealPlayerDamage", "double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage")
    check("FindFunction(TEXT(\"TakeHit\"))" in damage_body and "ProcessEvent" in damage_body, "统一伤害入口调用目标 TakeHit")
    check(
        all(token in damage_body for token in ("RemainingBefore", "RemainingAfter", "RemainingBefore - RemainingAfter"))
        and "ApplyLifestealFromActualDamage" in damage_body,
        "按命中前后正生命值差计算实际伤害并转给吸血（目标扣成负数时不把过量伤害算作实际伤害）",
    )

    heal_body = cut(CPP, "double UBigFishWeaponLibrary::ApplyLifestealFromActualDamage", "bool UBigFishWeaponLibrary::ApplyRunProjectileSpeed")
    for token in (
        "ActualDamage * Fraction",
        "LifestealPerHitCap",
        "LifestealPerSecondCap",
        "LifestealWindowHealed",
        "GetTimeSeconds()",
        "MaxHealth - Health",
    ):
        check(token in heal_body, "吸血实现含 %s" % token)

    check("DealBladeDamage" in WEAPON_CPP and "ProcessEvent" not in WEAPON_CPP, "环绕刃接触伤害走统一入口（DealBladeDamage 再进 DealPlayerDamage）")
    shock_body = cut(CPP, "bool UBigFishWeaponLibrary::TryFireShockwave", "int32 UBigFishWeaponLibrary::SpawnSplitMissiles")
    check("DealPlayerDamage" in shock_body, "冲击波伤害走统一入口")
    check("ProcessEvent" not in shock_body, "冲击波不再绕过吸血入口")
    split_body = cut(CPP, "int32 UBigFishWeaponLibrary::SpawnSplitMissiles")
    check("ApplyRunProjectileSpeed" in split_body, "分裂小弹也写入当前弹速")

    timer_body = cut(CPP, "bool UBigFishWeaponLibrary::RefreshOpeningFireTimer")
    check("TimerHandle" in timer_body and "IsTimerActive" in timer_body and "FireOpeningShot" in timer_body, "开火计时器刷新只处理已激活的开火 TimerHandle")
    check("ClearAllTimersForObject" not in timer_body, "刷新开火计时器不清掉 Pawn 上的其他计时器")
    speed_apply_body = cut(CPP, "bool UBigFishWeaponLibrary::ApplyRunProjectileSpeed", "bool UBigFishWeaponLibrary::RefreshOpeningFireTimer")
    check("LaunchSpeed" in speed_apply_body and "InitialSpeed" in speed_apply_body and "MaxSpeed" in speed_apply_body, "弹速写入 LaunchSpeed/InitialSpeed/MaxSpeed")

    print("BASE_GROWTH_CARDS %d PASS / %d FAIL" % (passed, len(problems)))
    for problem in problems:
        print("PROBLEM " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
