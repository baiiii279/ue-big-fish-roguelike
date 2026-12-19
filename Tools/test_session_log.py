# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import session_log as sl  # noqa: E402


def main() -> int:
    problems: list[str] = []
    passed = 0

    def check(ok: bool, label: str) -> None:
        nonlocal passed
        if ok:
            passed += 1
            print("PASS " + label)
        else:
            problems.append(label)
            print("FAIL " + label)

    saved = os.environ.get("UE_VERIFY_SESSION_LOG")
    os.environ.pop("UE_VERIFY_SESSION_LOG", None)
    try:
        expected = sl.ROOT / "Saved" / "Logs" / (sl.project_name() + ".log")
        check(sl.forced_log_path() == expected, "默认强制路径 ROOT/Saved/Logs/<project>.log")
        check(sl.candidates() == [expected], "默认候选只有强制路径一份")
        with tempfile.TemporaryDirectory(prefix="session-log-test-") as tmp:
            forced = Path(tmp) / "forced.log"
            other = Path(tmp) / "other.log"
            os.environ["UE_VERIFY_SESSION_LOG"] = str(forced)
            check(sl.candidates() == [forced], "UE_VERIFY_SESSION_LOG 覆盖为唯一路径")
            missing = sl.mark_session()
            ch = sl.choose_session(missing, time.time() - 5, time.time() + 5)
            check(
                len(missing) == 1 and not missing[0].existed and not ch.grew and ch.reason == "missing",
                "强制路径缺失判 FAIL(missing)",
            )
            forced.write_text("LogInit: ok\n", encoding="utf-8")
            base = sl.mark_session()
            ch = sl.choose_session(base, time.time() - 5, time.time() + 5)
            check(not ch.grew and ch.reason == "none_grew", "强制路径不增长判 FAIL(none_grew)")
            other.write_text("LogInit: other grew\n" * 20, encoding="utf-8")
            ch = sl.choose_session(base, time.time() - 5, time.time() + 5)
            check(
                not ch.grew and ch.path == forced and ch.reason == "none_grew",
                "同目录其它日志增长不参与判定",
            )
            with forced.open("a", encoding="utf-8") as fh:
                fh.write("PIE: ok\n")
            ch = sl.choose_session(base, time.time() - 5, time.time() + 5)
            check(ch.grew and ch.path == forced and ch.reason == "ok", "强制路径增长判 PASS(ok)")
            check("grew=True" in ch.line() and str(forced) in ch.line(), "报告行带强制路径与 grew=True")
            scan = sl.scan_since(ch.path, ch.baseline_size)
            check(
                scan.grew
                and not scan.error_lines
                and not scan.accessed_lines
                and not scan.bp_error_lines
                and not scan.pie_error_lines,
                "scan_since 增量 grew=True 且错误为 0",
            )
            base_err = sl.mark_session()
            with forced.open("a", encoding="utf-8") as fh:
                fh.write("LogScript: Error: boom\nAccessed None\nPIE: Error: bad\n")
            ch_err = sl.choose_session(base_err, time.time() - 5, time.time() + 5)
            scan_err = sl.scan_since(ch_err.path, ch_err.baseline_size)
            check(
                ch_err.grew
                and len(scan_err.bp_error_lines) == 1
                and len(scan_err.accessed_lines) == 1
                and len(scan_err.pie_error_lines) == 1,
                "增长后的 Error/Accessed None/PIE Error 被计入",
            )
            os.environ["UE_VERIFY_SESSION_LOG"] = str(Path(tmp) / "wrong-path.log")
            ch = sl.choose_session(sl.mark_session(), time.time() - 5, time.time() + 5)
            check(not ch.grew and ch.reason == "missing", "覆盖路径不对判 FAIL(missing)")
            os.environ["UE_VERIFY_SESSION_LOG"] = str(forced)
            ch = sl.choose_session(sl.mark_session() * 2, time.time() - 5, time.time() + 5)
            check(not ch.grew and ch.reason == "not_single", "多候选基线拒绝静默挑选")
            base_rot = sl.mark_session()
            forced.write_text("x\n", encoding="utf-8")
            ch = sl.choose_session(base_rot, time.time() - 5, time.time() + 5)
            check(not ch.grew and ch.reason == "rotated", "轮转截断判 FAIL(rotated)")
            base_out = sl.mark_session()
            with forced.open("a", encoding="utf-8") as fh:
                fh.write("PIE: ok\n")
            ch = sl.choose_session(base_out, 1.0, 2.0)
            check(not ch.grew and ch.reason == "mtime_outside", "运行窗口外判 FAIL(mtime_outside)")
    finally:
        if saved is None:
            os.environ.pop("UE_VERIFY_SESSION_LOG", None)
        else:
            os.environ["UE_VERIFY_SESSION_LOG"] = saved
    if problems:
        print("RESULT FAIL problems=%d" % len(problems))
        return 1
    print("RESULT PASS passed=%d" % passed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
