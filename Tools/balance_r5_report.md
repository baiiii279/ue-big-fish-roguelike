# 改版 5 数值模型样例报告

由 `python Tools/balance_model.py report` 重算。报告不含运行时间，结果只由 `Tools/balance_r5.json` 与 `Tools/formal_defaults.py` 决定。

## 结论

种子 112：4/8 塔在 Boss 出场后 133.50 秒击杀，余量 46.50 秒；3/8 塔结果为超时，结束时 Boss 剩 291.44 / 4000 血。

目标：4/8 在 180 秒内击杀且余量不少于 30 秒；3/8 或更少不能稳定通关；同一输入结果完全一致。

## 单路线结果（种子 112）

| 路线 | 结果 | 击杀耗时 s | 余量 s | 结束 Boss 血 | 全程承伤 | Boss 阶段承伤 | 结束 HP / Boss 出场 HP | 结束于 s | 等级 | 完成塔 | 塔 Buff |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0/8 | 阵亡 | — | — | 4000 | 61.17 | 0 | -0.01 / — | 501.25 | 8 | 0 | — |
| 2/8 | 超时 | — | — | 1434.95 | 190.47 | 87.18 | 23.86 / 23.95 | 900 | 14 | 2 | damage、attack_speed |
| 3/8 | 超时 | — | — | 291.44 | 192.69 | 90.16 | 23.87 / 23.95 | 900 | 17 | 3 | damage、attack_speed、damage |
| 4/8 | 通关 | 133.5 | 46.5 | 0 | 169.54 | 67.52 | 23.97 / 23.95 | 853.5 | 19 | 4 | damage、attack_speed、damage、attack_speed |
| 8/8 | 通关 | 29 | 151 | 0 | 71.3 | 9.8 | 26 / 26 | 749 | 25 | 8 | damage、attack_speed、damage、attack_speed、damage、damage、damage、damage |

“全程承伤”是吸血回复前的累计承伤，因此可高于最大生命；“Boss 阶段承伤”从 12:00 起算。

## 种子扫描（种子 0–19）

| 路线 | 场次 | 通关 | 阵亡 | 超时 | 胜率 % | 击杀中位 s | 击杀 P95 s | 最小余量 s | 余量中位 s | 平均等级 | 平均承伤 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3/8 | 20 | 0 | 0 | 20 | 0 | — | — | — | — | 17 | 192.7 |
| 4/8 | 20 | 20 | 0 | 0 | 100 | 121.75 | 133.5 | 46.5 | 58.25 | 19.9 | 164.5 |
| 8/8 | 20 | 20 | 0 | 0 | 100 | 25 | 40.75 | 139.25 | 155 | 25 | 70.2 |

P95 为最近秩；平均承伤同样含吸血回复前数值。单种子结果是判定口径，扫描用于看随机塔 Buff 抽取下的稳健性。

扩样 100 个种子：4/8 通关 97、阵亡 0、超时 3；3/8 通关 0、阵亡 0、超时 100。4/8 不是每个种子都通关，胜率不是 100% 的断言。

## 等级与经验曲线（种子 112，4/8 塔）

`XPToNext(Level) = BaseXPToLevel × (Level + 1)`，`BaseXPToLevel = 10`。

| 事件 | 等级 | 时间 s | 选取卡 | 下一档 XP |
|---|---|---|---|---|
| 起始 | 0 | — | — | 10 |
| 升级 | 1 | 19 | damage | 20 |
| 升级 | 2 | 50 | attack_speed | 30 |
| 升级 | 3 | 95 | lifesteal | 40 |
| 升级 | 4 | 147.5 | health | 50 |
| 升级 | 5 | 184.25 | damage | 60 |
| 升级 | 6 | 222.25 | attack_speed | 70 |
| 升级 | 7 | 254 | move_speed | 80 |
| 升级 | 8 | 288.75 | projectile_speed | 90 |
| 升级 | 9 | 316.5 | damage | 100 |
| 升级 | 10 | 343.75 | attack_speed | 110 |
| 升级 | 11 | 373.5 | lifesteal | 120 |
| 升级 | 12 | 404.5 | health | 130 |
| 升级 | 13 | 438.25 | damage | 140 |
| 升级 | 14 | 470.75 | attack_speed | 150 |
| 升级 | 15 | 511.25 | move_speed | 160 |
| 升级 | 16 | 552 | projectile_speed | 170 |
| 升级 | 17 | 598.25 | damage | 180 |
| 升级 | 18 | 645.25 | attack_speed | 190 |
| 升级 | 19 | 695 | lifesteal | 200 |

升级路线按 `baseline.route` 循环：damage → attack_speed → lifesteal → health → damage → attack_speed → move_speed → projectile_speed。

## 初版参数基线

以下键名与后续 `BP_GameConfig` / `formal_defaults.FORMAL_CFG` 字段一一对应；当前未同步的字段见末尾“与正式配置的差异”。

### 基础战斗

| 字段 | 初版值 |
|---|---|
| PlayerMaxHealth | 20 |
| EnemyContactDamage | 1 |
| PlayerHurtInvuln | 0.35 |
| SpawnProtectSeconds | 3 |
| PlayerMoveSpeed | 500 |
| PlayerFireInterval | 0.5 |
| PlayerFireIntervalMin | 0.2 |
| OpeningProjectileDamage | 2 |
| OpeningProjectileSpeed | 1100 |
| OpeningProjectileRange | 1000 |
| EnemyContactInterval | 0.5 |
| EnemyContactRadius | 100 |

### 成长卡与经验

| 字段 | 初版值 |
|---|---|
| UpgradeRunDamageBonus | 0.4 |
| UpgradeMaxHealthAdd | 2 |
| UpgradeMoveSpeedAdd | 20 |
| UpgradeFireRateAdd | 0.08 |
| UpgradeProjectileSpeedAdd | 110 |
| UpgradeLifestealAdd | 0.02 |
| LifestealPerHitCap | 1 |
| LifestealPerSecondCap | 1 |
| BaseXPToLevel | 10 |
| EnemyXP | 1 |

### 普通敌人与时间线

| 字段 | 初版值 |
|---|---|
| EnemyNormalHealth | 6 |
| EnemyNormalMoveSpeed | 190 |
| EnemyFastHealth | 4 |
| EnemyFastMoveSpeed | 300 |
| EnemyHeavyHealth | 16 |
| EnemyHeavyMoveSpeed | 125 |
| FinalBossSpawnTime | 720 |
| BossCountdownSeconds | 180 |
| EliteSpawnStartTime | 120 |
| EliteSpawnIntervalTime | 120 |
| EliteSpawnTotal | 7 |
| MidBossSpawnTime | 480 |
| GrokMaxHealth | 40 |
| GrokMoveSpeed | 220 |
| GrokChargeCooldown | 4 |
| GrokChargeDamage | 2 |
| MidBossMaxHealth | 140 |
| MidBossMoveSpeed | 140 |

### Boss GPT

| 字段 | 初版值 |
|---|---|
| GptMaxHealth | 4000 |
| GptMoveSpeed | 130 |
| GptFanVolley | 5 |
| GptFanCooldown | 6 |
| GptFanDamage | 2 |
| GptFanWindup | 0.8 |
| GptChargeCooldown | 9 |
| GptChargeDamage | 3 |
| GptChargeSpeed | 900 |
| GptChargeWindup | 0.8 |
| GptChargeDuration | 0.5 |
| GptSummonCooldown | 12 |
| GptSummonCount | 2 |
| GptSummonTotal | 6 |
| GptSummonHealth | 6 |
| GptEnrageHealthRatio | 0.4 |
| GptEnrageCooldownScale | 0.75 |

### 目标塔与强 Buff

| 字段 | 初版值 |
|---|---|
| TowerCount | 8 |
| TowerFirstSpawnTime | 45 |
| TowerSpawnInterval | 75 |
| TowerMaxHealth | 60 |
| TowerBuffDamagePct | 0.4 |
| TowerBuffAttackSpeedPct | 0.4 |
| TowerBuffLifestealPct | 0.03 |
| TowerBuffMoveSpeedPct | 0.15 |
| TowerBuffHealthAdd | 6 |
| TowerBuffExtraProjectiles | 1 |
| TowerBuffWeightDamage | 6 |
| TowerBuffWeightAttackSpeed | 6 |
| TowerBuffWeightEvolution | 6 |
| TowerBuffWeightLifesteal | 1 |
| TowerBuffWeightHealth | 1 |
| TowerBuffWeightMoveSpeed | 1 |

塔 Buff 抽取权重在基线中的比例为攻击、攻速、进化各 6，吸血、生命、移速各 1；每次三选一不重复，同一选项可跨塔叠加。

## 统一操作模型

所有路线共用同一组操作假设；它们是模型的显式参数，不是游戏配置。后续 PIE 抽样若与模型有偏差，先改这些假设或公式，再重算基线。

| 操作参数 | 值 |
|---|---|
| contact_share | 0.0005 |
| aim_uptime_horde | 0.8 |
| aim_uptime_boss | 0.9 |
| extra_hit_boss | 0.4 |
| extra_hit_horde | 0.4 |
| boss_focus_share | 0.85 |
| special_focus_share | 0.6 |
| fan_hit_rate | 0.15 |
| charge_hit_rate | 0.15 |
| grok_charge_hit_rate | 0.15 |
| tower_focus_share | 0.6 |
| tower_approach_distance | 2500 |

含义：contact_share 为任意时刻处于接触半径内的存活敌人占全部存活敌人的比例；aim_uptime_* 为有效命中率；extra_hit_* 为每层武器进化对单体或群体 DPS 的等效增益；boss_focus_share、special_focus_share、tower_focus_share 为对 Boss、精英/头目、塔的 DPS 分配比例；fan_hit_rate、charge_hit_rate、grok_charge_hit_rate 为每次扇形弹幕单弹、冲锋、Grok 冲锋的期望命中率；tower_approach_distance 为每座塔的平均跑动距离。

## 与正式配置的差异

以下字段尚未与当前 `Tools/formal_defaults.py` 的 `FORMAL_CFG` 同步。后续票把基线写入 `BP_GameConfig` 与 `FORMAL_CFG` 后，本表会自动缩短；`--report` 重算即可。

| 字段 | 基线值 | 当前正式值 |
|---|---|---|
| BaseXPToLevel | 10 | 5 |
| BossCountdownSeconds | 180 | — |
| EnemyContactDamage | 1 | 5 |
| EnemyFastHealth | 4 | 60 |
| EnemyFastMoveSpeed | 300 | 320 |
| EnemyHeavyHealth | 16 | 260 |
| EnemyHeavyMoveSpeed | 125 | 130 |
| EnemyNormalHealth | 6 | 100 |
| EnemyNormalMoveSpeed | 190 | 200 |
| FinalBossSpawnTime | 720 | 900 |
| GptChargeCooldown | 9 | — |
| GptChargeDamage | 3 | — |
| GptChargeDuration | 0.5 | — |
| GptChargeSpeed | 900 | — |
| GptChargeWindup | 0.8 | — |
| GptEnrageCooldownScale | 0.75 | — |
| GptEnrageHealthRatio | 0.4 | — |
| GptFanCooldown | 6 | — |
| GptFanDamage | 2 | — |
| GptFanVolley | 5 | — |
| GptFanWindup | 0.8 | — |
| GptMaxHealth | 4000 | 2400 |
| GptSummonCooldown | 12 | — |
| GptSummonCount | 2 | — |
| GptSummonHealth | 6 | — |
| GptSummonTotal | 6 | — |
| GrokChargeDamage | 2 | 25 |
| GrokMaxHealth | 40 | 240 |
| LifestealPerHitCap | 1 | — |
| LifestealPerSecondCap | 1 | — |
| MidBossMaxHealth | 140 | 1200 |
| OpeningProjectileDamage | 2 | 20 |
| OpeningProjectileRange | 1000 | — |
| OpeningProjectileSpeed | 1100 | 1800 |
| PlayerFireInterval | 0.5 | — |
| PlayerFireIntervalMin | 0.2 | — |
| PlayerHurtInvuln | 0.35 | 0.6 |
| PlayerMaxHealth | 20 | 100 |
| TowerBuffAttackSpeedPct | 0.4 | — |
| TowerBuffDamagePct | 0.4 | — |
| TowerBuffExtraProjectiles | 1 | — |
| TowerBuffHealthAdd | 6 | — |
| TowerBuffLifestealPct | 0.03 | — |
| TowerBuffMoveSpeedPct | 0.15 | — |
| TowerBuffWeightAttackSpeed | 6 | — |
| TowerBuffWeightDamage | 6 | — |
| TowerBuffWeightEvolution | 6 | — |
| TowerBuffWeightHealth | 1 | — |
| TowerBuffWeightLifesteal | 1 | — |
| TowerBuffWeightMoveSpeed | 1 | — |
| TowerCount | 8 | — |
| TowerFirstSpawnTime | 45 | — |
| TowerMaxHealth | 60 | — |
| TowerSpawnInterval | 75 | — |
| UpgradeFireRateAdd | 0.08 | — |
| UpgradeLifestealAdd | 0.02 | — |
| UpgradeMaxHealthAdd | 2 | 20 |
| UpgradeMoveSpeedAdd | 20 | 40 |
| UpgradeProjectileSpeedAdd | 110 | — |
| UpgradeRunDamageBonus | 0.4 | 5 |

## 使用方式

```
python Tools/test_balance_model.py
python Tools/balance_model.py report
python Tools/balance_model.py case --towers 4 --seed 112
python Tools/balance_model.py sweep --towers 3 --seeds 20
```

后续票引用方式：改数值只改 `Tools/balance_r5.json` 或同步正式配置，然后重跑自检与 `report`；模型函数 `simulate()`、`sweep()`、`xp_to_next()`、`tower_spawn_times()`、`load_config()` 可直接导入。

## 限制与未验证项

- 这是聚合数值模型，不是 PIE 实测；结果的正确性取决于上面的操作假设，必须与后续 PIE 抽样一起作为证据。
- v1 只建模默认的开局导弹武器；镰刀、环绕刃、质变卡（多重、扩散、冲击波、裂变、转刃、加范围）与吸血单次上限在 AoE 下的真实表现未纳入。
- 未进入聚合公式的字段：`OpeningProjectileSpeed`、`OpeningProjectileRange`、`UpgradeProjectileSpeedAdd` 不影响当前 DPS，弹速与有限射程由 #114/#119 的 PIE 读数补证；`GrokMoveSpeed`、`GptMoveSpeed`、`GrokChargeSpeed`、`GptChargeSpeed`、`GptFanWindup`、`GptChargeWindup`、`GptChargeDuration` 只输出初版值。`PlayerMoveSpeed` 与 `UpgradeMoveSpeedAdd` 只通过跑塔时间进入公式。
- 敌人和 Boss 技能按期望 DPS 处理，没有逐弹、逐次冲锋、逐次预警与走位几何；预警时长与冲锋速度只给出初版值。
- 精英与 GLM 命中死亡按 `EnemyXP` 给经验；Boss 与召唤物不给经验。
- 塔 Buff 的三选一用可复现的加权无放回抽样；操作路线固定优先伤害、攻速、进化。随机种子不同可能得到不同 Buff 组合，扫描表已展示离散程度。
- 默认对局按 900 秒结束条件（12:00 出场 + 180 秒倒计时）计算；15:00 之后没有继续模拟。
