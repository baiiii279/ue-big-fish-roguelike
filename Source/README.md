# Source

C++ 模块 `BigFishRoguelike`。函数库包括 `UBigFishMenuLibrary`（读 `BP_GameConfig` 并调 `GI_GameInstance.BuildMenuView`）、`UBigFishWeaponLibrary`、`UBigFishSpawnLibrary`、`UBigFishRunLibrary`；武器基类 `AWeaponBase` 负责环绕刃旋转与接触扣血。玩法逻辑见 ADR-0011、ADR-0015。

`AArenaDecor` 在 8 个 HISM 中构建 106 个固定种子地标实例；`AArenaWallSkin` 在 1 个 HISM 中排四面木栅；`ABigFishArenaFeedback` 逐帧读取玩家移动，写 SpringArm 前瞻、身体前倾并驱动四片尘圈对象池。蓝图子类 `BP_ArenaDecor`、`BP_ArenaWallSkin`、`BP_ArenaFeedback` 是对应的资产权威，数值和约束由 `decor_check` 与 `round2_check --phases art91` 检查。更改这些 C++ 类后必须关闭编辑器重编译并跑全量门禁。
