武器与统一投射物。武器继承 BP_WeaponBase。

- `SM_Scythe` 与 `T_Scythe_BaseColor` / `M_Scythe`：环绕镰刀的正式低模、贴图与材质。`BP_WeaponBase.BladeMesh` 默认用它，C++ `AWeaponBase` 构造也指向它；刃尖本地 +X，`AWeaponBase::Tick` 按环绕切线写 actor 朝向。
- `SM_Bullet` 与 `T_Bullet_BaseColor` / `M_Bullet`：统一投射物的正式弹体、贴图与材质。`BP_OpeningProjectile.Body` 用它，弹头本地 +X 跟 actor 朝向，而 actor 朝向来自瞄准。
- 两个来源均为 `Tools/gen_weapon_models.py` 程序化原创，CC0-1.0；源文件、导入参数与 UV 分带记录在 `设计/美术/武器源/README.md` 与 `weapon_art_manifest.json`。
## R6 #136 鲸尾预览

- 预览刃 `SM_WhaleTailBlade` 与 `M_WhaleTailBlade`、`T_WhaleTailBlade_BaseColor`、`T_WhaleTailBlade_Emissive`：3828 三角面，本地包围盒 x -79.5..88.0、y ±46.07、z ±7.39 cm，尾叶朝 +X。
- 预览弹 `SM_WhaleProjectile` 与 `M_WhaleProjectile`、`T_WhaleProjectile_BaseColor`、`T_WhaleProjectile_Emissive`：3928 三角面，本地包围盒 x -30.0..32.0、y ±7.42、z ±7.8 cm，鲸头朝 +X。
- `BP_WeaponBase.BladeMesh`、`BP_OrbitBlade.BladeMesh`、`BP_OpeningProjectile.Body` 指预览网格；只换外观，玩法参数与碰撞未改。`M_Scythe`/`M_Bullet`/`SM_Scythe`/`SM_Bullet` 与旧基色贴图保留供回滚，`BP_EnemyProjectile` 仍用 `SM_Bullet`。
- 预览来源为候选目录 `设计/美术/武器候选/R6_136_鲸尾武器/`，导入脚本 `Tools/import_136_whale_preview.py`；旧源与许可记录仍见 `设计/美术/武器源/README.md`。
