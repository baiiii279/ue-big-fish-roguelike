# 0014 RunDuration 不是结束条件

## 状态

已采用，2026-12-13。用户授权 Chief 裁定（「能做的票都做了，不用问我了」）。常规结束条件部分由 ADR-0026 取代；`RunDuration` 仍保持移除。

## 背景

早期实现里 `BP_GameMode` 有一个 `RunDuration`（480 秒）超时判定，到点就终结本局。AGENTS.md 早就写明「RunDuration 不得当结束条件」，但代码没跟上：`BP_GameConfig` 曾把它当第 26 个成员，`BP_GameMode` 在 `TryStartRun` 里从配置类默认值读它，`Elapsed` 也没有任何写点，超时判定用的是一个永远为 0 的计时。结算时间和 HUD 时间因此恒为 0.0（缺陷 1+2，issue #24），并且 `BP_GameConfig` 后续回退到 HEAD 时把那第 26 个成员抹掉，连线上留下悬空引脚，`BP_GameMode` 编译不过（缺陷 22）。

## 决策

- `RunDuration` 从工程里彻底移除：`BP_GameConfig` 不再有该成员，`BP_GameMode` 不再有该变量，读配置的整条超时链整体删除，不留判定残留段。
- 常规结束只有两条：玩家生命归零（失败），最终头目 GPT 被击败（通关，见 ADR-0010）。不以时间为结束条件。
- 计时归 `BP_GameMode` 独占：`Elapsed` 有两个写点——Tick 累加，以及 `TryStartRun` 开局归零。结算面板与 HUD 读同一个 `Elapsed`，不各自累计。
- 没有「本局时长上限」这个配置项。要压短局做实验，用 `Tools/mcp_ue.py` 的 PropsLease 借值，实验后原样还原，不许留临时值。

## 后果

- 一局只在死亡或击败 GPT 时结束，时长完全由玩家和波次推进决定。
- 结算/HUD 显示的时间与墙钟一致，因为只有一个写点、一个读点。
- 门禁必须能发现「配置成员集合变了但连线没跟着变」，见 `Tools/VERIFY_GATE.md` 的成员集合恰好相等与改动蓝图编译两条硬检查。
