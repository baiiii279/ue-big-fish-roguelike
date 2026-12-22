# Tools

可反复使用的脚本工具。一次性脚本用完就删。

## 换机器第一件事

```
powershell -NoProfile -ExecutionPolicy Bypass -File Tools/setup_hooks.ps1
```

`core.hooksPath` 是本机 git 配置，不进版本库。不跑这一行，`.githooks/` 里的钩子在盘上却在睡：文件都在、看着像拦着，实际提交和推送都绕过去。脚本会写入 `core.hooksPath=.githooks`、确认两个钩子文件存在、打印结果；不在 git 仓库里直接 exit 1。重复跑没有副作用。

## 路径扫描口径

工程目录改过一次名（`D:/项目管理/ue课设-新` → `D:/Projects/BigFishRoguelike`）。扫残留旧路径时先看这个路径指向谁：

- 指向本仓库迁移前的自己，是残留，要改。
- 指向另一个老工程（例如「不从旧工程 `D:/项目管理/ue课设` 复制 uasset」这句里的路径），是在说别的事，不许改。
- `Tools/out/` 下的历史运行日志不改。`cwd=` 记录的是当时真实的目录，改了就成伪造证据。

判断方法就一条：这句话是在描述本仓库的位置，还是在描述另一个目录。

## 验证门禁总入口（改完必须过）

从仓库根目录：

```
python Tools/verify_gate.py
```

这是用户批准的「可自动开停 PIE」例外，详见 `Tools/VERIFY_GATE.md`。

适用条件：

- 编辑器已打开，MCP 已 `ModelContextProtocol.StartServer 8000`
- 用户没在试玩（`IsPIERunning=False`）；否则立即退出，不抢局
- 同一时间只许一个人跑门禁：三个入口共用 `Tools/out/.gate.lock`，抢不到锁打印持有者并 exit 2，不跑子步骤也不写证据；持有者 pid 已消失时接管陈旧锁并写明
- 探针不许往 `Content/` 里丢：非 UE 包会被资产注册表判 unloadable，日志刷 Error，把日志判据弄红。要造漂移用 `Content/` 外的文件
- 强制读会话日志：`<ROOT>/Saved/Logs/<project>.log`（本机当前 `D:/Projects/BigFishRoguelike-wt/86/Saved/Logs/BigFishRoguelike.log`），可用 `UE_VERIFY_SESSION_LOG` 覆盖整个路径；只认这一条，不扫 AppData，不做多候选挑选
- 改名或换机器后，先用新名字开一次编辑器造出这份日志。日志名由 `session_log.py` 从 `*.uproject` 现取；缺失、不增长、路径不对、被轮转/截断都判 FAIL（INFRA，仅当日志是唯一失败项时子脚本 exit 2）——日志缺失的红不是资产问题
- 日志规则自测：`python Tools/test_session_log.py`（`playcheck.py` 第 2 步自动跑），覆盖强制路径/覆盖/缺失/不增长/轮转/窗口外/多基线/错误计数
- 六类基础成长卡静态自检：`python Tools/test_base_growth_cards.py`（`playcheck.py` 第 3 步自动跑），覆盖攻速/弹速/吸血公式、上限、实际伤害入口、显式本局计数与配置字段
- 目标塔静态自检：`python Tools/test_tower_loop.py`（`playcheck.py` 第 10 步自动跑），覆盖塔字段对账、塔类独立性与门控、统一伤害乘区、六类塔 Buff、三张不同抽取、普通 4 号卡显式等级与八塔时间线
- Editor 脚本静态自检：`python Tools/test_editor_121_script.py`（`playcheck.py` 第 11 步自动跑），覆盖默认 dry-run、显式执行参数、图规划纯函数与备份/校验契约；脚本说明见 `Tools/EDITOR_121_TARGET_TOWER.md`
- 八塔与小地图方向离线自检：`python Tools/test_eight_towers.py`（`playcheck.py` 第 12 步自动跑），覆盖 8 个时刻、放置约束、清场不奖励、HUD 格式、Tower 标记与相机投影方向；找到 MSVC 时直接编译 `Tools/offline/` 的两个纯函数测试
- `minimap_check.py --red-cases` 保留旧世界轴公式、N 标签、缺 Tower 等造红样例；`test_eight_towers.py` 也会跑这组静态红绿样例
- #122 运行期：八塔/清场/HUD 进默认阶段 `round2_check.py --phases eighttowers`（约 70 秒，4 场 PIE）；小地图塔标记与相机投影用 `minimap_pie_check.py --only tower --skip-perf`（可重复，需专用本地 MCP 端口）
- 实时帧采样自检：`python Tools/test_rt_perf.py`（`playcheck.py` 第 13 步自动跑），覆盖 C++ 日志分块解析、p50/p95/p99/最大尖峰/平均 FPS/有效时长统计和 120 秒门槛
- 测完恢复正式默认（导弹 20/1800，敌人 100/200，刷怪五档 0.8/1/30、0.65/2/80、0.55/3/150、0.5/4/150、0.5/4/200，Contact 5/0.5/160，PlayerMaxHealth 100，BaseXPToLevel 10，EnemyXP 1）
- 不要加 EnemyCap；不要用 RunDuration 结局

**脚本通过 ≠ 用户验收通过。** 手感 / 镜头 / 美术仍归用户看。

三个入口的 MCP 探测统一走 `mcp_ue.py` 的 `probe_mcp`，探不通 exit 2，不写报告。`verify_gate.py`、`verify_pie.py`、`sim_full_run.py` 都在打开报告文件之前调它，日志里会打 `PROBE OK` 或 `PROBE CLOSED`。`Tools/out/` 下两份报告只在本次运行全部通过时才更新，失败、忙、连不上都只留在临时证据目录。

这条防呆有可复跑的测试：

```
python Tools/test_gate_guard.py
```

它在 MCP 未监听时依次跑三个入口，断言每个都 exit 2、两份证据文件的 sha256 与 mtime 一个字节没动，并拿跑前放到仓库外的备份做独立哈希核对。探到 8000 在听时打 SKIP 并退出 0，不为了测试打断编辑器。

门禁内部会跑：

1. `playcheck.py`（静态，不开停 PIE）
2. `verify_pie.py --short`（空闲时开停 PIE + 强制日志）
3. `sim_full_run.py`（短整局：结算文案、回菜单、再开、恢复默认）

### 两套门禁，各管一段

`verify_gate.py` 是**每轮门禁**：改完游戏就跑，管 playcheck、PIE 短跑、短整局、资产零漂移。

`check_asset_hash.py verify` 是**收工门禁**：编辑器关闭后验资产字节是否回到基线。它不在 `verify_gate` 里，所以 `verify_gate` 全绿不代表字节对，跑一次门禁也看不出字节偏没偏。

当前状态（2026-12-19，#86）：`check_asset_hash verify` 在重录后 PASS。旧基线（2026-12-17 录制，`sha256=3920EDF6…F73A0A5F`，139399 字节）因 #85 把 `PlayerMoveSpeed` 正式改成 500 而字节不同，当前 `sha256=1C42CD0E01B6B473F824E3398311E102131759CF2AB12DB7D3591BB52E01E430`（同为 139399 字节）。在最终全量 `verify_gate` PASS 且编辑器关闭后，按「编辑器关闭 + 资产处于正式默认 + 一轮门禁全绿」规则执行 `record --force` → `backup` → `verify`，范围只保留默认的 `BP_GameConfig.uasset`，不纳入 #88–#91 新美术资产；新 manifest `7FB0B4657EB5D827F3E729806F38C17A3B3A37DDA18F316B84FD325D9DB755DF`，备份同步到新字节。过程见 `Tools/out/art-20261219/asset_baseline_rerecord_86_20261219-180259.log` 与 `Tools/VERIFY_GATE.md` 的 #86 节。旧基线和旧备份仍在 git 历史，不是静默忽略。

### 资产零漂移的盲区

`verify_gate` 的资产零漂移检查只比 sha256 与字节数，它抓得到「字节变了」，抓不到「变了什么」。17:59 那次 `GI_GameInstance.uasset` 从 534212 掉到 527135，漂移检查只能报「变了」；节点层到底动了哪几个、连线有没有接错，只能靠读图工具，而读图工具（`read_graph_dsl`、`find_nodes`）在这台机器上对多个图返回空。读图不修好之前，漂移检查只能证明「没被偷偷改尺寸」，证明不了「改动是对的」。

2026-12-13 补了两条硬检查：`GameConfig` 成员集合必须恰好等于 `FORMAL_CFG`（多一少一都 FAIL），改动蓝图逐个 `compile_blueprint`。前者堵「多出来的成员被还原抹掉、连线还指着它」，后者堵「字节为 0 漂移但编译不过」。详见 `Tools/VERIFY_GATE.md`。

2026-12-17 补 `weapon_choice_check`：静态核开局自选武器（主菜单二选一接线、只有开始按钮进局、`FireOpeningShot` 由 `UsesOpeningProjectile` 门控、伤害升级按武器分叉、菜单回显）。`verify_pie.py` 的环绕刃段按 `StartWeaponId` 分叉，导弹局只核刃数量为 0。

同日补 `quality_card_check`：静态核三选一质变卡（`BeginLevelUp` 调 `FillUpgradeOptions` 且保住按武器分伤害步长、`PickOption` 三支各调 `ApplyUpgradeOption`、`FireOpeningShot` 用 `GetOpeningShotOffsets` 循环加 `GetOpeningShotDirection` 分角）。卡池权重与每级效果由正式默认核对。运行期只做 CDO 前置覆盖的 A/B 齐射对照，升级面板要点按钮，仍需人工试玩确认。

同日补 `upgrade_skill_check`：静态核升级技能（`BP_GameMode` 五项本局状态、`TryFireShockwave` 在 EventTick 链上、裂变弹 `TakeHit→SpawnSplitMissiles→DestroyActor` 且 `Source` 接 Self、主弹 CDO `bCanSplit`、C++ 四条技能权重且 `ApplyBladeOrbit(` 至少 3 处）。细节与造红验法见 `Tools/VERIFY_GATE.md`。

排障：曾经在一次编辑器会话里，Slate 点击与资产注册表同时整体失灵（磁盘资产正常），关掉编辑器按原参数重开即恢复。遇到「工具找不到东西但磁盘上都在」先重启编辑器，别改资产也别改判据。

## 静态总入口（不自动开停 PIE）

```
python Tools/playcheck.py
```

`playcheck.py` 会调用 `Tools/check_cleanup.py`、`test_base_growth_cards.py`、`shockwave_fx_check.py`、`upgrade_audit_check.py` 与两者自测。没有 PIE 时不做运行时抽样，不算失败。

窗口和键鼠交互只用本地 computer-use 插件。禁止在仓库脚本里自写 Win32 窗口、鼠标或键盘注入（ShowWindow、PostMessage、SendInput 等）；`playcheck.py` 的第 2、3 步会拦截这类代码。

## 核心循环测试（票 05/06/08/09 落地后）

不自动开停 PIE，不抢用户编辑器：

```
python Tools/core_loop_tests.py
python Tools/core_loop_tests.py --layer config
python Tools/core_loop_tests.py --layer graph
python Tools/core_loop_tests.py --layer runtime
```

- `config`：直播 `BP_GameConfig` / WaveSpawner CDO 正式默认
- `graph`：PickOption 扣 XP、GateMode、宝石 Tick 距离 B=200、DummyEnemy 接触伤
- `runtime`：仅当编辑器里已有 PIE 时抽样；没有 PIE 则 SKIP（不算失败）

需要 MCP `http://127.0.0.1:8000/mcp`，编辑器保持打开。

## 资产字节基线（还原默认值的证据）

```
python Tools/check_asset_hash.py record --force    # 只有要挪动还原基线时才用
python Tools/check_asset_hash.py backup           # 实验前把整份资产钉进 Tools/out/backup
python Tools/check_asset_hash.py restore          # 实验后拷回并立刻比对
python Tools/check_asset_hash.py verify           # 只读比对
```

还原判据分两段，各自在能生效的时候生效。

**第一段，实验期间（编辑器开着，每轮都验）**：`get_properties` 读回 `OpeningProjectileDamage=20`、`SpawnInterval1=1.5`，与 `formal_defaults.py` 一致；资产在编辑器里不 dirty。

**第二段，收工后（关掉编辑器，整轮做一次）**：`restore` 或 `git checkout --` 把字节弄回去，`verify` exit 0、磁盘回到 `0D85EEAF…`、`git status` 干净。

为什么拆两段：UnrealEditor 独占 asset 文件，编辑器开着时 `restore` 报 `WinError 32`、`git checkout` 报 `unlink Invalid argument`，文件级还原物理上做不到。拿它当每轮的判据，每轮都会红，红了就没人看了。

只做完第一段只能说「运行时值已恢复，字节未验」，不许写「已恢复」。两段都完成才算全程恢复正式默认。

为什么第一段不靠字节：编辑器保存重编后字节必变，改回原值也回不到原字节。为什么第二段还要字节：CDO 读数是被验证对象自己报数，中间有没有别的改动看不出来，所以字节仍是硬证据，只是它只在编辑器关闭时才拿得到。

- `cdo_fields` 只记录不判定：MCP 起来后把读到的 CDO 值写进基线当旁证，不参与 exit code。`record --force` 会沿用旧值并打 `NOTE kept cdo_fields: …`，免得有人塞过假值还静默传下去
- `mtime` 只记录不判定：改文件时间戳不会触发 FAIL，别当成校验项

`record` 不带 `--force` 遇到已有基线会拒绝，并打印将被覆盖的旧 sha256 和 size；带 `--force` 覆盖不自洽的基线时先打 `FAIL baseline tampered` 留痕。`verify` 只读不写，并且当基线里有条目本次没被检查时报 FAIL，不让检查范围悄悄缩小。摘要覆盖 `sha256`、`size_bytes`、`backup_path`、`backup_sha256`、`cdo_fields`，改任何一个都能抓到。基线文件带 BOM 也能读。

`restore` 只认 `Tools/out/backup/` 内的备份，备份文件被改或缺失都拒绝拷回。

默认只查 `Content/Game/Data/BP_GameConfig.uasset`，用 `--asset 相对路径` 可追加。

`check_cleanup.py` 的 KEY_CHECKS 读的是 `设计/GameConfig数值.json`，只证明旧 json 没被动，证明不了蓝图 CDO 已恢复；`OpeningProjectileDamage` 和 `SpawnInterval1` 不在它的检查范围。还原证据看这套基线，不看 playcheck 全绿。

## 单独可跑

```
python Tools/verify_pie.py --short
python Tools/sim_full_run.py --tag gate --wall 90
python Tools/check_upgrade_wiring.py
python Tools/shockwave_fx_check.py
python Tools/test_shockwave_fx_check.py
python Tools/upgrade_audit_check.py
python Tools/test_upgrade_audit_check.py
python Tools/gpt_skill_check.py
python Tools/enemy_attack_pose_check.py
python Tools/test_enemy_attack_pose.py
python Tools/v7_white_dragon_check.py --offline
python Tools/test_v7_white_dragon_check.py
python Tools/apply_134_v7_white_dragon.py --help
python Tools/probe_levelup_cap.py 3 capformal
python Tools/art89_lighting.py --tag after --evidence-dir Tools/out/art-20261219
python Tools/art89_lighting.py --prefix art90 --tag after --evidence-dir Tools/out/art-20261219
```

`check_upgrade_wiring.py` 只读静态核升级链：各图节点数、UCS 三个 SUpgradeOption 的接线、闸门引脚、BeginLevelUp 有无写死字面量、资产字节。`gpt_skill_check.py` 只读源码核 #123 GPT 技能契约：25 个配置字段反射、门控先于状态推进、弱引用状态表、狂暴锁存、冲锋单次命中、召唤上限、敌弹门控与预警事件接口；不替代 PIE。`setup_123_gpt_skills.py` 是 #123 编辑器阶段 MCP 脚本，默认 dry-run 不连接 UE；`--self-check` 与 `--emit-defaults` 纯离线，只有 `--execute --mcp-url <本工作树专用端口>` 才连接。阶段 config/meshes/projectile/warning/class_refs/verify；3 个字段用 UObject 对象引用，默认值是 CDO 对象，避免 Actor 类型 CDO 不可写；save_assets/is_dirty 只收包路径。预警事件图由 `editor_123_warning_graph.py` 用 Switch on Enum 接好；它在编译保存警告蓝图后会重新把 `GptWarningActorClass` 绑定到当前 CDO 并保存 `BP_GameConfig`，避免旧 CDO 引用重启后变 None（setup 脚本的事件图阶段仍会输出 PENDING，不把它当完成）。`gpt_skill_pie.py` 已接进 round2_check 的 gptskills 阶段并加入默认 phases，`gpt_skill_gate.py` 已接进 round2_gate 的 25 字段检查，`gen_123_gpt_skill_meshes.py` 生成 SM_GptSkillFan/SM_GptSkillLane 的 OBJ 源，`test_123_gpt_skills.py` 是这些离线契约的自检。隐藏内嵌视口下 Slate Snapshot 为空，gptskills 用 MCP 状态读数；暂停仍走 `_timeline_toggle_pause` 的 PressKey P。`probe_levelup_cap.py CAP TAG` 要 MCP 在线，借 `MaxUpgradeLevel=CAP`（CAP 给 0 用正式值）跑一局 PIE，逐级点升级、记 `OPT`/`ALL` 组件数、封顶后 post-cap 8 秒，快照写 `Tools/out/_tmp_probe_cap_%s_*.txt`（临时件，已 ignore）。

`round2_check.py --phases upgradeaudit,shockwavefx,basecards` 承接 #120：真实三选一验证 0–12 号逐卡、扩散门槛、攻速与吸血饱和退出、吸血上限，以及冲击波四槽环池的寿命/峰值/暂停冻结/范围伤害。需要按工作树专用端口设置 `UE_MCP_URL`，不要连用户编辑器。

`enemy_attack_pose_check.py` 只读源码核 #128 攻击姿态接线：GPT 前摇/冲锋/收招按技能状态同步，攻击层不写缩放或材质。`test_enemy_attack_pose.py` 用本机 C++ 编译器把纯函数求值器编成临时可执行文件并跑断点、峰值和曲线测试，不启动引擎。`docs/r5-128-pie-screenshot-perf-checklist.md` 是 #128 的历史清单；它的 R5 资产、导入脚本与只读门禁已在 #134 删除，来源与许可文字档案见 `docs/r5-128-gpt-model-license-and-import.md` 与 `设计/美术/Q版AI娘/3D/白龙文字档案/`。

#134 V7 白龙：`v7_white_dragon_check.py` 是只读门禁，`--offline` 核盘上只剩 V7 资产与源 GLB、旧 R5/Hunyuan 二进制和专用脚本已删、来源/许可文字档案仍在；在线必须显式 `--mcp-url`，核三小怪与 GPT 只继承 `BP_EnemyBase` 的共用 V7 Body、无独立 Body 副本、GPT `BodyScale=1.25` 放大到约 225cm、InitAnimParams 的 MakeVector→SetRelativeScale3D 接线、旧包在编辑器里不存在。已接进 `verify_gate` 默认统计与 `playcheck` 第 18/19 步；`round2_check` 默认新增 `whitedragon` PIE 阶段读四类活体 BodyMesh 的网格、材质、缩放、世界高、动画与 GPT 血条挂点。`apply_134_v7_white_dragon.py` 默认 dry-run；只有 `--apply --mcp-url <专用后台编辑器 MCP>` 才改蓝图/删旧资产。2026-12-21 已在 8134 应用并在合并 #133 后重放：在线 V7 检查 PASS，`whitedragon` PIE 15/15，playcheck PASS；截图证据见 `Tools/out/r6_134_screenshots/`（隐藏窗口可 CaptureViewport 取图，Slate 活文本仍读不到，人工目视未验）。`test_v7_white_dragon_check.py` 用临时目录与内存假 MCP 覆盖旧资产、旧引用、独立 Body、高度/缩放、材质槽、接线与文字档案缺失等负例。

`glb_to_obj.py` 把外部 GLB 转成 UE 能导的 OBJ：

```
python Tools/glb_to_obj.py 设计/美术/Q版AI娘/3D/R6_Dafeiyu_Q_Candidate/candidate/dafeiyu_q_r6_candidate_180cm.glb OUT_DIR
```

一个 GLB 配一个输出目录，可给多组。顶点按 `x*100 / -z*100 / y*100` 换成 UE 坐标系（GLB 是 Y 朝上、UE 是 Z 朝上），材质名取文件名加 `_mat`，贴图另存 `<名>_basecolor.jpg`，同时写 `.mtl`。末尾打印 `模型高` 与 `缩放 = 180/模型高`，这个缩放就是换外观时 `RelativeScale3D` 要填的值。实测与手写转换结果字节一致。

`model_uv_check.py` 核 glTF 源 GLB 与给 UE 的 OBJ 的 UV 约定：`vt.y` 应已预翻转成 `1-v`，且面角 v/vt 同索引；读实际文件，不相信 `prepare.json` 自报字段。`test_model_uv_check.py` 覆盖正反例，`playcheck` 第 24/25 步；`player_uv_check.py` 是 `round2_gate` 在线项的校验器，`ue_player_uv_extract.py` 在已打开的编辑器里用 `StaticMeshDescription` 采玩家 LOD0 UV 写 `Tools/out/r6_model_uv/ue_uv_sample.json`。规则与造红见 `Tools/VERIFY_GATE.md` 的 #135 UV 判据。

旧工程的 `verify_pie.py` / `sim_full_run.py` / `sim_probe.py` 只作模式参考；本工程已按新资产路径自备对应脚本，不改旧工程文件。

#89 光照与玩家圆影：`Tools/art89_lighting.py` 抓含 Slate HUD 的 PIE Preview 窗口图（GPT 提前出场、普通刷怪关闭、PropsLease 还原）并计算裁掉标题栏后的平均亮度与过曝比例；`--prefix` 可改证据名前缀（默认 art89，#90 用 art90）。`round2_gate.lighting_check()` 做静态核对，`round2_check.py --phases art89` 做运行期核对。判据与证据见 `Tools/VERIFY_GATE.md`。

#90 草地贴图材质：`round2_gate.grass_check()` 核 L_Arena Floor 指向 `M_Grass_LowPoly`，材质图有 `T_Grass_Diff`/`T_Grass_Normal` 采样、UV 48 高频与 UV 4 低频 Lerp（Alpha 0.30）、低饱和、法线 `SAMPLERTYPE_Normal` 接 MP_Normal、Roughness 0.85。判据、造红和 PIE 读数见 `Tools/VERIFY_GATE.md`。

#91 地标、围墙外观与镜头反馈：`round2_gate.decor_check()` 读 `L_Arena` 的 `BP_ArenaDecor`、`BP_ArenaWallSkin`、`BP_ArenaFeedback` 与 `BP_PlayerCharacter` 模板，检查 8 种 HISM/106 实例计数、中心 300 避让、大件最近邻 800–1500、无 Enemy 标签、NoCollision、CastShadow=false、受光材质、160 段四面木栅、四墙碰撞代理、CameraLag/前瞻/前倾/尘圈参数和尘圈材质图。不要直接改 `Content/` 资产来跑造红；用 MCP 内存改后还原，记录在 `Tools/VERIFY_GATE.md`。

`round2_check.py --phases art91 --evidence-dir Tools/out/art-20261219` 在 PIE 下让玩家移动，读引擎 `ProjectWorldLocationToScreen` 的玩家屏幕偏移、相机俯角、前瞻最大值、BodyMesh 实际前倾、尘圈出现间隔/寿命，并把带 Slate 层的 PIE Preview 截图、Slate 快照、指标 JSON 与摘要按 `art91_after_<时间戳>*` 落盘。`--phases perf` 仍复用原 #74 性能阶段，阈值未改。

#140 围栏收进边界：`round2_gate.walls_check/decor_check` 用 `StaticMeshTools.get_bounds(SM_Fence_Simple)` 与 HISM `perInstanceSMData` 矩阵求每段世界 AABB，核 160 段几何全在 ±4000 内、四面各 40、外沿贴 ±4000、沿墙连续无缺口、间距 200。`round2_check.py --phases walls` 在 PIE 复核同一几何；默认阶段 `fence` 在四角截图并核亮度/过曝（可见窗口抓带 Slate HUD 的 Preview 图，隐藏 InViewport 退到 CaptureViewport）。离线自检 `Tools/test_fence_gate.py` 在 `playcheck.py` 第 20 步。证据与造红见 `Tools/VERIFY_GATE.md`。

## 改版 5 数值模型（#112）

不依赖编辑器的离线模型，作为塔、Boss、基础战斗和升级曲线的统一校准依据。

- `balance_r5.json`：改版 5 初版参数基线（与 `BP_GameConfig` 字段同名）、统一操作模型、升级路线、塔 Buff 优先级和自检目标。数值尚未写回正式配置时，模型用 `FORMAL_CFG` 叠加本文件的 `config`；末尾“与正式配置的差异”列出待同步字段。#114 已同步基础战斗 13 项（玩家/接触/无敌/射击间隔/子弹/三种杂兵）到 `BP_GameConfig` 与 `FORMAL_CFG`，其余字段仍待 #117/#118/#119 等票同步。
- `balance_model.py`：确定性聚合模拟。`simulate()` 从正式配置、塔完成数、升级路线、随机种子推算 Boss 击杀耗时、余量、累计承伤、等级与 XP 曲线、强 Buff 抽取，并可切 `weapon="missile"|"blade"`；`sweep()` 做种子扫描；`xp_to_next()`、`tower_spawn_times()`、`tower_arrival_states()`、`load_config()` 供后续票直接引用。
- `test_balance_model.py`：自检。覆盖 4/8 在 3 分钟内击杀且余量至少 30 秒、3/8 及更少不能通关、20 个种子稳健性、经验严格递增、相同输入同结果、样例报告可逐字重算、攻速/弹速/吸血曲线与正式配置对账；#138 起再核按座次塔血量递增、导弹路线八塔 30–45 秒，镰刀路线数字照实打印并标 UNMET。
- `test_base_growth_cards.py`：离线静态与规则自检。覆盖攻速 19 次触底、弹速加值、吸血单次/每秒上限与 AoE 封顶、0-2/10-12 显式本局计数、实际伤害入口和卡池配置读取。
- `test_tower_loop.py`：离线静态与规则自检。覆盖塔基线字段、塔 Buff 公式、目标塔门控与统计隔离、奖励复用与三张不同、普通 4 号卡等级隔离、八塔时间线边界。
- `editor_121_target_tower.py`：Editor MCP 脚本，默认 dry-run 不连接；`--execute` 才写 `BP_GameConfig`、`BP_TargetTower` 与 `BP_GameMode.TowerClassTemplate`，`--graphs` 才尝试 PickOption/BeginTowerReward 图接线草案。执行前备份到 `Tools/out/`，写入后读回校验。
- `test_editor_121_script.py`：Editor 脚本离线自检，不连接 MCP/UE。
- `test_eight_towers.py`：离线静态与规则自检。覆盖八塔时刻字段、固定种子位置约束、清场不奖励、HUD 格式合同、Tower 小地图标记、相机投影方向及旧公式造红。
- `balance_r5_report.md`：样例报告，无运行时间，可重算。

```
python Tools/test_balance_model.py
python Tools/balance_model.py report
python Tools/balance_model.py case --towers 4 --seed 112
python Tools/balance_model.py sweep --towers 3 --seeds 20
```

后续数值改动（#114/#117/#118/#119/#121/#123/#130）的顺序：把 `balance_r5.json` 的 `config` 同步到 `BP_GameConfig` 与 `Tools/formal_defaults.py`，再重跑自检并执行 `python Tools/balance_model.py report`。若同步后数值或操作假设改变，先更新基线再重算，不要手改样例报告。模型只覆盖默认导弹武器；镰刀、质变卡和具体走位未纳入，结果必须与后续 PIE 抽样一起作为证据。

## 改版 6 目标塔按座次血量（#138）

- `BP_GameConfig` 用 `TowerMaxHealth1..8`（100/140/230/350/560/880/1400/2150）取代单一 `TowerMaxHealth=60`；`ABigFishTargetTower::InitializeTower` 只生效一次，生成后不回血。
- 塔受环绕刃伤害用 `TowerBladeDamageScale1..8`（0.027/0.020/0.016/0.014/0.013/0.0115/0.011/0.0105）逐座修正：`DealBladeDamage` 只对 `ABigFishTargetTower` 按 `TowerIndex+1` 读字段乘伤害，再进 `DealPlayerDamage`；导弹、冲击波、环绕刃打普通怪与 Boss 不经过它。模型删掉 `blade_tower_share` 低命中率假设，改为满命中输出 × 座次系数。
- `balance_model.py`：`simulate(weapon="missile"|"blade")`；`tower_arrival_states()` 输出到达时等级、卡、塔 Buff 与预期击杀时间；报告列出两条路线八座塔数字与塔受刃倍率。导弹 35.75–39.25 秒、镰刀 34.5–39.25 秒，两条路线都落在 30–45 秒；导弹数值不动。
- `editor_138_tower_health.py`：默认 dry-run；`--execute` 用 Editor MCP（专用本地端口）删 `TowerMaxHealth`（若在）、补 8 个塔血量与 8 个塔受刃系数 float、写正式值、编译、保存并读回。执行前备份到 `Tools/out/r6-138-backup-*`。
- `round2_check.py --phases towerhp`：导弹 PIE 抽样，注入模型到达状态，量满命中击杀时间与模型单目标时间（预期击杀时间×0.9×0.6）比对；`TOWERHP_SEATS=0,3,7` 选座次。`--phases towerhpblade`：镰刀 PIE 抽样，注入刃数/刃伤/命中间隔/塔伤害层数，玩家与塔重合站位使每把刃每个命中间隔都命中塔，量满命中击杀并与模型预期比对；`TOWERHP_BLADE_SEATS=0,1` 选未升级半径的前两座。

## 改版 5 无限等级与经验文本（#118）

- `FillUpgradeOptions` 保留质变卡的单卡上限；现有三张基础属性卡（伤害、生命、移速）不读 `MaxUpgradeLevel`，并标记为无上限。候选池不足三个不同选项时静默返回 false，抽卡循环用尽 `Remaining` 也返回 false，不重置或重复。
- 正式 `BaseXPToLevel` 与 `BP_GameConfig` 均改为 10，`XPToNext = BaseXPToLevel × (Level + 1)`；`balance_r5_report.md` 由模型重算。`unlimited_level_xp_check` 核 C++ 池规则与 HUD 的 `TxtXP = FormatText("{0}/{1}", View.XP, View.XPToNext)`。
- PIE：`round2_check.py --phases pool` 在 `MaxUpgradeLevel=1` 下先选满全部可用卡，再连续验证三次候选都是三张不同基础卡 `{0,1,2}`，同一基础卡 `0` 的 `CurrentLv` 从 1→2→3 且继续出现；`hud` 阶段 Slate 活文本读到 `经验 0/10`，布局无重叠。
- 自然升级检查 `round2_check.py --phases xpdefault` 为默认阶段，不启用短局覆盖、不喂 XP、不移动宝石/敌人且不改正式配置；复用 #113 的真实 W/A/S/D/方向键 WM_KEYDOWN/UP 注入，从 `MinimapWidget.LastView` 读最近敌人、从 Slate 读真实经验文本，只读全场 `BP_XPGem` 位置（位置缓存，首次见到的宝石只读一次 transform）。驱动对最近三敌做背离回避并远离墙与怪堆，低血时只沿无障碍路径拾取宝石，选卡按生命/吸血 → 移速 → 伤害并记录选择。合入 `caf2300` 后 `--tag cafe118_xp9 --phases xpdefault` 17/17 PASS：Kills=29 升 L1（选移速），Kills=44 升 L2（选生命），XPToNext 10→20→30，Slate 读到 0/20 与 0/30；报告 `Tools/out/round2_check_cafe118_xp9_20261220-172718_report.txt`。早期失败仍保留在 `cafe118_xp`/`xp2`/`xp3` 等报告，不记为通过。

## 改版 5 默认配置实时游玩帧采样（#130，编辑器验证未执行）

- C++ `RecordRunFrameCapture` 挂在现有 `RecordPerfFrame` 中，默认对局的活跃帧逐帧累加 `DeltaSeconds`，每 128 帧向引擎日志写 `RT_PERF_CHUNK`，世界或对局切换时重置。暂停、升级面板和结算帧不计入有效对局时长。
- `rt_perf.py` 解析日志分块并输出 `frames`、`duration_s`、`avg_fps`、`p50_ms`、`p95_ms`、`p99_ms`、`max_ms`。`test_rt_perf.py` 是离线测试，不改配置、不连接编辑器。
- `round2_check.py --phases rtperf` 复用自然游玩驱动，核对全部 `FORMAL_CFG`，真实 WASD/方向键输入、正常拾取和选卡，至少采集 120 秒有效对局时长和两次自然升级；不替代 `perf` 的 200 怪门槛。已加入默认 phases，但尚未在编辑器或 PIE 实测，实测读数待 lead 放行后记录。

2026-12-21 #130 收口：合并后的 `round2_check.py` 已无 `xpdefault` / `rtperf` 阶段（只剩 `import rt_perf`），驱动脚本待后续补回；C++ 采集、`rt_perf.py`、`test_rt_perf.py` 仍在，实测帧时间未做。见 `Tools/VERIFY_GATE.md` 的 #130 收口记录。


## 改版 6 经验球（#139）

- `xp_orb_check.py`（已注册进 `round2_static_check`）核 `BP_GameConfig.GemPickupRadius=50` 与 `GemPickupAnimDuration=0.2`、`BP_XPGem` 一个 `GemMesh` 可见网格+M_XPGem 材质且 CastShadow=false、无 150/60 分支与运行时碰撞球、距离比较 B 引脚接 `GetClassDefaults.GemPickupRadius`、`IsCombatBlocked` 门控、动画收缩/变亮/DestroyActor 与 ApplyPickup 的 bPicked 单次入账守卫。
- `round2_check.py --phases xp`（默认阶段已加入）在 PIE 验证：死亡掉球有可见网格材质且不投影；150/60/52 厘米不移动不入账、49 厘米立即入账并弹选卡；选卡与手动暂停冻结 AnimTime/缩放/Glow；选卡后按 0.2 秒销毁且不重复入账；未开局与结算锁不入账不推进；最后核对 PropsLease 配置还原。
- `xp_orb_setup.py --mcp-url http://127.0.0.1:8139/mcp`：在编辑器内幂等创建 M_XPGem 材质、GemMesh 组件、两个配置字段，重置并重写 BP_XPGem 的 EventGraph/ApplyPickup 图 DSL，再回读接线。只能在隐藏后台编辑器空闲时跑。

## 后台编辑器 / PIE 与收口检查

- `UE_BACKGROUND.md`：隐藏窗口 + InViewPort PIE 的后台协议；Slate Snapshot 为空时改用组件属性和 PressKey。
- `mcp_ue.start_pie` 只接受 `PlayMode_InViewPort`，见 `test_pie_protocol.py`。
- `check_ticket_done.py`：pre-commit 检查本次 staged 的票，`Status: done` 仍有 `- [ ]` 或未验词就拦截。
- `close_done_issues.py`：堆叠基分支合并后，把本地 done 且 GitHub 仍 open 的票补关；默认 dry-run。

## R6 #136 鲸尾武器最终态与历史候选

- 现行外观：`SM_WhaleTailBlade`、`SM_WhaleProjectile`、`M_WhaleTailBlade`、`M_WhaleProjectile` 与四张鲸尾贴图；旧有柄镰刀、旧子弹及旧材质/贴图/源已删除。源 OBJ/PNG/清单在 `设计/美术/武器候选/R6_136_鲸尾武器/`。
- `cleanup_136_legacy.py --audit|--apply --mcp-url <隐藏编辑器>`：清理前记录编辑器引用者/依赖与玩家蓝图组件属性，重接 `BP_EnemyProjectile`，确认无活跃引用后删除旧武器、旧玩家根资产及旧源文件，并写删前/删后审计 JSON。
- `import_136_whale_preview.py`：已执行的鲸尾预览导入/接线脚本，保留作使用记录；旧回滚资产删除后不可重跑。
- 以下为 2026-12-21 候选阶段历史工具，依赖已删除的旧对比源，保留作来源记录，不再重跑：`gen_whale_weapon_candidates.py`、`render_whale_weapon_previews.py`、`whale_weapon_candidate_check.py`、`test_whale_weapon_candidate_check.py`。
