# 128: R5-Q Grok、GLM 与 GPT 外观和状态动画

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

Grok、GLM、GPT 使用可区分、带纹理的正式外观，至少能看出待机、移动、攻击和受击状态。最终 Boss 接入新生成的白龙娘模型，原有血条、击杀通知、无投影和性能约束保持。

## Acceptance criteria

- [ ] Grok、GLM、GPT 外观可区分，材质和纹理完整，没有占位白模、悬空或比例失衡
- [ ] 三者至少有可读的待机、移动、攻击、受击表现；GPT 接入 #125 的源模型，Grok 与 GLM 使用免费许可或已确认可用资源
- [ ] 受击闪白结束后恢复原材质，血条挂点、击杀通知、无投影和模型高度保持正确
- [ ] 每个外部素材记录来源、许可与导入参数；200 怪性能门槛仍通过，截图和用户目视确认完成

## Blocked by

- #123
- #124
- #125

**Status:** ready-for-agent

## Editor 进展 2026-12-21

GPT R5 已导入并保存，在线 `gpt_r5_model_check` PASS，Body 指向 `SM_GPT_Q_Bailong_R5`（LOD0 149,866、3 级 LOD、CastShadow=false、四资产不 dirty），V7 引用者只剩 Normal、Base、Boss、Fast、Heavy。`verify_gate --gpt-r5 --skip-pie --skip-sim` 的 T11b PASS，但总判定仍被 HUD_STATS 2 项与 GPT_SKILL_GATE 1 项（`GptWarningActorClass`=None）挡住。编辑器窗口最小化，PIE、截图、四态、200 怪、3 分钟 Boss、显存均未验；许可待用户确认，所以上面四项都不勾选。
