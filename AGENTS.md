# AGENTS.md

本仓库是虚幻引擎期末课设「大肥鱼逆袭之路」的新工程，做俯视角割草生存肉鸽，蓝图为主、C++ 允许（ADR-0015）。所有参与者（人或 AI）改动前先读本文件、`docs/adr/`、`设计/架构骨架.md` 和 `设计/架构修订.md`。若有冲突，以 `docs/adr/` 为准，其次是架构修订。

用户已于 2026-12-01 19:45（Asia/Shanghai）采用架构修订和系统框架图。本文件已按修订合并。

## 基本约定

- 玩法逻辑、界面、刷怪、结算默认用蓝图实现；C++ 同样允许使用（用户 2026-12-14 解除「不写 C++」限制，见 ADR-0015，取代 ADR-0011 的边界限制）。已有 C++：`UBigFishMenuLibrary` 函数库（ADR-0011）。改 C++ 后必须关编辑器重新编译再跑门禁。
- 玩法、题材、范围由用户决定。数值只放 `BP_GameConfig`，由 `BP_MenuGameMode` 与 `BP_GameMode` 各自持有引用，其它蓝图取引用。GI 不持有配置，不算价。不写死在各个蓝图里，也不用 DataTable。不要用官方 MCP 创建 DataAsset 或用户结构体。不得盲目抄全份 `设计/GameConfig数值.json`。已被覆盖的不要用旧值：导弹 20/1800、敌人生命速度 100/200、8 波刷怪公式、RunDuration 不得当结束条件、EnemyCap=30 不得作为刷怪限制。
- 界面收原始按键并转成语义，逻辑只吃语义。控件只调用 Apply*View，不写公式，不直送 GI。
- 升级和胜负只放在 `BP_GameMode`。升级只走一个入口，经验需求为 0 时不得进入。界面由 UIFlow 展示。
- OpenLevel 只放在 RequestStartRun、RequestRetry、RequestOpenMenu 的最后一步。切关锁在 GI 的 bTraveling。TravelMask 由 GI 跨关持有。GameMode 不绑定按钮、不 CreateWidget、不调用 OpenLevel。
- 门控由 `BP_GameMode` 拥有单一互斥状态并广播。控件不得自行 SetGamePaused。
- 结算时先把本局金币和奖励交给 GI 写入存档，再由 `AC_UIFlow.ShowResult` 展示。
- 单局按 15:00 设计。通关只靠击败最终头目 GPT：它在 12:00 出场并进入 180 秒 Boss 倒计时（ADR-0026）。12:00 起停止普通怪新刷新，已有敌人保留；倒计时内击杀 GPT 通关，归零且 GPT 存活判负。时段内时间驱动连续刷怪、不再按波次（ADR-0017），RunDuration 不是结束条件。不要把旧抄录 BossSpawnTime=420 当成正式出场条件。敌人只有普通、快速、重型三怪与最终 Boss GPT（ADR-0028），Grok、GLM 已整块删除。
- 经验球只在玩家距其不超过 50 厘米时自动入账，半径只读 `BP_GameConfig.GemPickupRadius`；不追玩家、不磁吸。入账立即加一次经验并原地播收缩、变亮、消失动画，时长读 `GemPickupAnimDuration`，暂停、选卡、结算、未开局由 `IsCombatBlocked` 冻结（ADR-0030）。
- HUD 移速显示有效移速 ÷100 的一位小数（GameMode 写 `S_HUDView.MoveSpeedDisplay`）；Boss 前主时间显示全局剩余 `mm:ss`，Boss 出现后只显示 `Boss mm:ss`；塔生成顶部提示 `目标塔出现（x/8）` 显示 `TowerToastSeconds` 秒；控制面文字只消费视图数据（ADR-0031）。
- 刷怪入口是 `BP_WaveSpawner`。武器写成 `BP_WeaponBase` 的子类，投射物走统一的 `BP_Projectile`。敌人写成 `BP_EnemyBase` 的子类。角色差异只走数据，不复制整套角色蓝图。
- 游戏实例是持久对象，不是一堆全局函数。不要做成上帝类。
- 引擎内的资产路径和文件名只用英文、数字、下划线。
- 先借现成再造，省 token：动手前先盘点能复用的东西——虚幻引擎自带的模板、Starter Content、基础几何体与材质、内置插件，仓库里已有的原型、资产、蓝图和 `Tools/` 常驻脚本；能改造或复用就不要从零做，确实没有才新做。外部素材只用许可证允许的来源。
- 用最少动作做完：能脚本批量做的不手工重复点，已有常驻脚本能做的不要临时重写，只读需要的文件范围；同类流程沉淀进脚本或门禁，少让模型每轮现场编排。
- 模型 UV：Blender/glTF 预览与 UE 的 V 方向相反，UE 的 OBJ 导入器还会再翻一次 V（#135 玩家贴图上下颠倒的根因）。给 UE 准备 OBJ 时每个顶点只留一条 UV、面角 v 索引与 vt 索引相同，并预翻转 `vt.y=1-v`，让导入后的 UE UV 等于源 GLB 的 `(u,v)`。改导入脚本后跑 `python Tools/model_uv_check.py --glb <源.glb> --obj <prepared.obj>`；在线判据是 `round2_gate` 的「玩家模型UV与源GLB一致」，不一致或 V 翻转即 FAIL。不得用材质补亮、换色或自报标志掩盖 UV 错。
- 身体轴线：玩家模型视觉正面是本地 -Y（glTF 预览正面 +Z 经 #135 映射到 UE -Y），actor 前向是 +X。改朝向或换模型必须让 `round2_gate.body_facing_check` 与 `round2_check --phases bodyfacing` 通过：BodyMesh 世界旋转带 +90° Yaw 偏移；导弹与子弹方向、镰刀与水平速度按模型视觉正面比较，不能只验节点名或 actor yaw。
- 经验球只在玩家与球的水平距离不超过 50 厘米时入账（`GetHorizontalDistanceTo`，不用三维 `GetDistanceTo`；敌人 z=0、玩家 z=100 的竖直差不能挡住拾取），半径只读 `BP_GameConfig.GemPickupRadius`；不追玩家、不磁吸。入账立即加一次经验并原地播收缩、变亮、消失动画，时长读 `GemPickupAnimDuration`，暂停、选卡、结算、未开局由 `IsCombatBlocked` 冻结（ADR-0030/0033）。门禁 `xp_orb_check` 与 `round2_check --phases xpnatural` 必须跑自然掉落、走近、入账、升级链路。
- 塔血：TowerMaxHealth1..8 = 50/70/100/170/240/400/640/920，TowerBladeDamageScale1..8 = 0.057/0.041/0.033/0.030/0.025/0.020/0.020/0.020；满命中击杀 ≤10 秒、首塔 50 血按攻击力 5 约 10 发（ADR-0033）。塔必须有常显血条 BarHP + TxtHP（剩余/上限），掉血立即更新；门禁 `round2_gate.tower_healthbar_check` 与 `round2_check --phases towerbar`。不要恢复 30–45 秒目标。
- 塔提示：必须是顶部居中、不拦鼠标的方框（TowerToastBox Border，卡片同款圆角金边深底），内部 TxtTowerToast 字号 ≥30、粗体浅色高对比；5 秒、x/8、暂停/选卡冻结不变（ADR-0033）。门禁 `round2_gate.r6_137_ui_check` 与 `round2_check --phases toastui` 核真实 UMG 几何与文字不溢出。

- 工作区：开工先看 `git worktree list`；同分支已被 worktree 占用就复用，不另建。长门禁放后台 job 一次等足超时；后台编辑器与 PIE 只按 `Tools/UE_BACKGROUND.md` 跑，禁止弹出可见窗口。

## 五层保障

1. 架构约束：本文件、`docs/adr/`、`设计/架构骨架.md` 与 `设计/架构修订.md`。
2. 静态检查：编辑器保存时做数据校验（Validate on Save）。
3. 可重复脚本：每次改游戏后先跑静态 `python Tools/playcheck.py`（调用 `Tools/check_cleanup.py`，不要自动开停 PIE）。**改完还必须过验证门禁** `python Tools/verify_gate.py`（详见 `Tools/VERIFY_GATE.md`）。门禁在编辑器空闲且 MCP 已开时，可自动开停 PIE；这是用户批准的例外。用户正在试玩（IsPIERunning=True）时禁止抢局。脚本通过不等于用户验收通过。
4. 规则与文档：本文件、`模块记录.md`、`设计/`。
5. 人工目视复查：脚本通过后仍要人看过关键流程，不能把五层写成全过。不要把仅编译通过说成测试通过。

## 目录

| 目录 | 放什么 |
|---|---|
| `设计/` | 架构修订、架构骨架、配置数值、设计说明 |
| `Content/Game/` | 游戏蓝图与资产，按模块分子文件夹 |
| `Content/Tests/` | 可反复使用的测试关卡和测试蓝图 |
| `Tools/` | 可反复使用的脚本工具 |
| `docs/adr/` | 架构决策，一条一个文件，冲突以它为准 |
| `docs/agents/` | 协作技能的仓库级配置：议题在哪、标签怎么叫、领域文档怎么读 |
| `Config/` | 引擎配置，非必要不改 |

新建文件先找对应模块文件夹，没有合适的再新建子文件夹。不要把文件丢在根目录或 `Content/` 根下。

## Agent skills

### Issue tracker

权威位置是 GitHub Issues（`baiiii279/ue-big-fish-roguelike`），`.scratch/game-plan/issues/` 保留本地副本。见 `docs/agents/issue-tracker.md`。

### Triage labels

五类角色沿用默认词，写在票文件顶部的 `Status:` 行。见 `docs/agents/triage-labels.md`。

### Domain docs

单上下文。决策逐条记在 `docs/adr/`，冲突以它为准。见 `docs/agents/domain.md`。

## 每个文件夹一份 README.md

每个文件夹放一份 `README.md`，50 字左右说清这里放什么。新建文件夹时同时写，用途变了就改。

## 注释与模块记录

- 蓝图和脚本里少写注释，只在不看就看不懂的地方写一句。
- 模块记录写在根目录 `模块记录.md`，只到抽象层：每个模块或蓝图一行，约 10 字说明作用。
- 增、删、改、重命名模块后，同步更新 `模块记录.md`。

## 清理

- 每次任务结束前清理过期草稿、临时测试、废弃资产，大胆删，不留堆积。
- 删之前确认没被引用；蓝图资产用编辑器删除，让引擎处理引用。不要手改 uasset 二进制。
- 不从旧工程复制蓝图资产，以免带入 TestFunc 一类残留。

## 提交

- 未接到用户要求前，不 commit、不 push。
- `Saved/`、`Intermediate/`、`DerivedDataCache/`、`Binaries/` 是引擎生成的，不提交。
