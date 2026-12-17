# 49: T11 混元 3D 模型：Grok、GLM（父 #38）

**What to build:** 用腾讯云混元 3D 以 GPT 模型为基准生成 Grok、GLM 的 Q 版模型并导入工程，替换现有外观。

**Status:** done（commit 5b7c879）

- [x] 生成 Grok、GLM 的 Q 版模型：API 额度未开通，改在混元 3D 网页端免费额度生成，四个 GLB 在 `设计/美术/Q版AI娘/3D/`
- [x] 导入并替换外观：高模降面到 15 万面带贴图导入 `SM_Grok_Q` / `SM_GLM_Q`，引擎内三级 LOD，材质走 `M_Q_Char` 实例，占位 `SM_GPT_Q_Bailong_V7` 已松开
- [x] 源文件与生成记录入库，取舍写在 `设计/美术/Q版AI娘/3D/模型生成记录.md`
- [x] 门禁判据补 LOD0 面数上限与 LOD 级数下限，`HUNYUAN 外观 2/2 对，问题=0`

遗留：受击、攻击、死亡、Grok 冲锋、头目出场五段动作仍缺，记在票 24；两个 web 高模入库使仓库增约 134MB。

复现：`python Tools/glb_to_obj.py <GLB> <输出目录>` 出 OBJ+MTL+贴图，pymeshlab 降面到 15 万，`StaticMeshTools.import_file` 进 `/Game/Game/Characters/<名>_Q`，再按 `模型生成记录.md` 后 4 步接材质与 LOD。