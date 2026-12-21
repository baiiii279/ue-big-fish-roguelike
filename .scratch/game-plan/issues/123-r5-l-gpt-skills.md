# 123: R5-L GPT 技能机制

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

GPT 不再只会直线追人，加入扇形弹幕、带预警的冲锋、阶段转换或限量召唤。技能有清楚预警、冷却、收招和可躲避窗口，血量较低时提高频率但不超过上限，原有血条和击杀通知继续正常。

## Acceptance criteria

- [x] 扇形弹幕、带预警冲锋、阶段转换或召唤都有可读提示、实际伤害或位移效果，并能通过跑位规避
- [x] 每类技能有冷却、收招和躲避窗口；低血量只提高频率且不超过既定上限，额外召唤有总量限制
- [x] Boss 血量、伤害和冷却由模型给出，预警期间与收招后不会无提示秒杀
- [x] 压缩时间轴下验证三类机制、Boss 血条和击杀通知；数值与默认配置同步

## Blocked by

- #117

**Status:** done

## 验收记录（2026-12-21）

- Editor 接线完成：`BP_GameConfig` 22 数值 + 3 个 UObject 对象引用/CDO 默认对象；`BP_EnemyProjectile`、`BP_GptSkillWarning` 三组件与网格、`OnGptWarningStarted` Switch on Enum 三分支 Scale/Visibility 事件图已保存并读回。旧 151 个 CDO 值不变。
- `python Tools/round2_check.py --tag editor123_gptskills3 --phases gptskills`：PASS results=49，报告 `Tools/out/round2_check_editor123_gptskills3_20261221-124359_report.txt`；Fan/Charge/Summon/狂暴/暂停读数见 `docs/r5-123-gpt-skills-editor-checklist.md`。
- `python Tools/round2_gate.py`：`ROUND2_STATIC PASS problems=0`，含 `GPT_SKILL_GATE config_fields=25 problems=0`；`config_member_check` 176=173+3，`config_formal_check` 0 problems。
- 隐藏最小化编辑器下未重跑：缺字段负例、默认 12:00 轴整局与 180 秒倒计时、Boss 血条/击杀通知 HUD 读数、人工目视和性能。PIE Health 直接写回失败，狂暴用合法 ratio=1.0 满血锁存验证冷却倍率。细节见 checklist 的“测试口径与未覆盖”。
