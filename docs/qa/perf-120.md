# 120 FPS 卡顿排查（#189）

2026-12-30，UE 5.8.2，AMD Ryzen AI 7 H 350，NVIDIA GeForce RTX 5060 Laptop GPU。采样为 `-game -windowed -RenderOffscreen -ResX=1534 -ResY=905`，对应编辑器 PIE 实际约 59.6% 的渲染分辨率。

## 结论

编辑器里的 60 帧来自 UE 5.8 的 `UEditorEngine::GetMaxTickRate`：`t.MaxFPS=0` 且检测到笔记本电池时，它把 PIE 限制到 60。机器当时接的是交流电，引擎仍走了这个分支。

Standalone 模式没有编辑器界面开销。固定 120 上限后，普通波次平均 119.69 FPS，p95 8.83ms，p99 9.31ms，最大 12.15ms。150 只小怪时平均 89.0 FPS，p50 9.83ms，p95 18.56ms，p99 24.92ms，GPU 温度 85–87°C、核心时钟 277MHz、`SW Thermal Slowdown` 激活。此时瓶颈是显卡热降频，不是帧率上限。

## 修改

`UBigFishRunUpgradeState::OnWorldBeginPlay` 调用 `GEngine->SetMaxFPS(120.0f)`。在编辑器里，非零的 `t.MaxFPS` 会让 `UEditorEngine::GetMaxTickRate` 直接返回 120，不再进入 60 帧的笔记本分支。Standalone 也固定到 120，避免显卡在普通波次被推到更高帧率。

## 复测

| 场景 | 平均 FPS | p50 | p95 | p99 | 最大 | GPU |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Standalone 普通波次，1–15 只小怪，12 秒 | 119.69 | 8.34ms | 8.83ms | 9.31ms | 12.15ms | 70–77°C，277MHz，无降频 |
| Standalone 高密度，150 只小怪，10 秒 | 89.0 | 9.83ms | 18.56ms | 24.92ms | 36.32ms | 85–87°C，277MHz，热降频 |

普通波次使用 `bRunActive` 后的连续 12 秒采样。高密度先由真实 `BP_WaveSpawner` 自动刷到 150 只小怪，再采集 10 秒。两次都在 `t.MaxFPS=120`、`r.VSync=0` 下采集。

PIE 仍有编辑器 Slate 和视口开销，不能拿它判断能否达到 120。要跑 120，使用 Play Standalone 或打包版。当前机器在 150 只小怪阶段还会被 86°C 左右的显卡温度限制；要稳定 120，需要恢复散热余量，再决定是否降低渲染质量或继续优化高密度 CPU 开销。
