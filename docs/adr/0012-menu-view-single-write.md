# 0012 菜单视图链单入口单写点

## 状态

已采用，2026-12-12。

## 背景

架构扫描（`Tools/out/arch-scan-20261212.md`）在菜单链上查实三处无主状态、四处契约不一致，直接导致两个恶性现象：每次进菜单刷 `ApplyMenuView: View invalid`、价格金币显示 `--`。根因两条：

- `GI.MenuViewRef` 全工程有读无写，`BuildMenuView` 的十四个字段写全打在空引用上。
- 菜单关的 PlayerController 是引擎默认类（`/Script/Engine.PlayerController`），原 `CastToBP_PlayerController → EnsureMenuView` 在菜单里必然 CastFailed，视图对象从不被创建。

另有双入口互踩：C++ `BuildMenuFromConfig` 用配置五值只跑一次，`RequestRefreshMenu` 用全 0 参数每次刷新都覆盖它。

## 决策

- `S_MenuView` 组件常驻 `BP_MenuGameMode`。`BuildMenuView` 开头 `SetMenuViewRef ← GetMenuView` 无条件指向它——`MenuViewRef` 唯一写点，空转从结构上消失。
- 算价归 `BP_MenuGameMode`（架构修订 L55/137 的归属裁定）：`GetUpgradePrice(Index)` 与 `GetMaxUpgradeLevel()`。非法 Index 打 `Error` 返 -1，不兜底。`RequestRefreshMenu`、`RequestPurchase` 的 0 字面量全部改走这两个函数，`ApplyMenuView.View` 接 `BuildMenuView` 返回。
- `BP_PlayerController.EnsureMenuView` 按删除测试删除：职责被组件常驻覆盖，且在菜单关不可达。
- 取值路径归一：C++ 反射读与蓝图 `Get Class Defaults` 读同一份 CDO，两路径同值互证，不允许第三条路。

## 后果

- 菜单视图的创建、赋值、消费收敛成一条链，测试面就是这个入口。
- `GI.LoadSave` 的四个价格字面量与 GI 四个变量已删（同日完成），数值唯一来源回到 `BP_GameConfig`。
- 此后任何新调用方不许自己拼视图、不许绕过 `GetUpgradePrice` 查价；gate 的菜单链验证覆盖这一点。
