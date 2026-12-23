# 0031 改版 6：HUD 移速显示、全局倒计时、塔提示与卡面文字边界

## 状态

已采用，2026-12-22。塔提示的方框/字号样式由 ADR-0033 取代。 第 2 条取代 ADR-0026 中「Boss 前不显示倒计时」的旧显示条款。

## 决策

- HUD 移速显示值由 `GameMode.BuildHUDView` 写入 `S_HUDView.MoveSpeedDisplay`：`GetMoveSpeedDisplay(有效移速) = round(有效移速 / 10) / 10`，即 ÷100 后保留一位小数。`MoveSpeed` 仍是实际有效移速；控件 `TxtSpeed` 只读展示字段。实际移速、升级与先机公式不变。
- `S_HUDView.TimeRemaining = FinalBossSpawnTime + BossCountdownSeconds - Elapsed`（Boss 前）；Boss 出现后为 `-1`，`FormatRunTime` 返回空串，主时间隐藏。`FormatBossCountdown(BossCountdown)` 只在 Boss 出现后显示 `Boss mm:ss`。两者仍只由唯一 `Elapsed` 推导，暂停/选卡/结算随 `Elapsed` 冻结。
- 每次塔生成后 5 秒（`BP_GameConfig.TowerToastSeconds`）内，`S_HUDView.TowerToastIndex = TowerSpawned`，否则为 0。生成时刻由 `Elapsed`、`TowerFirstSpawnTime`、`TowerSpawnInterval` 与 `TowerSpawned` 推导。`TxtTowerToast` 在顶部居中、`HitTestInvisible`，文本由 `FormatTowerToast` 生成 `目标塔出现（x/8）`。
- 吸血文案保留一位小数：升级卡 `吸血 +%.1f%%/级，单次上限 %.1f 点，每秒上限 %.1f 点`，塔 Buff `吸血 +%.1f%%/层，加法叠加`。实际比例、上限与公式不变。
- `WBP_LevelUp` 的标题、描述、等级开启 `AutoWrapText`；卡片 380 宽、高度不设固定覆盖值，由 HBox 槽位 `VAlign_Fill` 等高，按钮槽 `Fill`。旧「关闭换行、固定高 300」的 #88 判据被本条取代。
- 文字 lint 读取真实 `WBP_LevelUp` 的 UMG/Slate 几何：`UBigFishRunUpgradeState.LevelUpLayoutReport` 由 `CaptureLevelUpLayout` 每帧写入每个文本块的 allotted 几何与 `SWidget::GetDesiredSize()`，`Tools/ui137_check.py` 对照文本框、卡内边界、按钮矩形、卡片等高与视口。`round2_check --phases ui137` 使用它。

## 后果

- `S_HUDView` 增加 `MoveSpeedDisplay`、`TimeRemaining`、`TowerToastIndex` 三个展示字段；`FORMAL_CFG` 增加 `TowerToastSeconds=5`（171 项）。
- `round2_gate.r6_137_ui_check`、`verify_gate.hud_stats_check`、`phase_ui137`、`ui137_check.layout_problems` 承接。旧布局（不换行）真实造红：描述渲染宽 456.7 > 文本框 340。
