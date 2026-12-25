# 战斗体验修正验证

日期：2026-12-25。环境：UE 5.8，离屏 PIE 1280×720，分支 `feat/tower-boss-ux-potions`。测试只改内存中的玩家生命、经验与时间倍率，不保存。`BigFishRoguelikeEditor Win64 Development` 构建成功，`Tools/r8_pie_verify.py` 返回 `R8_VERIFY_PASS`。正常速度人工试玩没有完成。

> 后续平衡调整：最终 Boss 生命先后提高到 36000 和 72000，小怪成长改为二次曲线；后期刷怪与 BGM 优先级见 [后期压力与最终 Boss 阶段验证](endgame-balance-followup.md)。下文最终 Boss `7200 / 7200` 是调整前的采样。

## 目标塔

- `BP_GameConfig` 的 `TowerBladeCooldownFactor1..8` 全部改成 1.0；`GetBladeTargetHitInterval` 直接返回每把刃自己的 `HitInterval`，不再乘塔座次系数或角速度比。
- PIE 用镰刀站在第 1 座塔上，`Health` 依次为 50 → 39.2 → 28.4 → 17.6 → 6.8 → 击倒，约 1.56 秒内连续扣 5 次，相邻采样间隔约 0.40 秒；随后 `GateMode=2` 进入塔奖励。当次面板伤害 5.4（存档带强化），两把刃各算一次。基础配置仍是 `OrbitBladeDamage=3`、`OrbitBladeHitInterval=0.4`。

## Boss 血条

- T24 左右，顶部只有一行 `BOSS I  700 / 700`。
- T288.03 最终 Boss 出现时，顶部依次为 `最终 Boss 7200 / 7200`、`BOSS II 1100 / 1100`、`BOSS III 1144 / 1700`、`BOSS IV 2600 / 2600`、`BOSS V 3908 / 4000`，空行收起；被溅射伤害的 BOSS III 进度为 67.3%，BOSS V 为 97.7%。
- 旧 `WBP_BossHP_C` 已收起，HUD 的 Boss 倒计时仍在。截图为 [Boss 血条与环形预警](combat-ux-followup/boss-bars-and-ring-warning.png)。

## 弹幕预警

- BOSS I 的 Fan：预警 0.7 秒、射程 1400、扩散 30°、3 发；生成 `WarningLine0..2` 三个组件。
- 远程怪的 Fan：射程 900、扩散 34°、3 发；BOSS V 的 Fan：射程 1800、扩散 60°、5 发。
- 最终 Boss 的 Ring：射程 1500、0.8 秒、12 发；生成 `WarningLine0..11` 十二个组件。
- `Charge` 和 `Summon` 仍走原有预警，原有扇形面片没有再出现。

## 血瓶

- 高倍速采样：30.07 秒第 1 个，60.01 秒第 2 个，90.12 秒第 3 个，120.13 秒第 4 个（前一个在 30.93 秒已拾取，因此这仍是场上第 3 个）；到 162.08 秒场上保持 3 个，150 秒的生成点被跳过。站在第 3 个血瓶边拾取后变 2 个，下一轮生成后到 185.3 秒回到 3 个。
- 满血站在血瓶上：生命保持上限，血瓶不被消耗，场上数量不变。
- 先造成 20 点伤害再拾取：生命从 1,000,011 到 1,000,001，场上数量 1 → 0，净回复 10 点；拾取时出现 `BigFishHealPopup` 和 `+10` 飘字。
- 满 3 个时拾取第 1 个：生命 999,767.88 → 999,777.88，数量 3 → 2。血瓶外观为悬浮的红色瓶体、白色十字和地面光圈，截图见 [血瓶](combat-ux-followup/potion.png) 与 [拾取回复](combat-ux-followup/potion-heal.png)。

## 主菜单玩法说明

- 首次进入 `L_MainMenu` 时 `JellyHelpOverlay` 为 Collapsed。点 `JellyHelpButton` 后为 Visible；点 `JellyHelpCloseButton` 或遮罩后回到 Collapsed。
- 弹窗六段文案全部显示，包含 6 分钟胜利条件、WASD、升级三选一、目标塔、中场 Boss、血瓶和暂停键。
- 主菜单左上角旧「15 分钟生存」已覆盖为「深海肉鸽 · 6 分钟生存」。截图见 [玩法说明](combat-ux-followup/menu-help.png)。
