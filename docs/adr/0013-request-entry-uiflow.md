# 0013 三个切关 Request 的入口归属 UIFlow

## 状态

已采用，2026-12-12。用户授权 Chief 裁定（「能做的票都做了，不用问我了」）。其中 `NotifyGLMDefeated` 已由 ADR-0028 删除。

## 背景

ADR-0001 写「三个 Request 属于 GI」，ADR-0003 写「唯一被允许调用 `OpenLevel` 的也是 GI」；实现里 `RequestStartRun`、`RequestRetry`、`RequestOpenMenu` 与 `OpenLevel` 都在 `AC_UIFlow`。架构扫描列为 Speculative 候选（issue #23 第一问）。

## 决策

- 三个 Request 的**入口**归 `AC_UIFlow`：它是 ADR-0002 的语义中介，控件把语义交给 UIFlow，Request 就是语义。实现不动。
- `OpenLevel` 仍只许出现在这三个函数的**最后一步**（AGENTS.md 规矩不变，可机器检查：全工程 `OpenLevel` 节点只在这三函数内）。
- 切关**持久态**仍全归 GI：`bTraveling`、`TravelMask`、遮罩的显示与收起。
- ADR-0001 与 ADR-0003 的相关句按本条收窄：入口归 UIFlow、OpenLevel 调用点归三函数末步、持久态归 GI。
- 头目分种类通知（ADR-0010 的 `NotifyGLMDefeated` / `NotifyGPTDefeated`）维持 ADR-0010 原文，随 #13/#14 实现，不另改。

## 后果

- GI 保持「持久态容器」，不长入口函数；UIFlow 保持「语义中介」，不持跨关状态。
- 加第四个切关入口时同规则：语义进 UIFlow、OpenLevel 收尾、状态查 GI。
- 验证口径：全工程 `OpenLevel` 节点位置扫描可进 gate。
