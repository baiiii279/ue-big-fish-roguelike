# 0023 改版 4：战斗门控、敌人模拟缓存与小地图边界

## 状态

已采用，2026-12-19。来源是用户当日试玩反馈与 GitHub #100–#109；#106/#107 混元外观仍等用户提供贴图，未生成。第 6 条导弹速度回退由 0024 取代。

## 背景

三选一期间仍能攻击和掉血，敌人堆叠且约 7.5 Hz 停格，前期刷怪偏慢，屏幕外敌人不可见，镰刀朝向会被方向键影响。200 聚怪第一轮只有 8–10 FPS；根因是每帧重复反射、全场两两比较，以及密集堆里频繁变换触发 `UpdateOverlaps`。

## 决策

1. 战斗门控以 `BP_GameMode` 的运行状态为唯一来源，`UBigFishRunLibrary::IsCombatBlocked` 供蓝图和 C++ 共用。敌人 `TakeHit` 最早处、玩家 `FireOpeningShot` 入口、武器 Tick、接触伤害、冲击波和分裂弹生成都经过它；升级卡片应用本身不过门控。
2. 敌人模拟每类缓存 FProperty/UFunction，每帧只建一次敌人表和空间哈希网格；根组件与 BodyMesh 直接写相对变换后 `UpdateComponentToWorld`，跳过敌人侧 UpdateOverlaps。程序化动画保持 2 帧错峰（约 30 Hz）。
3. 敌人分离保留每帧局部斥力、重合时确定性对立方向，不恢复物理碰撞。为满足稳定最小间距，在移动前做 `SeparationRadius×0.95` 位置修正，移动后再按实时邻居位置做一次逐对 Gauss-Seidel 推开；不改数值、怪物数量、伤害或性能阈值。
4. 刷怪只改 `BP_GameConfig` 与 `formal_defaults` 的五档间隔为 `0.8/0.65/0.55/0.5/0.5` 秒；批次、上限、档界、权重和清场继续刷判据不动。
5. 小地图用单个自绘 `UMinimapWidget` 和 `FMinimapView` 快照。`BP_GameMode.BuildMinimapView` 经 `IsCombatBlocked` 判断显示并调用 `UBigFishMinimapLibrary::BuildMinimapSnapshot`；`AC_UIFlow.PullHUD` 只把快照交给 `ApplyMinimapView`。控件在 HUD 右上角 240×240、边距 24、HitTestInvisible，不遍历世界、不读 GI。
6. 镰刀在创建、加刃、刃转速/范围升级后统一 `SlotAngle` 与 `OrbitAngle`。朝向集中在 `UBigFishWeaponLibrary::GetWeaponFacingDirection`：镰刀只用水平速度，停步回退 `CurrentYawRot`；导弹按 AimDirection、速度、CurrentYawRot 顺序。玩家 `UpdateRunAnim` 只接这一处方向来源。

## 后果

- 新增 `BigFishMinimap`、`check_109_separation.py`、`check_109_anim_cadence.py`、`verify_101_pie.py` 与改版 4 的静态/PIE 检查脚本；`round2_gate` 注册刷怪配置、小地图接线和镰刀朝向静态判据。
- 200 聚怪最终全量 gate 实测 53.7 FPS、1% low 33.0；常规密度 59.8；三张分离快照最小距离 92.724/92.958/90.676；动画样本 179/179 变化，最大不变跨度 0。
- 真实 WASD 输入在 8001 PIE 中未产生可读水平速度，列为人工试玩确认；#106/#107 不伪造贴图或模型。
