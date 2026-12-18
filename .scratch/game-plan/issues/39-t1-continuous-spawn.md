# 39: T1 连续刷怪：时间驱动 + 密度分档（父 #38）

**What to build:** 取消 8 波；对局开始即按时间连续刷怪，清场后继续刷、不再等下一波。密度按五档表：0–1 分每 1.5 秒 1 只、同屏上限 30；1–3 分每 1.0 秒 2 只、上限 80；3–5 分每 0.8 秒 3 只、上限 150；5–8 分每 0.6 秒 4 只、上限 150；8–15 分每 0.5 秒 4 只、上限 200。权重 Normal:Fast:Heavy 8:00 前 6:3:1，8:00 起 4:3:3。数值全部放 BP_GameConfig 可调。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 开局起敌人连续刷出，密度随时间按档变化
- [x] 清场后不再等下一波，立刻继续刷
- [x] 同屏敌人不超过当前档同屏上限
- [x] 8:00 起权重切成 4:3:3
- [x] 数值都在 BP_GameConfig 可改
- [x] playcheck / verify_gate 通过

## 验收

- 刷怪器按时间档位连续出怪，五档间隔/每批/上限与 8:00 权重切档都在 `BP_GameConfig`。
- 门禁 T1 相关判据（`wave_chain_check`、`spawn_cap_check`、`boss_timeline_check`）通过；短整局采样到各档刷怪与清场后继续刷。
