# R6 #136 最终清理与审计（2026-12-22）

用户确认鲸尾刃与小鲸鱼弹后，要求删除旧武器与旧玩家资产。分支 `r6/136-whale-preview` 已合入 `r6/135-136-integration` `fc63f905`（合并提交 `c2f7ba9`）。清理在唯一隐藏编辑器 8137 完成，随后关闭 8137。

## 删除清单

UE 资产（`AssetTools.delete` 均返回 `True`，删后 `exists` 全为 False）：
- 旧武器 6 件：`/Game/Game/Weapons/SM_Scythe`、`SM_Bullet`、`M_Scythe`、`M_Bullet`、`T_Scythe_BaseColor`、`T_Bullet_BaseColor`。
- 旧玩家根资产 10 件：`/Game/Game/Player/M_Player_Dafeiyu`、`M_Player_Dafeiyu_3D`、`M_Player_Dafeiyu_Hunyuan`、`SM_Player_Dafeiyu`、`SM_Player_Dafeiyu_Hunyuan`、`T_Player_Dafeiyu`、`T_Player_Dafeiyu_3D`、`T_Player_Dafeiyu_Hunyuan_BaseColor`、`T_Player_Dafeiyu_Hunyuan_MR`、`T_Player_Dafeiyu_Hunyuan_N`。
- 旧武器备份 6 件：`Tools/out/backup/{SM_Scythe,SM_Bullet,M_Scythe,M_Bullet,T_Scythe_BaseColor,T_Bullet_BaseColor}.uasset`。
- 旧源与说明 7 件：`设计/美术/武器源/{SM_Scythe.obj,SM_Bullet.obj,T_Scythe_BaseColor.png,T_Bullet_BaseColor.png,weapon_art_manifest.json,README.md}`（空目录已移除）与 `Tools/gen_weapon_models.py`。

## 引用处理与回读

- 清理前 `BP_EnemyProjectile.ProjectileMesh` 仍用旧 `SM_Bullet` + `M_Kenney_colorRed` override。已切到 `SM_WhaleProjectile` + `M_WhaleProjectile`，RelativeLocation=(0,0,0)、RelativeRotation=(0,0,0)、RelativeScale3D=(2,2,2)、CastShadow=false、bVisible=true、bGenerateOverlapEvents=false、Mobility=Movable 全部读回不变；依赖只剩 `/Game/Game/Weapons/SM_WhaleProjectile`、`/Game/Game/Weapons/M_WhaleProjectile` 与 `/Script/BigFishRoguelike`。
- 清理前旧 `M_Player_Dafeiyu` 唯一活跃引用是 `BP_PlayerCharacter` 的隐藏 `Portrait`（`MaterialBillboardComponent`，bVisible=false，elements[0].material=M_Player_Dafeiyu）。检查了 7 张蓝图图（UserConstructionScript、TryApplyRunInit、FireOpeningShot、UpdateRunAnim、InitAnimParams、UpdateIdleAnim、EventGraph），没有任何节点引用 Portrait。已用 `ActorTools.remove_component` 移除该隐藏组件，编译并保存 BP；保存后该旧材质 referencers 为空，BP 依赖不再含旧玩家资产。证据见 `inspect_player_components.log`、`inspect_portrait_graphs.log`、`inspect_after_portrait.log`、`apply2.log` 与 `portrait_removal_evidence.json`。
- 重编 `BP_EnemyProjectile` 后 `BP_GameConfig.GptFanProjectileClass` 一度读回 `/Engine/Transient.BP_EnemyProjectile_C_0`；已重绑并保存为 `/Game/Game/Weapons/BP_EnemyProjectile.Default__BP_EnemyProjectile_C`，最终静态检查 25 字段问题 0。`BP_GameConfig` 磁盘字节未变（C8A1578D…）。
- C++ `BigFishWeaponBase.cpp` 默认静态网格从旧 `SM_Scythe` 改为 `SM_WhaleTailBlade`，日志文本同步；`Tools/setup_123_gpt_skills.py` 的敌人弹 setup 改为鲸鱼网格/材质。UBT `BigFishRoguelikeEditor Win64 Development` 重编 `Result: Succeeded`（`build_after_cpp.log`）。
- 清理后对 `Content` 全部 uasset/umap 做名字边界字节扫描：16 个被删资产名全部 0 命中；`M_Kenney_colorRed` 仍被 `SM_Flower_RedA` 使用，保留。`Source` 旧武器资产名 0 命中。
- 白龙：`Content/Game/Characters` 仅 `GPT_Q_Bailong_V7`（5 个资产）；没有找到独立的“变色白龙”资产，`docs` 仅有历史文字记录；本轮不改 V7。

## 验证

- `round2_gate.py` 全量静态：`ROUND2_STATIC PASS problems=0`（`round2_static_final.log`；`WEAPON_MODELS whale_tail=1 whale_projectile=1 textures=4 问题=0`、`PLAYER_MODEL` 问题 0、`GPT_SKILL_GATE config_fields=25 problems=0`）。
- `round2_check.py --phases weaponmodels --tag r6_136_cleanup --evidence-dir Tools/out/r6_136_cleanup/pie`：**36/36 PASS**（`pie_weaponmodels.log` / `round2_check_cleanup_report.txt`）。含旧武器 6 件 `exists` False 断言；PIE 零蓝图运行时错误（Error=0、AccessedNone=0、BPRuntimeError=0、PIEError=0）。2/3/4 刃等角、速率 176.4–181.7°/s、数值不变；鲸鱼弹 6/6 新网格、飞行/朝向通过。
- `python Tools/playcheck.py`：**PASS**（`playcheck_final.log`，23 步含 #135 候选记录检查）。
- 资产字节基线：`check_asset_hash.py record --force` → `backup` → `verify`：`RESULT PASS checked=39 manifest=A2A049B4B62A619237510D3261188EB06BDFF3D9C3D357774E8A1E2E44A11723`（`baseline_*.log`、`Tools/out/asset-baseline.json`、`Tools/out/backup/`）。
- 清理后新 PIE 截图：`screenshots/after_cleanup_blade_default.png`、`after_cleanup_orbit4_a.png`、`after_cleanup_whale_projectile_a.png`（2598×1216，来自 Slate 主窗口截屏裁剪的 8137 PIE 视口）。该模型不能读图，造型观感仍交用户目视。

## 未验

- 未跑包含 `verify_pie.py` 与 `sim_full_run.py` 的全量 `verify_gate`；未重跑 `round2_check --phases playermodel`（隐藏 InViewport 无独立 Preview 窗口）。
- 敌人鲸鱼弹只做了 CDO/依赖读回与静态 setup 更新，未单独 PIE 实拍敌人弹；其碰撞/尺寸/速度/伤害/轨迹代码未改。
- 旧源的历史候选工具（`gen_whale_weapon_candidates.py` 等）与 `import_136_whale_preview.py` 依赖已删旧资产，只保留作来源/使用档案，不再重跑；候选目录 `设计/美术/武器候选/R6_136_鲸尾武器` 保留。
- 未 push、未合并集成分支、未改 issue。
