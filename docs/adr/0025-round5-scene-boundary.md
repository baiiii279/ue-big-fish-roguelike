# 0025 改版 5 场景边界：无脚影、木栅贴边与空气墙

## 状态

已采用，2026-12-20。部分取代 ADR-0022 的玩家圆影与木栅外皮位置。

## 背景

试玩反馈角色脚下有方形黑影，上下木栅与外墙没贴齐，可见外墙仍在。场景边界需要只由木栅表达，碰撞仍要挡住玩家、敌人和投射物，刷怪点不能跑到场外。

## 决策

1. 删除 `BP_PlayerCharacter.PlayerShadow` 平面组件与 `M_PlayerShadow` 材质；方向光继续关投影，不恢复全局投影。
2. 木栅四面收进场地边界 ±4000：`AArenaWallSkin::HalfExtent=4000`，段中心线在 ±3900 四边、沿墙 -3900..3900 步长 200、每面 40 段，厚度朝外，外沿贴齐 ±4000；160 段实例的几何包围范围都在边界内，连续无缺口（#140）。
3. 原 `Wall_East/West/North/South` 保留为空气墙碰撞代理，位置与缩放不变（内表面 ±4000 与木栅外沿重合），网格 `bVisible=false`、不投影，木栅是唯一可见边界。
4. 玩家由空气墙的 CharacterMovement 碰撞挡住；`TickEnemy` 末尾把敌人中心夹在 ±(HalfExtent-50)；`UBigFishRunLibrary::EnforceProjectileBounds` 在每帧 Tick 链上按投射物速度预判，碰到边界时放到 ±(HalfExtent-40) 并停止移动，子弹不会越过木栅线。刷怪继续用 ±3850 反射与夹紧，仍在场内。

## 后果

- `round2_gate.lighting_check/walls_check/decor_check` 与 `round2_check.phase_walls/phase_spawn_safety/phase_art89` 改判新规则：`shadow=absent`、四墙 `visible=0`、木栅四面各 40 段且几何包围都在 ±4000 内、外沿贴 ±4000、空气墙内表面 4000。
- 运行期新增玩家 CharacterMovement 推墙、导弹飞行被挡、敌人越界回收检查；截图与人工目视仍由用户确认。
- 玩家脚影不再存在；场景观感与木栅接缝人工复核项归试玩验收。
