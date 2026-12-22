# Dafeiyu_Q_R6

玩家大肥鱼 R6 Q 版外观。源模型是用户 2026-12-21 通过的候选 `设计/美术/Q版AI娘/3D/R6_Dafeiyu_Q_Candidate/candidate/dafeiyu_q_r6_candidate_180cm.glb`（SHA-256 `2c6af891168a67237c5f8860fb83f4880e01eefbd4f5dae3742e8b4136b7955c`）。旧 `Dafeiyu_Q` 引擎三件与旧源文件已于 2026-12-22 用户确认修后图后删除，来源文字记录保留。

- 网格 `SM_Player_Dafeiyu_Q_R6`：候选 1,999,892 三角面经 `Tools/import_135_dafeiyu_r6.py --prepare` 降为 149,999 面 OBJ（144,183 顶点、144,183 UV、144,183 法线；vt 按顶点重排、导出前 vt.y 预翻转为 1-v 抵消 UE OBJ 导入的 V 翻转），引擎入库 LOD0 149,996 三角面、3 级 LOD、阈值 `[1, 0.3, 0.1]`。顶点已转 UE 厘米坐标并整体下移，Z 范围 -100..79.99。
- 贴图 `dafeiyu_q_r6_basecolor`：由候选 `source/dafeiyu_q_r6_basecolor.jpg` 导入的 4096×4096 基色。
- 材质 `dafeiyu_q_r6_mat`：MaterialInstanceConstant，父材质 `/Game/Game/Player/Dafeiyu_Q_R6/M_R6_Player_Color`；`Param` = `dafeiyu_q_r6_basecolor`，`Brightness=1.0`，`EmissiveBoost=2.3`。
- 玩家专用父材质 `M_R6_Player_Color`：复制 `M_Q_Char` 的 `Param` 贴图，BaseColor=Tex×`Brightness`，EmissiveColor=Tex×`EmissiveBoost`。共享 `M_Q_Char` 与全局灯光未改；第一轮误判低光时加入，UV 修对后 qwen3.8-max 复核亮度颜色自然、无脏白过曝，保留 EmissiveBoost=2.3。
- `BP_PlayerCharacter.BodyMesh`：StaticMesh 指向新网格，OverrideMaterials 指向新材质，RelativeScale3D=(1,1,1)，RelativeLocation=(0,0,0)。静止世界高 179.99cm；玩家站立 Z=100 时脚底世界 Z≈0。动画图未改，沿用原有待机、移动、受击与弹跳。
- 降面：四边面二次误差带纹理简化 `targetfacenum=150000, planarquadric=True`，保存开顶点法线与 wedge UV；贴图参数只写入 MIC，未改共享主材质。
- `import_135_dafeiyu_r6.py --apply` 还是按 `M_Q_Char` 父级建 MIC；重跑后要按 `docs/r6-135-dafeiyu-import.md` 的「上色反馈：UV 根因与最终修复（2026-12-22）」重做专用父材质和参数。
- 复现：`python Tools/import_135_dafeiyu_r6.py --prepare`，再执行 `python Tools/import_135_dafeiyu_r6.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`（重导加 `--replace` 只删新目录三件资产）。中间 OBJ、MTL、贴图和 `prepare.json` 在 `Tools/out/art-20261221/135_dafeiyu/`，不入库。
- 来源与许可：候选 manifest 与 `记录/生成记录.md` 保留；候选由用户混元账号生成，商用授权和平台条款仍按候选记录待用户确认。

已入库回读（2026-12-21，隐藏编辑器 8135）：槽 `dafeiyu_q_r6_mat`，LOD0 149,996 三角面、3 级 LOD，包围盒 Z -100..79.99（高 179.99cm）；材质实例父级与 `Param` 读回正确；`BodyMesh` 三轴缩放 1.0、相对 Z 0。证据与截图见 `docs/r6-135-dafeiyu-import.md`。

2026-12-22 UV 修复重导后回读：UE LOD0 顶点 144,183、顶点实例 449,988、三角 149,996；顶点实例 0 的 UV `(0.985080,0.708212)` 与源相同，6,000/6,000 采样匹配源 `(u,v)`。3 级 LOD 149,996/37,499/12,000；`qwen3.8-max` 复核正式 PIE 的 auto/LOD0/LOD2 均恢复候选角色，碎块迷彩消失。新网格 6,989,371 字节 / `f29e99b0…`，BP `7f319a06…`。

旧资产清理后回读（2026-12-22）：`/Game/Game/Player/Dafeiyu_Q` 三件 `exists` 全 False；`BP_PlayerCharacter` 依赖只含新目录，不含旧 `Dafeiyu_Q`；`M_R6_Player_Color` 与 `EmissiveBoost=2.3` 保留。旧版清理记录见 `docs/r6-135-dafeiyu-import.md` 的「旧大肥鱼清理」。

2026-12-22 #136 最终清理：Player 根下 10 个旧玩家资产（`M_Player_Dafeiyu*`、`SM_Player_Dafeiyu*`、`T_Player_Dafeiyu*`）已删除；`BP_PlayerCharacter` 的隐藏 `Portrait` MaterialBillboardComponent（旧材质唯一残余引用）已移除，玩家外观仍为 `SM_Player_Dafeiyu_Q_R6` + `dafeiyu_q_r6_mat`。审计见 `docs/r6-136-cleanup/`。
