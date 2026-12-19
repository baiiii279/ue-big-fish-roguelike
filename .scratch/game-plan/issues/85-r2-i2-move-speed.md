# 85: R2-I2 基础移速 600→500 并同步校验表

**What to build:** 玩家基础移速从 600 下调到 500，移速升级 +40 不变，校验表同步。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] PlayerMoveSpeed 600→500，升级 +40 不变
- [ ] Tools/formal_defaults.py 同步
- [ ] 静态门禁核配置与校验表一致，有造红记录
- [ ] HUD 移速与角色 MaxWalkSpeed 读数一致
- [ ] 用户试玩确认手感
- [ ] playcheck 与 verify_gate 通过
