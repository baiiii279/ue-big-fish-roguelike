# #119 R5-H 六类基础成长卡离线 WIP

分支 `r5/119-base-growth-cards`，原始基线 `04b7b1a`（`r5/118-unlimited-level-xp`），已合入最新 `feat/round5-gameplay` tip `f13dc20`（含 #117/#118/#129）。本票改动只有 C++、Python 工具和文档；合并带入了集成方已提交的 uasset，本票没有编辑 uasset，没有连接或启动编辑器、PIE、浏览器。

## 已完成源码

- 新卡 ID 10 攻速强化、11 弹速强化、12 吸血强化，旧 0-9 保留。基础卡集合为 `{0,1,2,10,11,12}`，全部绕过 `MaxUpgradeLevel`；10、11 只给导弹，12 两把武器都给，避免镰刀抽到无效果的攻速/弹速。卡池遍历 0..12，保持 #118 的池至少三张、无放回抽三张。
- 权重新增 `UpgradeWeightFireRate`、`UpgradeWeightProjectileSpeed`、`UpgradeWeightLifesteal`。新卡标题沿用 C++ 中文常量，说明里的数值从 ConfigCDO 读取。
- 新增 `UBigFishRunUpgradeState`（`UWorldSubsystem`）保存 0/1/2/10/11/12 的本局显式等级计数和吸血窗口。0-2 的等级不再从伤害、生命、移速反推，先机和未来塔 Buff 不会污染等级；PIE 重开或切世界会新建子系统，不需要改 `BP_GameMode` 变量或 `TryStartRun`。
- 新增 helper：`GetRunFireInterval`、`GetRunProjectileSpeed`、`GetRunLifestealFraction`、`GetRunUpgradeLevel`、`DealPlayerDamage`、`ApplyLifestealFromActualDamage`、`ApplyRunProjectileSpeed`、`RefreshOpeningFireTimer`。
- 攻速：`max(PlayerFireIntervalMin, PlayerFireInterval / (1 + UpgradeFireRateAdd * 等级))`。10 号生效后调 `RefreshOpeningFireTimer`：只处理玩家身上已激活的 `TimerHandle`，清这个 handle 再按新间隔重设 `FireOpeningShot`，不清 Pawn 的其他计时器。找不到该变量或计时器未激活时返回 false，计数仍然完成；这条反射依赖必须在编辑器阶段核对。
- 弹速：`OpeningProjectileSpeed + UpgradeProjectileSpeedAdd * 等级`。`ApplyRunProjectileSpeed` 写 `LaunchSpeed`、`InitialSpeed`、`MaxSpeed`，同时改 `ProjectileMovement` 的初速、上限和当前速度方向。分裂小弹生成后调用该 helper，`MaxRange` 没有改。
- 吸血：`DealPlayerDamage` 读目标 `Health` 前后差作为实际伤害，再交给 `ApplyLifestealFromActualDamage`。先取 `min(实际伤害 * 比例, LifestealPerHitCap)`，再按世界共享的 1 秒窗口取 `min(每秒剩余, MaxHealth - Health)`，只把实际写进 `Health` 的量计入窗口。过量伤害不算，AoE 同帧多次命中共享窗口。`AWeaponBase` 接触伤害和 `TryFireShockwave` 已切到统一入口。
- `Tools/formal_defaults.py` 对齐模型：`UpgradeRunDamageBonus=0.4`、`UpgradeMaxHealthAdd=2`、`UpgradeMoveSpeedAdd=20`，新增 `PlayerFireIntervalMin=0.2`、`UpgradeFireRateAdd=0.08`、`UpgradeProjectileSpeedAdd=110`、`UpgradeLifestealAdd=0.02`、`LifestealPerHitCap=1`、`LifestealPerSecondCap=1`，以及三个权重 3。`UpgradeBladeDamageBonus=5` 不在模型内，未动。
- `Tools/balance_model.py` 增加攻速、弹速、吸血比例、单次吸血四个纯函数，模拟里改为调用它们，结果不变。`Tools/test_balance_model.py` 增加曲线、触底、弹速时长、吸血稳态与正式配置对账断言。`Tools/balance_r5.json` 已有同一组模型值，无需改；`Tools/balance_r5_report.md` 用 report 重算，只删掉 9 行已同步差异。
- 新增 `Tools/test_base_growth_cards.py` 并挂到 `playcheck.py` 第 3 步，覆盖吸血窗口规则、显式计数与 C++ 接线。
- 工具同步：`round2_check.phase_unlimited_pool` 的基础池改为导弹六张、镰刀四张，等待上限放宽到 240 秒；`blade_formation_pie.py` 把三个新权重显式置 0；`round2_gate.py` 和 `verify_gate.py` 增加新字段与 helper 检查，计时器来源允许 `GetRunFireInterval`，分裂的命中上游允许 `DealPlayerDamage`。

## 离线验证

- `python -m py_compile` 通过：`formal_defaults.py`、`balance_model.py`、`test_balance_model.py`、`test_base_growth_cards.py`、`round2_gate.py`、`round2_check.py`、`verify_gate.py`、`blade_formation_pie.py`、`playcheck.py`。
- `python Tools/test_balance_model.py`：96 PASS / 0 FAIL。
- `python Tools/test_base_growth_cards.py`：97 PASS / 0 FAIL。
- `python Tools/playcheck.py`：PASS，含新静态测试。
- UBT：`Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`。合并前 Result: Succeeded，72.05 秒；合入 `f13dc20` 后重编 Result: Succeeded，103.66 秒；合并后日志没有 warning 或 error。两次都只跑 UBT，未启动 UE。
- `git diff --check`：无输出。
- 没有 PIE 或编辑器运行结果，以上静态和编译结果不代表实机通过。

## 编辑器阶段待办

1. `BP_GameConfig` 增加 9 个字段并填正式值：`PlayerFireIntervalMin=0.2`、`UpgradeFireRateAdd=0.08`、`UpgradeProjectileSpeedAdd=110`、`UpgradeLifestealAdd=0.02`、`LifestealPerHitCap=1`、`LifestealPerSecondCap=1`、`UpgradeWeightFireRate=3`、`UpgradeWeightProjectileSpeed=3`、`UpgradeWeightLifesteal=3`；同时把 `UpgradeRunDamageBonus`、`UpgradeMaxHealthAdd`、`UpgradeMoveSpeedAdd` 改成 0.4、2、20。保存后重录 `Tools/out/asset-baseline.json`。字段加入前 `config_member_check` 会报 9 个缺成员，`config_formal_check` 还会报 3 个旧步长不一致。
2. `BP_PlayerCharacter`：可把 `FireOpeningShot` 定时的 Time 来源改为 `GetRunFireInterval`，并核对玩家 `TimerHandle` 就是活动开火计时器、只有一个开火循环。若变量名或流程不符，改为每次开火后按 `GetRunFireInterval` 单次重排，或显式接 `RefreshOpeningFireTimer`。不要只加一个 `K2_SetTimer` 不清旧计时器。
3. `BP_OpeningProjectile`：在生成后的初始化链调用 `ApplyRunProjectileSpeed(Self, Self)`，或把 `LaunchSpeed`、`InitialSpeed`、`MaxSpeed` 与移动组件初速改接 `GetRunProjectileSpeed`；`MaxRange` 继续取 `OpeningProjectileRange=1000`。把命中调的 `TakeHit` 换成 `DealPlayerDamage(Self, 目标, 伤害)`，保持命中后分裂、随后销毁的执行顺序。主弹是当前离线实现唯一未覆盖的伤害入口。
4. 逐卡 PIE：用真实抽卡验证六类卡都能出现并生效；读实际发弹次数和开火间隔、主弹与分裂弹的每 tick 位移及射程、受伤后单次与同帧多目标吸血的 `Health` 增量；核对先机 1 级时 0-2 等级从 0 开始、选卡后只加 1。现有 PIE 没有本票的逐卡结果。
5. 静态门禁：`verify_gate` 和 `round2_gate` 的资产侧检查仍需在编辑器里运行；新 HUD 读数（攻速、弹速、吸血）未加，若要满足可见反馈验收，需要扩展 `S_HUDView`/`WBP_HUD` 或在游戏内给效果反馈。
6. 已知既有冲突：`blade_formation_pie.py` 只把一个权重设成非 0，而 #118 的 `Pool.Num() < 3` 会让 `FillUpgradeOptions` 返回 false；合并 #118 后这个旧脚本必须改成保留至少三个有效权重并点击目标卡，不能只靠“第一个选项”。本票只补了三个新权重置 0。

## 口径冲突决定点

按模型给定值实现，没有改数值或上限：攻速在第 19 级触底到 0.2 秒，之后继续选卡只增加计数，不再改变间隔；默认导弹无伤害强化时每秒 4 点伤害，13 级吸血比例 0.26 后稳态超过每秒 1 点上限，被 `LifestealPerSecondCap` 截断。当前代码仍按 #119 让六类卡无限入池，没有加饱和后过滤或重定义。饱和后的卡是留在池中、按 #120 退出池，还是修改模型上限/效果，留给 lead 在 #120 编辑器阶段裁定。

模型里的塔 Buff 项（`TowerBuffAttackSpeedPct`、`TowerBuffLifestealPct`）在当前分支还没有塔实现，C++ 吸血比例和攻速只含普通升级等级项；塔票接入时需要把塔层数加进同一公式，不能用反推属性等级。
