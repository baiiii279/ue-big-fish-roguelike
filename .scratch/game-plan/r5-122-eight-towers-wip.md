# #122 R5-K 八塔、小地图方向与清场离线 WIP

分支 `r5/122-eight-towers`，基线 `aedd91f`（#121 WIP）。只改 C++、Python 与文档，未改 `Content/` 下任何 uasset；未启动、连接或操作 UE 编辑器、PIE、浏览器和任何 GUI。运行时、截图和参数手感均未验证。

## 源码实现

- 八塔时间线仍在世界子系统每帧调用 `UBigFishRunLibrary::TickTowerTimeline`。去掉首塔后早退，`TowerSpawned` 从 0 连续计到 `TowerCount`；下一座时间由 `TowerFirstSpawnTime + TowerSpawned * TowerSpawnInterval` 推导，默认即 45、120、195、270、345、420、495、570 秒。
- 位置选择抽成 `BigFishTowerPlacement.h` 纯函数：固定 `TowerRunSeed` 与塔序号派生 `FRandomStream` 种子，按 UE 同款 LCG 采样 64 次，拒绝不满足“离玩家 XY ≥ `TowerPlayerMinDistance`（600）、中心离 ±4000 边至少 `TowerEdgeMargin`（300）、与仍存活塔 XY ≥ `TowerSpacingMin`（400）”的点；随后以 400 间距的确定性格点扫描后备。失败时不增加 `TowerSpawned`，下一帧再试。Z 取玩家当前高度，`TowerIndex` 为当前 `TowerSpawned`。
- 清场在 `Elapsed >= FinalBossSpawnTime` 时执行一次：收集未击倒塔并调用 `ClearWithoutReward`，置 `bTowersCleared`，不调用 `NotifyTowerDefeated`，不写 `TowerDefeated`。子系统新增 `TowerRunSeed`、`bTowersCleared`；`TowerSpawned`、`TowerDefeated` 沿用 #121。仍由 `IsCombatBlocked(World)` 在清场/生成前早退，暂停和面板期间 `Elapsed` 冻结。
- 塔 `TakeHit` 原有 `Elapsed >= FinalBossSpawnTime` 拒绝逻辑保持不变。清场只走 `ClearWithoutReward`，六类塔 Buff、奖励卡池、三选一入口与显式普通卡等级均未改。
- HUD：`UBigFishRunLibrary::FormatTowerProgress(Defeated, Total)` 是蓝图纯函数，输出 `塔 %d/%d`，对负值与越界做夹紧；`UBigFishWeaponLibrary::GetTowerTotalCount` 从配置 `TowerCount` 读分母。`UBigFishWeaponLibrary::GetTowerDefeatedCount` 继续读击倒数。实际 `S_HUDView` / `WBP_HUD` 尚未接线。
- 小地图：`EMinimapMarkerKind` 末尾追加 `Tower`；`FMinimapMarker` 增归一化 `MapPosition`；`FMinimapView` 增 `CameraYaw`。快照从玩家 `UCameraComponent` 的世界 `Yaw` 读取相机朝向，交由 `BigFishMinimapProjection.h` 纯函数按相机右向 `(-sin yaw, cos yaw)` 与前向 `(cos yaw, sin yaw)` 投影并夹紧到 [0,1]。`NativePaint` 只读 `MapPosition`，删掉右上角固定 `N`；塔只在带 `Tower` 标签分支单独加入，绘制亮绿菱形轮廓，不经过 `ClassifyEnemy`。
- `Tools/formal_defaults.py` 增 `TowerSpacingMin=400.0`；`spawn_pacing_check.py` 的正式配置数量 149→150、非节奏字段指纹同步为 `5b81b0d882d2fadd400ffe1beae2104fc921e7ea44662253059583325c7d2fba`。
- 工具：新增 `Tools/test_eight_towers.py`、`Tools/offline/minimap_projection_test.cpp`、`Tools/offline/tower_placement_test.cpp` 与离线目录 README；更新 `minimap_check.py` 的旧世界轴、N 标签、Tower 枚举造红判据；`minimap_pie_check.py` 的解析支持 `MapPosition`、`CameraYaw` 与第五类计数（未运行 PIE）；`playcheck.py` 接入第 5 步。

## 离线验证

- `python -m py_compile` 通过：本次改动的 7 个 Python 文件。
- `python Tools/test_tower_loop.py`：205 PASS / 0 FAIL。
- `python Tools/test_eight_towers.py`：100 PASS / 0 FAIL。含八塔时刻推导、字段值、清场不通知/不改击倒数、HUD 格式合同、Tower 标记独立分支与投影纯函数检查。
- 用本机 MSVC 编译生产头文件并运行：`MINIMAP_PROJECTION 32 PASS / 0 FAIL`；`TOWER_PLACEMENT 67 PASS / 0 FAIL`。投影断言覆盖 yaw 0 的四边中点（世界 +X 在上、+Y 在右）、D 使标记向右且 Y 不变、W 使标记向上且 X 不变、yaw 90° 的四边中点、yaw 45° 对角点、越界夹紧，并断言旧世界轴公式与 +X 朝上表不一致。
- `python Tools/minimap_check.py --red-cases`：29 个红绿样例全按预期，`RESULT PASS problems=0`；`--static-only` 也是 0 问题。
- `python Tools/playcheck.py`：PASS（5 步）。
- `Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`：Result: Succeeded（81.49 秒），无新 warning，只有既有 `ArenaDecor.cpp` double→float 截断警告。未启动编辑器。
- 固定种子位置记录（玩家在 (0,0)，塔序号 0..7，种子 20261220，`TowerSpacingMin=400`，`TowerPlayerMinDistance=600`，`TowerEdgeMargin=300`，半场 4000）：

| 序号 | X | Y |
|---:|---:|---:|
| 0 | 230.472 | -1305.303 |
| 1 | 3340.896 | -644.521 |
| 2 | -948.680 | 16.261 |
| 3 | 2161.745 | 677.043 |
| 4 | -2127.831 | 1337.824 |
| 5 | 982.594 | 1998.607 |
| 6 | -3306.982 | 2659.388 |
| 7 | -196.558 | 3320.171 |

同一 `(seed, playerXY, existingPoints, 参数)` 重放逐位一致；不同种子首座位置改变；不可行距离返回失败；格点后备在极小可行区测试命中左下角；八个位置约束均在测试中断言。纯函数与引擎 `FRandomStream` 使用相同 LCG 公式；测试由 `test_eight_towers.py` 自动调用 MSVC，找不到 MSVC 时该项 SKIP。

## 未完成与合并依赖

- 12:00 清场的默认值依赖 #117：本分支 `aedd91f` 的 `FORMAL_CFG.FinalBossSpawnTime` 还是 900（15:00）。本实现按调研约定在 `Elapsed >= FinalBossSpawnTime` 清场；合入 `feat/round5-gameplay` 的 #117 后该字段为 720，才对应 12:00。合入前不要用本分支默认表声称 12:00 已验证。模型基线 `balance_r5.json` 已是 720；本分支不擅自改 #117 负责的字段。
- `BP_GameConfig` 仍需 Editor 加 `TowerSpacingMin=400.0`；该字段为双精度/浮点。缺失时 `TickTowerTimeline` 会静默返回，不生成塔。#121 的 20 个塔字段如果尚未写入，也需一并补齐，否则同一路径同样停用。
- HUD 的 `S_HUDView.TowerDefeated` / `TowerTotal`、`WBP_HUD.TxtTower` 与 `BP_GameMode.BuildHUDView` 两个分支的赋值均未改 uasset，需 Editor 接线；`round2_check.phase_hud` 的矩形/活文本判据也尚未加入 `TxtTower`。
- `Content/Game/Towers/`、`BP_TargetTower`、`BP_GameMode.TowerClass`、`BeginTowerReward`、`PickOption` 分支、`BP_OpeningProjectile` 通用伤害入口等 #121 Editor 待办仍全部待做；本次没有 `.uasset` 交付。
- 本轮未新增 PIE 阶段、真实 D/W 按键注入、截图或 Slate 证据；`minimap_pie_check.py` 仅做解析器适配。投影离线纯函数通过不等于真实相机/玩家方向通过。

## Editor 接线待办

1. 独占编辑器时段核对 `BP_GameConfig`：补 `TowerSpacingMin=400.0`（以及 #121 的 `TowerPlayerMinDistance=600`、`TowerEdgeMargin=300`、`TowerHitRadius=120`、`TowerRandomSeed=0`、`TowerCount=8`、`TowerFirstSpawnTime=45`、`TowerSpawnInterval=75` 与塔 Buff 字段）。`TowerRandomSeed` 设非零值可固定整局；默认 0 为每局随机并把实际种子记在子系统 `TowerRunSeed`。
2. `S_HUDView` 增 `TowerDefeated`、`TowerTotal` 两个 int；在 `BP_GameMode.BuildHUDView` 的复用与新建两条分支分别写 `UBigFishWeaponLibrary.GetTowerDefeatedCount(Self)` 与 `UBigFishWeaponLibrary.GetTowerTotalCount(Self)`。分母来自配置 `TowerCount`，不要从 `TowerSpawned` 取。
3. `WBP_HUD` 增 `TxtTower`，`ApplyHUDView` 只调用 `UBigFishRunLibrary.FormatTowerProgress(View.TowerDefeated, View.TowerTotal)` 后 SetText；放在右侧 Minimap 下方并与地图右对齐，不压左侧属性、Boss 倒计时或视口外。把 `TxtTower` 加入现有 `phase_hud` 的活文本、矩形不重叠与视口检查。
4. 按 #121 待办完成 `BP_TargetTower`（父类 `ABigFishTargetTower`，只带 `Tower` 标签，不加 `Enemy`）、`BP_GameMode.TowerClass`、`BeginTowerReward`/`PickOption` 等；不改塔 Buff 与奖励公式。
5. 确认 `BP_PlayerCharacter` 实际使用的相机是 `UCameraComponent`（现有资产名 `FollowCamera`/`CameraComponent`）；若相机挂在会随瞄准旋转的父组件下，PIE 同时核对 `LastView.CameraYaw` 与实际画面。无相机组件时快照 `CameraYaw=0`，不要以此冒充实机方向验证。
6. 编译保存后按现有入口重录/校验，不新建并行总门禁；运行 `playcheck`、`round2_gate`、`round2_check` 与 `verify_gate` 时必须有独占编辑器，本阶段不执行。

## PIE 待验清单

1. 默认配置停到 0:45：1 座塔，血量 60，仅 `Tower` 标签；位置距玩家 XY ≥600、中心距 ±4000 边 ≥300。再停到 2:00：第二座出现，默认间隔约 75 秒、塔间 XY ≥400；默认完整流程应依次在 3:15、4:30、5:45、7:00、8:15、9:30 观察到 8 座，全部击倒 8 次不重复弹出/计数。
2. 在 `BP_GameConfig` 设固定非零 `TowerRandomSeed`，同样站位重开两局，读取每座 `TowerIndex`、位置与 `TowerRunSeed`，应两局一致并落盘；把 `TowerRandomSeed=0` 的两局应不同。
3. 任一时刻分别核对 `TowerSpawned`（累计生成，不因击倒下降）、`TowerDefeated`（只由击倒通知 +1）、`GetTowerTotalCount=8` 与 HUD 活文本 `塔 0/8`、`塔 1/8`。被击倒或清场前后 `Kills`、`RunGold`、`XP` 与敌人数不变。
4. 到 12:00（#117 合入后）：所有未击倒塔消失、`TowerDefeated` 不增加、不弹奖励面板、HUD 不回退为 0；已击倒计数保留。清场只执行一次（`bTowersCleared=true`），之后 Boss 阶段不补塔。
5. 小地图：塔出现时 `LastView.Markers` 中仅一座 `Tower` 类型且位置来自 `MapPosition`，总标记数=玩家+敌人+塔；击倒与清场后 Tower 标记分别为 0。检查塔不进入敌人数、`ClassifyEnemy` 分支和击杀统计。
6. 真实输入（专用 PIE 窗口注入，不能用改坐标/内部字段替代）：静止读玩家 marker 的 `MapPosition` 和地图黄色像素质心；按住 D，世界 Y 增加，`MapPosition.X` 增加、Y 基本不变，黄色质心 X 右移；按住 W，世界 X 增加，`MapPosition.Y` 减小（向上）、X 基本不变，黄色质心 Y 上移。核对 `LastView.CameraYaw` 与玩家 `UCameraComponent` 实际 yaw 一致；记录偏移与像素阈值，不只看内部字段。
7. 未开局、暂停、普通升级面板、塔奖励面板、结算时直接调塔 `TakeHit` 与环绕刃命中：无掉血、无击倒计数、无新奖励；暂停/面板期间 `TowerSpawned` 与 `Elapsed` 冻结，恢复后从原值继续。压缩时间线覆盖生成、击倒、HUD、Tower 标记与清场，另用默认配置观察一次 45→120 秒的默认间隔。

## 关键风险

- 12:00 依赖 #117 的 `FinalBossSpawnTime=720`；本分支仍为 900。合并冲突需保留 `TickTowerTimeline`、`FormatTowerProgress`、`GetTowerTotalCount` 与 #117 时间线改动。
- 相机基向量按 `UCameraComponent` 世界 yaw 计算；相机不在玩家组件、被替换为其他视角或有 roll 时，离线公式无法证明画面方向。真实 D/W 与截图像素质心待 PIE。
- 位置代价：每座 64 次采样后做最多 19×19 格点扫描，失败时下一帧重试；配置 `TowerSpacingMin` 缺失会让整条时间线静默停用。固定种子只保证同一输入下可复现；玩家实际站位不同会按规则得到不同位置。
- 全塔清场放在未击倒塔上的 `ClearWithoutReward`，只销毁；击倒奖励面板与 `TowerDefeated` 不走该入口。若后续改动把两者合并，必须重新跑静态与 PIE 清场断言。
- 小地图 `MapPosition` 是快照生成时的值，暂停期间视图被 `IsCombatBlocked` 隐藏；恢复后需重新采样验证方向和塔标记。
