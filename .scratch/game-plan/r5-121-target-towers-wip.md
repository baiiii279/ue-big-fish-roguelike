# #121 R5-J 首座目标塔离线 WIP

> 2026-12-21 #130 收口：本票已 done；全量回归与未验项见 Tools/VERIFY_GATE.md 的 #130 收口记录。

## 收口（2026-12-20）

已合入 `feat/round5-gameplay` 并提交。最终 Editor 接线与实机结果见下；后面的“源码实现/待办”是离线阶段记录，已被本节覆盖。

- 资产：`BP_GameConfig` 21 个塔字段（#121 的 20 个 + 合并后 #122 时间线必读的 `TowerSpacingMin=400`）；`BP_TargetTower`（父类 `ABigFishTargetTower`，`TowerBaseMesh=SM_Rock_SmallA`、`TowerHighlightMesh=Cone`，两个组件 BodyInstance CollisionEnabled=NoCollision）；`BP_GameMode.TowerClassTemplate` 是 UObject 对象引用，默认 `BP_TargetTower` CDO（C++ 仍 `Cast<ABigFishTargetTower>`；Actor 类型蓝图变量会被引擎写 `CPF_DisableEditOnTemplate`，CDO 默认值改不了）。
- 图：`PickOption` 在 `HideLevelUp` 后、`SetXP` 前插 `IsTowerRewardOpen` 分支，先沿用原面板关闭/清 GateMode/HideLevelUp；then 调 `PickTowerRewardOption(Slot)` 后直接 `TryConsumePendingLevelUps`，else 接回 `SetXP→SetLevel→RefreshXPToNext→`原三条 `ApplyUpgradeOption` 链。`BeginTowerReward` 为 `TryBeginTowerReward→Branch→then BeginLevelUp，else 返回`。
- `BP_OpeningProjectile`：原 `CastToBP_EnemyBase` 失败链不能伤塔；现新增 `CastToBigFishTargetTower`（CastFailed→塔 Cast.then→原 bHitDone Branch），`DealPlayerDamage.Target` 改接 `OtherActor`，非敌非塔仍不处理；主弹/分裂弹共用这条。
- 实机：`python Tools/round2_check.py --phases tower --tag tower121f` → PASS results=39（`Tools/out/round2_check_tower121f_20261220-231948_report.txt`）。覆盖默认 45.23s 首塔、距离/边距/仅 Tower tag、生成前后计数不变、导弹首击 4.4=OpeningProjectileDamage 2+存档 RunDamageBonus 2.4、塔死一次三选一 ids=[0,3,5]、选强攻后下一击 6.16=4.4×1.4、XP/Level/XPToNext 不变、环绕刃每击 10.4=8+2.4、暂停/普通升级面板/塔奖励面板/结算冻结塔血与 Elapsed、塔奖励 Slate 选卡关闭并继续、选攻速后 HitInterval 0.4→0.286、普通升级面板链式点选后继续。配置租约均 restored 读回一致，PIE 零蓝图运行时错误。
- 未单独重放 `bRunActive=false` 的未开局态：该蓝图变量不能经 set_properties 从 CDO/实例写；静态 `COMBAT_GATE` 已覆盖 `!bRunActive`，其余门控是真实状态。
- 仍未完成：环绕刃塔进化 `TowerBuffExtraBlades` 无模型值（镰刀池仍只有 0..4）；`balance_model` 只模拟默认导弹；全量 verify_gate、其他票阶段和人工试玩未由本票执行。

分支 `r5/121-target-towers`。已合入 `feat/round5-gameplay` 的 `7ad4329`（含 #119 最终实现、#127、#118、#117、#129 等）。本票只改 C++、Python 工具和文档，没有新增或编辑 uasset；合并只带入 feat 分支既有资产。改动全程只跑离线命令和 UBT，没有启动或连接编辑器、PIE、浏览器。运行时、画面和数值验收都尚无证据。

## 合并处理

- 冲突只在 `Source/BigFishRoguelike/Private/BigFishRunLibrary.cpp`、`Public/BigFishRunLibrary.h`、`Tools/spawn_pacing_check.py`。
- `BigFishRunLibrary` 同时保留本票 `TickTowerTimeline` 与集成分支 `TickRunTimeline`、Boss 倒计时、`CallEndRun` 等。两条时间线互不调用；首塔由世界子系统 Tick 推进。
- `Tools/spawn_pacing_check.py` 的正式字段冻结计数改为 150，非五档间隔字段哈希改为 `cf5eaba491b84314d54c510f57ac9f9eff6bd37a9fe463546b26e3cef0b544bd`（合并后 `FORMAL_CFG` 含 #119 的 9 个字段、#117 的 `BossCountdownSeconds` 与本票 20 个塔字段）。
- `Tools/test_tower_loop.py` 的吸血断言对齐 #119 最终的 `RemainingBefore` / `RemainingAfter` 正值差写法。
- 保留 #119 的显式等级、六类卡、无放回三卡、吸血窗口、`DealPlayerDamage` 实际伤害、`RefreshOpeningFireTimer`、#129武器模型与朝向、#127 玩家模型、#117 时间线等实现。未覆盖或丢弃这些机制。

## 源码实现

- `ABigFishTargetTower` 直接继承 `AActor`，根组件 `HitArea` 是 QueryOnly 球，全通道 Overlap，不阻挡玩家。构造函数只加 `Tower` 标签，不加 `Enemy`。没有敌人继承、接触伤害、血量条、击杀金币或经验代码。
- 塔的 `TakeHit(double)` 第一条是 `UBigFishRunLibrary::IsCombatBlocked(this)`；随后拒绝已击倒、非正伤害、无效配置，以及 `Elapsed >= FinalBossSpawnTime`。扣血下限 0，归零后先置 `bDefeated`、关碰撞、调 `NotifyTowerDefeated`，再销毁。`ClearWithoutReward` 只关碰撞并销毁，不通知。
- `UBigFishRunUpgradeState` 从 `UWorldSubsystem` 改为 `UTickableWorldSubsystem`；新增六类塔 Buff 层数、`TowerSpawned`、`TowerDefeated`、`bTowerRewardOpen`、`TowerOptionId0/1/2` 和普通 4 号卡显式等级 `BladeCountLevel`。子系统只在游戏世界 Tick，调用 `UBigFishRunLibrary::TickTowerTimeline`。
- 首塔时间线读 `Elapsed`、`TowerFirstSpawnTime`、`FinalBossSpawnTime`、`TowerMaxHealth`、`TowerHitRadius`、`TowerPlayerMinDistance`、`TowerEdgeMargin`、`TowerCount`、`TowerRandomSeed` 和 GameMode 的 `TowerClass`。所有字段缺失或 `TowerClass` 为空/不是 `ABigFishTargetTower` 子类时静默停用。位置在 `±(4000-TowerEdgeMargin)` 内按 `TowerRandomSeed`（0 为随机）拒绝采样 64 次，离玩家至少 `TowerPlayerMinDistance`，Z 取玩家高度，生成成功才写 `TowerSpawned=1`。本票不生成第二座塔，不读 `TowerSpawnInterval`，不清场。
- `DealPlayerDamage` 仍是统一伤害入口，新增内部战斗门控和塔伤害乘区，再按命中前后正生命值差吸血。#119 最终已把 `BP_OpeningProjectile` 命中链接到它，主弹和分裂弹都覆盖；环绕刃与冲击波原本已走它。`AWeaponBase` 与 `TryFireShockwave` 未改反射筛选，冲击波同样会打到 `Tower`。
- 塔 Buff 六类 id：0 伤害、1 攻速、2 吸血、3 移速、4 生命、5 当前武器进化。权重、数值全部通过 ConfigCDO 反射读取；缺失或非正时该类不进池。池少于 3 类直接返回 false。
- 伤害：`DealPlayerDamage` 传 `Damage × (1+TowerBuffDamagePct)^层数`。攻速：导弹开火间隔的速率乘区再乘 `(1+TowerBuffAttackSpeedPct)^层数`，仍取 `PlayerFireIntervalMin` 下限；环绕刃把 `OrbitBladeHitInterval` 除以同一倍率并夹到 `PlayerFireIntervalMin`，选中后写所有自有刃的 `HitInterval`。吸血：`UpgradeLifestealAdd×普通等级 + TowerBuffLifestealPct×层数`，沿用单次与每秒上限。移速：按新旧层数因子比值放大当前 `MoveSpeedRef`，同步 `MaxWalkSpeed`；普通移速卡在塔层数存在时按 `UpgradeMoveSpeedAdd×(1+p×层数)` 增量加。生命：`MaxHealth` 与 `Health` 各加 `TowerBuffHealthAdd`。进化：导弹 `GetOpeningShotOffsets` 弹数改为 `1 + MultiShot + TowerBuffExtraProjectiles×层数`；环绕刃读 `TowerBuffExtraBlades`，有正数才调用带数量的加刃 helper 并重排，否则该类不进镰刀池。
- 普通 4 号卡等级改读子系统显式计数，加刃成功才递增；塔加刃只加塔层数，不污染普通卡等级和封顶。
- 奖励流程：`FillTowerBuffOptions` 六类加权无放回抽三张、互不相同，写子系统选项 id 和复用 `UpgradeOptionA/B/C`（`CurrentLv` 为当前层数，`MaxLv=0`）。`TryBeginTowerReward` 在门控通过且无已开奖励时先填卡，成功才置 `bTowerRewardOpen`。`PickTowerRewardOption` 不读战斗门控，只应用选中 Buff、清奖励状态，不碰 XP、Level、XPToNext 或普通卡计数。`NotifyTowerDefeated` 只在运行中且未结束时累计 `TowerDefeated`，并通过反射调用 BP_GameMode 的 `BeginTowerReward`。
- 正式配置新增 20 个字段：16 个来自 `Tools/balance_r5.json` 的塔基线，加 `TowerPlayerMinDistance=600`、`TowerEdgeMargin=300`、`TowerHitRadius=120`、`TowerRandomSeed=0`。`TowerBuffExtraBlades` 没进 `FORMAL_CFG`；模型没有该值，等待裁定。
- 为 Editor 脚本化的两处补充：`FillUpgradeOptions` 开头在 `bTowerRewardOpen=true` 时直接返回 true，保留 `FillTowerBuffOptions` 已写好的塔选项，使 `BeginTowerReward` 可以复用既有 `BeginLevelUp` 的门控/视图/ShowLevelUp 尾链。`TickTowerTimeline` 读塔类时先读 `TowerClass`（`FClassProperty`），为空时再读对象引用变量 `TowerClassTemplate` 的 `GetClass()`；两者都没有或不是 `ABigFishTargetTower` 子类则停用首塔。

## Editor 脚本（本步新增）

- `Tools/editor_121_target_tower.py` 默认纯 dry-run，不导入 `mcp_ue`、不连接；显式 `--execute` 才执行 config → tower → gmvar，`--graphs` 或 `--only graphs` 才做图阶段草案。执行前要求 `IsPIERunning=False` 且目标资产不 dirty，先把 uasset 与 `snapshot.json`（变量/CDO 值/图 DSL）备份到 `Tools/out/editor121-backup-*`，失败即停。
- config 阶段给 `BP_GameConfig` 补 20 个变量（int 3 个、float 17 个）、写 `FORMAL_CFG` 值、编译保存，逐项读回并对比改前其他成员未变。tower 阶段创建 `/Game/Game/Towers/BP_TargetTower`（父类 `ABigFishTargetTower`）并加两个 StaticMeshComponent（`TowerBaseMesh` = `SM_Rock_SmallA`，`TowerHighlightMesh` = 引擎 Cone，`M_Kenney_colorYellow`，`NoCollision`），读回父类、组件、网格、材质、碰撞后只保存该资产。gmvar 阶段加 `TowerClassTemplate`（`ABigFishTargetTower` 对象引用）默认指向 `BP_TargetTower` CDO。
- 图阶段草案：`PickOption` 入口插 `IsTowerRewardOpen(Self)` → Branch → then 调 `PickTowerRewardOption(Self, Index)` → 跳 `RefreshXPToNext` 之后的公共尾，else 走原链；新建 `BeginTowerReward` 函数：`TryBeginTowerReward(Self)` → Branch → then 调既有 `BeginLevelUp`，else 返回。改前只读预检，引脚名/节点形状不符即停，编译后读回校验并只保存 `BP_GameMode`。
- `Content/Game/Towers/README.md` 已离线新增，不含 uasset。`Tools/EDITOR_121_TARGET_TOWER.md` 写清命令、备份、设计差异和仍需人工确认的 MCP 操作。新增 `Tools/test_editor_121_script.py` 并接入 `playcheck.py` 第 5 步。

## 离线验证（合并后重跑）

- `python -m compileall -q Tools`：通过。
- `python Tools/test_tower_loop.py`：200 PASS / 0 FAIL。覆盖模型与正式配置对账、塔 Buff 公式字面值、六类池与三张不同、塔类结构、门控、统一伤害、奖励流程、普通 4 号卡隔离、首塔时间线边界、`FillUpgradeOptions` 塔奖励短路与 `TowerClassTemplate` 回退。
- `python Tools/test_editor_121_script.py`：65 PASS / 0 FAIL。覆盖默认 dry-run 不连网、参数门控、20 字段草案、备份/校验 token、图规划纯函数（三分支公共尾、WorldContext 来源、入口识别）。
- `python Tools/test_base_growth_cards.py`：97 PASS / 0 FAIL。`python Tools/test_balance_model.py`：96 PASS / 0 FAIL。
- `spawn_pacing_check.check_formal()`：True，计数 150，哈希见上。
- `python Tools/playcheck.py`：PASS，第 4 步是 `test_tower_loop.py`。
- UBT：`Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`，最终 Result: Succeeded；本步加入 `FillUpgradeOptions` 短路和 `TowerClassTemplate` 回退后再次增量编译成功。未启动 UE。
- `round2_gate.py` 本次未运行：它需要连接编辑器 MCP，超出纯离线授权。没有 PIE、编辑器、截图或手感证据，不能写成验收通过。

## Editor 接线待办（离线阶段记录，已被收口替代）

#119 最终已落地、无需重复：`BP_GameConfig` 的 `PlayerFireIntervalMin`、`UpgradeFireRateAdd`、`UpgradeProjectileSpeedAdd`、`UpgradeLifestealAdd`、`LifestealPerHitCap`、`LifestealPerSecondCap`、三个权重及 0-2 步长；`BP_PlayerCharacter` 开火计时 `GetRunFireInterval` 与 `TimerHandle`；`BP_OpeningProjectile` 命中链 `DealPlayerDamage`（`TakeHit` 已移除）与 `ApplyRunProjectileSpeed`。

1. 在独占编辑器时段创建 `Content/Game/Towers/` 与目录 README，建 `BP_TargetTower`，父类 `ABigFishTargetTower`。外观复用 `SM_Rock_SmallA` 或 `SM_Stump_Round` 底座、引擎 Cone 与 `M_Kenney_colorYellow`，装饰网格 NoCollision。保留 C++ 的 `HitArea` 根球 QueryOnly/Overlap。不加 `Enemy` 标签、血条或死亡奖励。本票没有该 uasset。
2. `BP_GameConfig` 加 20 个字段并填正式值：`TowerCount=8`、`TowerFirstSpawnTime=45`、`TowerSpawnInterval=75`、`TowerMaxHealth=60`、`TowerBuffDamagePct=0.4`、`TowerBuffAttackSpeedPct=0.4`、`TowerBuffLifestealPct=0.03`、`TowerBuffMoveSpeedPct=0.15`、`TowerBuffHealthAdd=6`、`TowerBuffExtraProjectiles=1`、`TowerBuffWeightDamage=6`、`TowerBuffWeightAttackSpeed=6`、`TowerBuffWeightEvolution=6`、`TowerBuffWeightLifesteal=1`、`TowerBuffWeightHealth=1`、`TowerBuffWeightMoveSpeed=1`、`TowerPlayerMinDistance=600`、`TowerEdgeMargin=300`、`TowerHitRadius=120`、`TowerRandomSeed=0`。`TowerBuffExtraProjectiles`、`TowerCount`、`TowerRandomSeed` 保持整数，其余双精度/浮点均可。保存后重录资产基线。模型裁定 `TowerBuffExtraBlades` 之前不要先加。
3. `BP_GameMode` 加变量 `TowerClass`（Class Reference，基类 `BigFishTargetTower`，默认 `BP_TargetTower`），或让脚本加对象引用变量 `TowerClassTemplate`（默认 BP_TargetTower CDO）。C++ 两者都认，空的或非子类都会停用首塔生成。MCP 没有创建 Class Reference 变量的工具，脚本走后者。
4. `BP_GameMode` 新建无参函数 `BeginTowerReward`：入口调 `TryBeginTowerReward(Self)` → Branch → then 调既有 `BeginLevelUp` → 返回，else 直接返回。`FillUpgradeOptions` 在 `bTowerRewardOpen=true` 时短路保留塔选项，`BeginLevelUp` 原门控/`LevelUpViewRef`/`ShowLevelUp` 尾链照常执行。`--graphs` 脚本按此建图；若读图/引脚/视图来源不符，需人工复制尾链或修正。
5. `BP_GameMode.PickOption` 入口加分支：`IsTowerRewardOpen(Self)` 为真时，用被点的 0/1/2 调 `PickTowerRewardOption(Self, Index)`，播原有确认音，按普通路径同一组节点关闭面板、清门控、恢复输入，再调 `TryConsumePendingLevelUps`。塔分支不扣 XP、不加 Level、不调 `RefreshXPToNext`。普通路径保留恰好三条 `ApplyUpgradeOption` 链。
6. 已取消在 `BeginLevelUp` 里插 `ClearTowerReward` 的草案：复用 `BeginLevelUp` 开塔奖励会被清掉标志。`bTowerRewardOpen` 由 `PickTowerRewardOption` 清；`TryStartRun` 不用新增塔状态清零，新世界会新建世界子系统。
7. 可选：给 `S_LevelUpView` 加 `bTowerReward`、`WBP_LevelUp` 换塔奖励标题提示。不加也能复用现有面板显示三张塔 Buff 卡；本票没有改这些资产。
8. 改完编译保存后，在允许的编辑器时段跑 `playcheck`、`round2_gate`、`round2_check`、`verify_gate`。`Tools/round2_gate.py` 的 `R5C_BASE_FIELDS` 已加 16 个模型塔字段，`r5base` 会对账 BP_GameConfig。资产哈希在配置还原、门禁通过后再录。

## PIE 待验清单

1. 默认配置停在 0:45：场内只有 1 座塔，血量 60，标签只有 `Tower`，不占普通敌人数；生成点到玩家 XY 距离至少 600，到边至少 300。塔生成、受伤、击倒前后 `Kills`、`RunGold`、`XP`、敌人数不变。注意 #117 后 `FinalBossSpawnTime=720`、`BossCountdownSeconds=180`，塔时间线按 5 分钟级配置读取。
2. 未开局、手动暂停、普通升级面板、塔奖励面板打开时、结算中，直接对塔调 `TakeHit` 或让环绕刃扫到塔：血量、`TowerDefeated` 都不变，也不开新面板；面板打开时 `Elapsed` 冻结。塔奖励面板打开期间仍能通过 `PickOption` 成功选卡。
3. 子弹路线：默认导弹每击塔血量 -2；塔奖励打开时只开一次面板，`UpgradeOptionA/B/C` 的 `OptionId` 三个不同且都在 0..5，`MaxLv=0`，`CurrentLv` 等于当前对应层数。取卡后 `XP`、`Level`、`XPToNext` 都不变。环绕刃路线每击 -8。
4. 逐类看实际状态：伤害后同一目标每击扣血变大（1 层 2→2.8、8→11.2）；导弹攻速看同一窗口实际发弹数与 `GetRunFireInterval`，环绕刃看所有刃的 `HitInterval` 与命中节拍；吸血看非满血玩家 `Health` 按实际伤害增量且守单次/每秒上限；移速看 `MoveSpeedRef` 与 `MaxWalkSpeed` 同时变化，再抽普通移速卡应加 `UpgradeMoveSpeedAdd×(1+0.15×塔层数)`，先机不被覆盖；生命看 `MaxHealth` 与 `Health` 同加 6；导弹进化看 `GetOpeningShotOffsets` 弹数及实际生成弹数，环绕刃进化看实际刃数增加而普通 4 号卡等级不涨、仍受上限 3。
5. 同一选项连续两层：按上述公式应乘方或线性叠加；跨塔叠加要等 #122 能生成第二座塔后再验。
6. 暂停/升级/结算期间 `TowerSpawned` 与 `Elapsed` 不变；恢复后从原值继续。默认首塔 45 秒，本票不验第二座塔和清场。

## 未完成与待裁定

- 环绕刃塔进化 `TowerBuffExtraBlades` 仍没有模型值；镰刀池只有 0..4，`evolution` 被安全排除。镰刀线“至少覆盖当前武器质变效果”仍缺数值裁定。
- `balance_model.py` 只模拟默认导弹；环绕刃塔攻速和进化的数值模型未做。
- 已由 2026-12-20 收口完成：塔资产、21 个配置字段、TowerClassTemplate、BeginTowerReward、PickOption 塔分支、导弹/环绕刃伤塔、塔奖励和四类门控 PIE。旧的“无资产/无 PIE”结论作废，见上。
- #122 的八塔 HUD 进度、小地图、清场等不在本票验收；合并后的 C++ 已含相关实现。未单独重放 bRunActive=false 的未开局态。

## 关键设计与风险

- 塔状态放世界子系统，免去一批 BP_GameMode 变量，但 `BeginTowerReward` 这个蓝图函数名、`TowerClass` 类变量和 `PickOption` 分支仍必须 Editor 接线；缺 `BeginTowerReward` 时塔会被击倒并计数，但不会弹面板。
- 塔伤害乘区在统一 `DealPlayerDamage` 里施加，因此覆盖普通弹、分裂弹、环绕刃和冲击波；模型只对默认导弹做过校准，冲击波是否接受该乘区未单独裁定。
- 吸血按统一入口的实际伤害结算，打塔的实际伤害也会回血；若产品不接受，应在 `DealPlayerDamage` 里按目标标签排除塔，而不是在塔类里移除 `TakeHit`。
- 塔 Buff 不写 `RunDamageBonus`、`BladeDamageBonus` 或普通卡等级。普通 4 号卡改为显式等级；其余普通卡原本已有显式计数。
- `UBigFishRunUpgradeState` 现在每帧 Tick，首塔生成后立即早退；开销可忽略。它在编辑器世界不 Tick。
- 默认配置长于 45 秒且 `TowerClass` 已接好的旧 PIE 阶段会新出现一座塔；依赖普通敌人数量或全部 `TakeHit` 目标的旧断言应确认是否需排除 `Tower` 标签。
- Editor 脚本的图阶段和 CDO 默认值持久化还没有实机验证；`--graphs` 失败即停并留备份。`BeginLevelUp` 复用依赖“入口不检查 XP、视图从 `UpgradeOptionA/B/C` 组件读取”这两个现有行为；PIE 若面板仍显示旧普通卡，应检查 `LevelUpViewRef` 构建来源，必要时回退为独立的 `BeginTowerReward` 尾链。
