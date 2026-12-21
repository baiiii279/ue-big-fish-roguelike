# R5 GPT 白龙娘 Boss 模型生成记录

> 2026-12-21 #134：本文是保留的来源与生成文字档案。文中的 GLB、预览 PNG、参考裁图、离线包和 R5 专用工具已删除；许可仍待确认。现行唯一白龙为 V7。

票 #125。2026-12-20 在腾讯混元 3D 网页端 3D Studio 的图生 3D 高模模式重新生成。产物是这次新生成的带纹理源模型；此前入库的 `gpt_q_bailong_hunyuan*.glb` 未改动、未参与本次生成。本次不接入游戏。

## 任务与状态

| 项 | 值 |
|---|---|
| 网页 | https://3d.hunyuan.tencent.com/studio/creation/model/high |
| worksId | `9821777055134a579eaa9ee5fbe9b079-0-469a4991-05b4-47f8-8a82-7cb58af8` |
| 几何任务 taskId | `9029b2f2-fbe2-11f1-89a5-fe38f52ee3d5` |
| 纹理任务 taskId | `e84c79c1-fbe2-11f1-89a5-fe38f52ee3d5` |
| 提交 | 2026-12-20 03:29:50 +08；startedAt 03:29:52 |
| 完成 | 2026-12-20 03:36:10 +08；约 6 分 20 秒 |
| 页面状态 | status 2，pipelineStatus 2，errorMsg 为空；重载后任务进入资产列表 |
| 模型 | `hy-3d-image2geometry-v3.6;hy-3d-image2texture-v3.6`，modelVersion `v3.6` |

## 输入

- 网页模式：高模生成 → 图生 3D → 单图 → 上传图片。
- 实际上传参考图：`ref_gpt_q_bailong_front_r5.png`，1024x1600 RGB PNG，1,456,175 字节，SHA-256 `204dd35620f0d8719856fc26b05d9d49d9bd80510b78e9c8847a250157d648a6`。
  它从 `C:\Users\baiiii\Desktop\ai娘\ai-chan-sheets\设定图\02_GPT娘_白龙娘\原图切片\横版完整设定图_01_三视图_原图.png` 的 (45,408)-(1069,2008) 裁出，只含正面单角色和 23px 近白边。没有上传三视图整板。
  上传后网页 COS 单图副本的 SHA-256 与本地裁图一致，确认本任务 `469a4991` 用的是这张图。
- 提示词：网页的图生 3D 单图模式没有提示词输入框；任务记录里 `workItem.prompt` 与 `inputInfo.prompt` 都是空串，网页请求实际提交的文本提示词为空。
  用户给的正面提示词 `C:\Users\baiiii\Desktop\ai娘\ai-chan-sheets\设定图\02_GPT娘_白龙娘\提示词\A01_三视图_正面.json`，4,784 字节，SHA-256 `ca1432268ab70f719b58dd79468730d32987d22fadd8382534c665065094cccf`，用于核对角色身份和选定正面图，没有进入本次网页请求。

## 网页选项

| 选项 | 网页实际值 |
|---|---|
| 模型面数 | 2M，即 2,000,000 |
| 纹理生成 | 开 |
| 贴图分辨率 | 4K |
| 贴图格式 | jpeg |
| 去光处理 | 开，removeLighting=true |
| 无缝贴图 | 关，seamLess=false |
| 附加节点 | 无骨骼、无动画、无低模拓扑、无 UV 展开 |

提交前页面显示今日剩余生成次数 5，提交后显示 3。

## 产物

| 文件 | 字节 | SHA-256 | 说明 |
|---|---:|---|---|
| `hunyuan_gpt_q_bailong_r5.glb` | 70,330,788 | `947f22db7877d22cf2cec48846b8b94346cc76075a9cffefb06feb473c3a2bc0` | 最终带纹理源 GLB |
| `hunyuan_gpt_q_bailong_r5_preview.png` | 1,181,488 | `3323bd92b0d42dfe7026677c56f2bcf211375323a7a35775a405e742c6ea4bc9` | 网页官方预览，2048x2048 RGBA PNG |
| `ref_gpt_q_bailong_front_r5.png` | 1,456,175 | `204dd35620f0d8719856fc26b05d9d49d9bd80510b78e9c8847a250157d648a6` | 实际提交的正面参考裁图 |

三个文件位于 `设计/美术/Q版AI娘/3D/`。任务字段、全部结果直链与裁图坐标见 `设计/美术/Q版AI娘/生成记录/hunyuan_r5_gpt_bailong.json`。

网页返回的最终结果直链，下载时间 2026-12-20，COS 地址以后可能过期：

- GLB：https://tts-1258344706.cos.ap-guangzhou.myqcloud.com/3DGameStudio/1757c5a86f3c234c6c2242ff0ca03b18/20261220033558_1ff52c31.glb
- 预览：https://tts-1258344706.cos.ap-guangzhou.myqcloud.com/3DGameStudio/1757c5a86f3c234c6c2242ff0ca03b18/20261220033608_d0dfa485.png

## 文件校验

用 Python 解析产物 GLB：

- glTF 2.0，generator `pygltflib@v1.16.5`；1 scene、1 node、1 mesh、1 primitive、1 material、3 textures、3 images、0 skins、0 animations。
- 1,242,911 顶点，5,988,330 个索引，1,996,110 个三角面；索引最大 1,242,910，小于顶点数，无重复索引三角形。
- 顶点、法线、UV 都是有限值；UV 实际范围 [0, 0.9997]；包围盒 min (-0.3439, 0, -0.2874)、max (0.3466, 1.0387, 0.1739)，底部在 y=0，模型高约 1.039 单位。
- 单材质挂 `baseColorTexture`、`metallicRoughnessTexture`、`normalTexture`。三张贴图都是内嵌 JPEG，4096x4096，字节数分别 3,544,445、1,442,512、1,615,267。baseColor 图均值 RGB (209.1, 201.3, 217.0)，标准差约 15，不是纯色图。
- 预览 2048x2048 RGBA PNG。alpha>128 的像素占 20.0%，轮廓是一个居中的单角色；前景 RGB 均值 (227.6, 223.4, 231.4)，以白和淡紫灰为主。

这些只是文件与结构证据，不代表外观验收通过。

## 复跑校验

```powershell
Get-FileHash '设计\美术\Q版AI娘\3D\hunyuan_gpt_q_bailong_r5.glb' -Algorithm SHA256
Get-FileHash '设计\美术\Q版AI娘\3D\hunyuan_gpt_q_bailong_r5_preview.png' -Algorithm SHA256
python -c "import json,struct; p=r'设计/美术/Q版AI娘/3D/hunyuan_gpt_q_bailong_r5.glb'; b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; g=json.loads(b[20:20+n]); print(len(b), sum(g['accessors'][q['indices']]['count']//3 for m in g['meshes'] for q in m['primitives']), len(g['materials']), len(g['images']))"
```

GLB 命令期望输出 `70330788 1996110 1 3`。

## 待人工确认

执行环境不能直接查看图片，未做正侧背旋转目视。需要用户查看预览图与 GLB 后确认：纯白长发、龙角、龙翼、龙尾、白紫服装是否可辨认；头身比例和贴图风格是否接近当前龙娘；俯视角轮廓、背面与底部是否完整；有没有缺件、破洞或悬空。验收第 2、3 条仍待人工确认。
