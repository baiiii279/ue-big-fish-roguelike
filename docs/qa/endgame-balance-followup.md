# 后期压力与最终 Boss 阶段验证

日期：2026-12-25。环境：UE 5.8，离屏 PIE 1280×720，分支 `balance/endgame-pressure-and-bgm`。测试只改内存中的玩家生命和经验。`BigFishRoguelikeEditor Win64 Development` 构建成功，更新后的 `Tools/r8_pie_verify.py` 返回 `R8_VERIFY_PASS`，没有失败项。

## 数值

- BOSS IV 的 `MaxHealth` 从 2600 改为 13000；BOSS V 从 4000 改为 20000；最终 Boss 从 36000 改为 72000。最终 Boss 生命只从 `BP_GameConfig.GptMaxHealth`（72000）读取。
- 小怪成长沿用二次曲线，不随本次修改变化，Boss 不参与。
- `SpawnTierEnd4` 从 192 改为 180；`SpawnInterval5` 从 0.5 改为 0.4；`SpawnCap3`、`SpawnCap4`、`SpawnCap5` 从 100 改为 150。
- R8 PIE 报告：`final.hp=72000`、`final.health=71753.6`；BOSS IV 13000、BOSS V 20000；`max_regular_small=145`、`max_ranged=40`；结束 `Elapsed=361.38`、`bRunEnded=True`、`bWon=False`。

## 最终 Boss 出场后的刷怪

- 修复前：`bGptSpawned=True` 后 `SpawnTimer` 一直减到负值，`TotalSpawned` 卡在 259，小怪从 95 掉到 66。
- 修复后：T180.58 进入第 5 阶段，`CurrentInterval=0.4`、`CurrentCap=150`；T286.18 时 `small=145`、`TotalSpawned=841`；T288.03 最终 Boss 出现后 `bGptSpawned=True`、`gpts=1`、`TotalSpawned=849`，到 T292.15 增到 881、`small=149`。最终 Boss 始终只有 1 只，`SpawnTimer` 继续归零并重置为 0.4。
- 实现：`BP_WaveSpawner` 的 `SpawnBatch` 分支改为只看 `SpawnTimer <= 0`；最终 Boss 自身的生成条件仍保留 `bGptSpawned == false` 门控。

## BGM 中断

- 用户日志显示音频设备 `Max Channels (voices): 32`。BGM 资源 `S_BGM_Loop` 的 `priority=1.0`、`volume=0.65`，而命中音效默认 `priority=1.0`、满音量；引擎会在并发声道超过上限时按音量加权优先级停掉排在前面的声音。最终 Boss 阶段命中和刀光音效密度上升，BGM 会被优先停掉。
- `S_BGM_Loop` 的 `priority` 已改为 100.0。资源仍为 `looping=True`；`FAudioDevice::AddNewActiveSound` 使用资源优先级，BGM 不再参加低优先级淘汰。
- 这项只验证了资源和优先级配置；没有做实际听感确认。
