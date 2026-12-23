武器与统一投射物。武器继承 BP_WeaponBase。

- `SM_WhaleTailBlade`、`M_WhaleTailBlade`、`T_WhaleTailBlade_BaseColor`、`T_WhaleTailBlade_Emissive`：鲸尾环绕刃，3828 三角面，本地包围盒 x -79.5..88.0、y ±46.07、z ±7.39 cm，尾叶朝 +X。`BP_WeaponBase.BladeMesh`、`BP_OrbitBlade.BladeMesh` 与 C++ `AWeaponBase` 构造默认均指向它。
- `SM_WhaleProjectile`、`M_WhaleProjectile`、`T_WhaleProjectile_BaseColor`、`T_WhaleProjectile_Emissive`：小鲸鱼弹，3928 三角面，本地包围盒 x -30.0..32.0、y ±7.42、z ±7.8 cm，鲸头朝 +X。`BP_OpeningProjectile.Body` 与 `BP_EnemyProjectile.ProjectileMesh` 指它；敌人弹缩放 2 倍、相对旋转 0、不投影，OverrideMaterials 同用 `M_WhaleProjectile`。朝向瞄准与飞行行为未改。
- 来源：程序化原创，CC0-1.0。源 OBJ、四张 1024² 基色/自发光 PNG、`candidate_manifest.json` 与记录在 `设计/美术/武器候选/R6_136_鲸尾武器/`；材质各 6 个表达式（基色直连 BaseColor、自发光贴图乘强度 1.5/1.3、粗糙度/金属度 0.34/0.10 与 0.30/0.05）。预览与最终清理证据在 `docs/r6-136-whale-preview/` 与 `docs/r6-136-cleanup/`。
- 旧有柄镰刀、旧子弹与旧材质/贴图/源文件已删除（用户 2026-12-22 批准）；关闭旧资产的回滚不再可用。
