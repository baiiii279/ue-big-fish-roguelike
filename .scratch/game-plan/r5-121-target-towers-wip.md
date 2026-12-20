# #121 R5-J 首座目标塔离线 WIP

分支 `r5/121-target-towers`，基线 `2ca1206`（r5/119）。只改 C++、Python 工具和文档，没有改 uasset，没有启动或连接编辑器、PIE、浏览器。运行时、画面和数值验收都尚无证据。

## 源码实现

- `ABigFishTargetTower` 直接继承 `AActor`，根组件 `HitArea` 是 QueryOnly 球，全通道 Overlap，不阻挡玩家。构造函数只加 `Tower` 标签，不加 `Enemy`。没有敌人继承、接触伤害、血量条、击杀金币或经验代码。
- 塔的 `TakeHit(double)` 第一条是 `UBigFishRunLibrary::IsCombatBlocked(this)`；随后拒绝已击倒、非正伤害、无效配置，以及 `Elapsed >= FinalBossSpawnTime`。扣血下限 0，归零后先置 `bDefeated`、关碰撞、调 `NotifyTowerDefeated`，再销毁。`ClearWithoutReward` 只关碰撞并销毁，不通知。
- `UBigFishRunUpgradeState` 从 `UWorldSubsystem` 改为 `UTickableWorldSubsystem`；新增六类塔 Buff 层数、`TowerSpawned`、`TowerDefeated`、`bTowerRewardOpen`、`TowerOptionId0/1/2` 和普通 4 号卡显式等级 `BladeCountLevel`。子系统只在游戏世界 Tick，调用 `UBigFishRunLibrary::TickTowerTimeline`。
- 首塔时间线读 `Elapsed`、`TowerFirstSpawnTime`、`FinalBossSpawnTime`、`TowerMaxHealth`、`TowerHitRadius`、`TowerPlayerMinDistance`、`TowerEdgeMargin`、`TowerCount`、`TowerRandomSeed` 和 GameMode 的 `TowerClass`。所有字段缺失或 `TowerClass` 为空/不是 `ABigFishTargetTower` 子类时静默停用。位置在 `±(4000-TowerEdgeMargin)` 内按 `TowerRandomSeed`（0 为随机）拒绝采样 64 次，离玩家至少 `TowerPlayerMinDistance`，Z 取玩家高度，生成成功才写 `TowerSpawned=1`。本票不生成第二座塔，不读 `TowerSpawnInterval`，不清场。
- `DealPlayerDamage` 仍是统一伤害入口，新增内部战斗门控和塔伤害乘区，再按生命差吸血。子弹蓝图（Editor 待办）改走它后，主弹与分裂弹都会覆盖；环绕刃与冲击波原本已走它。`AWeaponBase` 与 `TryFireShockwave` 未改反射筛选，冲击波同样会打到 `Tower`。
- 塔 Buff 六类 id：0 伤害、1 攻速、2 吸血、3 移速、4 生命、5 当前武器进化。权重、数值全部通过 ConfigCDO 反射读取；缺失或非正时该类不进池。池少于 3 类直接返回 false。
- 伤害：`DealPlayerDamage` 传 `Damage × (1+TowerBuffDamagePct)^层数`。攻速：导弹开火间隔的速率乘区再乘 `(1+TowerBuffAttackSpeedPct)^层数`，仍取 `PlayerFireIntervalMin` 下限；环绕刃把 `OrbitBladeHitInterval` 除以同一倍率并夹到 `PlayerFireIntervalMin`，选中后写所有自有刃的 `HitInterval`。吸血：`UpgradeLifestealAdd×普通等级 + TowerBuffLifestealPct×层数`，沿用单次与每秒上限。移速：按新旧层数因子比值放大当前 `MoveSpeedRef`，同步 `MaxWalkSpeed`；普通移速卡在塔层数存在时按 `UpgradeMoveSpeedAdd×(1+p×层数)` 增量加。生命：`MaxHealth` 与 `Health` 各加 `TowerBuffHealthAdd`。进化：导弹 `GetOpeningShotOffsets` 弹数改为 `1 + MultiShot + TowerBuffExtraProjectiles×层数`；环绕刃读 `TowerBuffExtraBlades`，有正数才调用带数量的加刃 helper 并重排，否则该类不进镰刀池。
- 普通 4 号卡等级改读子系统显式计数，加刃成功才递增；塔加刃只加塔层数，不污染普通卡等级和封顶。
- 奖励流程：`FillTowerBuffOptions` 六类加权无放回抽三张、互不相同，写子系统选项 id 和复用 `UpgradeOptionA/B/C`（`CurrentLv` 为当前层数，`MaxLv=0`）。`TryBeginTowerReward` 在门控通过且无已开奖励时先填卡，成功才置 `bTowerRewardOpen`。`PickTowerRewardOption` 不读战斗门控，只应用选中 Buff、清奖励状态，不碰 XP、Level、XPToNext 或普通卡计数。`NotifyTowerDefeated` 只在运行中且未结束时累计 `TowerDefeated`，并通过反射调用 BP_GameMode 的 `BeginTowerReward`。
- 正式配置新增 20 个字段：16 个来自 `Tools/balance_r5.json` 的塔基线，加 `TowerPlayerMinDistance=600`、`TowerEdgeMargin=300`、`TowerHitRadius=120`、`TowerRandomSeed=0`。`TowerBuffExtraBlades` 没进 `FORMAL_CFG`；模型没有该值，等待裁定。

## 离线验证

- `python -m py_compile` 通过：`formal_defaults.py`、`balance_model.py`、`test_balance_model.py`、`test_base_growth_cards.py`、`test_tower_loop.py`、`playcheck.py`、`verify_gate.py`、`round2_gate.py`、`round2_check.py`、`blade_formation_pie.py`。
- `python Tools/test_tower_loop.py`：196 PASS / 0 FAIL。覆盖模型与正式配置对账、塔 Buff 公式字面值、六类池与三张不同、塔类结构、门控、统一伤害、奖励流程、普通 4 号卡隔离、首塔时间线边界。
- `python Tools/test_base_growth_cards.py`：97 PASS / 0 FAIL。`python Tools/test_balance_model.py`：96 PASS / 0 FAIL。
- `python Tools/balance_model.py report` 重算报告，同步移除 16 行塔字段的正式配置差异。
- `Tools/spawn_pacing_check.py` 的 `FORMAL_CFG` 冻结计数/指纹更新为 149 和新哈希。基线 #119 已经是 129 对 120，属于 #119 遗留漂移，本票一并同步。
- `python Tools/playcheck.py`：PASS，第 4 步是新测试。
- UBT：`Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`，Result: Succeeded；首次全量 78.26 秒，最终增量 15.66 秒。日志中无新文件 warning，只有原有 `ArenaDecor.cpp` double 截断 warning。未启动 UE。
- 没有 PIE、编辑器、截图或手感证据，不能写成验收通过。

## Editor 接线待办

1. 在独占编辑器时段创建 `Content/Game/Towers/` 与目录 README，建 `BP_TargetTower`，父类 `ABigFishTargetTower`。外观复用 `SM_Rock_SmallA` 或 `SM_Stump_Round` 底座、引擎 Cone 与 `M_Kenney_colorYellow`，装饰网格 NoCollision。保留 C++ 的 `HitArea` 根球 QueryOnly/Overlap。不加 `Enemy` 标签、血条或死亡奖励。本 WIP 没有该 uasset。
2. `BP_GameConfig` 加 20 个字段并填正式值：`TowerCount=8`、`TowerFirstSpawnTime=45`、`TowerSpawnInterval=75`、`TowerMaxHealth=60`、`TowerBuffDamagePct=0.4`、`TowerBuffAttackSpeedPct=0.4`、`TowerBuffLifestealPct=0.03`、`TowerBuffMoveSpeedPct=0.15`、`TowerBuffHealthAdd=6`、`TowerBuffExtraProjectiles=1`、`TowerBuffWeightDamage=6`、`TowerBuffWeightAttackSpeed=6`、`TowerBuffWeightEvolution=6`、`TowerBuffWeightLifesteal=1`、`TowerBuffWeightHealth=1`、`TowerBuffWeightMoveSpeed=1`、`TowerPlayerMinDistance=600`、`TowerEdgeMargin=300`、`TowerHitRadius=120`、`TowerRandomSeed=0`。`TowerBuffExtraProjectiles`、`TowerCount`、`TowerRandomSeed` 保持整数，其余双精度/浮点均可。保存后重录资产基线。模型裁定 `TowerBuffExtraBlades` 之前不要先加。
3. `BP_GameMode` 加变量 `TowerClass`（Class Reference，基类 `BigFishTargetTower`，默认 `BP_TargetTower`）。C++ 只读 `FClassProperty`；软类引用、缺变量、空值或非子类都会停用首塔生成。
4. `BP_GameMode` 新建无参函数 `BeginTowerReward`。先调 `TryBeginTowerReward(Self)`；返回 true 后复制 `BeginLevelUp` 成功分支的同一尾链：`bLevelUpOpen`、`GateMode`、`bManualPaused`、玩家控制器输入/暂停、`LevelUpViewRef` 和 `AC_UIFlow.ShowLevelUp`。不要调用 `BeginLevelUp` 本体，不要新 GateMode。返回 false 时不改门控、不弹窗。塔被击倒时 C++ 会按这个名字反射调用它。
5. `BP_GameMode.PickOption` 入口加分支：`IsTowerRewardOpen(Self)` 为真时，用被点的 0/1/2 调 `PickTowerRewardOption(Self, Index)`，播原有确认音，按普通路径同一组节点关闭面板、清门控、恢复输入，再调 `TryConsumePendingLevelUps`。塔分支不扣 XP、不加 Level、不调 `RefreshXPToNext`。普通路径保留恰好三条 `ApplyUpgradeOption` 链。
6. 普通 `BeginLevelUp` 成功路径调用 `ClearTowerReward(Self)`，防止旧的塔奖励标志劫持普通选卡。`TryStartRun` 不用新增塔状态清零；新世界会新建世界子系统，重开关卡即清零。
7. `BP_OpeningProjectile` 的 `OnActorBeginOverlap` 去掉 `Cast To BP_EnemyBase` 与直接 `TakeHit`，改成 `DealPlayerDamage(Self, OtherActor, Damage)`。保留 `bHitDone`、命中后的 `SpawnSplitMissiles` 与销毁顺序。不改这一处，子弹打不到塔。
8. 导弹塔攻速要变成实际射速，需完成 #119 已列的玩家计时器接线：`BP_PlayerCharacter` 开火计时器按 `GetRunFireInterval` 重排，或确认 Pawn 的 `TimerHandle` 是活动的开火计时器，选中后 `RefreshOpeningFireTimer` 能命中它。环绕刃无需额外蓝图接线。
9. 可选：给 `S_LevelUpView` 加 `bTowerReward`、`WBP_LevelUp` 换塔奖励标题提示。不加也能复用现有面板显示三张塔 Buff 卡；本票没有改这些资产。
10. 改完编译保存后，在允许的编辑器时段跑 `playcheck`、`round2_gate`、`round2_check`、`verify_gate`。`Tools/round2_gate.py` 的 `R5C_BASE_FIELDS` 已加 16 个模型塔字段，`r5base` 会对账 BP_GameConfig。资产哈希在配置还原、门禁通过后再录。

## PIE 待验清单

1. 默认配置停在 0:45：场内只有 1 座塔，血量 60，标签只有 `Tower`，不占普通敌人数；生成点到玩家 XY 距离至少 600，到边至少 300。塔生成、受伤、击倒前后 `Kills`、`RunGold`、`XP`、敌人数不变。
2. 未开局、手动暂停、普通升级面板、塔奖励面板打开时、结算中，直接对塔调 `TakeHit` 或让环绕刃扫到塔：血量、`TowerDefeated` 都不变，也不开新面板；面板打开时 `Elapsed` 冻结。塔奖励面板打开期间仍能通过 `PickOption` 成功选卡。
3. 子弹路线：默认导弹每击塔血量 -2；塔奖励打开时只开一次面板，`UpgradeOptionA/B/C` 的 `OptionId` 三个不同且都在 0..5，`MaxLv=0`，`CurrentLv` 等于当前对应层数。取卡后 `XP`、`Level`、`XPToNext` 都不变。环绕刃路线每击 -8。
4. 逐类看实际状态：伤害后同一目标每击扣血变大（1 层 2→2.8、8→11.2）；导弹攻速看同一窗口实际发弹数与 `GetRunFireInterval`，环绕刃看所有刃的 `HitInterval` 与命中节拍；吸血看非满血玩家 `Health` 按实际伤害增量且守单次/每秒上限；移速看 `MoveSpeedRef` 与 `MaxWalkSpeed` 同时变化，再抽普通移速卡应加 `UpgradeMoveSpeedAdd×(1+0.15×塔层数)`，先机不被覆盖；生命看 `MaxHealth` 与 `Health` 同加 6；导弹进化看 `GetOpeningShotOffsets` 弹数及实际生成弹数，环绕刃进化看实际刃数增加而普通 4 号卡等级不涨、仍受上限 3。
5. 同一选项连续两层：按上述公式应乘方或线性叠加；跨塔叠加要等 #122 能生成第二座塔后再验。
6. 暂停/升级/结算期间 `TowerSpawned` 与 `Elapsed` 不变；恢复后从原值继续。默认首塔 45 秒，本票不验第二座塔和清场。

## 未完成与待裁定

- 环绕刃塔进化 `TowerBuffExtraBlades` 没有模型值。本 WIP 不发明数值；镰刀池当前只有伤害、攻速、吸血、移速、生命 5 类，`evolution` 被安全排除。要满足“至少覆盖当前武器质变效果”的镰刀线，需 lead/模型给出数值并同步 `FORMAL_CFG`、`BP_GameConfig`、静态测试。
- `balance_model.py` 只模拟默认导弹，没有环绕刃塔攻速有效接触间隔与塔进化刃数模型。导弹线数值已有离线模型对账；镰刀线不能声称已校准。
- 没有任何 Editor/蓝图/uasset 改动；PIE、视觉、手感和实机数值结果均未验证。
- 未做 #122 的八塔时间线、清场、HUD 进度、小地图标记与投影修正；`ClearWithoutReward`、`TowerSpawned/TowerDefeated` 和每世界状态留给 #122 复用。
- 集成分支 `feat/round5-gameplay` 有 #117 对 `BigFishRunLibrary`、#129/#130 对武器库的改动；合并时需人工处理 `BigFishRunLibrary.h/.cpp`、`BigFishWeaponLibrary.cpp/.h` 的冲突，保留双方新增，并重跑静态与 UBT。本票的子系统 Tick 独立于 GameMode 的 `TickRunTimeline`，不依赖 #117 的函数存在。

## 关键设计与风险

- 塔状态放世界子系统，免去一批 BP_GameMode 变量，但 `BeginTowerReward` 这个蓝图函数名、`TowerClass` 类变量和 `PickOption` 分支仍必须 Editor 接线；缺 `BeginTowerReward` 时塔会被击倒并计数，但不会弹面板。
- 塔伤害乘区在统一 `DealPlayerDamage` 里施加，因此覆盖普通弹、分裂弹、环绕刃和冲击波；模型只对默认导弹做过校准，冲击波是否接受该乘区未单独裁定。
- 吸血按统一入口的实际伤害结算，打塔的实际伤害也会回血；若产品不接受，应在 `DealPlayerDamage` 里按目标标签排除塔，而不是在塔类里移除 `TakeHit`。
- 塔 Buff 不写 `RunDamageBonus`、`BladeDamageBonus` 或普通卡等级。普通 4 号卡改为显式等级；其余普通卡原本已有显式计数。
- `UBigFishRunUpgradeState` 现在每帧 Tick，首塔生成后立即早退；开销可忽略。它在编辑器世界不 Tick。
- 默认配置长于 45 秒且 `TowerClass` 已接好的旧 PIE 阶段会新出现一座塔；依赖普通敌人数量或全部 `TakeHit` 目标的旧断言应确认是否需排除 `Tower` 标签。
