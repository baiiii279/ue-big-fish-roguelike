# 91: R3-C2 地标与镜头跟随（HISM 装饰、围墙外观、镜头延迟/前瞻、前倾尘圈）

**What to build:** 新增 BP_ArenaDecor 用 HISM 放约 100 个低模地标（树 8、石 16、树桩/木栅 12、草簇 40、花 30），种子固定、避开出生点 300 半径、无碰撞、无 Enemy 标签、不投影、只接受光照、大件间距 800–1500；围墙外观换低模木栅/石墙段并保留 ±4000 碰撞；镜头保留 −75 度，SpringArm 加跟随延迟（CameraLagSpeed≈8、最大滞后 150）与沿移动方向前瞻最多 100；玩家移动时每 0.25 秒留 0.4 秒尘圈、身体前倾 ≤8°。素材用 Kenney/Quaternius CC0 低模，放 Content/Game/Art/Env/ 并附 README。

**Blocked by:** 89, 90

**Status:** ready-for-agent

- [ ] HISM 装饰约 100 实例、6–8 种网格、无碰撞、无 Enemy 标签、不投影、避开出生点 300 半径、大件间距 800–1500
- [ ] 围墙外观替换且碰撞仍在
- [ ] PIE：移动时玩家屏幕偏移 ≥20px、停下 0.5 秒内回中、俯角 −75±1
- [ ] PIE：尘圈与前倾
- [ ] 200 聚怪性能仍过 #74 线（平均 ≥30 FPS、1% low ≥20 FPS）
- [ ] 静态/PIE 门禁 + 造红；PIE 窗口截图（带 Slate 层）+ 读数落盘，用户确认
- [ ] playcheck 与 verify_gate 通过
