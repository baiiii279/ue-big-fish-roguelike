# GPT_Q_Bailong_R5

#128 的 GPT 白龙娘离线导入包。这里只有降面 OBJ、MTL 和两张贴图，尚未导入引擎。引擎资产目标目录是 `/Game/Game/Characters/GPT_Q_Bailong_R5`。

四个文件和源 GLB 的来源、哈希、降面参数、待确认许可见 [许可与导入参数](../../../../../docs/r5-128-gpt-model-license-and-import.md)。`manifest.json` 供离线预检和后续导入脚本使用。`离线降面报告.md` 是 asset-prep-128 原始报告副本。

导入命令是 `python Tools/import_128_gpt_model.py --apply --mcp-url http://127.0.0.1:<专用端口>/mcp`。默认不带参数只做离线校验，不连接任何编辑器。不要对用户正在使用的 r5-119 编辑器运行。
