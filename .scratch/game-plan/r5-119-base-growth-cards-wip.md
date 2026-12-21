# #119 R5-H 六类基础成长卡

> 2026-12-21 #130 收口：本票最终实现已合入 feat/round5-gameplay 并标记 done；饱和过滤由 #120 收口，模型冲突由 #130 同步。未验的手感与截图见 Tools/VERIFY_GATE.md 的 #130 收口记录。

分支 `r5/119-base-growth-cards`，已合入 `feat/round5-gameplay` tip `4bfe62f`（含 #117/#118/#127/#129）。本票只改源码、工具、配置与指定蓝图，未改 issue，未 push，未合集成。

## 已实现

- 新卡 ID 10 攻速强化、11 弹速强化、12 吸血强化，旧 0-9 保留。基础卡集合 `{0,1,2,10,11,12}` 绕过 `MaxUpgradeLevel`；10/11 只给导弹，12 两把武器都给。卡池遍历 0..12，保持池至少三张、无放回抽三张。
- `BP_GameConfig` 增 9 个字段并保存：`PlayerFireIntervalMin=0.2`、`UpgradeFireRateAdd=0.08`、`UpgradeProjectileSpeedAdd=110`、`UpgradeLifestealAdd=0.02`、`LifestealPerHitCap=1`、`LifestealPerSecondCap=1`、`UpgradeWeightFireRate=3`、`UpgradeWeightProjectileSpeed=3`、`UpgradeWeightLifesteal=3`；同时把 `UpgradeRunDamageBonus`、`UpgradeMaxHealthAdd`、`UpgradeMoveSpeedAdd` 改成 `0.4`、`2`、`20`。`UpgradeBladeDamageBonus=5` 未动。
- `UBigFishRunUpgradeState`（`UWorldSubsystem`）保存 0/1/2/10/11/12 的本局显式计数与吸血窗口。0-2 不再由属性反推；翻倍三张旧卡步长后面板 `CurrentLv` 仍为 1/1/显式次数，证明等级不依赖属性差。
- `BP_PlayerCharacter`：开火定时 `Time` 改接 `GetRunFireInterval`；新增 `TimerHandle` 成员并把 `SetTimerbyFunctionName.ReturnValue` 存入它。`RefreshOpeningFireTimer` 清该 handle 后按新间隔重设 `FireOpeningShot`，不清 Pawn 其他计时器。
- `BP_OpeningProjectile`：`BeginPlay` 末尾调用 `ApplyRunProjectileSpeed(Self, Self)`；命中链 `SetbHitDone → DealPlayerDamage → SpawnSplitMissiles → DestroyActor`，旧 `TakeHit` 已移除；`MaxRange` 仍取 `OpeningProjectileRange=1000`。分裂小弹由 C++ 补当前弹速。
- 吸血统一入口 `DealPlayerDamage` 按命中前后 `Health` 的正值差算实际伤害，目标扣成负数时按剩余生命封顶，不把过量伤害计入吸血。`ApplyLifestealFromActualDamage` 先夹单次 `LifestealPerHitCap`，再夹全武器共享 1 秒窗口的 `LifestealPerSecondCap` 和 `MaxHealth - Health`。环绕刃接触与冲击波已走该入口。
- 模型/工具：`formal_defaults.py` 对齐模型；`balance_model.py` 增四个纯函数；`balance_r5.json` 原值已一致未改；`balance_r5_report.md` 重算只删 9 行已同步差异。新增 `test_base_growth_cards.py`（97 项）并挂 playcheck 第 3 步。`round2_check.py` 增 `basecards` 阶段并同步六张基础池断言；`round2_gate.py` 增新字段/helper/计时器/主弹入口静态检查；`spawn_pacing_check.py` 更新指纹与成员数。
- 资产基线已重录：`BP_GameConfig` sha256=`EDF2004E5B80CC3C2B037B5E6B38232B9F0DBFC7A0C1BEF5BEF17CB4355A1EE9`，size=151650，`Tools/out/backup/BP_GameConfig.uasset` 同步；`check_asset_hash.py verify` PASS。

## 离线与编辑器证据

- `python Tools/test_balance_model.py`：96 PASS / 0 FAIL。
- `python Tools/test_base_growth_cards.py`：97 PASS / 0 FAIL；`python Tools/playcheck.py` PASS。
- `python Tools/round2_gate.py`：`ROUND2_STATIC PASS problems=0`（含严格计时器接 `GetRunFireInterval`、`SetTimerHandle`/`TimerHandle`、主弹 `ApplyRunProjectileSpeed`/`DealPlayerDamage`、无 `TakeHit` 检查）。
- `round2_check.py --tag base119f --phases basecards`：**75/75 PASS**，报告 `Tools/out/round2_check_base119f_20261220-191957_report.txt`。实际读数：攻速 0 级 6 秒 13 发/中位 0.5013 秒，10 级 25 发/0.27455 秒，20 级 34 发/0.1969 秒，21 级 35 发/0.19785 秒；弹速 0 级 LaunchSpeed=1100、实测中位 1099.6cm/s、MaxRange=1000、最远位移 943.1；5 级 LaunchSpeed=1650、实测中位 1562.7cm/s、MaxRange=1000、最远位移 862.8；默认主弹首击实际伤害 3.20、Health +0.064；同帧 3 目标冲击波实际伤害 75、原始吸血 1.5 被每秒上限截到 1.0；单次上限（临时 UpgradeLifestealAdd=0.5）实际 25、原始 12.5 截到 1.0；请求 40 点连续三次实际伤害 [40,40,20]、Health 增量 [0.8,0.8,0.4]。
- `round2_check.py --tag lv119b --phases levelup`：45/45 PASS；`--tag pool119c --phases pool`：10/10 PASS（六张基础池，封顶质变卡退出后连续四次面板均为三张不同基础卡，基础卡 11 选到超过 MaxUpgradeLevel=1 并显示递增次数）。
- 关掉中断影响后重跑：`round2_check.py --tag r5119sub --phases pool,hud,r5base,weaponmodels` 的 HUD、武器模型、基础战斗大部分通过；`r5base` 唯一红为既有的"导弹飞满射程"（玩家在 3950 角落朝 +X，70cm 被墙销毁，`Tools/VERIFY_GATE.md` 已由 #129 记录为已知待判时序/回归，不是 #119 引入）。第一次 `pool` 阶段有两次 Slate 点击 `OptionId=2` 未使 Level 递增，第三次 `pool119c` 10/10 全过，按隐藏窗口输入时序偶发记录给 #130。
- 全量 `python Tools/verify_gate.py --tag r5119` 启动后在 perf 阶段被主动中断，未形成完整 PASS：中断前观察到一个 `levelup` 点击 4→4（单独重跑 45/45 PASS）与 perf 1% low FPS=17.8（<20）失败；其余未跑完。`gate.lock` 已清理。
- UBT：合入 `4bfe62f` 后编译和最终 `BigFishWeaponLibrary.cpp`（实际伤害负值封顶）重编均 `Result: Succeeded`；全程只跑 UBT，未另开编辑器。
- 没有人工截图验收；不需要、也没有启动第二个编辑器。编辑器 PID 关闭后才提交。

## 未完成与决定点

- 口径冲突仍保留：攻速 19 级触底 0.2 秒，之后只增计数；默认导弹 13 级吸血稳态触及每秒 1.0 上限。六类卡仍无限入池，未加饱和过滤；饱和后留池、按 #120 退池、改模型上限/效果由 lead 在 #120 裁定。
- 模型中的塔 Buff 项（`TowerBuffAttackSpeedPct`、`TowerBuffLifestealPct`）当前分支还没有塔实现，C++ 攻速/吸血只含普通升级等级项；塔票接入时把塔层数计入同一公式。
- 新卡还没有 HUD 读数/专属视觉反馈；本票用实际战斗读数取证，玩家可见反馈需要 #120/后续 UI 票。
- 先机真实注入的 PIE 污染未单独构造（受工具限制不能写 PIE 实例属性）；用翻倍步长验证了 0-2 等级不按属性反推，静态实现已改为显式计数。
- 全量 verify_gate、perf 与人工目视待 #130/用户空闲时完成；`r5base` 的射程红是合入前已登记的已知项。
