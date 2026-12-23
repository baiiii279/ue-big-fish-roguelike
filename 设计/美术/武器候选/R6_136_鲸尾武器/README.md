# R6 #136 鲸尾武器候选

大肥鱼 #136 改版的视觉候选：鲸尾环绕刃与小鲸鱼弹。当前只到候选阶段，未导入 UE，未修改 Content/Config/Source，也未替换现役 SM_Scythe / SM_Bullet。程序化原创，CC0-1.0。

## 文件

- SM_WhaleTailBlade_Candidate.obj：鲸尾环绕刃，3828 三角面，单连通闭合流形，材质槽 M_WhaleTailBlade。
- T_WhaleTailBlade_Candidate_BaseColor.png、T_WhaleTailBlade_Candidate_Emissive.png：1024² RGB 基色与自发光。
- SM_WhaleProjectile_Candidate.obj：小鲸鱼弹，3928 三角面，4 个闭合壳，材质槽 M_WhaleProjectile。
- T_WhaleProjectile_Candidate_BaseColor.png、T_WhaleProjectile_Candidate_Emissive.png：1024² RGB 基色与自发光。
- candidate_manifest.json：来源、材质意图、边界、轮廓读数、资产与预览哈希。
- SOURCE_RECORD.md：参考提示词、生成方式、许可和未直接查看设定图的说明。
- 预览/：00 到 09 共 10 张离线预览。
- SHA256SUMS.txt、validation_report.txt：文件哈希与离线校验输出。

## 尺寸与朝向

- 鲸尾刃包围盒 x -79.5..88.0，y ±46.07，z ±7.39 cm，与现役 SM_Scythe 同枢轴、同朝向、同标称尺寸。两片水平尾叶朝 +X 分叉，缺口深约 27.75 cm；尾柄向 -X 收窄成单根，尾柄宽约 4.56..7.89 cm，没有刀柄、握把或柄头。
- 小鲸鱼弹包围盒 x -30.0..32.0，y ±7.42，z ±7.8 cm，与现役 SM_Bullet 同枢轴、同朝向、同标称尺寸。圆钝头朝 +X，后部是两片水平尾叶，身体两侧有侧鳍。
- 两张 OBJ 的 +X 都向前。刃尖与鲸鱼鼻尖都落在 +X 端。

## 生成与检查

```
python Tools/gen_whale_weapon_candidates.py
python Tools/render_whale_weapon_previews.py
python Tools/whale_weapon_candidate_check.py --write-sums --report "设计/美术/武器候选/R6_136_鲸尾武器/validation_report.txt"
python Tools/test_whale_weapon_candidate_check.py
```

校验器按仓库相对路径定位候选目录，换机器重跑前先确认仓库根目录。离线检查只证明文件、网格、贴图、哈希和预览可读，不等于用户视觉验收。

## 视觉闸门

仍待用户目视确认：

- 鲸尾刃俯视是否一眼读成鲸尾鳍，而不是月牙、镰刀或普通加了尾巴的弯刃。
- 鲸尾刃 3/4 近景的深蓝配色、浅蓝鳍条和冰蓝嵌线是否接近大肥鱼。
- 2/3/4 刃等角排布在俯视下的辨识度。
- 小鲸鱼弹近景、俯视大小关系、+X 飞行方向是否可读。

通过后才导入、接线、做实机截图和清理旧资产。旧 R6_136 月牙候选已作废，本目录没有复制任何月牙候选资产。
