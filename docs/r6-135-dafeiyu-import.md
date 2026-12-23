# R6 #135 大肥鱼 Q 版候选入库记录

## 结果

用户 2026-12-21 目视通过候选 `e5009883f078c3b56762e50cc22fb586d01348dd`（`设计/美术/Q版AI娘/3D/R6_Dafeiyu_Q_Candidate/candidate/dafeiyu_q_r6_candidate_180cm.glb`，SHA-256 `2c6af891168a67237c5f8860fb83f4880e01eefbd4f5dae3742e8b4136b7955c`）。本轮把候选降面并导入新目录 `/Game/Game/Player/Dafeiyu_Q_R6`，`BP_PlayerCharacter.BodyMesh` 改指新网格、新材质。世界高 179.99cm，静止脚底世界 Z≈0。旧 `/Game/Game/Player/Dafeiyu_Q` 曾在首轮保留；用户确认修后实机图后，已于 2026-12-22 删除，见「旧大肥鱼清理」。

## 资产

| 资产 | 读回 |
| --- | --- |
| `SM_Player_Dafeiyu_Q_R6` | 槽 `dafeiyu_q_r6_mat`；LOD0 149,996 三角面，3 级 LOD，阈值 `[1, 0.3, 0.1]`；包围盒 Z -100..79.99 |
| `dafeiyu_q_r6_basecolor` | 4096×4096；材质实例 `Param` |
| `dafeiyu_q_r6_mat` | MaterialInstanceConstant，`Param=dafeiyu_q_r6_basecolor`；2026-12-22 颜色修复后父材质为 `M_R6_Player_Color`，见下节 |
| `BP_PlayerCharacter.BodyMesh` | StaticMesh / OverrideMaterials 指新资产；RelativeScale3D=(1,1,1)，RelativeLocation=(0,0,0) |

uasset 当前字节数 / SHA-256：`SM_Player_Dafeiyu_Q_R6.uasset` 6,985,161 / `619ae95d8bd1d9da4f761e8a37293bc4de0559c304573a826b3771f5e7c94aa8`；`dafeiyu_q_r6_basecolor.uasset` 4,354,067 / `c78bd366486532b7fc71bc51cbabfac19e8464a8febcea29b32072f88568ad9e`；`dafeiyu_q_r6_mat.uasset` 17,530 / `2998597f85fa7876bc9109395f9186b8e1448eca4c323074d0d29f42c9ba8e6e`；`M_R6_Player_Color.uasset` 13,029 / `9a9dc7f73a9436c86b5218a30254061f2fab3632b3bb25524a521174a7fa36e9`；`BP_PlayerCharacter.uasset` 1,234,783 / `61c0be691308d33ceb042bf352c57ed19ed8c55259dd91f4cf68d66e885ef481`。

## 转换与导入

- `python Tools/import_135_dafeiyu_r6.py --prepare`：套候选根节点缩放 2.003943，转 UE 厘米坐标（Z 向上），整体下移 100cm。1,999,892 三角面经 pymeshlab `meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=150000, planarquadric=True)` 降为 149,999 面 OBJ（144,183 顶点、144,180 UV、144,183 法线；2026-12-22 起 vt 重排并预翻转 V，见「上色反馈：UV 根因与最终修复」），保存开顶点法线与 wedge UV，清未引用顶点并归一化法线。材质名 `dafeiyu_q_r6_mat`，基色取候选 `source/dafeiyu_q_r6_basecolor.jpg`，法线取同目录 normal 图。中间 OBJ/MTL、贴图和 `prepare.json` 在 `Tools/out/art-20261221/135_dafeiyu/`，不入库。日志 `Tools/out/r6_135_prepare.log`。
- `python Tools/import_135_dafeiyu_r6.py --apply --replace --mcp-url http://127.0.0.1:8135/mcp`：导入贴图、创建 MIC、导入网格、挂材质、生成 LOD、改指 BP 并保存。`--replace` 只删新目录三件。日志 `Tools/out/r6_135_apply4.log`（`IMPORT_135 PASS tris=149996 lods=3 height=179.99 foot_z=0.00`）。
- 第一次导入在 `set_lod_thresholds` 时 MCP 连接被重置、编辑器退出；在网格导入、挂材质、`generate_lods` 后加等待再重导成功。该过程未改资产语义。

## 门禁与证据

- `python Tools/playcheck.py` → PASS（新增第 21–23 步：离线候选检查、记录/SHA256SUMS 检查、候选单测）。日志 `Tools/out/r6_135_playcheck.log`。
- 候选记录修复：manifest 状态由 `pending_user_visual_review` 改为 `approved_for_import`，补 `user_visual_approval`（候选 e500988，2026-12-21，旧资产删除未批准）；三份离线检查 JSON 的 `model` 由绝对路径改为仓库相对路径，重跑生成，其余数值不变；README、manifest、tooling 与记录哈希按实际文件重发。`SHA256SUMS.txt` 与 manifest 的哈希由 `r6_135_dafeiyu_candidate_check.py --records` 核对。
- `round2_gate.player_model_check` 改核 `/Game/Game/Player/Dafeiyu_Q_R6` 三件、候选源哈希、4096 基色、LOD0≤200000 且≥3 级 LOD、世界高 180±2、脚底≈0、`BodyMesh` 缩放 1.0、无 PlayerShadow。`round2_check` 默认阶段新增 `playermodel`。
- 静态总门：`UE_MCP_URL=http://127.0.0.1:8135/mcp python Tools/verify_gate.py --skip-pie --skip-sim --tag r6_135_import_static` → PASS；日志 `Tools/out/r6_135_verify_gate_static.log`。
- 定向 PIE：`round2_check.py --phases playermodel --tag r6_135_import2` → PASS 14/14。日志 `Tools/out/r6_135_pie_playermodel2.log`，报告 `Tools/out/round2_check_r6_135_import2_20261221-215614_report.txt`。读数：BodyMesh 新网格/新材质/可见/缩放 1.0/世界高 179.99；待机 16 样本 Z 摆幅 11.69cm、pitch 3.16°、roll 9.03°，脚底世界 Z -5.85..5.84；EnemyContactDamage=1 掉血 99999→99998，受击时外观仍正确，之后弹跳 Z 摆幅 9.73cm；CharacterMovement 速度驱动下位移 185.6cm，19 样本相对待机姿势最大变化 9.03。
- 夹具说明：第一版 PIE 阶段在受击前用 ObjectTools 改 CameraBoom 拍近景，PIE 实例的 `AnimIdleBobAmp/Freq/NodAngle` 被清零，造成「受击后弹跳」假红；移掉改相机后恢复。移动项不能按 Z 峰值断言：`UpdateRunAnim` 的 `BobFrequency=7`、`BobFreqSpeedScale=0.15`，采样率不足会混叠；改回旧判据「相对待机姿势变化>0.2°」并通过。两项都不是模型或动画图回归。隐藏 InViewport 无真实按键，移动项以 CharacterMovement 速度驱动，输入映射仍由 `input_facing_check` 静态检查覆盖。
- 实机画面：`Tools/out/r6_135_screenshots/r6_135_pie_viewport.png`（从 Slate 主窗口截图 `probe11_root_pie.png` 裁出的 2586×1206 PIE 视口，含新玩家与 HUD；原窗口图保留）。实机图已交用户查看。隐藏 InViewport 下 `CaptureViewport` 带 identity captureTransform 抓的不是 PIE 视图，不能当玩家实机图。
- 未跑全量 `verify_gate`：隐藏 InViewport 没有 Preview 窗口，已知 Slate 活文本等项会红；本次按要求只跑定向静态/PIE。

## 待用户确认

1. 游戏内截图是否接受新外观。自动检查通过不等于用户验收。
2. 实机截图通过后，另开步骤删除旧 `Dafeiyu_Q` 三件并处理旧源与记录。本轮不删旧资产，不写 issue，不合并集成分支。

## 上色反馈：UV 根因与最终修复（2026-12-22）

用户反馈「UE 的上色错了」。第一轮按亮度误判为「低光 + 基色偏深蓝」，先给 R6 加了专用补亮父材质；后来用 qwen3.8-max 看原 PIE 图与修后图，确认玩家是蓝白碎块/马赛克，没有五官与围裙分区，不是暗、不是小。第一轮的 UV「无错」结论与亮度档位作废。

- 直接读 UE 真实 UV：在 8135 用 `-ExecutePythonScript` 启动脚本，`mesh.get_static_mesh_description(0)` 读 LOD0（顶点 144,183、顶点实例 449,988、三角 149,996、1 节），采 2,000 三角的 6,000 个顶点实例写 `Tools/out/uvfix/ue_uv_sample.json`。首批样本：UE pos `[-60.971218,-6.108090,-60.949905]`、uv `(0.985080,0.291788)`；源 OBJ 同位置（UE 导入把 Y 镜像，按 `x,-y,z` 对回）uv `(0.985080,0.708212)`，正好 V=1-v。按同位置全部源顶点比对（有重复位置，避免 KDTree 任取一个造成假红），6,000/6,000 都匹配 `(u,1-v)`。所以根因是 UE OBJ 导入器翻转 V，而候选预览与源 glTF 按原 V，整张贴图被上下颠倒采样。v=144,183 与 vt=144,180、索引独立，但 UE 读到的 UV 与源 `v→vt` 映射一致；不是索引错配。
- 修复：`Tools/import_135_dafeiyu_r6.py --prepare` 现在按 face 的 v→vt 单值映射把 vt 重排为每顶点一条（144,183 条，3 个重复 UV），面写 `i/i/i`，并预翻转 `vt.y=1-v`；`prepare.json` 记 `uv_vertex_aligned=true`、`uv_v_flipped_for_ue=true`。重新 `--prepare` 后，用该 OBJ 删除并重导正式 `SM_Player_Dafeiyu_Q_R6`（槽 `dafeiyu_q_r6_mat`、LOD 149,996/37,499/12,000、阈值 [1,0.3,0.1]），重指 `BP_PlayerCharacter.BodyMesh` 并保存；基色、`dafeiyu_q_r6_mat`、`M_R6_Player_Color` 未重建。
- 修后回读：同法再读 `ue_uv_sample_after.json`，首样本 uv `(0.985080,0.708212)`，6,000/6,000 样本与源 `(u,v)` 相同；LOD0 顶点 144,183、顶点实例 449,988、三角 149,996。新网格 6,989,371 字节 / `f29e99b0b754da6fac115cfcf4292a58b6d7ceac2017b2e1ef54c6d6c119c63b`，`BP_PlayerCharacter` 1,234,783 / `7f319a060274835faada3cb412ff4e13960ae6d341441c6492ad82678713c808`；`M_R6_Player_Color` 与 `dafeiyu_q_r6_mat` 字节未变。
- 视觉复核：`bailian_vision.py --model qwen3.8-max` 对照修前/修后（`Tools/out/r6_135_uvfix2/uv2_before_orig_a_crop_x3.png`、`uv2_after_fixed_a_crop_x3.png`）与候选俯视/正面图，修后蓝发、白色头饰/裙边、深蓝鳍尾、裙面橙金纹样都出现，碎块迷彩消失，无镜像/破洞，颜色不偏暗、无脏白/过曝，只有发面细白线等轻微接缝。正式资产修后再拍 `Tools/out/r6_135_uvfix_final/final_auto_a_crop_x3.png`（auto LOD）、`final_lod0_a_crop_x3.png`、`final_lod2_a_crop_x3.png`（整窗/视口同目录），qwen 逐图确认三档一致、正是候选角色（回复 `vision_final_result.txt`）。`M_R6_Player_Color` 的 `EmissiveBoost=2.3` 在 UV 修对后保留；qwen 判为自然，不再改参数。
- 门禁：`round2_check --phases playermodel --tag r6_135_uvfix` PASS 15/15（`Tools/out/round2_check_r6_135_uvfix_20261222-132508_report.txt`）；`round2_gate.player_model_check` PASS 问题 0；`python Tools/playcheck.py` PASS；`check_asset_hash record --force` → `backup` → `verify` PASS checked=37，manifest `A717887542EFF780DE5EDB0DFDC916C27543C2A6C10F14BFF7E392FE8D473507`。读 UV 的 `-ExecutePythonScript` 启动器会自行退出；最终只剩主编辑器 23972。全量 `verify_gate` 仍因前轮 MCP 卡住未跑完，本轮用定向门禁替代。

## 旧大肥鱼清理（2026-12-22）

用户确认修后实机图后要求旧版大肥鱼删掉、只保留新模型。分支先 fast-forward 合入 `r6/135-136-integration` tip `2ca2c20`，再开始清理。

- 旧引擎资产：在唯一隐藏编辑器 8135 用 `AssetTools.delete` 删除 `/Game/Game/Player/Dafeiyu_Q/{SM_Player_Dafeiyu_Q,dafeiyu_q_mat,dafeiyu_q_basecolor}`，三次都返回 True；删后 `exists` 全为 False，`Content/Game/Player/Dafeiyu_Q/README.md` 与空目录用文件系统删除。删前 referencers：网格无引用；材质只被旧网格引用；贴图只被旧材质引用；`BP_PlayerCharacter` 不引用旧目录。
- 旧源与备份：删掉 `设计/美术/Q版AI娘/3D/hunyuan_dafeiyu_q_web.glb`、`hunyuan_dafeiyu_q_preview.png`、`hunyuan_dafeiyu_q_result.png`、`hunyuan_dafeiyu_q_setup.png`、`ref_dafeiyu_whale_q_front.png` 和 `Tools/out/backup/{SM_Player_Dafeiyu_Q,dafeiyu_q_basecolor,dafeiyu_q_mat}.uasset`。记录保留并标历史：`3D/大肥鱼鲸鱼娘模型生成记录.md`、`3D/模型生成记录.md` 的 #127 节、`生成记录/hunyuan_dafeiyu_q_work.json`、`记录/旧版对照离线检查.json`；候选 README、生成记录、3D README、`Tools/README.md`、`模块记录.md` 已同步。
- 候选 manifest：`user_visual_approval.old_asset_deletion_approved=true`，加 `old_asset_deletion_approved_on=2026-12-22`；`in_game_visual_review=approved_after_color_fix_2026-12-22`；加 `old_asset_cleanup` 清单，旧来源路径标为历史；`README.md`、`记录/生成记录.md`、`记录/旧版对照离线检查.json`、检查工具与测试的 bytes/SHA-256 以及 `SHA256SUMS.txt` 已重发。`r6_135_dafeiyu_candidate_check.py --records` 通过。
- 新玩家回读：`dafeiyu_q_r6_mat` 父 `M_R6_Player_Color`、`Param=dafeiyu_q_r6_basecolor`、`Brightness=1.0`、`EmissiveBoost=2.3`；网格槽 `dafeiyu_q_r6_mat`；`BodyMesh` 仍为 `SM_Player_Dafeiyu_Q_R6` + `dafeiyu_q_r6_mat`，缩放 1.0、相对 Z 0。`BP_PlayerCharacter` 的依赖不含 `/Game/Game/Player/Dafeiyu_Q/`。旧 Dafeiyu_Q 三件的 `exists` 全 False。
- 门禁：`round2_gate.player_model_check` 新增「旧 Dafeiyu_Q 三件必须不存在」与「BP 依赖不含旧目录」检查，并删 `check_asset_hash.ASSETS` 的旧三件；`round2_check.py --phases playermodel` 新增旧三件不存在断言。`round2_check --phases playermodel --tag r6_135_cleanup` PASS 15/15（报告 `Tools/out/round2_check_r6_135_cleanup_20261222-100033_report.txt`）；`round2_gate.player_model_check` 直接调用 PASS 问题 0；`python Tools/playcheck.py` PASS；`check_asset_hash record --force` → `backup` → `verify` PASS checked=37（manifest `EA89607D9CE89F9410B98B04B189C36D0F858FAF91EAC79F12535084984871A7`（UV 修复后基线见上节））。全量 `verify_gate` 本轮未跑；上一轮两次在 MCP 上卡住，本轮用以上定向门禁代替。
- 范围：#136 的旧镰刀/旧子弹未动；未合并、未 push；隐藏 8135 已关闭。