# #123 GPT 技能：离线实现与编辑器验收

> 历史记录（改版 5）。Grok、GLM 及其专属检查已于 #133 删除，以下仅作归档。

2026-12-21 收口。主工作区 `feat/round5-gameplay`（含 #122 `e7dfbb1` 与 `0fba03c` 的 InViewPort PIE 改动）完成 Editor 接线与 PIE。Editor PID 9164 由 lead 隐藏启动并最小化；本轮 PIE 全走默认 `PlayMode_InViewPort`，主窗口保持 minimized、`isOnScreen=false`，未回退 Floating，没有可见窗口或前台操作。

## 离线部分（已合入）

- `BigFishRunLibrary.cpp`：`ReadGptClass` 保留 `FClassProperty`、`FSoftClassProperty`，新增 `FObjectPropertyBase` 回退：先 `Cast<UClass>`，否则 `Object->GetClass()`；后续子类、可生成与 Health/MaxHealth 检查不变。
- `formal_defaults.py`：22 个数值进 `FORMAL_CFG`，3 个对象引用默认对象进 `FORMAL_CLASS_CFG`。`balance_r5.json` 补 7 个实现建议值并重算 `balance_r5_report.md`；差异表的四个冲突已在 #130 按模型同步：GptMaxHealth 4000、GrokMaxHealth 40、GrokChargeDamage 2、MidBossMaxHealth 140；report 差异为空。
- `verify_gate.py`：`config_member_check` 接受 `FORMAL_CFG` 与 `FORMAL_CLASS_CFG` 并集；`config_formal_check` 仍只比数值。`spawn_pacing_check.py` 同步冻结计数 173 与哈希。
- `setup_123_gpt_skills.py`：保存/脏检查用包路径、禁止空列表；阶段 `config,meshes,projectile,warning,class_refs,verify`；3 个字段用 `add_object_variable(object_class=/Script/CoreUObject.Object)`，写 CDO 默认对象（Actor 类型对象引用带 `CPF_DisableEditOnTemplate`，CDO 默认值不可写）。
- 预警网格源由 `gen_123_gpt_skill_meshes.py` 生成在 `设计/美术/技能源/`：Fan 24 三角、Lane 2 三角。
- 新增 `gpt_skill_gate.py`、`gpt_skill_pie.py`、`test_123_gpt_skills.py`；本轮把 `gptskills` 接进 `round2_check` 主阶段和默认 phases，把 25 字段检查接进 `round2_gate` 的静态检查 tuple。
- 新增 `editor_123_warning_graph.py`：可重放的 `BP_GptSkillWarning` 事件图接线脚本（带 `--reset`）。

## Editor 实际写入与读回

- `BP_GameConfig`：151 个变量 → 176 个。新增 22 个数值（19 float、3 int）与 3 个对象引用，旧 151 个 CDO 值不变；保存 `BP_GameConfig` 后 `is_dirty=False`。
- 3 个对象引用 CDO 默认值：`GptFanProjectileClass → Default__BP_EnemyProjectile_C`，`GptSummonEnemyClass → Default__BP_Enemy_Normal_C`，`GptWarningActorClass → Default__BP_GptSkillWarning_C`；读取值均含 `Default__..._C`。
- `SM_GptSkillFan`：24 三角，bounds x 0..100、y ±50、z 0；`SM_GptSkillLane`：2 三角，x 0..100、y ±100、z 0。
- `BP_EnemyProjectile`：父类 `BigFishEnemyProjectile`。R5 当时 `ProjectileMesh` 用 `SM_Bullet` + `M_Kenney_colorRed`；2026-12-22 #136 最终清理已改为 `SM_WhaleProjectile` + `M_WhaleProjectile`，相对缩放 (2,2,2)、相对旋转 (0,0,0)、NoCollision、CastShadow=false、bVisible=true 保持。见 `docs/r6-136-cleanup/README.md`。
- `BP_GptSkillWarning`：父类 `BigFishGptSkillWarning`；`FanMesh`/`ChargeMesh`/`SummonMesh` 分别用 `SM_GptSkillFan`/`SM_GptSkillLane`/`SM_DustRing` + `M_DustRing`；相对位置 (0,0,2)，Mobility=Movable，bVisible=false，NoCollision，CastShadow=false，bGenerateOverlapEvents=false。
- 事件图已保存并读回：`OnGptWarningStarted` → `SwitchonEGptSkillWarningShape(InShape)`；Fan 支路 `FanMesh`，Charge 支路 `ChargeMesh`，Summon 支路 `SummonMesh`；每支路 SetVisibility(true) 后 SetRelativeScale3D。DSL：Fan `(MakeVector (/ InRange 100) (/ InRange 100) 1)`，Charge `(MakeVector (/ InRange 100) 1.0 1.0)`，Summon `(MakeVector (/ InRange 50) (/ InRange 50) 1)`。
- `verify_gate.config_member_check`：`MEMBERS GameConfig=176 FORMAL_CFG=173 FORMAL_CLASS_CFG=3 多=0 少=0`；`config_formal_check` 0 problems。
- `round2_gate.py`：`ROUND2_STATIC PASS problems=0`（包含 `GPT_SKILL_GATE config_fields=25 problems=0`）。
- PIE 跑完后 `PropsLease` 恢复使 `BP_GameConfig` 标记 dirty；用 `config_formal_check` 确认值仍全等后只保存 `BP_GameConfig`，再读回 dirty=False，member/formal 仍 0 problems。

## PIE 验收

命令：`python Tools/round2_check.py --tag editor123_gptskills3 --phases gptskills`
报告：`Tools/out/round2_check_editor123_gptskills3_20261221-124359_report.txt`

结果：`round2_check PASS results=49`，PIE 零蓝图运行时错误、Accessed None=0、PIE Error=0。

- Fan：Shape=Fan、Range=1800、Spread=60、Duration=临时 4.0（与配置一致）；前摇 1.667→2.667 秒期间敌弹 0→0；结束后 5 弹，相对 yaw `[-30,-15,0,15,30]`，Damage=2、Speed=550、MaxRange=1800、HitRadius=30；中心弹命中只扣 2，收招前不追加；扇面外躲避扣 0；首批弹超程/出界后清 0。
- Charge：Shape=Charge、Range=450、临时前摇 2.5；前摇 Boss 位移 0；途经位移采样 50/100/.../450，终位移 450，横向 0；命中扣 3，躲避扣 0；EnemyContactDamage=1 时仍只在冲锋扣 3 一次。
- Summon：Shape=Summon、Spread=0、Range=180、临时前摇 4.0；前摇无新增；结束新增 2；每只 Health=MaxHealth=6；累计新增 6（上限）后两轮仍为 6；Boss 血量 2400→2400，bRunEnded=false。
- 狂暴：正常（ratio=0.4）相邻 Fan 间隔 `[1.67, 2.0]`；合法配置 ratio=1.0 让满血即锁存，相邻间隔 `[1.67, 1.66]`；前摇均保持 0.5。
- 暂停：经 SlateInspector PressKey P / `_timeline_toggle_pause` 后 bManualPaused=true、GateMode=1；1 秒内 GM.Elapsed 4.33→4.33、预警 Elapsed 1.333→1.333、Boss 位移 0；恢复后 Elapsed 4.33→5.0，继续推进。

### 测试口径与未覆盖

- 为躲开隐藏内嵌视口下 MCP 调用延迟，PIE 夹具临时把 Fan/Summon 前摇拉到 4.0、Charge 前摇 2.5，并把狂暴间隔前摇设为 0.5；正式默认 0.8/0.8 等由 25 字段 gate 和配置读回保证。Charge 还用测试速度/时长 150/3.0（乘积仍为 450）避免低帧率下单帧位移超出 450；正式 900×0.5 由 gate 保证。所有覆盖经 `PropsLease` 恢复，逐项 `restore_ok` 通过。
- PIE 实例的 `ObjectTools.set_properties` 写 Boss.Health 返回 False（GM 的 bManualPaused/GateMode 也一样）；因此狂暴用合法阈值 1.0 触发锁存来测冷却变化，未在 PIE 做“血量降到阈值再调回”的写回测试。手改血量后的锁存不恢复由 C++ `bEnraged` 契约检查覆盖，如要实测需要另找可写 PIE Health 的工具。
- 隐藏且最小化的编辑器没有可见 Slate 窗口，`SlateInspectorToolset.Snapshot` 返回空串；因此依赖 Slate 文本/Preview 窗口的旧 phases（如 timeline 的 HUD 文本）本轮未能在该窗口状态重跑。`PressKey P` 的暂停仍可工作，gptskills 全部用 MCP 几何/状态读数完成。
- 仍未在本轮 PIE 重做：缺字段负例（会报 GPT_SKILL Error，须单独跑）、默认 12:00 轴整局与 180 秒倒计时、Boss 血条与击杀通知的显式 HUD 读数（沿用 #117/#122 既有链路，本轮未改 NotifyGPT*/TakeHit/TickRunTimeline）、人工目视三种预警与弹体/召唤外观、性能采样。
- `Tools/check_asset_hash.py` 的 ASSETS 已加入 4 个新资产，但未改资产基线；等编辑器关闭后的收工阶段统一 record/backup/verify。

## 本轮验证摘要

- `python Tools/gpt_skill_check.py`：`GPT_SKILL_CHECK fields=25 problems=0`
- `python Tools/setup_123_gpt_skills.py --self-check`：`SETUP_123_SELF_CHECK fields=25 numeric=22 int=3 float=19 class=3 problems=0`
- `python Tools/test_balance_model.py`：96 PASS；`test_base_growth_cards.py`：97 PASS；`test_rt_perf.py`：5 PASS；`test_123_gpt_skills.py`：32 PASS。
- `python Tools/round2_check.py --tag editor123_gptskills3 --phases gptskills`：PASS results=49。
- `python Tools/round2_gate.py`：`ROUND2_STATIC PASS problems=0`。

## 2026-12-21 重启回归：GptWarningActorClass 变 None

- 编辑器重启后 `BP_GameConfig.GptWarningActorClass` 读回 `None`，另外两个类引用正常；176 个变量仍在。
- 读回确认：`BP_GptSkillWarning` 资产存在、父类 `BigFishGptSkillWarning`，CDO 路径 `/Game/Game/Enemies/BP_GptSkillWarning.Default__BP_GptSkillWarning_C` 存在。
- 只在备份后重设 `GptWarningActorClass` 为当前 CDO 并保存 `BP_GameConfig`；`is_dirty=False`。修正前 `BP_GameConfig.uasset` 不含 `Default__BP_GptSkillWarning_C` 字节，修正保存后包含 1 次。`gpt_skill_gate config_fields=25 problems=0`，`round2_gate` `ROUND2_STATIC PASS problems=0`。
- 原因：`GptWarningActorClass` 在 `BP_GptSkillWarning` 事件图编译前写入；蓝图重编译会重建 CDO，配置里仍持有旧 CDO 指针，随后保存时该引用落盘为 None。`editor_123_warning_graph.py` 已在编译并保存警告蓝图后自动把 `GptWarningActorClass` 重绑到当前 CDO、保存 `BP_GameConfig` 并检查 dirty；重建流程若手工编译 `BP_GptSkillWarning`，随后重跑 `setup_123 --stages class_refs,verify`。
- 备份在 `Tools/out/editor123-warnclass-backup-20261221-132207/`。lead 用隐藏窗口重启后（PID 2840）只读确认 `GptWarningActorClass` 仍为 `Default__BP_GptSkillWarning_C`、`BP_GameConfig` dirty=False；`gpt_skill_gate` 25 字段 0 problems，`round2_gate` `ROUND2_STATIC PASS problems=0`，持久化通过。
