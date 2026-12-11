# GLOSSARY

项目领域词与架构词的唯一叫法。写文档、注释、票面都用这里的名字。

| 词 | 含义 |
| --- | --- |
| 菜单视图（MenuView） | 主菜单要显示的全部派生值：金币、四个价格、四个等级、四组可买性。由 `BuildMenuView` 从配置与存档算出，控件只消费不计算 |
| 算价入口（GetUpgradePrice） | `BP_MenuGameMode` 上按 Index 给价格的唯一入口，谁要价格都问它，不许自己比配置 |
| 正式值（FORMAL） | `formal_defaults.FORMAL_CFG` 记录的正式数值，盘上任何时刻必须等于它 |
| 短局临时值（SHORT_CFG） | 验证脚本为快死路径写的临时数值，只许通过借用存在，不许留在盘上 |
| 借用（PropsLease） | 测试写正式资产的唯一通道：快照 → 覆盖 → 原样还原 → 读回比对，不符报错不兜底 |
| 单一写点 | 一个状态只有一个地方能写；其余全是读者。`MenuViewRef` 的写点在 `BuildMenuView` |
