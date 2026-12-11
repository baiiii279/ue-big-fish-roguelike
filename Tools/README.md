# Tools

可反复使用的脚本工具。一次性脚本用完就删。

## 换机器第一件事

```
powershell -NoProfile -ExecutionPolicy Bypass -File Tools/setup_hooks.ps1
```

`core.hooksPath` 是本机 git 配置，不进版本库。不跑这一行，`.githooks/` 里的钩子在盘上却在睡：文件都在、看着像拦着，实际提交和推送都绕过去。脚本会写入 `core.hooksPath=.githooks`、确认两个钩子文件存在、打印结果；不在 git 仓库里直接 exit 1。重复跑没有副作用。

## 路径扫描口径

工程目录改过一次名（`D:/项目管理/ue课设-新` → `D:/项目管理/大三上期末课设/ue课设-新`）。扫残留旧路径时先看这个路径指向谁：

- 指向本仓库迁移前的自己，是残留，要改。
- 指向另一个老工程（例如「不从旧工程 `D:/项目管理/ue课设` 复制 uasset」这句里的路径），是在说别的事，不许改。
- `Tools/out/` 下的历史运行日志不改。`cwd=` 记录的是当时真实的目录，改了就成伪造证据。

判断方法就一条：这句话是在描述本仓库的位置，还是在描述另一个目录。

## 验证门禁总入口（改完必须过）

从仓库根目录：

```
python Tools/verify_gate.py
```

这是用户批准的「可自动开停 PIE」例外，详见 `Tools/VERIFY_GATE.md`。

适用条件：

- 编辑器已打开，MCP 已 `ModelContextProtocol.StartServer 8000`
- 用户没在试玩（`IsPIERunning=False`）；否则立即退出，不抢局
- 强制读会话日志：`C:/Users/baiiii/AppData/Local/UnrealEngine/5.8/Saved/Logs/ue课设新.log`
- 测完恢复正式默认（导弹 20/1800，敌人 100/200，波次 60/8/10/5，Contact 5/0.5/160，PlayerMaxHealth 100，BaseXPToLevel 5，EnemyXP 1）
- 不要加 EnemyCap；不要用 RunDuration 结局

**脚本通过 ≠ 用户验收通过。** 手感 / 镜头 / 美术仍归用户看。

三个入口的 MCP 探测统一走 `mcp_ue.py` 的 `probe_mcp`，探不通 exit 2，不写报告。`verify_gate.py`、`verify_pie.py`、`sim_full_run.py` 都在打开报告文件之前调它，日志里会打 `PROBE OK` 或 `PROBE CLOSED`。`Tools/out/` 下两份报告只在本次运行全部通过时才更新，失败、忙、连不上都只留在临时证据目录。

这条防呆有可复跑的测试：

```
python Tools/test_gate_guard.py
```

它在 MCP 未监听时依次跑三个入口，断言每个都 exit 2、两份证据文件的 sha256 与 mtime 一个字节没动，并拿跑前放到仓库外的备份做独立哈希核对。探到 8000 在听时打 SKIP 并退出 0，不为了测试打断编辑器。

门禁内部会跑：

1. `playcheck.py`（静态，不开停 PIE）
2. `verify_pie.py --short`（空闲时开停 PIE + 强制日志）
3. `sim_full_run.py`（短整局：结算文案、回菜单、再开、恢复默认）

## 静态总入口（不自动开停 PIE）

```
python Tools/playcheck.py
```

`playcheck.py` 会调用 `Tools/check_cleanup.py`。没有 PIE 时不做运行时抽样，不算失败。

## 核心循环测试（票 05/06/08/09 落地后）

不自动开停 PIE，不抢用户编辑器：

```
python Tools/core_loop_tests.py
python Tools/core_loop_tests.py --layer config
python Tools/core_loop_tests.py --layer graph
python Tools/core_loop_tests.py --layer runtime
```

- `config`：直播 `BP_GameConfig` / WaveSpawner CDO 正式默认
- `graph`：PickOption 扣 XP、GateMode、宝石 Tick 距离 B=200、DummyEnemy 接触伤
- `runtime`：仅当编辑器里已有 PIE 时抽样；没有 PIE 则 SKIP（不算失败）

需要 MCP `http://127.0.0.1:8000/mcp`，编辑器保持打开。

## 资产字节基线（还原默认值的证据）

```
python Tools/check_asset_hash.py record --force    # 只有要挪动还原基线时才用
python Tools/check_asset_hash.py backup           # 实验前把整份资产钉进 Tools/out/backup
python Tools/check_asset_hash.py restore          # 实验后拷回并立刻比对
python Tools/check_asset_hash.py verify           # 只读比对
```

还原判据分两段，各自在能生效的时候生效。

**第一段，实验期间（编辑器开着，每轮都验）**：`get_properties` 读回 `OpeningProjectileDamage=20`、`WaveInterval=60`，与 `formal_defaults.py` 一致；资产在编辑器里不 dirty。

**第二段，收工后（关掉编辑器，整轮做一次）**：`restore` 或 `git checkout --` 把字节弄回去，`verify` exit 0、磁盘回到 `0D85EEAF…`、`git status` 干净。

为什么拆两段：UnrealEditor 独占 asset 文件，编辑器开着时 `restore` 报 `WinError 32`、`git checkout` 报 `unlink Invalid argument`，文件级还原物理上做不到。拿它当每轮的判据，每轮都会红，红了就没人看了。

只做完第一段只能说「运行时值已恢复，字节未验」，不许写「已恢复」。两段都完成才算全程恢复正式默认。

为什么第一段不靠字节：编辑器保存重编后字节必变，改回原值也回不到原字节。为什么第二段还要字节：CDO 读数是被验证对象自己报数，中间有没有别的改动看不出来，所以字节仍是硬证据，只是它只在编辑器关闭时才拿得到。

- `cdo_fields` 只记录不判定：MCP 起来后把读到的 CDO 值写进基线当旁证，不参与 exit code。`record --force` 会沿用旧值并打 `NOTE kept cdo_fields: …`，免得有人塞过假值还静默传下去
- `mtime` 只记录不判定：改文件时间戳不会触发 FAIL，别当成校验项

`record` 不带 `--force` 遇到已有基线会拒绝，并打印将被覆盖的旧 sha256 和 size；带 `--force` 覆盖不自洽的基线时先打 `FAIL baseline tampered` 留痕。`verify` 只读不写，并且当基线里有条目本次没被检查时报 FAIL，不让检查范围悄悄缩小。摘要覆盖 `sha256`、`size_bytes`、`backup_path`、`backup_sha256`、`cdo_fields`，改任何一个都能抓到。基线文件带 BOM 也能读。

`restore` 只认 `Tools/out/backup/` 内的备份，备份文件被改或缺失都拒绝拷回。

默认只查 `Content/Game/Data/BP_GameConfig.uasset`，用 `--asset 相对路径` 可追加。

`check_cleanup.py` 的 KEY_CHECKS 读的是 `设计/GameConfig数值.json`，只证明旧 json 没被动，证明不了蓝图 CDO 已恢复；`OpeningProjectileDamage` 和 `WaveInterval` 不在它的检查范围。还原证据看这套基线，不看 playcheck 全绿。

## 单独可跑

```
python Tools/verify_pie.py --short
python Tools/sim_full_run.py --tag gate --wall 90
```

旧工程的 `verify_pie.py` / `sim_full_run.py` / `sim_probe.py` 只作模式参考；本工程已按新资产路径自备对应脚本，不改旧工程文件。
