# 0024 改版 5 输入与朝向分离

## 状态

已采用，2026-12-20。

## 背景

改版 4 虽然把镰刀朝向改为跟随 WASD 水平速度，但导弹武器在 `bAimHasBeenSet=false` 时仍回退到速度方向，WASD 因此会改变角色面向和子弹初始方向。试玩反馈要求 WASD 只负责移动与镰刀朝向，方向键只负责子弹瞄准，两套输入互不改写。

## 决策

1. WASD 只产生移动输入，不改写 `AimDirection` 或 `bAimHasBeenSet`。方向键只更新 `AimDirection` 与 `bAimHasBeenSet`，不移动玩家，也不影响镰刀朝向。
2. 朝向继续集中在 `UBigFishWeaponLibrary::GetWeaponFacingDirection`。镰刀只取水平速度，停步保持 `CurrentYawRot` 并忽略瞄准；导弹在 `bAimHasBeenSet=true` 时取最后瞄准方向，否则保持当前朝向 `CurrentYawRot`（缺字段时回退 ActorForward），不再回退速度。
3. 停步或松开方向键不清空 `AimDirection` 与 `bAimHasBeenSet`，子弹武器继续面朝最后瞄准方向。
4. `FireOpeningShot` 的发射基准方向直接复用 `GetWeaponFacingDirection`，不再自建“瞄准/速度/朝向”选择链。

## 后果

- 取代 ADR-0023 第 6 条与 ADR-0021 第 6 条中“导弹未设置瞄准时回退速度”的表述。
- 未按过方向键的子弹局即使一直用 WASD 移动，角色和子弹也保持当前朝向；首次按下方向键后才面朝瞄准方向。
- 真实键位行为由现有 `round2_check` 的 `input` 阶段通过本编辑器 PIE 预览窗口注入窗口按键并读取位移、速度、朝向、瞄准状态与子弹方向验证；无法运行 GUI 注入的环境仍归人工试玩。
