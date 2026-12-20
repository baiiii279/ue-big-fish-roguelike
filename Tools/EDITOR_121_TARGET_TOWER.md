# #121 目标塔 Editor 执行脚本

`Tools/editor_121_target_tower.py` 给独占编辑器时段使用。默认只做纯离线 dry-run，不导入 `mcp_ue`、不连接任何端口、不写文件。只有显式传 `--execute` 才连接 `UE_MCP_URL` 指向的编辑器。

> 2026-12-20 收口：脚本已按实机差异修正并执行。本文件后半的“入口插分支 / ABigFishTargetTower 引用 / 公共尾”是旧草案，以本节为准。
>
> - config 补 21 个字段：#121 的 20 个，加合并后 #122 时间线必读的 `TowerSpacingMin=400`。
> - tower 装饰网格碰撞写 `BodyInstance.collisionEnabled/collisionProfileName=NoCollision`（`CollisionEnabled` 不是可直接读写的顶层属性）。
> - `TowerClassTemplate` 用 UObject 对象引用，默认值仍是 `BP_TargetTower` CDO；Actor 类型蓝图变量会被写 `CPF_DisableEditOnTemplate`，CDO 默认值不能经 set_properties 设置。
> - `PickOption` 在 `HideLevelUp` 之后、`SetXP` 之前分支：then 调 `PickTowerRewardOption(Slot)` 后接一个新建的 `TryConsumePendingLevelUps` 调用；else 回原 `SetXP→SetLevel→RefreshXPToNext` 链。
> - `--graphs` 还修 `BP_OpeningProjectile`：`CastToBP_EnemyBase.CastFailed → CastToBigFishTargetTower → 原 bHitDone Branch`，`DealPlayerDamage.Target` 改接 `OtherActor`；非敌非塔仍不处理。备份也含 `BP_OpeningProjectile.uasset`。
>
> 实跑：dry-run OK；`--execute`（config 20→后 `--only config` 补 TowerSpacingMin，共 21）；`--only tower,gmvar` 的 tower OK / gmvar OK；`--only graphs` 的 PickOption OK / BeginTowerReward OK / BP_OpeningProjectile OK。`round2_gate.py` ROUND2_STATIC PASS problems=0；`round2_check.py --phases tower` PASS results=39（报告 `Tools/out/round2_check_tower121f_20261220-231948_report.txt`）。已有塔节点时 PickOption/BeginTowerReward 会幂等跳过。

## 命令与阶段说明（旧草案，仍可读）

## 命令

```text
python Tools/editor_121_target_tower.py
python Tools/editor_121_target_tower.py --graphs
python Tools/editor_121_target_tower.py --execute
python Tools/editor_121_target_tower.py --execute --graphs
python Tools/editor_121_target_tower.py --execute --only config
python Tools/editor_121_target_tower.py --execute --only tower
python Tools/editor_121_target_tower.py --execute --only gmvar
python Tools/editor_121_target_tower.py --execute --only graphs
```

`--execute` 未加 `--graphs` 时只做 config → tower → gmvar 三阶段。`--graphs` 或 `--only graphs` 才碰蓝图图。推荐先单独跑三个阶段确认读到 `EXECUTE OK`，再执行 `--execute --only graphs`。

## 执行前检查

- 编辑器是从本 `r5/121` 工作树打开的，不是用户其它工作树。
- MCP 已由编辑器启动，`UE_MCP_URL` 指向它；`IsPIERunning=False`。
- `BP_GameConfig`、`BP_GameMode` 和（若已存在）`BP_TargetTower` 没有未保存修改。脚本发现 dirty 会拒绝执行。
- 当前工作树处于 `r5/121-target-towers` 合并 `7ad4329` 之后，`playcheck` 通过、UBT 已编过。

脚本在任何写入前做备份：复制存在的 `BP_GameConfig.uasset`、`BP_GameMode.uasset`、`BP_TargetTower.uasset` 到 `Tools/out/editor121-backup-<时间>-<tag>/`，并写 `snapshot.json`（变量名、CDO 值、PickOption/BeginLevelUp/EventGraph 的节点摘要与图 DSL）。该目录被 `.gitignore` 的 `Tools/out/` 忽略。失败即停：不会自动还原磁盘 uasset；恢复前必须关闭编辑器并人工核对快照。

## 三个阶段（默认）

| 阶段 | 做什么 | 读回校验 |
|---|---|---|
| config | `BP_GameConfig` 补齐 20 个变量（已存在同名变量则跳过），类型：`TowerCount`、`TowerBuffExtraProjectiles`、`TowerRandomSeed` 为 int，其余为 float；把 `FORMAL_CFG` 的值写入 CDO；编译并只保存 `BP_GameConfig` | 20 项值逐项比对；改前改后对比全部旧成员值，发现无关字段被改即失败；保存后再次读回并确认 `is_dirty=False` |
| tower | 若 `/Game/Game/Towers/BP_TargetTower` 不存在则建目录并用 `BlueprintTools.create` 以 `/Script/BigFishRoguelike.BigFishTargetTower` 为父类创建；补 `TowerBaseMesh`（`SM_Rock_SmallA`）与 `TowerHighlightMesh`（引擎 Cone）两个 StaticMeshComponent，材质 `M_Kenney_colorYellow`，碰撞 `NoCollision`；编译并只保存 `BP_TargetTower` | 父类读回；两组件存在且网格/材质/碰撞读回；保存后不 dirty |
| gmvar | 给 `BP_GameMode` 加 `TowerClassTemplate` 对象引用变量（类型为 `ABigFishTargetTower`），默认值指向 `BP_TargetTower` CDO；编译并只保存 `BP_GameMode` | 变量存在、默认值读回含 `Default__BP_TargetTower_C`；已有变量值快照对比不变；保存后不 dirty |

写入只用 `ObjectTools.set_properties` 写上述 20 个配置字段、`TowerClassTemplate` 一个变量；不调用 `save_assets([])`，不保存其他资产，不改其他 CDO 值。tower 阶段不设组件缩放/相对位置，也不改 C++ `HitArea` 根组件；外观摆位和缩放留 Editor 目视调。

## 与 WIP 清单的差异

1. **TowerClass 变量**：`BlueprintTools` 的 `add_variable` 只支持 bool/int/float/byte/name/string/text/结构体，`add_object_variable` 只能建对象引用，MCP 没有创建 Class Reference 变量的工具。脚本创建对象引用变量 `TowerClassTemplate`，默认指向 `BP_TargetTower` CDO。C++ `TickTowerTimeline` 先读 `TowerClass`（`FClassProperty`，人工建类引用变量时兼容），不存在或为空时再读 `TowerClassTemplate` 对象取 `GetClass()`；两者都没有就停用首塔。两条路都经过 `ABigFishTargetTower` 子类检查。人工在编辑器里手工把 `TowerClass` 建为 Class Reference 也仍然可用。
2. **BeginTowerReward**：`--graphs` 建的函数图不复制 `BeginLevelUp` 的十几节点尾链，而是 `TryBeginTowerReward(Self)` → Branch → then 调既有 `BeginLevelUp`，else 返回。C++ `FillUpgradeOptions` 开头加了短路：`bTowerRewardOpen=true` 时直接返回 true，保留 `FillTowerBuffOptions` 已写好的塔选项。`BeginLevelUp` 成功后沿用原门控、`LevelUpViewRef`、`ShowLevelUp` 尾链。
3. **BeginLevelUp 清零**：不再套用原“在 BeginLevelUp 里调 ClearTowerReward”的草案，因为复用它开塔奖励时会被清掉标志。`bTowerRewardOpen` 由 `PickTowerRewardOption` 选卡时清掉；`TryBeginTowerReward` 只在门控通过且无已开面板时置真。若实际读图发现 BeginLevelUp 入口另有会覆盖塔状态的节点，需人工改为独立的 `BeginTowerReward` 尾链。

## 图阶段（`--graphs`，实验性草案）

`--graphs` 先在内存中做只读预检，再改图；预检失败或任何 MCP 调用失败就抛错停止，不继续后面的阶段。脚本假定 `PickOption` 入口叶节点尾名为 `PickOption`，入口有 Index 输出与一个执行输出；图里有三个 `ApplyUpgradeOption`、至少一个 `RefreshXPToNext`，以及它们之后的公共尾节点。脚本按以下步骤改：

- `PickOption` 入口插入：`IsTowerRewardOpen(Self)` → `Branch`；`then` → `PickTowerRewardOption(Self, Index)` → 接 `RefreshXPToNext` 之后的公共尾节点；`else` → 原入口首节点。`WorldContextObject` 引脚沿用同图既有库调用节点的来源（如 Self 引用）。
- 新建 `BeginTowerReward` 函数图：入口 → `TryBeginTowerReward(Self)` → `Branch`（ReturnValue）→ `then` 调用既有 `BeginLevelUp` → 返回，`else` 直接返回。若已有该图且已有塔节点则跳过并提示人工核对；只有半套节点则失败退出。
- 编译后只保存 `BP_GameMode`，并读回校验节点与关键连线。Branch 输出按 NodeInfo 的名字 `then`/`else`，执行引脚按 `type_id` 为 `执行`/`Exec` 识别。

### 仍需人工确认的 MCP / Editor 操作

1. 实际运行前确认编辑器归属工作树、MCP 端口、PIE 关闭、三个资产不 dirty。脚本本身不做端口探测之外的询问。
2. `set_properties` 写 CDO 默认值是否能随 Blueprint 保存持久化，需要执行后用 `get_props`（或在编辑器里重开资产）再核对一次。脚本已在保存后读回且要求不 dirty；若重开资产发现值丢了，用编辑器变量默认值面板人工填 `FORMAL_CFG` 值并重录基线。
3. `--graphs` 依赖运行时 NodeInfo 的引脚名：入口 `Index`、Branch 的 `Condition`/`then`/`else`、`WorldContextObject`、`SlotIndex`、`ReturnValue`。预检或读回不匹配会停；此时用 `Tools/round2_gate.py` 的 `_infos`（或 `BlueprintTools.get_node_infos`）人工读图，按上文流程手工接线，不要把半成品图保存发布。
4. `BP_TargetTower` 的视觉摆位/缩放/朝向要目视确认；脚本只设网格、材质、`NoCollision`。额外检查 `HitArea` 根球 QueryOnly/Overlap 由 C++ 构造提供，蓝图里不要覆盖碰撞。
5. `--graphs` 后必须验证：`PickOption` 仍恰好三个 `ApplyUpgradeOption`；其余旧分支行为不变；`BeginTowerReward` 只在 `TryBeginTowerReward` 成功时进入 `BeginLevelUp`；`BeginLevelUp` 普通升级路径不受影响。若 `BeginLevelUp` 读 `UpgradeOptionA/B/C` 之外的来源，需人工修正视野/视图构建。
6. 可选 `S_LevelUpView.bTowerReward` 与 `WBP_LevelUp` 标题提示本脚本不做，也不改任何 uasset 的 HUD/小地图（#122）。塔 Buff 生效仍要按 `.scratch/game-plan/r5-121-target-towers-wip.md` 的 PIE 清单验。
7. 改完保存后，运行 `playcheck`、`round2_gate`、`round2_check`（含塔阶段/压缩配置）、`verify_gate`。资产基线在配置还原、门禁全绿后再重录，不能用脚本生成的备份覆盖基线。
