# 78: R2-F2 经验曲线 XPToNext = BaseXPToLevel×(Level+1) + 门禁

**What to build:** 经验需求随等级递增：初始 XPToNext = BaseXPToLevel，每次升级后 XPToNext = BaseXPToLevel ×（Level + 1）。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 初始 XPToNext = BaseXPToLevel
- [ ] 升级后 XPToNext 按 BaseXPToLevel ×（Level + 1）刷新
- [ ] PIE 实测连续升级 XPToNext 序列 1→2→3→4→5（BaseXPToLevel=1 注入时）
- [ ] 静态门禁核刷新接线，有造红记录
- [ ] playcheck 与 verify_gate 通过
