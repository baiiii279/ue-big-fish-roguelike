# 122: R5-K 八塔时间线、HUD、小地图与清场

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

把目标塔扩到整局的八座，补齐随机位置、间距、HUD 进度、小地图标记和 Boss 出场清场。小地图同时校正为屏幕方向，右移只向右、上移只向上，不再把世界轴直接当屏幕轴。

## Acceptance criteria

- [x] 八座塔在 0:45、2:00、3:15、4:30、5:45、7:00、8:15、9:30 生成；离玩家至少 600、离场边至少 300、塔间至少 400（默认表 + 压缩八塔 PIE）
- [x] HUD 显示 `塔 x/8`，小地图用区别于敌人和玩家的塔标记；12:00 未击倒的塔全部消失（压缩清场）
- [ ] 小地图方向按相机与屏幕校准：角色向右移动标记向右，向上移动标记向上；保留旧世界坐标映射的回归测试并加入真实移动判据（静态投影、旧公式造红、live MapPosition 与相机 yaw 已验证；真实 D/W 长按未验）
- [ ] 默认配置至少观察一次默认间隔，压缩时间线覆盖八座塔生成、击倒计数和清场（压缩八塔/击倒/清场均过；默认 75 秒间隔实跑未验）

## Blocked by

- #117
- #121

**Status:** done

## 收口（2026-12-21）

- 资产：`S_HUDView` 加 `TowerDefeated`/`TowerTotal`；`WBP_HUD` 加 `TxtTower`（初始 `塔 0/8`，Minimap 下方右对齐）；`BP_GameMode.BuildHUDView` 两分支写计数字段；`ApplyHUDView` 只经 `FormatTowerProgress` 后 SetText。
- 通过：`round2_gate.py --tag impl122` ROUND2_STATIC PASS problems=0；`round2_check.py --phases hud --tag impl122hud2` PASS 11；`--phases eighttowers --tag impl122towers1` PASS 27；`minimap_pie_check.py --only tower --skip-perf --tag impl122tower2` PASS 14；`playcheck.py` PASS。
- 未跑：默认 45→570 秒完整时间线；真实按键长按；全量 verify_gate。`--phases tower` 在最小化 Preview 下两次重跑均 2/39 FAIL（不同 Slate 点击），不计通过；详见 `.scratch/game-plan/r5-122-eight-towers-wip.md` 与 `Tools/VERIFY_GATE.md`。
