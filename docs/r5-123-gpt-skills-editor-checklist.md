# #123 GPT 技能：离线实现与编辑器接线清单

分支 `r5/123-final`，基线 `f82de87`（已含 #121）。本轮只做离线准备：没有连接 MCP、没有启动编辑器、没有跑 UBT、没有改 uasset。Editor/PIE 阶段尚未执行，以下编辑器清单均未完成，ticket 保持 `ready-for-agent`。

## 本轮离线改动

- `BigFishRunLibrary.cpp`：`ReadGptClass` 保留 `FClassProperty` 与 `FSoftClassProperty`，新增 `FObjectPropertyBase` 回退：先 `Cast<UClass>`，否则取对象的 `GetClass()`；后续 `IsChildOf`、可生成、`Health`/`MaxHealth` 检查不变。这样 3 个字段可用 UObject 对象引用并填 CDO 默认对象。
- `formal_defaults.py`：22 个数值字段写入 `FORMAL_CFG`，3 个对象引用默认对象写入 `FORMAL_CLASS_CFG`（值是 `...Default__..._C` 对象路径，不是类对象路径）。
- `balance_r5.json`：补入 7 个实现建议值并重算 `balance_r5_report.md`。模型原先只看 15 个技能字段；现在模型、`FORMAL_CFG`、`balance_r5.json` 的 22 个数值同名同值。
- `verify_gate.py`：`config_member_check` 的成员集合改为 `FORMAL_CFG` ∪ `FORMAL_CLASS_CFG`；`config_formal_check` 仍只比较数值。新增纯函数 `config_member_names()` 用于离线自检。
- `spawn_pacing_check.py`：`FORMAL_CFG` 由 151 增到 173，同步冻结的 `FORMAL_CFG_COUNT` 与非间隔字段指纹。
- `gpt_skill_check.py`：补 `ReadGptClass` 三种分支与顺序的源码契约检查。
- `setup_123_gpt_skills.py`：`save_assets`/`is_dirty` 改用包路径；禁止空列表保存；阶段改为 config、meshes、projectile、warning、class_refs、verify。config 与 class_refs 都先快照旧 CDO 值再比对无关字段。class_refs 用 `add_object_variable(object_class=/Script/CoreUObject.Object)` 建 3 个对象引用并写 CDO 默认对象；不用 Actor 类型，因为 Actor 类型对象引用会带 `CPF_DisableEditOnTemplate`，CDO 默认值写不进去（#121 实测）。
- `projectile` 阶段：`BP_EnemyProjectile` 加 `ProjectileMesh`，`SM_Bullet` + `M_Kenney_colorRed`，缩放 (2,2,2)、旋转 0、NoCollision、无投影。warning 阶段：`BP_GptSkillWarning` 建 `FanMesh`、`ChargeMesh`、`SummonMesh`，分别用 `SM_GptSkillFan`、`SM_GptSkillLane`、`SM_DustRing` 和 `M_DustRing`，相对位置 (0,0,2)、Movable、初始隐藏、NoCollision、无投影、无重叠事件。
- `gen_123_gpt_skill_meshes.py` 与 `设计/美术/技能源/`：生成并提交 `SM_GptSkillFan.obj`（24 三角，半径 100、总角 60°）与 `SM_GptSkillLane.obj`（2 三角，x 0..100、y ±100），均为 z=0、法线 +Z、轴心在原点。manifest 记了导入参数与缩放口径。
- `gpt_skill_gate.py`：新增 25 字段检查（22 数值和回调、3 个默认对象关键字与 UObject 类型），并附离线 `source_problems()`；等 lead 合并后接进 `round2_gate`。
- `gpt_skill_pie.py`：新增 `phase_gptskills(run, m)` 草稿与纯辅助函数；等 lead 合并后按 #122 的改动接入 `round2_check`。草稿覆盖 Fan 预警/弹参数/命中/躲避/收回、Charge 预警/位移/命中/躲避/接触隔离、Summon 数量/血量/上限、狂暴间隔、暂停冻结；缺字段负例与默认轴整局仍待现场补。
- `test_123_gpt_skills.py`：新增离线契约测试，并加入 `Tools/playcheck.py` 第 14 步。

## 需要写入 BP_GameConfig 的 25 个字段

全部通过 `GameConfigClass` 的 CDO 反射读取。缺字段或数值非法时以 `LogTemp Error` 前缀 `GPT_SKILL` 每个配置类只记一次，受影响技能不启动；扇形、冲锋、召唤各自独立判断。`GptEnrage*` 缺失或越界时只停用狂暴。

| 字段 | 类型 | 正式值 | 来源 |
| --- | --- | ---: | --- |
| GptFanVolley | int32 | 5 | balance_r5 |
| GptFanCooldown | double | 6.0 | balance_r5 |
| GptFanDamage | double | 2.0 | balance_r5 |
| GptFanWindup | double | 0.8 | balance_r5 |
| GptChargeCooldown | double | 9.0 | balance_r5 |
| GptChargeDamage | double | 3.0 | balance_r5 |
| GptChargeSpeed | double | 900.0 | balance_r5 |
| GptChargeWindup | double | 0.8 | balance_r5 |
| GptChargeDuration | double | 0.5 | balance_r5 |
| GptSummonCooldown | double | 12.0 | balance_r5 |
| GptSummonCount | int32 | 2 | balance_r5 |
| GptSummonTotal | int32 | 6 | balance_r5 |
| GptSummonHealth | double | 6.0 | balance_r5 |
| GptEnrageHealthRatio | double | 0.4 | balance_r5 |
| GptEnrageCooldownScale | double | 0.75 | balance_r5，合法范围 0.5 到 1.0 |
| GptFanSpreadDeg | double | 60.0 | 实现建议，不是模型结论 |
| GptFanProjectileSpeed | double | 550.0 | 实现建议 |
| GptFanProjectileRange | double | 1800.0 | 实现建议 |
| GptFanProjectileRadius | double | 30.0 | 实现建议 |
| GptSkillRecover | double | 0.4 | 实现建议，三类技能共用收招 |
| GptSummonWindup | double | 0.8 | 实现建议 |
| GptSummonRadius | double | 180.0 | 实现建议 |
| GptFanProjectileClass | UObject 对象引用 | `/Game/Game/Weapons/BP_EnemyProjectile.Default__BP_EnemyProjectile_C` | 必填 |
| GptSummonEnemyClass | UObject 对象引用 | `/Game/Game/Enemies/BP_Enemy_Normal.Default__BP_Enemy_Normal_C` | 必填 |
| GptWarningActorClass | UObject 对象引用 | `/Game/Game/Enemies/BP_GptSkillWarning.Default__BP_GptSkillWarning_C` | 必填 |

`GptMaxHealth` 与这 22 个数值字段不在本票拍板。当前 `Tools/formal_defaults.py` 是 `GptMaxHealth=2400`，`balance_r5.json` 是 4000；另有 `GrokMaxHealth` 240 对 40、`GrokChargeDamage` 25 对 2、`MidBossMaxHealth` 1200 对 140。这四个既有冲突没有被本轮改动，模型报告仍列为差异，交给 #112/#130 的同步流程处理。

## 待编辑器完成的步骤

1. 等 lead 给专用编辑器时段：确认编辑器属于本工作树、`IsPIERunning=False`、`BP_GameConfig` 不 dirty。先备份 `BP_GameConfig.uasset` 到仓库外或 `Tools/out/` 的本次备份目录。
2. 关闭编辑器，按仓库规则重新编译 C++（含 `ReadGptClass` 回退），再打开本工作树专用 MCP 的编辑器。旧 DLL 没有回退时，3 个对象引用会被当成 missing or empty，三个技能全部停用。
3. 依次执行 `--execute --mcp-url <本工作树专用端口>/mcp --stages config,meshes,projectile,warning,class_refs,verify`。脚本会按依赖顺序保存：config/projectile/warning 只保存各自包；meshes 用 `StaticMeshTools.import_file`；class_refs 最后写 CDO 默认对象。每个阶段后回读并确认 `is_dirty=False`。
4. 完成 `BP_GptSkillWarning` 的事件图。脚本当前只建组件与参数，并固定输出 PENDING（退出码 4）；事件图未完成前不要把脚本结果当作完成。
5. 事件图最小接线：EventGraph 里给 `OnGptWarningStarted` 加事件覆盖，读取实际引脚名；`Switch on Enum` 按 `InShape` 分 Fan、Charge、Summon；Fan 支路让 `FanMesh` 可见并设 `RelativeScale3D=(InRange/100, InRange/100, 1)`，Charge 支路让 `ChargeMesh` 可见并设 `(InRange/100, 1, 1)`，Summon 支路让 `SummonMesh` 可见并设 `(InRange/50, InRange/50, 1)`；可再给 `OnGptWarningEnded` 隐藏三组件。加后 `compile_blueprint`，读图确认引脚和常量 100、100、50，保存 `BP_GptSkillWarning` 并确认不 dirty。完成后删除脚本的 PENDING 常量分支。
6. 如果脚本新建或调整了资产，更新 `Tools/check_asset_hash.py` 的 `ASSETS`：`BP_EnemyProjectile`、`BP_GptSkillWarning`、`SM_GptSkillFan`、`SM_GptSkillLane`。关闭编辑器后执行 `python Tools/check_asset_hash.py record --force`、`backup`、`verify`，不要手改 uasset。
7. lead 合并 #122 后，把 `gpt_skill_pie.phase_gptskills(run, m)` 接进 `round2_check.py` 的 phases（建议显式跑 `--phases gptskills`，通过后再加默认），把 `gpt_skill_gate.config_check` 接进 `round2_gate.round2_static_check` 的检查集合（也可直接追加到其 tuple/循环）。这两个文件本轮未改，避免和 #122 冲突。
8. PIE 先跑压缩轴：Fan 预警/弹数/弹向/命中/躲避/收回；Charge 预警/前摇原地/锁定位移/单次伤/侧移躲避/接触隔离；Summon 预警/新增 2/血量 6/累计上限 6；狂暴冷却缩短、前摇与伤害不变、血量调回不解除；暂停时 Elapsed、预警与 Boss 位置冻结；收招后不追加伤。再补缺字段负例、击杀后预警清理、血条与击杀通知、默认轴整局和人工目视（预警三形状可辨、弹体颜色尺寸、召唤外观、收招无残留）。
9. 跑 `round2_gate` 的 25 字段检查与 `verify_gate`（现在会把这 22 个数值纳入 `config_formal_check`），再跑资产零漂移、`playcheck`、最终性能采样。PIE 通过且用户目视后再改 ticket 状态。

## 本轮验证记录

- `python -m py_compile`：改动的 Python 工具通过。
- `python Tools/gpt_skill_check.py`：`GPT_SKILL_CHECK fields=25 problems=0`。
- `python Tools/setup_123_gpt_skills.py --self-check`：`SETUP_123_SELF_CHECK fields=25 numeric=22 int=3 float=19 class=3 problems=0`。
- `python Tools/setup_123_gpt_skills.py` 与 `--emit-defaults`：dry-run 正常；`--execute` 未运行，未连接任何 MCP。
- `python Tools/gen_123_gpt_skill_meshes.py --self-check`：`GPT_SKILL_MESH_CHECK problems=0`。
- `python Tools/test_123_gpt_skills.py`：32 PASS / 0 FAIL。
- `python Tools/test_balance_model.py`：96 PASS / 0 FAIL；`balance_r5_report.md` 可逐字重算，差异表只剩上述 4 个既有冲突。
- `python Tools/test_base_growth_cards.py`：97 PASS / 0 FAIL。
- `python Tools/test_editor_121_script.py`：67 PASS / 0 FAIL；`test_eight_towers.py`：100 PASS / 0 FAIL；`test_tower_loop.py`：209 PASS / 0 FAIL；`test_rt_perf.py`：5 PASS / 0 FAIL。
- `spawn_pacing_check.check_formal()`：ok，`problems=[]`。
- `python Tools/playcheck.py`：PASS（含新增第 14 步 `test_123_gpt_skills`）。
- 未启动 UnrealEditor、PIE 或浏览器；未运行 UBT；未写任何 uasset；未运行 `round2_check --phases gptskills`（草稿尚未接入且资产未写）。

## 已知口径差异

- `GptSummonEnemyClass` 走 `BP_Enemy_Normal` 时，召唤物沿用普通敌人死亡奖励（EnemyKind=0，会给经验金币）；模型写的“Boss 与召唤物不给经验”与此不一致。本票先用 Normal 验证机制，专用召唤子类与奖励门控另开，不在本轮偷偷改全局奖励。
- 3 个字段用 UObject 对象引用并填 CDO 默认对象，是配合本轮 C++ 回退的路线；手工建 Class Reference 仍被 `ReadGptClass` 兼容，但脚本不采用那条路线。
