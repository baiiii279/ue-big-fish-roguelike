# #123 GPT 技能：离线实现与编辑器接线清单

分支 `r5/123-gpt-skills`，原基线 `caf2300`，已合入 `feat/round5-gameplay` 的 `7ad4329`（含 #118、#119、#127 等），保留上游全部已合并改动。本阶段只做离线源码、静态检查与 UBT 编译，没有启动编辑器、PIE 或浏览器，没有向编辑器写入。技能尚未在真实对局运行过，下面的编辑器清单全部未勾。

## 已完成的离线源码

- `Source/BigFishRoguelike/Private/BigFishRunLibrary.cpp`
  - `TickEnemy` 在战斗门控和玩家有效性检查之后，推进只对 `bFinalBoss=true` 有效的技能状态机。`bFinalBoss` 属性按敌人类缓存反射，不增加普通敌人的逐帧查找。
  - 状态按 Boss actor 弱引用存于静态表，失效 actor 在 `TickEnemy` 开头清理并销毁残留预警。
  - 状态含 Idle、扇形前摇/收招、冲锋前摇/冲锋/收招、召唤前摇/收招。同一时刻只有一个技能；Idle 时按扇形、冲锋、召唤的固定顺序取冷却已好且配置有效的技能。
  - 冷却、前摇、冲锋、收招都只在通过门控的 `TickEnemy` 调用里按 `DeltaSeconds` 推进，不使用世界时间、定时器或初始生命周期。
  - 扇形起手锁定朝玩家的水平方向，前摇只出预警；前摇结束按 `GptFanVolley`、`GptFanSpreadDeg` 均匀发射配置类敌弹，出射点为 Boss 位置沿锁定方向偏移 `ContactRadius`。
  - 冲锋起手锁定方向，前摇原地；冲锋阶段沿锁定方向位移 `GptChargeSpeed * GptChargeDuration`，跳过普通追人、转向、分离推挤、近身夹紧和通用接触。进入 `ContactRadius` 首次调用现有 `ApplyPlayerDamage` 且本次最多一次，撞边界提前收招。
  - 召唤前摇结束在 Boss 周围 `GptSummonRadius` 环上按槽位放置，跳过玩家近身、Boss 近身与已有 `Enemy` 标签近身的候选，只累计真正生成的实例。每只生成后把 `MaxHealth` 与 `Health` 写成 `GptSummonHealth`；累计不超过 `GptSummonTotal`，达到后不再召唤。
  - 狂暴在 `Health <= MaxHealth * GptEnrageHealthRatio` 首次成立时锁存，冷却推进速率变为 `1 / GptEnrageCooldownScale` 一次，前摇、冲锋持续、收招与伤害不缩放。倍率配置只接受 0.5 到 1.0。
  - 扇形和召唤的前摇/收招期间仍走通用接触伤害；冲锋的前摇/冲锋/收招期间不走通用接触。
  - 未读取或修改 Boss 的 `TakeHit`、`NotifyGPTHealth`、`NotifyGPTDefeated`、倒计时或血条链路。
- `Public/BigFishEnemyProjectile.h`、`Private/BigFishEnemyProjectile.cpp`
  - 原生敌弹 Actor。未发射时不做事；门控阻挡时 Tick 直接返回，位移、命中、射程都不推进。
  - 每帧沿 `Direction * Speed * DeltaSeconds` 走线段，首次与玩家平面距离进入 `HitRadius` 时调用共享桥 `ApplyPlayerDamageFromWorld` 后销毁。达到 `MaxRange` 或飞出 `AArenaWallSkin::HalfExtent - 40` 销毁。视觉由蓝图子类补。
- `Public/BigFishGptSkillWarning.h`、`Private/BigFishGptSkillWarning.cpp`
  - 原生预警 Actor，`bCanEverTick=false`。状态机起手生成并传入形状、原点、方向、范围、扇角、总时长；前摇期间由状态机每帧写 `Elapsed`，结束、Boss 死亡或销毁时触发 `OnGptWarningEnded` 并销毁。
  - 只提供数据与 `OnGptWarningStarted/Updated/Ended` 三个蓝图实现事件；预警外观留给蓝图资产。
- `Public/BigFishRunLibrary.h`：新增静态桥 `ApplyPlayerDamageFromWorld`，供敌弹走现有 `BP_GameMode.ApplyPlayerDamage`。
- `Tools/gpt_skill_check.py`：纯离线源码契约检查，覆盖 25 个配置字段的反射读取、门控顺序、弱引用表、狂暴锁存、冲锋单次命中、召唤上限、敌弹门控与共享伤害桥、预警事件接口。
- `Tools/setup_123_gpt_skills.py`：编辑器阶段 MCP 自动化草案，默认 dry-run；阶段见下节。
- `模块记录.md`、`Tools/README.md` 同步新模块与检查入口。

## 待写入 BP_GameConfig 的字段

全部通过 `GameConfigClass` 的 CDO 反射读取。缺字段或数值非法时以 `LogTemp Error` 前缀 `GPT_SKILL` 每个配置类只记一次，受影响技能不启动；扇形、冲锋、召唤各自独立判断，不存在的字段没有 C++ 兜底值。`GptEnrage*` 缺失或越界时只停用狂暴。

| 字段 | 类型 | 建议初值 | 来源 |
| --- | --- | ---: | --- |
| GptFanVolley | int32 | 5 | 模型 |
| GptFanCooldown | double | 6.0 | 模型 |
| GptFanDamage | double | 2.0 | 模型 |
| GptFanWindup | double | 0.8 | 模型 |
| GptChargeCooldown | double | 9.0 | 模型 |
| GptChargeDamage | double | 3.0 | 模型 |
| GptChargeSpeed | double | 900.0 | 模型 |
| GptChargeWindup | double | 0.8 | 模型 |
| GptChargeDuration | double | 0.5 | 模型 |
| GptSummonCooldown | double | 12.0 | 模型 |
| GptSummonCount | int32 | 2 | 模型 |
| GptSummonTotal | int32 | 6 | 模型 |
| GptSummonHealth | double | 6.0 | 模型 |
| GptEnrageHealthRatio | double | 0.4 | 模型 |
| GptEnrageCooldownScale | double | 0.75 | 模型，合法范围 0.5 到 1.0 |
| GptFanSpreadDeg | double | 60.0 | 实现建议，不是模型结论 |
| GptFanProjectileSpeed | double | 550.0 | 实现建议 |
| GptFanProjectileRange | double | 1800.0 | 实现建议 |
| GptFanProjectileRadius | double | 30.0 | 实现建议 |
| GptSkillRecover | double | 0.4 | 实现建议，三类技能共用收招 |
| GptSummonWindup | double | 0.8 | 实现建议 |
| GptSummonRadius | double | 180.0 | 实现建议 |
| GptFanProjectileClass | class | 见下 | 必须配置 |
| GptSummonEnemyClass | class | 见下 | 必须配置 |
| GptWarningActorClass | class | 见下 | 必须配置 |

`GptMaxHealth` 与上表前 15 个模型字段不在本票拍板。当前 `Tools/formal_defaults.py` 与 `BP_GameConfig` 仍有 `GptMaxHealth=2400` 且没有技能字段，与 `balance_r5.json` 的 4000 不一致。写入时按 #112/#130 的正式数值同步流程一起改 `BP_GameConfig`、`formal_defaults.py`、balance 数据与门禁，不要手改 uasset 二进制，也不要只把本表抄进配置后宣称平衡通过。

## 需要编辑器完成的资产与接线

1. `BP_GameConfig` 加齐上表字段，类型按表；`GptFanVolley`、`GptSummonCount`、`GptSummonTotal` 用 int32，其余数值字段用 double。同步 `Tools/formal_defaults.py` 与 `balance_r5.json`。
2. 新建 `BP_EnemyProjectile`，父类 `ABigFishEnemyProjectile`，加可见静态网格与材质，碰撞关闭、不计敌人标签。外观可参考现有 `BP_Projectile` 的子弹造型，但不要改它的武器逻辑。也可以把 `GptFanProjectileClass` 直接指向原生类，但那样弹体不可见，不满足可读要求。
3. 新建 `BP_GptSkillWarning`，父类 `ABigFishGptSkillWarning`，无 Tick、无碰撞、不挂 enemy 标签，不加伤害。在 `OnGptWarningStarted`、`OnGptWarningUpdated`、`OnGptWarningEnded` 里按 `Shape` 画提示：
   - Fan：从 `Origin` 沿 `Direction` 的扇形，半径 `Range`，总扇角 `SpreadDegrees`，进度用 `Elapsed / Duration`。
   - Charge：从 `Origin` 沿 `Direction`、长度 `Range` 的窄条，宽度自定但必须从俯视角能看出朝向。
   - Summon：以 `Origin` 为圆心、`Range` 为半径的整环；此时 `Direction` 为零向量、`SpreadDegrees` 为 0。
   - 可先用 `SM_DustRing` 与 `M_DustRing` 或引擎基础形状拼，最终需要用户目视确认三种形状可辨、不会遮住准星与弹幕。
4. 在 `BP_GameConfig` 中把 `GptWarningActorClass` 指向 `BP_GptSkillWarning`，`GptFanProjectileClass` 指向 `BP_EnemyProjectile`，`GptSummonEnemyClass` 指向现有 `BP_Enemy_Normal` 或新建的召唤专用子类。
5. 召唤类必须暴露数值类型的 `Health` 与 `MaxHealth`，否则召唤会停用并告警。`GptSummonEnemyClass` 若指向 `BP_Enemy_Normal`，召唤物沿用普通怪的死亡奖励与 `EnemyKind`；若模型假设召唤物不给经验金币，应做专用召唤子类并同步奖励逻辑，这需要另开改动。
6. 不要改 `BP_Enemy_GPT` 的 EventGraph 接管技能：它现有的 `TickEnemy` 调用已经足够。不要额外创建第二个每帧入口或给预警/敌弹加蓝图 Tick。不要改 `BP_EnemyBase.TakeHit`、三处 `NotifyGPT*` 或 `TickRunTimeline`。
7. 重新编译并跑门禁后，`BP_GameConfig` 以外的临时覆盖都要还原。

## MCP 自动化草案

`Tools/setup_123_gpt_skills.py` 默认 dry-run，不导入 MCP 客户端也不连接，只打印字段表、阶段和宿主同步步骤。显式传 `--execute` 且指定 `--mcp-url`（或 `UE_MCP_URL`）才连接。`--execute` 默认拒绝 8000 端口，除非显式加 `--allow-default-port`；连接前会向本工作树 `Saved/` 写项目标记并经 MCP `AssetTools.read_file` 读回，读不到就拒绝，避免连到别的编辑器。PIE 运行中也会拒绝。

```
python Tools/setup_123_gpt_skills.py
python Tools/setup_123_gpt_skills.py --self-check
python Tools/setup_123_gpt_skills.py --emit-defaults
python Tools/setup_123_gpt_skills.py --execute --mcp-url http://127.0.0.1:<本工作树专用端口>/mcp --stages config,projectile,warning
python Tools/setup_123_gpt_skills.py --execute --mcp-url http://127.0.0.1:<本工作树专用端口>/mcp --stages class_refs
```

| 阶段 | 草案行为 | 状态 |
| --- | --- | --- |
| config | `BlueprintTools.list_variables/add_variable` 加 22 个数值字段（19 float、3 int），`ObjectTools.set_properties` 写 CDO 初值，回读，`compile_blueprint`，只保存 `BP_GameConfig`，核对 `is_dirty=False` | 工具调用形态来自 UE 5.8 EditorToolset Python 源与 #119 已跑脚本，可现场执行 |
| projectile | 创建或核对 `BP_EnemyProjectile`，父类 `ABigFishEnemyProjectile`；加 `StaticMeshComponent` `ProjectileMesh`，设 `SM_Bullet` 与 `M_Bullet`，相对缩放和旋转从 `BP_OpeningProjectile` 的 `Body_GEN_VARIABLE` 读取后复制；尝试关投影与碰撞；编译保存 | 可现场执行；敌方弹颜色与尺寸需用户目视，建议换可区分的敌方材质 |
| warning | 创建或核对 `BP_GptSkillWarning`，父类 `ABigFishGptSkillWarning`；编译保存 | 只建骨架。三种形状外观与 `OnGptWarningStarted/Updated/Ended` 事件图未自动化，标为 PENDING-SCHEMA，需现场确认事件覆盖写法、材质参数与扇形网格 |
| class_refs | 给 `BP_GameConfig` 的 3 个类引用字段写 CDO 值并回读 | PENDING-SCHEMA：UE 5.8 `BlueprintTools` 只有基础/结构体 `add_variable` 和对象引用 `add_object_variable`，没有 Class Reference 变量类型。先在编辑器手工把 `GptFanProjectileClass` 设为 Class Reference（基类 `BigFishEnemyProjectile`）、`GptSummonEnemyClass`（基类 `Actor`）、`GptWarningActorClass`（基类 `BigFishGptSkillWarning`），再重跑本阶段 |
| verify | 只读回读数值字段、类字段、两个新蓝图是否存在及父类、脏标记 | 现场验证用 |

任何 `--execute` 结果出现 PENDING 时退出码 4，出现 FAIL 时退出码 1，便于区分“完成自动部分但有现场确认项”和真失败。

宿主同步不在 MCP 脚本里自动改源文件，由 `--emit-defaults` 和运行末尾打印的步骤承接：

1. `Tools/formal_defaults.py`：把 22 个数值字段加入 `FORMAL_CFG`；3 个类引用字段放独立 `FORMAL_CLASS_CFG`，并让 `Tools/verify_gate.py` 的 `config_member_check` 成员集合接受这 3 个名字，避免它们进入数值 `check_map`。
2. `python Tools/balance_model.py report`，再跑 `python Tools/test_balance_model.py`。
3. `Tools/check_asset_hash.py` 的 `ASSETS` 增加 `Content/Game/Weapons/BP_EnemyProjectile.uasset` 与 `Content/Game/Enemies/BP_GptSkillWarning.uasset`；关闭编辑器后依次跑 `record --force`、`backup`、`verify`。
4. 重跑 `python Tools/gpt_skill_check.py`、`python Tools/playcheck.py`，按下一节做 PIE 与人工验证。

本轮未运行 `--execute`，未启动或连接 UE，未改 uasset。草案只用 `py_compile`、`--self-check`、dry-run 与端口守卫路径做了静态自检。

## 编辑器阶段验证清单（全部未做）

- 压缩时间轴，扇形：起手出现 Shape=Fan 的预警；前摇内玩家血量不因该技能变化且没有弹生成；前摇结束同帧出现 `GptFanVolley` 枚弹，方向覆盖 `GptFanSpreadDeg` 扇面且与预警方向一致；侧移出扇面可躲开；命中按 `GptFanDamage` 只结算一次；超程或出界弹销毁；收招期间不再出弹。
- 压缩时间轴，冲锋：起手预警 Shape=Charge、长度 `GptChargeSpeed * GptChargeDuration`、方向与后续位移一致；前摇 Boss 不位移；冲锋沿锁定直线位移且不被分离推挤、近身夹紧拉回，撞墙提前收招；侧移可躲开；一次冲锋最多扣一次 `GptChargeDamage`；冲锋前摇/冲锋/收招期间没有通用接触伤害。
- 压缩时间轴，召唤：起手预警 Shape=Summon；前摇结束生成最多 `min(Count, Total - 已召唤)` 只；多轮后成功累计不超过 `Total`；每只生成后的 `MaxHealth` 与 `Health` 等于 `GptSummonHealth`；Boss 死亡或达到总量后不再生成；击杀召唤物不触发 Boss 血条或通关。
- 狂暴：把 Boss 血量降到阈值以下，确认只触发一次，技能冷却周期按 `1 / GptEnrageCooldownScale` 缩短，前摇、冲锋位移时长、收招、单次伤害不变；`GptEnrageCooldownScale` 越界时不加速。低血量不会突破由该倍率决定的下限。
- 门控：暂停、升级三选一、结算、未开局期间冷却、前摇、冲锋位移、收招、敌弹位置与命中都不推进；预警外观冻结；恢复后从原值继续。Boss 死亡后状态清理且预警销毁。
- 缺字段：临时移除一个扇形字段、一个冲锋字段、一个召唤字段分别验证报 `GPT_SKILL` Error、只有对应技能停用、无崩溃；缺 `GptWarningActorClass` 或类不是预警子类时三技能全部停用；缺召唤类或它没有 `Health/MaxHealth` 时召唤停用。
- 原有链路：Boss 血条随 `TakeHit` 正常变化，击杀仍走 `NotifyGPTDefeated -> EndRun(true)`；倒计时归零仍失败；12:00 出场与 180 秒倒计时沿用 #117 读数，不因技能状态改变。
- 默认配置整局：不压缩时间轴，确认 12:00 出 GPT、3 分钟 Boss 战、倒计时内击杀通关；技能释放间隔与默认数值同步。压缩轴与默认轴都需要 PIE 读数，不能用本次静态检查代替。
- 人工目视：三种预警形状与方向可读、预警与弹幕不遮住准星、弹体可见不发白、召唤物有正常外观、收招后无残留。录屏或截图留给用户确认。
- 性能：新增不同截图的弹幕、预警和召唤后，重跑 200 怪与常规密度帧率门槛；本票离线阶段没有性能数字。

## 本次离线验证记录

合入 `7ad4329` 后重跑：

- `python Tools/gpt_skill_check.py`：`GPT_SKILL_CHECK fields=25 problems=0`
- `python -m py_compile Tools/gpt_skill_check.py`：通过
- `python Tools/playcheck.py`：PASS（check_cleanup 23 项、test_session_log 14 项、test_base_growth_cards 97 项）
- `python Tools/test_balance_model.py`：96 PASS / 0 FAIL
- `git diff --check`：通过
- `Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`：`Result: Succeeded`
- `Content/` 相对 `7ad4329` 无差异；Merge 带入的 #118/#119/#127 改动均保留。`模块记录.md` 冲突按上游条目加 #123 GPT 行解决。
- 未启动 UnrealEditor、PIE 或浏览器；未运行依赖编辑器的门禁阶段；未写任何 uasset。

MCP 草案追加自检：

- `python -m py_compile Tools/setup_123_gpt_skills.py`：通过
- `python Tools/setup_123_gpt_skills.py --self-check`：`SETUP_123_SELF_CHECK fields=25 numeric=22 int=3 float=19 class=3 problems=0`
- `python Tools/setup_123_gpt_skills.py`：dry-run 正常退出 0；`--emit-defaults` 正常退出 0
- `python Tools/setup_123_gpt_skills.py --execute`（未给专用地址）：在探测前被 8000 端口守卫拒绝，退出 2；`--execute --dry-run` 参数冲突退出 2
- 没有运行 `--execute --mcp-url ...`，没有连接 UE。
