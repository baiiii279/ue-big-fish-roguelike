# 23: 两处 ADR 与实现的归属裁定（等用户拍板）

**What to build:** 架构扫描卡 7，Speculative。两条「文档说 A、代码是 B」，不裁定就拆会拆错方向：

1. RequestStartRun / RequestRetry / RequestOpenMenu 与 OpenLevel 归谁：ADR-0001/0003 写 GI 持有，实际实现在 AC_UIFlow。改哪边都要动接线。
2. 头目出场通知分种类：ADR-0010 要求 GPT / GLM 分种类通知，实现里没有这个接口。

请用户各选一边（保 ADR 改代码 / 改 ADR 保代码），裁定后写回 ADR 再落票。

**Status:** needs-info

- [ ] Request*/OpenLevel 归属：用户选边
- [ ] 头目分种类通知：用户选边
- [ ] 裁定写回 ADR（新的或 supersede）
