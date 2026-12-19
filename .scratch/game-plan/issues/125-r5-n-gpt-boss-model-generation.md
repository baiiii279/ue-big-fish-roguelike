# 125: R5-N GPT 白龙娘 Boss 模型生成

## Parent

改版 5：塔任务、Boss 战、数值重平衡与视觉操作收口（#111）

## What to build

用用户已登录的混元 3D 网页端，拿用户给定的白龙娘设定图与已写好的提示词生成 GPT 最终 Boss 的带纹理 3D 模型。造型以白龙娘为准，比例和材质风格接近当前游戏里的 Q 版龙娘；本票只产出源模型与预览，不接入游戏。

## Acceptance criteria

- [ ] 输入来自 `C:\Users\baiiii\Desktop\ai娘\ai-chan-sheets\设定图\02_GPT娘_白龙娘` 的设定图和正面提示词，使用混元 3D 网页端生成，不用旧模型或其他角色冒充
- [ ] 成品可辨认出纯白长发、龙角、龙翼、龙尾和白紫配色服装，头身比例与贴图风格接近当前龙娘，俯视角下轮廓清楚
- [ ] 旋转检查正侧背，主体完整，没有明显缺件、破洞、悬空或未贴图白模；模型带材质和纹理
- [ ] 下载全分辨率源模型 GLB 与预览，记录参考图、提示词、网站模型版本与选项、生成日期和结果链接

## Blocked by

None (can start immediately)

**Status:** ready-for-agent

## 实现记录（2026-12-20）

- 源模型：`设计/美术/Q版AI娘/3D/hunyuan_gpt_q_bailong_r5.glb`，70,330,788 字节，SHA-256 `947f22db7877d22cf2cec48846b8b94346cc76075a9cffefb06feb473c3a2bc0`。本次在混元 3D 网页端新生成，旧 `gpt_q_bailong_hunyuan*.glb` 未动。
- 预览：`设计/美术/Q版AI娘/3D/hunyuan_gpt_q_bailong_r5_preview.png`，1,181,488 字节，2048x2048 RGBA PNG，SHA-256 `3323bd92b0d42dfe7026677c56f2bcf211375323a7a35775a405e742c6ea4bc9`。
- 参考裁图：`设计/美术/Q版AI娘/3D/ref_gpt_q_bailong_front_r5.png`，1024x1600，从 02 白龙娘三视图切片的正面单角色裁出，1,456,175 字节，SHA-256 `204dd35620f0d8719856fc26b05d9d49d9bd80510b78e9c8847a250157d648a6`。
- 任务：worksId `9821777055134a579eaa9ee5fbe9b079-0-469a4991-05b4-47f8-8a82-7cb58af8`，v3.6 高模，图生 3D 单图，2M 面，纹理开，4K JPEG，去光处理开，无缝贴图关；2026-12-20 03:29:50 +08 提交，03:36:10 完成，status 2。
- 提示词：网页该模式没有提示词输入框，`prompt` 实际为空串。正面提示词 `A01_三视图_正面.json` 只用于核对角色和裁图，未提交到网页。
- 校验：GLB 为 1 mesh、1 material、3 张 4096x4096 JPEG 贴图（baseColor、metallicRoughness、normal），1,996,110 三角面；完整结构与哈希见 `设计/美术/Q版AI娘/3D/R5_GPT白龙娘_生成记录.md` 和 `设计/美术/Q版AI娘/生成记录/hunyuan_r5_gpt_bailong.json`。
- 待人工：执行环境不能查看图片，未做正侧背旋转目视。第 2、3 条的外观、造型相似度和完整性待用户看预览与 GLB 后确认。本次未导入或接入游戏。
