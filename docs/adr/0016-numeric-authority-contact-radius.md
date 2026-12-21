# 0016 数值决定权移交 Chief，首个裁定：接触半径 160→100

## 状态

已采用，2026-12-14。精英 Grok 与其冲锋追加裁定由 ADR-0028 取代（Grok 已删除）。

## 背景

旧规矩「游戏数值只由用户定」导致数值悬案阻塞排期：`PlayerStopDistance=120 < EnemyContactRadius=160` 的倒挂（敌人永远站在伤害区内，实测掉血 21–52 HP/s，开局数秒必死）给了 A/B/C 三案，等用户拍板超过一天，W1 无法派发。用户 2026-12-14 原话「接下来的数值你来决定」。

## 决策

1. 数值决定权移交 Chief：直接拍板、写 ADR 留痕、群里告知；用户可随时否决改回。数值仍只放 `BP_GameConfig` 单一来源，这条不变。
2. 首个裁定，选 A 案：`EnemyContactRadius` 160→100。敌人停在 120 就打不到玩家，只有玩家主动贴近或敌人追击瞬间才结算接触伤害。`EnemyContactDamage` 维持 5，`PlayerStopDistance` 维持 120（C 案的减伤不做，先看 A 案手感）。
3. 缺陷34（#25，纯节点双拉重算导致死亡阈值实为 Health≤2×Damage）是代码缺陷不是数值问题，修复后死亡阈值恢复 Health≤0，不借本 ADR 调任何血量数值。

## 后果

- `BP_GameConfig` 与 `Tools/formal_defaults.py` 的 FORMAL_CFG 同步改，门禁 25 项校验口径随之更新。
- 后续数值（GLM/精英出场时机、三杂兵属性等）由 Chief 在对应票里直接定并记入 ADR 或票面，不再等拍板。

来源：2026-12-14 用户授权原话，与 Gate 终验报告 wave3a-final-20261214.txt 的掉血实测。

## 追加裁定 2026-12-15：三种杂兵的基础属性

#31 要求「数值进 BP_GameConfig，按 ADR-0016 授权直接定」，本 ADR 记下首版数值。相对普通型的比例是设计意图，不是公式。

| 类型 | 生命 | 移动速度 | 相对普通 |
|---|---|---|---|
| 普通 Claude | 100 | 200 | 基准，与现网一致 |
| 快速 Gemini | 60 | 320 | 快 60%，脆 40% |
| 重型 千问 | 260 | 130 | 肉 2.6 倍，慢 35% |

配置键：EnemyNormalHealth / EnemyNormalMoveSpeed / EnemyFastHealth / EnemyFastMoveSpeed / EnemyHeavyHealth / EnemyHeavyMoveSpeed，全部 float，落在 BP_GameConfig，FORMAL_CFG 同步到 31 项。

不进配置的部分：分离半径 100、分离速度 160、分离阻尼 0.65、接触伤害 5 / 间隔 0.5 / 半径 100 维持现有 Enemy* 单值，三类型共用；等实际手感需要区分再逐项外置。

来源：Chief 2026-12-14 授权（本 ADR 第 1 条），2026-12-15 落笔。

## 追加裁定 2026-12-15：精英 Grok 的冲锋不受接近带减速

#12 实测接线正确（ChargeSpeed=900 跑出位移峰值 921.2），但正式 GrokChargeCooldown=4 时首窗口落在 Grok 已贴身之后，且位移统一乘接近带 MapRangeClamped 系数（贴身≈0.024），实战看不到冲锋。

裁定：选 2——冲锋窗口内（InRange(ChargePhase % ChargeCooldown, 0, ChargeDuration) 为真）位移系数取 1，跳过接近带系数；非冲锋段保持原样。GrokChargeSpeed=900、GrokChargeCooldown=4 数值不动。备选 1（冷却 4→1.5）只是把首窗口凑到贴身之前，贴身时机一变又会失效，不采用。

## 追加裁定 2026-12-15：接触伤害全局受击间隔、开局保护、第 8 波小怪

现状（Tools/out/wave5-20261215.txt）：开局 9-10 只近战 1.5–2.5 秒贴脸，每只每 0.5 秒扣 5，无任何无敌帧，站着不动 4.2 秒清空 100 血；多敌同帧叠加暴扣（缺陷 A）。

裁定：
- 玩家受接触伤害后获得 0.6 秒全局无敌：对所有敌人共用一个受击计时，不足 0.6 秒再受击不结算。新配置键 PlayerHurtInvuln = 0.6。
- 开局 3 秒出生保护：Elapsed < 3.0 时不结算接触伤害。新配置键 SpawnProtectSeconds = 3.0。
- EnemyContactDamage=5、EnemyContactInterval=0.5、InitialEnemyCount=10 不动。
- 升级弹窗期间世界暂停是门控设计（#9），不改；测试需要跳过时按现有 PropsLease 借值处理。
- #14 第 8 波是否仍刷小怪：仍按现有波次公式刷小怪，GPT 与它们同场，不替代。

## 追加裁定 2026-12-15：先机（HeadStartLv）效果定为三项初始属性各加一档

#29 缺陷 11：先机买后局内零消费。设计文档写「先机效果未定，不要编造」，现由 Chief 裁定：先机每级把开局三项初始属性各加 1 档，与局内选一次对应升级同值，复用现有三项数值，不新增配置字段：

- 初始生命上限 += UpgradeMaxHealthAdd × HeadStartLv（20 × 级）
- 初始伤害 += UpgradeRunDamageBonus × HeadStartLv（5 × 级）
- 初始移速 += UpgradeMoveSpeedAdd × HeadStartLv（40 × 级）

不采用旧抄录 MetaHeadStartPerLevel=5。实现折入 TryStartRun/TryApplyRunInit 的初始三式。
