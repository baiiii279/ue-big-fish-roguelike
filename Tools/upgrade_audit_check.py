# -*- coding: utf-8 -*-
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEAPON = Path("Source/BigFishRoguelike/Private/BigFishWeaponLibrary.cpp")


def _compact(text: str) -> str:
    return "".join(text.split())


def _block(text: str, marker: str) -> str:
    start = text.find(marker)
    if start < 0:
        return ""
    brace = text.find("{", start)
    if brace < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def attack_speed_interval(cfg: dict, level: int, tower_attack_speed_stacks: int = 0) -> float:
    pct = float(cfg.get("TowerBuffAttackSpeedPct", 0.0))
    factor = (1.0 + pct) ** tower_attack_speed_stacks if pct > 0.0 and tower_attack_speed_stacks > 0 else 1.0
    return max(float(cfg["PlayerFireIntervalMin"]),
               float(cfg["PlayerFireInterval"]) / ((1.0 + float(cfg["UpgradeFireRateAdd"]) * level) * factor))


def attack_speed_still_benefits(cfg: dict, level: int, tower_attack_speed_stacks: int = 0) -> bool:
    current = attack_speed_interval(cfg, level, tower_attack_speed_stacks)
    nxt = attack_speed_interval(cfg, level + 1, tower_attack_speed_stacks)
    return nxt < current - 1e-9


def effective_lifesteal(cfg: dict, fraction: float, hits: list[dict]) -> float:
    per_hit = float(cfg["LifestealPerHitCap"])
    per_second = float(cfg["LifestealPerSecondCap"])
    total = 0.0
    for hit in hits:
        total += float(hit["rate"]) * min(per_hit, float(hit["damage"]) * fraction)
    return min(per_second, total)


def tower_lifesteal_fraction(cfg: dict, tower_lifesteal_stacks: int = 0) -> float:
    return max(0.0, float(cfg.get("TowerBuffLifestealPct", 0.0))) * max(0, tower_lifesteal_stacks)


def lifesteal_saturation_level(cfg: dict, hits: list[dict], tower_lifesteal_stacks: int = 0) -> int | None:
    add = float(cfg["UpgradeLifestealAdd"])
    tower_fraction = tower_lifesteal_fraction(cfg, tower_lifesteal_stacks)
    for level in range(0, 1000):
        current = effective_lifesteal(cfg, add * level + tower_fraction, hits)
        nxt = effective_lifesteal(cfg, add * (level + 1) + tower_fraction, hits)
        if nxt <= current + 1e-9:
            return level
    return None


def missile_hits(cfg: dict, damage_bonus: float = 0.0, multi_shot: int = 0, fire_level: int = 0,
                 tower_attack_speed_stacks: int = 0) -> list[dict]:
    interval = attack_speed_interval(cfg, fire_level, tower_attack_speed_stacks)
    return [{
        "damage": float(cfg["OpeningProjectileDamage"]) + damage_bonus,
        "rate": (1.0 + multi_shot) / interval,
    }]


def blade_hits(cfg: dict, damage_bonus: float = 0.0, tower_attack_speed_stacks: int = 0) -> list[dict]:
    damage = float(cfg["OrbitBladeDamage"]) + damage_bonus
    pct = float(cfg.get("TowerBuffAttackSpeedPct", 0.0))
    factor = (1.0 + pct) ** tower_attack_speed_stacks if pct > 0.0 and tower_attack_speed_stacks > 0 else 1.0
    interval = max(float(cfg["PlayerFireIntervalMin"]), float(cfg["OrbitBladeHitInterval"]) / factor)
    return [{"damage": damage, "rate": float(cfg["OrbitBladeCount"]) / interval}]


def source_problems(root: Path = ROOT) -> list[str]:
    path = Path(root) / WEAPON
    if not path.is_file():
        return ["缺文件 " + WEAPON.as_posix()]
    cpp = path.read_text(encoding="utf-8-sig")
    pool = _compact(_block(cpp, "bool UBigFishWeaponLibrary::FillUpgradeOptions("))
    benefit = _compact(_block(cpp, "bool CardStillProvidesBenefit("))
    helper = _compact(_block(cpp, "double LifestealPerSecondForFraction("))
    problems: list[str] = []
    if "CardStillProvidesBenefit(World,GameMode,ConfigCDO,CardId)" not in pool:
        problems.append("FillUpgradeOptions 未过滤当前无增益或无效的卡")
    elif not (pool.find("ReadCardWeight(ConfigCDO,CardId)") < pool.find("CardStillProvidesBenefit(World,GameMode,ConfigCDO,CardId)") < pool.find("Pool.Add(CardId)")):
        problems.append("卡有效性过滤必须在权重过滤后、Pool.Add 前执行")
    if "CardId<=12" not in pool or "Pool.Num()<3" not in pool or pool.count("Remaining=Pool") != 1:
        problems.append("无放回抽三张或至少三个不同候选的约束被改动")
    for card_id in range(13):
        if "case%d:" % card_id not in benefit:
            problems.append("CardStillProvidesBenefit 未覆盖卡 %d" % card_id)
    spread = benefit[benefit.find("case5:"):benefit.find("case6:")]
    for token in ("RunMultiShotCount", "MultiShot>0", "UpgradeSpreadAdd", "Value>0.0"):
        if token not in spread:
            problems.append("扩散卡未要求已有弹道与正扩散增量，仍可能成为空壳")
            break
    fire = benefit[benefit.find("case10:"):benefit.find("case11:")]
    for token in ("PlayerFireInterval", "UpgradeFireRateAdd", "PlayerFireIntervalMin",
                  "TowerBuffAttackSpeedPct", "TowerBuffAttackSpeedStacks", "FMath::Pow",
                  "constdoubleTowerFactor=TowerPct>0.0&&State&&State->TowerBuffAttackSpeedStacks>0",
                  "constdoubleCurrent=FMath::Max(MinInterval,BaseInterval/((1.0+FireRateAdd*Level)*TowerFactor));",
                  "constdoubleNext=FMath::Max(MinInterval,BaseInterval/((1.0+FireRateAdd*(Level+1))*TowerFactor));",
                  "returnNext<Current-1e-9;"):
        if token not in fire:
            problems.append("攻速卡未计入塔攻速乘区，或未按当前/下一级间隔比较并在触底时退出")
            break
    heal = benefit[benefit.find("case12:"):benefit.find("default:")]
    for token in ("UpgradeLifestealAdd", "TowerBuffLifestealPct", "TowerBuffLifestealStacks",
                  "LifestealAdd*Level+TowerFraction", "LifestealAdd*(Level+1)+TowerFraction",
                  "LifestealPerSecondForFraction(World,GameMode,ConfigCDO,",
                  "returnNext>Current+1e-9;"):
        if token not in heal:
            problems.append("吸血卡未计入塔吸血比例，或未按当前/下一级有效回复比较并在饱和时退出")
            break
    for token, message in (
        ("LifestealPerHitCap", "吸血潜力未读取单次上限"),
        ("LifestealPerSecondCap", "吸血潜力未读取每秒上限"),
        ("OpeningProjectileDamage", "吸血潜力未使用导弹当前伤害"),
        ("UpgradeSplitDamageScale", "吸血潜力未计入裂变子体伤害"),
        ("RunMultiShotCount", "吸血潜力未计入当前多发数量"),
        ("RunSplitLevel", "吸血潜力未计入当前裂变等级"),
        ("UpgradeSplitCount", "吸血潜力未使用裂变配置"),
        ("ReadWeaponDamageBonus", "吸血潜力未计入当前导弹伤害加成"),
        ("UBigFishWeaponLibrary::GetRunFireInterval(World)", "吸血潜力未使用当前开火间隔与攻速"),
        ("CollectOwnedBlades", "吸血潜力未读取当前环绕刃"),
        ("Blade->WeaponDamage", "吸血潜力未使用环绕刃当前伤害"),
        ("Blade->HitInterval", "吸血潜力未使用环绕刃命中间隔"),
        ("ReadBladeDamageBonus", "吸血潜力未计入镰刀伤害加成"),
        ("FMath::Min(PerSecondCap,Total)", "吸血潜力未按当前武器每秒上限封顶"),
    ):
        if token not in helper:
            problems.append(message)
    print("UPGRADE_AUDIT spread_gate=%s fire_saturation=%s lifesteal_saturation=%s problems=%d" % (
        "MultiShot>0" in spread, "returnNext<Current-1e-9;" in fire, "returnNext>Current+1e-9;" in heal,
        len(problems)), flush=True)
    return problems


def main() -> int:
    problems = source_problems(ROOT)
    for problem in problems:
        print("FAIL", problem)
    print("UPGRADE_AUDIT", "PASS" if not problems else "FAIL", "problems=%d" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
