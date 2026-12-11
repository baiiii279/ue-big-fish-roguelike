# 06: 接触伤害、死亡与结算回菜或重开

**What to build:** 敌人碰到玩家会按配置扣血。生命到 0 时由 GameMode 判定并准备打开结算：先把本局金币和奖励提交给 GI 写入存档，再由 AC_UIFlow.ShowResult 展示结算。不要由 GameMode 直连控件或自己 CreateWidget。玩家可以选择重开或回主菜单。切关只走 RequestRetry 和 RequestOpenMenu，OpenLevel 放在最后。重试必须再走 OpenLevel 和本关 TryStartRun，不得另开一套刷怪入口。DefaultInput 里的 Restart=R 不得直接调用 OpenLevel。不要把 RunDuration 接成结束条件。

失败条件本身仍待用户确认，本任务只把生命归零接到已有结算入口。结算界面出现不等于门控已完成：停走、停刷、停火和结算期间不再受伤，仍归任务 09。

**Blocked by:** 05 把已定数值收进 BP_GameConfig

**Status:** ready-for-agent

- [ ] 开局后被敌人持续碰上，玩家生命会下降，对局界面能看出生命变化
- [ ] 生命到 0 后出现结算界面，且本局金币已先写入存档
- [ ] 从结算回到主菜单，看到的是正式主菜单，不是猫作业界面，菜单能看到已提交的金币
- [ ] 从结算重开后进入新的一局，路径是 RequestRetry、OpenLevel 和 TryStartRun，开局导弹和第一波刷怪仍然按正式规则工作
- [ ] 没有把 Restart=R 直接接到 OpenLevel，也没有把 RunDuration 接成结束条件
- [ ] 击杀计数接上敌人死亡事件：4.4 A/B 实测两组 `Kills` 都是 0，B 组 7 秒内实际死了 10 个，结算界面的击杀数因此不准

## 2026-12-12 夜进展

- 击杀入账已接在敌人死亡支（`RunGold += EnemyGold`，Dummy/Boss 各一份，平铺不按类路由）——为 #7 购买链供金币；BankGold 结算闭环已实测（杀 1 只 → 存档金币 0→1 → 菜单显示 1）
- 整条链路已实测走过：开局 → 死亡结算 → 回菜单 → 购买 → 重开（120/5/640）；逐条勾选待按票面判据单独核
- 遗留：死亡支有 PrintString 调试刷屏（非 Error），本票收口时清掉
