# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import balance_model as B
from formal_defaults import FORMAL_CFG

BASE_COMBAT_FIELDS = (
    "PlayerMaxHealth",
    "EnemyContactDamage",
    "PlayerHurtInvuln",
    "PlayerFireInterval",
    "OpeningProjectileDamage",
    "OpeningProjectileSpeed",
    "OpeningProjectileRange",
    "EnemyNormalHealth",
    "EnemyNormalMoveSpeed",
    "EnemyFastHealth",
    "EnemyFastMoveSpeed",
    "EnemyHeavyHealth",
    "EnemyHeavyMoveSpeed",
)

GROWTH_FIELDS = (
    "PlayerFireIntervalMin",
    "UpgradeRunDamageBonus",
    "UpgradeMaxHealthAdd",
    "UpgradeMoveSpeedAdd",
    "UpgradeFireRateAdd",
    "UpgradeProjectileSpeedAdd",
    "UpgradeLifestealAdd",
    "LifestealPerHitCap",
    "LifestealPerSecondCap",
)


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
    config, operation, route, tower_priority = B.default_scenario(baseline)

    check(config["PlayerMaxHealth"] == 20.0, "玩家血量基线 20")
    check(config["EnemyContactDamage"] == 1.0, "接触伤害基线 1")
    check(config["PlayerHurtInvuln"] < 0.6, "无敌时间短于旧值 0.6")
    check(config["OpeningProjectileDamage"] == 2.0, "基础子弹伤害基线 2")
    check(config["OpeningProjectileDamage"] < 20.0, "基础子弹伤害低于旧值")
    check(config["OpeningProjectileSpeed"] < 1800.0, "基础弹速低于旧值")
    check(0 < config["OpeningProjectileRange"] < 100000, "基础射程有限")
    check(config["OpeningProjectileRange"] == 1000.0, "基础射程基线 1000")
    check(config["PlayerFireInterval"] == 0.5, "基础射击间隔基线 0.5")
    check(config["EnemyNormalHealth"] == 6.0, "普通怪血量基线 6")
    check(config["EnemyFastHealth"] == 4.0, "快速怪血量基线 4")
    check(config["EnemyHeavyHealth"] == 16.0, "重型怪血量基线 16")
    check(config["EnemyNormalMoveSpeed"] == 190.0, "普通怪移速基线 190")
    check(config["EnemyFastMoveSpeed"] == 300.0, "快速怪移速基线 300")
    check(config["EnemyHeavyMoveSpeed"] == 125.0, "重型怪移速基线 125")
    check(
        config["FinalBossSpawnTime"] + config["BossCountdownSeconds"] == 900.0,
        "12:00 出场加 180 秒倒计时等于 15 分钟",
    )
    check(config["FinalBossSpawnTime"] == 720.0, "GPT 在 12:00 出场")
    check(config["BossCountdownSeconds"] == 180.0, "Boss 倒计时 180 秒")
    check(config["TowerCount"] == 8, "共 8 座塔")
    tower_times = B.tower_spawn_times(config)
    check(
        tower_times == [45.0, 120.0, 195.0, 270.0, 345.0, 420.0, 495.0, 570.0],
        "塔生成时间 0:45 起每 75 秒",
    )
    check(
        baseline["config"]["BossCountdownSeconds"] == config["BossCountdownSeconds"],
        "基线 JSON 是初版参数来源",
    )
    check("TowerMaxHealth" not in config and "TowerMaxHealth" not in FORMAL_CFG, "单一 TowerMaxHealth 已由按座次血量取代")
    check(len(B.TOWER_HEALTH_FIELDS) == int(config["TowerCount"]) == 8, "按座次塔血量字段数等于 TowerCount 8")
    healths = B.tower_max_healths(config)
    check(all(B.tower_max_health(config, i) == config["TowerMaxHealth%d" % (i + 1)] for i in range(8)),
          "模型按座次读取 TowerMaxHealth1..8")
    check(all(value > 0.0 for value in healths), "八座塔血量都为正：%s" % healths)
    check(all(healths[i] < healths[i + 1] for i in range(7)), "八座塔血量按座次严格递增：%s" % healths)
    check(healths[0] == 50.0, "首塔 50 血（攻击力 5 时约 10 发）：%s" % healths[0])
    check(abs(healths[0] / 5.0 - 10.0) <= 1e-9, "首塔 50 血按攻击力 5 折合 10 下")
    check(all(field in FORMAL_CFG and FORMAL_CFG[field] == config[field] for field in B.TOWER_HEALTH_FIELDS),
          "正式默认的八座塔血量逐项等于模型基线")
    check(all("TowerMaxHealth%d" % (i + 1) in baseline["config"] for i in range(8)), "模型基线含八座塔血量")
    blade_scales = [B.tower_blade_damage_scale(config, index) for index in range(8)]
    check(len(B.TOWER_BLADE_SCALE_FIELDS) == 8, "按座次塔受刃系数字段数 8")
    check(all(0.0 < value < 1.0 for value in blade_scales), "塔受刃系数是 (0,1) 的减伤系数：%s" % blade_scales)
    check(all(blade_scales[index] >= blade_scales[index + 1] for index in range(7)),
          "塔受刃系数逐座递减（后一座对环绕刃更耐打）：%s" % blade_scales)
    check(all(field in FORMAL_CFG and FORMAL_CFG[field] == config[field] for field in B.TOWER_BLADE_SCALE_FIELDS),
          "正式默认的塔受刃系数逐项等于模型基线")
    check(all(field in baseline["config"] for field in B.TOWER_BLADE_SCALE_FIELDS), "模型基线含八座塔受刃系数")
    check("blade_tower_share" not in operation and "blade_tower_share" not in baseline["operation"],
          "模型不再用 blade_tower_share 低命中率假设")

    xp = [B.xp_to_next(config, lv) for lv in range(40)]
    check(all(xp[i + 1] > xp[i] for i in range(len(xp) - 1)), "升级经验严格递增")
    check(
        xp[0] == config["BaseXPToLevel"] and xp[1] == config["BaseXPToLevel"] * 2,
        "XP 曲线首两档等于 BaseXPToLevel*(Level+1)",
    )
    check(config["BaseXPToLevel"] > 5, "XP 基数高于旧值 5")
    formal_xp = [B.xp_to_next(B.FORMAL_CFG, lv) for lv in range(40)]
    check(B.FORMAL_CFG["BaseXPToLevel"] == config["BaseXPToLevel"], "正式配置经验基数与 #112 模型一致")
    check(formal_xp == xp, "正式配置经验曲线逐档与 #112 模型一致")

    first = B.simulate(config, operation, route, (0, 1, 2, 3), 112, tower_priority)
    again = B.simulate(config, operation, route, (0, 1, 2, 3), 112, tower_priority)
    check(first == again, "相同输入得到完全相同的结果")

    check(first["result"] == "win", "4/8 塔路线击杀 Boss")
    check(
        first["boss_kill_time_s"] is not None and first["boss_kill_time_s"] <= 180.0,
        "4/8 塔路线在 3 分钟内击杀",
    )
    check(first["margin_s"] is not None and first["margin_s"] >= 30.0, "4/8 塔路线时间余量至少 30 秒")
    check(first["boss_spawn_at"] == 720.0, "Boss 在 720 秒实际出场")
    check(first["towers_completed"] == 4, "4/8 路线完成 4 座塔")
    check(len(first["buffs"]) == 4, "每次击倒塔获得一个强 Buff")
    check(first["level"] >= 10 and first["level"] == len(first["level_log"]), "15 分钟路线持续升级")
    check(first["min_hp"] > 0.0 and first["damage_taken"] > 0.0, "4/8 路线存活并记录承伤")
    check(first["xp_to_next"] == B.xp_to_next(config, first["level"]), "结束时的下一档经验与新等级一致")

    three = B.simulate(config, operation, route, (0, 1, 2), 112, tower_priority)
    check(three["result"] != "win", "3/8 塔路线不能在 3 分钟内击杀")
    check(three["boss_hp_end"] > 0.0, "3/8 塔路线 Boss 残血存活")
    check(
        first["margin_s"] is not None
        and three["boss_hp_end"] > first["boss_hp_end"],
        "3/8 塔路线未击杀 Boss，4/8 已击杀",
    )
    for count in (0, 1, 2, 3):
        result = B.simulate(config, operation, route, tuple(range(count)), 112, tower_priority)
        check(result["result"] != "win", "%d/8 塔路线不能击杀 Boss" % count)

    eight = B.simulate(config, operation, route, tuple(range(8)), 112, tower_priority)
    check(eight["result"] == "win" and eight["towers_completed"] == 8, "8/8 塔路线八座塔全部可完成")
    check(
        eight["margin_s"] is not None and first["margin_s"] is not None and eight["margin_s"] > first["margin_s"],
        "8/8 塔路线余量高于 4/8",
    )

    sweep4 = B.sweep(config, operation, route, 4, range(20), tower_priority)
    check(sweep4["win_rate"] >= 0.95, "20 个种子中 4/8 胜率不低于 95%")
    check(
        sweep4["kill_time_p95"] is not None and sweep4["kill_time_p95"] <= 150.0,
        "20 个种子中 4/8 的 P95 击杀时间不超过 150 秒",
    )
    check(sweep4["margin_min"] is not None and sweep4["margin_min"] >= 20.0, "20 个种子中 4/8 最小余量至少 20 秒")
    sweep3 = B.sweep(config, operation, route, 3, range(20), tower_priority)
    check(sweep3["win_rate"] == 0.0, "20 个种子中 3/8 胜率为 0")

    for weapon in ("missile", "blade"):
        weapon_route = B.weapon_route(baseline, weapon)
        armed = B.simulate(config, operation, weapon_route, tuple(range(8)), 112, tower_priority, weapon=weapon)
        fights = B.tower_fights(armed)
        check(armed["towers_completed"] == 8 and len(fights) == 8, "%s 路线 8 座塔全部可完成" % weapon)
        check(len(armed["tower_log"]) == 8 and [row["max_hp"] for row in armed["tower_log"]] == healths,
              "%s 路线每座塔用按座次的固定血量" % weapon)
        full_hit = B.tower_full_hit_fight_s(armed, operation, weapon)
        check(all(value is not None and value <= B.MAX_TOWER_FULL_HIT_SECONDS for value in full_hit),
              "%s 路线 8 座塔满命中击杀时间都不超过 10 秒：%s" % (weapon, full_hit))
        check(all(value is not None and value >= 5.0 for value in full_hit),
              "%s 路线 8 座塔预期击杀时间不过短：%s" % (weapon, full_hit))
        if weapon == "missile":
            check(full_hit == [9.72, 9.72, 8.51, 9.59, 8.1, 8.91, 9.32, 8.64],
                  "导弹路线八塔满命中击杀时间：%s" % full_hit)
        else:
            check(full_hit == [9.0, 9.25, 9.0, 9.0, 9.0, 9.25, 9.0, 9.25],
                  "镰刀路线八塔满命中击杀时间：%s" % full_hit)

    drift = B.formal_drift(baseline)
    check(isinstance(drift, list) and all({"field", "model", "formal"} <= set(row) for row in drift), "正式配置差异报告结构完整")
    missing_formal = [field for field in BASE_COMBAT_FIELDS if field not in FORMAL_CFG]
    check(not missing_formal, "基础战斗字段都在 FORMAL_CFG 中：缺 %s" % missing_formal)
    base_drift = [row for row in drift if row["field"] in BASE_COMBAT_FIELDS]
    check(
        not base_drift,
        "基础战斗字段读正式配置和默认表，模型不再用第二份覆盖：%s" % base_drift,
    )
    check(
        Path(B.REPORT_PATH).read_text(encoding="utf-8") == B.render_report(baseline),
        "样例报告可由当前基线重算且逐字一致",
    )

    growth_drift = [row for row in drift if row["field"] in GROWTH_FIELDS]
    check(not growth_drift, "成长卡模型字段读正式配置和基线，不再有两份值：%s" % growth_drift)
    for field in GROWTH_FIELDS:
        check(field in FORMAL_CFG, "FORMAL_CFG 含成长卡模型字段 %s" % field)
        check(FORMAL_CFG.get(field) == config[field], "FORMAL_CFG.%s 等于 #112 模型值 %s" % (field, config[field]))

    check(config["PlayerFireIntervalMin"] == 0.2, "攻速下限基线 0.2")
    for level, want in (
        (0, 0.5),
        (1, 0.5 / 1.08),
        (5, 0.5 / 1.4),
        (10, 0.5 / 1.8),
        (18, 0.5 / 2.44),
        (19, 0.2),
        (20, 0.2),
    ):
        got = B.fire_interval_for_level(config, level)
        check(abs(got - want) <= 1e-9, "攻速 %d 级开火间隔 %.6f" % (level, want))
    check(B.fire_interval_for_level(config, 18) > config["PlayerFireIntervalMin"], "攻速第 18 级未触底")
    check(B.fire_interval_for_level(config, 19) == config["PlayerFireIntervalMin"], "攻速第 19 级触底")
    check(
        B.fire_interval_for_level(config, 25) == B.fire_interval_for_level(config, 19),
        "攻速触底后继续选卡不再缩短间隔",
    )

    for level, want in ((0, 1100.0), (1, 1210.0), (5, 1650.0)):
        got = B.projectile_speed_for_level(config, level)
        check(abs(got - want) <= 1e-9, "弹速 %d 级 %.1f" % (level, want))
    check(
        abs(1000.0 / B.projectile_speed_for_level(config, 1) - 0.826446) <= 1e-5,
        "弹速 1 级飞满 1000 射程约 0.826 秒",
    )
    check(
        abs(1000.0 / B.projectile_speed_for_level(config, 5) - 0.606061) <= 1e-5,
        "弹速 5 级飞满 1000 射程约 0.606 秒",
    )

    for level, want in ((0, 0.0), (1, 0.02), (13, 0.26), (50, 1.0)):
        got = B.lifesteal_fraction_for_level(config, level)
        check(abs(got - want) <= 1e-9, "吸血 %d 级比例 %.2f" % (level, want))
    check(
        abs(B.lifesteal_per_hit(config, 2.0, 0.26) - 0.52) <= 1e-9,
        "2 点实际伤害在 0.26 吸血比例下回复 0.52",
    )
    check(
        B.lifesteal_per_hit(config, 100.0, 0.5) == config["LifestealPerHitCap"],
        "单次吸血不超过 LifestealPerHitCap",
    )
    marks = 1.0 / config["PlayerFireInterval"] * config["OpeningProjectileDamage"]
    check(
        marks * B.lifesteal_fraction_for_level(config, 12) < config["LifestealPerSecondCap"],
        "默认导弹 12 级吸血稳态未到每秒上限",
    )
    check(
        marks * B.lifesteal_fraction_for_level(config, 13) > config["LifestealPerSecondCap"],
        "默认导弹 13 级吸血稳态由每秒上限截断",
    )

    print("BALANCE_MODEL %d PASS / %d FAIL" % (passed, len(problems)))
    for problem in problems:
        print("PROBLEM " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
