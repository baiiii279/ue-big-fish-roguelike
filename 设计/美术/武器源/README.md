# 武器源

#129 镰刀与子弹的源文件。全部由仓库内脚本程序化生成，属于本项目原创，按 CC0-1.0 随仓库使用；没有外部下载、没有第三方署名要求，未使用混元或其它在线生成。

生成：`python Tools/gen_weapon_models.py`。脚本用 Pillow/numpy 写 OBJ 与 PNG，固定随机种子 12901/12902，结果可重复。

| 资产 | 网格源 | 贴图源 | 三角面 | 本地包围盒 cm |
|---|---|---:|---:|---|
| SM_Scythe | SM_Scythe.obj | T_Scythe_BaseColor.png | 368 | x -79.5..88.0，y ±46.07，z ±7.39 |
| SM_Bullet | SM_Bullet.obj | T_Bullet_BaseColor.png | 320 | x -30.0..32.0，y ±7.42，z ±7.8 |

坐标与朝向：UE 坐标，X 向前，Y 向右，Z 向上，单位厘米。镰刀刃尖与子弹弹头都朝本地 +X，组件相对旋转为 0，相对缩放为 (1,1,1)。镰刀是横向低模：木柄、握把、金属箍、金色饰环、弯曲刃；子弹是弹壳、铜弹头、尾部深色收口和一圈青色发光带。

UV 图集按列分带。镰刀贴图：皮革 0–0.10，木 0.10–0.45，钢 0.45–0.80，铁 0.80–0.90，金 0.90–1.0。子弹贴图：黄铜 0–0.42，红铜 0.42–0.72，青色发光 0.72–0.88，深铁 0.88–1.0。

## 导入记录

全部通过编辑器 MCP 工具导入，未手改 uasset。`UE_MCP_URL=http://127.0.0.1:8129/mcp`，编辑器 `-culture=en`。

- 贴图：`TextureTools.import_file(folder_path="/Game/Game/Weapons", asset_name="T_Scythe_BaseColor"/"T_Bullet_BaseColor", source_file=<上面 PNG 的绝对路径>)`；导入后 512×512 / 256×256，RGB。
- 静态网格：`StaticMeshTools.import_file(folder_path="/Game/Game/Weapons", asset_name="SM_Scythe"/"SM_Bullet", source_file=<上面 OBJ 的绝对路径>, import_materials=False, import_textures=False, combine_meshes=True)`。OBJ 已是厘米比例，不再乘缩放。
- 材质：`MaterialTools.create_material("/Game/Game/Weapons", "M_Scythe"/"M_Bullet")`；各加一个 TextureSample2D 采样对应基色贴图，直接接 BaseColor；M_Bullet 同时把同一采样接 EmissiveColor 让青色带发光。M_Scythe 另接 Roughness 0.45 与 Metallic 0.15；M_Bullet 接 Roughness 0.35、Metallic 0.4。DefaultLit/Opaque。
- 赋材质：`StaticMeshTools.set_material(mesh, slot, material)`，两个网格各 1 个材料槽，均填正式材质，未留默认材质。

完整数值见同目录 `weapon_art_manifest.json`。
## R6 #136 鲸尾预览导入

用户 2026-12-21 指定先做实机试用预览，不算最终验收，旧模型保留。候选源为 `设计/美术/武器候选/R6_136_鲸尾武器/` 的 `SM_WhaleTailBlade_Candidate.obj`、`SM_WhaleProjectile_Candidate.obj` 与四张 1024² PNG，程序化原创、CC0-1.0；旧源文件未改。

通过编辑器 MCP 导入 `SM_WhaleTailBlade`、`SM_WhaleProjectile`、`M_WhaleTailBlade`、`M_WhaleProjectile`、`T_WhaleTailBlade_BaseColor`、`T_WhaleTailBlade_Emissive`、`T_WhaleProjectile_BaseColor`、`T_WhaleProjectile_Emissive`。导入脚本 `Tools/import_136_whale_preview.py`，使用 `StaticMeshTools.import_file(import_materials=False, import_textures=False, combine_meshes=True)` 与 `TextureTools.import_file`；材质各 6 个表达式，基色直连 BaseColor，自发光贴图乘强度接 EmissiveColor，粗糙度与金属度用 Constant。

接线：`BP_WeaponBase.BladeMesh` 与 `BP_OrbitBlade.BladeMesh` → `SM_WhaleTailBlade`，`BP_OpeningProjectile.Body` → `SM_WhaleProjectile`；相对旋转 0、缩放 1、位置 0，未设覆盖材质。`SM_Scythe`/`SM_Bullet`/`M_Scythe`/`M_Bullet` 及旧贴图仍在，回滚不依赖候选源。
