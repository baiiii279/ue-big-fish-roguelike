# Env

环境美术资产。

- `M_Grass_LowPoly`：`L_Arena` Floor 的草地材质，Opaque/DefaultLit。`T_Grass_Diff` 以 UV 48 采样，Desaturation 0.65 后乘色调 (0.72, 0.98, 0.68)；再与 UV 4、Desaturation 0.65 的同一贴图按 Alpha 0.30 Lerp。`T_Grass_Normal` 以 UV 48 和 `SAMPLERTYPE_Normal` 接 MP_Normal，Roughness Constant 0.85。
- `T_Grass_Diff`、`T_Grass_Normal`：Poly Haven `leafy_grass` 2K 草贴图。素材页 https://polyhaven.com/a/leafy_grass ，许可 https://polyhaven.com/license 为 CC0（公有领域，可商用，不要求署名）。原始 JPG 来自 https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/leafy_grass/leafy_grass_diff_2k.jpg 与 https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/leafy_grass/leafy_grass_nor_dx_2k.jpg ，存放在仓库外 `D:\Projects\BigFishRoguelike-sources\polyhaven\leafy_grass\`，未放进 `Content/`。
- 导入读数：两张均为 2048×2048、`TA_Wrap`。`T_Grass_Diff` 是 sRGB、`TC_Default`；`T_Grass_Normal` 是 nor_dx（UE DirectX 法线）、sRGB 关、`TC_Normalmap`、`bFlipGreenChannel=false`。同目录 rough 原始 JPG 仅下载备查，未导入。

## Kenney Nature Kit 地标

- 来源：Kenney `Nature Kit 2.1`，页面 https://kenney.nl/assets/nature-kit ，许可 CC0（https://creativecommons.org/publicdomain/zero/1.0/ ），可个人、教学、商业使用，署名非强制。压缩包和 `License.txt` 留在仓库外 `D:\Projects\BigFishRoguelike-sources\kenney-nature-kit\`；原始 zip SHA-256 `FA7974A0D342BFE63C38664BA9F8EC1A4AAB8EA25F099BDC56870E33588C4D9D`。没有导入预览 PNG 或表面贴图，素材包本身也没有表面贴图。
- 8 个地标网格从 `Models/FBX format/` 导入：`SM_Tree_Default`、`SM_Tree_PineTallB`、`SM_Rock_SmallA`、`SM_Rock_SmallG`、`SM_Stump_Round`、`SM_Grass`、`SM_Flower_RedA`、`SM_Flower_YellowA`。另外导入同包 `SM_Fence_Simple` 作围墙外皮。FBX 在 UE 实测尺寸是调研笔记表值的十分之一，C++ 布置统一把缩放乘 10 后，树高约 1.7–1.9m，与成品目标一致。
- 11 个受光不透明材质 `M_Kenney_woodBark`、`M_Kenney_leafsGreen`、`M_Kenney_woodBarkDark`、`M_Kenney_leafsDark`、`M_Kenney_grass`、`M_Kenney_dirt`、`M_Kenney_woodInner`、`M_Kenney_colorRed`、`M_Kenney_colorYellow`、`M_Kenney_wood`、`M_Kenney_woodDark`。颜色由 MTL 纯色压暗去霓虹，Roughness 0.85，DefaultLit/Opaque，无自发光和贴图采样。
- `AArenaDecor` 父类确定性地在 8 个 HISM 放 106 个实例，固定种子 91091，无碰撞、无 Enemy 标签、不投影、可见。树 8、石 16、树桩 12、草簇 40、花 30；全部实例离出生点至少 300，且在 ±4000 围墙内；大件 36 个两两最近距最小 959.1，最近邻 959.1–1146.4。
- `AArenaWallSkin` 父类用 `SM_Fence_Simple` 的 1 个 HISM 放 160 段木栅，四面各 40 段。段中心线在 ±3900 四边，沿墙 -3900..3900 步长 200，厚度侧朝外，外沿贴齐 ±4000；160 段实例的几何包围范围都在场地边界内且连续无缺口。无碰撞、不投影。`Wall_East/West/North/South` 四个 cube 只作空气墙碰撞代理，网格 `bVisible=false`、位置和缩放未改，内表面 ±4000 与木栅外沿重合。`M_PlayerShadow` 与 `BP_PlayerCharacter.PlayerShadow` 已于改版 5 删除，不恢复投影。
- `SM_DustRing` 是本地生成的 96 三角环面网格，源 OBJ 在仓库外 `D:\Projects\BigFishRoguelike-sources\art91\SM_DustRing.obj`。`M_DustRing` 是 Translucent/Unlit、双面材质，暖灰 Emissive，`Opacity` 标量参数默认 0.55，供反馈对象池运行时淡出。
- `BP_ArenaDecor`、`BP_ArenaWallSkin`、`BP_ArenaFeedback` 分别是上述 C++ 父类的蓝图子类，均放在 `L_Arena`；`BP_ArenaFeedback` 负责沿移动方向前瞻、跟随惯性视野、身体前倾、四片尘圈与十槽命中火星对象池，并由 C++ 父类维护独立的四槽冲击波环池。冲击波环复用 `SM_DustRing` 与 `M_DustRing`，不改写尘圈四槽或火星十槽。运行期新增前倾 3°，不含既有摆角的自报值；含既有摆动实测最大 7.53°，总前倾≤8°。
