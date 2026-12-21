# 0019 三选一质变卡：卡池与效果统一放 C++ 函数库

## 状态

已采用，2026-12-17。第 5 条 Superseded by ADR-0027（2026-12-21，卡等级改为显式计数）。

## 背景

- 三选一原先由 `BP_GameMode.BeginLevelUp` 在蓝图里拼三张固定卡，改一项就要挪一堆节点。
- 票 #45 要求池里出现多重射击、环绕刃 +1、扩散三张质变卡，且没选的那把武器及其专属卡不进池，数值放 `BP_GameConfig`。
- 卡池抽取要按权重、按武器过滤、按当前等级剔除封顶卡，蓝图里做这些判断会变成一大片分支。

## 决策

1. 抽卡与应用效果都放 `UBigFishWeaponLibrary`，蓝图只留两个调用点：
   - `FillUpgradeOptions`：按权重抽三张不重复的卡，写 `OptionId0/1/2` 与 `S_UpgradeOption` 的 `OptionId/CurrentLv/MaxLv/Title/Description`；
   - `ApplyUpgradeOption(OptionId)`：按卡 id 改本局状态。
2. 升级入口仍是 `BP_GameMode.BeginLevelUp` 一个，`PickOption` 只负责三支应用与扣减，不新增入口。
3. 卡池按武器分：`StartWeaponId==0` 取 `{伤害, 生命, 移速, 多重射击, 扩散}`，`==1` 取 `{伤害, 生命, 移速, 环绕刃 +1}`；没选的那把武器的专属卡不进池。
4. 权重与每级效果读 `BP_GameConfig`：`UpgradeWeight*`、`UpgradeMultiShotAdd`、`UpgradeSpreadAdd`、`UpgradeMultiShotFanStep`、`UpgradeBladeAdd`。脚本不写死数值。
5. 卡等级不另存变量，每次按本局状态反算（伤害看 `GetWeaponDamageUpgradeLevel`，生命/移速按已加量除每级加量，多重射击与扩散看 `RunMultiShotCount`/`RunSpreadLevel`，环绕刃看现役刃数减配置基数）。少一份会和实际效果走偏的状态。

## 后果

- 蓝图侧改动集中在两条调用与三支应用，新增卡只改 C++ 卡表与配置。
- 卡面标题与描述由 C++ 拼，蓝图不再手写字面量；门禁核 `BeginLevelUp` 含 `FillUpgradeOptions`、`PickOption` 三支各调 `ApplyUpgradeOption`。
- 齐射角度也在同一函数库：`GetOpeningShotOffsets` 出偏移数组、`GetOpeningShotDirection` 按偏移转角，`FireOpeningShot` 用 `ForEachLoop` 逐颗 spawn。

## 张力

商店「锋利」升级累加 `RunDamageBonus`。原实现只有远程吃得到；code review 修复后 `ReadBladeDamageBonus` 并入 `RunDamageBonus`，镰刀每帧把当前伤害写回 `WeaponDamage`，近战同样吃锋利。

扩散只扩扇形角：`GetOpeningShotOffsets` 的弹数是 `1 + MultiShot`，`RunSpreadLevel` 只进 `FanAngle`（`SpreadLevel * UpgradeSpreadAdd`），不额外加弹。
