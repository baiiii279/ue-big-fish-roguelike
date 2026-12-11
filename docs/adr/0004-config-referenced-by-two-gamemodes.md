# 0004 配置由两个 GameMode 各自引用

## 状态

已采用，2026-12-01。

## 背景

旧稿规定配置只由对局 GameMode 持有，但菜单侧要算价、要显示等级和能否购买，也必须读同一份配置。

## 决策

`BP_GameConfig` 是独立配置资产，由 `BP_MenuGameMode` 与 `BP_GameMode` 各自持有引用。GI 不持有配置，不算价。

局外购买的等级、价格、能否购买由菜单侧按配置计算，结果交给 GI 写入存档。数值不写死在执行节。

正式 MCP 不能安全创建 DataAsset 或 UserDefinedStruct，所以架构写成独立配置蓝图，落地时避开官方创建 DataAsset 的卡点。盘上已有 `BP_GameConfig.uasset`（2026-12-08 建），图上仍标计划中。

来源：`设计/架构修订.md` 决定 4。
