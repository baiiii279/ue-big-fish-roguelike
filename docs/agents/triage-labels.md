# Triage 标签

协作技能用五个标准角色说话。GitHub Issues 用同名标签（另有一个 `done` 标在已关闭的票上），本地票文件顶部保留一行 `Status:` 作为离线对照。

| 技能里的角色 | 标签 / 本地写法 | 含义 |
| --- | --- | --- |
| `needs-triage` | `Status: needs-triage` | 待评估，还没决定做不做 |
| `needs-info` | `Status: needs-info` | 缺信息，等人补 |
| `ready-for-agent` | `Status: ready-for-agent` | 规格完整，可交给助手独立做 |
| `ready-for-human` | `Status: ready-for-human` | 需要人做，助手做不了 |
| `wontfix` | `Status: wontfix` | 不做 |

沿用默认词，不改名。票文件没有 `Status:` 行时按 `needs-triage` 理解。技能说「打上 X 标签」时：GitHub 上加同名标签，本地票文件顶部改对应那行，已有一行就改那一行，不要追加第二行。
