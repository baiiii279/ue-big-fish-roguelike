# 大肥鱼逆袭之路（新工程）

这是从零搭的课设工程，旧工程在同目录的 `ue课设` 里，互不影响。本工程没有复制旧的蓝图资产，也不含 TestFunc 残留。

用虚幻 5.8 打开 `BigFishRoguelike.uproject`。蓝图资产要在编辑器里按 `设计/架构骨架.md` 和 `设计/架构修订.md` 创建。若有冲突，以 `docs/adr/` 为准。

数值以规格和架构修订中的覆盖项为准，写入 `BP_GameConfig`。不要盲目把 `设计/GameConfig数值.json` 全份抄进配置。已被覆盖的不要用旧值：导弹 20/1800、敌人生命速度 100/200、8 波刷怪公式、RunDuration 不得当结束条件、EnemyCap=30 不得作为刷怪限制。

验证从仓库根目录运行：`python Tools/playcheck.py`。不要自动开停 PIE。不要把仅编译通过说成测试通过。

改版 6 的全量回归、失败分类与未验项见 [`docs/r6-141-closeout/README.md`](docs/r6-141-closeout/README.md)。隐藏窗口门禁的 Slate 与实时性能项仍未通过，不能当作验收。
