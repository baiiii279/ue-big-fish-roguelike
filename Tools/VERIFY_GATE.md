# 验证门禁（给后续 AI / 人）

改玩法或配置后，**必须先过这道门**，不要等用户口头提醒，也不要自己测自己就算过。

## 一条命令

在仓库根目录（`D:/Projects/BigFishRoguelike`）：

```
python Tools/verify_gate.py
```

## 适用条件（自动开停 PIE 的用户批准例外）

AGENTS.md 默认写「不要自动开停 PIE」。**本门禁是用户批准的例外**，仅当同时满足：

1. 虚幻编辑器已打开本工程 `BigFishRoguelike.uproject`
2. 官方 MCP 已监听 `http://127.0.0.1:8000/mcp`  
   控制台执行：`ModelContextProtocol.StartServer 8000`
3. `IsPIERunning=False`（用户没在试玩）  
   若为 True：脚本立即非 0 退出，**绝不** StopPIE 别人的局
4. 测完：只停本脚本开的 PIE，并恢复正式默认数值

`Tools/playcheck.py` / `core_loop_tests.py` 仍保持「不自动开停 PIE」。

## 强制会话日志

只认：

`C:/Users/baiiii/AppData/Local/UnrealEngine/5.8/Saved/Logs/BigFishRoguelike.log`

不要用工程目录 `Saved/Logs` 里停住的那份做 Error 判定。  
日志窗口内出现 `Log*: Error:` / `Accessed None` / 蓝图运行时 Error / PIE Error → **FAIL**。  
若强制路径已 `Log file closed` 且本局不增长 → **FAIL（INFRA）**，不要偷偷改扫别的文件冒充绿。

## 正式默认（测完必须仍在）

- 导弹伤害/速度：20 / 1800
- 敌人 Health / MoveSpeed：100 / 200
- 刷怪五档（间隔秒/每批/上限）：1.5/1/30、1.0/2/80、0.8/3/150、0.6/4/150、0.5/4/200；档位边界 60/180/300/480 秒
- 权重 Normal:Fast:Heavy = 6:3:1，480 秒起 4:3:3；清场后继续刷，不等下一波；上限判据 `alive + batch < cap`
- Contact：5 / 0.5 / 160
- PlayerMaxHealth=100，BaseXPToLevel=5，EnemyXP=1
- **不要**加 EnemyCap；**不要**用 RunDuration 当结局

短局可临时改高伤害/低怪血/快接触死，但结束必须恢复并核验。

## 两条硬检查（2026-12-13 加）

- `config_member_check()`：`BP_GameConfig` 的 CDO 成员集合必须**恰好等于** `formal_defaults.FORMAL_CFG`，多一个少一个都 FAIL。理由：只比值看不见「多出来的成员」，2026-12-13 的悬空引脚就是多了一个成员被文件级还原抹掉、连线还指着它。输出 `MEMBERS GameConfig=N FORMAL_CFG=M 多=0 少=0`。
- `changed_blueprint_check()`：`git status` 里改动的蓝图逐个跑 `compile_blueprint`，任一不过 exit 1。输出 `CHANGED uasset N 个：…`。理由：资产字节漂移为 0 不代表能编译，悬空引脚只在编译时报。

两条都要能造红：插一个多余成员或让改动画布编译失败，门禁必须 exit 1，改回去再跑必须绿。

## 开局武器判据（T3 #41 加）

`weapon_choice_check()`：静态核「主菜单自选武器 + 两把武器分离」。

- 主菜单控件树有 `BtnWeaponMissile`、`BtnWeaponBlade`、`TxtWeapon`
- `RequestChooseWeapon` 恰好 2 个，`WeaponId` 分别 0/1，各由对应按钮的 `OnClicked` 直连，后面接 `RequestRefreshMenu`
- `RequestStartRun` 恰好 1 个，exec 上游只有 `AddEvent|OnClicked(BtnStart)`（点别处不进局）
- `AC_UIFlow:RequestChooseWeapon` 含 `SetStartWeaponId`
- `FireOpeningShot` 的 spawn 上游有 Condition 取自 `UsesOpeningProjectile` 的 Branch（镰刀局不发导弹）
- `BP_GameMode:BeginLevelUp` 含 `GetWeaponDamageUpgradeStep`/`GetWeaponDamageUpgradeLevel`，且不直读 `UpgradeRunDamageBonus`
- `ApplyMenuView` 用 `GetWeaponChoice` 回显 `TxtWeapon`

运行期在 `verify_pie.py` 里按 `StartWeaponId` 分叉：镰刀局核刃数量/参数/转速/8 点掉血，导弹局只核刃数量为 0，不回退去测不存在的刃。

判据非空转的验法：把 `WEAPON_MENU_CHOICES` 里两按钮的期望值对调，`weapon_choice_check` 必须报两条 `WeaponId` 不符。

## 三选一质变卡判据（T7 #45 加）

`quality_card_check()`：静态核「质变卡进池 + 效果走统一入口」。

- `BP_GameMode:BeginLevelUp` 含 `FillUpgradeOptions`，同时保住 `GetWeaponDamageUpgradeStep`/`GetWeaponDamageUpgradeLevel`，且不直读 `UpgradeRunDamageBonus`（不许为了加卡破坏 T3 的按武器分叉）
- `BP_GameMode:PickOption` 恰好 3 个 `ApplyUpgradeOption`，且不再直接调 `AddWeaponDamageUpgrade`
- `BP_PlayerCharacter:FireOpeningShot` 含 `GetOpeningShotOffsets` 与 `GetOpeningShotDirection`；spawn 的 exec 上游有 `ForEachLoop`，其 `Array` 取自 `GetOpeningShotOffsets`；`MakeRotFromX` 的 `X` 取自 `GetOpeningShotDirection`

卡池权重与每级效果由 `config_member_check()` 与正式默认核对（`UpgradeWeight*`、`UpgradeMultiShotAdd`、`UpgradeSpreadAdd`、`UpgradeMultiShotFanStep`、`UpgradeBladeAdd`），蓝图里不写死。

判据非空转的验法：把 `PickOption` 里任一 `ApplyUpgradeOption` 改回 `AddWeaponDamageUpgrade`，必须报「ApplyUpgradeOption 2 个」与「绕过统一入口」两条。

运行期证据只能靠 CDO 前置覆盖：`set_properties` 对 PIE 存活实例一律失败，改 `BP_GameMode` CDO 的 `RunMultiShotCount`/`RunSpreadLevel` 再开 PIE，同一 8 秒窗口内投射物唯一数从 16 涨到 85、同时存活峰值从 2 涨到 18（Count=1+2+1=4）。卡面标题与实际效果仍要人工试玩确认，PIE 无法无头触发升级面板。

## 短整局要覆盖什么

`sim_full_run.py` 应能跑到 win / death / timeout，并检查：

- 是否进入结算态
- 结果界面文案不是占位「文本块」
- 能回到主菜单
- 能再开一局
- 结算截图只存 TEMP/证据目录，**不要**把 CaptureViewport base64 贴进聊天

## 证据文件命名

门禁、`verify_pie.py`、`sim_full_run.py` 每次运行写带时间戳的新报告，
例如 `Tools/out/verify_pie_report_20261213-012500.txt`、
`Tools/out/sim_full_run_gate_20261213-012500_report.txt`，
不再覆盖历史报告。`Tools/out/verify_pie_report.txt` 与
`Tools/out/sim_full_run_gate_report.txt` 是 2026-12-12 之前的入库证据，
已冻结：门禁只核对它们的哈希，不改写。

## 脚本绿 ≠ 用户验收

静态检查或门禁脚本通过，**不能**说成用户验收通过。手感、镜头、美术仍归用户看。

## 相关入口

| 入口 | 用途 |
|---|---|
| `python Tools/verify_gate.py` | **改完必过**的总门禁（可开停 PIE） |
| `python Tools/playcheck.py` | 静态清理/结构（不开停 PIE） |
| `python Tools/core_loop_tests.py` | 配置/图/已有 PIE 抽样（不开停 PIE） |
| `python Tools/verify_pie.py --short` | 单独 PIE 烟测 |
| `python Tools/sim_full_run.py --tag gate` | 单独短整局 |

证据默认写到 `%TEMP%/dsh-ue-pie/verify-gate/`，汇总可看 `%TEMP%/dsh-ue-pie/verify-gate-run-20261208.txt`。
