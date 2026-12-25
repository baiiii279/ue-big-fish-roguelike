# 最终 Boss 与成长曲线验证

日期：2026-12-25。环境：UE 5.8，离屏 PIE 1280×720，分支 `balance/final-boss-hp-growth-curve`。`BigFishRoguelikeEditor Win64 Development` 构建成功，更新后的 `Tools/r8_pie_verify.py` 返回 `R8_VERIFY_PASS`，没有失败项。

> 后续调整：最终 Boss 已提高到 72000，BOSS IV/V、后期刷怪与 BGM 优先级见 [后期压力与最终 Boss 阶段验证](endgame-balance-followup.md)。最终 Boss 生命现在只从 `GptMaxHealth` 读取，代码常量已删除。下文是当时值。

## 最终 Boss

- `R8FinalBossHealth` 从 7200 提高到 36000；配置字段 `GptMaxHealth` 从 7200 改为 36000。
- 加速 PIE 在最终 Boss 出场时读到 `MaxHealth=36000`、采样到 `Health=35969.2`、体型 1.72，旧值 7200 不再出现。

## 小怪成长

- 沿用 1:00 后的 5 个成长档位，把每档线性 +4% 生命、+2% 伤害改为二次曲线。
- 第 1–5 档生命倍率为 1.04 / 1.12 / 1.24 / 1.40 / 1.60，接触与远程伤害倍率为 1.02 / 1.06 / 1.12 / 1.20 / 1.30。
- PIE 的 `R8Grown` 采样里，普通怪 `MaxHealth` 出现 6.24 / 6.72 / 7.44 / 8.4 / 9.6；重型出现 16.64 / 17.92 / 19.84 / 22.4 / 25.6；最高样本 32.0。普通怪与重型旧线性上限分别是 7.2 和 19.2。
- 改动只作用于普通、快速、重型与远程小怪，Boss 与最终 Boss 不参与成长。
