# R6 大肥鱼 Q 版 3D 候选

#135 的候选交付。用户 2026-12-21 目视通过候选 `e500988`，已导入 `/Game/Game/Player/Dafeiyu_Q_R6` 并替换玩家外观；2026-12-22 修后实机图确认，旧大肥鱼引擎资产与旧源二进制已删除，来源文字记录保留。先看 `预览/05_四向一览.png` 与 `预览/06_与V7旧版对照.png`。

`candidate/dafeiyu_q_r6_candidate_180cm.glb` 是把根节点统一缩放到 1.8 m 的候选。`raw/dafeiyu_q_r6_raw.glb` 是混元原样下载，`source/` 是三张 4K 源贴图。

本次用仓库已有的 Q 版三视图裁片生成，未用成年比例参考，也未改动旧模型。记录见 `记录/生成记录.md`，哈希见 `manifest.json` 和 `SHA256SUMS.txt`。

离线检查：`python Tools/r6_135_dafeiyu_candidate_check.py`；记录与哈希核对：`python Tools/r6_135_dafeiyu_candidate_check.py --records`；测试：`python -m unittest Tools.test_r6_135_dafeiyu_candidate_check -v`。技术检查通过不等于美术通过。

2026-12-21 记录整理：三份离线检查记录的 `model` 由绝对路径改为仓库相对路径，其余内容不变；哈希按当前文件重发。
