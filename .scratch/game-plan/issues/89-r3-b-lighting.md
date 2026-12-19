# 89: R3-B 去投影降光照（关方向光投影、锁曝光、玩家圆影）

**What to build:** L_Arena：DirectionalLight 关投影（CastShadows=false、DynamicShadowDistanceMovableLight=0），强度降到现场值约 35–40%（目标 3–4），颜色略暖 (1.0,0.96,0.88)，SpecularScale 0.3；SkyLight 1.0→0.8；后处理锁曝光（Min/Max=1.0）曝光补偿 −0.3、Bloom 0.2、Contrast 1.05、Saturation 1.05、Vignette 0.15；雾密度 0.008、最大不透明度 0.4、起始 2000、淡青；玩家脚下圆影替代投影（半径约 60、不透明度 0.35）。

**Blocked by:** None

**Status:** done

- [x] DirectionalLight 投影关闭，强度在目标区间（现场 6，按绝对值 3–4 取 3.5）
- [x] SkyLight / 后处理 / 雾按方案落地
- [x] GPT 不过曝：PIE 截图平均亮度 70–170、过曝像素 <2%，附前后对比
- [x] 玩家脚下圆影已装；敌人/道具/围墙静态核对与运行期核对不投影可见
- [x] 静态门禁 + 造红（恢复投影/强度/曝光解锁）
- [x] PIE 窗口截图（带 Slate 层）+ 亮度读数落盘
- [ ] 用户试玩/目视确认（脚本与截图已就绪，待确认）
- [x] playcheck 与 verify_gate 通过
