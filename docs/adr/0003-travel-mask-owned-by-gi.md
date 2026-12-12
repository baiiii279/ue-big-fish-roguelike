# 0003 TravelMask 由 GI 跨关持有

## 状态

已采用，2026-12-01。

## 背景

菜单 UIFlow 由 `BP_MenuGameMode` 持有，对局 UIFlow 由 `BP_PlayerController` 持有，两者都会随 `OpenLevel` 销毁。遮罩若挂在其中任何一个上，切关途中就没人管了。

## 决策

唯一持久对象是 GI，唯一被允许调用 `OpenLevel` 的也是 GI，所以 TravelMask 改由 GI 持有。

> 部分被 [0013](0013-request-entry-uiflow.md) 取代：OpenLevel 调用点收窄为三个 Request 函数的末步（入口在 UIFlow），持久态与遮罩仍归 GI。

流程：`OpenLevel` 前 GI 显示遮罩并置 `bTraveling`；到达且新关 UIFlow 就绪后，GI 收起遮罩并清除 `bTraveling`。课设不做加载界面，`WBP_TravelMask` 不是加载界面。

## 后果

GI 不因此变成上帝类。它只管持久态——存档、切关锁、遮罩和三个 Request，不拥有玩法规则和数值。

来源：`设计/架构修订.md` 决定 3。
