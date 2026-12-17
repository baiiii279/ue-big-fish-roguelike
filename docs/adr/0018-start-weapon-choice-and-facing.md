# 0018 开局自选初始武器与朝向规则

## 状态

已采用，2026-12-16。

## 背景

- 盘上大肥鱼同时发导弹又自带环绕刃，两把武器混在一起。用户要求分开，并改成开局自选武器（类似选职业）。
- 角色行走时的朝向不受 WASD 控制，用户指为 bug。
- 用户要求：有方向的武器让角色面朝攻击方向；无方向的武器按移动方向朝向。

## 决策

1. 主菜单新增「选择武器」区：开局导弹 / 镰刀（环绕刃）二选一，选完再点开始。
2. 没选的那把武器本阶段不进三选一池；两把武器属性相同（数值一致），伤害与升级各自独立结算。
3. 初始只带选中的那把武器：导弹不再自带镰刀，镰刀也不再自动出现。
4. 朝向规则：
   - 有方向武器（导弹）攻击时，角色面朝攻击方向；
   - 无方向武器（镰刀）按 WASD 移动方向朝向，停步保持最后朝向。
5. 武器升级是两套独立的技能线：
   - 导弹线：冲击波、裂变飞弹、武器进化作为导弹的升级技能；
   - 镰刀线：镰刀自己一套升级技能。
6. 升级池加入质变卡（多重射击、环绕刃 +1、扩散等），先做多重射击和环绕刃 +1。

## 后果

- 原规格「开局只有导弹」作废；旧「大肥鱼自带镰刀」是实现 bug，修掉。
- 武器与投射物基类、伤害结算按武器分开（开局导弹、BP_OrbitBlade 各自独立）。

## 实现落点

- `GI_GameInstance.StartWeaponId`：0 导弹、1 镰刀，默认 0。
- 主菜单 `WBP_MainMenu`：`BtnWeaponMissile` / `BtnWeaponBlade` 各调 `AC_UIFlow.RequestChooseWeapon(WeaponId)`，再调 `RequestRefreshMenu` 回显；只有 `BtnStart` 调 `RequestStartRun`。
- `AC_UIFlow.RequestChooseWeapon` 写 `StartWeaponId`；`ApplyMenuView` 末尾用 `GetWeaponChoice` 回显 `TxtWeapon`。
- `UBigFishWeaponLibrary.ApplyRunLoadout` 读 `StartWeaponId` 决定是否发镰刀；`UsesOpeningProjectile` 作 `FireOpeningShot` 的分支条件，镰刀局不发导弹。
- 伤害升级按武器分叉：`GetWeaponDamageUpgradeStep` / `GetWeaponDamageUpgradeLevel` / `AddWeaponDamageUpgrade`，`BP_GameMode.BeginLevelUp` 只用这三个，不再直读 `UpgradeRunDamageBonus`。
- 朝向：`BP_PlayerCharacter.UpdateRunAnim` 按 `bAimHasBeenSet` 在 `AimDirection` 与 `Velocity` 间选择目标朝向，再 `RInterpTo`。

## 张力

`ApplyMenuView` 里读 `GetWeaponChoice`，属控件侧读 GI，与「控件不直送 GI」约定方向相反。取的是只读选择值、不写状态，暂按此放宽；后续若要收回，把武器选择塞进 `S_MenuView`，由 `BP_MenuGameMode` 填。
