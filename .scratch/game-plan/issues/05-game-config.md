# 05: 把已定数值收进 BP_GameConfig

**What to build:** 已经拍板、并且对局会用到的数值，集中放到 BP_GameConfig，由 BP_MenuGameMode 与 BP_GameMode 各自持有引用，其它蓝图取引用。GI 不持有配置，不算价。改配置后新开一局，开局导弹、刷怪间隔或敌人生命速度要跟新值走。测完恢复正式默认。

不要盲目抄全份设计/GameConfig数值.json。不得把 EnemyCap=30 当成生效的刷怪上限。不得回滚已定的导弹伤害速度 20/1800 与敌人生命速度 100/200。不得把 RunDuration 接成对局结束条件。用蓝图类承载可编辑默认值，避开官方 MCP 创建 DataAsset 或用户结构体，那会卡住弹窗。

**Blocked by:** 01 主菜单正式入口并对局启动；03 开局导弹锁敌与击毁；04 按分钟刷怪且敌人朝玩家走。三项都已完成。

**Status:** ready-for-agent

- [ ] 把开局导弹伤害改成一个不等于 20 的临时值，新开一局打中敌人时扣血等于这个临时值；测完恢复 20
- [ ] 把 WaveInterval 改成一个明显不等于 60 的临时值，第二波出现的间隔跟这个临时值走；测完恢复 60
- [ ] 开局导弹速度 1800、敌人默认生命 100、移动速度 200，以及刷怪 60/8/10/5，都从该配置读取，不写死在执行节
- [ ] 用蓝图类承载可编辑默认值，不用官方 MCP 创建 DataAsset 或用户结构体
- [ ] 配置由 BP_MenuGameMode 与 BP_GameMode 各自持有引用，没有把 EnemyCap=30 写成刷怪上限，也没有把 RunDuration 接成结束条件

## 2026-12-12 体检

- [x] 测试临时值写入后强制还原 + 读回比对：verify_pie.py / sim_full_run.py 的还原包进 try/finally，不符 exit 1；verify_gate 对 BP_GameConfig 增「14 项正式值必须等于 formal_defaults.FORMAL_CFG」，不等就 FAIL
- 事故记录：2026-12-11 晚 sim_full_run 写入 SHORT_CFG 后还原未跑成，短局值留在盘上导致开局秒死（玩家 20 血、接触伤害 100）。已还原正式值并加守卫。证据：Tools/out/config-restore-20261212.txt、restore-guard-20261212.txt
- 2026-12-12 夜：FORMAL_CFG 正式值校验扩到 25 项（升级价 5 项、每级加成 3 项、金价 3 项并入），verify_gate 实弹全过
