# R8 内容扩展验证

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
- 技能采样：BOSS I 的 Fan 0.7 秒 / 1400 射程；BOSS II 的 Summon 0.75 秒 / 170 半径和短 Fans；BOSS III 的 Charge 0.65 秒 / 344 距离（820×0.42）与 Fans；BOSS IV 的 Fan 0.75 秒 / 1700、后续 0.22 秒连发；BOSS V 的 Fan 0.75 / 1800、Charge 0.7 / 460、Summon 0.75 / 170，半血加速。
- 击杀 BOSS I：伤害接口返回 700，BOSS 从场上消失，经验球计数从 0 到 21（普通怪同时有击杀），并继续留在当前 run 状态里不重复生成。

## 远程怪

- 两种新远程行为复用到现有 `BP_Enemy_Normal_C`：`R8RangedSniper` 和 `R8RangedFan`，分别有 Charge 0.55 秒 / 900 射程、Fan 0.65 秒 / 860 射程的预警。
- 0:48 开始按存活上限 40 只从现有刷怪中转换；0.48–2.24 逐步达到 25% 新刷比例。采样远程存活数：T86 6、T145 13、T268 39、T334 40，最高不超过 40。总敌人上限仍为 200。
- 远程怪在目标距离带内移动并保持点射或三发扇形，命中用现有敌方弹体与玩家受伤入口。

## 最终 Boss 与性能

- 最终 Boss 仍由原 GPT 出口生成，但技能改为 `LaserWindup → LaserFire → LaserRecover` 与 `RingWindup → RingRecover`。采样到 0.8 秒 / 520 的环形预警、1.0 秒 / 2600 的直线预警和同时存在的 `BigFishLaserBeam`；环形弹体使用现有 `BP_EnemyProjectile_C`。半血以下冷却流速 ×1/0.7。
- 截图 `docs/r8-content/finalboss-laser.png`：能在 PIE 中看到 BOSS I–V 头顶标记和最终 Boss 的蓝色激光。
- 正常时间倍率性能采样：5 只中场、最终 Boss、约 190 个敌人、约 40 只远程怪同屏时，`PerfAvgFPS 57.7`、`PerfLowFPS 31.5`。单次离屏 PIE 采样，不等同于完整性能门槛。

## 已知边界

- 最终 Boss 的顶部 HUD 标题仍沿用现有蓝图中的 `GPT` 文案，玩法和数值已换成新最终 Boss；本次没有改 HUD 资产。
- 以上时间线使用时间倍率验证；仍需一次真实 6 分钟正常速度试玩确认手感和数值平衡。
