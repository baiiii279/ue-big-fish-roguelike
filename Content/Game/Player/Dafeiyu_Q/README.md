# Dafeiyu_Q

玩家大肥鱼的新 Q 版外观，源模型为 #126 生成的 `设计/美术/Q版AI娘/3D/hunyuan_dafeiyu_q_web.glb`。

资产与入库参数：

- 网格 `SM_Player_Dafeiyu_Q`：源 GLB 1,970,038 三角面，经 `Tools/glb_to_obj.py` 转 OBJ 后用 pymeshlab `meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=150000, planarquadric=True)` 降到 150,000 面（199,239 顶点、196,733 UV、199,239 法线），保留 UV、法线与贴图。
- 贴图 `dafeiyu_q_basecolor`：源 GLB 内嵌 4096×4096 baseColor JPEG 原样导入。
- 材质 `dafeiyu_q_mat`：MaterialInstanceConstant，父材质 `/Game/Game/Characters/M_Q_Char`，`Param` 指向 `dafeiyu_q_basecolor`；不改共享主材质，Grok/GLM 实例保持原贴图。
- 落地：OBJ 顶点沿 Z 下移 82.639744 后导入；`BP_PlayerCharacter.BodyMesh` 缩放 1.2100715，世界高 140cm，玩家站立 Z=100 时静止脚底世界 Z≈0，既有 Bob 动画仍围绕 0 摆动。
- 生成与许可：由用户混元 3D 账号生成（#126），非第三方下载素材；生成记录见 `设计/美术/Q版AI娘/3D/大肥鱼鲸鱼娘模型生成记录.md`，归属本项目使用。
- 复现：`python Tools/import_127_player_model.py`（需 8127 MCP 与降面源）；源与完整参数见 `设计/美术/Q版AI娘/3D/模型生成记录.md` #127 节。

已入库回读（2026-12-20）：`SM_Player_Dafeiyu_Q` 槽 `dafeiyu_q_mat`、LOD0 149,327 三角面、3 级 LOD、导入后 Z 跨度 115.685314（min -82.629417 / max 33.055897）；`dafeiyu_q_mat` 为 `M_Q_Char` 的 MaterialInstanceConstant，`Param` = `dafeiyu_q_basecolor`（4096×4096）；`BP_PlayerCharacter.BodyMesh` StaticMesh/OverrideMaterials/RelativeScale3D 1.2100715 指向新资产，世界高 139.99cm，待机脚底世界 Z 在 ±6cm 既有弹跳内。

资产 SHA-256：`SM_Player_Dafeiyu_Q.uasset` `696a39e7c06c566e861d251f06cee5f76bba008584aed964cfe46ddd1ce8ab5f`（8,175,864 字节）；`dafeiyu_q_mat.uasset` `515e738903e98a69dd0881fe3ce64c4fbfaa99246a8ea77c9300bb88eb091627`（15,889 字节）；`dafeiyu_q_basecolor.uasset` `06f52491eeda6f7cffd9ebbcca2369203354d94301439b388360f52aba565b15`（5,361,262 字节）。
