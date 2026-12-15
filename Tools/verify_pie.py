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
    ENEMY_CLASSES,
    ENEMY_KINDS,
    FORMAL_CFG,
    GATE_SAVE_ASSETS,
    MENU_LEVEL,
    PAWN_CLASS,
    PROJECTILE_CLASS,
    SHORT_CFG,
    WAVE_CDO,
    WAVE_CLASS,
    check_map,
)
from mcp_ue import (  # noqa: E402
    GateLock,
    Mcp,
    McpError,
    TS_APP,
    current_level,
    find_actors,
    get_props,
    is_pie_running,
    load_level,
    probe_mcp,
    PropsLease,
    resolve_enemy_classes,
    start_pie,
    stop_pie,
)
from session_log import (  # noqa: E402
    REASON_TEXT,
    candidates,
    choose_session,
    mark_session,
    scan_since,
)

EVIDENCE_DIR = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie" / "verify-gate"

SHARED_STAT_KEYS = [
    ("PlayerStopDistance", "PlayerStopDistance"),
    ("PlayerApproachBand", "PlayerApproachBand"),
    ("SeparationRadius", "EnemySeparationRadius"),
    ("SeparationSpeed", "EnemySeparationSpeed"),
    ("SeparationDamping", "EnemySeparationDamping"),
]
ENEMY_STAT_PROPS = ["MaxHealth", "MoveSpeed"] + [prop for prop, _ in SHARED_STAT_KEYS]
ENEMY_STAT_KEYS = {
    kind: [("MaxHealth", "Enemy%sHealth" % kind), ("MoveSpeed", "Enemy%sMoveSpeed" % kind)] + SHARED_STAT_KEYS
    for kind in ENEMY_KINDS
}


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


def _guard_error(text: str) -> None:
    print("Error: " + text, flush=True)
    print("Error: " + text, file=sys.stderr, flush=True)


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新 verify_pie：空闲时开停 PIE + 强制会话日志")
    ap.add_argument("--seconds", type=float, default=12.0, help="PIE 采样秒数（短烟测）")
    ap.add_argument("--short", action="store_true", help="开局前写入短局临时数值，结束必须恢复")
    ap.add_argument("--level", default=ARENA_LEVEL, help="要打开的关卡路径")
    args = ap.parse_args()

    lock = GateLock()
    ok_lock, lock_text = lock.inherit_or_acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        print("FAIL 另一个门禁正在运行，本次不启动 PIE，也不写证据报告", flush=True)
        return 2

    print("verify_pie start", now())
    print("root", ROOT)
    print("session_log candidates", len(candidates()))

    ok_mcp, mcp_text = probe_mcp()
    print("PROBE", "OK" if ok_mcp else "CLOSED", flush=True)
    if not ok_mcp:
        print("FAIL " + mcp_text, flush=True)
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report_<时间戳>.txt"), flush=True)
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
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report_<时间戳>.txt"), flush=True)
        return 2

    if is_pie_running(mcp):
        record(False, "用户可能在试玩，未抢 PIE（IsPIERunning=True）。本脚本不会 StopPIE 别人的局。")
        _write_report(results, notes, mirror=False)
        return 3

    # Baseline every candidate log before we touch anything
    window_start = time.time()
    baselines = mark_session()
    for cand in candidates():
        print("session_log candidate", cand)
    notes.append("开跑前候选日志：%d 份" % len(baselines))
    for b in baselines:
        notes.append("  基线 " + b.line())
    if not baselines:
        record(False, "会话日志候选路径一个都不存在")
    elif not any(b.existed for b in baselines):
        record(False, "会话日志候选路径一个都不存在")

    restore_done = False
    restore_ok = True
    lease = PropsLease(mcp, {CFG_CDO: SHORT_CFG}, GATE_SAVE_ASSETS) if args.short else None
    expect = dict(FORMAL_CFG)
    if args.short:
        expect.update(SHORT_CFG)

    def do_restore() -> bool:
        nonlocal restore_done, restore_ok
        if restore_done:
            return restore_ok
        restore_done = True
        if lease is not None:
            restore_ok = lease.exit()
            for line in lease.problems:
                results.append((False, "还原守卫：" + line))
                _guard_error("还原守卫：" + line)
        return restore_ok

    try:
        # Optional short overrides (lease: snapshot -> override -> restore exact)
        if lease is not None:
            try:
                lease.enter()
                record(True, "短局临时数值已写入 GameConfig CDO（快照已存）")
            except RuntimeError as exc:
                record(False, "短局临时数值写入失败：" + str(exc))
                do_restore()
                _write_report(results, notes)
                return 1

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
            do_restore()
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
            do_restore()
            _write_report(results, notes)
            return 1

        # Sample world briefly
        enemy_classes = resolve_enemy_classes(mcp, WAVE_CDO)
        record(
            enemy_classes == ENEMY_CLASSES,
            "敌人类：刷怪器实际 %s；formal_defaults %s"
            % ([c or "(读不到)" for c in enemy_classes], ENEMY_CLASSES),
        )
        enemy_short = ",".join(c.rsplit(".", 1)[-1] for c in enemy_classes if c) or "(未知)"
        wave_props = get_props(mcp, {"refPath": WAVE_CDO}, ["InitialEnemyCount"])
        try:
            expect_first = int(wave_props.get("InitialEnemyCount") or 0)
        except (TypeError, ValueError):
            expect_first = 0
        def sample_window(seconds: float) -> dict:
            t0 = time.time()
            out = {
                "pawn": 0,
                "proj": 0,
                "opening": None,
                "peak": 0,
                "over": None,
                "spawn": 0,
                "peak_by_class": {cls: 0 for cls in enemy_classes if cls},
                "stat": {},
            }
            while time.time() - t0 < seconds and is_pie_running(mcp):
                pawns = find_actors(mcp, actor_type=PAWN_CLASS)
                enemies = []
                for cls in enemy_classes:
                    if not cls:
                        continue
                    found = find_actors(mcp, actor_type=cls)
                    out["peak_by_class"][cls] = max(out["peak_by_class"][cls], len(found))
                    enemies.extend(found)
                    if found and cls not in out["stat"]:
                        out["stat"][cls] = get_props(mcp, found[0], ENEMY_STAT_PROPS)
                projs = find_actors(mcp, actor_type=PROJECTILE_CLASS)
                out["pawn"] = max(out["pawn"], len(pawns))
                out["proj"] = max(out["proj"], len(projs))
                alive = len(enemies)
                if out["opening"] is None and alive > 0:
                    out["opening"] = alive
                out["peak"] = max(out["peak"], alive)
                spawners = find_actors(mcp, actor_type=WAVE_CLASS)
                total = 0
                if spawners:
                    total = get_props(mcp, spawners[0], ["TotalSpawned"]).get("TotalSpawned") or 0
                try:
                    out["spawn"] = max(out["spawn"], int(total))
                except (TypeError, ValueError):
                    pass
                if total and alive > total:
                    out["over"] = alive
                time.sleep(0.5)
            return out

        first = sample_window(args.seconds)
        record(first["pawn"] >= 1, "玩家：采样期间 Pawn 峰值 %d" % first["pawn"])
        if first["opening"] is None:
            record(False, "敌人：采样期间 %s 始终为 0" % enemy_short)
        else:
            record(
                first["spawn"] >= expect_first,
                "敌人：刷怪器首刷 TotalSpawned 峰值 %d，InitialEnemyCount=%d；首帧场上 %d"
                % (first["spawn"], expect_first, first["opening"]),
            )

        stats = dict(first["stat"])
        peaks = dict(first["peak_by_class"])
        missing = [(kind, cls) for kind, cls in zip(ENEMY_KINDS, enemy_classes) if cls and cls not in stats]
        for kind, cls in missing:
            wkey = "EnemyWeight%s" % kind
            override = {k: 0.0 for k in ("EnemyWeightNormal", "EnemyWeightFast", "EnemyWeightHeavy") if k != wkey}
            override[wkey] = 1.0
            lz = PropsLease(mcp, {CFG_CDO: override}, GATE_SAVE_ASSETS)
            got: dict = {}
            try:
                stop_pie(mcp)
                time.sleep(0.5)
                lz.enter()
                start_pie(mcp)
                time.sleep(0.8)
                got = sample_window(args.seconds)
            except McpError as exc:
                results.append((False, "补采失败：%s（%s）" % (wkey, exc)))
                _guard_error("补采失败：%s（%s）" % (wkey, exc))
            finally:
                stop_pie(mcp)
                lz.exit()
                for line in lz.problems:
                    results.append((False, "还原守卫(权重)：" + line))
                    _guard_error("还原守卫(权重)：" + line)
            stats.update(got.get("stat") or {})
            for c, v in (got.get("peak_by_class") or {}).items():
                peaks[c] = max(peaks.get(c, 0), v)
            notes.append(
                "补采：仅开 %s 后 TotalSpawned=%d，%s 峰值 %d"
                % (wkey, got.get("spawn", 0), cls.rsplit(".", 1)[-1], (got.get("peak_by_class") or {}).get(cls, 0))
            )

        for cls, pk in peaks.items():
            record(pk >= 1, "敌人：%s 采样峰值 %d" % (cls.rsplit(".", 1)[-1], pk))
        for kind, cls in zip(ENEMY_KINDS, enemy_classes):
            if not cls:
                continue
            got = stats.get(cls) or {}
            for prop, key in ENEMY_STAT_KEYS[kind]:
                want = float(expect[key])
                have = got.get(prop)
                ok_num = isinstance(have, (int, float)) and abs(float(have) - want) < 1e-3
                record(
                    ok_num,
                    "属性：%s %s=%s；配置 %s=%s"
                    % (cls.rsplit(".", 1)[-1], prop, have, key, want),
                )
        record(
            first["over"] is None,
            "敌人：采样期间存量未超过 TotalSpawned（峰值 %d%s）"
            % (first["peak"], "" if first["over"] is None else "，越界 %d" % first["over"]),
        )
        notes.append("飞弹峰值 %d（开局可能尚未开火，仅记录）" % first["proj"])

        # Stop only if we started
        if we_started_pie:
            stopped = stop_pie(mcp)
            time.sleep(1.0)
            still = is_pie_running(mcp)
            record(not still, "收尾：StopPIE 后 IsPIERunning=%s（stop_pie 返回 %s）" % (still, stopped))
        else:
            record(False, "收尾：未由本脚本启动 PIE，故未 StopPIE")

        # Restore the lease always after short; policy read in both modes
        if args.short:
            do_restore()
        cfg, wave = read_formal(mcp)
        ok_c, bad_c = check_map(cfg, FORMAL_CFG, "GameConfig")
        for line in ok_c:
            record(True, "正式默认仍在：" + line)
        for line in bad_c:
            record(False, "正式默认被改坏：" + line)
        _ok_w, bad_w = check_map(
            wave,
            {
                "WaveInterval": FORMAL_CFG["WaveInterval"],
                "WaveCount": FORMAL_CFG["WaveCount"],
                "InitialEnemyCount": FORMAL_CFG["InitialEnemyCount"],
                "EnemyCountPerWave": FORMAL_CFG["EnemyCountPerWave"],
            },
            "WaveSpawner",
        )
        for line in bad_w:
            record(False, "正式默认被改坏：" + line)
    finally:
        do_restore()

    # Session log scan: exactly one candidate must have grown inside this run
    choice = choose_session(baselines, window_start, time.time())
    for line in choice.detail:
        print("session_log", line)
        notes.append("  候选 " + line)
    print(choice.line(), flush=True)
    notes.append("日志选择：" + choice.line())
    if not choice.grew:
        record(False, "日志：" + REASON_TEXT[choice.reason])
    else:
        scan = scan_since(choice.path, choice.baseline_size)
        notes.append("日志扫描：" + scan.summary())
        if scan.error_lines:
            notes.append("Error 首行：" + scan.error_lines[0][:240])
        if scan.accessed_lines:
            notes.append("Accessed None 首行：" + scan.accessed_lines[0][:240])
        if scan.bp_error_lines:
            notes.append("蓝图运行时 Error 首行：" + scan.bp_error_lines[0][:240])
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
    if not restore_ok:
        _guard_error("还原守卫：未回到快照原值，本次判 FAIL")
    return 0 if (all_ok and restore_ok) else 1


def _write_report(results: list[tuple[bool, str]], notes: list[str], mirror: bool = True) -> Path:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE_DIR / ("verify_pie_report_%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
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
        (out / report.name).write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    except OSError:
        pass
    return report


if __name__ == "__main__":
    raise SystemExit(main())


