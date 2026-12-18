# 45: T7 三选一升级池：质变卡（父 #38）

**What to build:** 三选一里出现多重射击、环绕刃 +1、扩散三张质变卡，选定后本局立即生效。数值放 BP_GameConfig 可调。

**Blocked by:** #41 T3

**Status:** done

- [x] 三选一里能出现多重射击、环绕刃 +1、扩散三张质变卡
- [x] 选定后本局立即生效
- [x] 数值从 BP_GameConfig 可调

落地：卡池与效果在 `UBigFishWeaponLibrary`（`FillUpgradeOptions` / `ApplyUpgradeOption`），蓝图只留两条调用；导弹局池 `{0,1,2,3,5}`，镰刀局池 `{0,1,2,4}`；权重与每级效果 10 项进 `BP_GameConfig`；门禁加 `quality_card_check`。PIE A/B：基线投射物唯一 16、峰值 2，`RunMultiShotCount=2`+`RunSpreadLevel=1` 后唯一 85、峰值 18。
