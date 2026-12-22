# R6 #136 鲸尾刃与小鲸鱼弹：实机试用预览

> 历史预览记录（2026-12-21）。用户随后确认通过并要求清理；2026-12-22 已删除旧武器、旧玩家根资产及旧源，最终状态与审计见 `docs/r6-136-cleanup/README.md`。下文“旧模型保留/未删”仅描述预览当天状态。

2026-12-21 按用户要求做游戏内试用预览，只换外观，不算最终美术验收。旧模型、旧贴图、旧材质、旧源都在，未删除。

## 预览图

全部是隐藏 8136 编辑器里 PIE 运行时的截图，从 Slate 主窗口截图裁出游戏视口；未修改镜头、HUD 或玩法数值。每张约 2598×1216。

- `screenshots/01_blade_default_2.png`：默认 2 把鲸尾环绕刃。
- `screenshots/02_orbit2_a.png`、`03_orbit2_b.png`：2 刃环绕，相隔采样。
- `screenshots/04_orbit3_a.png`、`05_orbit3_b.png`：3 刃环绕，相隔采样。
- `screenshots/06_orbit4_a.png`、`07_orbit4_b.png`：4 刃环绕，相隔采样。
- `screenshots/08_whale_projectile_a.png`、`09_whale_projectile_b.png`：鲸鱼弹沿 +Y 瞄准方向飞行，相隔约 0.25s。

同目录保留最终 `round2_check_preview3_report.txt`、`pie_weaponmodels3.log`、`round2_static.log`、`import_report.json`。原始未裁图、slate 快照与全部日志在 `Tools/out/r6_136_preview/`（忽略入库）。

## 接线与资产

- 新资产在 `/Game/Game/Weapons/`：`SM_WhaleTailBlade`、`SM_WhaleProjectile`、`M_WhaleTailBlade`、`M_WhaleProjectile`、四张 `T_Whale*` 贴图。
- 网格：鲸尾刃 3828 三角面，本地包围盒 x -79.5..88.0、y ±46.07、z ±7.39 cm；鲸鱼弹 3928 三角面，x -30.0..32.0、y ±7.42、z ±7.8 cm。两者 +X 向前，1 个材料槽。
- 贴图 1024×1024 Texture2D。材质各 6 个表达式：BaseColor 直连基色 TextureSample；Emissive 贴图乘强度（刃 1.5、弹 1.3）；Roughness/Metallic 为 Constant（刃 0.34/0.10、弹 0.30/0.05）。
- `BP_WeaponBase.BladeMesh` 指 `SM_WhaleTailBlade`；`BP_OrbitBlade.BladeMesh` 继承同一模板并读回为新网格（该包字节未变）；`BP_OpeningProjectile.Body` 指 `SM_WhaleProjectile`。组件相对旋转 0、缩放 1、位置 0、无覆盖材质；未动碰撞、配置或 C++。
- 旧 `SM_Scythe`、`SM_Bullet`、`M_Scythe`、`M_Bullet`、`T_Scythe_BaseColor`、`T_Bullet_BaseColor` 与旧源文件哈希未变；`BP_EnemyProjectile` 仍用旧 `SM_Bullet`。

## 验证

- 静态：`WEAPON_MODELS scythe=1 bullet=1 textures=4 问题=0`；`round2_gate.py` 输出 `ROUND2_STATIC PASS problems=0`；`playcheck.py` PASS。实现前同一检查 16 条 FAIL（缺新资产、蓝图仍旧引用、文档缺记录）。
- PIE：`round2_check.py --phases weaponmodels --tag r6_136_preview3` **35/35 PASS**，零蓝图运行时错误。默认 2 刃 2/2 为 `SM_WhaleTailBlade`，刃尖朝向最大偏角 0.00°（216 样本），214 段弦方向一致；数值仍为半径 140、角速度 180、伤害 8、接触半径 40、命中间隔 0.40。
- 鲸鱼弹：6/6 为 `SM_WhaleProjectile`，速度与 actor 前向、瞄准 +Y 夹角均 ≤3°，18 次位置位移采样最大 983.6cm；Damage=2、Speed=1100、MaxRange=1000 不变。
- 2/3/4 刃：通过临时 CDO `OrbitBladeCount` 分别启动，运行期实测极角间隔 180.54/179.46、120.06/120.01/119.93、91.16/88.49/90.00/90.35°，SlotAngle 等角；OrbitAngle 速率 177.8–181.2°/s。测试后临时值已还原。
- 字节基线：`check_asset_hash.py record --force` → `backup` → `verify` → `RESULT PASS checked=47 manifest=FC5C1A9E905E2A696CC5D7D5EC47F31DA8365FC1789FD66235D3B76777D385C3`。

## 未验

- 本分支模型不能读图，截图的造型、配色、大小与俯视可读性未由我目视判断；请用户看实机图决定是否通过或调整，自动门禁通过不是验收。
- 只跑定向静态与 PIE，未跑包含 `verify_pie`/`sim_full_run` 的全量 `verify_gate`；既有 `blade_formation_pie.py` 的真实升级选卡流程未在本轮重跑。
- 最终删除旧资产只在用户明确通过实机预览后另做；本轮未合并进集成分支、未 push、未改 issue。
