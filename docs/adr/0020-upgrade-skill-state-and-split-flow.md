# 0020 升级技能：本局状态放 GameMode，效果在函数库，数值在配置

## 状态

已采用，2026-12-17。

## 背景

- 票 #46 要求冲击波、裂变飞弹作为导弹线升级技能进三选一，镰刀线另有专属卡。
- 这三类卡都有跨帧的本局状态：冲击波要不要能再放、裂变每级出几颗、镰刀转速与范围加了多少。
- 蓝图里散着存这类状态，会和开局重置、结算清零、按武器门控的判断各写一遍，容易走偏。

## 决策

1. 本局状态五项放 `BP_GameMode`：`RunShockwaveLevel`、`RunShockwaveReadyTime`、`RunSplitLevel`、`RunBladeSpeedBonus`、`RunBladeRadiusBonus`。升级只往上加，开局由对局初始化清零。
2. 卡池仍是 ADR-0019 的一张 C++ 表，本票加四条权重：`UpgradeWeightShockwave`、`UpgradeWeightSplit`、`UpgradeWeightBladeSpeed`、`UpgradeWeightBladeRadius`。冲击波与裂变只进导弹局，两条镰刀卡只进镰刀局，没选的那把武器的卡不进池。
3. 卡 id 接在 T7 之后：6 冲击波、7 裂变、8 刃转速、9 刃范围。应用仍在 `ApplyUpgradeOption` 的 switch 里，不新增入口。
4. 冲击波由 `TryFireShockwave` 释放，挂在 `BP_PlayerCharacter` 的 `EventTick` 链上：有等级且冷却到点才放，位置取玩家、半径 `UpgradeShockwaveRadius` 做球形 overlap，对带 `TakeHit` 的敌人按 `UpgradeShockwaveDamage × 等级` 逐个调，然后把 `RunShockwaveReadyTime` 推到现在加 `UpgradeShockwaveCooldown`。
5. 裂变飞弹：主弹 `bCanSplit` 的 CDO 为 True，命中后 `TakeHit → SpawnSplitMissiles → DestroyActor`，`Source` 接 Self 当母弹。小弹数 `UpgradeSplitCount × RunSplitLevel`，伤害按母弹 `Damage × UpgradeSplitDamageScale`，绕母弹朝向按 `UpgradeSplitAngle` 摊开；生成时把 `bCanSplit` 写 False，小弹不再分裂。
6. 镰刀专属卡选定即刻重装环绕刃：写下 `RunBlade*Bonus` 后马上调 `ApplyBladeOrbit` 用累计加成重建，不等下一关、不靠 Tick 慢慢追上。
7. 数值全部读 `BP_GameConfig`：`UpgradeShockwaveDamage/Radius/Cooldown`、`UpgradeSplitCount/Angle/DamageScale`、`UpgradeBladeSpeedAdd/UpgradeBladeRadiusAdd` 与上述四条权重。脚本里不写死。
8. 门禁加 `upgrade_skill_check`：核五项变量在、`TryFireShockwave` 在 EventTick 链上、`SpawnSplitMissiles` 的上下游与 Self 接线、主弹 CDO `bCanSplit`、C++ 四条权重、`ApplyBladeOrbit` 至少三处调用。

## 后果

- 调冲击波和分裂的手感只改配置，改卡池只改 C++ 卡表与权重。
- `BP_GameMode` 多五个本局字段，开局初始化与重开要一起清；门禁只核字段存在，清零靠 PIE 短跑与正式默认核对。
- 冲击波的范围伤害在 C++ 里遍历敌人结算，不经过武器蓝图；要做特效、音效、镜头抖动得另挂表现层。
- 分裂小弹继承母弹的 `LaunchSpeed` 与缩放后的 `Damage`，母弹的其它参数不改，改母弹表现会同时影响小弹。

## 张力

- 武器进化（导弹整弹升级成更强的弹种）未做，仍留后续票。
- PIE 只能核冲击波被调到、分裂链路接线对；范围扣血与手感数字要人工试玩确认。