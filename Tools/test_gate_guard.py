# -*- coding: utf-8 -*-
"""可复跑测试：MCP 关着时三个入口都不许覆写 Tools/out 里的通过证据。

用法（仓库根目录）：
  python Tools/test_gate_guard.py

覆盖入口：verify_gate.py、verify_pie.py、sim_full_run.py。
前提：MCP 未监听 127.0.0.1:8000。若探到端口在听，本测试打印 SKIP 并以 0 退出，
不为了测试去打断一个正在服务的编辑器。

跑之前先把两份证据文件备份到仓库外，跑完用独立哈希与备份比对。
"""
from __future__ import annotations

import hashlib
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "Tools"
EVIDENCE = (
    TOOLS / "out" / "verify_pie_report.txt",
    TOOLS / "out" / "sim_full_run_gate_report.txt",
)

ENTRIES = (
    ("verify_gate", [str(TOOLS / "verify_gate.py")]),
    ("verify_pie", [str(TOOLS / "verify_pie.py"), "--short", "--seconds", "2"]),
    ("sim_full_run", [str(TOOLS / "sim_full_run.py"), "--tag", "gate", "--wall", "1"]),
)


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def port_open() -> bool:
    sock = socket.socket()
    sock.settimeout(1.0)
    try:
        return sock.connect_ex(("127.0.0.1", 8000)) == 0
    finally:
        sock.close()


def snap(path: Path):
    if not path.is_file():
        return ("absent", None)
    stat = path.stat()
    return (hashlib.sha256(path.read_bytes()).hexdigest(), stat.st_mtime_ns)


def short(value) -> str:
    if not value:
        return "absent"
    return value[:16]


def main() -> int:
    _stdio()
    if port_open():
        print("SKIP 127.0.0.1:8000 在听，不为了测试打断编辑器")
        return 0

    backup_dir = Path(tempfile.mkdtemp(prefix="gate-guard-backup-"))
    before = {}
    for path in EVIDENCE:
        before[path.name] = snap(path)
        if path.is_file():
            shutil.copy2(path, backup_dir / path.name)
    print("BACKUP", backup_dir)
    for name, (digest, mtime) in before.items():
        print("BEFORE %-32s sha256=%s mtime_ns=%s" % (name, short(digest), mtime))

    problems = []
    exits = {}
    for name, argv in ENTRIES:
        proc = subprocess.run(
            [sys.executable] + argv,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        exits[name] = proc.returncode
        print("-" * 60)
        print("ENTRY %-14s exit=%d" % (name, proc.returncode))
        tail = [line for line in out.splitlines() if line.strip()][-6:]
        for line in tail:
            print("   ", line)
        if proc.returncode != 2:
            problems.append("%s exit=%d，期望 2" % (name, proc.returncode))
        if "PROBE CLOSED" not in out and "FAIL MCP 未监听" not in out:
            problems.append("%s 输出里没有探测失败的说明" % name)
        if name == "verify_gate" and "STEP verify_pie" in out:
            problems.append("verify_gate 在 MCP 不通时仍启动了 verify_pie")
        if name == "verify_gate" and "STEP sim_full_run" in out:
            problems.append("verify_gate 在 MCP 不通时仍启动了 sim_full_run")
        for path in EVIDENCE:
            now_state = snap(path)
            if now_state != before[path.name]:
                problems.append(
                    "%s 在跑 %s 后被改动：sha256 %s -> %s"
                    % (path.name, name, short(before[path.name][0]), short(now_state[0]))
                )

    after = {path.name: snap(path) for path in EVIDENCE}
    print("-" * 60)
    for name in after:
        print("AFTER  %-32s sha256=%s mtime_ns=%s" % (name, short(after[name][0]), after[name][1]))

    for name, state in before.items():
        backup = backup_dir / name
        if backup.is_file():
            digest = hashlib.sha256(backup.read_bytes()).hexdigest()
            if digest != after[name][0]:
                problems.append("%s 与仓库外备份不一致" % name)
            else:
                print("OFFSITE %-31s sha256=%s 与备份一致" % (name, short(digest)))
        else:
            print("OFFSITE %-31s 备份时就不存在，跳过" % name)

    print("-" * 60)
    print("EXITS " + " ".join("%s=%d" % (k, v) for k, v in exits.items()))
    if problems:
        for text in problems:
            print("FAIL", text)
        print("RESULT FAIL problems=%d" % len(problems))
        return 1
    print("三个入口都 exit=2，两份证据文件的 sha256 与 mtime 一个字节没变")
    print("RESULT PASS")
    shutil.rmtree(backup_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
