# -*- coding: utf-8 -*-
"""New-project PIE smoke gate (adapted from old verify_pie mode).

- Only auto start/stop PIE when editor is idle (IsPIERunning=False).
- Never StopPIE a session this script did not start.
- Scans forced AppData session log only.
- Restores formal defaults after any temp overrides.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from formal_defaults import (
    ARENA_LEVEL,
    CFG_CDO,
    ENEMY_CLASS,
    FORMAL_CFG,
    GATE_SAVE_ASSETS,
    MENU_LEVEL,
    PAWN_CLASS,
    PROJECTILE_CLASS,
    SHORT_CFG,
    WAVE_CDO,
    check_map,
)
from mcp_ue import (  # noqa: E402
    Mcp,
    McpError,
    TS_APP,
    current_level,
    find_actors,
    get_props,
    is_pie_running,
    load_level,
    probe_mcp,
    save_assets,
    set_props,
    start_pie,
    stop_pie,
)
from session_log import FORCED_SESSION_LOG, mark_offset, scan_since  # noqa: E402

EVIDENCE_DIR = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie" / "verify-gate"


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def read_formal(mcp: Mcp) -> tuple[dict, dict]:
    cfg = get_props(mcp, {"refPath": CFG_CDO}, list(FORMAL_CFG.keys()))
    wave = get_props(mcp, {"refPath": WAVE_CDO}, list(FORMAL_CFG.keys()))
    # Wave CDO may only have wave fields
    wave = get_props(mcp, {"refPath": WAVE_CDO}, ["WaveInterval", "WaveCount", "InitialEnemyCount", "EnemyCountPerWave"])
    return cfg, wave


def apply_cfg(mcp: Mcp, values: dict) -> bool:
    return set_props(mcp, {"refPath": CFG_CDO}, values)


def restore_and_verify(mcp: Mcp, results: list) -> None:
    apply_cfg(mcp, FORMAL_CFG)
    # Also push wave fields onto WaveSpawner CDO when present
    set_props(
        mcp,
        {"refPath": WAVE_CDO},
        {
            "WaveInterval": FORMAL_CFG["WaveInterval"],
            "WaveCount": FORMAL_CFG["WaveCount"],
            "InitialEnemyCount": FORMAL_CFG["InitialEnemyCount"],
            "EnemyCountPerWave": FORMAL_CFG["EnemyCountPerWave"],
        },
    )
    save_assets(mcp, GATE_SAVE_ASSETS)
    time.sleep(0.3)
    cfg, wave = read_formal(mcp)
    ok_c, bad_c = check_map(cfg, FORMAL_CFG, "GameConfig")
    ok_w, bad_w = check_map(
        wave,
        {
            "WaveInterval": FORMAL_CFG["WaveInterval"],
            "WaveCount": FORMAL_CFG["WaveCount"],
            "InitialEnemyCount": FORMAL_CFG["InitialEnemyCount"],
            "EnemyCountPerWave": FORMAL_CFG["EnemyCountPerWave"],
        },
        "WaveSpawner",
    )
    for line in ok_c + ok_w:
        results.append((True, "恢复正式默认：" + line))
    for line in bad_c + bad_w:
        results.append((False, "恢复正式默认失败：" + line))


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新 verify_pie：空闲时开停 PIE + 强制会话日志")
    ap.add_argument("--seconds", type=float, default=12.0, help="PIE 采样秒数（短烟测）")
    ap.add_argument("--short", action="store_true", help="开局前写入短局临时数值，结束必须恢复")
    ap.add_argument("--level", default=ARENA_LEVEL, help="要打开的关卡路径")
    args = ap.parse_args()

    print("verify_pie start", now())
    print("root", ROOT)
    print("forced_log", FORCED_SESSION_LOG)

    ok_mcp, mcp_text = probe_mcp()
    print("PROBE", "OK" if ok_mcp else "CLOSED", flush=True)
    if not ok_mcp:
        print("FAIL " + mcp_text, flush=True)
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report.txt"), flush=True)
        return 2

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    results: list[tuple[bool, str]] = []
    notes: list[str] = []
    we_started_pie = False

    def record(ok: bool, text: str) -> None:
        results.append((ok, text))
        print(("[PASS] " if ok else "[FAIL] ") + text, flush=True)

    mcp = Mcp(client_name="verify-pie-new")
    try:
        mcp.initialize()
    except McpError as exc:
        record(False, "连接：" + str(exc))
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report.txt"), flush=True)
        return 2

    if is_pie_running(mcp):
        record(False, "用户可能在试玩，未抢 PIE（IsPIERunning=True）。本脚本不会 StopPIE 别人的局。")
        _write_report(results, notes, mirror=False)
        return 3

    # Mark forced log offset before we touch anything
    log_path, offset, existed, closed = mark_offset()
    notes.append(
        "开跑前强制日志：existed=%s offset=%d closed_marker=%s path=%s"
        % (existed, offset, closed, log_path)
    )
    if not existed:
        record(False, "强制会话日志不存在：" + str(FORCED_SESSION_LOG))
    elif closed:
        notes.append(
            "注意：强制路径末尾有 Log file closed。若本局该文件不增长，将按用户要求判 INFRA/FAIL，"
            "不会改去扫工程 Saved/Logs。"
        )

    # Optional short overrides
    if args.short:
        ok_set = apply_cfg(mcp, SHORT_CFG)
        record(ok_set, "短局临时数值已写入 GameConfig CDO" if ok_set else "短局临时数值写入失败")
        save_assets(mcp, GATE_SAVE_ASSETS)

    # Open level if needed
    try:
        before = current_level(mcp)
        if args.level.split("/")[-1] not in before:
            now_level = load_level(mcp, args.level)
        else:
            now_level = before
        record(args.level.split("/")[-1] in now_level, "关卡：%s（前 %s，现 %s）" % (args.level, before or "?", now_level or "?"))
    except McpError as exc:
        record(False, "关卡打开失败：" + str(exc))
        if args.short:
            restore_and_verify(mcp, results)
        _write_report(results, notes)
        return 1

    # Start PIE (we own this session)
    try:
        start_pie(mcp)
        time.sleep(0.8)
        started = is_pie_running(mcp)
        we_started_pie = started
        record(started, "启动：PIE %s" % ("已启动" if started else "未启动"))
    except McpError as exc:
        record(False, "StartPIE 失败：" + str(exc))
        if args.short:
            restore_and_verify(mcp, results)
        _write_report(results, notes)
        return 1

    # Sample world briefly
    t0 = time.time()
    saw_pawn = 0
    saw_enemy = 0
    saw_proj = 0
    while time.time() - t0 < args.seconds and is_pie_running(mcp):
        pawns = find_actors(mcp, actor_type=PAWN_CLASS)
        enemies = find_actors(mcp, actor_type=ENEMY_CLASS) or find_actors(mcp, tag="Enemy")
        projs = find_actors(mcp, actor_type=PROJECTILE_CLASS)
        saw_pawn = max(saw_pawn, len(pawns))
        saw_enemy = max(saw_enemy, len(enemies))
        saw_proj = max(saw_proj, len(projs))
        time.sleep(0.5)
    record(saw_pawn >= 1, "玩家：采样期间 Pawn 峰值 %d" % saw_pawn)
    record(saw_enemy >= 1, "敌人：采样期间 DummyEnemy/Enemy 峰值 %d" % saw_enemy)
    notes.append("飞弹峰值 %d（开局可能尚未开火，仅记录）" % saw_proj)

    # Stop only if we started
    if we_started_pie:
        stopped = stop_pie(mcp)
        time.sleep(1.0)
        still = is_pie_running(mcp)
        record(stopped and not still, "收尾：StopPIE 后 IsPIERunning=%s" % still)
    else:
        record(False, "收尾：未由本脚本启动 PIE，故未 StopPIE")

    # Restore formal defaults always after short (and also verify when not short)
    if args.short:
        restore_and_verify(mcp, results)
    else:
        cfg, wave = read_formal(mcp)
        ok_c, bad_c = check_map(cfg, FORMAL_CFG, "GameConfig")
        for line in ok_c:
            record(True, "正式默认仍在：" + line)
        for line in bad_c:
            record(False, "正式默认被改坏：" + line)

    # Forced session log scan
    scan = scan_since(log_path, offset)
    notes.append("日志扫描：" + scan.summary())
    if scan.error_lines:
        notes.append("Error 首行：" + scan.error_lines[0][:240])
    if scan.accessed_lines:
        notes.append("Accessed None 首行：" + scan.accessed_lines[0][:240])
    if scan.bp_error_lines:
        notes.append("蓝图运行时 Error 首行：" + scan.bp_error_lines[0][:240])
    if not scan.existed:
        record(False, "日志：强制路径不存在")
    elif not scan.grew and scan.closed_marker:
        record(
            False,
            "日志：强制会话日志未在本局增长且已关闭（%s）。按用户要求不改扫工程 Saved/Logs。"
            % scan.path,
        )
    else:
        ok_log = (
            len(scan.error_lines) == 0
            and len(scan.accessed_lines) == 0
            and len(scan.bp_error_lines) == 0
            and len(scan.pie_error_lines) == 0
        )
        record(ok_log, "日志：" + scan.summary())

    all_ok = all(ok for ok, _ in results)
    report = _write_report(results, notes, mirror=all_ok)
    print("报告：", report)
    return 0 if all_ok else 1


def _write_report(results: list[tuple[bool, str]], notes: list[str], mirror: bool = True) -> Path:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE_DIR / "verify_pie_report.txt"
    lines = ["verify_pie 报告  %s" % now(), ""]
    for ok, text in results:
        lines.append(("[PASS] " if ok else "[FAIL] ") + text)
    passed = sum(1 for ok, _ in results if ok)
    lines.append("")
    lines.append("合计 通过 %d / 失败 %d / 共 %d" % (passed, len(results) - passed, len(results)))
    if notes:
        lines.append("")
        lines.append("摘记：")
        lines.extend("  " + n for n in notes)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    if not mirror:
        return report
    # also mirror under Tools/out when possible
    out = ROOT / "Tools" / "out"
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / "verify_pie_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    except OSError:
        pass
    return report


if __name__ == "__main__":
    raise SystemExit(main())


