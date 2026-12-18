# 76: R2-E2 EventGraph 的 GameMode Cast 空值修复

**What to build:** 修掉 BP_EnemyBase.EventGraph 对 BP_GameMode 的 Cast 失败后仍读分支属性的运行时错误：Cast 结果先判有效再分支。

**Blocked by:** 75

**Status:** ready-for-agent

- [ ] Cast 结果先判有效再分支，不再出现「读取非 UClass 属性」
- [ ] 沿用 E1 的 PIE 日志门禁，蓝图运行时错误为 0
- [ ] 读数落盘
- [ ] playcheck 与 verify_gate 通过
