# 77: R2-F1 对局等级不封顶 + 可升过 3 级门禁

**What to build:** 对局等级不再被封顶在 3 级：CanStartLevelUp 不再拿商店单项上限 MaxUpgradeLevel 截断对局等级；单卡等级仍以 MaxUpgradeLevel 封顶。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] CanStartLevelUp 不再读 MaxUpgradeLevel 限制对局等级
- [ ] 静态门禁核这一点，有造红记录
- [ ] PIE 门禁实测同一局连续选卡升过 3 级（Level 1→4）并继续弹卡
- [ ] 全量门禁通过，证据落盘
- [ ] playcheck 与 verify_gate 通过
