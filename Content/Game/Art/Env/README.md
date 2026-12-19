# Env

环境美术资产。

- `M_PlayerShadow`：玩家脚下半透明无光圆影材质，由 `BP_PlayerCharacter` 的 `PlayerShadow` 平面组件引用。
- `M_Grass_LowPoly`：`L_Arena` Floor 的草地材质，Opaque/DefaultLit。`T_Grass_Diff` 以 UV 48 采样，Desaturation 0.65 后乘色调 (0.72, 0.98, 0.68)；再与 UV 4、Desaturation 0.65 的同一贴图按 Alpha 0.30 Lerp。`T_Grass_Normal` 以 UV 48 和 `SAMPLERTYPE_Normal` 接 MP_Normal，Roughness Constant 0.85。
- `T_Grass_Diff`、`T_Grass_Normal`：Poly Haven `leafy_grass` 2K 草贴图。素材页 https://polyhaven.com/a/leafy_grass ，许可 https://polyhaven.com/license 为 CC0（公有领域，可商用，不要求署名）。原始 JPG 来自 https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/leafy_grass/leafy_grass_diff_2k.jpg 与 https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/leafy_grass/leafy_grass_nor_dx_2k.jpg ，存放在仓库外 `D:\Projects\BigFishRoguelike-sources\polyhaven\leafy_grass\`，未放进 `Content/`。
- 导入读数：两张均为 2048×2048、`TA_Wrap`。`T_Grass_Diff` 是 sRGB、`TC_Default`；`T_Grass_Normal` 是 nor_dx（UE DirectX 法线）、sRGB 关、`TC_Normalmap`、`bFlipGreenChannel=false`。同目录 rough 原始 JPG 仅下载备查，未导入。
