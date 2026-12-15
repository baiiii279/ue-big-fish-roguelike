# Dev 错题本

记录 Dev 在 Wave 2 / Wave 3 被打回的错误模式。每条一个防法，能写成机器检查的写成机器检查，写不成的进收工清单。开工前读一遍，收工前对照自检。来源报告在 Tools/out/（wave2-verify、wave2-reverify、wave3a-reverify）。

| 错误模式 | 实例 | 防法 | 状态 |
|---|---|---|---|
| 自查跑在改动前的字节上 | 收工 git checkout 还原 BP_GameConfig，抹掉新增成员留悬空引脚，此前报的门禁 PASS 测的是旧字节，交付态编译不过 | 任何 checkout / 还原动作之后必须重跑 playcheck + verify_gate，门禁绿以最终盘上态为准 | 已代码化：verify_gate 对改动蓝图跑 compile_blueprint |
| 字节差凭假设归因 | 49150B vs 48199B 差 951 字节被当成纯借值漂移直接 checkout，实际含新增成员 | checkout 前先看 diff 内容确认每一处改动是什么，不许猜 | 清单 |
| 宣称工具做不到但没枚举能力 | 报「MCP 点不了 PIE 内按钮」，实际 SlateInspectorToolset 有 Click / PressKey / FillForm | 说做不到之前先列出相关 toolset 的 verb 清单并落盘 | 清单 |
| 报告数字与落盘日志不符 | 5 处读数对不上；历史报告 BeginLevelUp 43 被回填成 40，版本口径混淆 | 每个数字带落盘出处（文件:行号）；已入库历史报告不改，新读数写新报告 | 清单 |
| sha 相同推断没写文件 | 「全程未写存档」被推翻：sha 相同只是短局结果确定、字节撞车 | 证明没写只能靠备份-还原-读回比对（PropsLease 模式） | 部分：#28 门禁存档守卫待修 |
| 短局判定标准错 | SHORT_CFG 下 0.4s 被打死，读回似旧值，缺陷5「首次点击失败」误判四轮，实际是通过 | 短局判定前先查死亡原因和 LoadMap 日志是否真的发生 | 清单 |
| 自己改出的孤儿不清 | 图改动留下 7+2 孤儿节点，SeparationDeadzone 成无消费者变量 | 收工前清掉本轮产生的孤儿节点和未使用变量 | 清单，可考虑进 playcheck |
| 同类入口行为不一致 | 三个 Request* 重入策略各不相同 | 改一个入口时检查所有同类入口，策略统一 | 清单 |
| 收工纪律散 | git 漂移 8 个 M 报成 5 个；门禁收口 56 秒后 BP_WaveSpawner 又被写盘 | 收工固定顺序：退编辑器 → 文件级还原 → sha 读回 → 跑门禁 → git status 全清单落盘 | 清单 |
| 报告时间戳异常 | 三处标题时间晚于文件 LastWriteTime | 报告落盘时生成时间戳，不手写 | 清单 |
| 蓝图图改引脚值以为保存了 | set_pin_value 后 DIRTY True、save_assets 返回 True、字节却不变；W4 改 BP_GameMode 六处文案踩到 | 蓝图图改动后必须字节对比；字节不变就换成 set_node_position 挪 +32 再挪回 + 两次 save | 清单 |
| 按键注入通道没探清就说能做 | Escape 注入 PIE 试了六条路全断，Slate PressKey 落到编辑器层不在 PIE 视口 | 需要键盘的运行时验证先问用户人工点一次，别拿静态布局核对当运行时通过 | 清单 |
| 工具返回结构凭印象写 | get_graph 只给 refPath 不含节点，取坐标要用 get_node_infos | 新用工具先落一次原始返回，再写解析 | 清单 |
| 建节点前没查类名存在性 | create_node 只认 K2Node_ 前缀，Knot、Comment 三类全报 does not exist | 建节点前先 find_node_types 确认类名 | 清单 |

## Matt 思路

每踩一个坑，当场把坑固化成一条自动检查（相当于 JS 项目的 husky / githooks，本工程用门禁脚本承担），让机器拦而不是靠人记得。拦不住的才留在上面的清单里靠收工自检。本错题本只收模式不收个案，个案证据在 Tools/out/ 报告里；一条防法一旦代码化，就从清单挪到已代码化，保持本文件是最新有效记录。
