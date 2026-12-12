# 0001 切关是异步手递

## 状态

已采用，2026-12-01。

## 背景

`RequestStartRun`、`RequestRetry`、`RequestOpenMenu` 这三个请求被调用时，目标关卡里的 GameMode 还不存在。图上曾把 `RequestStartRun` 画成 GI 到 Arena 里 `BP_GameMode` 的实线直调，那种画法暗示了同步调用，与实际时序不符。

## 决策

三个 Request 属于 GI，`OpenLevel` 只出现在它们的最后一步。切关锁是 GI 的 `bTraveling`。

> 部分被 [0013](0013-request-entry-uiflow.md) 取代：三个 Request 的入口归 UIFlow，`OpenLevel` 仍在三函数末步，持久态归 GI。

Travel 完成后，由新关卡里的 `BP_GameMode.TryStartRun` 在事件驱动就绪后启动对局。就绪集合必须包含：角色、WaveSpawner、对局 UIFlow（由 `BP_PlayerController` 持有）、开局导弹。

开局即刷不是独立入口，而是 `TryStartRun` 就绪后的结果。重试同样再走 `OpenLevel` 和 `TryStartRun`，不形成双入口刷怪。

## 后果

主菜单进入第一局已在 2026-11-30 的 PIE 跑通，但这不能当成重试、回菜单和就绪汇合已经完整。

来源：`设计/架构修订.md` 决定 1。
