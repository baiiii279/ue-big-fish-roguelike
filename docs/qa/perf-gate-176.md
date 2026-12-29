# 冷启动与高密度性能门禁（#169 / #176 / PR #179）

2026-12-29，分支 `perf/169-review-fixes`，代码基线 `f7c7981`。本文件记录 PR #179 代码审查修正后的完整复测；最终证据由 `d63dba4` 上的无窗口离屏 PIE 生成。

## 结论

40 秒冷启动门禁通过：

- 稳态 p95 17.267ms，p99 17.851ms，无超过 50ms 的帧。
- 冷启动窗口最大 28.544ms，超过 33ms 的帧 0 个，超过 100ms 的帧 0 个。
- 材质 missing usage 警告 0 条，run 激活后同步 `FlushAsyncLoading` 0 条。
- 捕获窗口内关键路径 PSO 创建 97 次，运行时创建卡顿 0 次，其中图形 0、计算 0；驱动缓存健康。
- 命中音效事件 40 次，加载成功 40 次，覆盖 variant 0/1/2；BGM 可听，4 个可听声源。

150 只小怪高密度门禁通过。采样三次后按中位数与逐指标最差样本分别对照 main 基线：

- 中位平均 FPS 59.957，坏帧比例 0%，p95 17.264ms，p99 17.927ms；基线中位为 59.649、1.007%、17.685ms、20.179ms。
- 最差样本平均 FPS 59.875，坏帧比例 0.223%，p95 17.400ms，p99 18.081ms；基线最差为 58.444、4.795%、19.982ms、23.819ms。

## 40 秒冷启动样本

命令：`python Tools/perf_baseline.py --output docs/qa/perf-gate-176.json`

环境：Windows 11 10.0.26300，AMD Ryzen AI 7 H 350 w/ Radeon 860M，NVIDIA GeForce RTX 5060 Laptop GPU，UE 5.8.2。启动参数 `-unattended -nosplash -RenderOffscreen -windowed -ResX=1280 -ResY=720`，不带 `-log`。离屏无窗口，音频开启，实际 `t.MaxFPS=60`、`r.VSync=0`、时间倍率 1.0。

采样 40.009 秒，2398 帧。冷启动窗口取前 10 秒，稳态为剩余 30.011 秒。地图加载、run 激活前的预热门控、激活预热帧、升级暂停和结束状态不计入样本。临时修改 `PlayerMaxHealth=999999`、`BaseXPToLevel=999999` 仅写入内存 CDO。

毫秒单位，`>` 为严格大于。

| 窗口 | 帧数 | 平均 FPS | p50 | p95 | p99 | 最大 | >20 | >33 | >50 | >100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 全部 | 2398 | 59.936 | 16.669 | 17.302 | 17.930 | 29.225 | 5 | 0 | 0 | 0 |
| 冷启动 0–10 s | 599 | 59.911 | 16.666 | 17.354 | 18.456 | 28.544 | 2 | 0 | 0 | 0 |
| 稳态 10–40 s | 1799 | 59.944 | 16.672 | 17.267 | 17.851 | 29.225 | 3 | 0 | 0 | 0 |

通过条件：稳态 p95≤18ms、p99≤22ms、>50ms 帧为 0；冷启动除预热外 >100ms 帧为 0、>33ms 帧不超过 2。数据见 [perf-gate-176.json](perf-gate-176.json)。

### 日志、PSO 与采集等待

门禁检查整个会话的 `/Game/` 材质 usage 警告、激活标记与完成标记，以及激活标记之后、完成标记之前的 `FlushAsyncLoading`。PSO 使用引擎 `PipelineStateCache::GetPSORuntimeCreationStats()` 在计时起点与完成时取差值，并在报告和日志 `PERF_PSO_DONE` 中同时记录；图形或计算 PSO 创建卡顿不为 0、驱动缓存不健康或信号缺失都会失败。

温度、失焦降频、帧率上限、VSync、时间倍率、无命中音效或命中音效未加载都会使样本无效。`perf_density.py` 同样只从日志等待 `PERF_CAPTURE_DONE`，完成后再取一次报告，不在采集期间轮询编辑器。日志偏移按字节读取，避免中文日志导致字节偏移与字符索引错位。

所有已提交 QA JSON 的命令、日志路径、基线路径与引擎路径都使用仓库相对路径或稳定标签，不包含用户目录和临时目录。

### 修改前后

修改前参考见 [perf-before-176.json](perf-before-176.json) 与 [perf-baseline-170.json](perf-baseline-170.json)。PR #179 审查指出的密度采集轮询、固定 sleep 后取报告、绝对路径、PSO 无门禁信号、高密度手动 `SpawnBatch` 绕过自动刷怪、仅取三次最优样本与接触伤害被关闭等问题均已修正。复测的 40 秒数据与历史 40 秒样本量级一致，稳态 p95 17.267ms、p99 17.851ms。

## 150 只小怪高密度回归

命令：`python Tools/perf_density.py --output docs/qa/perf-density-176.json`

受控设置只改内存：`PlayerMaxHealth=999999`、`BaseXPToLevel=999999`、`SpawnCap1..5=151`、`SpawnBatch3=1`、`EnemyNormalHealth/FastHealth/HeavyHealth=1e9`、`GameMode.Elapsed=-3600` 隔离 Boss/塔/成长时间线。`SpawnInterval1..5`、`SpawnTimer`、权重和出生位置不修改，也不调用 `SpawnBatch`。由真实 `BP_WaveSpawner` Tick 自动刷怪至 150，本次自动达到 150 用时 72.237 秒，实际总刷怪数 150，随后汇聚 10 秒，再连续采集 3 个 15 秒窗口。每个窗口丢弃采集器首帧，三个窗口全部保留。不保存任何资产。

门禁分别比较三次样本的中位数和逐指标最差样本，基线也从 main `8289fcc` 保留的三个样本计算。容差保持不变：平均 FPS 比基线低超过 1.0、>20ms 比例高超过 1 个百分点、p95 高超过 1ms、p99 高超过 1.5ms 时失败。

| 样本 | 帧数 | 平均 FPS | p50 | p95 | p99 | 最大 | >20 | >33 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| main 样本 0 | 897 | 59.842 | 16.672 | 17.351 | 18.684 | 31.858 | 4 | 0 |
| main 样本 1 | 894 | 59.649 | 16.690 | 17.685 | 20.179 | 33.808 | 9 | 1 |
| main 样本 2 | 876 | 58.444 | 16.759 | 19.982 | 23.819 | 28.975 | 42 | 0 |
| 修正后样本 0 | 899 | 59.957 | 16.672 | 17.400 | 18.081 | 19.299 | 0 | 0 |
| 修正后样本 1 | 899 | 59.989 | 16.661 | 17.264 | 17.742 | 18.974 | 0 | 0 |
| 修正后样本 2 | 898 | 59.875 | 16.662 | 17.192 | 17.927 | 48.224 | 2 | 1 |

| 汇总 | 平均 FPS | 坏帧比例 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: |
| main 中位 | 59.649 | 1.007% | 17.685 | 20.179 |
| 修正后中位 | 59.957 | 0% | 17.264 | 17.927 |
| main 逐指标最差 | 58.444 | 4.795% | 19.982 | 23.819 |
| 修正后逐指标最差 | 59.875 | 0.223% | 17.400 | 18.081 |

main 基线数据见 [perf-density-baseline-176.json](perf-density-baseline-176.json)，复测数据见 [perf-density-176.json](perf-density-176.json)。

## 审查项回归证据

- 预热门禁：`combat_prewarm_verify.py` 的必需资源加入 `SM_HarborTower`；首次与 PIE 重启均加载 28/28，首次命中无同步 flush。
- 接触伤害：`combat_ux_verify.py` 不再在启动时关闭接触伤害。站桩后把一名高生命小怪带入接触半径，实测生命 999999→999998，伤害 1.0 等于配置 1.0，附近小怪 1 个；之后才用内存零接触伤害隔离药水断言。
- PSO：`perf_baseline.py` 报告与日志均要求 PSO 信号，创建卡顿不为 0 会失败。
- 密度采集与聚合：`perf_gate_test.py` 回归覆盖日志完成前不调用编辑器、字节偏移等待、中位数/最差样本回归、逐项预算边界、PSO 缺失与卡顿、路径脱敏。
- 池化重构：`BigFishActorPool.cpp` 的五个获取入口共用 bucket 获取与 overflow 延迟/记账助手；kind 改为 `EBigFishPoolKind` 枚举，去掉 `uint8` 与 255 哨兵。`warning_pool_verify`、`projectile_pool_verify` 通过。
- 审查中“复用经验球后 tick 泄漏”和“分裂弹池溢出未应用速度”两项未见可复现行为：基础构建上池复用后空闲经验球 tick 启用数为 0，`BP_XPGem` 在 Tick 的拾取动画结束时调用 `ReleaseXPGem` 关闭 tick；分裂弹溢出实例在 3 级速度升级后 LaunchSpeed/InitialSpeed/MaxSpeed/velocity 均为期望 1430.0，`BP_OpeningProjectile.BeginPlay` 已调用 `ApplyRunProjectileSpeed`。对应探针保留为回归检查。

## 完整验证

共享锁下无窗口顺序执行，先测性能再测功能，全部退出 0：

```text
python Tools/perf_gate_test.py
python Tools/perf_baseline.py --output docs/qa/perf-gate-176.json
python Tools/perf_density.py --output docs/qa/perf-density-176.json
python Tools/warning_pool_verify.py
python Tools/combat_prewarm_verify.py
python Tools/projectile_pool_verify.py
python Tools/frame_overhead_verify.py
python Tools/r8_pie_verify.py
python Tools/combat_ux_verify.py
python Tools/bgm_verify.py
python Tools/arena_material_verify.py
```

完整摘要见本轮 WIP `r7-final-summary.txt`，11 项全部 exit 0，`SUITE_DONE failed=0`。

## 剩余关注

审查指出的测试接缝范围问题没有通过删测试处理：`perf_gate_test.py` 是 CI 上可运行的纯门禁算术与日志解析回归；池验证脚本保留公开的池报告计数作为诊断和预算断言，同时已增加可见行为探针。删去这些覆盖会削弱本轮门禁可信度，后续若要收敛测试面应单独立项。

高密度 main 基线来自旧驱动脚本的三个历史样本，其测试场景在 150 只小怪稳态采样前不经过自动刷怪阶段；本分支复测通过真实自动刷怪到 150 后采样，两者稳态敌人数、无 Boss/成长时间线一致。若要求基线也走同一自动刷怪 build 阶段，应在合并前用同一脚本在 main 上重录。
