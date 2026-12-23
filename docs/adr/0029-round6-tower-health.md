# 0029 改版 6：目标塔按座次血量与镰刀路线未达标

## 状态

已采用，2026-12-21。#138 落地；镰刀路线未达标与待武器/塔平衡票的条款、`blade_tower_share=0.11` 假设已由 ADR-0032（2026-12-22）取代，其余仍有效。

## 背景

删除 Grok、GLM 后目标塔仍共用单一 TowerMaxHealth=60。塔 Buff 乘算叠起来后，后期几座塔不到 2 秒就被击倒，#138 要求改成按座次血量、生成即固定、不回血，并让导弹与镰刀路线每座塔至少打 30 秒，目标 30–45 秒。

## 决策

- BP_GameConfig 删除 TowerMaxHealth，新增 8 个 float：TowerMaxHealth1..8 = 100、140、230、350、560、880、1400、2150。balance_r5.json、formal_defaults.FORMAL_CFG、BP_GameConfig 三处同值，C++ 与蓝图不另存数值。
- TickTowerTimeline 按下一座的座次读 TowerMaxHealth{座次+1}；ABigFishTargetTower::InitializeTower 只在未初始化时生效（已击败、MaxHealth>0 或 Health>0 都直接返回），生成后不会重置血量，也没有回血入口。
- 模型 simulate() 支持 missile / blade 两种武器与 blade_route。预期击杀时间取 8/8 路线、seed 112、到达该塔开始输出到击倒的战斗秒数，升级与塔 Buff 取自同一次模拟。导弹路线八座塔为 35.75、35.75、36.5、36.5、39.25、38.25、37.75、38.0 秒，达标。
- 同一套血量下镰刀路线只要 9.5、6.75、6.25、5.25、4.75、3.75、3.75、4.0 秒，未满足 30–45 秒。原因是当前武器数值：2 刃 × 8 伤害 / 0.4 秒命中间隔，伤害卡每级 +5，导弹为 +0.4，塔 Buff 再乘算。本票不改武器数值；按 lead 口径以默认导弹路线定血量，报告保留镰刀未达标，不伪报验收完成，另开武器/塔平衡票处理。blade_horde_uptime=0.8、blade_boss_uptime=0.6、blade_tower_share=0.11 是聚合模型的操作假设，尚未用 PIE 校准。
- 复核原平衡目标：seed 112 的 4/8 塔仍在 Boss 出场后 133.5 秒击杀、余量 46.5 秒，3/8 超时且 Boss 剩 408.93/4000；20 种子 4/8 胜率 100%、P95 133.5 秒、最小余量 46.5 秒，3/8 胜率 0；100 种子 4/8 通关 97。12:00 Boss 倒计时、15:00、塔奖励、75 秒生成间隔与 12:00 清场都不变。

## 后果

- 默认导弹路线每座塔的预期战斗时长为 35.75–39.25 秒；首座塔血量从 60 提到 100，末座 2150。
- 镰刀路线同血量远快于目标，属未满足验收；不能在报告或票面写成通过。
- 新增 round2_check --phases towerhp 的 PIE 抽样：注入模型到达状态，量满命中实机击杀时间，与模型单目标时间（预期击杀时间 × aim_uptime_boss 0.9 × tower_focus_share 0.6）比对；未跑时如实记未验。
- balance_r5.json 增 blade_route 与 blade_* 三个操作参数；spawn_pacing_check 的 FORMAL_CFG 成员数改为 168 并同步非节奏字段指纹。
