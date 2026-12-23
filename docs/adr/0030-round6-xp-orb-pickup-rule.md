# 0030 改版 6：经验球 50 厘米单一入账与原地吸取动画

## 状态

已采用，2026-12-21。距离比较于 ADR-0033 改为水平距离，球心落地。 取代旧 BP_XPGem 的 150 厘米距离拾取与 60 厘米碰撞球拾取两条路径。

## 背景

怪物死亡后的经验球没有可见网格，靠近就结算，且距离与碰撞两条路径都可能入账。改版 6 要求经验球可见、原地等待、50 厘米内自动入账并播放吸取消失动画。

## 决策

- BP_XPGem 持一个可见 StaticMesh 组件 GemMesh 与材质 M_XPGem，不投影、无碰撞，全场统一一种外观。网格与材质需用户目视确认。
- 自动入账只认「经验球到玩家距离不超过 BP_GameConfig.GemPickupRadius（正式值 50 厘米）」这一条规则。旧 150 厘米距离比较、60 厘米碰撞球与重叠事件分支移除。
- 经验球不追玩家、不磁吸、不移动。进入 50 厘米后 BP_XPGem.ApplyPickup 先检查 bPicked 保证只入账一次，置位后立刻按原逻辑加经验并 TryConsumePendingLevelUps，升级弹窗不等待动画。
- 入账后在同一位置播吸取动画：AnimTime 推进，GemMesh 从 StartScale 收缩到 0，材质标量参数 Glow 通过 Custom Primitive Data 变亮，AnimTime 到达 BP_GameConfig.GemPickupAnimDuration（正式值 0.2 秒）后 DestroyActor。
- 动画与拾取共用 UBigFishRunLibrary.IsCombatBlocked 门控：暂停、选卡、结算或未开局时 Tick 提前返回，不入账、不推进 AnimTime、不改变缩放与亮度。
- 经验值、掉率、经验曲线与升级逻辑不变；新增数值只进 BP_GameConfig。

## 后果

- 静态门禁 xp_orb_check 检查网格、材质、不投影、配置半径与动画时长、单次入账守卫和门控接线；PIE 门禁 round2_check --phases xp 检查提前拾取、重复入账、动画冻结与销毁。
- 经验球造型、颜色与动画观感仍需用户实机目视确认，自动门禁不能代替。
