# Source

C++ 模块 `BigFishRoguelike`。两个蓝图函数库 `UBigFishMenuLibrary`（读 `BP_GameConfig` 类默认并调 `GI_GameInstance.BuildMenuView`）、`UBigFishWeaponLibrary`（开局按配置写移速并生成环绕刃），一个武器基类 `AWeaponBase`（环绕刃的旋转与接触扣血）。玩法逻辑不在这里，见 ADR-0011、ADR-0015。