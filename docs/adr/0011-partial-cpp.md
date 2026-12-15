# 0011 只在蓝图工具链做不到的边界引入 C++

## 状态

已采用，2026-12-11。边界限制条款（「只在蓝图工具链做不到的边界用 C++」「新增 C++ 要用户明确要求」）已被 ADR-0015（2026-12-14）取代：C++ 全面解禁。本 ADR 的实现细节与「读不到就 Error 不兜底」原则继续有效。

## 背景

B 段要把配置类的五个默认值（`UpgradePrice_Health`、`UpgradePrice_Sharp`、`UpgradePrice_Step`、`UpgradePrice_HeadStart`、`MaxUpgradeLevel`）传给 `GI_GameInstance.BuildMenuView`。蓝图里手画可行，但脚本化的改动路径有三条实测做不到：

- 类引用（`TSubclassOf`）变量的 getter 建不出来，六种拼法全返回 `does not exist`。
- `Get Class Defaults` 的 `Class` 脚用 `set_pin_value` 写入后不生效，输出脚仍读回宿主蓝图的默认值。
- 把 `Get GameInstance` 连到 `BuildMenuView` 的 `self` 时，跨类 Target 不自动插 Cast，直接 `LINK_ERR`。

这三条恰好是 B 段的全部前提。用户 2026-12-11 明确要求「看看可以部分用 C++ 编程，我不想手画」。

## 决策

只在蓝图工具链做不到的边界用 C++，不是全面转。玩法逻辑、界面、刷怪、结算仍留在蓝图。

C++ 只承担一件事：一个蓝图函数库 `UBigFishMenuLibrary`，只暴露一个节点 `BuildMenuFromConfig(WorldContextObject)`。内部依次做三件事——反射读配置类 CDO 的五个 int、按名字取 `GI_GameInstance` 的 `BuildMenuView` 并用 `ProcessEvent` 传五个参数、结束。函数库里不存配置、不算价、不持有状态。

`BP_MenuGameMode` 因此只剩一个函数调用加一根执行线，调用点在 `BeginPlay` 的 else 支、`SetupMenu` 之后。

读不到配置类、读不到字段、读不到函数、GI 为空，一律打 `Error` 日志并原地返回，不填默认值、不退回字面量。这条沿用 ADR-0004 的唯一来源原则：宁可当场失败，不留假读数。

## 后果

- 工程名必须改成 ASCII `BigFishRoguelike.uproject`，`ue课设新.uproject` 里的中文标识符不被 UBT 接受。
- `.uproject` 要加 `Modules` 段声明 `BigFishRoguelike`，工程从纯资产仓库变成需要 MSVC 编译的工程，`Binaries/`、`Intermediate/` 仍不入库。
- 改一次 C++ 就要关编辑器重新编译，比纯蓝图改动重。
- 数值仍然只有 `BP_GameConfig` 一个来源；C++ 只读不写。

来源：2026-12-11 用户要求「部分用 C++，不想手画」，与 B 段三条工具限制的实测。