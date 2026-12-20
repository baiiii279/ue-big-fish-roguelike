武器与统一投射物。武器继承 BP_WeaponBase。

- `SM_Scythe` 与 `T_Scythe_BaseColor` / `M_Scythe`：环绕镰刀的正式低模、贴图与材质。`BP_WeaponBase.BladeMesh` 默认用它，C++ `AWeaponBase` 构造也指向它；刃尖本地 +X，`AWeaponBase::Tick` 按环绕切线写 actor 朝向。
- `SM_Bullet` 与 `T_Bullet_BaseColor` / `M_Bullet`：统一投射物的正式弹体、贴图与材质。`BP_OpeningProjectile.Body` 用它，弹头本地 +X 跟 actor 朝向，而 actor 朝向来自瞄准。
- 两个来源均为 `Tools/gen_weapon_models.py` 程序化原创，CC0-1.0；源文件、导入参数与 UV 分带记录在 `设计/美术/武器源/README.md` 与 `weapon_art_manifest.json`。
