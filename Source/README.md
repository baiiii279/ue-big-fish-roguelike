# Source

C++ 模块 `BigFishRoguelike`。只有一个蓝图函数库 `UBigFishMenuLibrary`，负责读 `BP_GameConfig` 的类默认并调 `GI_GameInstance.BuildMenuView`。玩法逻辑不在这里，见 ADR-0011。