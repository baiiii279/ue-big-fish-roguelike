# #128 离线 WIP：敌人攻击姿态与 GPT 模型导入包

分支 `r5/128-final`，基于 `main` HEAD `0fba03c`（已含 #123 离线代码，未含 #120 离线代码）。本轮只写 C++、Python、文档和离线资产，不启动或连接 UnrealEditor、PIE、MCP，不碰主工作区和用户开着的 r5-119 编辑器。没有改任何 uasset 或蓝图，没有向编辑器写入，也没有把离线检查称作游戏内验收。

## 程序化攻击姿态

Grok、GLM、GPT 共用一层短时程序化姿态。纯数学求值器在 `Source/BigFishRoguelike/Private/EnemyAttackPose.h`，运行时接线在 `Source/BigFishRoguelike/Private/BigFishRunLibrary.cpp`。

姿态只加在现有待机/移动弹跳的 Z 位移和三维旋转上，不改缩放、材质槽或碰撞。峰值偏转约为：

| 姿态 | 俯仰 | 抬升 | 其他 |
| --- | ---: | ---: | --- |
| 施法 Cast | 16 度 | 10 cm | 随进度轻微侧倾 |
| 冲锋 Lunge | 26 度 | 12 cm | 只做前倾 |
| 接触 Contact | 18 度 | 6 cm | 只做前倾 |

每条曲线用 `sin(pi * progress)` 在起止点归零，持续时间由触发窗口提供。这是刚体网格倾摆，不是骨骼动画。

接线范围：

- GPT 只在 #123 技能状态非 Idle 时，按阶段的剩余时间和总时间同步姿态。三类前摇用 Cast，真正冲锋用 Lunge，三类收招用 Contact follow-through。技能回到 Idle、Boss 死亡清理技能状态、失效 actor 清理时同步清掉姿态。原来 #123 的伤害、冷却、召唤和预警逻辑没改。
- Grok 在已经移动、当前速度高于基速、且反射到的 `ChargeSpeed` 高于基速时进入 Lunge，时长取现有 `ChargeDuration`；离开高速窗口就移除该计时姿态。没有第二套冷却或额外位移。
- GLM 只有 `ApplyGenericEnemyContact` 真正走到 `ApplyPlayerDamage` 调用时才触发 Contact，且必须是 `bMidBoss=true`、`bFinalBoss=false`。时长固定为 0.28 秒，只是表现，不改变接触冷却和伤害。普通怪与 GPT 不触发这条接触姿态。

已有受击层保留：闪白仍只在 `BeginEnemyHitFlash` 和 `RestoreHitFlash` 里换回 Body 的 0 号材质；挤压仍由 `HitFlashStates` 用 `BaseScale` 乘系数。攻击层不写 scale，因此受击首帧记下的 `BaseScale` 不会被攻击缩放污染，二者只共享位置/旋转结果的加法叠加。GPT 技能阶段由技能状态机计时；Grok/GLM 的短计时只在原有隔帧 `TickEnemyAnim` 中按翻倍后的 DeltaSeconds 推进。`TickEnemy` 在战斗门控前返回，所以暂停时不会推进姿态或计时。以上是源码设计和离线检查，运行效果仍待编辑器目视。

## 离线 GPT 导入包

四个资产文件从 `asset-prep-128` 原样复制到 `设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5/`，未重新降面、未修改字节。`manifest.json` 记录哈希、三角面、UV、材质名、来源和导入参数，`离线降面报告.md` 保留原报告。

| 文件 | 读数 |
| --- | --- |
| 源 GLB `hunyuan_gpt_q_bailong_r5.glb` | 70,330,788 字节；SHA-256 `947f22db…3a2bc0`；0 skin、0 animation、1,996,110 三角面 |
| 降面 OBJ `hunyuan_gpt_q_bailong_r5_150k.obj` | 36,964,829 字节；SHA-256 `aff1cf06…a65053`；167,368 顶点、167,311 UV、167,368 法线、149,999 三角面 |
| MTL `hunyuan_gpt_q_bailong_r5_150k.mtl` | 355 字节；材质 `hunyuan_gpt_q_bailong_r5_150k_mat` |
| baseColor `hunyuan_gpt_q_bailong_r5_basecolor.jpg` | 4,096×4,096 JPEG，3,544,445 字节，SHA-256 `2dba0d5b…e5400d3` |
| normal `hunyuan_gpt_q_bailong_r5_normal.jpg` | 4,096×4,096 JPEG，1,615,267 字节，SHA-256 `a156f93b…2efd0a34` |

OBJ 已转成 UE 的 Z 向上厘米坐标，包围盒 Z 为 -0.0181 到 103.8599 cm。按 180 世界高换算，统一缩放约 1.732801。降面使用 pymeshlab 2025.7.post1 的 `meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=150000, planarquadric=True)`，实际参数、UV/法线检查和 pymeshlab 版本取舍见离线降面报告。

未来导入参数草稿：

- 目标目录 `/Game/Game/Characters/GPT_Q_Bailong_R5`。网格 `SM_GPT_Q_Bailong_R5`，基色贴图 `T_GPT_Q_Bailong_R5_BaseColor`，材质实例 `MIC_GPT_Q_Bailong_R5`。
- `TextureTools.import_file` 单独导入 baseColor。材质实例父级 `/Game/Game/Characters/M_Q_Char.M_Q_Char`，参数 `Param` 指基色贴图。当前主材质只接 BaseColor。
- `StaticMeshTools.import_file(import_materials=false, import_textures=false, combine_meshes=true)` 导网格。MTL 仍随包提供以固定槽名；导入后要求只有一个材质槽，并把该槽设为上面的材质实例。参数沿用 #127 导入脚本已验证过的调用，实际返回的槽名由导入后查询；槽数不是 1 就报错，不静默跳过。
- `generate_lods(triangle_percents=[0.25, 0.08])`，`set_lod_thresholds([1.0, 0.3, 0.1])`。期望 LOD0 仍是 149,999 三角面、3 级 LOD、单槽，脚底在 0.5 cm 内。脚本从导入后包围盒重算统一缩放，并拒绝偏离清单值超过 0.005 的结果。
- normal 和 metallicRoughness 不接入当前材质。normal 保留在离线包中；metallicRoughness 只有源 GLB 内嵌 JPEG，asset-prep-128 没提取。不把它们说成已导入或已生效。
- 原 MTL 的材质名是 `hunyuan_gpt_q_bailong_r5_150k_mat`。脚本实际不导入 MTL 材质资产，而是把唯一槽重指向 MIC；若编辑器导入器改成别的槽名，脚本按返回的槽名设置。

`Tools/import_128_gpt_model.py` 默认只做离线预检：校验清单中的大小、SHA-256、OBJ 的 v/vt/vn/f 计数、`mtllib`/`usemtl` 和 MTL 贴图引用。只有同时传 `--apply --mcp-url` 才连接指定地址，连接后先读 PIE 状态，PIE 在跑就退出。它检查目标资产是否已存在、`BP_Enemy_GPT` 是否 dirty，任一成立就拒绝；失败或中断留下的部分资产要在专用编辑器里清掉再重跑，不自动删资产。改前要求 GPT 自己的 Body 的 `StaticMesh` 仍是 V7 网格且 `CastShadow` 显式为 false，并快照 `BP_Enemy_Grok`/`BP_Enemy_GLM` 的 Body；改后只核对 `BP_Enemy_GPT` 自己的 `Body_0_GEN_VARIABLE` 的 StaticMesh、OverrideMaterials、RelativeScale3D，并确认 Base、Grok、GLM 的 Body 未变，`CastShadow` 仍显式为 false。保存四件包后用 `gpt_r5_model_check` 回读，失败返回 6，不回滚。脚本仍没有在编辑器执行过，MCP 工具参数是否与该分支 UModel 的返回格式完全一致仍待首次运行确认。

## GPT R5 独立门禁与 #123 接线核对

`Tools/gpt_r5_model_check.py` 只读检查 R5 导入结果：三件资产路径与 `BP_Enemy_GPT` 存在且不 dirty；baseColor 4096×4096；MIC 是 `MaterialInstanceConstant`、父级 `M_Q_Char`、`Param` 指 baseColor；网格只有 1 个材质槽且 `get_material` 返回 `MIC_GPT_Q_Bailong_R5`；LOD0 149,999、3 级 LOD、阈值 `[1.0, 0.3, 0.1]`、min.z 不超 0.5、缩放 1.732801±0.005、世界高 180±2；Body 的 mesh、override material、scale、`CastShadow=false`；`SM_GPT_Q_Bailong_V7` 的引用者不含 `BP_Enemy_GPT`（不检查其他旧引用者）。`--offline` 只核对 manifest、期望路径、README 和行内数值，不连编辑器；在线检查需要显式 `--mcp-url`。

`verify_gate.py` 新增 opt-in `--gpt-r5`，只在传入时运行上面的检查并计入汇总；不传时保留原 T11 的 Grok/GLM 目标、源名、材质槽判据和 PASS 文案原样，默认门禁不会因 GPT 尚未导入而变红。现有 `hunyuan_model_check` 的 `HUNYUAN_TARGETS` 未改。`Content/Game/Characters/GPT_Q_Bailong_R5/README.md` 已先放好，说明来源、导入参数与待确认许可。

与 #123 的接线核对：本分支 #123 只把 `mcp_ue.start_pie` 默认改为 `PlayMode_InViewPort` 并新增技能源码/脚本，没有改导入脚本用到的 `is_pie_running`、`save_assets`、`get_props`、`set_props`、`probe_mcp`，也没有写过 `/Game/Game/Characters/GPT_Q_Bailong_R5`、`BP_Enemy_GPT` 的 Body 或 `M_Q_Char`。脚本的写目标是 R5 目录三件新资产加 `BP_Enemy_GPT` 自己的 Body 模板，与 Grok/GLM 目录和 `M_Q_Char` 不相交；在线检查只读。当前磁盘上 `BP_Enemy_GPT.uasset` 仍含 V7 字符串，`GPT_Q_Bailong_R5` 还没有 uasset；其他旧资产引用 V7 的现状未变，不能声称全工程无 V7。另注意 `start_pie` 改回/改为内部视口后，依赖 Slate Preview 窗口的旧截图函数可能找不到窗口，见新清单。

## 源模型许可审查

结论：源 GLB 的来源可追溯，但许可证名称、条款、授权范围、可商用/再分发结论均未取得，标为待确认。不能写成 CC0、免费可商用或“已确认可用”。

#125 生成记录 `设计/美术/Q版AI娘/3D/R5_GPT白龙娘_生成记录.md` 记录的是用户在腾讯混元 3D 网页端自己的账号生成，含 worksId、taskId、模型版本、提交时间、实际上传的单张参考图哈希、网页选项、输出 GLB 哈希与结构检查。它没有记录任何许可证名称、条款链接、账号协议版本或用户明确取得可再分发素材的书面确认。“用户账号生成”“不是第三方下载”只能说明来源路径，不等于确认了许可。`模型生成记录.md` 中“归本项目使用”的措辞仅出现在 #127 的玩家模型段落，不应挪作 #125 GPT 的授权证据。用户可补网页/账号的适用条款、生成时点的授权文本和是否允许商用、再分发、修改的明确答复；在此之前导入包许可状态记为待确认，最终素材许可验收不能勾选。现有 Grok/GLM 记录未见许可条款全文，本票只做了措辞审查，没有替它们补证。

## 编辑器阶段必须做的事

当前工作树只含离线源码与文档；以下全部未做。

1. 在专用 r5-128 编辑器空闲时合并最新集成分支，确认只打开一个编辑器，且不是用户的 r5-119。仅在专用 MCP 上运行 `python Tools/import_128_gpt_model.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`。不带 `--apply` 的连接数为零，可直接复跑预检。先在编辑器里确认旧 Body 的 CastShadow 为关闭、目标目录没有同名资产。
2. 核对新目录落盘资产：`SM_GPT_Q_Bailong_R5` 唯一材质槽指 `MIC_GPT_Q_Bailong_R5`，MIC 父级与 `Param` 正确；LOD0 149,999 面、LOD 3 级、脚底和统一缩放读回正确。截图记录材质槽、LOD 数量和参数。
3. 只改 `BP_Enemy_GPT` 的 `Body_0_GEN_VARIABLE`，不要改 `BP_EnemyBase` 或旧 `BP_Enemy_Boss`。模型高度维持 180，血条挂点沿用 Owner +200 cm。保留 CastShadow=false，不改碰撞、材质 0 的受击闪白链、TakeHit、Boss 血条和击杀通知。
4. 查看旧 V7 引用现状后再决定本票收口，不删除二进制资产。上一轮只读扫描敌方 uasset 的字符串，含 `SM_GPT_Q_Bailong_V7` 的有 `BP_EnemyBase`、`BP_Enemy_Normal`、`BP_Enemy_Fast`、`BP_Enemy_Heavy`、`BP_Enemy_Boss`、`BP_Enemy_GPT`；Grok、GLM、训练木桩不含（本轮没有重新跑编辑器引用图）。现有 `verify_gate.hunyuan_model_check` 的 `HUNYUAN_TARGETS` 不含 GPT，不能直接把它扩进去：它还会按旧源名检查文件并要求旧占位网格无引用，当前普通怪与旧 Boss 会让它红。本轮没有改它，新增的是独立 `gpt_r5_model_check`/`--gpt-r5`，仅断言 GPT 自己不再引用 V7；不检查小怪和旧 Boss 的合法引用。导入脚本只核对 GPT 自己的指针和 Base/Grok/GLM 的 Body 未变，不把“GPT 已换”写成“V7 全工程无引用”。旧 Boss 是否退役、普通怪是否迁移另立范围。
5. 运行 `python Tools/verify_gate.py` 前确认专用编辑器空闲且 MCP 已开；本轮没运行它。先跑默认 `python Tools/verify_gate.py` 确认既有 Grok/GLM T11 等项不受影响；导入后跑 `python Tools/verify_gate.py --gpt-r5`（或独立 `python Tools/gpt_r5_model_check.py --mcp-url http://127.0.0.1:<专用端口>/mcp`）核 GPT R5。不传 `--gpt-r5` 时默认门禁不检查 GPT；导入前传 `--gpt-r5` 会因缺资产判红，这是预期待办。
6. #123 现在只有离线 C++，此分支 `BP_GameConfig` 仍缺技能字段、敌弹/预警蓝图和召唤类引用。要看到 GPT 三类攻击姿态和受击叠加，先完成 #123 编辑器清单；否则 GPT 技能状态不进非 Idle，姿态不会出现。不能把这当成姿态代码未触发还是配置未接的混合故障。
7. 目视和性能都必须在专用编辑器完成，细目见 `docs/r5-128-pie-screenshot-perf-checklist.md`，只读采样草稿是 `Tools/gpt_r5_visual_probe.py`。角色截图至少包含 Grok、GLM、GPT 的待机、移动、攻击、受击，GPT 的正侧背/俯视、翅尾配件、贴图颜色与接地，旧 V7 小怪不回归。测试攻击中命中时同时看到倾摆、挤压与闪白；持续受击后材质恢复、攻击结束恢复原相对姿势、死亡不残留白模。无投影、血条、击杀通知保持。最后在空闲编辑器跑 200 怪门槛和 3 分钟 Boss 战的帧时间/显存记录；本轮没有性能数字，也不能以 200 杂兵通过代替 Boss 弹幕性能结论。注意最新 HEAD 把 `start_pie` 默认改为 `PlayMode_InViewPort`，旧 Slate Preview 截图函数可能找不到窗口，需在编辑器先确认截图来源。

## 上一轮离线验证（历史）

- `python Tools/test_enemy_attack_pose.py`：`ENEMY_ATTACK_POSE_TEST failures=0`，覆盖三种姿态的起止归零、越界/非法时长、峰值、侧倾和曲线差异；另含启动红灯：头文件缺失时该命令退出 1。
- `python Tools/enemy_attack_pose_check.py`：`ENEMY_ATTACK_POSE_CHECK hooks=3 problems=0`，静态核对三条来源、受击缩放/材质链保留、攻击层不写 scale、死亡清理。
- `python Tools/gpt_skill_check.py`：`GPT_SKILL_CHECK fields=25 problems=0`，#123 原静态契约仍通过。
- `python -m py_compile`：导入脚本、两份姿态检查/测试与既有检查通过。
- `python Tools/import_128_gpt_model.py`：`GPT_IMPORT preflight ok files=4 triangles=149999 status=pending-confirmation`，默认 dry-run 退出 0；`--apply` 不给 URL 在连接前被参数检查拒绝。
- `python Tools/test_import_128_gpt_model.py`：`IMPORT_128_UNIT failures=0`，纯离线校验清单、对象路径和只选 `BP_Enemy_GPT` 自己的 Body 模板、不误选基类模板。
- `python Tools/playcheck.py`：PASS；内部 check_cleanup 23 项、test_session_log 14 项、test_base_growth_cards 97 项全过。
- `Build.bat BigFishRoguelikeEditor Win64 Development -Project=... -WaitMutex -NoHotReloadFromIDE`：`Result: Succeeded`，20 个 action，UBT 总耗时 218.95 秒；仅有既有 `ArenaDecor.cpp` 的 double 到 float 截断警告。没有 PIE、截图或运行时验证。未运行依赖编辑器的门禁阶段，未写 uasset，未启动浏览器或弹窗。

## 本轮离线验证（r5/128-final，2026-12-21）

本轮未编译、未运行 playcheck 或 verify_gate、未连接编辑器，只跑离线检查和单测。

- `python Tools/test_import_128_gpt_model.py`：`IMPORT_128_UNIT failures=0`。新增改前 Body 必须仍是 V7 网格、`CastShadow` 显式为 false 的断言。
- `python Tools/test_gpt_r5_model_check.py`：`GPT_R5_CHECK_TEST failures=0`。假 MCP 覆盖缺资产、Body mesh/material/scale/CastShadow、单槽、LOD 面数/数量/阈值、贴图尺寸、MIC 父级与 Param、V7 引用者仍含 GPT、dirty、脚底，以及 manifest 路径和数值改值。
- `python Tools/gpt_r5_model_check.py --offline`：`GPT_R5_OFFLINE PASS paths=4 problems=0`。
- `python Tools/import_128_gpt_model.py`：`GPT_IMPORT preflight ok files=4 triangles=149999 status=pending-confirmation`，随后 `GPT_IMPORT mode=dry-run; no editor connection`。
- `python Tools/enemy_attack_pose_check.py`：`ENEMY_ATTACK_POSE_CHECK hooks=3 problems=0`。
- `python Tools/test_enemy_attack_pose.py`：`ENEMY_ATTACK_POSE_TEST failures=0`。
- `python Tools/gpt_skill_check.py`：`GPT_SKILL_CHECK fields=25 problems=0`。
- `python Tools/gpt_r5_visual_probe.py --self-check`：`GPT_R5_VISUAL_PROBE_SELF_CHECK roles=3 classes=3`。
- `python -m py_compile`：新门禁、测试、采样草稿、导入脚本、姿态检查/测试与 `verify_gate.py` 退出 0。
- `python Tools/verify_gate.py --help`：只解析参数，输出含 `--gpt-r5`，没有连接 MCP。默认 verify_gate 与 `--gpt-r5` 的在线检查本轮都没有实际运行。
- 未运行 playcheck、UBT、编辑器或 MCP。许可仍为 `pending-confirmation`，ticket 仍未改状态。
