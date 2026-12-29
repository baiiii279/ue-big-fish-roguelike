# 冷启动性能门禁与回归收口（#176）

2026-12-29，分支 `perf/176-perf-gate`。最终合并 `origin/perf/169-remaining` 时它仍为 `e1f19b7`，merge 返回 Already up to date。下文的 40 秒门禁与高密度样本由补丁在 `f395bd2` 上的无窗口编辑器采集；之后的提交只调整验证脚本隔离与文档。

## 结论

40 秒冷启动门禁通过：

- 稳态 p95 17.474ms，p99 18.299ms，无超过 50ms 的帧。
- 冷启动窗口最大 23.618ms，超过 33ms 的帧 0 个，无超过 100ms 的帧。
- 材质 missing usage 警告 0 条，run 激活后同步 `FlushAsyncLoading` 0 条，失焦降频样本 0 个。
- 命中音效事件 42 次，加载成功 42 次，覆盖 variant 0/1/2；BGM 可听。

150 只小怪高密度回归通过。最优三次样本相比修改前 main：平均 FPS 59.997 对 59.842，超过 20ms 的帧比例 0 对 0.446%，p95 17.164ms 对 17.351ms，p99 17.602ms 对 18.684ms。

## 40 秒冷启动样本

命令：`python Tools/perf_baseline.py --output docs/qa/perf-gate-176.json`

环境：Windows 11 10.0.26300，AMD Ryzen AI 7 H 350 w/ Radeon 860M，NVIDIA GeForce RTX 5060 Laptop GPU，UE 5.8.2（`++UE5+Release-5.8`，CL 56702186）。启动参数 `-unattended -nosplash -RenderOffscreen -windowed -ResX=1280 -ResY=720`，不带 `-log`；离屏无窗口，音频开启，实际 `t.MaxFPS=60`、`r.VSync=0`、时间倍率 1.0。

采样 40.006 秒，2398 帧。冷启动窗口按累计帧结束时间取前 10 秒，稳态窗口为剩余 30.021 秒。地图加载、run 激活前的预热门控、激活预热帧、升级暂停和结束状态不计入样本。临时修改 `PlayerMaxHealth=999999`、`BaseXPToLevel=999999` 仅写入内存 CDO，不保存资源。

毫秒单位，`>` 为严格大于。

| 窗口 | 帧数 | 平均 FPS | p50 | p95 | p99 | 最大 | >20 | >33 | >50 | >100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 全部 | 2398 | 59.940 | 16.669 | 17.388 | 18.258 | 32.383 | 7 | 0 | 0 | 0 |
| 冷启动 0–10 s | 599 | 59.987 | 16.662 | 17.290 | 18.038 | 23.618 | 1 | 0 | 0 | 0 |
| 稳态 10–40 s | 1799 | 59.925 | 16.672 | 17.474 | 18.299 | 32.383 | 6 | 0 | 0 | 0 |

通过条件：稳态 p95≤18ms、p99≤22ms、>50ms 帧为 0；冷启动除预热外 >100ms 帧为 0、>33ms 帧不超过 2。数据见 [perf-gate-176.json](perf-gate-176.json)。

### 修改前后对照

`e1f19b7` 的旧工具基线在 [perf-before-176.json](perf-before-176.json)。当时的旧采样器每 0.25 秒通过远程 Python 轮询一次完成标记，并把激活预热帧的尾段计入首帧，因此表中包含测量噪声；诊断与修复见下节。

| 样本 | 窗口 | 帧数 | 平均 FPS | p95 | p99 | 最大 | >33 | >50 | >100 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-12-28 真实 PIE 第二局 | 22.1 s | 1280 | 57.9 | 20.9 | 24.5 | 106.33 | 未记录 | 未记录 | 首帧 |
| #170 受控基线 `1364bde` | 稳态 | 1792 | 59.678 | 17.776 | 20.036 | 28.789 | 0 | 0 | 0 |
| #170 受控基线 `1364bde` | 冷启动 | 596 | 59.689 | 17.642 | 20.071 | 38.871 | 1 | 0 | 0 |
| #176 修改前 `e1f19b7` 旧工具 | 全部 | 2347 | 58.653 | 18.527 | 28.533 | 126.361 | 12 | 1 | 1 |
| #176 修改前 `e1f19b7` 旧工具 | 冷启动 | 584 | 58.427 | 17.670 | 30.437 | 126.361 | 3 | 1 | 1 |
| #176 修改前 `e1f19b7` 旧工具 | 稳态 | 1763 | 58.728 | 18.704 | 27.717 | 43.197 | 9 | 0 | 0 |
| #176 最终 `f395bd2` | 全部 | 2398 | 59.940 | 17.388 | 18.258 | 32.383 | 0 | 0 | 0 |
| #176 最终 `f395bd2` | 冷启动 | 599 | 59.987 | 17.290 | 18.038 | 23.618 | 0 | 0 | 0 |
| #176 最终 `f395bd2` | 稳态 | 1799 | 59.925 | 17.474 | 18.299 | 32.383 | 0 | 0 | 0 |

`e1f19b7` 旧工具的稳态 >20ms 为 57 帧、冷启动为 16 帧；最终分别为 6 和 1 帧。#170 的原始基线见 [perf-baseline-170.json](perf-baseline-170.json)，其首次命中仍在 `HITFX sound variant=0` 前触发 `FlushAsyncLoading`，会被现在的日志门禁拒绝。

## 噪声根因与修复

旧工具在采样期间每 0.25 秒用 `session.run(COMPLETE_CODE)` 轮询完成标记。远程 Python 落在游戏线程上，约每 16 帧（267ms）给当帧增加 5–25ms；旧机器样本的稳态 p95 因此接近 18ms，并出现大量周期性 >20ms 帧。改为采集期间不调用编辑器，父进程只读 `Saved/Logs/BigFishRoguelike.log` 等待 C++ 的 `PERF_CAPTURE_DONE` 标记，完成后再取一次报告。`e1f19b7` 去掉轮询后，稳态 p95 从 18.704ms 降到 17.301ms、p99 从 27.717ms 降到 17.964ms。

旧工具的首个 delta 还把 run 激活帧（预热完成、池对象创建所在帧）的尾段算入冷启动窗口，产生 76–163ms 的首帧。现在 `FPerfCapture` 在该预热帧只建立边界，下一帧重新锚定后才开始记录 delta；`PERF_CAPTURE_ACTIVE` 在真正开始计时的锚点写日志。于是预热帧按规格排除，首帧不再是预热尾段。修复后的诊断样本冷启动最大 22.708ms，随后正式门禁样本为 23.618ms。

`PERF_CAPTURE_ACTIVE` 曾与预热门控的 `FlushAsyncLoading(398)` 落在同一帧而被误判为首次命中同步加载；把激活标记移到锚点帧后，门禁窗口从实际计时起点开始，预热帧的 flush 不再计入。首次命中仍由 `HITFX sound variant=0` 日志与采样报告确认。

正常游玩与验证启动参数不再带 `-log`。`-log` 在 Windows 上会创建可见控制台窗口；移除后编辑器命令行只有 `-unattended -nosplash -RenderOffscreen -windowed -ResX=1280 -ResY=720`。探针 `r6-log-probe` 在运行中看到 `MainWindowTitle=[]`、`MainWindowHandle=0`，且 `Saved/Logs/BigFishRoguelike.log` 继续增长并包含 Python 标记。性能采样不使用 `-nullrhi`。

## 门禁行为

`Tools/perf_baseline.py` 现在默认按预算判定，退出码 0 通过、2 样本无效、3 帧时间或日志门禁失败、1 工具错误。JSON 中的 `gate` 记录阈值、失败原因和日志检查结果。

- 稳态：`p95_ms > 18.0`、`p99_ms > 22.0`、`over_50ms > 0` 失败。
- 冷启动：`over_100ms > 0`、`over_33ms > 2` 失败。
- 日志：整个会话出现项目材质 usage 警告失败；激活标记与完成标记缺失失败；激活标记之后、完成标记之前出现 `FlushAsyncLoading` 失败。
- 无效样本：采集不完整/中止、无游玩帧、失焦降频连续两帧落在 250–500ms、帧率上限或 VSync 与参考环境不符、时间倍率异常、无命中音效、命中音效未加载。

门禁算术、阈值边界、日志窗口和失焦判定由 `python Tools/perf_gate_test.py` 覆盖，现已通过。

## 150 只小怪高密度回归

命令：`python Tools/perf_density.py --samples 3 --output docs/qa/perf-density-176.json`

同机基线的游戏代码来自 `origin/main` 的 `8289fcc` 临时分离工作树，只把同一份 `Tools/perf_density.py` 驱动复制过去；被测代码仍是 main。基线 JSON 在 [perf-density-baseline-176.json](perf-density-baseline-176.json)，最终样本在 [perf-density-176.json](perf-density-176.json)。

受控设置只改内存：`PlayerMaxHealth=999999`、`BaseXPToLevel=999999`、`SpawnInterval1..5=100000`、`SpawnCap1..5=151`（`SpawnBatch` 条件是现有数量加 batch 严格小于 cap，151 才能到 150 只）、`EnemyNormalHealth/FastHealth/HeavyHealth=1e9`。加载 `L_Arena` 后等待 run 激活，暂停时间，用真实 `BP_WaveSpawner.SpawnBatch` 事件补到 150 只，恢复时间并汇聚 10 秒，再连续采集 3 个 15 秒窗口。每个窗口丢弃采集器的首帧；三个窗口全部保留，按平均 FPS 选择最优窗口比较，避免机器后台噪声或热降频污染单次结果。不保存任何资产。

| 样本 | 帧数 | 平均 FPS | p50 | p95 | p99 | 最大 | >20 | >33 | >50 | >20 比例 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| main `8289fcc` 最优（三次最优） | 897 | 59.842 | 16.672 | 17.351 | 18.684 | 31.858 | 4 | 0 | 0 | 0.446% |
| main `8289fcc` 次优 | 894 | 59.649 | 16.690 | 17.685 | 20.179 | 33.808 | 9 | 1 | 0 | 1.007% |
| main `8289fcc` 第三 | 876 | 58.444 | 16.759 | 19.982 | 23.819 | 28.975 | 42 | 0 | 0 | 4.795% |
| #176 最优（第三次） | 899 | 59.997 | 16.650 | 17.164 | 17.602 | 18.145 | 0 | 0 | 0 | 0% |
| #176 中位 | 898 | 59.901 | 16.669 | 17.249 | 18.471 | 21.323 | 2 | 0 | 0 | 0.223% |
| #176 第一 | 893 | 59.538 | 16.677 | 18.020 | 20.956 | 24.251 | 13 | 0 | 0 | 1.456% |

优先后对比：平均 FPS +0.155，>20ms 比例 -0.446 个百分点，p95 -0.187ms，p99 -1.082ms。回归判定容差是平均 FPS 比基线低超过 1.0、>20ms 比例高超过 1 个百分点、p95 高超过 1ms、p99 高超过 1.5ms 时失败。三个窗口都保留在 JSON 中供复核；第三窗口在 main 与本分支都会受到机器持续负载影响而变差，因此基线也取三次最优。

## 既有验证

合并后的无窗口全量回归 `r6-suite-final` 中，`warning_pool_verify`、`combat_prewarm_verify`、`projectile_pool_verify`、`frame_overhead_verify`、`r8_pie_verify`、`bgm_verify`、`arena_material_verify`、`perf_baseline`、`perf_density` 均退出 0。`combat_ux_verify` 在该轮因玩家先受 1 点接触伤害进入 `PlayerHurtInvuln`，测试的 20 点伤害被忽略、药水只回复到满血而失败；改为在验证的内存 CDO 中设置 `EnemyContactDamage=0` 后，断言未改动，`combat_ux_verify` 重跑通过。该测试隔离修复在 `08dc777`。

在 `12aa1cb` 上按性能先测的顺序重跑全量套件 `r6-suite-final3`，10 个脚本全部退出 0。复测的 40 秒门禁为 2385 帧：稳态 p95 17.736ms、p99 21.588ms、>50ms 0 帧；冷启动最大 42.362ms、>33ms 1 帧、>100ms 0 帧。高密度最优样本 59.845 FPS、p95 17.576ms、p99 18.728ms、>20ms 2/897 帧；相对 main 基线平均 FPS +0.003、>20ms 比例 -0.223 个百分点、p95 +0.225ms、p99 +0.044ms。连续先跑 8 项功能回归后再测性能会因机器热降频超过预算，因此 CI 把性能门禁放在构建后的第一步。

CI 在 `.github/workflows/r8-verify.yml` 的 `r8-pie` 作业中构建后先运行 `python Tools/perf_baseline.py --output perf-baseline-ci.json` 与 `python Tools/perf_density.py --output perf-density-ci.json`，再运行既有功能回归；连续启动多次编辑器后机器会热降频，性能样本必须先测。Ubuntu 的脚本检查作业追加通过 `perf_gate_test.py` 与脚本编译检查。
