# 0026 改版 5：12:00 出场与 180 秒 Boss 倒计时

## 状态

已采用，2026-12-20。取代 ADR-0017 的 15:00 GPT 出场与「到点不结束」规则，并取代 ADR-0014 中「时间不作为结束条件」的常规对局部分。

## 背景

改版 5 把单局长度定为 15:00，最终头目 GPT 改为 12:00 出场，留出 3 分钟 Boss 战。旧时间线在 15:00 才出 GPT，且时间到点不判负，无法支撑这套节奏。数值基线 #112 已按 720 秒出场和 180 秒倒计时建模，正式配置与默认表已同步这两个时间值。

## 决策

- 单局按 15:00 设计。`BP_GameConfig.FinalBossSpawnTime=720` 秒、`BossCountdownSeconds=180` 秒，两者由配置读取，不在蓝图或 C++ 另写一份。`RunDuration` 保持移除，不把它恢复成结束条件。
- 对局时间只认 `BP_GameMode.Elapsed`。`TickRunTimeline` 按 `Elapsed` 与两份配置推导 Boss 倒计时：Boss 前不显示，12:00 起显示剩余时间，归零仍存活时调用现有 `EndRun(false)`。
- 倒计时状态由同一 `Elapsed`、`GateMode`、`bRunEnded` 推导，不新增第二套暂停或计时器状态。暂停沿用 #116 的 `GateMode`/`bManualPaused`，冻结时 `Elapsed` 不增，恢复后从原值续算。
- 12:00 起停止普通、精英与 GLM 的新刷新。精英和 GLM 的生成条件同时要求 GPT 尚未出场且 `Elapsed < FinalBossSpawnTime`；普通怪沿用 `bGptSpawned` 停刷闸门。已在场敌人不销毁。
- 倒计时内击败 GPT 仍只走 `NotifyGPTDefeated -> EndRun(true)` 通关。生命归零仍由现有死亡入口判负。倒计时归零且 GPT 存活由 `TickRunTimeline -> EndRun(false)` 判负。
- HUD 的时间文本由 C++ 统一格式化：对局时间 `mm:ss`，Boss 阶段 `Boss mm:ss`；`S_HUDView` 只传展示数据，文本框仍由 `WBP_HUD.ApplyHUDView` 写入。

## 后果

- 默认配置为 720 秒出 GPT、180 秒 Boss 倒计时，结束时间为 900 秒。
- 旧「15:00 出 GPT」「时间到点不结束」文字作废。`AGENTS.md`、设计文档、ADR-0017 与本 ADR 冲突时以本 ADR 为准。
- 静态与 PIE 检查由 `round2_gate.timeline_countdown_check`、`round2_check --phases timeline` 承接；不另开并行总门禁。
