# #128 PIE、截图与性能证据清单

> 历史记录（改版 5）。Grok、GLM 及其专属检查已于 #133 删除；R5 白龙资产、导入脚本和专用探针已于 #134 删除，以下仅作归档。
>
> 2026-12-21 #134：这是 #128 的历史清单，相关命令不再可运行；现行白龙统一到 V7，当前门禁见 `Tools/VERIFY_GATE.md` 的 #134 节。

2026-12-21 更新：GPT R5 已导入并通过在线模型回读；编辑器保持最小化，没有 PIE、截图或性能读数。截图、四态、性能、许可确认和目视完成前，不勾选验收。

## 已有读数与缺口

Grok/GLM 读数是 explorer-128 的历史只读记录，本轮没有重连复核视觉；GPT 读数来自 2026-12-21 导入后的在线回读。

| 角色 | 网格与材质 | 历史读数 | 还需要 |
| --- | --- | --- | --- |
| Grok | `SM_Grok_Q`；槽 `grok_q_mat`；父级 `M_Q_Char`；`Param` → `grok_q_basecolor` | LOD0 149,666 面，3 级 LOD，缩放约 1.5942，世界高约 180；历史 T11 为 2/2、问题 0 | 新模型并排截图、四态、受击恢复、新性能读数 |
| GLM | `SM_GLM_Q`；槽 `glm_q_mat`；父级 `M_Q_Char`；`Param` → `glm_q_basecolor` | LOD0 149,592 面，3 级 LOD，缩放约 1.6332，世界高约 180；历史 T11 为 2/2、问题 0 | 同上 |
| GPT | 已导入 `SM_GPT_Q_Bailong_R5`；槽 `hunyuan_gpt_q_bailong_r5_150k_mat` 的 `get_material` → `MIC_GPT_Q_Bailong_R5`；父级 `M_Q_Char`；`Param` → `T_GPT_Q_Bailong_R5_BaseColor` | LOD0 149,866（OBJ 149,999，UE 导入去掉 133 个近零面积三角），3 级 LOD、阈值 `[1.0,0.3,0.1]`，缩放 1.732801112874183，包围盒 Z -0.0181..103.8599，baseColor 4096²，Body CastShadow=false、四资产不 dirty | 全部新截图、PIE 四态、受击恢复、新性能读数 |

补充事实：

- 导入后 `BP_Enemy_GPT` 自己的 Body 已指向 `SM_GPT_Q_Bailong_R5` + `MIC_GPT_Q_Bailong_R5`；`SM_GPT_Q_Bailong_V7` 的引用者只剩 `BP_Enemy_Normal`、`BP_EnemyBase`、`BP_Enemy_Boss`、`BP_Enemy_Fast`、`BP_Enemy_Heavy`。新目录已有三件 uasset 和 README。
- #123 的编辑器 wiring 已在 873d75b 合入，但本次 `verify_gate --gpt-r5` 的 `GPT_SKILL_GATE` 读回 `BP_GameConfig.GptWarningActorClass=None`（1 项红）。修复前不能认为 GPT 技能状态和姿态已可验。
- `verify_gate.py` 的默认 T11 只查 Grok/GLM；不计入 `--gpt-r5` 时不会检查 GPT。默认门禁全绿不能证明 #128 通过。
- 当前编辑器窗口保持最小化，Slate Snapshot 基本为空；`start_pie` 默认已改为 `PlayMode_InViewPort`。`round2_check`、`art89_lighting` 里依赖 Slate Preview 窗口的截图函数在最小化下不可用；没有为截图恢复窗口，截图和文本读取留未验证。
- `hitfx` 阶段只取 Normal/Fast/Heavy；`perf` 阶段也只取这三类；`timeline` 不采样外观或姿态。它们都不能代替 Grok/GLM/GPT 的证据。

## 1. 编辑器前置与导入回读

1. 确认专用编辑器打开的是本 worktree（用 `Saved` 标记加 `AssetTools.read_file` 核对），`IsPIERunning=False`，没有别人的未保存改动；先编译最新代码。
2. 离线复跑：`python Tools/gpt_r5_model_check.py --offline`、`python Tools/test_gpt_r5_model_check.py`、`python Tools/import_128_gpt_model.py`。
3. 仅对专用端口导入：`python Tools/import_128_gpt_model.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`。脚本现在要求导入前 GPT 自己的 Body 仍是 V7 且 `CastShadow` 显式为 false；导入前后核对 Base、Grok、GLM 的 Body 静态属性不变；保存后自动跑 R5 回读。
4. 已执行在线读回：`python Tools/gpt_r5_model_check.py --mcp-url http://127.0.0.1:8131/mcp` → `GPT_R5_CHECK PASS problems=0`。`verify_gate --gpt-r5 --skip-pie --skip-sim` 的 T11b PASS，但总退出 1（HUD_STATS 2 项、GPT_SKILL_GATE 1 项红，非模型门禁）；默认 Grok/GLM T11 仍 PASS。
5. 记录回读值并截图：
   - `SM_GPT_Q_Bailong_R5`、`MIC_GPT_Q_Bailong_R5`、`T_GPT_Q_Bailong_R5_BaseColor` 存在，连同 `BP_Enemy_GPT` 四件资产 `is_dirty=false`。
   - 贴图 4096×4096；MIC 类型为 `MaterialInstanceConstant`，父级 `M_Q_Char`，`Param` 指向 `T_GPT_Q_Bailong_R5_BaseColor`。
   - 网格恰好 1 个材质槽，槽的 `get_material` 返回 `MIC_GPT_Q_Bailong_R5`；LOD0 149,866 面（OBJ 149,999，UE 导入去掉 133 个近零面积三角），LOD 3 级，阈值 `[1.0, 0.3, 0.1]`；min.z 在 0.5 内，按包围盒和 Body 缩放算出的世界高在 180±2。
   - `BP_Enemy_GPT` 自己的 `Body_0_GEN_VARIABLE`：`StaticMesh` 为 R5 网格，`OverrideMaterials` 为 `[MIC_GPT_Q_Bailong_R5]`，三轴缩放相等且约 1.732801，`CastShadow=false`。
   - `SM_GPT_Q_Bailong_V7` 的引用者不再含 `BP_Enemy_GPT`。Base、Normal、Fast、Heavy、旧 Boss 仍可合法引用 V7；不要断言全工程没有 V7。
   - `BP_EnemyBase` 的 Body `StaticMesh` 导入前后相同；`BP_Enemy_Grok`、`BP_Enemy_GLM` 的 Body 未变；旧 `BP_Enemy_Boss` 与普通怪外观不回归。
6. 写 `Content/Game/Characters/GPT_Q_Bailong_R5/README.md` 的导入记录，保留源、许可待确认、导入参数、缩放、LOD 与最终回读；不要改写离线 `manifest.json` 的 `status`。

## 2. 截图矩阵

- 并排图：Grok、GLM、GPT 同框，能看出主体和配色不同；另各留一张待机近景。
- GPT 至少四向：正、侧、背、俯视；看清龙角、双翼、尾巴、白紫服装与基色贴图；确认没有破洞、缺件、明显悬空或比例失衡。当前材质只接 baseColor，normal 只在离线包中，metallicRoughness 未提取。
- 三者各自四态：待机、移动、攻击、受击。攻击至少覆盖下表；Grok/GLM 没有触发条件时先检查夹具，不能把没触发写成姿态通过。
- 受击链：基线材质是对应 MIC；闪白时 0 号槽出现 `M_HitFlash`；结束后 `OverrideMaterials` 与基线逐项相等且没有 `M_HitFlash`；挤压后 `RelativeScale3D` 回到 `BaseScale`；死亡不残留白模。
- 叠加图：攻击中命中一次，同一张图里看到倾摆、挤压和闪白；结束后位置/旋转回到既有待机或移动基线，材质恢复。
- 暂停：GPT 前摇中暂停 1 秒，Body 的 pitch/Z 和预警 `Elapsed` 都冻结，恢复后继续或归零。
- 无投影与光照：运行时 `CastShadow=false`，`round2_gate.lighting_check` 保留；`round2_check.py --phases art89` 重跑亮度均值 70–170、过曝像素 <2%。新 GPT 贴图以白色为主，必须用新截图看是否过曝。
- 挂点与死亡：血条仍挂 Owner+200，Boss 击杀通知和结算链路不回归。

攻击姿态的理论峰值与触发条件：

| 角色 | 姿态 | 触发窗口 | 理论峰值 |
| --- | --- | --- | --- |
| Grok | Lunge | 移动中速度高于基速，进入现有高速窗口；探测值 ChargeSpeed=900、ChargeDuration=0.3 | 俯仰 26°，上抬 12 cm |
| GLM | Contact | 通用接触实际调用 `ApplyPlayerDamage` 且 `bMidBoss=true`、非最终 Boss；`EnemyContactDamage>0`，让 GLM 贴近玩家 | 俯仰 18°，上抬 6 cm，持续 0.28 s |
| GPT | Cast | #123 三类前摇（Fan、Charge、Summon），按阶段剩余/总时间同步 | 俯仰 16°，上抬 10 cm，带轻微 roll |
| GPT | Lunge | 真正 Charging 阶段 | 俯仰 26°，上抬 12 cm |
| GPT | Contact | 预警消失后的三类收招窗口 | 俯仰 18°，上抬 6 cm |

GPT 至少验 Fan 的 Cast→Contact、Charge 的 Cast→Lunge→Contact、Summon 的 Cast→Contact，并留技能结束后的中性间隙。技能开始和结束时间用预警 actor 的 `Shape`、`Elapsed`、`Duration` 与 `_wait_gone` 为准；不要把 MCP 轮询错过峰值直接判为接线失败，也不要要求采样值精确等于理论上限。

## 3. 可复用采样脚本草稿

`Tools/gpt_r5_visual_probe.py` 是只读采样脚本，不写配置、不写资产、不修改 `round2_check.py`。默认 dry-run；显式给专用端口才连接，并要求 PIE 已在运行。

```powershell
$env:UE_MCP_URL = "http://127.0.0.1:<专用端口>/mcp"
python Tools/gpt_r5_visual_probe.py --self-check
python Tools/gpt_r5_visual_probe.py --seconds 3 --tag idle --evidence-dir Tools/out/r5-128-visual
python Tools/gpt_r5_visual_probe.py --execute --mcp-url $env:UE_MCP_URL --seconds 3 --interval-ms 30 --tag gpt_charge --evidence-dir Tools/out/r5-128-visual
```

- 输出每条样本的角色、actor、Health、根位置、Body、StaticMesh、OverrideMaterials、RelativeLocation、RelativeRotation、RelativeScale3D、CastShadow 与 flash 标记，写 JSONL 和汇总 JSON。
- 待机和移动各采约 1 秒以上；攻击窗口按上表缩短 `--seconds` 并把 `--interval-ms` 调到 20–30 ms。Grok 0.3 s、GLM 0.28 s、GPT 冲锋约 0.5 s，窗口外也要多采一段基线以证明回落。
- 受击采样同时看 `flash` 和 `OverrideMaterials` 的逐项恢复，再看 `RelativeScale3D` 回到 `BaseScale`；日志里的 `HITFX flash begin/end id=...` 作为时长和冷却的旁证。
- GPT 技能阶段可复用 #123 已有的 `Tools/gpt_skill_pie.py` 的预警/时序辅助；它目前只是待接入 `round2_check` 的阶段草稿，本票没有改它，也没有在编辑器运行它。
- 如果以后要把采样纳入 `round2_check.py`，应另做一次小范围接线，只加新 phase 和 dispatch，不动既有大函数；本票不提交这段补丁。

## 4. 性能证据

1. 200 怪门槛：在空闲专用编辑器跑 `python Tools/round2_check.py --phases perf --tag r5_128_perf`。门槛是敌人 ≥195、平均 FPS ≥30、1% low ≥20、窗口帧数 ≥60；常规密度 25 只平均 FPS ≥60。保留 notes 里的平均、1% low、窗口帧数、尝试记录和 0.5 s 序列。该阶段走 `resolve_enemy_classes`，只覆盖普通三子类，不含 Grok/GLM/GPT；新模型入库后仍要重跑。
2. 3 分钟 Boss 战：另做一局，把 `FinalBossSpawnTime` 临时缩短（如 3 s），保留正式 180 秒 Boss 倒计时；GPT 血量调高、玩家武器伤害调 0、玩家血量设大，让 GPT 活到倒计时结束并正常放技能。从 GPT 出场到结算记录帧时间，`RT_PERF` 日志应出现 `RT_PERF_BEGIN`、连续 `RT_PERF_CHUNK` 和 `RT_PERF_END`。用 `rt_perf` 解析整局，并单独截出 GPT 出场后的 180 秒窗口，报告 `frames/duration_s/avg_fps/p50_ms/p95_ms/p99_ms/max_ms`。`rt_perf.MIN_DURATION_S=120` 只是采集下限，不等于 3 分钟 Boss 结论。
3. 显存：现有工具没有自动 VRAM 采集或阈值。至少用编辑器控制台的 `stat memory`/`stat gpu` 或外部 GPU 监控，在 Boss 入场前、弹幕峰值、倒计时末尾各留一次读数，并写下 GPU、分辨率、编辑器版本和 recorder 开销。没有这些读数不能写「显存正常」。
4. 200 怪通过不能替代 Boss 弹幕性能；Boss 通过也不能替代 200 怪。两者都要有新模型下的真实数字，不能用旧记录代替。

## 5. 人工确认项

- GPT R5 源模型的许可证名称、条款、授权范围、可否商用与再分发仍待用户确认；Grok、GLM 的现有记录只有来源和导入参数，本票没有替它们补许可证据。不能写成 CC0、免费可商用或已确认可用。
- 三者外观区分度、纹理观感、接地、四态可读性、受击恢复和截图需用户目视确认。脚本通过不等于用户验收。
- 以上全部完成前，ticket 保持 ready-for-agent。
