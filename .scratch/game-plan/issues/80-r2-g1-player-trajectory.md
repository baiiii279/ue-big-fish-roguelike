# 80: R2-G1 删自动锁敌，只留玩家方向弹道 + 门禁

**What to build:** 删掉历史遗留的自动锁敌弹道，只保留玩家操控方向：导弹沿 WASD 设定的 AimDirection 飞，无输入时沿最后朝向；ADR-0018 朝向规则保持。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] FireOpeningShot 删除自动锁敌分支与 OpeningAim 相关变量
- [ ] 导弹沿 AimDirection 飞，无输入沿最后朝向，不自动拐弯
- [ ] 静态门禁核自动锁敌节点/变量不存在、基准方向来源正确，有造红记录
- [ ] PIE 实测方向与输入一致，读数落盘
- [ ] playcheck 与 verify_gate 通过
