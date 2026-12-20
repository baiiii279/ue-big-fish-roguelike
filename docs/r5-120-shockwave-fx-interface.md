# R5 #120 冲击波环形特效接口

本分支基于 `caf2300`，只补 #120 中不依赖 #119 的离线源码与静态检查。离线 UBT `BigFishRoguelikeEditor Win64 Development` 编译通过，日志仅有既有的 `ArenaDecor.cpp` 浮点截断警告。未启动或连接编辑器、PIE、浏览器；运行期与视觉结论待编辑器可用后补。

## 对象与槽位

`ABigFishArenaFeedback` 新增独立的四槽 `ShockwaveRing0..3`，组件标签为 `ShockwaveFx`，无碰撞、无重叠事件、不投影、不影响导航，初始隐藏。`PlayShockwave` 按环形游标复用下一槽，池满覆盖未过期槽，不新增 Actor，也不触碰原四槽 `DustRings`、十槽 `HitSparks`、既有前瞻、前倾、轻震或相机偏移。

冲击波环复用 `/Game/Game/Art/Env/SM_DustRing.SM_DustRing` 与 `/Game/Game/Art/Env/M_DustRing.M_DustRing`。`BeginPlay` 为每个槽单独创建 MID，只写标量参数 `Opacity`；尘圈、火星与冲击波各持独立 MID 数组。

## 调用接口

`ABigFishArenaFeedback::PlayShockwave(const FVector& Center, float Radius)` 是公共 C++ 接口。`UBigFishWeaponLibrary::TryFireShockwave` 在等级、Pawn、战斗门控、冷却与配置校验都通过并写回 `RunShockwaveReadyTime` 后，查找世界中的反馈 Actor 并调用一次。命中敌人数量不再决定返回值；成功释放即返回 `true`，零命中也会出环，范围伤害循环保持不变。

## 时间与视觉

- 每槽从触发时刻立即进入 Alpha 0，位置为中心 XY、地面 Z=2.0，旋转归零。`ShockwaveFxLifetime` 默认 0.4 秒。
- 终态缩放为 `max(Radius / 50, 0.01)`，对应 `SM_DustRing` 外圈 50 cm；视觉缩放从终态的 15% 向终态线性增长，XY 同步，Z 固定 1。
- 透明度从 0.9 线性降到 0，同时写入 MID 的 `Opacity` 参数。到期槽隐藏，缩放与透明度读数清零，`ActiveShockwaveCount` 重新统计。
- 年龄用 `DeltaSeconds` 累加，仅在 `UBigFishRunLibrary::IsCombatBlocked(this)` 为假时推进。暂停、升级面板、结算或未开局时冻结，恢复后从原年龄继续；不依赖 `World->GetTimeSeconds()`，因为本工程手动暂停只改 GameMode 门控，世界时钟仍会走。
- `UpdateShockwaves` 在找不到 Pawn 的提前返回之前运行，玩家死亡或切换状态时不会遗留无法回收的活动槽。

## 可读状态

| 字段 | 含义 |
| --- | --- |
| `ShockwaveFxCount` | 累计成功调用 `PlayShockwave` 的次数 |
| `ActiveShockwaveCount` | 当前未过期活动槽数，不超过 4 |
| `ShockwaveFxLifetime` | 单次扩散总寿命，默认 0.4 秒 |
| `ShockwaveFxScales` | 四槽当前缩放镜像；空闲与到期为 0 |
| `ShockwaveFxOpacities` | 四槽当前 MID `Opacity` 镜像；空闲与到期为 0 |
| `ShockwaveRings` | 四个 `UStaticMeshComponent`，可用于读可见性、缩放和实际材质参数 |

## 编辑器与测试待办

本次不改 uasset，不加 `BP_GameConfig` 或 `BP_GameMode` 字段。C++ 重编译后第一次打开编辑器时，确认 `BP_ArenaFeedback` 子类自动实例化四个 `ShockwaveRing` 组件；若蓝图提示父类布局变化，按编辑器流程重编译并保存该蓝图。默认暖灰材质如需更亮或更醒目的专用材质，另在编辑器复制材质并重指槽位；当前未做。

待编辑器空闲后在现有 `round2_check` 框架补阶段，不另造总门禁：

1. 暂借 `RunShockwaveLevel=1` 与较短冷却，空场触发一次；确认 `ShockwaveFxCount` 增一、至少一个环可见、位置在玩家脚下。
2. 高频采样同一活动槽，确认 XY 缩放单调增、`ShockwaveFxOpacities` 与材质 `Opacity` 单调降；0.4 秒后全部隐藏、缩放和透明度为 0、`ActiveShockwaveCount=0`。
3. 寿命内连续触发超过四槽，确认峰值活动数不超过 4，结束后无残留，且 `DustCount/ActiveDustCount` 与 `HitSparkCount/ActiveHitSparkCount` 的原测试不退化。
4. 环活动时暂停 1 秒再恢复，确认暂停期间缩放、透明度、活动计数不变，恢复后续算；升级面板打开和关闭同样验证。
5. 敌人在半径内外各放一只，确认伤害为 `UpgradeShockwaveDamage × 等级`，零命中仍返回成功并出环。
6. 截图核对扩散环清晰可见、不与脚步尘圈混淆；补默认命中密度下帧时间采样。视觉、手感与性能未验证前不把 #120 记为完成。
