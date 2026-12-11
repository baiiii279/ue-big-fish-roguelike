# Issue tracker：GitHub Issues 为准，本地 Markdown 副本

议题的权威位置是 GitHub Issues `baiiii279/ue-big-fish-roguelike` #1–#20，票号与本地 01–20 一一对应。`.scratch/game-plan/issues/` 保留离线副本，两边同步。

## 约定

- 一票一文件：`.scratch/game-plan/issues/<NN>-<slug>.md`
- 依赖写在票顶部 `Blocked by: NN, NN`；GitHub 正文里用 #N 引用（带前导零 GitHub 不认）
- 状态用标签（见 `docs/agents/triage-labels.md`），已完成的票关闭
- 改票先改 GitHub，再同步本地副本；票面只留当前有效状态，过期的计划和论证直接删

## 技能说「发布到议题」时

GitHub 开下一个编号的 issue，同步建 `.scratch/game-plan/issues/<NN>-<slug>.md`。

## 注意

`.scratch/` 在版本库里，不是临时目录。改名、重编号会影响其他票的 `Blocked by` 引用，动之前搜一遍全仓。
