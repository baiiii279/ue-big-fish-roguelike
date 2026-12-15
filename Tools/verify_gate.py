# -*- coding: utf-8 -*-
"""验证门禁总入口（改完必须过）。

从仓库根目录：
  python Tools/verify_gate.py

默认流程：
  1) 静态：Tools/playcheck.py（不自动开停 PIE）
  2) PIE 烟测：Tools/verify_pie.py --short
  3) 短整局：Tools/sim_full_run.py --tag gate

适用条件（用户批准的 AGENTS「不要自动开停 PIE」例外）：
  - 编辑器已打开，官方 MCP 已在 http://127.0.0.1:8000/mcp 监听
    （控制台：ModelContextProtocol.StartServer 8000）
  - IsPIERunning=False（用户没在试玩）。若为 True，立即非 0 退出，不抢局。
  - 测完恢复正式默认并 StopPIE（仅停止本脚本开的局）

MCP 探测：进入 PIE 与短整局之前先探 127.0.0.1:8000。探不通就跳过后两步并以 2 退出，
不启动子进程，因此不会覆写 Tools/out/verify_pie_report.txt 与
Tools/out/sim_full_run_gate_report.txt 这两份已入库的通过证据。

这不是用户验收。手感 / 镜头 / 美术仍归用户看。脚本绿 ≠ 验收通过。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent

sys.path.insert(0, str(TOOLS))

from formal_defaults import (  # noqa: E402
    CFG_ASSET,
    CFG_CDO,
    ENEMY_BASE_ASSET,
    ENEMY_BASE_CLASS,
    ENEMY_CLASSES,
    ENEMY_KINDS,
    FORMAL_CFG,
    FORMAL_WAVE,
    WAVE_ASSET,
    WAVE_CDO,
    check_map,
)
from mcp_ue import (  # noqa: E402
    GateLock,
    MCP_URL,
    TS_BP,
    Mcp,
    McpError,
    get_props,
    is_dirty,
    mcp_endpoint,
    probe_mcp,
    resolve_enemy_classes,
    unwrap,
)


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


EVIDENCE_FILES = (
    TOOLS / "out" / "verify_pie_report.txt",
    TOOLS / "out" / "sim_full_run_gate_report.txt",
)
# 上面两份固定名报告是 2026-12-12 之前的历史证据，已冻结不再覆盖；
# 现行 verify_pie / sim_full_run 写带时间戳的新文件，门禁不触碰历史报告。

CONTENT = ROOT / "Content"
ASSET_SUFFIXES = {".uasset", ".umap"}
# BP_GameConfig 字节可变（短局写入与还原会重存），但正式值必须全部等于 formal_defaults.FORMAL_CFG，见 config_formal_check。
DRIFT_WHITELIST = {"Content/Game/Data/BP_GameConfig.uasset"}


def snapshot_assets() -> dict[str, tuple[str, int]]:
    import hashlib

    out: dict[str, tuple[str, int]] = {}
    if not CONTENT.is_dir():
        return out
    for path in CONTENT.rglob("*"):
        if path.suffix.lower() not in ASSET_SUFFIXES or not path.is_file():
            continue
        data = path.read_bytes()
        out[path.relative_to(ROOT).as_posix()] = (hashlib.sha256(data).hexdigest(), len(data))
    return out


def asset_drift(before: dict[str, tuple[str, int]], after: dict[str, tuple[str, int]]) -> list[str]:
    problems: list[str] = []
    for name in sorted(set(before) | set(after)):
        if name in DRIFT_WHITELIST:
            continue
        old = before.get(name)
        new = after.get(name)
        if old == new:
            continue
        if old is None:
            problems.append("资产被新增：%s %s %d 字节" % (name, new[0][:12], new[1]))
        elif new is None:
            problems.append("资产被删除：%s 原 %s %d 字节" % (name, old[0][:12], old[1]))
        else:
            problems.append(
                "资产被改动：%s %s→%s %d→%d 字节" % (name, old[0][:12], new[0][:12], old[1], new[1])
            )
    return problems


def config_formal_check() -> list[str]:
    problems: list[str] = []
    try:
        mcp = Mcp(client_name="verify-gate-config-check")
        mcp.initialize()
    except McpError as exc:
        return ["GameConfig 正式值核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    cfg = get_props(mcp, {"refPath": CFG_CDO}, list(FORMAL_CFG.keys()))
    for key in FORMAL_CFG:
        if key not in cfg:
            problems.append("GameConfig 字段读不到：%s，判 FAIL（不回退默认）" % key)
    _ok, bad = check_map(cfg, FORMAL_CFG, "GameConfig")
    for line in bad:
        problems.append("GameConfig 正式值不符：" + line + "（短局临时值未还原）")
    wave = get_props(mcp, {"refPath": WAVE_CDO}, list(FORMAL_WAVE.keys()))
    for key in FORMAL_WAVE:
        if key not in wave:
            problems.append("WaveSpawner 字段读不到：%s，判 FAIL（不回退默认）" % key)
    _ok_w, bad_w = check_map(wave, FORMAL_WAVE, "WaveSpawner")
    for line in bad_w:
        problems.append("WaveSpawner 正式值不符：" + line)
    if is_dirty(mcp, CFG_ASSET):
        problems.append("BP_GameConfig 未保存或状态未知，正式值未确认落盘，判 FAIL")
    return problems


CFG_BP = CFG_ASSET + "." + CFG_ASSET.rsplit("/", 1)[-1]


def config_member_check() -> list[str]:
    try:
        mcp = Mcp(client_name="verify-gate-member-check")
        mcp.initialize()
    except McpError as exc:
        return ["GameConfig 成员集合核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    try:
        names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": CFG_BP}}, 120))
    except McpError as exc:
        return ["GameConfig 成员集合读不到，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    names = [n if isinstance(n, str) else str(n.get("name", "")) for n in names or []]
    problems: list[str] = []
    for name in sorted(set(names) - set(FORMAL_CFG)):
        problems.append("GameConfig 多出成员 %s，FORMAL_CFG 里没有（同步 formal_defaults 或删掉该成员）" % name)
    for name in sorted(set(FORMAL_CFG) - set(names)):
        problems.append("GameConfig 缺少成员 %s（FORMAL_CFG 要求它存在）" % name)
    print(
        "MEMBERS GameConfig=%d FORMAL_CFG=%d 多=%d 少=%d"
        % (len(names), len(FORMAL_CFG), len(set(names) - set(FORMAL_CFG)), len(set(FORMAL_CFG) - set(names))),
        flush=True,
    )
    return problems


WAVE_BP = WAVE_ASSET + "." + WAVE_ASSET.rsplit("/", 1)[-1]


def enemy_tree_check() -> list[str]:
    problems: list[str] = []
    for asset in [ENEMY_BASE_ASSET] + [cls.rsplit(".", 1)[0] for cls in ENEMY_CLASSES]:
        rel = "Content" + asset.split("/Game", 1)[1] + ".uasset"
        if not (ROOT / rel).is_file():
            problems.append("敌人类资产不存在盘上：%s" % rel)
    try:
        mcp = Mcp(client_name="verify-gate-enemy-tree")
        mcp.initialize()
    except McpError as exc:
        return problems + ["敌人类树核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    base_problems = 0
    for kind, cls in zip(ENEMY_KINDS, ENEMY_CLASSES):
        asset = cls.rsplit(".", 1)[0]
        short = asset.rsplit("/", 1)[-1]
        bp = asset + "." + short
        try:
            parent = unwrap(mcp.call(TS_BP, "get_parent", {"blueprint": {"refPath": bp}}, 60))
        except McpError as exc:
            problems.append("父类读不到：%s（%s）" % (short, str(exc)[:120]))
            base_problems += 1
            parent = None
        got = parent.get("refPath") if isinstance(parent, dict) else str(parent or "")
        if parent is not None and got != ENEMY_BASE_CLASS:
            problems.append("%s 父类=%s，应为 %s" % (short, got or "(读不到)", ENEMY_BASE_CLASS))
        cdo = asset + ".Default__" + cls.rsplit(".", 1)[-1]
        try:
            props = get_props(mcp, {"refPath": cdo}, ["EnemyKind"])
        except McpError as exc:
            problems.append("%s CDO 读不到（%s）" % (short, str(exc)[:120]))
            continue
        want = float(ENEMY_KINDS.index(kind) + 1)
        have = props.get("EnemyKind")
        ok_kind = isinstance(have, (int, float)) and abs(float(have) - want) < 1e-6
        if not ok_kind:
            problems.append("%s CDO EnemyKind=%s，应为 %s" % (short, have, want))
    wave_classes = resolve_enemy_classes(mcp, WAVE_CDO)
    if wave_classes != ENEMY_CLASSES:
        problems.append("刷怪器三软类=%s，应为 %s" % (wave_classes, ENEMY_CLASSES))
    try:
        names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": WAVE_BP}}, 120))
    except McpError as exc:
        problems.append("刷怪器成员集合读不到，判 FAIL（读不到不兜底）：%s" % str(exc)[:120])
        names = []
    names = [n if isinstance(n, str) else str(n.get("name", "")) for n in names or []]
    need = (
        set(FORMAL_WAVE)
        | {"EnemyClass" + kind for kind in ENEMY_KINDS}
        | {"EnemyWeight" + kind for kind in ENEMY_KINDS}
    )
    for name in sorted(need - set(names)):
        problems.append("刷怪器缺少成员 %s（三类软类、三权重、四波次必须都在）" % name)
    print(
        "ENEMY_TREE 子类=%d 刷怪器成员=%d 需要=%d 问题=%d"
        % (len(ENEMY_CLASSES), len(names), len(need), len(problems)),
        flush=True,
    )
    return problems


def changed_uassets() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except OSError as exc:
        print("CHANGED git status 跑不了：%s" % exc, flush=True)
        return []
    paths: list[str] = []
    for line in (out.stdout or "").splitlines():
        if len(line) < 4:
            continue
        status, rel = line[:2], line[3:].strip().strip('"')
        if "D" in status:
            continue
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip().strip('"')
        rel = rel.replace("\\", "/")
        if rel.startswith("Content/") and rel.lower().endswith(".uasset"):
            paths.append(rel)
    return sorted(set(paths))


def changed_blueprint_check() -> tuple[list[str], int]:
    rels = changed_uassets()
    print("CHANGED uasset %d 个：%s" % (len(rels), " ".join(rels) if rels else "(无)"), flush=True)
    if not rels:
        return [], 0
    try:
        mcp = Mcp(client_name="verify-gate-compile-check")
        mcp.initialize()
    except McpError as exc:
        return ["改动蓝图编译校验连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]], 0
    problems: list[str] = []
    checked = 0
    for rel in rels:
        ref = "/Game/" + rel[len("Content/") : -len(".uasset")]
        bp = ref + "." + ref.rsplit("/", 1)[-1]
        try:
            mcp.call(TS_BP, "list_graphs", {"blueprint": {"refPath": bp}}, 120)
        except McpError as exc:
            print("SKIP %s 不是蓝图（list_graphs 失败：%s）" % (rel, str(exc)[:100]), flush=True)
            continue
        checked += 1
        try:
            mcp.call(TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 300)
            print("PASS 编译改动蓝图 %s" % rel, flush=True)
        except McpError as exc:
            problems.append("改动蓝图编译失败 %s：%s" % (rel, str(exc)[:240]))
    return problems, checked


def _fingerprint() -> str:
    import hashlib

    parts = []
    for path in EVIDENCE_FILES:
        if not path.is_file():
            parts.append("%s=absent" % path.name)
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        parts.append("%s=%s" % (path.name, digest))
    return " ".join(parts)


def run_step(title: str, argv: list[str]) -> int:
    print("=" * 60, flush=True)
    print("STEP", title, flush=True)
    print("CMD", " ".join(argv), flush=True)
    print("TIME", now(), flush=True)
    proc = subprocess.run(argv, cwd=str(ROOT))
    print("EXIT", title, proc.returncode, flush=True)
    return proc.returncode


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新验证门禁总入口")
    ap.add_argument("--skip-static", action="store_true", help="跳过 playcheck 静态")
    ap.add_argument("--skip-pie", action="store_true", help="跳过 verify_pie")
    ap.add_argument("--skip-sim", action="store_true", help="跳过 sim_full_run 短整局")
    ap.add_argument("--pie-seconds", type=float, default=12.0)
    ap.add_argument("--sim-wall", type=float, default=90.0)
    ap.add_argument("--tag", default="gate")
    args = ap.parse_args()

    lock = GateLock()
    ok_lock, lock_text = lock.acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        print("=" * 60)
        print("FAIL 另一个门禁正在运行，本次不启动任何子步骤，也不写证据报告", flush=True)
        return 2

    print("verify_gate start", now())
    print("root", ROOT)
    print(
        "说明：本入口在编辑器空闲时可自动开停 PIE；"
        "强制读 AppData 会话日志；测完恢复正式默认。"
        "脚本通过 ≠ 用户验收通过。"
    )

    codes: list[tuple[str, int]] = []

    if not args.skip_static:
        playcheck = TOOLS / "playcheck.py"
        if playcheck.is_file():
            codes.append(("playcheck", run_step("playcheck(static)", [sys.executable, str(playcheck)])))
        else:
            print("SKIP playcheck（文件不存在）")
            codes.append(("playcheck", 0))

    need_mcp = not args.skip_pie or not args.skip_sim
    probe_ok = True
    probe_text = ""
    if need_mcp:
        print("EVIDENCE before", _fingerprint(), flush=True)
        probe_ok, probe_text = probe_mcp(MCP_URL)
        host, port = mcp_endpoint(MCP_URL)
        print("PROBE %s:%d %s" % (host, port, "OK" if probe_ok else "CLOSED"), flush=True)

    if not probe_ok:
        print("=" * 60)
        print("FAIL " + probe_text, flush=True)
        print("     跳过 verify_pie 与 sim_full_run，没有覆写：", flush=True)
        for path in EVIDENCE_FILES:
            print("       " + str(path), flush=True)
        print("EVIDENCE after ", _fingerprint(), flush=True)
        codes.append(("mcp", 2))
        print("=" * 60)
        print("总验证汇总")
        for name, code in codes:
            status = "PASS" if code == 0 else ("BUSY" if code == 3 else ("INFRA" if code == 2 else "FAIL"))
            print("%s %s (exit=%d)" % (status, name, code))
        print("verify_gate", "FAIL", now())
        evidence = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie"
        evidence.mkdir(parents=True, exist_ok=True)
        summary = evidence / ("verify-gate-run-%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
        lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT, "probe=closed"]
        for name, code in codes:
            lines.append("%s exit=%d" % (name, code))
        lines.append("overall=FAIL")
        summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        print("summary", summary)
        return 2

    assets_before = snapshot_assets()
    print("ASSETS before %d files" % len(assets_before), flush=True)
    member_problems = config_member_check()
    enemy_problems = enemy_tree_check()
    compile_problems, compile_checked = changed_blueprint_check()

    if not args.skip_pie:
        codes.append(
            (
                "verify_pie",
                run_step(
                    "verify_pie(--short)",
                    [
                        sys.executable,
                        str(TOOLS / "verify_pie.py"),
                        "--short",
                        "--seconds",
                        str(args.pie_seconds),
                    ],
                ),
            )
        )

    if not args.skip_sim:
        codes.append(
            (
                "sim_full_run",
                run_step(
                    "sim_full_run(short)",
                    [
                        sys.executable,
                        str(TOOLS / "sim_full_run.py"),
                        "--tag",
                        args.tag,
                        "--wall",
                        str(args.sim_wall),
                    ],
                ),
            )
        )

    if need_mcp:
        print("EVIDENCE after  ", _fingerprint(), flush=True)

    drift = asset_drift(assets_before, snapshot_assets())
    cfg_problems = config_formal_check()
    print("=" * 60)
    print("总验证汇总")
    labels = {0: "PASS", 1: "FAIL", 2: "INFRA", 3: "NOT_RUN"}
    worst = 0
    for name, code in codes:
        print("%s %s (exit=%d)" % (labels.get(code, "FAIL"), name, code))
        if code == 1:
            worst = 1
        elif code == 2 and worst == 0:
            worst = 2
        elif code == 3 and worst == 0:
            worst = 3
    if drift:
        for text in drift:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 资产零漂移（%d 个 uasset/umap，白名单仅 BP_GameConfig）" % len(assets_before))
    if cfg_problems:
        for text in cfg_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS GameConfig 正式值全部等于 formal_defaults.FORMAL_CFG（%d 项）" % len(FORMAL_CFG))
    if member_problems:
        for text in member_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS GameConfig 成员集合恰好等于 FORMAL_CFG（%d 项，多一少一都 FAIL）" % len(FORMAL_CFG))
    if enemy_problems:
        for text in enemy_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS 敌人类树：三子类父类=BP_EnemyBase_C、CDO EnemyKind=1/2/3、刷怪器三软类与成员集合齐全（%d 项）"
            % len(ENEMY_CLASSES)
        )
    if compile_problems:
        for text in compile_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 改动蓝图全部编译通过（%d 个）" % compile_checked)
    if worst == 3:
        print("门禁未运行：编辑器被占用（IsPIERunning），不是判据失败", flush=True)
    print("verify_gate", labels.get(worst, "FAIL"), now())

    # Write a compact summary for handoff
    evidence = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie"
    evidence.mkdir(parents=True, exist_ok=True)
    summary = evidence / ("verify-gate-run-%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
    lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT]
    for name, code in codes:
        lines.append("%s exit=%d" % (name, code))
    lines.append("assets=%d drift=%d cfg_problems=%d enemy_problems=%d" % (
        len(assets_before), len(drift), len(cfg_problems), len(enemy_problems)))
    for text in drift:
        lines.append("drift " + text)
    for text in cfg_problems:
        lines.append("config " + text)
    lines.append("overall=%s" % labels.get(worst, "FAIL"))
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    print("summary", summary)
    return worst


if __name__ == "__main__":
    raise SystemExit(main())

