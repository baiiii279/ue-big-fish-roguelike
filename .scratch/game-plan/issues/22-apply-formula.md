# 22: 控件 Apply 接口收敛（公式不进控件）

**What to build:** 架构扫描卡 6。AGENTS.md 规定「控件只调用 Apply*View，不写公式」，但 WBP_HUD 与 WBP_BossHP 的 Apply 内部现算浮点比例。拆法：派生值在调用方或视图数据里算好，Apply 只做「摆上去」。

**Status:** ready-for-agent

- [ ] 扫 WBP_* 的 Apply*View 内部，0 处浮点运算 = 过
- [ ] 血条比例仍正确（PIE 读数对照）
