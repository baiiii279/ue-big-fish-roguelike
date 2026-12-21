# 技能源

#123 GPT 技能预警网格的源文件。程序化生成，属于本项目原创，按 CC0-1.0 随仓库使用。

生成：`python Tools/gen_123_gpt_skill_meshes.py`。脚本只用标准库；固定几何无随机，重复运行逐字节一致。

| 网格源 | 三角面 | 本地包围盒 cm | 用途 |
|---|---:|---|---|
| SM_GptSkillFan.obj | 24 | x 0..100，y ±50，z 0 | 扇形预警，对称轴 +X，总角 60°，半径 100 |
| SM_GptSkillLane.obj | 2 | x 0..100，y ±100，z 0 | 冲锋条预警，轴心在起点，向 +X，长度 100、宽 200 |

两个网格都在 XY 平面、轴心在原点、法线 +Z。导入后组件覆盖材质 `M_DustRing`；扇形按 `Range/100` 在 XY 同步缩放，冲锋条按 `Range/100` 缩 X、Y 保持 1。

编辑器导入用 `StaticMeshTools.import_file(folder_path="/Game/Game/Art/Env", import_materials=False, import_textures=False, combine_meshes=True)`，源文件是本目录的 OBJ，导入参数与包围盒见 `gpt_skill_warning_meshes.json`。
