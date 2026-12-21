# 130: R5-S 全量回归与数值收口

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

把塔、Boss、升级和外观改动合成一版可交付结果，用同一个数值模型收口正式配置。跑默认配置真实流程、完整时间线、性能与截图证据，明确哪些手感和外观仍需用户试玩确认。

## Acceptance criteria

- [ ] 最终数值同时同步模型、正式配置和默认表；4/8 塔在倒计时内有合理余量击杀，3/8 或更少不能稳定通关，默认 15 分钟对局可完成
- [ ] 默认配置真实流程不喂经验、不传送宝石、不用短局开关，自然升级至少两次并进入 12:00 的 Boss 倒计时；压缩时间线覆盖塔、技能和胜负
- [ ] 原有静态、PIE、全量门禁及 200 怪和常规密度性能门槛通过；新增至少两分钟默认配置实时游玩帧时间采样，记录 p95、p99 和最大尖峰
- [ ] 截图或实机证据覆盖小地图方向、时间、经验条数值、暂停菜单、Boss 倒计时与关键外观；未完成的人工项逐条列出，存在未验项的票不判完成

## Blocked by

- #115
- #122
- #123
- #124
- #127
- #128
- #129

**Status:** ready-for-agent（核心实现与已验结果；默认流程、实时帧、视觉与全量门禁待人工）

## 进展（2026-12-21，#130，未完成）

- 数值：#112 模型与报告定稿，`GptMaxHealth=4000`、`GrokMaxHealth=40`、`GrokChargeDamage=2`、`MidBossMaxHealth=140` 同步 `Tools/balance_r5.json`（已一致）、`Tools/formal_defaults.py`、`BP_GameConfig` CDO（改前备份→写入→读回）。`balance_model.py report` 重算后差异表为空；`test_balance_model` 96/0、`test_base_growth_cards` 97/0、`test_123_gpt_skills` 32/0。模型：seed 112 的 4/8 击杀 133.5s、余量 46.5s，3/8 超时且 Boss 剩 291.44/4000；20 种子 4/8 20/20、3/8 0/20；100 种子 4/8 97/100。
- 资产：`check_asset_hash.py` 的 ASSETS 5→37，覆盖本轮全部新增/改动 uasset（已删除的 M_PlayerShadow 除外）。隐藏编辑器重启后除已删除资产外无 dirty；关闭编辑器并清理 Saved/Autosaves 后 `record --force`→`backup`→`verify`：`RESULT PASS checked=37 manifest=6B2773EF69C8E519769D72A6D9EC202AA69110D3268ACFA4BE5A64CAB30C8219`。
- 门禁：`playcheck.py` PASS；`round2_gate.py` `ROUND2_STATIC PASS problems=0`（50 PASS）；`gpt_r5_model_check.py` 在线 PASS problems=0；`verify_gate.py --gpt-r5 --skip-pie --skip-sim --tag r5_130_static` PASS（173 个正式值全等、135 个资产零漂移）。
- PIE（隐藏 InViewport，HWND=0）：gptskills 49/49、shockwavefx 17/17、basecards 70/70、tower 39/39、perf 9/9 通过。perf：200 怪平均 55.4 FPS、1% low 34.7、1386 帧；常规 27 怪平均 59.9 FPS、1498 帧。`upgradeaudit` 两次 63/64，唯一失败为裂变飞弹 2.2s 计数夹具（0→14、12→12）；`eighttowers` 20/27（6 项 HUD 活文本空、1 项清场前剩余塔 0 的时序）；`timeline` 15/23（7 项 HUD 活文本空、1 项恢复后既有实例消失）。隐藏视口失败按未通过记录，零蓝图运行时错误。
- 未验：默认配置真实流程不喂经验、不传送宝石自然升两级并进入 12:00 Boss 倒计时；≥120 秒默认配置实时游玩帧时间（p95/p99/最大尖峰）；3 分钟 Boss 战帧时间与显存；截图/外观/手感人工试玩；#128 模型许可确认；含 PIE 与短整局的全量 `verify_gate.py`。`#128` 保持 ready-for-agent。
- review 修复（2026-12-21）：`TowerBuffExtraBlades=1` 同步模型基线、`FORMAL_CFG`、`BP_GameConfig` CDO，镰刀塔 Buff 池恢复 6 类；新增 ADR-0027。默认流程、实时帧、视觉与含 PIE 的全量门禁仍未验，票保持 ready-for-agent。
