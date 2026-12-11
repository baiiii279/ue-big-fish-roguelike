# 验证门禁交接（2026-12-08 Asia/Shanghai）

给小白 / 蓝图工程师。测试工程师执行助手落地结果。

## 1. 新脚本路径（相对新工程根 `D:/Projects/BigFishRoguelike`）

| 路径 | 作用 |
|---|---|
| `Tools/verify_gate.py` | **总入口**：静态 + PIE 烟测 + 短整局 |
| `Tools/verify_pie.py` | 空闲时开停 PIE、强制会话日志、可选短局临时数值并恢复 |
| `Tools/sim_full_run.py` | 短整局：death/result/timeout、结算文案断言、回菜单、再开、恢复默认、截图存证 |
| `Tools/mcp_ue.py` | 官方 MCP 共用客户端 |
| `Tools/formal_defaults.py` | 正式默认 / 短局覆盖 / 资产路径 |
| `Tools/session_log.py` | 强制 AppData 会话日志扫描 |
| `Tools/VERIFY_GATE.md` | 给后续 AI 的本地门禁说明（skill 式） |
| `Tools/README.md` | 已改写：门禁总入口 + 适用条件 +「脚本绿≠验收」 |
| `Tools/check_cleanup.py` | 小修：uproject 名 `ue课设新.uproject`；期望资产改为 WaveSpawner/DummyEnemy/OpeningProjectile/XPGem |
| `AGENTS.md` | 五层第 3 条补上「改完必须过 verify_gate」与空闲开停 PIE 例外 |

未改旧工程 `D:/项目管理/ue课设` 任何文件。

## 2. 怎么跑

一条命令（仓库根目录）：

```
python Tools/verify_gate.py
```

适用条件（用户批准的 AGENTS「不要自动开停 PIE」例外）：

1. 编辑器已打开本工程
2. 控制台已执行：`ModelContextProtocol.StartServer 8000`（`http://127.0.0.1:8000/mcp` 可连）
3. `IsPIERunning=False`；否则立即非 0 退出，**不抢局**
4. 强制日志只认：`C:/Users/baiiii/AppData/Local/UnrealEngine/5.8/Saved/Logs/ue课设新.log`
5. 测完恢复正式默认；只 Stop 本脚本开的 PIE

正式默认：导弹 20/1800；敌人 Health100/MoveSpeed200；波次 60/8/10/5；Contact 5/0.5/160；PlayerMaxHealth100；BaseXPToLevel5；EnemyXP1。不加 EnemyCap；不用 RunDuration 结局。

**脚本通过 ≠ 用户验收通过。** 手感/镜头/美术仍归用户。

## 3. 一次实跑（2026-12-08 08:30:44–08:30:49 Asia/Shanghai）

- **退出码：1（FAIL）**
- **证据：**
  - 本机：`C:/Users/baiiii/AppData/Local/Temp/dsh-ue-pie/verify-gate-run-20261208.txt`
  - 工程：`Tools/out/verify-gate-run-20261208.txt`
  - box：`/workspace/verify-gate-run-20261208.txt`

汇总：

| 步骤 | 结果 |
|---|---|
| playcheck（静态） | **PASS** |
| verify_pie（--short） | **INFRA exit=2** MCP 连不上 |
| sim_full_run（短整局） | **INFRA exit=2** MCP 连不上 |

日志结论要点（原文意图）：

- 编辑器进程在跑，但 **8000 端口无监听**；需在编辑器控制台执行 `ModelContextProtocol.StartServer 8000`
- 强制会话日志路径存在，但末尾为 **`Log file closed, 12/07/26 17:56:57`**，本局未增长。当前会话实际在写工程 `Saved/Logs/ue课设新.log`。门禁按用户要求**不改扫**工程目录那份；因此即便 MCP 恢复，若强制路径仍关闭且不增长，日志项仍会判 FAIL（INFRA），避免假绿。

### 结算 / 文案 / 正式默认（本次额外必报）

| 项 | 结果 |
|---|---|
| 是否进了结算 | **未跑到**（MCP INFRA，未 StartPIE） |
| 文案断言（非占位「文本块」） | **未跑到** |
| 回主菜单 / 再开一局 | **未跑到** |
| 正式默认是否已恢复 | **不适用**：短局临时数值未写入；未改坏 CDO。静态侧 key_checks 仍见 BaseXPToLevel=5、PlayerMaxHealth=100 等 |

失败点（可打回蓝图侧之前，先解 INFRA）：

1. **阻塞：MCP 未 StartServer** — 人在已打开编辑器控制台执行 `ModelContextProtocol.StartServer 8000` 后重跑 `python Tools/verify_gate.py`
2. **阻塞：强制 AppData 会话日志已关闭** — 需确认为何当前会话不写该路径；在未修复前，门禁不会改用工程 Saved/Logs 冒充
3. 结算文案/回菜单/再开：等 MCP+日志路径可用后由门禁实跑；若仍失败再打回蓝图工程师（本助手不改玩法蓝图）

## 4. README / 本地 skill 改动摘要

- `Tools/README.md`：总入口改为 `verify_gate.py`；写清自动开停 PIE 适用条件、强制日志、正式默认、脚本绿≠验收
- `Tools/VERIFY_GATE.md`：给后续 AI 的「改完必须过」说明
- `AGENTS.md`：五层第 3 条挂上门禁例外

## 5. 明确声明

- **未改旧工程**
- **未把脚本绿等同用户验收**（README / VERIFY_GATE / 运行输出均写明）
- **正式默认**：本次 PIE 步骤未启动，未施加短局覆盖；未发现门禁把正式默认改坏。完整「恢复核验」需 MCP 通后再跑 `--short` / `sim_full_run`
- **未改玩法蓝图 / 未定项 / 未导入美术**
- **未把 CaptureViewport base64 贴进报告**

## 下一步（等人操作，非本助手抢焦点）

1. 编辑器控制台：`ModelContextProtocol.StartServer 8000`
2. 确认强制日志路径成为「当前会话」或更新约定路径
3. 确认用户没在试玩后重跑：`python Tools/verify_gate.py`
4. 把新的 `%TEMP%/dsh-ue-pie/verify-gate/` 报告里的 `reached_result` / 文案断言 / 正式默认恢复结果回传
