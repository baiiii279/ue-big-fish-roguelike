# R8 内容扩展验证

> 2026-12-25 后续调整：目标塔受击间隔、Boss 血条、弹幕预警、血瓶和主菜单玩法说明已更新，后期刷怪和 BGM 优先级也已调整。当前验证见 [战斗体验修正验证](../qa/combat-ux-followup.md)、[最终 Boss 与成长曲线验证](../qa/final-boss-growth-followup.md) 与 [后期压力与最终 Boss 阶段验证](../qa/endgame-balance-followup.md)；下文关于 520 半径环形预警、仅最终 Boss 显示顶部血条、旧 GPT 标题、7200 最终 Boss 生命、100 只刷怪上限和线性小怪成长的记录只代表当时状态。

环境：UE 5.8，R8 隔离工作树，离屏 PIE 1280×720。测试时临时提高玩家生命和升级经验、或提高时间倍率；这些内存改动不保存。

## 六分钟时间线

- 配置：`FinalBossSpawnTime 288`、`BossCountdownSeconds 72`、`TowerFirstSpawnTime 18`、`TowerSpawnInterval 30`、`SpawnTierEnd1..4 = 24 / 72 / 120 / 192`、`GptMaxHealth 7200`。
- 加速 PIE 采样：T28.17 首只 `R8MidBoss1` 700 血、体型 1.12；T86.34 两只；T145.19 三只；T205.43 四只；T268.62 五只且体型到 1.60；T288.70 最终 Boss 7200 血、体型 1.72；未击杀最终 Boss 时 360.74 秒 `bRunEnded True / bWon False`。
- 目标塔数量采样：T20.75 为 1 座、T98.87 为 3 座、T176.3 为 6 座、T253.94 为 8 座，最终 Boss 出场时清掉仍存活的目标塔。
- 最终 Boss 击杀测试：`BigFishWeaponLibrary.deal_player_damage` 击杀最终 Boss 后立即 `bRunEnded True / bWon True`；剩余四只中场仍留在场上。最终 Boss 击杀未增加经验球数量。

## 小怪成长

- 生成时按档成长：1:00 起每档生命 +4%、接触伤害 +2%，约 4:35 到第 5 档封顶。只作用于普通、快速、重型与远程小怪，不作用于 Boss。
- 最终采样中普通怪最大生命出现 6.24 / 6.48 / 6.72 / 6.96 / 7.20，重型出现 16.64 / 17.28 / 17.92 / 18.56 / 19.20；接触伤害出现 1.02 / 1.04 / 1.06 / 1.08 / 1.10。Boss 血量保持各自的固定值。

## 五只中场 Boss

- 共同来源：复用 `BP_Enemy_Normal_C` 和 V7 白龙，头顶 `BOSS I..V`，各自血量 700 / 1100 / 1700 / 2600 / 4000，体型 1.12 / 1.24 / 1.37 / 1.48 / 1.60，移速 125 / 132 / 138 / 144 / 150。
- 技能采样：BOSS I 的 Fan 0.7 秒 / 1400 射程；BOSS II 的 Summon 0.75 秒 / 170 半径和短 Fans；BOSS III 的 Charge 0.65 秒 / 344 距离（820×0.42）与 Fans；BOSS IV 的 Fan 每轮 3 次，首条预警 0.75 秒 / 1700，后续两条各 0.22 秒 / 1700，三条方向每轮依次加 36°；BOSS V 的 Fan 0.75 / 1800、Charge 0.7 / 460、Summon 0.75 / 170，半血加速。
- 击杀 BOSS I：伤害接口返回 700，BOSS 从场上消失，经验球计数从 0 到 21（普通怪同时有击杀），并继续留在当前 run 状态里不重复生成。

## 远程怪

- 两种新远程行为叠加在现有小怪类上：`R8RangedSniper` 的 Charge 预警 0.55 秒 / 1000 射程 / 0°，弹体 1 发、速度 520、射程 1000；`R8RangedFan` 的 Fan 预警 0.65 秒 / 900 射程 / 34°，弹体 3 发、速度 420、射程 900，方向相对中心为 −17°、0°、+17°。
- 0:48 开始按存活上限 40 只从现有刷怪中转换；0.48–2.24 逐步达到 25% 新刷比例。采样远程存活数：T86 6、T145 13、T268 39、T334 40，最高不超过 40。2026-12-25 PR #153 反馈后，普通刷怪上限从 200 降至 100。
- 远程怪在目标距离带内移动并保持点射或三发扇形，命中用现有敌方弹体与玩家受伤入口。预警开始到发射期间不移动、不转向，方向与站位保持到发射。从预警开始到下一次预警开始的周期为点射 2.4 秒、扇形 3.2 秒。转换时不再缩放 Actor，按同档同类普通怪的 75% / 125% 同时调整 `Health` 与 `MaxHealth`，成长值保留。

## 最终 Boss 与性能

- 最终 Boss 仍由原 GPT 出口生成，但技能改为 `LaserWindup → LaserFire → LaserRecover` 与 `RingWindup → RingRecover`。采样到 0.8 秒 / 520 的环形预警、1.0 秒 / 2600 的直线预警和同时存在的 `BigFishLaserBeam`；环形弹体使用现有 `BP_EnemyProjectile_C`。半血以下冷却流速 ×1/0.7。
- 截图 `docs/r8-content/finalboss-laser.png`：能在 PIE 中看到 BOSS I–V 头顶标记和最终 Boss 的蓝色激光。
- 正常时间倍率性能采样：5 只中场、最终 Boss、约 190 个敌人、约 40 只远程怪同屏时，`PerfAvgFPS 57.7`、`PerfLowFPS 31.5`。单次离屏 PIE 采样，不等同于完整性能门槛。

## fix/r8-review 复核

- 环境：2026-12-24，UE 5.8，隔离工作树 `D:\Projects\BigFishRoguelike-R8`，分支 `fix/r8-review`，离屏 PIE 1280×720。测试只改内存中的玩家生命、经验与时间倍率，不保存资源。
- 编译：`BigFishRoguelikeEditor Win64 Development` 成功；`BigFishRunLibrary.cpp` 无新增编译警告。最近一次 PIE 会话开始后日志中没有 Error。
- Boss 配色：六只 Boss 的 `BodyMesh` 0 号槽都是 `MaterialInstanceDynamic`，`BaseColorFactor` 实测值如下。截图 `boss-tints.png` 中颜色可见；截图时隐藏了其他敌人并把六只 Boss 临时摆到玩家周围，仅在内存中操作，不写回资源。

| Boss | 颜色 | BaseColorFactor |
| --- | --- | --- |
| BOSS I | 浅青 | 0.20 / 0.85 / 1.00 |
| BOSS II | 靛蓝 | 0.12 / 0.18 / 0.95 |
| BOSS III | 金橙 | 1.00 / 0.60 / 0.06 |
| BOSS IV | 珊瑚红 | 1.00 / 0.16 / 0.18 |
| BOSS V | 紫 | 0.62 / 0.18 / 1.00 |
| FINAL | 燃橙 / 暗金 | 0.55 / 0.24 / 0.02 |

- 受击闪白：对 BOSS I 调用 `BeginEnemyHitFlash`，0 号槽从动态实例切到 `M_HitFlash`，结束后恢复为原动态实例，`BaseColorFactor` 仍为 0.20 / 0.85 / 1.00。
- 远程血量：同档同类普通怪的 `MaxHealth` 比值为点射 0.75、扇形 1.25。实测 Normal 普通怪 6.24 时点射 4.68、扇形 7.80；6.96 时点射 5.22、扇形 8.70。Fast 普通怪 4.00 时点射 3.00、扇形 5.00；Heavy 普通怪 16.00 时点射 12.00。成长后仍保留该比例，例如 Normal 普通怪 6.24 / 6.48 / 6.72 / 6.96 / 7.20 时点射为 4.68 / 4.86 / 5.04 / 5.22，扇形为 7.80 / 8.10 / 8.40 / 8.70。满血转换样本的 `Health` 与 `MaxHealth` 一致。
- 远程预警与弹体：远程角色的预警只出现点射 Charge / 1000 / 0° / 0.55 秒和扇形 Fan / 900 / 34° / 0.65 秒。以弹体相对预警原点的方位匹配：点射 240 条预警中 237 条各匹配 1 发弹体，方向误差 0°；另外 3 条未采到对应弹体。扇形 171 条预警全部各匹配 3 发弹体，相对方向 −17° / 0° / +17°，误差 0°。
- 蓄力锁定：采样期间脚本持续移动玩家。对 240 条点射、171 条扇形预警，对应敌人从预警开始到发射的最大位移 0.0 厘米，Yaw 最大变化 0.0°。修复前同样移动玩家的采样中，最大位移为 99.7 厘米（点射）和 80.6 厘米（扇形），Yaw 最大变化 179.0° 和 176.8°。
- 冷却：从预警出现到下一次预警出现的间隔，点射采样 2.41–2.44 秒（均值 2.42），扇形 3.20–3.23 秒（均值 3.22），与 2.4 / 3.2 秒常量一致；差异不超过采样帧粒度约 0.02 秒。修复前对应间隔约 2.96–2.99 秒和 3.35–3.87 秒。
- BOSS IV：PIE T204.0–214.8 采到 3 个完整轮次。每轮 3 条预警的持续时间均为 0.75 / 0.22 / 0.22 秒，射程 1700、扩散 50°，方向依次旋转 +36°（首轮 66° → 102° → 138°）。每轮弹体 15 发、分 3 组各 5 发，方向与当轮预警中心一致；第三组后进入 recover，没有第 4 条预警，下一轮在约 4.81 秒后开始。修复前每轮只有首条 0.75 秒预警，后续两轮只有弹道旋转。
- 代码质量：远程角色改为 `ER8RangedRole` 枚举和 `FR8RangedRoleInfo` 参数表；最终 Boss 的清理逻辑抽为 `R8CleanupFinalState`，由 `R8EndFinalState` 与 `R8SweepFinalStates` 共用。没有做跨文件拆分。

## 已知边界

- 最终 Boss 的顶部 HUD 标题仍沿用现有蓝图中的 `GPT` 文案，玩法和数值已换成新最终 Boss；本次没有改 HUD 资产。
- 以上时间线使用时间倍率验证；没有正常速度试玩记录。
- 本次复核没有发现需要保留的代码质量判断项，也没有进行正常速度完整试玩。

## 2026-12-25 自动化回归入口

- 关闭 UnrealEditor 后运行 `python Tools/r8_pie_verify.py`。脚本会启动离屏编辑器、在 L_Arena 开 PIE、用临时高生命/高经验做 20 倍速时间线，再自动退出并输出 PASS/FAIL 报告。
- 自动检查覆盖：配置时间、五只中场 Boss 与最终 Boss 的最大生命和体型、六种头顶文字、六种动态色调、目标塔数量、两种远程怪、小怪成长顶层、普通刷怪上限 150、远程上限 40、BGM 优先级 100、塔专属受击倍率全为 1、血瓶上限 3、顶部最终 Boss 血条标签，以及最终 Boss 出场后小怪继续刷怪和 6:00 未击杀最终 Boss 判负。
- 通过时输出 `R8_VERIFY_PASS`；最近一次结果包含 `max_regular_small=146`、`max_ranged=40`、`max_potions=3`、`final_spawner_first=362`、`final_spawner_max=386`。
- 补充入口：`python Tools/combat_ux_verify.py` 检查扇形和环形预警线的数量、角度、长度、宽度，以及血瓶满血不消耗、受伤回复 10、上限 3 和下一轮补充；`python Tools/bgm_verify.py` 在 32 声道饱和时确认 BGM 仍在实际发声。

## 2026-12-28 #171 材质用法与 L_Arena 启动

- 修复：11 个 `M_Kenney_*` 环境材质补齐 InstancedStaticMeshes usage；`MI_MatchedQ_Bailong` 补齐 Nanite usage override，`M_HitFlash` 补齐 Nanite usage。`L_Arena` 以 PIE 的 Harbor HISM 状态重新保存，HISM 布局摘要 `fb2dca13…` 与修复前 PIE 画面一致，地图不再依赖旧环境网格和 `M_Kenney_*`。
- `python Tools/arena_material_verify.py`：修复前 `ARENA_MAT_VERIFY_FAIL`，修复后 `ARENA_MAT_VERIFY_PASS`；PIE 启动日志 0 条材质 usage 警告、0 条 MapCheck 警告、0 条默认材质回退，HISM 全部使用 Harbor 网格与材质。
- `python Tools/r8_pie_verify.py`：`R8_VERIFY_PASS`。`python Tools/combat_ux_verify.py`：`COMBAT_UX_VERIFY_PASS`。`python Tools/bgm_verify.py`：`BGM_VERIFY_PASS`。
- 验证前需构建 BigFishRoguelikeEditor；仓库里的提交二进制早于 Harbor 改动。多个 worktree 同时运行 remote-exec 脚本会争用 6776 端口，应在安静窗口运行。
