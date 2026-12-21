# R5 #120 普通升级逐卡审计表

2026-12-21，基线 main `9c7c066`。下表只记自动化 PIE 与离线证据；静态检查只作辅助。

> 2026-12-21 #130 收口：本票已 done；#130 在数值同步后用同一隐藏 InViewport 环境复跑 upgradeaudit/basecards/shockwavefx，结果见 Tools/VERIFY_GATE.md 的 #130 收口记录。

三份 PIE 报告：

- `r5120_audit`：`round2_check --phases upgradeaudit --tag r5120_audit`，60/60 PASS，`Tools/out/round2_check_r5120_audit_20261221-142132_report.txt`。
- `r5120_basecards`：`round2_check --phases basecards --tag r5120_basecards`，72/72 PASS，`Tools/out/round2_check_r5120_basecards_20261221-143658_report.txt`。
- `r5120_shockwavefx`：`round2_check --phases shockwavefx --tag r5120_shockwavefx --evidence-dir Tools/out/r5-120`，17/17 PASS，`Tools/out/round2_check_r5120_shockwavefx_20261221-141157_report.txt`。
- 三轮均 lease 还原读回一致、PIE 零蓝图运行时错误。隐藏 InViewport 经 `WBP_LevelUp` 的 FKey `One/Two/Three` 进原有 `UIFlow.RequestPickOption`；三次点击键位分别与当前面板 Slot/OptionId 对齐，P 暂停开关仍正常。

当前存档带先机 `RunDamageBonus=2.4`，下文伤害含该加成。没有把静态 token 当逐卡验收。

| ID | 卡 | 实际效果与反馈 | PIE 实证（均为真实选卡） |
| --- | --- | --- | --- |
| 0 | 伤害强化 | 导弹 `RunDamageBonus +0.4`；镰刀 `BladeDamageBonus +5` 并立即写回武器 | basecards：2.4→2.8、子弹实例 Damage=4.8；audit：刃 0→5，三刃 WeaponDamage 15.4 |
| 1 | 生命强化 | `MaxHealth`、`Health` 同加 2 | basecards：100011→100013 两字段同增 |
| 2 | 移速强化 | `MoveSpeedRef`、`MaxWalkSpeed` 同加 20 | basecards：760→780 两字段同增 |
| 3 | 多重射击 | `RunMultiShotCount +1`，下一轮多发 | audit：计数 0→1；2.4 秒唯一投射物 6→14 |
| 4 | 环绕刃 +1 | 新增一把环绕刃并重排 | audit：实有刃 Actor 2→3 |
| 5 | 扩散 | 多发时扇形角增加；`MultiShot=0` 时不入池 | audit：单发面板只剩 0/1/2；升级后双发夹角中位 12°→27° |
| 6 | 冲击波 | 等级 +1，冷却到点出环并范围伤害 | audit：选后等级 1，环 Count 0→1、Active=1；shockwavefx 全流程 |
| 7 | 裂变飞弹 | 主弹命中后生成子体，再命中不继续分裂 | audit：等级 0→1；120cm 靶 2.2 秒唯一投射物 1→12（>1.8 倍） |
| 8 | 刃转速 | 三刃 `OrbitAngularSpeed` 180→240，并立即应用 | audit：角度实测中位 240.7°/s |
| 9 | 刃范围 | 三刃 `OrbitRadius` 140→180，并立即应用 | audit：真实位置中位半径 180.0 |
| 10 | 攻速强化 | 开火间隔下限 0.2 秒；触底后退出池 | basecards：连续 19 级 0→18，实发 14→24→35，中位间隔 0.4967→0.2795→0.20015；19 级面板 0/1/2 |
| 11 | 弹速强化 | `LaunchSpeed/InitialSpeed/MaxSpeed` 每级 +110，射程不变 | basecards：1100→1650，实测中位 1100.1→1606.9cm/s，MaxRange 仍 1000 |
| 12 | 吸血强化 | 实际伤害×比例，单次与每秒各封顶 1，并计入塔层 | basecards：主弹 4.4 回 0.088；同帧 3 只 75 回 1.0；单次 25→1；过量 40/40/20 回 0.8/0.8/0.4；audit：导弹第 6 级、镰刀第 1 级饱和退池，面板仍三张互异基础卡 |

反馈口径：反馈证据是 PIE 可见的战斗结果（投射物数、刃 Actor 数、速度/半径、环 `bVisible` 与缩放/透明度、实际伤害与回血），未做逐卡截图或试听。冲击波音效只由静态 token 检查，环形材质观感待人工。

塔 Buff 饱和：10 号按 `GetRunFireInterval` 同式乘塔攻速，12 号加塔吸血比例并经 `LifestealPerSecondForFraction` 保留两上限。离线 `test_upgrade_audit_check.py` 10 tests OK；PIE 阶段塔层为 0，`TowerCount=0` 隔离，不覆盖塔层上的入池变化。

人工未验：逐卡截图/试听、冲击波画面截图（隐藏 InViewport 无 Preview 窗口）、全量 `verify_gate.py` 与默认 15 分钟整局。