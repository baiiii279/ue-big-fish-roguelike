# -*- coding: utf-8 -*-
"""Formal default numbers for the new project. Restore after any temp override."""
from __future__ import annotations

from typing import Any

# Paths (new project)
CFG_ASSET = "/Game/Game/Data/BP_GameConfig"
CFG_CDO = "/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C"
WAVE_ASSET = "/Game/Game/Waves/BP_WaveSpawner"
WAVE_CDO = "/Game/Game/Waves/BP_WaveSpawner.Default__BP_WaveSpawner_C"
PAWN_CLASS = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter_C"
GM_CLASS = "/Game/Game/Core/BP_GameMode.BP_GameMode_C"
ENEMY_KINDS = ("Normal", "Fast", "Heavy")
ENEMY_CLASSES = [
    "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
    "/Game/Game/Enemies/BP_Enemy_Fast.BP_Enemy_Fast_C",
    "/Game/Game/Enemies/BP_Enemy_Heavy.BP_Enemy_Heavy_C",
]
ENEMY_BASE_CLASS = "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C"
ENEMY_BASE_ASSET = "/Game/Game/Enemies/BP_EnemyBase"
PROJECTILE_CLASS = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"
WAVE_CLASS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
RESULT_WIDGET = "/Game/Game/UI/WBP_Result.WBP_Result_C"
RESULT_ASSET = "/Game/Game/UI/WBP_Result.WBP_Result"
MAIN_MENU_WIDGET = "/Game/Game/UI/WBP_MainMenu.WBP_MainMenu_C"
ARENA_LEVEL = "/Game/Game/Maps/L_Arena"
MENU_LEVEL = "/Game/Game/Maps/L_MainMenu"

# Gate may only save these config assets after temp overrides / restore.
# 短局只改配置；波次四项与正式值相同，保存刷怪器会重写蓝图包（曾 247649→254355）。
GATE_SAVE_ASSETS = [CFG_ASSET]
GATE_TOUCHED_ASSETS = GATE_SAVE_ASSETS  # alias

# WidgetTree text blocks on WBP_Result (design-time defaults; title is overwritten at runtime)
RESULT_TEXT_WIDGETS = (
    "TxtTitle",
    "TxtMenu",
    "TxtRetry",
    "TxtElapsed",
    "TxtKills",
    "TxtLevel",
    "TxtRunGold",
)

# Props that exist on PIE BP_GameMode (do NOT include EndState / missing names —
# get_properties aborts the whole programmatic sample script if any name is missing).
GM_SAMPLE_PROPS = [
    "Health",
    "MaxHealth",
    "bRunActive",
    "bRunEnded",
    "GateMode",
    "bLevelUpOpen",
    "bManualPaused",
    "Elapsed",
    "XP",
    "Level",
    "bWon",
    "Kills",
]

# Official defaults (do not leave overrides)
FORMAL_CFG: dict[str, Any] = {
    "OpeningProjectileDamage": 20.0,
    "OpeningProjectileSpeed": 1800.0,
    "EnemyMaxHealth": 100.0,
    "EnemyMoveSpeed": 200.0,
    "WaveInterval": 60.0,
    "WaveCount": 8,
    "InitialEnemyCount": 10,
    "EnemyCountPerWave": 5,
    "EnemyContactDamage": 5.0,
    "EnemyContactInterval": 0.5,
    "EnemyContactRadius": 100.0,
    "PlayerMaxHealth": 100.0,
    "BaseXPToLevel": 5,
    "EnemyXP": 1,
    # 升级价与上限：用户定稿值 15/30/50/20、MaxUpgradeLevel=3
    "UpgradePrice_Health": 15,
    "UpgradePrice_Sharp": 30,
    "UpgradePrice_Step": 50,
    "UpgradePrice_HeadStart": 20,
    "MaxUpgradeLevel": 3,
    # 每级加成与金价：迁自 设计/GameConfig数值.json 与配置现值（金价待用户点头）
    "UpgradeMaxHealthAdd": 20.0,
    "UpgradeRunDamageBonus": 5.0,
    "UpgradeMoveSpeedAdd": 40.0,
    "EnemyGold": 1,
    "MidBossGold": 20,
    "BossGold": 40,
    # 三种杂兵的基础生命与移动速度（ADR-0016 授权自定，见 docs/adr/0016）
    "EnemyNormalHealth": 100.0,
    "EnemyNormalMoveSpeed": 200.0,
    "EnemyFastHealth": 60.0,
    "EnemyFastMoveSpeed": 320.0,
    "EnemyHeavyHealth": 260.0,
    "EnemyHeavyMoveSpeed": 130.0,
    # 三种杂兵的刷出权重（6:3:1，ADR-0016 授权自定）
    "EnemyWeightNormal": 6.0,
    "EnemyWeightFast": 3.0,
    "EnemyWeightHeavy": 1.0,
}

FORMAL_WAVE: dict[str, Any] = {
    "WaveInterval": 60.0,
    "WaveCount": 8,
    "InitialEnemyCount": 10,
    "EnemyCountPerWave": 5,
}

# Short-run overrides: force a quick death path (contact). No EnemyCap. No RunDuration end.
SHORT_CFG: dict[str, Any] = {
    "OpeningProjectileDamage": 999.0,
    "OpeningProjectileSpeed": 2500.0,
    "EnemyMaxHealth": 1.0,
    "EnemyMoveSpeed": 1200.0,
    "WaveInterval": 60.0,
    "WaveCount": 8,
    "InitialEnemyCount": 10,
    "EnemyCountPerWave": 5,
    "EnemyContactDamage": 100.0,
    "EnemyContactInterval": 0.05,
    "EnemyContactRadius": 160.0,
    "PlayerMaxHealth": 20.0,
    "BaseXPToLevel": 5,
    "EnemyXP": 1,
}

PLACEHOLDER_TEXT_MARKERS = (
    "文本块",
    "Text Block",
)

EXPECTED_RESULT_BUTTONS = ("回主菜单", "再来一局")
EXPECTED_RESULT_TITLES = ("挑战失败", "通关成功")
EXPECTED_RESULT_PREFIXES = ("时间", "击杀", "等级", "本局金币")


def num_eq(a: Any, b: Any, eps: float = 1e-3) -> bool:
    try:
        return abs(float(a) - float(b)) <= eps
    except Exception:
        return a == b


def check_map(actual: dict, expected: dict, prefix: str) -> tuple[list[str], list[str]]:
    ok, bad = [], []
    for key, want in expected.items():
        got = actual.get(key)
        if num_eq(got, want):
            ok.append("%s.%s=%s" % (prefix, key, want))
        else:
            bad.append("%s.%s want %s got %s" % (prefix, key, want, got))
    return ok, bad
