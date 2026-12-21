# #122 R5-K 八塔时间线、HUD、小地图与清场（完成记录）

> 2026-12-21 #130 收口：本票已 done；全量回归与未验项见 Tools/VERIFY_GATE.md 的 #130 收口记录。

分支 feat/round5-gameplay。C++ 与离线部分来自 509e28a；本次补 Editor 资产接线、PIE 验证和门禁。状态：已跑 PIE 通过；未跑项见末段。

## 本次改动

- S_HUDView 增 int `TowerDefeated`、`TowerTotal`。
- BP_GameMode.BuildHUDView 复用/新建两条分支各调用 `GetTowerDefeatedCount`、`GetTowerTotalCount` 写两个字段。
- WBP_HUD 增 `TxtTower`：TextBlock 变量，初始 `塔 0/8`，绿色、右对齐；锚点右上，与 Minimap 同列（left=-24 / right=240），在 Minimap 下方（top=272，高 34）。ApplyHUDView 在 TxtBossTime 后 `FormatTowerProgress(View.TowerDefeated, View.TowerTotal)` 直接 SetText。
- `round2_check.py` 新增默认阶段 `eighttowers`；phase_hud 纳入 `塔 0/8` 活文本。框重叠判据由严格相交改为重叠 >1px，消除 DPI 取整造成的 0.05px 假重叠。
- `round2_gate.py` 新增 `tower_hud_check` 并注册：查字段、TxtTower 控件/位置/右对齐、ApplyHUDView 接线与 BuildHUDView 两分支计数。
- `minimap_pie_check.py` 新增 `tower` 场景并注册：查 Tower 标记数随生成/击倒/清场变化、世界位置与 MapPosition、CameraYaw 投影（旧世界轴公式对照）及相机组件链 yaw 一致。
- 只保存三个 uasset：BP_GameMode、WBP_HUD、S_HUDView。

## 验收证据

- `python Tools/round2_gate.py --tag impl122` → ROUND2_STATIC PASS problems=0；TOWER_HUD 两项默认值 0、build_def=2、build_total=2、txt=True、problems=0。
- `python Tools/round2_check.py --phases hud --tag impl122hud2` → PASS 11/11；`塔 0/8` 矩形 [2203,429 240x34]，已进 19 控件两两不重叠与视口检查（报告 Tools/out/round2_check_impl122hud2_20261221-114358_report.txt）。
- `python Tools/round2_check.py --phases eighttowers --tag impl122towers1` → PASS 27/27（Tools/out/round2_check_impl122towers1_20261221-114534_report.txt）：
  - 默认表 TowerCount=8、45/120/195/270/345/420/495/570，阈值 600/300/400。
  - 压缩 1.0 秒首塔、间隔 1.0 秒，固定种子 20261221 连跑两局：8 塔位置逐座一致，观测时刻最大偏差 0.49 秒。
  - 位置最小：距玩家 1143.5、距边 320.9、塔间 1771.1；TowerIndex 0..7，仅 Tower 标签。
  - 压缩击倒局：活文本 `塔 0/8`→`塔 1/8`→`塔 2/8`；TowerSpawned=8、TowerDefeated=2；FinalBossSpawnTime=16.0 清掉剩余 6 座，TowerDefeated 保留 2，Kills/RunGold/Level/XP/XPToNext 不变且不弹奖励；清场后 2.5 秒无塔无面板。
  - 提前清场：3.0 秒已生成 3/8，清场后等 4 秒 TowerSpawned 3→3、场上 0。
- `python Tools/minimap_pie_check.py --only tower --skip-perf --tag impl122tower2` → PASS 14/14（Tools/out/art-20261219/104_pie_impl122tower2_20261221-114754）：
  Tower 标记 0→1→2→3（快照允许一拍滞后），击倒后 2、清场后 0；标记世界位置与塔 actor 对齐；MapPosition 按 CameraYaw=0 投影误差 0，旧世界轴公式最大误差 0.7479；LastView.CameraYaw=0 与 FollowCamera→CameraBoom→CollisionCylinder 链及 actor yaw 一致；塔移动后 MapPosition 归一化误差 0。
- `python Tools/playcheck.py` → PASS。
- 本轮未改 C++、未重新编译；编辑器未重启，仍是 8131。收尾核对 IsPIERunning=False、当前 L_MainMenu、CUA 窗口列表为空。

## 未验证 / 遗留

- 未跑默认配置 45→570 秒整局（约 10 分钟）：默认时刻表只按配置核对，八次生成用压缩时间线验证；默认 75 秒间隔本次无实跑读数。
- 真实 D/W 长按移动与截图像素质心未验；只有静态投影回归、live MapPosition 投影和相机 yaw 链读数。
- `round2_check --phases tower` 在最小化 Preview 窗口下两次重跑：39 中均 2 项 FAIL，失败点不同（一次普通升级面板 Slate 点击，一次环绕刃攻速奖励 Slate 点击）。#121 的可见窗口 39/39 保留；本次没有 tower 阶段 PASS，疑似最小化干扰或旧 Slate 点击易碎，需可见窗口重跑确认。
- 全量 verify_gate 未跑。

## 2026-12-21 回归修复：HUD_STATS

- 续跑时 `verify_gate --gpt-r5 --skip-pie --skip-sim` 报 HUD_STATS 2 项（VariableSet_26/37 的 then 没接返回节点）。live 图两条分支的链是 `SetRunGold → SetAttackPower → SetMoveSpeed → SetBossCountdown → SetTowerDefeated → SetTowerTotal → ReturnNode`，资产没问题；`hud_stats_check` 原先只认 SetMoveSpeed.then 的直接后继是 ReturnNode。
- 改 `Tools/verify_gate.py`：从 SetMoveSpeed.then 沿 exec 输出 BFS，能到 ReturnNode 即通过（最多 32 节点）。未改资产，未开 PIE。
- 复验：round2_gate `--tag r5_122_hudfix` → ROUND2_STATIC PASS problems=0；verify_gate `--gpt-r5 --skip-pie --skip-sim --tag r5_122_hudfix` → verify_gate PASS，HUD_STATS 问题=0。
