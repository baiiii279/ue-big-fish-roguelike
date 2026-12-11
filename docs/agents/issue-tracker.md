# Issue tracker: 本地 Markdown

本仓库没有远端，「议题」就是 `.scratch/` 下的 markdown 文件。不走 GitHub Issues、不走 `gh`。

## 现状

已有一个特性目录 `.scratch/game-plan/`：

```
.scratch/game-plan/
  spec.md                    规格正文
  issues/01-....md           一票一文件，从 01 起
  issues/20-....md
  verify-05-checklist.md     05 的验收清单
```

## 约定

- 一个特性一个目录：`.scratch/<feature-slug>/`
- 规格是 `.scratch/<feature-slug>/spec.md`
- 实现票一票一文件：`.scratch/<feature-slug>/issues/<NN>-<slug>.md`，从 `01` 编号，不许合并成一个 tickets 文件
- 依赖写在票顶部的 `Blocked by: NN, NN`；被列的票全部完成后才算解锁
- 关闭状态直接勾票里的 `- [ ]`，不另开状态文件

## 技能说「发布到议题」时

在 `.scratch/<feature-slug>/issues/` 下新建下一个编号的文件，创建目录如缺。

## 技能说「取相关票」时

直接读给定路径或编号对应的文件。

## 注意

`.scratch/` 在版本库里（22 个文件），不是临时目录。改名、重编号会影响其他票的 `Blocked by` 引用，动之前搜一遍全仓。
