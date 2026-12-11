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

from mcp_ue import MCP_URL, mcp_endpoint, probe_mcp  # noqa: E402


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
        summary = evidence / "verify-gate-run-20261208.txt"
        lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT, "probe=closed"]
        for name, code in codes:
            lines.append("%s exit=%d" % (name, code))
        lines.append("overall=FAIL")
        summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        print("summary", summary)
        return 2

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

    print("=" * 60)
    print("总验证汇总")
    failed = False
    for name, code in codes:
        status = "PASS" if code == 0 else ("BUSY" if code == 3 else ("INFRA" if code == 2 else "FAIL"))
        print("%s %s (exit=%d)" % (status, name, code))
        if code != 0:
            failed = True
    print("verify_gate", "FAIL" if failed else "PASS", now())

    # Write a compact summary for handoff
    evidence = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie"
    evidence.mkdir(parents=True, exist_ok=True)
    summary = evidence / "verify-gate-run-20261208.txt"
    lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT]
    for name, code in codes:
        lines.append("%s exit=%d" % (name, code))
    lines.append("overall=%s" % ("FAIL" if failed else "PASS"))
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    print("summary", summary)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
