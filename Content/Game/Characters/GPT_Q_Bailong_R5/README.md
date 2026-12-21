# GPT_Q_Bailong_R5

最终 Boss GPT 的 R5 白龙娘外观。目录含 `SM_GPT_Q_Bailong_R5`、`MIC_GPT_Q_Bailong_R5`、`T_GPT_Q_Bailong_R5_BaseColor`，由 `BP_Enemy_GPT` 自己的 `Body_0_GEN_VARIABLE` 引用。2026-12-21 已导入并保存，在线回读 `GPT_R5_CHECK PASS problems=0`。

源模型是 #125 在腾讯混元 3D 网页端生成的白龙娘 GLB，离线降面 OBJ 为 149,999 三角面；UE 导入后 LOD0 读回 149,866，少 133 个近零面积三角。实际 3 级 LOD、单槽 `hunyuan_gpt_q_bailong_r5_150k_mat`（`get_material` 指向 `MIC_GPT_Q_Bailong_R5`），Body 缩放 1.732801112874183，世界高约 180 cm，`CastShadow=false`。导入参数、哈希和降面报告见 `设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5/` 与 `docs/r5-128-gpt-model-license-and-import.md`。

许可状态仍待用户确认，不能写成 CC0、免费可商用或已确认可用。baseColor 为 4096×4096；MIC 父级 `M_Q_Char`，`Param` 指 `T_GPT_Q_Bailong_R5_BaseColor`。当前材质只接 baseColor；normal 仅在离线包中，metallicRoughness 未提取，二者都不算已导入。

导入命令是 `python Tools/import_128_gpt_model.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`，2026-12-21 已在主工作区专用编辑器执行。导入后只读回读用 `python Tools/gpt_r5_model_check.py --mcp-url <专用端口>/mcp`；界面/姿态/性能仍待验证。不要对用户正在使用的 r5-119 编辑器运行。
