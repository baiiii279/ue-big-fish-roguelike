# Tools

可反复使用的脚本工具。一次性脚本用完就删。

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

还原判据一元，只认一级：

**实验前 `backup`，事后 `restore`，`verify` exit 0。** 没做 backup 的实验不算做过恢复验证，报告里不许写「已恢复」。

为什么不留替代判据：有替代品人就走替代品。MCP 改 CDO 后编辑器保存重编，改回原值也回不到原字节；CDO 读数是让被验证对象自己报数，中间有无别的改动看不出来。两者都只当旁证。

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
