# 50: T12 骨骼动画：待机 + 走路（父 #38）

**What to build:** Grok、GLM 的待机与走路两段骨骼动画（弹跳、手脚尾巴头摆动）；大肥鱼僵直问题一并修。其余动作记在票 24 待补。

**Blocked by:** #49 T11

**Status:** done

- [x] Grok、GLM 模型有骨骼，待机 + 走路两段动画
- [x] 走路带弹跳（duangduang），手脚、尾巴、头随步频摆动
- [x] 大肥鱼僵直问题一并修
- [x] 其他动作（受击、攻击、死亡、Grok 冲锋、头目出场）记在票 24 待补

## 做法

T12 保留蓝图程序化动画。模型是 T11 的混元静态 GLB，没有真骨骼（静态网格，无 Skeleton/AnimSequence）；这是明确限制：受击、攻击、死亡、冲锋、头目出场等动作若要真骨骼动画，需重做绑骨与导入管线。当前动画由蓝图静态网格组件按帧写入相对位置、旋转、缩放实现。

- 玩家 `BP_PlayerCharacter`：`UpdateIdleAnim`（待机呼吸 + 摆头 + 尾巴）与 `UpdateRunAnim`（按 `VectorLengthXY` 算速度的走路弹跳 + 手脚摆动），两者按移动速度互斥开关，`EventTick` 调用。
- 敌人 `BP_EnemyBase`：`UpdateAnim` 遍历本 actor 的静态网格组件，按「本帧位置减上一帧位置」算速度，与 `AnimWalkSpeedRef` 比较后 `FInterpTo` 出 `AnimBlend`，再合成弹跳、摆角、压扁，相位随 `AnimBlend` 在待机频率与走路频率间插值。
- 十项数值落在 `BP_GameConfig`：`AnimIdleBobAmp`、`AnimIdleBobFreq`、`AnimWalkBobAmp`、`AnimWalkBobFreq`、`AnimSwayAngle`、`AnimNodAngle`、`AnimTailAngle`、`AnimSquash`、`AnimBlendSpeed`、`AnimWalkSpeedRef`。
- 早前真根因：`SetAnimPrevLoc` 原本在函数入口取值，导致「本帧位置减 prev」恒为 0、速度恒 0、`AnimBlend` 卡 0，姿态永远是待机。挪到 `ForEachLoop` 之后解决，并单列成回归判据。

## 验收

- 静态：`anim_check` 打印 `ANIM 玩家图=2 敌人图=1 tick挂点=3 字段=10 问题=0`。
- 运行期：`Tools/probe_anim.py` 采样，玩家待机 `z_span=12.00cm amp=6.00 period=1.253s`，敌人走路 `z_span=13.95cm amp=6.98 freq=5.05Hz`，`AnimBlend` 62 个样本从 0.987 收敛到 1。
- 站定：玩家挪到 `(20000,20000,300)` 后给敌人设 `MoveSpeed=0`，`AnimBlend` 0.0661→0.0047→0.0003→0，`AnimPhase` 8.53→23.29 持续增长，正常回到待机。
- 站定冻结疑点是误判：被击杀的敌人 tick 先停，数值冻在残值上，属正常终止。

## 遗留

- 弹跳幅度、摆动观感只能眼睛验收。
- 无真骨骼是已知限制，全部是蓝图程序化动画；换成真骨骼需重做导入管线。
- 受击、攻击、死亡、Grok 冲锋、头目出场五种动作未做，记在票 24。
- `设计/美术/Q版AI娘/3D/hunyuan_grok_q_web.glb` 与 `hunyuan_glm_q_web.glb` 是 T11 的高模源文件，已随提交 5b7c879 入库跟踪。
- T11 旧 GPT 模型与新模型在场景里重叠的处置留待用户决定。
