# 91: R3-C2 地标与镜头跟随（HISM 装饰、围墙外观、镜头延迟/前瞻、前倾尘圈）

**What to build:** 新增 BP_ArenaDecor 用 HISM 放约 100 个低模地标（树 8、石 16、树桩/木栅 12、草簇 40、花 30），种子固定、避开出生点 300 半径、无碰撞、无 Enemy 标签、不投影、只接受光照、大件间距 800–1500；围墙外观换低模木栅/石墙段并保留 ±4000 碰撞；镜头保留 −75 度，SpringArm 加跟随延迟（CameraLagSpeed≈8、最大滞后 150）与沿移动方向前瞻最多 100；玩家移动时每 0.25 秒留 0.4 秒尘圈、身体前倾 ≤8°。素材用 Kenney/Quaternius CC0 低模，放 Content/Game/Art/Env/ 并附 README。

**Blocked by:** 89, 90

**Status:** done

- [x] HISM 装饰 106 实例、8 种网格、无碰撞、无 Enemy 标签、不投影、避开出生点 300 半径、大件最近邻 800–1500
- [x] 围墙外观替换为 160 段 CC0 木栅，四墙碰撞代理与 ±4000 trace 保持
- [x] PIE：移动时玩家屏幕最大偏移 45.91px、停步 0.5 秒内回中、俯角 −75±1
- [x] PIE：新增前倾 3°、含既有摆动的 BodyMesh 实测最大 7.53°；尘圈间隔约 0.25s、持续 0.4s 并按时回收
- [x] 200 聚怪性能仍过 #74 线：定向复测 47.0 / 29.8 FPS，常规密度 60.0 FPS
- [x] 静态 decor_check 与 PIE art91 阶段落地；三类造红还原归零；Slate 层 PIE 截图与读数落盘
- [x] playcheck 与 verify_gate 通过
- [ ] 用户试玩确认（脚本通过不等于用户验收）

全量证据在 `Tools/out/art-20261219/`：`art91_after_20261219-171525.png`、最终门禁日志 `art91_verify_gate_20261219-170638.log`、摘要 `art91_verify_gate_summary_20261219-171547.txt`。
