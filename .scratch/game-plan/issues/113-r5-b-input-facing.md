# 113: R5-B 输入与朝向分离

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

WASD 只移动并决定镰刀朝向，方向键只负责子弹瞄准。子弹武器面朝最后瞄准方向，镰刀武器只跟水平速度朝向，两套输入互不改写，停步都保留最后朝向。

## Acceptance criteria

- [ ] WASD 只改变移动，箭头键不移动玩家；WASD 不改写 AimDirection 或 bAimHasBeenSet，箭头键不改写镰刀朝向
- [ ] 子弹武器角色面朝最后瞄准方向，松开后保留；未设置瞄准时才回退到当前朝向
- [ ] 镰刀武器角色和镰刀朝向只跟水平速度，停步保留，方向键无影响
- [ ] PIE 覆盖真实键位与停步保持；不能可靠注入的实键项明确列人工待验，不把静态检查当通过

## Blocked by

None (can start immediately)

**Status:** ready-for-agent
