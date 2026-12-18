# 75: R2-E1 UpdateAnim 失效 Body 修复 + PIE 零蓝图报错门禁

**What to build:** 修掉日志里 BP_EnemyBase.UpdateAnim 访问已销毁 Body 的报错：敌人销毁后停止访问、缓存或先判有效；并加 PIE 零蓝图运行时错误门禁。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 敌人销毁后 UpdateAnim 不再访问失效 Body
- [ ] PIE 门禁只认强制会话日志路径，蓝图运行时错误 / Accessed None 计入 FAIL
- [ ] UpdateAnim 的 Body 报错消失，读数落盘
- [ ] 能脚本查出的不必要错误已做成门禁，并有造红记录
- [ ] playcheck 与 verify_gate 通过
