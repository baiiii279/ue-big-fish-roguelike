# 85: R2-I2 基础移速 600→500 并同步校验表

**What to build:** 玩家基础移速从 600 下调到 500，移速升级 +40 不变，校验表同步。

**Blocked by:** None

**Status:** done

- [x] PlayerMoveSpeed 600→500，升级 +40 不变
- [x] Tools/formal_defaults.py 同步
- [x] 静态门禁核配置与校验表一致，有造红记录
- [x] HUD 移速与角色 MaxWalkSpeed 读数一致
- [ ] 用户试玩确认手感
- [x] playcheck 与 verify_gate 通过

验证记录（2026-12-19）：配置 CDO 与校验表均为 500、升级增量 40；静态 `SPEED 配置=500 校验表=500 升级增量=40 问题=0`，两类内存造红均为 `问题=2` 并已还原。PIE `PlayerMoveSpeed=500`、`MoveSpeedRef=MaxWalkSpeed=740`、HUD 移速活文本 `740`（740=500+6×40，未写死）。playcheck 23 PASS/0 FAIL；全量 verify_gate PASS（round2_check 119/119，verify_pie 与 sim_full_run exit 0）。证据在 `Tools/out/art-20261219/`。
