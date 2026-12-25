# R7 已验证结果

环境：独立工作树 `BigFishRoguelike-R7-Fix`，UE 5.8，离屏 PIE 1280×720。

- 子弹越界：从 x=3880 发射后，子弹位置依次为 3960、4036.9、4111.8、4185.3，越界后约 0.25 秒销毁，没有停在边界。
- 角色朝向：把瞄准设为 +Y 后，首个可见样本 `CurrentYawRot` 为 90°，身体视觉正面也是 90°；镰刀仍走原朝向逻辑。
- 敌人贴身：300cm 外单只普通敌人走到 95.7cm，进入 100cm 接触半径；玩家生命值从 99999 降到 99998。
- 经验球：在 120cm 处生成后，距离依次约 108 → 86.6 → 65.1 → 47.1，经验从 0 变 1，拾取后约 0.2 秒销毁。追随期间原蓝图 Tick 禁用，拾取后重新启用以播放消失动画。
- 镰刀与塔：两座重叠塔的初始生命都为 50，首轮同时到 34，约 7 秒后再次同时到 18；单次伤害为完整 8 点。塔受击间隔来自新的 `TowerBladeCooldownFactor1..8`，并随当前刃角速度缩短。
- 性能：同一套 200 个聚集敌人场景，基线 42.3 FPS，修复后 55.8 FPS；再加 500 个远处经验球，基线 40.5 FPS，修复后 54.4 FPS。最高一版修复后复测为 55.9 / 55.1 FPS。测试时把玩家生命值、敌人生命值和升级经验临时放在内存中的测试值，没有写入资源。
- 果冻海湾主菜单：在隔离编辑器里打开 `L_MainMenu` 后出现新菜单，原 `WBP_MainMenu` 收起，鼠标保持显示。点选武器后游戏实例的 `StartWeaponId` 从 0 变 1，菜单里高亮移到镰刀；触发开始按钮后成功载入 `L_Arena`。菜单内的金币、等级、价格、满级与买不起状态从原控件同步；未改购买逻辑。
- 最终合并验证：主工程 `main` 合并到 `1de95ae` 后重新启动 `L_MainMenu` PIE，`BigFishJellyMenuWidget` 为可见顶层控件、`WBP_MainMenu` 收起、鼠标显示；新收窄立绘已替换，界面仍能读取当前存档（金币 3571）并启用四个强化按钮。再次触发开始按钮，日志确认载入 `L_Arena`。
- 参考眼型复核：在隔离工作树重新打开 `L_MainMenu` PIE，新的圆亮蓝眼立绘显示在主菜单中，原 `WBP_MainMenu` 保持收起。此前人工压眼/拉脸版本被用户否决。
- Qwen 方案复核：按 `variant_specs.json` 的 `qwen_final` 重新渲染正脸和 3/4 视角，眼睛保持正圆、不再用椭圆权重压扁；主菜单截图见 `docs/design/menu-r7-ui/jelly_menu_qwen122.png`。最终合并提交为 `d165cd5`。
- 局内模型同步：把 Qwen 定稿 Blender 模型 Collapse Decimate 到 150000 三角面，以 FBX 重新导入原来的 `SM_Player_Dafeiyu_Q_R6`；关闭 Nanite，恢复 `dafeiyu_q_r6_mat` 材质，并在编辑器内重建 LOD 150000 / 37499 / 12000，屏幕阈值 1.0 / 0.3 / 0.1。PIE 中 `BodyMesh` 指向新资产、角色正常显示，截图为 `docs/design/menu-r7-ui/r7_player_ingame.png`；合并提交 `6525708`。

主工程 `main` 已合并这些修复，当前 HEAD `6525708`。最终脸部参数在 `docs/design/menu-r7-face/variant_specs.json` 的 `qwen_final`，最终立绘在 `docs/design/menu-r7-ui/jelly_mascot.png`，最终主工程截图见 `docs/design/menu-r7-ui/jelly_menu_qwen122.png`，局内角色截图见 `docs/design/menu-r7-ui/r7_player_ingame.png`。

## 2026-12-24 收口回归

- 默认配置：`PlayerMaxHealth 20`、`EnemyNormalHealth 6`、`EnemyContactDamage 1`、`BaseXPToLevel 10`、`FinalBossSpawnTime 720`、`BossCountdownSeconds 180`、`TowerFirstSpawnTime 45`、`TowerSpawnInterval 75`、`TowerCount 8`、`GemPickupRadius 50`、`GemAttractRadius 140`、`GemHomingSpeed 180`、`PlayerMoveSpeed 500`、`TowerMaxHealth1 50`、`TowerMaxHealth8 920`。测试中的临时生命、经验和敌人数值均未写入资源。
- 倒计时逻辑：`GetGlobalCountdown` 在 Elapsed 0 / 450 / 719 / 720 时返回 900 / 450 / 181 / -1；720 秒后交给 Boss 倒计时。`GetMoveSpeedDisplay` 把 500 / 520 显示为 5.0 / 5.2；`FormatTowerToast` 输出“目标塔出现（1/8）”和“目标塔出现（8/8）”。这是默认配置加格式化函数的回归，不是完整 15 分钟手动实玩。
- 游戏与角色：替换后的 `SM_Player_Dafeiyu_Q_R6` 为 3 级 LOD 150000 / 37499 / 12000，阈值 1.0 / 0.3 / 0.1，Nanite 关闭，材质为 `dafeiyu_q_r6_mat`，包围盒高度约 180cm、底边约 -100cm。`L_Arena` PIE 中 `BP_PlayerCharacter_C.BodyMesh` 实际指向该资产；截图见上。
- 淘汰资产清理：源码与当前 Content 文件名检索不到 Grok、GLM、旧白龙或旧大肥鱼占位；R7 的临时 `Dafeiyu_Q_R7`、`Material_0` 和探测脚本已移除。
- R6 的旧 `verify_gate` 和旧验收脚本不在当前 clean 仓库；其中“经验球不吸附”“塔战 30–45 秒”等要求已经被 R7 用户决策取代。本轮以当前 main 的配置检查、函数回归、主菜单/局内 PIE 和 R7 性能基准收口。
- 加速时间线：在内存中临时设置 `PlayerMaxHealth 999999`、`BaseXPToLevel 999999`（不保存资源），把 World Time Dilation 设为 20。日志采样到 Elapsed 21.55 塔 0、118.44 塔 1、214.32 塔 3、504.01 塔 7、600.04 塔 8、696.32 Boss 0、793.05 Boss 1 且塔 0、889.31 Boss 1、900.22 `bRunActive False / bRunEnded True / bWon False / GateMode 3`。确认默认配置的时间线可走完 15 分钟并在 720 秒切到 Boss。首次未屏蔽升级的试跑在 17.42 秒进入 `GateMode 2` 并停表，随后用临时高经验配置重跑；该试跑只验证了升级门控确实会暂停时间线。
- W/S 朝向：修复前在隔离编辑器 `L_Arena` PIE 中用 W 等价输入让角色 x 从 0 到 2.50；`CurrentYawRot` yaw 为 0，但 `BodyMesh` 世界 yaw 约 +90，模型正面（组件局部 +Y 方向）为 -X，与位移相反。把三处 Yaw 默认值改为 -90 并重新编译、重启编辑器后复测：W 等价输入 x 从 0 到 2.43，`CurrentYawRot` yaw 为 0，`BodyMesh` 世界 yaw 约 -90，模型正面约 +X，与位移同向；S 仍沿 -X，朝向逻辑未改。

## 2026-12-25 PR #153 反馈修订

- 经验球不再使用 `GemAttractRadius` 140。把一名普通小怪移到玩家 x=900 处击杀，掉落的经验球在 Elapsed 0.48 时距玩家 891.7cm，之后 0.69/0.92/1.14/1.37/1.60 秒距离约 853.1/813.4/772.1/732.3/690.9cm，最终 5.88 秒消失；从掉落点直接以约 180cm/s 追随。
- 普通刷怪上限：`SpawnCap3`、`SpawnCap4`、`SpawnCap5` 从 150/150/200 改为 100；加速 PIE 到 Elapsed 181.5 时小型怪数量 98，峰值 100；总上限按普通刷怪计。
