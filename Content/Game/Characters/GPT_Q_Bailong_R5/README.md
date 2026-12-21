# GPT_Q_Bailong_R5

最终 Boss GPT 的 R5 白龙娘外观。导入后包含 `SM_GPT_Q_Bailong_R5`、`MIC_GPT_Q_Bailong_R5`、`T_GPT_Q_Bailong_R5_BaseColor` 三件资产，由 `BP_Enemy_GPT` 自己的 `Body_0_GEN_VARIABLE` 引用。当前状态：离线导入包已备好，引擎资产尚未导入。

源模型是 #125 在腾讯混元 3D 网页端生成的白龙娘 GLB，离线降面到 149,999 三角面，统一缩放 1.732801，世界高 180 cm。导入参数、哈希和降面报告见 `设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5/` 与 `docs/r5-128-gpt-model-license-and-import.md`。

许可状态仍待用户确认，不能写成 CC0、免费可商用或已确认可用。当前材质只接 baseColor；normal 仅在离线包中，metallicRoughness 未提取，二者都不算已导入。

导入命令是 `python Tools/import_128_gpt_model.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`。导入后只读回读用 `python Tools/gpt_r5_model_check.py --mcp-url <专用端口>/mcp`。不要对用户正在使用的 r5-119 编辑器运行。
