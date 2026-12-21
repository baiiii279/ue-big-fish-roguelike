# 0028 改版 6：删除 Grok、GLM 与精英/中途头目

## 状态

已采用，2026-12-21。#133 落地。取代 ADR-0010、0013、0016、0017、0021、0026 中关于精英 Grok、中途头目 GLM 及其分类、血条、通知、配置的条款。

## 背景

改版 6 只保留普通、快速、重型三怪与最终 Boss GPT。Grok、GLM 的专属外观、攻击、配置、血条通知与测试让刷怪和 HUD 分支不断增多。

## 决策

- 敌人只有普通、快速、重型三怪与 GPT。Grok、GLM 的蓝图、外观资产、源素材、专属配置字段、冲锋与中途头目路径及测试全部删除，不留停用开关、占位空壳或替代敌人。
- `BP_WaveSpawner` 只保留 GPT 时间门（`FinalBossSpawnTime`、`bGptSpawned`）和普通怪连续刷怪。12:00 后不再新刷普通怪；击杀 GPT、倒计时归零与玩家死亡的胜负流程不变。
- 小地图只按玩家、普通怪、GPT、塔四类绘制，GPT 用 `bFinalBoss` 归为 Boss。敌人血条与伤害飘字只给 GPT（`EnemyKind >= 6`），普通三怪受击只闪白。
- 数值不变：45 秒首塔、每 75 秒一座共 8 座塔；GPT 12:00 出场，Boss 倒计时 180 秒，总时长 15:00。
- 历史 ADR 保留原文并标明相关条款被本条取代。

## 后果

- `BP_GameConfig` 删除 Grok、MidBoss、EliteSpawn 字段；`BP_EnemyBase` 删除 `bMidBoss`、`InitEnemyChargeData` 与 `NotifyGLM*` 路径；`BP_GameMode` 删除 `NotifyGLM*` 回调。
- `verify_gate.removed_enemy_check` 断言资产、配置、生成节点、回调与 C++ 分支都不存在；旧 Grok/GLM 断言改为不存在且不再生成。
- 数值模型 `balance_r5` 删除精英/中途头目项后重新出报告；3/8 塔仍无法通关。
