# 后台编辑器与 PIE

编辑器必须以后台隐藏窗口运行，不能弹到用户桌面前面。

## 启动

- 启动前删除 `Saved/Autosaves/PackageRestoreData.json`，避免恢复包对话框阻塞 MCP。
- 用独立端口，例如 8131：`Start-Process UnrealEditor.exe -ArgumentList <project>, -culture=en, -nosplash, -ModelContextProtocolPort=8131 -WindowStyle Hidden`。测试命令设 `$env:UE_MCP_URL='http://127.0.0.1:8131/mcp'`，不要连 8000 主编辑器。
- 启动后用本地 CUA 只读看窗口；若出现 Restore Packages、Message Log 等窗口，用 CUA 关掉，不要 activate、show 或 restore 主窗口。
- 编辑器主窗口一旦可见，停手并回到隐藏启动；CUA 最小化会让 Slate Snapshot 变空。

## PIE

- `Tools/mcp_ue.py` 的 `start_pie` 只允许 `PlayMode_InViewPort`，传其它模式会抛 `ValueError`；不要把默认改回 Floating。
- 隐藏 InViewPort 下 SlateInspector Snapshot 只有编辑器壳。断言读组件和 actor 属性；升级选卡用 SlateInspector `PressKey` 发 `One`/`Two`/`Three`（WBP_LevelUp 的 1/2/3 语义），暂停用 `PressKey` 发 `P`。不要等 Preview 窗口。
- 截图、外观和人工手感不是后台可验项，记入未验；不要为了截图恢复窗口。
- 结束先 `stop_pie`，确认 PropsLease 已还原，再关闭编辑器并清理 `Saved/Autosaves/PackageRestoreData.json`。

## 相关

`Tools/mcp_ue.py`、`Tools/round2_check.py`。禁止用仓库脚本自写 Win32 窗口或键鼠注入，规则见 `Tools/check_no_custom_ui_input.py`。
