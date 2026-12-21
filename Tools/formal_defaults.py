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
GI_ASSET = "/Game/Game/Core/GI_GameInstance"
GI_CDO = GI_ASSET + ".Default__GI_GameInstance_C"
START_WEAPON_MISSILE = 0
START_WEAPON_BLADE = 1
ENEMY_KINDS = ("Normal", "Fast", "Heavy")
ENEMY_CLASSES = [
    "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
    "/Game/Game/Enemies/BP_Enemy_Fast.BP_Enemy_Fast_C",
    "/Game/Game/Enemies/BP_Enemy_Heavy.BP_Enemy_Heavy_C",
]
ENEMY_BASE_CLASS = "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C"
ENEMY_BASE_ASSET = "/Game/Game/Enemies/BP_EnemyBase"
# 敌人 CDO 不许持有的玩法数值：一律 BeginPlay 从 BP_GameConfig 读（#31）。
ENEMY_CDO_ZERO_PROPS = (
    "MaxHealth",
    "MoveSpeed",
    "PlayerStopDistance",
    "PlayerApproachBand",
    "SeparationRadius",
    "SeparationSpeed",
    "SeparationDamping",
)
# 这些 CDO 里的 ENEMY_CDO_ZERO_PROPS 必须全 0。Boss/Dummy 不是刷怪器成员，但同样是敌人子类。
ENEMY_ALL_ASSETS = [
    ENEMY_BASE_ASSET,
    "/Game/Game/Enemies/BP_Enemy_Normal",
    "/Game/Game/Enemies/BP_Enemy_Fast",
    "/Game/Game/Enemies/BP_Enemy_Heavy",
    "/Game/Game/Enemies/BP_Enemy_Boss",
    "/Game/Game/Enemies/BP_DummyEnemy",
    "/Game/Game/Enemies/BP_Enemy_Grok",
    "/Game/Game/Enemies/BP_Enemy_GLM",
    "/Game/Game/Enemies/BP_Enemy_GPT",
]
# 精英 Grok（EnemyKind=4）与中途头目 GLM（EnemyKind=5）：只走配置，CDO 不持玩法数值。
ELITE_ASSET = "/Game/Game/Enemies/BP_Enemy_Grok"
MIDBOSS_ASSET = "/Game/Game/Enemies/BP_Enemy_GLM"
ELITE_CLASS = ELITE_ASSET + ".BP_Enemy_Grok_C"
MIDBOSS_CLASS = MIDBOSS_ASSET + ".BP_Enemy_GLM_C"
FINALBOSS_ASSET = "/Game/Game/Enemies/BP_Enemy_GPT"
FINALBOSS_CLASS = FINALBOSS_ASSET + ".BP_Enemy_GPT_C"
# (资产路径, CDO EnemyKind, 必须为 True 的标记组, 必须为 False 的标记组)
# 精英不再有 bElite 标记：冲锋归子类后，基类不留「我是不是精英」这种开关。
SPECIAL_ENEMY_ASSETS = (
    (ELITE_ASSET, 4, (), ("bMidBoss", "bFinalBoss")),
    (MIDBOSS_ASSET, 5, ("bMidBoss",), ("bFinalBoss",)),
    (FINALBOSS_ASSET, 6, ("bFinalBoss",), ("bMidBoss",)),
)
# 这些名字出现即代表「按标记判断身份」的老做法回潮。
RETIRED_ENEMY_FLAGS = ("bElite",)
# 冲锋是精英子类的招式：Charge* 只存在于 BP_Enemy_Grok，基类一个都不许留。
CHARGE_VARS = ("ChargeSpeed", "ChargeCooldown", "ChargeDuration")
CHARGE_OWNER_ASSET = ELITE_ASSET
# 只有持有 Charge* 的资产才核对这三项 CDO 零值，其余资产核对会报缺字段。
ENEMY_CDO_ZERO_PROPS_BY_ASSET = {CHARGE_OWNER_ASSET: CHARGE_VARS}
# 基类里出现这些就等于冲锋又回到基类。
CHARGE_NODE_MARKERS = ("|GetChargeSpeed", "|GetChargeCooldown", "|GetChargeDuration", "%(Float)")
# 基类可覆盖的「本帧有效移动速度」，Tick 位移只认它。
MOVE_SPEED_FUNC = "GetCurrentMoveSpeed"
SPECIAL_SPAWN_FIELDS = (
    "EliteSpawnStartTime",
    "EliteSpawnIntervalTime",
    "EliteSpawnTotal",
    "MidBossSpawnTime",
    "FinalBossSpawnTime",
)

# T2（票 #40）：刷怪器按时间轴出精英与两头目，GPT 出场后停普通刷怪
BOSS_TIMELINE_IMPLEMENTED = True
# 头目血条四处接线：GM 变量/函数、UIFlow 变量/函数、敌人三处 Notify、控件资产。
BOSS_HP_WIRING = {
    "gm_var": "BossHPViewRef",
    "gm_graphs": (
        "NotifyGLMSpawned",
        "NotifyGLMHealth",
        "NotifyGLMDefeated",
        "NotifyGPTSpawned",
        "NotifyGPTHealth",
        "NotifyGPTDefeated",
    ),
    "uiflow_var": "BossHPWidget",
    "uiflow_graphs": ("ShowBossHP", "UpdateBossHP", "HideBossHP"),
    "enemy_calls": (
        "NotifyGLMSpawned",
        "NotifyGLMHealth",
        "NotifyGLMDefeated",
        "NotifyGPTSpawned",
        "NotifyGPTHealth",
        "NotifyGPTDefeated",
    ),
    "widget_asset": "/Game/Game/UI/WBP_BossHP",
}
WEAPON_BASE_ASSET = "/Game/Game/Weapons/BP_WeaponBase"
WEAPON_BASE_CLASS = WEAPON_BASE_ASSET + ".BP_WeaponBase_C"
ORBIT_BLADE_ASSET = "/Game/Game/Weapons/BP_OrbitBlade"
ORBIT_BLADE_CLASS = ORBIT_BLADE_ASSET + ".BP_OrbitBlade_C"
PROJECTILE_BASE_ASSET = "/Game/Game/Weapons/BP_Projectile"
PROJECTILE_BASE_CLASS = PROJECTILE_BASE_ASSET + ".BP_Projectile_C"
NAIVE_WEAPON_PARENT = "/Script/BigFishRoguelike.WeaponBase"

PROJECTILE_CLASS = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C"

WEAPON_PARENTS = {
    WEAPON_BASE_ASSET: NAIVE_WEAPON_PARENT,
    ORBIT_BLADE_ASSET: WEAPON_BASE_CLASS,
    PROJECTILE_BASE_ASSET: "/Script/Engine.Actor",
    "/Game/Game/Weapons/BP_OpeningProjectile": PROJECTILE_BASE_CLASS,
}

ORBIT_BLADE_PROPS = {
    "OrbitRadius": "OrbitBladeRadius",
    "OrbitAngularSpeed": "OrbitBladeAngularSpeed",
    "WeaponDamage": "OrbitBladeDamage",
    "HitInterval": "OrbitBladeHitInterval",
    "ContactRadius": "OrbitBladeContactRadius",
}
WAVE_CLASS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
RESULT_WIDGET = "/Game/Game/UI/WBP_Result.WBP_Result_C"
RESULT_ASSET = "/Game/Game/UI/WBP_Result.WBP_Result"
MAIN_MENU_WIDGET = "/Game/Game/UI/WBP_MainMenu.WBP_MainMenu_C"
ARENA_LEVEL = "/Game/Game/Maps/L_Arena"
MENU_LEVEL = "/Game/Game/Maps/L_MainMenu"
MENU_GM_CLASS = "/Game/Game/Core/BP_MenuGameMode.BP_MenuGameMode_C"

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
    "RunDamageBonus",
    "BladeDamageBonus",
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
    "OpeningProjectileDamage": 2.0,
    "OpeningProjectileSpeed": 1100.0,
    "OpeningProjectileRange": 1000.0,
    "PlayerFireInterval": 0.5,
    "PlayerFireIntervalMin": 0.2,
    "EnemyMaxHealth": 100.0,
    "EnemyMoveSpeed": 200.0,
    "EnemyContactDamage": 1.0,
    "EnemyContactInterval": 0.5,
    "EnemyContactRadius": 100.0,
    "PlayerMaxHealth": 20.0,
    "BaseXPToLevel": 10,
    "EnemyXP": 1,
    "GemPickupRadius": 50.0,
    "GemPickupAnimDuration": 0.2,
    # 升级价与上限：用户定稿值 15/30/50/20、MaxUpgradeLevel=3
    "UpgradePrice_Health": 15,
    "UpgradePrice_Sharp": 30,
    "UpgradePrice_Step": 50,
    "UpgradePrice_HeadStart": 20,
    "MaxUpgradeLevel": 3,
    # 每级加成与金价：迁自 设计/GameConfig数值.json 与配置现值（金价待用户点头）
    "UpgradeMaxHealthAdd": 2.0,
    "UpgradeRunDamageBonus": 0.4,
    "UpgradeBladeDamageBonus": 5.0,
    "UpgradeMoveSpeedAdd": 20.0,
    "UpgradeFireRateAdd": 0.08,
    "UpgradeProjectileSpeedAdd": 110.0,
    "UpgradeLifestealAdd": 0.02,
    "LifestealPerHitCap": 1.0,
    "LifestealPerSecondCap": 1.0,
    "EnemyGold": 1,
    "MidBossGold": 20,
    "BossGold": 40,
    # 三种杂兵的基础生命与移动速度（ADR-0016 授权自定，见 docs/adr/0016）
    "EnemyNormalHealth": 6.0,
    "EnemyNormalMoveSpeed": 190.0,
    "EnemyFastHealth": 4.0,
    "EnemyFastMoveSpeed": 300.0,
    "EnemyHeavyHealth": 16.0,
    "EnemyHeavyMoveSpeed": 125.0,
    # 敌人通用玩法数值：从 BP_EnemyBase CDO 外置（#31），全种类共用一个值
    "PlayerStopDistance": 120.0,
    "PlayerApproachBand": 16.0,
    "EnemySeparationRadius": 100.0,
    "EnemySeparationSpeed": 160.0,
    "EnemySeparationDamping": 0.65,
    # 三种杂兵的刷出权重（6:3:1，ADR-0016 授权自定）
    "EnemyWeightNormal": 6.0,
    "EnemyWeightFast": 3.0,
    "EnemyWeightHeavy": 1.0,
    # 连续刷怪五档（#39）：档位边界秒数、间隔秒、每批只数、场上上限
    "SpawnTierEnd1": 60.0,
    "SpawnTierEnd2": 180.0,
    "SpawnTierEnd3": 300.0,
    "SpawnTierEnd4": 480.0,
    "SpawnInterval1": 0.8,
    "SpawnInterval2": 0.65,
    "SpawnInterval3": 0.55,
    "SpawnInterval4": 0.5,
    "SpawnInterval5": 0.5,
    "SpawnBatch1": 1,
    "SpawnBatch2": 2,
    "SpawnBatch3": 3,
    "SpawnBatch4": 4,
    "SpawnBatch5": 4,
    "SpawnCap1": 30,
    "SpawnCap2": 80,
    "SpawnCap3": 150,
    "SpawnCap4": 150,
    "SpawnCap5": 200,
    # 8:00 起的权重（4:3:3）
    "SpawnWeightNormalLate": 4.0,
    "SpawnWeightFastLate": 3.0,
    "SpawnWeightHeavyLate": 3.0,
    # 精英 Grok（EnemyKind=4）与中途头目 GLM（EnemyKind=5），按 ADR-0026 的 15 分钟时间线出场
    "GrokMaxHealth": 40.0,
    "GrokMoveSpeed": 220.0,
    "GrokChargeSpeed": 900.0,
    "GrokChargeCooldown": 4.0,
    "GrokChargeDuration": 0.3,
    "GrokChargeDamage": 2.0,
    "MidBossMaxHealth": 140.0,
    "MidBossMoveSpeed": 140.0,
    "EliteSpawnStartTime": 120.0,
    "EliteSpawnIntervalTime": 120.0,
    "EliteSpawnTotal": 7,
    "MidBossSpawnTime": 480.0,
    # 最终头目 GPT（EnemyKind=6），12:00 出场并进入 180 秒 Boss 倒计时
    "GptMaxHealth": 4000.0,
    "GptMoveSpeed": 130.0,
    "FinalBossSpawnTime": 720.0,
    "BossCountdownSeconds": 180.0,
    "GptFanVolley": 5,
    "GptFanCooldown": 6.0,
    "GptFanDamage": 2.0,
    "GptFanWindup": 0.8,
    "GptChargeCooldown": 9.0,
    "GptChargeDamage": 3.0,
    "GptChargeSpeed": 900.0,
    "GptChargeWindup": 0.8,
    "GptChargeDuration": 0.5,
    "GptSummonCooldown": 12.0,
    "GptSummonCount": 2,
    "GptSummonTotal": 6,
    "GptSummonHealth": 6.0,
    "GptEnrageHealthRatio": 0.4,
    "GptEnrageCooldownScale": 0.75,
    "GptFanSpreadDeg": 60.0,
    "GptFanProjectileSpeed": 550.0,
    "GptFanProjectileRange": 1800.0,
    "GptFanProjectileRadius": 30.0,
    "GptSkillRecover": 0.4,
    "GptSummonWindup": 0.8,
    "GptSummonRadius": 180.0,
    # 受击无敌与出生保护（ADR-0016 追加裁定）
    "PlayerHurtInvuln": 0.35,
    "SpawnProtectSeconds": 3.0,
    # 玩家基础移速（#5 剩余：移速升级的基准值，取代玩家 CDO 里的 600）
    "PlayerMoveSpeed": 500.0,
    # 环绕刃（#15）：数量/半径/转速/伤害/接触间隔/接触半径
    "OrbitBladeCount": 2,
    "OrbitBladeRadius": 140.0,
    "OrbitBladeAngularSpeed": 180.0,
    "OrbitBladeDamage": 8.0,
    "OrbitBladeHitInterval": 0.4,
    "OrbitBladeContactRadius": 40.0,
    # 三选一质变卡（#45）：卡池权重与每级效果
    "UpgradeWeightDamage": 3.0,
    "UpgradeWeightHealth": 3.0,
    "UpgradeWeightSpeed": 3.0,
    "UpgradeWeightMultiShot": 2.0,
    "UpgradeWeightBlade": 2.0,
    "UpgradeWeightSpread": 2.0,
    "UpgradeMultiShotAdd": 1,
    "UpgradeSpreadAdd": 15.0,
    "UpgradeMultiShotFanStep": 12.0,
    "UpgradeBladeAdd": 1,
    # 升级技能（#46）：冲击波、裂变飞弹、镰刀专属
    "UpgradeShockwaveDamage": 25.0,
    "UpgradeShockwaveRadius": 350.0,
    "UpgradeShockwaveCooldown": 4.0,
    "UpgradeWeightShockwave": 2.0,
    "UpgradeSplitAngle": 25.0,
    "UpgradeSplitDamageScale": 0.6,
    "UpgradeWeightSplit": 2.0,
    "UpgradeSplitCount": 2,
    "UpgradeBladeSpeedAdd": 60.0,
    "UpgradeBladeRadiusAdd": 40.0,
    "UpgradeWeightBladeSpeed": 2.0,
    "UpgradeWeightBladeRadius": 2.0,
    "UpgradeWeightFireRate": 3.0,
    "UpgradeWeightProjectileSpeed": 3.0,
    "UpgradeWeightLifesteal": 3.0,
    "TowerCount": 8,
    "TowerFirstSpawnTime": 45.0,
    "TowerSpawnInterval": 75.0,
    "TowerMaxHealth": 60.0,
    "TowerBuffDamagePct": 0.4,
    "TowerBuffAttackSpeedPct": 0.4,
    "TowerBuffLifestealPct": 0.03,
    "TowerBuffMoveSpeedPct": 0.15,
    "TowerBuffHealthAdd": 6.0,
    "TowerBuffExtraProjectiles": 1,
    "TowerBuffExtraBlades": 1,
    "TowerBuffWeightDamage": 6.0,
    "TowerBuffWeightAttackSpeed": 6.0,
    "TowerBuffWeightEvolution": 6.0,
    "TowerBuffWeightLifesteal": 1.0,
    "TowerBuffWeightHealth": 1.0,
    "TowerBuffWeightMoveSpeed": 1.0,
    "TowerPlayerMinDistance": 600.0,
    "TowerEdgeMargin": 300.0,
    "TowerSpacingMin": 400.0,
    "TowerHitRadius": 120.0,
    "TowerRandomSeed": 0,
    # 受击表现（#43）：血条停留、飘字寿命、闪白时长
    "EnemyHPBarShowTime": 2.0,
    "DamageTextLife": 0.9,
    "HitFlashTime": 0.12,
    # 程序化动画（#50）：待机呼吸、走路弹跳、摆动幅度、混合速度
    "AnimIdleBobAmp": 6.0,
    "AnimIdleBobFreq": 0.8,
    "AnimWalkBobAmp": 14.0,
    "AnimWalkBobFreq": 2.6,
    "AnimSwayAngle": 6.0,
    "AnimNodAngle": 5.0,
    "AnimTailAngle": 8.0,
    "AnimSquash": 0.06,
    "AnimBlendSpeed": 6.0,
    "AnimWalkSpeedRef": 40.0,
    # 音频（#51）：BGM 音量
    "BgmVolume": 0.65,
}

FORMAL_CLASS_CFG: dict[str, str] = {
    "GptFanProjectileClass": "/Game/Game/Weapons/BP_EnemyProjectile.Default__BP_EnemyProjectile_C",
    "GptSummonEnemyClass": "/Game/Game/Enemies/BP_Enemy_Normal.Default__BP_Enemy_Normal_C",
    "GptWarningActorClass": "/Game/Game/Enemies/BP_GptSkillWarning.Default__BP_GptSkillWarning_C",
}

FORMAL_WAVE: dict[str, Any] = {
    "SpawnTierEnd1": 60.0,
    "SpawnTierEnd2": 180.0,
    "SpawnTierEnd3": 300.0,
    "SpawnTierEnd4": 480.0,
    "SpawnInterval1": 1.5,
    "SpawnInterval2": 1.0,
    "SpawnInterval3": 0.8,
    "SpawnInterval4": 0.6,
    "SpawnInterval5": 0.5,
    "SpawnBatch1": 1,
    "SpawnBatch2": 2,
    "SpawnBatch3": 3,
    "SpawnBatch4": 4,
    "SpawnBatch5": 4,
    "SpawnCap1": 30,
    "SpawnCap2": 80,
    "SpawnCap3": 150,
    "SpawnCap4": 150,
    "SpawnCap5": 200,
    "SpawnWeightNormalLate": 4.0,
    "SpawnWeightFastLate": 3.0,
    "SpawnWeightHeavyLate": 3.0,
}

# Short-run overrides: force a quick death path (contact). No EnemyCap. No RunDuration end.
SHORT_CFG: dict[str, Any] = {
    "OpeningProjectileDamage": 0.0,
    "OpeningProjectileSpeed": 2500.0,
    "EnemyMaxHealth": 1.0,
    "EnemyMoveSpeed": 1200.0,
    "EnemyContactDamage": 100.0,
    "EnemyContactInterval": 0.05,
    "EnemyContactRadius": 160.0,
    "PlayerMaxHealth": 20.0,
    "BaseXPToLevel": 5,
    "EnemyXP": 1,
    "EnemySeparationRadius": 140.0,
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
