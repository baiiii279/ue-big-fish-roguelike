# 0027 改版 5 review 后决定：卡等级显式计数与表现层例外

## 状态

已采用，2026-12-21。第 1 条取代 ADR-0019 第 5 条“卡等级不另存变量、按本局状态反算”。

## 背景

改版 5 code review 指出：`UBigFishRunUpgradeState` 显式保存卡等级没有 ADR 留痕；`EnemyAttackPose.h` 的姿态幅度未进 `BP_GameConfig`；`BigFishRunLibrary.cpp` 的命中 FX 与 GPT 技能状态放在函数库静态 `TMap`；`ReadTowerDamageMultiplier` 和 `BigFishMinimapProjection` 在读取失败时使用回退值。这些现象与 ADR-0019、AGENTS 的单一配置原则和 ADR-0011 的“读不到就 Error 不兜底”存在表面冲突，需要记录哪些是故意保留的例外，哪些仍未解决。

## 决策

1. 本局卡等级显式计数。`UBigFishRunUpgradeState` 保存六类基础属性卡（卡 0/1/2/10/11/12）与 4 号环绕刃卡的等级，`ReadCardLevel` 从 `GetCardLevel` 读取，应用卡时才 `IncrementCardLevel`。塔 Buff、外部加成和按最终属性反算会混入额外增量，无法可靠还原选过几次卡，因此不再按实际状态反推。此条取代 ADR-0019 第 5 条。
2. 攻击姿态幅度留在 `EnemyAttackPose.h`（Cast/Lunge/Contact 的位移与 Pitch 常量）。它们是程序化表现动画的幅度，不是伤害、速度、掉落或成长数值，不进入 `BP_GameConfig`，不视为对“玩法数值只放配置”的违反。
3. `BigFishRunLibrary.cpp` 中的命中闪白、受击火星、攻击姿态与 GPT 技能状态使用以 `TWeakObjectPtr` 为键的静态 `TMap`，是单次运行内的瞬时表现缓存，弱引用失效后由既有 Sweep 清理，不保存跨局进度。本轮接受为表现层例外，未迁入世界子系统；日志去重缓存也不含玩法状态。
4. 缺配置时的回退只允许保守的展示或无效值：
   - `ReadTowerDamageMultiplier` 在没有塔伤害层数、没有状态或 `TowerBuffDamagePct` 缺失/非正时返回 1.0，即塔伤害乘区不生效；不写回配置，不产生新的玩法数值。
   - `BigFishMinimapProjection::ProjectWorldToMap` 在传入半场长为非正数时用 4000 作分母防除零；该值与场地半边长同值，只影响小地图归一化，不参与伤害或命中判定。
   - 除此之外，玩法数值读不到仍遵守 ADR-0011 与 ADR-0015：打 Error 并停用对应效果，不新增静默数值回退。

## 后果

- 卡等级与实际效果解耦，塔 Buff 只改各自的层数与属性，不会污染普通升级卡的已选次数。
- 姿态常量与瞬时 FX 状态仍是 C++ 实现细节。review 提出的“全部配置化”和“迁入世界子系统”没有做，记录为有意例外；后续若要美术调参或新增跨帧状态，应改为配置字段或世界子系统，不继续扩大这张例外表。
- 小地图的 4000 回退值、`BigFishMinimap.cpp` 的 `MinimapHalfExtent` 与 `AArenaWallSkin::HalfExtent` 仍是三处独立常量，统一来源未处理。
