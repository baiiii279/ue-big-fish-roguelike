# 70: R2-B1 HUD 重排：两组全左上、隔开不重叠 + 矩形门禁

**What to build:** HUD 全部放左上角：生命/生命数值/攻击/移速 一组，时间/等级/击杀/金币/经验 一组，两组隔开不重叠。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 两组都在左上角
- [ ] 两组间距 ≥16px；所有 HUD 控件两两不重叠且都在视口内
- [ ] 静态门禁核两组高度/间距，运行期门禁从 Slate 快照取矩形断言不重叠与在视口内
- [ ] 证据输出 Slate 活文本 + 控件矩形摘要，并有造红记录
- [ ] playcheck 与 verify_gate 通过
