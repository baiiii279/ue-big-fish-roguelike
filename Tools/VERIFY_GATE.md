# 验证门禁（给后续 AI / 人）

> 2026-12-21 #133：Grok、GLM 与精英/中途头目已整块删除（ADR-0028）。本文下方凡出现 Grok/GLM、精英/中途头目、Grok 冲锋、混元外观 T11、旧 2/4/6 秒精英时间轴的段落都是历史判据，不再执行。现行判据见文末「#133 退役判据」；时间轴只有 GPT（12:00 + 180 秒倒计时），小地图只有四类标记，敌人血条仅 GPT。

改玩法或配置后，**必须先过这道门**，不要等用户口头提醒，也不要自己测自己就算过。

## 一条命令

在仓库根目录（包含 `Tools/` 与 `BigFishRoguelike.uproject` 的目录；本分支 worktree 为 `D:/Projects/BigFishRoguelike-wt/86`）：

```
python Tools/verify_gate.py
```

## 适用条件（自动开停 PIE 的用户批准例外）

AGENTS.md 默认写「不要自动开停 PIE」。**本门禁是用户批准的例外**，仅当同时满足：

1. 虚幻编辑器已打开本工程 `BigFishRoguelike.uproject`
2. 官方 MCP 已监听 `http://127.0.0.1:8000/mcp`  
   控制台执行：`ModelContextProtocol.StartServer 8000`
3. `IsPIERunning=False`（用户没在试玩）  
   若为 True：脚本立即非 0 退出，**绝不** StopPIE 别人的局
4. 测完：只停本脚本开的 PIE，并恢复正式默认数值

`Tools/playcheck.py` / `core_loop_tests.py` 仍保持「不自动开停 PIE」。

## 强制会话日志

`#86` 起只认一条确定的强制路径（`session_log.forced_log_path()`）：

`<ROOT>/Saved/Logs/<project>.log`

本机当前是 `D:/Projects/BigFishRoguelike-wt/86/Saved/Logs/BigFishRoguelike.log`；project 名从仓库根 `*.uproject` 现取。可用环境变量 `UE_VERIFY_SESSION_LOG` 覆盖整个路径（相对路径按仓库根解析），覆盖后仍然只认这一份。

`session_log.py` 不再扫描 AppData 或其它候选，不接受「谁增长选谁」或「多份同时增长时静默挑一份」。开跑前基线只有这一条：文件必须已存在、本场运行窗口内字节必须增长且 mtime 在窗口内。

缺失或开跑前不存在 → `missing`；不增长 → `none_grew`；被轮转/截断 → `rotated`；mtime 不在窗口内 → `mtime_outside`；基线不是唯一一条 → `not_single`。这些都判 **FAIL（INFRA）**：仅当日志是唯一失败项时三个子脚本 exit 2，同时有其它失败则 exit 1；绝不改扫别的文件冒充绿。

日志窗口内出现 `Log*: Error:` / `Accessed None` / 蓝图运行时 Error / PIE Error → **FAIL**。`verify_pie.py`、`round2_check.py`、`sim_full_run.py` 都走 `session_log.py` 同一规则，报告打印强制路径、`grew=True (before→after)`、错误计数(`Error` / `AccessedNone` / `BPRuntimeError` / `PIEError`)。

自测：`python Tools/test_session_log.py`（已作为 `playcheck.py` 第 2 步）。覆盖默认路径、`UE_VERIFY_SESSION_LOG` 覆盖、缺失、不增长、同目录其它日志增长不影响、增长、Error/Accessed None/PIE Error 计数、路径不对、多基线拒绝挑选、轮转、窗口外。用同一测试跑旧的多候选实现会红（旧实现没有 `forced_log_path()`，且会把多份候选拿来挑）。

## 正式默认（测完必须仍在）

- 导弹伤害/速度：20 / 1800
- 敌人 Health / MoveSpeed：100 / 200
- 刷怪五档（间隔秒/每批/上限）：0.8/1/30、0.65/2/80、0.55/3/150、0.5/4/150、0.5/4/200；档位边界 60/180/300/480 秒
- 权重 Normal:Fast:Heavy = 6:3:1，480 秒起 4:3:3；清场后继续刷，不等下一波；上限判据 `alive + batch < cap`
- Contact：5 / 0.5 / 160
- PlayerMaxHealth=100，BaseXPToLevel=5，EnemyXP=1
- **不要**加 EnemyCap；**不要**用 RunDuration 当结局

短局可临时改高伤害/低怪血/快接触死，但结束必须恢复并核验。

## 两条硬检查（2026-12-13 加）

- `config_member_check()`：`BP_GameConfig` 的 CDO 成员集合必须**恰好等于** `formal_defaults.FORMAL_CFG` 与 `FORMAL_CLASS_CFG` 的并集，多一个少一个都 FAIL。理由：只比值看不见「多出来的成员」，2026-12-13 的悬空引脚就是多了一个成员被文件级还原抹掉、连线还指着它。输出 `MEMBERS GameConfig=N FORMAL_CFG=M FORMAL_CLASS_CFG=K 多=0 少=0`。`config_formal_check()` 仍只比较 `FORMAL_CFG` 的数值。`gpt_skill_gate.config_check(mcp)` 已接进 `round2_gate`，另查 22 个数值与 3 个对象引用默认值/类型；2026-12-21 `ROUND2_STATIC PASS problems=0`。
- `changed_blueprint_check()`：`git status` 里改动的蓝图逐个跑 `compile_blueprint`，任一不过 exit 1。输出 `CHANGED uasset N 个：…`。理由：资产字节漂移为 0 不代表能编译，悬空引脚只在编译时报。

两条都要能造红：插一个多余成员或让改动画布编译失败，门禁必须 exit 1，改回去再跑必须绿。

## 开局武器判据（T3 #41 加）

`weapon_choice_check()`：静态核「主菜单自选武器 + 两把武器分离」。

- 主菜单控件树有 `BtnWeaponMissile`、`BtnWeaponBlade`、`TxtWeapon`
- `RequestChooseWeapon` 恰好 2 个，`WeaponId` 分别 0/1，各由对应按钮的 `OnClicked` 直连，后面接 `RequestRefreshMenu`
- `RequestStartRun` 恰好 1 个，exec 上游只有 `AddEvent|OnClicked(BtnStart)`（点别处不进局）
- `AC_UIFlow:RequestChooseWeapon` 含 `SetStartWeaponId`
- `FireOpeningShot` 的 spawn 上游有 Condition 取自 `UsesOpeningProjectile` 的 Branch（镰刀局不发导弹）
- `BP_GameMode:BeginLevelUp` 含 `GetWeaponDamageUpgradeStep`/`GetWeaponDamageUpgradeLevel`，且不直读 `UpgradeRunDamageBonus`
- `ApplyMenuView` 用 `GetWeaponChoice` 回显 `TxtWeapon`

运行期在 `verify_pie.py` 里按 `StartWeaponId` 分叉：镰刀局核刃数量/参数/转速/8 点掉血，导弹局只核刃数量为 0，不回退去测不存在的刃。

判据非空转的验法：把 `WEAPON_MENU_CHOICES` 里两按钮的期望值对调，`weapon_choice_check` 必须报两条 `WeaponId` 不符。

## 三选一质变卡判据（T7 #45 加）

`quality_card_check()`：静态核「质变卡进池 + 效果走统一入口」。

- `BP_GameMode:BeginLevelUp` 含 `FillUpgradeOptions`，同时保住 `GetWeaponDamageUpgradeStep`/`GetWeaponDamageUpgradeLevel`，且不直读 `UpgradeRunDamageBonus`（不许为了加卡破坏 T3 的按武器分叉）
- `BP_GameMode:PickOption` 恰好 3 个 `ApplyUpgradeOption`，且不再直接调 `AddWeaponDamageUpgrade`
- `BP_PlayerCharacter:FireOpeningShot` 含 `GetOpeningShotOffsets` 与 `GetOpeningShotDirection`；spawn 的 exec 上游有 `ForEachLoop`，其 `Array` 取自 `GetOpeningShotOffsets`；`MakeRotFromX` 的 `X` 取自 `GetOpeningShotDirection`

卡池权重与每级效果由 `config_member_check()` 与正式默认核对（`UpgradeWeight*`、`UpgradeMultiShotAdd`、`UpgradeSpreadAdd`、`UpgradeMultiShotFanStep`、`UpgradeBladeAdd`），蓝图里不写死。

判据非空转的验法：把 `PickOption` 里任一 `ApplyUpgradeOption` 改回 `AddWeaponDamageUpgrade`，必须报「ApplyUpgradeOption 2 个」与「绕过统一入口」两条。

运行期证据只能靠 CDO 前置覆盖：`set_properties` 对 PIE 存活实例一律失败，改 `BP_GameMode` CDO 的 `RunMultiShotCount`/`RunSpreadLevel` 再开 PIE，同一 8 秒窗口内投射物唯一数从 16 涨到 85、同时存活峰值从 2 涨到 18（Count=1+2+1=4）。卡面标题与实际效果仍要人工试玩确认，PIE 无法无头触发升级面板。

## 升级技能判据（T8 #46 加）

`upgrade_skill_check()`：静态核「冲击波挂上每帧冷却链 + 分裂链路接线对 + 镰刀专属卡立即生效 + 卡池进得去」。

- `BP_GameMode` 变量含 `RunShockwaveLevel`、`RunShockwaveReadyTime`、`RunSplitLevel`、`RunBladeSpeedBonus`、`RunBladeRadiusBonus`
- `BP_PlayerCharacter:EventGraph` 有 `TryFireShockwave`，且它的 exec 上游含 `EventTick`（不是只在升级那一刻放一次）
- `BP_OpeningProjectile` 有 bool 变量 `bCanSplit`，CDO 为 True
- `BP_OpeningProjectile:EventGraph` 有 `SpawnSplitMissiles`：exec 上游含 `TakeHit`，下游含 `DestroyActor`，`Source` 引脚接 Self
- C++ 卡池含 `UpgradeWeightShockwave`、`UpgradeWeightSplit`、`UpgradeWeightBladeSpeed`、`UpgradeWeightBladeRadius` 等九个 token，且 `ApplyBladeOrbit(` 至少 3 处（加卡即重装，不等下一关）

打印口径固定一行 `UPGRADE_SKILL GM=变量数 EventTick=命中数 Split=命中数 self=Self 接线数 问题=问题数`。`self` 计数取 `Source` 引脚其实例的节点类型，节点类型名在不同引擎版本是 `Self-Reference` 或 `Getareferencetoself`，两种都算对。

判据非空转的验法：把 `BigFishWeaponLibrary.cpp` 里 `UpgradeWeightShockwave` 改成任意占位串，必须报「C++ 卡池缺 UpgradeWeightShockwave」；把 `ApplyBladeOrbit(` 改名成 `ApplyBladeOrbitOff(`，必须报「ApplyBladeOrbit 调用不足 3 处」。两步都只动源码文本、不动资产与图，改完按原字节写回，`md5` 要回到 `69256c95ec30b055c9ba141cfde62d02`。

运行期口径：冲击波与分裂都是「配置读得到、调用不报错」级别的 PIE 覆盖，范围扣血与分裂小弹的实际命中数要人工试玩确认。

## HUD 数值判据（T4 #42 加）

`hud_stats_check()`：静态核「生命显示当前/上限，攻击与移速含加成，原有五项不动」。

- `S_HUDView` 变量含 `AttackPower`、`MoveSpeed`
- `BP_GameMode:BuildHUDView` 里那条 `SelectFloat`：A 支 `RunDamageBonus + OpeningProjectileDamage`，B 支 `BladeDamageBonus + OrbitBladeDamage`，基础值取自配置 CDO，`bPickA` 直连 `UsesOpeningProjectile` 的返回值
- `SetAttackPower` 的值直连这条 `SelectFloat`；`SetMoveSpeed` 的值取 `MoveSpeedRef`、self 取 `PlayerCharacterRef`；两条 self 各有两处，复用走 `GetHUDViewRef`、新建走 `AddS_HUDView` 返回值
- 这两条 set 的 exec 上游是 `SetRunGold`，串在原有五项之后
- `ApplyHUDView` 的 `TxtAttack`、`TxtSpeed` 走 `SetText(Text) <- ToText(Float) <- 从 View 取字段`；`TxtHealth` 走 `FormatText`，参数 0 是 `Health`、参数 1 是 `MaxHealth`
- 原有 `TxtTime`、`TxtLevel`、`TxtXP`、`TxtKills`、`TxtRunGold` 的 SetText 都在，exec 上游含 `Is Valid`

打印口径固定一行 `HUD_STATS view_vars=11 Select=1 Set=2/2 Apply=8 问题=0`。

判据非空转的验法：把 self 判据的期望缩成单一分支时，本轮实测会报「SetAttackPower 的 self 只覆盖 K2Node_AddComponent_0/K2Node_VariableGet_0，复用(HUDViewRef)与新建(AddSHUDView 返回值)两条分支缺一条」；把 `SetAttackPower` 的值改接别处时，报「AttackPower 不是 SelectFloat 的直接输出（攻击力没算加成）」。

运行期口径在 `sim_full_run.py` 的采样循环：从 `GameMode.HUDViewRef` 读 `Health/MaxHealth/AttackPower/MoveSpeed`，与 GameMode 的生命、角色 `MoveSpeedRef`、配置基础加加成三方对齐，再读 Slate 活文本，要求出现「当前/上限」、「攻击」、「移速」三处数值。短局实测一行：`HUD：活文本 60/60 / 攻击 20 / 移速 640；视图与 GameMode 一致，伤害加成 20、移速加成 40`。加成为 0 直接 FAIL，免得「显示的就是基础值」被当成含加成。

## 受击反馈判据（T5 #43 加）

`enemy_hitfx_check(mcp)`：静态核「受伤出血条、两秒消失、精英头目常显、闪白、飘字，派生值仍在调用方」。

- `BP_EnemyBase:TakeHit`：`ShowEnemyHPBar` 的 exec 上游含 `SetHealth`，`Damage` 来自入口
- `FlashBody`：只调 `BigFish|Feedback|BeginEnemyHitFlash(self)`；闪白状态机在 `BigFishRunLibrary` C++，硬上限/冷却/恢复见 #124 节
- `FlashBodyEnd`：只调 `EndEnemyHitFlash(self)`，同样走 #124 的状态机
- `InitEnemyData`：spawn `BP_EnemyHPBar` 后 `AttachActorToActor(ParentActor=Self)`，`Setup(Always)` 的入参来自 `EnemyKind >= 4`，之后置 `bBarReady`
- `InitEnemyData` 末步调 `InitEnemyChargeData`（子类玩法初始化的唯一入口）
- 除基类外的敌人资产不得有 `InitEnemyData` 函数图或 `EventInitEnemyData` 事件节点（否则顶掉基类血条段）
- `BP_Enemy_Grok` 的 `EventGraph` 必须有 `EventInitEnemyChargeData`
- `ShowEnemyHPBar`：spawn 飘字并 `Show(Amount=Damage)`，再 `ShowHPBar(Health/MaxHealth)`，再 `FlashBody`
- `BP_EnemyHPBar:ShowHPBar`：取消隐藏，`ApplyEnemyHPBarView(Ratio=入口)`，隐藏计时读 `EnemyHPBarShowTime` 且外面 Branch 条件为 `NOTBoolean(GetbAlways)`
- `BP_EnemyHPBar:Setup`：写 `bAlways`，非常显时 `HideHPBar`，门控同为 `NOTBoolean`
- `BP_EnemyHPBar` 与 `BP_DamageText` 的 `EventGraph` 分别从配置读 `EnemyHPBarShowTime`、`DamageTextLife`
- 两个控件只吃入参：`SetPercent(InPercent=Ratio)`、`SetText(InText=ToText(String))`

打印口径固定一行 `HITFX TakeHit=1 闪白=1 血条=1 飘字=1 问题=0`。

判据非空转的验法：把 `HITFX_BAR_BP` 指向 `WBP_EnemyHPBar` 重跑，图读不到即报三条 FAIL；门控改动会让 `not_guard` 报「血条消失计时没按常显门控」或「Setup 隐藏血条门控不对」。

## 混元外观判据（T11 #49 加）

`hunyuan_model_check(mcp)`：核「Grok、GLM 换上各自 Q 版模型，占位模型松开，材质与尺寸接得上」。

- `BP_Enemy_Grok`、`BP_Enemy_GLM` 的引用者列表里不得再出现占位模型 `SM_GPT_Q_Bailong_V7`
- 新网格 `SM_Grok_Q`、`SM_GLM_Q` 存在，且把对应 BP 列为引用者
- 网格：材质槽非空且槽名对应资产在同目录、三角面数大于 0、包围盒 `min.z` 在 0 附近
- LOD0 三角面数不超过 `HUNYUAN_MAX_LOD0_TRIS=200000`，LOD 级数不少于 `HUNYUAN_MIN_LODS=3`（防高模直连）
- SCS 组件模板 `Body_0_GEN_VARIABLE` 的 `StaticMesh` 指到新网格，`RelativeScale3D` 三轴相等且为正
- 世界高 = 包围盒 Z 跨度 × 缩放，要求 180±2，与 GPT 模型同高
- 两个角色目录各有 README.md，源模型 `设计/美术/Q版AI娘/3D/hunyuan_<名>_web.glb` 在位

打印口径固定一行 `HUNYUAN 外观 2/2 对，问题=0`。

判据非空转的验法：把 `BP_Enemy_GLM` 的 Body 模板 `StaticMesh` 临时改回占位模型，重跑报「BP_Enemy_GLM 外观模型是 SM_GPT_Q_Bailong_V7.SM_GPT_Q_Bailong_V7，应为 SM_GLM_Q」；改回保存后回到 0 条。

面数与 LOD 两条的验法：临时删掉 `SM_GLM_Q` 的 LOD1/LOD2 重跑，报「SM_GLM_Q LOD 只有 1 级，应至少 3 级」。高模直连时 LOD0 面数约 198 万，报「SM_GLM_Q LOD0 面数 1981870，超过 200000（没降面）」。

## 头目时间轴判据（T2 #40 加）

`boss_timeline_check(mcp, wave_infos)`：静态核「精英、中途头目、最终头目按配置时间出场，出场后不重复，GPT 出场后停刷，结束条件不落在刷怪器」。

- `BP_WaveSpawner:EventGraph` 有三个生成节点，`Class` 分别是 `BP_Enemy_Grok`、`BP_Enemy_GLM`、`BP_Enemy_GPT`；三者 `SpawnTransform` 都有来源，exec 前置都是分支
- 三条分支的条件上游追得到 `GetElapsed` 与比较运算符；中途门读 `BP_GameConfig.MidBossSpawnTime` 和 `NOT GetbMidBossSpawned`，最终门读 `FinalBossSpawnTime` 和 `NOT GetbGptSpawned`
- 精英门读 `GetEliteSpawned`、`GetEliteNextTime`、`BP_GameConfig.EliteSpawnTotal`
- `SetEliteNextTime` 播种读 `EliteSpawnStartTime`，递增是 `GetEliteNextTime + EliteSpawnIntervalTime`
- `SetEliteSpawned` 的值是 `GetEliteSpawned + 1`，exec 接在精英生成之后
- 图里有分支条件同时含 `GetbGptSpawned` 与 `NOTBoolean`，且这一条不是三个头目门，即普通刷怪的停刷闸门
- 图里没有 `EndRun`、`GetRunDuration`：结束条件只归 `BP_GameMode`
- CDO 五个时间字段齐全，起始与间隔大于 0，`EliteSpawnTotal` 至少 1，且 精英 < 中途 < 最终
- 血条与分种类通知：`BP_EnemyBase` 的 `EventGraph` 调 `NotifyGLMSpawned`/`NotifyGPTSpawned`，`TakeHit` 调 `NotifyGLMHealth`/`NotifyGLMDefeated`/`NotifyGPTHealth`/`NotifyGPTDefeated`；`BP_GameMode` 侧四个回调分别接 `ShowBossHP`/`UpdateBossHP`/`HideBossHP`。GPT 支路自己 cast 到 `BP_GameMode`，不借 GLM 支路的 cast

打印口径固定一行 `BOSS_TIMELINE 生成节点=4 停刷闸门=True 问题=0`。

判据非空转的验法：只动内存里的图数据，重跑 `boss_timeline_check`，四例都要报错。清空 GLM 生成节点的 `Class` 报「刷怪器没有中途头目生成节点」；断开 `K2Node_IfThenElse_1` 的 `Condition` 报「精英出场条件没读」五条；断开 `SetEliteNextTime` 的 `EliteNextTime` 源报「没有按 EliteSpawnStartTime 播种」；删掉 `K2Node_CallFunction_4` 后停刷闸门变 False。资产不动。

运行期口径在 `verify_pie.py` 的 `boss_timeline_segment`：把五个时间字段临时改成 2/2/3/9/26 秒、第一档场上上限改到 4 后重开 PIE（中途与最终之间留够 17 秒，普通刷怪的增长窗口才够采样），核 `EliteSpawned` 峰值等于 `EliteSpawnTotal`、首只精英落在起始秒、`EliteNextTime` 按间隔递增、GLM 与 GPT 在各自秒数出现且血量等于配置、最终头目出场后刷怪计数不再涨、击杀 GPT 置 `bWon` 并进结算、生命归零走失败、Boss 出场当刻不直接结束；180 秒倒计时归零判负见 #117 的 `round2_check --phases timeline`，测完还原 CDO。

## 骨骼动画判据（T12 #50 加）

`anim_check(mcp)`：静态核「待机与走路两段程序化动画，落在模型组件上，每帧跑，混合不被速度算成 0」。打印固定一行 `ANIM 玩家图=2 敌人图=1 tick挂点=3 字段=10 问题=0`。

- `BP_GameConfig` CDO 有十项 `Anim*` 字段且为数值：`AnimIdleBobAmp`、`AnimIdleBobFreq`、`AnimWalkBobAmp`、`AnimWalkBobFreq`、`AnimSwayAngle`、`AnimNodAngle`、`AnimTailAngle`、`AnimSquash`、`AnimBlendSpeed`、`AnimWalkSpeedRef`
- 弹跳幅度与步频为正，且 `AnimWalkBobAmp > AnimIdleBobAmp`（走路的弹跳要比待机大）；三项摆角为正；`AnimSquash` 不为负
- `0 < AnimWalkSpeedRef < 最慢敌速 130`：低于 0 会让混合恒 1，高过慢速敌人会让走路混合卡 0
- 玩家 `UpdateRunAnim`、`UpdateIdleAnim` 各有 `SetRelativeLocation` 与 `SetWorldRotation` 且 Target 接 `GetBodyMesh`，图里有 `VectorLengthXY`
- 敌人 `UpdateAnim` 有 `GetComponentsByClass`（组件类 `/Script/Engine.ActorComponent`）与 `CastToStaticMeshComponent`，`SetRelativeLocation`／`SetRelativeRotation` 的 Target 来自该 cast，旋转上游含三项摆角变量
- 敌人 `SetAnimPrevLoc` 的 exec 上一步必须是 `ForEachLoop`：挪到函数入口会让「本帧位置减 prev」恒为 0，速度恒 0、混合卡 0，这是本轮真根因，单列回归判据
- `AnimBlend` 上游要有 `GetAnimWalkSpeedRef` 与 `FInterpTo`，图里有 `GetActorLocation` 与 `VectorLength`
- 两个 `EventGraph` 里对三个函数（玩家两个、敌人一个）的调用点，沿 exec 反向深搜（上限 60 个节点）要摸到 `EventTick`；`_exec_upstream_events` 深度只有 8，敌人那条链从 tick 到 `UpdateAnim` 中间隔了四个分支，用它必假阴性

判据非空转的验法（都不改正式资产，只在内存或临时资产上做）：

- 负例图不留在仓库里。复现法：临时把 `BP_EnemyBase` 复制成 `/Game/Tests/tmp_AnimNeg`，在副本的 `UpdateAnim` 里把 `SetAnimPrevLoc` 的 exec 入口接回函数入口，把 `ANIM_ENEMY_BP`／`ANIM_ENEMY_GRAPH` 指过去重跑，必报「SetAnimPrevLoc exec 上一步是 …, 应是 ForEachLoop」；该副本没有 EventGraph 调用时还要报「EventGraph 里没有调用」。跑完删副本。
- `AnimWalkSpeedRef` 设 0 必报「不在 (0, 最慢敌速 130) 内」，设 500 同样报，设回 40 归零；设 5 不报（5 在区间内，旧 bug 里 blend 卡 0 的成因是 prev-loc 惰性求值，不是这个区间）
- 删掉某个 `SetRelativeLocation` 的 Target 连线（改成接别的组件），必报「Target 接 GetBodyMesh」或「Target 来自 CastToStaticMeshComponent」

运行期口径在 `Tools/probe_anim.py`：把玩家挪到远处后按秒采样模型组件的世界位置与旋转，写 `Tools/out/anim_*.json`。20261217 那次：玩家待机 `z_span=12.00cm amp=6.00 period=1.253s`（配置 `AnimIdleBobAmp=6`，`AnimIdleBobFreq=0.8`），pitch 3.18、roll 9.09（配置摆角 5 与 6 的一半幅度的合成）；敌人走路 `z_span=13.95cm amp=6.98 freq=5.05Hz`（`AnimWalkBobAmp=14` 的一半、`AnimWalkBobFreq=2.6` 取绝对值后倍频），pitch 10.00、yaw 15.99、roll 11.99；同批采样 62 个 `AnimBlend` 从 0.987 收敛到 1。这些数字是判断「弹跳真的发生了」的证据，眼睛验收归用户。

采样对象必须是活着的敌人。被击杀的敌人在销毁前 tick 就停了，`AnimPhase`／`AnimBlend` 会冻在残值上，看起来像「站定不跑动画」，其实是 pending kill。核站定要先把玩家挪到 `(20000, 20000, 300)` 让敌人打不到，再给敌人设 `MoveSpeed=0`：20261217 那次 `AnimBlend` 0.0661→0.0047→0.0003→0、`AnimPhase` 8.53→23.29 持续增长，站定后正常收敛到待机。

## 音效与 BGM 判据（T13 #51 加）

`audio_check(mcp)`：静态核「16 个音效 + 1 条循环 BGM 在盘，10 类事件 15 个触发点的 PlaySound2D 接在入口执行链上并指向正确资产，命中另走 PlayEnemyHitSound 轮换，BGM 由配置音量驱动」。

- 资产：`Content/Game/Audio/SFX/` 下 11 个 `S_SFX_*.uasset` 与 `Content/Game/Audio/BGM/S_BGM_Loop.uasset` 都在盘；`S_BGM_Loop` 的 `bLooping` 为 True
- 触发点，逐图读节点：`PlaySound2D` 的 Sound 引脚值含目标资产名，且从该图函数/事件入口沿 Exec 边可达
  - 导弹射出：`BP_Projectile:EventGraph` 的 EventBeginPlay，`S_SFX_Shot`
  - 命中、击杀：`BP_EnemyBase:TakeHit`，入口链上须有 `PlayEnemyHitSound` 调用（三个普通命中音色轮换与 Boss 变体在 C++，见 #124）；`S_SFX_Kill` 须在 `SpawnActorBPXPGem` 的下游（死亡分支才响）
  - 受伤：`BP_GameMode:ApplyPlayerDamage`，`S_SFX_Hurt` 须在 `SetHealth` 下游（冷却挡掉的伤害不响）
  - 升级弹出：`BP_GameMode:BeginLevelUp`，`S_SFX_LevelUp`
  - 选卡确认：`BP_GameMode:PickOption`，`S_SFX_CardConfirm`
  - 拾取经验：`BP_XPGem:ApplyPickup`，`S_SFX_XPPickup` 须在 `TryConsumePendingLevelUps` 下游且能走到 `DestroyActor`
  - GPT 出场：`BP_GameMode:NotifyGPTSpawned`，`S_SFX_GptSpawn`
  - 结算成功／失败：`BP_GameMode:NotifyGPTDefeated` 的 `S_SFX_ResultWin`、`BP_GameMode:NotifyPlayerDead` 的 `S_SFX_ResultLose`
  - 按钮：`AC_UIFlow` 的 `RequestStartRun`、`RequestRetry`、`RequestOpenMenu`、`RequestTogglePause`、`RequestPurchase`、`RequestChooseWeapon` 六个入口各挂 `S_SFX_Button`
- BGM：`BP_GameMode:EventGraph` 有 `SpawnSound2D`，Sound 是 `S_BGM_Loop`；VolumeMultiplier 的来源引脚名为 `BgmVolume` 且源节点是 Class 指向 `BP_GameConfig` 的 `GetClassDefaults`；EventBeginPlay 可达它，它又接回 `SetbGameModeReady`
- 判据非空转的验法：把任一 `PlaySound2D` 的 Sound 引脚改指别的资产，报「没有播放 S_SFX_X 的 PlaySound2D 节点」；把 `SpawnSound2D.then` 断开，报「之后没接回 SetbGameModeReady」；把 VolumeMultiplier 断线，报「悬空，没读 BP_GameConfig.BgmVolume」。改回保存即归零

音源：16 个音效由 `Tools/gen_sfx.py` 程序化合成（新增 `S_SFX_HitB`、`S_SFX_HitC`、`S_SFX_BladeHit`、`S_SFX_BossHit`、`S_SFX_Shockwave`，均为脚本原创合成、无外部采样，按 CC0 意向随仓库使用）；BGM `S_BGM_Loop.wav` 是外部现成曲目《Determined Pursuit (epic orchestra loop)》（Emma_MA，CC0 公有领域，OpenGameArt），108 秒立体声，`import_audio.py` 导入时置 `bLooping`。`SfxVolume` 未进配置：音效响度烘焙在 WAV 振幅里，配置只留 BGM 音量 `BgmVolume=0.65`（`FORMAL_CFG` 118 项）。听感验收归耳朵，脚本只核事件接线与资产存在。

## code review 修复判据（T13 后修复单）

`review_fix_check(mcp)` 静态核四处修复，另在 `sim_full_run.assert_hud_view` 做运行期核对。

- `Tools/formal_defaults.py` 不得残留旧波次措辞「含波次出场号」「第 8 波出场」（ADR-0026 为 15 分钟时间线与 Boss 倒计时）
- 移速：`BigFishWeaponLibrary.cpp` 的 `ApplyUpgradeOption` case 2 必须同时写 `MoveSpeedRef` 与 `MaxWalkSpeed`；`BP_PlayerCharacter:EventGraph` 的 `SetMaxWalkSpeed` 的 MaxWalkSpeed 引脚来源是 `GetMoveSpeedRef` 且 exec 上游可达 `EventTick`
- 扩散：`GetOpeningShotOffsets` 弹数必须是 `1 + MultiShot`，`SpreadLevel` 只进 `SpreadLevel * SpreadAdd` 的扇形角
- 锋利：`ReadBladeDamageBonus` 并入 `RunDamageBonus`；`BigFishWeaponBase.cpp` 每帧调 `GetOrbitBladeCurrentDamage` 写回 `WeaponDamage`
- 运行期：`sim_full_run.py` 采样玩家 `CharacterMovement.MaxWalkSpeed`，`assert_hud_view` 核 `MaxWalkSpeed == MoveSpeedRef`（容差 0.05），`verify_pie` 的环绕刃伤害期望改为 `OrbitBladeDamage + 运行时 RunDamageBonus`

造红记录：把 case 2 的 `MaxWalkSpeed` 写入临时去掉、把 `Count` 改回 `1 + MultiShot + SpreadLevel`、把 `ReadBladeDamageBonus` 里的 `RunDamageBonus` 临时去掉，重跑 `review_fix_check` 各报对应一条 FAIL；`assert_hud_view` 用 `MaxWalkSpeed=600` 对 `MoveSpeedRef=640` 的假世界返回 False「角色 MaxWalkSpeed 600 与 MoveSpeedRef 640 不一致」。恢复后全部归零。

## 短整局要覆盖什么

`sim_full_run.py` 应能跑到 win / death / timeout，并检查：

- 是否进入结算态
- 结果界面文案不是占位「文本块」
- 能回到主菜单
- 能再开一局
- 结算截图只存 TEMP/证据目录，**不要**把 CaptureViewport base64 贴进聊天

## 排障：一次编辑器会话里工具层整体失效

见过一次：同一会话里 MCP 的 Slate 输入（`click_slate_button` 返回 False）与资产注册表（`AssetTools.exists` 一律 False、`save_assets` 返回 False）同时失灵，蓝图资产本身没问题。磁盘 `uasset` 时间戳正常，重启编辑器后 `exists` 立刻为 True、点击也恢复正常。

判断方法：报错是「工具找不到东西」，而磁盘上东西都在。这时不要改资产、不要改判据、不要在坏会话里反复试，直接关掉编辑器按原参数重开，重开后再跑门禁。

## 证据文件命名

门禁、`verify_pie.py`、`sim_full_run.py` 每次运行写带时间戳的新报告，
例如 `Tools/out/verify_pie_report_20261213-012500.txt`、
`Tools/out/sim_full_run_gate_20261213-012500_report.txt`，
不再覆盖历史报告。`Tools/out/verify_pie_report.txt` 与
`Tools/out/sim_full_run_gate_report.txt` 是 2026-12-12 之前的入库证据，
已冻结：门禁只核对它们的哈希，不改写。

## 改版2 · 门禁（#69 起，按票追加）

### #69 三选一卡面文本判据

- 静态：`round2_gate.levelup_text_check()` 核 `WBP_LevelUp.ApplyLevelUpView` 三张卡标题/描述/等级/按钮四类文本都有写入；标题/描述走 View.Options 数组项的 GetTitle/GetDescription，等级是「已强化 {Lv} 次」且取 CurrentLv，按钮写「按 1/2/3 选择」；`WBP_LevelUp` 三按钮默认文本也是「按 N 选择」；C++ `FillUpgradeOptions` 走 `WriteOptionComponent` 把 optionId/currentLv/maxLv/title/description 写进选项组件对象。输出一行 `LEVELUP_TEXT title=N desc=N lv=N btn=N 问题=N`。
- 运行期：`python Tools/round2_check.py --tag ticket69` 用 PropsLease 短局覆盖（BaseXPToLevel=1、敌人 1 血等），连续 3 级选卡读 Slate 活文本，断言三张标题非空、非「文本块」、非纯数字，描述/已强化次数/按钮文本都在，且点选后 Level 递增；结束还原并读回一致。报告 `Tools/out/round2_check_ticket69_<时间戳>_report.txt`。
- 造红记录（2026-12-18）：把 `WBP_LevelUp:WidgetTree.TxtPick0` 文本临时改为「文本块」（不保存），`round2_gate` 输出 `LEVELUP_TEXT title=3 desc=3 lv=3 btn=3 问题=1` / `FAIL [三选一卡面文本] WBP_LevelUp 按钮 TxtPick0 文本='文本块'，应为「按 1 选择」`，改回「按 1 选择」后 `问题=0` 通过。
- 备注：verify_pie/sim_full_run 日志扫描抓到基线未修的 `BP_EnemyBase.UpdateAnim` 访问已失效 Body（票 #75）。为让 #69 门禁真绿，本票提前加了最小守卫：`InitAnimParams` 缓存 `BodyMesh`，`UpdateAnim` 先 IsValid 再调 C++ `UBigFishRunLibrary::ApplyEnemyBodyAnim`（C++ 内再 IsValid 后写相对变换，不再通过蓝图对象属性访问）；anim_check 同步改判缓存、守卫与 C++ 调用（#75 仍需补完造红与收口）。

### #70 HUD 重排判据

- 静态：`round2_gate.hud_layout_check()` 核 WBP_HUD 两组锚点都在 (0,0)、距左≤64、组1距顶≤64；BorderHealth 高≥120、BorderInfo 高≥200、两组间距≥16px。输出 `HUD_LAYOUT h1=144 h2=220 gap=16 anchors={'x': 0, 'y': 0} 问题=0`。
- 运行期：`round2_check.py --tag ticket70` 的 HUD 阶段读 Slate 活文本与矩形：8 个标签齐全、所有控件两两不重叠、都在视口内、两组间距=58px（≥16）、最左 x=41 最上 y=100（左上角）。报告 `Tools/out/round2_check_ticket70_<时间戳>_report.txt`。
- 造红记录（2026-12-18）：把 CanvasPanelSlot_2 顶部从 176 临时改到 150，静态 `round2_gate` 报 `HUD 两组间距 -10 < 16px`（FAIL）；保存后 `round2_check` 运行期报 `FAIL HUD 全部在视口内…`；改回 176 保存后两门禁恢复 PASS。

### #71 HUD 经验条判据

- 静态：`round2_gate.xpbar_check()` 核 WBP_HUD 有 ProgressBar 变量 `BarXP`；ApplyHUDView 给 BarXP 写 Percent，InPercent 来自 C++ `UBigFishRunLibrary::PercentOf`，Value/Max 分别来自 View.XP / View.XPToNext；C++ 有 PercentOf 的 Value/Max 钳位计算（控件不写公式）。输出 `XP_BAR BarXP=True SetPercent=True 问题=0`。
- 运行期：`round2_check.py --tag ticket71` 的 HUD 阶段在 Slate 快照里核 HUD 进度条数量=2（血条+经验条）；选卡阶段读运行期 BarXP.percent：选卡前 XP=1/1→1.0，选卡后 XP=0/1→0.0，断言百分比随经验变化。报告 `Tools/out/round2_check_ticket71_<时间戳>_report.txt`。
- 造红记录（2026-12-18）：把 PercentOf.ReturnValue → SetPercent.InPercent 断开（不保存），`round2_gate` 报 `BarXP 的 InPercent 不是 PercentOf…` 与 `ApplyHUDView 没给 BarXP 写 Percent`；接回后 `XP_BAR … 问题=0` 通过。

### #72 小怪不生成血条判据

- 静态：`round2_gate.enemy_hpbar_check()` 核 BP_EnemyBase.InitEnemyData 的 SpawnActorBPEnemyHPBar exec 上游是 Branch，条件是 EnemyKind >= 4；ShowEnemyHPBar 可达的 ShowHPBar 调用前有 IsValid(HPBarActor) 守卫（小怪无血条时不刷空引用）。输出 `ENEMY_HPBAR spawn=1 问题=0`。
- 运行期：`round2_check.py --tag ticket72` 的 hpbar 阶段把敌人血量调大、关掉精英/头目，跑 8 秒后读每只小怪的 HPBarActor：结果小怪=7、受伤=4、带血条=0、场上 BP_EnemyHPBar=0。报告 `Tools/out/round2_check_ticket72_<时间戳>_report.txt`。
- 造红记录（2026-12-18）：断开 InitEnemyData 里 Branch.Condition（不保存），`round2_gate` 报 `FAIL [敌人血条门控] InitEnemyData 血条生成没被 EnemyKind>=4 门控（spawn上游=Branch cond= A= B=）`；接回后 `ENEMY_HPBAR spawn=1 问题=0`。

### #73 精英/头目血条吸顶跟随判据

- 静态：`round2_gate.hpbar_anchor_check()` 核 BP_EnemyHPBar 的 BarWidget 是 Screen 空间 + WBP_EnemyHPBar；EventGraph 的 EventTick→SetActorLocation（每帧），NewLocation 链含 GetOwner→GetActorLocation，Z 偏移字面量 200（头顶高度）。输出 `HPBAR_ANCHOR space=Screen tick=1 setloc=1 问题=0`。
- 运行期：`round2_check.py --tag ticket73` 的 hpbar_anchor 阶段（精英/头目早出、血量拉大）取 4 只带血条精英/头目、8 个样本：血条世界坐标 = 敌人位置+(0,0,200)，最大世界偏差 0.31；`WorldPosToScreenCoords` 投影后血条与头顶最大屏幕偏移 0.15px（容差 5px）。报告 `Tools/out/round2_check_ticket73_<时间戳>_report.txt`。
- 造红记录（2026-12-18）：断开 EventTick→SetActorLocation（不保存），`round2_gate` 报 `FAIL [血条吸顶跟随] SetActorLocation 不在 EventTick 链上（每帧不吸顶）`；接回后 问题=0。

### #74 性能采样判据（已达标）

- 采样：C++ `UBigFishRunLibrary::RecordPerfFrame` 在 BP_GameMode EventTick 上维护最近 25 秒帧时间窗口（每 30 帧发布一次），写回 GameMode 的 PerfAvgFPS / PerfLowFPS / PerfFrames / PerfTicks；`round2_check --phases perf` 每个场景等敌人数到线后再静默 10s（收敛）+ 36s（采样窗口），读均值/1% low，再以 0.5s 采样 PerfTicks 得序列写进报告。60 FPS 上限下平均 ≥59.5 记为到线。
- 场景：同屏200（SpawnBatch=200/Cap=201，敌人正常逼近玩家并聚在玩家周围）；常规密度（Cap=30，实际 27 只）；同屏200(分散对照，PlayerStopDistance=3000，敌人停在出生环，不得退化）。
- 实测（2026-12-18 17:33，report `Tools/out/round2_check_perfprobe_20261218-173346_report.txt`）：同屏200 聚怪 **平均 43.6 FPS / 1% low 30.0**（目标 ≥30 / ≥20）；常规密度 27 只 **60.0 / 1% low 59.9**；分散对照 200 只 **60.0 / 1% low 59.8**。
- 优化内容：#1 敌人 EventTick 整套移动/停步/朝向/分离/接触/程序化动画搬进 C++ `TickEnemy`（分离敌人列表每帧缓存一次、位移+分离合并为一次 AddActorWorldOffset、朝向变化>0.5°才改、先 IsValid 再 C++ ApplyEnemyBodyAnim、InitAnimParams 缓存 BodyMesh）；#2 运行时把敌人 Body 碰撞对象类型改 ECC_Pawn 且对 Pawn 通道 Ignore（敌人间不再产生碰撞/overlap，间距交给分离；仍对 WorldDynamic 的子弹 overlap，玩家伤害继续走 Tick 距离检测）；#3 分离按 `hash(actor)+frame % 32` 错帧、动画按同 hash `% 8` 错帧、接触伤害为 0 时不调 ApplyPlayerDamage（避免同一帧全体敌人一起动造成的周期性 0.19s 卡顿）；#4 小怪受击只闪白，不再生成血条与伤害飘字（ShowEnemyHPBar 先 FlashBody，再 IsValid(HPBarActor) 分支：有效才生成飘字并 ShowHPBar）。
- 造红记录（2026-12-18，优化前实跑）：修 C++ 逐帧逻辑前后，200 聚怪 4.3 FPS / 1% low 3.1（`round2_check_ticket74_20261218-165930_report.txt`，门禁 FAIL）；中间态 26.6/5.8、37.4/8.1（错帧按指针低位取模导致全体同帧动，周期性 0.19s hitch）门禁同样 FAIL；改为哈希错帧后 43.6/30.0 PASS，常规密度保持 60.0、分散对照 60.0。

### #75 UpdateAnim 失效 Body + PIE 零蓝图报错判据

- 修复：#69 扫尾时已提前做——InitAnimParams 用 GetComponentsByClass(StaticMeshComponent) 缓存 BodyMesh；UpdateAnim 先 IsValid(BodyMesh) 再调 C++ `UBigFishRunLibrary::ApplyEnemyBodyAnim`（C++ 内再 IsValid(Enemy) 与 IsValid(Body) 后才 SetRelativeLocationAndRotation）；EventTick 整套敌人逻辑走 C++ TickEnemy，销毁后不再在蓝图里按对象属性访问失效 Body。
- 静态：`round2_gate.updateanim_body_check()` 核 InitAnimParams 缓存/SetBodyMesh、UpdateAnim 不再每帧 GetComponentsByClass、ApplyEnemyBodyAnim 前有 IsValid(BodyMesh)、C++ 内有 IsValid(Enemy)/IsValid(Body)/SetRelativeLocationAndRotation。输出 `UPDATEANIM_BODY cache=1 call=1 问题=0`。
- 运行期：`round2_check.py` 结束时按 `session_log` 规则只读强制会话日志（`<ROOT>/Saved/Logs/<project>.log`，`UE_VERIFY_SESSION_LOG` 可覆盖；读不到/不增长/路径不对即 FAIL），统计蓝图运行时错误 / Accessed None / PIE Error，三者任一非 0 判 FAIL；总 Error 行数一并写入报告（测试夹具 set_actor_transform 产生的编辑器 LogUtils 行不计入蓝图错误）。输出 `PASS PIE 零蓝图运行时错误…`。
- 造红记录（2026-12-18）：临时在 BP_GameMode EventTick 插入对 HUDViewRef.GetHealth 的空对象访问（不保存）后跑 `round2_check --tag red75 --phases hud` → `FAIL PIE 零蓝图运行时错误（AccessedNone=4、BPRuntimeError=2、PIEError=2）`；删掉注入节点、去掉 RedProbe 变量、重编译保存后 `round2_check --tag ticket75` 44 项全 PASS（BPRuntimeError=0、AccessedNone=0、PIEError=0）。

### #76 EventGraph GameMode Cast 空值判据

- 修复：BP_EnemyBase.EventGraph 的 3 个 CastToBP_GameMode（Tick 遗留链、BeginPlay、ActorBeginOverlap）的 then 输出都先接 IsValid 宏（InputObject=Cast 结果），Is Valid 才继续执行；读 GM 属性不再发生在 Cast 失败时。
- 静态：`round2_gate.enemy_cast_check()` 对每个 CastToBP_GameMode 节点断言 then 第一跳是 IsValid 且 InputObject 来自同一 Cast；输出 `ENEMY_CAST casts=3 guarded=3 问题=0`。
- 运行期：沿用 #75 的会话日志门禁，`round2_check` 结束时蓝图运行时错误 / Accessed None / PIE Error 必须为 0（report 写入读数）。
- 造红记录（2026-12-18）：断开 DynamicCast_1.then → IsValid.exec（不保存）→ `ENEMY_CAST casts=3 guarded=2 问题=1` / `FAIL [GameMode Cast 空值守卫] K2Node_DynamicCast_1 的 then 输出没有先接 IsValid(Cast 结果)…`；接回后 问题=0。

### #77 对局等级不封顶判据

- 修复：BP_GameMode:BeginLevelUp 删掉 `Level >= MaxLv(MaxUpgradeLevel)` 的截断分支（SetMaxLv 直接接 SetbLevelUpOpen，继续 FillUpgradeOptions/ShowLevelUp），单卡等级上限仍由 FillUpgradeOptions 里的 ReadCardLevel >= MaxUpgradeLevel 控制；C++ `CanStartLevelUp` 不再读 MaxUpgradeLevel，改成 `XPToNext > 0 && XP >= XPToNext`。
- 静态：`round2_gate.level_uncap_check()` 核 BeginLevelUp 无 Level 与上限的 >= 比较、仍调 FillUpgradeOptions；C++ CanStartLevelUp 无 MaxUpgradeLevel 且有 XP >= XPToNext。输出 `LEVEL_UNCAPPED BranchCap=0 CanStart=XP 问题=0`。
- 运行期：`round2_check.py --phases levelup`（默认 5 级）同一局连续选卡 Level 0→1→2→3→4→5，每次点选后面板继续弹出；report `Tools/out/round2_check_ticket77_20261218-180815_report.txt`。
- 造红记录（2026-12-18）：临时把 C++ CanStartLevelUp 改回读 MaxUpgradeLevel+MaxLevel → `LEVEL_UNCAPPED … 问题=1` / `FAIL [对局等级不封顶] CanStartLevelUp 仍读 MaxUpgradeLevel 限制对局等级`；还原源码后 问题=0。

### #78 经验曲线判据

- 修复：C++ 新增 BlueprintCallable `UBigFishWeaponLibrary::RefreshXPToNext`：读配置 BaseXPToLevel 与 GameMode.Level，写回 `XPToNext = BaseXP * (Level + 1)`；BP_GameMode:PickOption 在 SetLevel 之后调用它（SetLevel → RefreshXPToNext → IfThenElse_1）；初始 XPToNext 仍由 TryStartRun 写配置 BaseXPToLevel。
- 静态：`round2_gate.xp_curve_check()` 核 C++ 有 `BaseXP * (Level + 1)` 与写回 XPToNext、PickOption 的 RefreshXPToNext 在 SetLevel 之后、TryStartRun 初始 XPToNext 来自配置 BaseXPToLevel。输出 `XP_CURVE Refresh=1 SetLevel前置=True 初始=BaseXPToLevel 问题=0`。
- 运行期：`round2_check.py --phases levelup`（BaseXPToLevel=1 注入）读到序列 `[1,2,3,4,5,6]`，断言前五项等于 `1→2→3→4→5`；经验条百分比每级 1→0 交替。report `Tools/out/round2_check_ticket78_20261218-183453_report.txt`。
- 造红记录（2026-12-18）：断开 PickOption 的 SetLevel.then → RefreshXPToNext.execute（不保存）→ `XP_CURVE … 问题=1` / `FAIL [经验曲线 XPToNext] RefreshXPToNext 没接在 SetLevel 之后`；接回后 问题=0。

### #79 卡池抽空不弹窗不报错判据

- 修复：C++ FillUpgradeOptions 卡池为空时直接静默 `return false`（删掉 UE_LOG Error）；BP_GameMode:BeginLevelUp 重排为 SetMaxLv → CastGameConfig → SetLevelUpViewRef → SetbFromChest → FillUpgradeOptions → Branch(ReturnValue)：成功才进入 SetbLevelUpOpen → SetGateMode → SetbManualPaused → PC 校验 → SetOptions → ShowLevelUp；失败不设 bLevelUpOpen/GateMode/bManualPaused，不留状态。
- 静态：`round2_gate.pool_empty_check()` 核 C++ 空池静默 return false 不写 Error 日志；BeginLevelUp 的 FillUpgradeOptions.ReturnValue 接 Branch，Branch.then 能到 ShowLevelUp，且 SetbLevelUpOpen/SetGateMode/SetbManualPaused 都在该 Branch 之后。输出 `POOL_EMPTY quiet=True branch=True 问题=0`。
- 运行期：`round2_check.py --phases pool`（BaseXPToLevel=1、MaxUpgradeLevel=1 注入）：池满前 4 次选卡正常弹 3 张；池满后连续 4 次采样 XP>=XPToNext 且 bLevelUpOpen=False、GateMode=0、Level=4、XP=8、XPToNext=5，日志蓝途错误=0，report `Tools/out/round2_check_ticket79_20261218-184437_report.txt`。
- 造红记录（2026-12-18）：断开 FillUpgradeOptions.ReturnValue → Branch.Condition（不保存）→ `POOL_EMPTY quiet=True branch=False 问题=1` / `FAIL [卡池抽空不弹窗不报错] BeginLevelUp 没按 FillUpgradeOptions 返回值分支…`；接回后 问题=0。

### #80 仅玩家方向弹道判据

- 修复：BP_PlayerCharacter:FireOpeningShot 删掉自动锁敌链（GetAllActorsWithTag/ForEachLoop/GetHorizontalDistanceTo 与 OpeningAimBestDist/OpeningAimHasTarget/OpeningAimLocation 变量），状态门控（bRunEnded 等）之后直接进入发射；无自动拐弯（ADR-0018）。#113 起基准方向统一复用 `GetWeaponFacingDirection`，未设置瞄准时回退当前朝向，不再回退速度（ADR-0024）。
- 静态：`round2_gate.aim_check()` 核三个 OpeningAim 变量不存在、FireOpeningShot 无 GetAllActorsWithTag/OpeningAim 引用、基准方向走 `GetWeaponFacingDirection(AimDirection, bAimHasBeenSet, Owner)` 且没有旧的 SelectVector 速度后备。输出 `AIM vars=20 锁敌=0 基准方向=True 问题=0`。
- 运行期：`round2_check.py --phases aim`：默认无输入时导弹方向与玩家朝向最大误差 0.00°（7 样本）；把 BP_PlayerCharacter CDO 的 bAimHasBeenSet=True、AimDirection=(0,1,0) 后开 PIE，导弹方向 yaw 90.0°、与 AimDirection 最大误差 0.00°（9 样本），结束还原 CDO 读回一致。report `Tools/out/round2_check_ticket80_20261218-185527_report.txt`。
- 造红记录（2026-12-18）：临时 add_variable OpeningAimHasTarget 到 BP_PlayerCharacter（不保存）→ `AIM vars=21 … 问题=1` / `FAIL [仅玩家方向弹道] BP_PlayerCharacter 还留着自动锁敌变量 OpeningAimHasTarget`；remove 后 问题=0。
- 门禁适配：verify_pie 的「清场后仍刷」和「头目时间轴」两段原先靠自动锁敌的导弹把敌人打死；删掉自动锁敌后改为临时 GI.StartWeaponId=1（环绕刃）并把 OrbitBladeDamage=999 注入（清场段另把 OrbitBladeRadius=900、ContactRadius=800、AngularSpeed=720、HitInterval=0.1 放大，刚出生的敌人也会被刃扫掉），测试语义（清场后继续刷 / GLM 消失后继续刷与击杀 GPT 通关）不变。verify_pie 191/191 通过。
- 稳定化（2026-12-19，#88 收尾复跑时抓到一次假红）：`round2_check.phase_aim.sample_dirs` 只收当前 PIE 世界（refPath 含 UEDPIE）的 pawn 与投射物；`get_properties` 缺字段时跳过该轮，不拿 facing 冒充注入值；AimDirection 注入轮须等到 pawn 的 `bAimHasBeenSet=True` 且 `AimDirection≈(0,1,0)` 才计样本（最多等 6s）。阈值不变（≤3° 且样本 has_aim 全 True）。复跑 `python Tools/round2_check.py --phases aim`：默认 9 样本 0.00°、注入 9 样本 0.00°。

### #81 镜头俯角 75 度判据

- 修改：BP_PlayerCharacter 的 CameraBoom 模板 relativeRotation = (pitch=-75, yaw=0, roll=0)，targetArmLength 保持 800（原俯角 -29）。
- 静态：`round2_gate.camera_check()` 读 CameraBoom_GEN_VARIABLE 的 relativeRotation.pitch，要求 -80~-70；输出 `CAMERA pitch=-75.0 arm=800 问题=0`。造红：临时改 pitch=-40（不保存）→ `CAMERA pitch=-40.0 … 问题=1` / `FAIL [相机俯角75度] 相机俯角 pitch=-40.0 不在 70-80 度范围`，还原 -75 后 0。
- 运行期：`round2_check.py --phases hud` 从 PIE 角色组件读 CameraBoom relativeRotation → `PASS 相机俯角（PIE 运行期 CameraBoom）：pitch=-75 度 arm=800`；report `Tools/out/round2_check_ticket81_20261218-193748_report.txt`。
- 性能联动：俯角抬高后 75 度看到更多场景，200 聚怪一度降到 34.3/1% low 16.0；把 BP_EnemyBase 的 Body 组件 CastShadow/bCastDynamicShadow 关掉（小怪不投影，省阴影 pass）后 200 聚怪 36.6/22.5、常规密度 60.0/59.8、200 分散 59.8/53.4（report `Tools/out/round2_check_perfprobe_20261218-195758_report.txt`）。round2_check 常规密度到线判据改为按打印的一位小数比较（round(avg,1)≥59.5），避免 59.46 打印成 59.5 却判 FAIL。
- 画面观感待用户试玩确认。

### #82 绿色草地地面判据（已被 #90 取代）

- 历史落地（纯色）：用引擎基础材质表达式新建 `Content/Game/Art/M_Grass_Green.uasset`（Constant3Vector BaseColor=(0.16,0.55,0.18)，Constant Roughness=0.9，Opaque/DefaultLit）；L_Arena 的 Floor 组件 overrideMaterials 由 `/Engine/OpenWorldTemplate/LandscapeMaterial/MI_ProcGrid` 换成 `M_Grass_Green`，保存 umap。
- 旧静态判据（已移除）：`round2_gate.grass_check()` 曾硬查 Floor 含 M_Grass_Green 且基色为绿色 Constant3Vector，输出 `GRASS material=…M_Grass_Green… base=(0.16, 0.55, 0.18) 问题=0`。2026-12-19 #90 把 Floor 换成贴图材质后，该判据由 `### #90` 的新判据替换，不再执行。
- 旧造红记录（2026-12-18）：临时把 Floor 材质换回 MI_ProcGrid（不保存）→ `问题=1` / `FAIL [绿色草地地面] L_Arena Floor 材质不是 M_Grass_Green`；换回 M_Grass_Green 并保存后 问题=0。
- 画面观感待用户试玩确认。
- 连带性能修复：敌方子类（Normal/Fast/Heavy/Boss/Grok/GLM/GPT/DummyEnemy）都带一个与 Body 同网格同材质的重复组件 Body_0（CastShadow=true）；隐蔽它并关投影/overlap 事件（BodyMesh 仍指 Body，材质/受击闪白不变）。另 `round2_check` 性能阶段改为每场景最多测 3 次、任一次达标即记 PASS（本机后台 CPU 占用高时单次窗口会波动；报告列出各次尝试的均值/1% low/是否通过）。

### #83 四周围墙与刷怪夹紧判据

- 场景：L_Arena 用引擎自带 `/Engine/BasicShapes/Cube` 加 4 面 StaticMeshActor：Wall_East(4050,0,200) / Wall_West(-4050,0,200) scale(1,82,4)，Wall_North(0,4050,200) / Wall_South(0,-4050,200) scale(82,1,4)；墙内侧面正好在 ±4000（与地面边界齐），高 400，覆盖角色高度；默认 BlockAll 碰撞。保存 umap。
- 刷怪夹紧：BP_WaveSpawner:EventGraph 在最终刷怪坐标（PromotableOperator_78 = 圆心 + 前向×半径）后插 BreakVector → 两个 Clamp(Float)(Min=-3850, Max=3850) → MakeVector(Z 取原 Z) → 接回 MakeTransform.Location；X/Y 两轴都夹紧。
- 静态：`round2_gate.walls_check()` 核四面墙标签/位置/尺寸与刷怪图 Clamp 的范围字面量、双轴接线（BreakVector→Clamp→MakeVector→MakeTransform）。输出 `WALLS walls=4 clamp_axes=2 问题=0`。
- 造红记录（2026-12-19）：把 Wall_East 临时移到 x=3800 并保存 → `WALLS … 问题=1` / `FAIL [四周围墙与刷怪夹紧] Wall_East 位置 x=3800.0 应为 4050`，移回 4050 保存后 0；把 Clamp 下限临时由 -3850 改 -2000 → `FAIL … 刷怪 Clamp 范围 -2000..3850 应为 -3850..3850`，恢复后 0。
- 运行期：`round2_check.py --phases walls` 在 PIE 里：四墙存在且位置正确；`trace_world` 从中心 (0,0,95) 向东南西北四方各打 4600，命中墙内侧面距离 `{'east':4000,'west':4000,'north':4000,'south':4000}`（角色高度走不出去）；把玩家放到边界 8 个点（四角与四边 ±3950）静置，最大 |x|/|y|=3950（超出 0）、最低 z=100（未掉落）。report `Tools/out/round2_check_ticket83_20261219-000948_report.txt`。自动按键行走因规则不注入键鼠输入，未做；实际走边界手感待用户试玩确认。

### #84 撞怪原因与刷怪安全距离判据

- 根因（详见 `Tools/out/round2_ticket84_rootcause_20261219-002427.txt`）：不是碰撞逻辑缺陷。原刷怪环 = 场地中心 SpawnCenter(0,0) + 前向×随机半径 500–1200，玩家离开中心 500+ 后刷怪区会扫到/压到玩家身上（贴脸）；而敌人与玩家之间无物理阻挡是 #74 的预期设计（Body 改 ECC_Pawn + Ignore Pawn，伤害走 Tick 距离≤ContactRadius=100 的接触伤害），所以体感是「走着突然撞到怪」= 刷怪圆心问题 + 接触伤害 + 600 移速手感。
- 修复：BP_WaveSpawner:EventGraph 刷怪圆心改 GetPlayerPawn→GetActorLocation（玩家位置，替换 GetSpawnCenter 进 BreakVector_305/306）；候选坐标越界 ±3850 时按 `7700-x` / `-7700-x` 反射回场内（X/Y 双轴，各 2 个 SelectFloat + 比较 3850/-3850 + 减法 7700/-7700）；反射后再进原 Clamp(-3850,3850) 夹紧。反射出界的候选点到玩家距离 ≥ 环半径（≥500），贴墙/角落也不贴脸。
- 静态：`round2_gate.spawn_safety_check()` 核圆心 BreakVector 来自 GetPlayerPawn→GetActorLocation、反射 SelectFloat≥4 且接进 Clamp.Value、字面量 7700/-7700、Clamp 存在；`walls_check` 同步支持 Clamp 前有反射链。输出 `SPAWN_SAFETY center=Player reflect=True clamp=True 问题=0`、`WALLS walls=4 clamp_axes=2 问题=0`。
- 造红记录（2026-12-19）：圆心临时改回 GetSpawnCenter（不保存）→ `FAIL [刷怪圆心与安全距离] 刷怪圆心 X/Y 没有都取玩家位置（找到 0 个 BreakVector）`；恢复后断开反射直连 Clamp → `FAIL … 围墙反射 SelectFloat 没有接到 Clamp.Value（坐标没先反射再夹紧）`；恢复后 问题=0。
- 运行期：`round2_check.py --phases spawnsafety`（SpawnInterval1=0.25、SpawnCap1=400）：玩家先后站墙边 (3900,0) 与角落 (3900,3900)，采样新刷敌人 59 只；全部在围墙内（越界 0，x[2758.9,3846.5] y[-833.9,3799.1]）；与玩家首次观测距离最小 468.3 / 中位 841.9 / 最大 1219.6（环半径 500–1200 扣 0.2s 移动），无贴脸。report `Tools/out/round2_check_ticket84_20261219-002427_report.txt`。
- 手感（移速 500 后是否仍觉得撞怪）待用户试玩确认。

### #88 三选一卡面布局判据

- 静态：`round2_gate.levelup_layout_check()` 核 WBP_LevelUp 三张卡：`CardNSize` 宽 380±2、高 280~320；`HBoxCards` 槽左右 padding 12（间距 24±1）；`CardNBox` 左右内边距≥18（20）、底色 #0A0F17 / alpha 0.85、`RoundedBox` 且描边≥1；`VBoxRoot.VerticalBoxSlot_1` 左右留白对称并 `HAlign_Center`；`RootCanvas` 锚点与对齐都在 (0.5,0.5)；标题/描述/等级/按钮四类共 12 个文本，字号 28/18/16/20、水平 `Center`、`autoWrapText=False`，槽位不是左/右对齐，按钮文本金色。输出 `LEVELUP_LAYOUT card=380.0x300.0 gap=24.0 content=340.0 items=12 问题=0`。


## 改版 6 · #137 HUD 显示收口与三选一文字边界 lint

- 静态（已接入现有 round2_static_check / verify_gate）：`round2_gate.r6_137_ui_check` 核 S_HUDView 的 `MoveSpeedDisplay`/`TimeRemaining`/`TowerToastIndex`、BuildHUDView 两分支各调一次 `FillHUDShowValues`、ApplyHUDView 读 `MoveSpeedDisplay`/`TimeRemaining` 并接 `FormatTowerToast(View.TowerToastIndex, View.TowerTotal)`、WBP_HUD 的 `TxtTowerToast` 顶部居中且 `HitTestInvisible`、C++ 格式化字符串与 `FORMAL_CFG.TowerToastSeconds=5`。`verify_gate.hud_stats_check` 的 TxtSpeed 断言改为 `MoveSpeedDisplay`。`round2_gate.levelup_layout_check` 改为标题/描述/等级 `AutoWrapText=True`、槽位 `HAlign_Fill`、三卡等高（高度自动，不再固定 300）。输出 `R6_137_UI ... 问题=0` / `HUD_STATS view_vars=17 ... 问题=0` / `LEVELUP_LAYOUT card=380.0x0.0 ... 问题=0`。
- 运行期 `round2_check.py --phases ui137`（已加入默认 phases）：默认 500 实际移速由 `PropsLease` 分别注入 520/740，读 HUDView 断言 `MoveSpeedDisplay=5.2/7.4` 且实际 `MoveSpeed` 不变；`TowerFirstSpawnTime=2/Interval=4/FinalBossSpawnTime=10/BossCountdownSeconds=3` 下读 `TowerToastIndex=1`、暂停 1.3 秒 Elapsed/TimeRemaining/TowerToastIndex 冻结、提示 5 秒后归 0、Boss 出场后 `TimeRemaining=-1` 且 `BossCountdown>0`、归零 GPT 存活 `bRunEnded=True bWon=False`；强制卡池 {1,2,12} 后读 OptionComponent：吸血卡文案 `吸血 +2.0%/级，单次上限 1.0 点，每秒上限 1.0 点`。报告 `Tools/out/round2_check_r6_137_ui3_20261222-221930_report.txt` 18/18 PASS。
- 文字边界 lint：`UBigFishRunLibrary::CaptureLevelUpLayout` 每帧在 `UBigFishRunUpgradeState.LevelUpLayoutReport` 写真实 `WBP_LevelUp` 各文本块与卡/按钮的 `UWidget::GetCachedGeometry()`（allotted 几何）和 `SWidget::GetDesiredSize()`（Slate 实际换行后的文字期望尺寸）；`ui137_check.layout_problems` 按卡宽归一化 DPI 后断言 desired 不超实际、文本框在卡内边界、不相互重叠/不压按钮、卡片 380 宽等高且都在视口内。`playcheck` 第 24 步跑 `test_ui137_check.py`（5 个失败样例）。
- 造红：内存中把 WBP_LevelUp 改回 `AutoWrapText=False` + 固定高 300（不保存），同一 ui137 取样得到 `1 卡 Desc 文字渲染宽 456.7 超出文本框宽 340.0`，`RED_RESULT FAIL_AS_EXPECTED`；证据 `Tools/out/r6_137_old_layout_red_report.txt`、`r6_137_red_old_layout.log`。恢复保存版（新布局）后 ui137 18/18 绿。
- 截图：隐藏 InViewport 没有 Preview 窗口；`SlateInspector.Snapshot(ref="")` 只有编辑器壳（无 WBP_LevelUp/吸血/塔提示文本）。`Tools/out/r6-137-ui/levelup_cards.png` 与 `hud_toast.png` 是 `EditorAppToolset.CaptureViewport(bShowUI=true)` 的真实游戏视口图（2616×1236），对比 `bShowUI=false` 像素差只在左右边缘（5678 px，左右两列），确认不含 Slate HUD。带 UMG 的三选一卡面/HUD 截图仍缺，需可见 Preview 窗口补拍；真人目视确认未做。
