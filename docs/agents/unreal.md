# Unreal 运行时与 Blueprint 排查

只在查运行时行为、UMG 或 Blueprint 图时读这份文档。

## 编辑器与构建

- 构建、切分支或加载配置资产前先关掉 `UnrealEditor.exe`。编辑器和 `UnrealEditor-Cmd.exe` 会锁 DLL 与 `.uasset`，Live Coding 还会阻止机器上的所有 UBT 构建。
- 所有 Unreal 自动化共用 `Tools/ue_guard.py` 的机器锁。`UESession.start` 与 `r8_pie_verify.py` 会自动拿锁并等待所有 `UnrealEditor.exe` 退出；构建用 `python Tools/build_editor.py`，它使用同一把锁。不要并行运行多个 worktree 的 Unreal 构建或 PIE。
- 多个并行票不要各自保存同一个 `.uasset` 或 `.umap`：Git 无法合并这些二进制资源。改同一个资产的票按合并顺序串行；只改 C++、测试或文档的票仍可并行。
- 自动化启动编辑器时用 `-RenderOffscreen -unattended -nosplash`，不要加 `-log`；`-log` 会创建可见控制台窗口。日志仍写入 `Saved/Logs/BigFishRoguelike.log`。
- 默认构建：`python Tools/build_editor.py`，默认目标 `BigFishRoguelikeEditor`、`Win64`、`Development`；需要时可传 `--target`、`--config`。编辑器构建会在调用 UBT 前删除当前模块 DLL，强制从现有源码重新链接，避免工作树带的旧二进制被当成功跳过。
- 可重复的离屏 PIE 基线是 [r8_pie_verify.py](../../Tools/r8_pie_verify.py)。它启动独占的未在播放的编辑器，加载 `L_Arena`，用内存中的高生命、高经验与时间倍率采样，不改磁盘资源。
- `python Tools/arena_material_verify.py` 检查 L_Arena 的 HISM 环境材质、Bailong/受击闪白 Nanite usage、旧环境网格引用，并核对一次 PIE 启动日志没有材质 usage 警告。
- 冷启动性能门禁是 `python Tools/perf_baseline.py`。它新启带音频的 1280×720 离屏编辑器，加载 `L_Arena`，以正常时间倍率、60 FPS 上限采样约 40 秒并输出 JSON；稳态要求 p95≤18ms、p99≤22ms、无 >50ms 帧，冷启动要求无 >100ms 帧且 >33ms 帧不超过 2 帧；材质 usage 警告、run 激活后同步加载、失焦降频样本、关键路径 PSO 创建卡顿或 PSO 信号缺失均不通过。PSO 计数来自 `PipelineStateCache::GetPSORuntimeCreationStats()`，并在报告与 `PERF_PSO_DONE` 日志中记录。采集期间不得轮询编辑器。门禁启动前会检查其他 UnrealEditor 和系统 CPU，采集期间持续监视是否出现新的 UnrealEditor 进程；环境忙时报告 `invalid`（退出码 2），不判为代码回归，CI 只对该退出码最多重试 3 次。
- 高密度回归是 `python Tools/perf_density.py`。它只改内存值，保留刷怪间隔与自动 Tick，由真实 `BP_WaveSpawner` 自动刷到 150 只小怪，汇聚 10 秒后采样 15 秒并保留三次样本；门禁分别比较中位数和逐指标最差样本与 `docs/qa/perf-density-baseline-176.json` 的 main 基线，覆盖平均 FPS、>20ms 帧比例、p95 和 p99。采集完成只从日志等待 `PERF_CAPTURE_DONE` 后取一次报告。
- `r8-pie` CI 在带 `windows`、`unreal` 标签的自托管 runner 上先构建编辑器模块，再在热机前依次运行 `perf_baseline.py`、`perf_density.py`，随后运行 `r8_pie_verify.py`、`combat_ux_verify.py`、`bgm_verify.py` 和 `arena_material_verify.py`。性能样本必须先测。
- 对已打开的编辑器发临时 Python：把代码存文件，再运行 `python Tools/ue_remote.py script.py`。它按 `project_root` 精确匹配，避免多编辑器节点选错。需要由脚本启动编辑器的验证脚本可复用 `Tools/ue_session.py`。
- 测试临时改的配置只留在内存里。测试结束后若改了 C++ 或蓝图，重新构建。截图或采样时提高 `GlobalTimeDilation` 后，看到的是游戏时间；测试条件写清楚。

## Blueprint 图

C++ 搜索找不到 Blueprint 里的 Tick 和分支。先读图再改行为。

- 图的变量和事件：`BlueprintEditorLibrary.list_member_variable_names(bp, False)`、`list_events(bp)`、`find_event_graph(bp)`。
- `EdGraph.Nodes` 在 Python 里是 protected。用 `ObjectIterator(unreal.K2Node)`，按 `node.get_outer().get_path_name()` 过滤到目标 Blueprint 的图。
- 节点的标题与引脚：`BlueprintEditorLibrary.get_node_title(node)`、`list_all_pins(node)`；引脚的 `get_pin_name()` 返回 `Name`，先 `str()`。

  ```python
  for pin in unreal.BlueprintEditorLibrary.list_all_pins(node):
      targets = [
          str(q.get_owning_node().get_name()) + "." + str(q.get_pin_name())
          for q in pin.list_connected_pins()
      ]
  ```

- 引脚默认值用 `pin.get_pin_value()`。布尔分支的 Condition 会连到一个 `AND Boolean` 节点；要继续追它的输入，不要只看 IfThenElse。
- 改接线：`BlueprintGraphPinLibrary.break_single_pin_link(目标引脚, 旧来源引脚)`，然后 `try_create_connection(新来源引脚, 目标引脚)`。完成后必须 `BlueprintEditorLibrary.compile_blueprint(bp)` 和 `EditorAssetLibrary.save_loaded_asset(bp, False)`。改前确认工作树干净，改后跑 PIE 行为验证。
- 一个布尔变量可能同时控制两件事。`BP_WaveSpawner` 曾让 `bGptSpawned` 既挡最终 Boss 重复生成，也挡住所有后续 `SpawnBatch`，造成最终 Boss 出场后停刷小怪。删门控前分别列出每个使用点。

## UMG 与截图

- 顶层控件：`WidgetLibrary.get_all_widgets_of_class(world, unreal.UserWidget, True)`。嵌套控件用 `ObjectIterator(unreal.TextBlock / unreal.ProgressBar / unreal.CanvasPanel)` 加 `get_world()` 过滤。
- 测试 `OnClicked` 可以直接广播按钮的 `on_clicked` 委托。原生 `UUserWidget` 不向 Python 暴露 `widget_tree`。
- 视口截图用 `unreal.BigFishJellyMenuWidget.capture_menu_screenshot(world, path)`。它会花时间，抓短时的预警前先把 `GlobalTimeDilation` 降到 0.1–0.25。
- 加 `-nosound` 启动的编辑器没有 BGM 的 `AudioComponent`。测音乐、声道或音量时不能带这个参数。
- 音频是否真的在发声用 `BigFishRunLibrary.is_sound_audibly_playing(world, "SoundName")`；`AudioComponent.is_playing` 在声源被 32 声道上限淘汰后仍可能为真。`Tools/bgm_verify.py` 会先打满声道，再检查 BGM 仍可听。
