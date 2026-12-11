# 0002 前后端边界与 UIFlow 中介

## 状态

已采用，2026-12-01。

## 背景

控件曾直接向 GI 送数据，GameMode 也曾直连对局界面。两者都把规则和展示混在一起。

## 决策

前端只收集意图，后端拥有规则和数据。控件只调用 `Apply*View`，把语义意图交给 UIFlow，不直送 GI。GameMode 不绑定按钮、不 `CreateWidget`、不调用 `OpenLevel`。

两条主路径：

- 结算：GameMode 判定胜负 → 先把本局金币和奖励提交给 GI 写入存档 → `AC_UIFlow.ShowResult` → `ApplyResultView`
- 菜单刷新：`RequestRefreshMenu` → `BP_MenuGameMode.BuildMenuView`（读 GI 存档，按自己持有的配置算等级、价格、能否购买）→ `ApplyMenuView`

升级界面同样由 UIFlow 展示。局内选升级走 `RequestPickOption` 这类语义，由 GameMode 判定是否生效。

来源：`设计/架构修订.md` 决定 2。
