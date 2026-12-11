# 07: 局外四项购买生效并存档

**What to build:** 主菜单可以花金币购买生命、锋利、步伐、先机。等级、价格和能否购买由 BP_MenuGameMode 按配置计算，结果交给 GI 写入存档。GI 不算价。下一局能看出生命、伤害或移动速度的变化。先机的具体效果仍是未定：四项都要能买、能存档，先机不要编造效果。

购买链路要看见对局金币，依赖任务 06 把本局奖励写入存档，也依赖能回到主菜单。旧 json 里还没有单独的购买价格字段，不要把不存在的字段当成已有配置，也不要在执行节写死价格。击杀掉落或结算获得的金币要够把购买链路跑通。

**Blocked by:** 05 把已定数值收进 BP_GameConfig；06 接触伤害、死亡与结算回菜或重开

**Status:** ready-for-agent

- [x] 金币足够时可以买下生命、锋利或步伐中的一项，菜单上的等级和价格随之更新（2026-12-12 真点击实测 101→86→56→6，Lv 1/1/1）
- [x] 回到主菜单后，刚才的购买结果还在
- [x] 新开一局后，能观察到与所买项目对应的生命、伤害或移动速度变化（Lv=1 → 120/5/640，对照基线 100/0/600）
- [ ] 先机也可以购买并写入存档，但不编造未定的战斗效果（购买链四分支已核，先机那一次点击待补）
- [x] 对局里有金币来源，买完后金币会减少，价格由菜单 GameMode 按配置计算，测完恢复正式默认

## 2026-12-12 夜收口

- [x] 菜单视图链做深（ADR-0012）：S_MenuView 组件常驻 BP_MenuGameMode、BuildMenuView 单写点、GetUpgradePrice/GetMaxUpgradeLevel 算价入口、EnsureMenuView 删除——View invalid 归零、四价格 15/30/50/20 落位
- [x] 死状态拔除：LoadSave 四字面量（15/30/50/3）、GI 四变量、BP_GameMode.GameConfig 假引用全删，数值唯一来源回到 BP_GameConfig
- [x] 金价入账：EnemyGold/MidBossGold/BossGold = 1/20/40（迁自 设计/GameConfig数值.json，待用户点头），敌人死亡支平铺入账 → BankGold 结算闭环；类路由留给 #11
- [x] Gate 六条独立复测 + verify_gate 全门禁全绿（四组 bCanBuy 矩阵实测、PropsLease 实弹、25 项正式值校验、存档三读零变化）
- 原「已知 bug」三条（MenuViewRef 无写点、RequestRefreshMenu 全 0、LoadSave 字面量）全部修复
- 口径：字面「金币 15」一例为静态推导——MCP 拒写运行时对象；等价边界（金==价五路等值、同一 InRange/InclusiveMin 节点）已实测
- 待用户：金价 1/20/40 点头或改数；先机一次购买点击
