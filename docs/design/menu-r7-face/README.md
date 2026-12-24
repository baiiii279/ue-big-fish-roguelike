# 大肥鱼 R7 脸部微调

用户选定果冻海湾方向，并要求把 Q 版大肥鱼的圆睁大眼稍微收小、减少眼球凸出的感觉。成年设定提示词在 `03_DeepSeek娘_鲸鱼娘/提示词`，主要依据 A01 三视图正面与 B01 自然微笑：深蓝长发、蓝色眼睛、柔和二次元脸型、淡粉腮红；头顶环状呆毛、鲸鱼鳍耳、白女仆头饰与深藏青女仆装继续保留。

当前只做 Q 版脸部几何微调，不改服装、配色和贴图。原版模型在 Blender 中导入后，围绕两只眼睛做平滑椭圆权重变形：横向压缩、上眼睑比下眼睑多压一些、眼球沿深度方向后收，并轻度削平局部凸面。

三个候选：

- A 微调：横向 0.95，上眼睑 0.90，下眼睑 0.94，后收 4mm，削凸 0.08。
- B 清秀：横向 0.90，上眼睑 0.79，下眼睑 0.87，后收 6mm，削凸 0.18。当前推荐。
- C 细长：横向 0.86，上眼睑 0.72，下眼睑 0.83，后收 8mm，削凸 0.28。

用户看完三档后要求脸再细一点、不要那么圆嘟嘟，于是把脸部横向再收窄 8.5%：以 `x=-0.0358` 为中心，对 z 在 0.86 到 1.0 的区域全量作用，向 0.80 和 1.045 平滑衰减。脸部轮廓和同区域发丝一起收，皮肤与发丝之间不产生撕裂。

随后用户提供 `1000105075.jpg` 的 Q 版三视图，指定要参考图里的圆亮蓝眼，并否决了按椭圆权重压眼、拉脸的做法。当前环境调用不到 GLM，改用可用的千问 `qwen3.8-max` 给出方案：从原始 R6 模型重新开始，每只眼睛整块做 3D 相似变换，等比放大 1.22 倍，向内收 1.8cm、下移 1.2cm，瞳孔保持圆形；再对整个头部做 3% 的横向等比缩放收窄（z 0.78–0.86 渐变），不再做局部拉点。参数在 `variant_specs.json` 的 `qwen_final`，对比图是 `qwen_eye_scale_compare.jpg`。

细节：眼睛中心约在 `(-0.18918, 1.0419)` 与 `(0.11822, 1.0412)`；椭圆横向 0.118m、纵向 0.112m，权重从半径 0.82 开始衰减到 1.0；只处理世界 Y 在 -0.415 到 -0.24m 的前表面顶点，过滤刘海。

可用的工作文件是 `D:\Projects\BigFishRoguelike-Clean\可复用模型资产\R7_DafeiyuRefine\Dafeiyu_R7_Face_Work.blend`，原顶点位置存于同目录 `base_co_local.npy`，变形参数在 `variant_specs.json`，旧的三档对比脚本为 `build_face_variants.py`，Qwen 方案的脚本为 `build_qwen_eye_scale.py`。最终模型文件为 `Dafeiyu_R7_Final.blend`，透明主菜单立绘在 `docs/design/menu-r7-ui/jelly_mascot.png`，并已重新导入引擎的 `T_JellyMascot`。

局内同步：`game_exports/SM_Player_Dafeiyu_Q_R7.fbx` 是同一最终模型的 150000 三角面降面版本，重新导入 `/Game/Game/Player/Dafeiyu_Q_R6/SM_Player_Dafeiyu_Q_R6`。Nanite 关闭，材质使用原 `dafeiyu_q_r6_mat`，LOD 为 150000 / 37499 / 12000；还原了原资产约 180cm 高、脚底偏移 -100cm 的包围盒。

对比图：`compare_front.jpg`、`compare_34.jpg`。逐张渲染在 `renders/`。页面入口在 `docs/design/menu-compare/face.html`。
