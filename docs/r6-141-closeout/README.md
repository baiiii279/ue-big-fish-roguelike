# R6 #141 全量回归与收口（2026-12-23）

基线 `451d6b1`，分支 `r6/141-integration-closeout`。只改测试脚本与文档，不改玩法、资产和阈值。

结论：全量 `verify_gate` 仍未全绿，exit 1。41 条 FAIL 没有一条能归因到 R6 新增功能回归。其中 1 条是 #137 改文案后遗留的旧测试预期，已改测试；其余是隐藏 InViewport 缺 Slate、隐藏窗口节流、低帧测试竞态，以及用户停机时 MCP 被关闭。票保持未 done，未过与未验项照实留在下面。

## 本轮结果

| 步骤 | 结果 | 说明 |
| --- | --- | --- |
| `python Tools/playcheck.py` | PASS | 27 步，日志 `logs/playcheck.log` |
| `python Tools/round2_gate.py` | PASS | `ROUND2_STATIC PASS problems=0`，日志 `logs/round2_gate_static.log` |
| 在线玩家 UV `python Tools/player_uv_check.py` | PASS | `PLAYER_UV PASS samples=6000 raw=6000 flipped=45 unmatched=0 problems=0 remote=ok` |
| UV 离线正反例 | 符合预期 | `test_model_uv_check.py`/`test_player_uv_check.py` 全过；实文件预翻转 OBJ `MODEL_UV PASS`，未翻转 OBJ exit 1 报 3 条，V 翻转 6000 样本 exit 1 |
| 资产基线 `check_asset_hash.py verify` | PASS | checked=39，manifest `E6D84FF0…`；V7 离线清理检查 `V7_WHITE_DRAGON_OFFLINE PASS problems=0` |
| 全量 `verify_gate.py --tag r6141_final_unattended` | FAIL exit 1 | 00:10:21–00:35:21；playcheck PASS；verify_pie 246 PASS / 1 FAIL；round2_check 183 PASS / 36 FAIL（219）；sim_full_run INFRA；`GameConfig` 正式值核对因 MCP 已关未做 |
| `round2_check --phases basecards` 复跑 | FAIL | 首次点选 `clicked=True open=True Level 0→0`，隐藏窗口的 Slate /按键不可交付；没有继续花时间改点击注入 |
| 独立 `round2_check --phases perf` | FAIL | -Unattended 下 200 怪 16.3 FPS / 1% low 14.5，27 怪 16.4 FPS；更早不加 -Unattended 时两项都是 3.0 FPS |

最终 `verify_gate` 日志：`logs/verify_gate_full_unattended.log`（1567 行，exit 1）。round2_check 报告：`logs/round2_check_r6141_final_unattended_report.txt`。

## 41 条 FAIL 分类

| 类别 | 条数 | 内容与判读 |
| --- | --- | --- |
| 隐藏 InViewport 无 Slate/Preview | 28 | verify_pie 1：通关读不到 PIE 结算界面文本（未找到预览窗口）。round2_check：HUD 活文本/矩形 6；三选一每级 4 条 × 5 级 = 20；R5 失败结算文案与活文本一致 1。快照 window=None、rects=[]、live=[]，属环境读不到。 |
| XP 条/XPToNext 连带 | 2 | 同上的 Slate 点选失败使 Level 0→0，XP 没入账所以 BarXP 恒 1.0、XPToNext 恒 1。不是经验曲线回归。 |
| 性能 | 3 | 同屏 200 平均 29.6（<30）、1% low 18.6（<20）、常规密度 32.6（<60）。阈值未改。 |
| 过期测试预期（已修） | 1 | `吸血卡标题/文案` 仍查旧文本 `0.02`；#137/ADR-0031 的现文案是 `吸血 +2.0%/级，单次上限 1.0 点，每秒上限 1.0 点`。已把预期改成新文案。 |
| 低帧/隐藏窗口测试竞态 | 3 | 默认主弹吸血、默认冲击波同帧命中 3 只、upgradeaudit 读到失效 Actor。逐条见下。 |
| 用户停机时关编辑器导致 | 4 | `FAIL MCP 未监听`（sim_full_run exit 2 的 INFRA 行）、verify_pie / round2_check 两条汇总 FAIL、`GameConfig 正式值核对连不上 MCP`。 |

合计 28 + 2 + 3 + 1 + 3 + 4 = 41。不含 `INFRA sim_full_run` 等非 FAIL 前缀行。

### 三条低帧竞态

- 默认主弹吸血：观察目标的 Health 保持 100.0，同时 GameMode.Health 每发涨 0.04（2 伤害 × 0.02），说明主弹吸血确实生效，是测试选中的观察目标没有掉血。同样签名在 r6-134 的 2026-12-21 报告里已存在（`round2_check_r6134_20261221-191452_report.txt`），r6-133 同时段通过（首击 2.00 / 回血 0.04）。不是 R6 回归。
- 默认冲击波同帧命中 3 只：首个 burst 只采到一只（`[25.0, 0.0, 0.0]`，heal 0.92），下一次 burst 为 `[25.0, 25.0, 25.0]`、heal 1.0。同阶段的 AoE 每秒上限、单次上限 1.0、过量伤害 0.8/0.8/0.4 均 PASS。属低帧采样/摆放竞态，不是回血公式回归。
- upgradeaudit 异常：多重射击已 PASS 后报 `BP_Enemy_Normal_C_33 is not valid Actor for property 'actor'`。该阶段把敌人血量设为 1.0，`find_actors` 拿到引用后敌人在 `set_actor_transform` 前已死亡。已给停放/健康读取加失效 Actor 跳过保护；这次异常让 round2_check 默认阶段在此终止，后续 16 个阶段本轮未跑。

### 性能判读

`-WindowStyle Hidden` 的编辑器不在前台时，`UEditorEngine::ShouldThrottleCPUUsage()` 为真，`GetMaxTickRate` 返回 3.0 FPS。CDO 读回 `bThrottleCPUWhenNotForeground=False`、`Slate.bAllowThrottling=False` 仍节流，因为 `AreAllWindowsHidden()` 也为真。加 `-Unattended` 后 `FApp::IsUnattended()` 让该函数直接返回 false，FPS 升到 16–33，但 0.5 秒帧序列仍是 56/0 交替（`[0.0, 58.0, 0.0, 55.9, …]`），不能当可信的实时性能读数。隐藏窗口模式下的 perf 结论：未通过，不可作为用户机性能验收。

## 本轮改动

- `Tools/round2_check.py`：吸血卡文案预期改为 `吸血 +2.0%/级`、`单次上限 1.0 点`、`每秒上限 1.0 点`；`_bc_park_enemies`、`_bc_park_gems`、`_bc_full_enemies` 遇到 `not valid Actor` 的失效引用时跳过。
- 试过给 `_bc_pick` 加点选重试并打印 clicked，`clicked=True open=True Level 0→0` 说明按键没有交付，已还原；未留在 diff。
- 文档：本报告、`Tools/VERIFY_GATE.md` 追加 #141 记录、根 `README.md` 与 `模块记录.md` 同步、ADR-0032 标题编号从 0031 改成 0032。

## 未验与未跑，保持未勾选

- 全量 `verify_gate` 未 PASS；隐藏 InViewport 的 Slate 活文本/矩形 28 条及 XP 连带 2 条无法在本环境验收；性能 3 条未过。
- round2_check 在 upgradeaudit 异常处终止，以下 16 个默认阶段本轮未跑：shockwavefx、weaponmodels、art89、art91、pause、hitfx、whitedragon、playermodel、tower、eighttowers、towerhp、towerhpblade、timeline、gptskills、xp、ui137。`Tools/VERIFY_GATE.md` 中 #137/#138 的逐阶段记录可作背景，不能代替本轮结果。
- sim_full_run 短整局本轮 INFRA：用户在 00:35 喊停后按指示关编辑器，sim_full_run 启动时 MCP 已不在；本轮没有短整局 PASS 证据。
- 没有跑默认配置的 15 分钟实时全程；只用 `TIMELINE_COUNTDOWN cfg=720.0/180.0 … 问题=0` 静态核对与 `test_balance_model` 119 PASS/0 FAIL 作为配置/模型证据。默认 15 分钟通关、12:00 Boss 倒计时在真实流程中的验收仍待有可见窗口时补跑。
- 用户目视：已确认大肥鱼 R6 候选 `e500988`（2026-12-21）及修后上色实机图（2026-12-22），鲸尾刃与小鲸鱼弹也在清理前确认过。仍待用户确认：V7 白龙的三小怪与 Boss 实机观感、经验球外观与吸取动画、三选一卡面/HUD/倒计时/塔提示的带 Slate 截图、围栏观感与手感。
- 旧票归属：#128 的 Grok/GLM 外观与状态需求由 #133/ADR-0028 删除，GPT R5 外观由 #134 换成 V7；#130 的回归项并入 #141，仍未完成的默认实时流程、Boss 战帧时间/显存、人工试玩保留在 #141/#130；#111 是父票跟踪。旧 8 波/GLM 时间轴等与新规范冲突的条款由 ADR-0028 取代，45 秒首塔、75 秒一座共 8 座、12:00 GPT、180 秒倒计时保留。

## 资产与配置计数

- 唯一白龙目录：`Content/Game/Characters/GPT_Q_Bailong_V7/`（SM、材质、3 张贴图共 5 件）。Grok/GLM 资产与配置字段已移除（`PASS Grok/GLM 已整块移除`）；旧大肥鱼、旧白龙、旧武器已删，离线清理检查通过。
- `FORMAL_CFG` 179 项 + `FORMAL_CLASS_CFG` 3 项 = 182 项，成员集合核对 PASS 182 项。
- `TowerToastSeconds = 5.0`；`TowerMaxHealth1..8 = 100 / 140 / 230 / 350 / 560 / 880 / 1400 / 2150`；`TowerBladeDamageScale1..8 = 0.027 / 0.020 / 0.016 / 0.014 / 0.013 / 0.0115 / 0.011 / 0.0105`。`formal_defaults.py` 与在线 `round2_gate` 静态核对一致。

## 证据索引

- `logs/verify_gate_full_unattended.log`：最终全量门禁。
- `logs/round2_check_r6141_final_unattended_report.txt`：round2_check 219 条结果（183 PASS / 36 FAIL）与摘记。
- `logs/round2_gate_static.log`：在线静态 92 行、`ROUND2_STATIC PASS problems=0`、`PLAYER_UV PASS samples=6000`。
- `logs/player_uv_online.log`、`logs/model_uv_real_fixed.log`、`logs/model_uv_real_unflipped.log`、`logs/player_uv_vflipped_real.log`、`logs/test_model_uv_check.log`、`logs/test_player_uv_check.log`：UV 门禁及红绿。
- `logs/playcheck.log`、`logs/playcheck_after_edits.log`（测试改动后复跑，27 步 PASS）、`logs/asset_baseline_verify.log`、`logs/v7_offline.log`、`logs/round2_check_perf_unattended.log`。
- `logs/verify_gate_aborted_3fps_throttled.log`：第一次因 3.0 FPS 节流而中止的 verify_gate。
- `logs/recheck_basecards4_report.txt`：`clicked=True open=True Level 0→0` 的隐藏窗口点击失败证据。

截图：本轮没有新增带 Slate 的用户确认截图。已有的视觉证据仍见 `docs/r6-136-whale-preview/screenshots/`、`docs/r6-136-cleanup/screenshots/` 与 `docs/r6-135-dafeiyu-import.md`。
