# -*- coding: utf-8 -*-
"""Current-session log scanner for verify gate.

The forced path is <ROOT>/Saved/Logs/<project>.log; UE_VERIFY_SESSION_LOG
overrides it. There is no candidate search: a missing, unchanged, truncated or
out-of-window log fails the run.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ERROR_RE = re.compile(r"Log\w+:\s*Error:", re.IGNORECASE)
# Blueprint runtime / Accessed None
ACCESS_RE = re.compile(r"Accessed None", re.IGNORECASE)
BP_RUNTIME_RE = re.compile(
    r"(LogScript:\s*Error:|Blueprint Runtime Error|Error:\s*Accessed None)",
    re.IGNORECASE,
)
PIE_ERROR_RE = re.compile(r"(PIE:\s*Error|LogPlayLevel:.*Error)", re.IGNORECASE)


def project_name() -> str:
    ups = sorted(ROOT.glob("*.uproject"))
    return ups[0].stem if ups else ROOT.name


def forced_log_path() -> Path:
    override = os.environ.get("UE_VERIFY_SESSION_LOG")
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute():
            path = ROOT / path
        return path
    return ROOT / "Saved" / "Logs" / (project_name() + ".log")


def candidates() -> list[Path]:
    return [forced_log_path()]


@dataclass
class Baseline:
    path: Path
    size: int
    mtime: float
    existed: bool

    def line(self) -> str:
        return "%s existed=%s size=%d mtime=%.0f" % (
            self.path,
            self.existed,
            self.size,
            self.mtime,
        )


def mark_session() -> list[Baseline]:
    out: list[Baseline] = []
    for p in candidates():
        try:
            st = p.stat()
            out.append(Baseline(p, st.st_size, st.st_mtime, True))
        except OSError:
            out.append(Baseline(p, 0, 0.0, False))
    return out


@dataclass
class Choice:
    path: Path
    baseline_size: int
    grew_bytes: int
    grew: bool
    existed: bool
    reason: str
    detail: list[str]
    mtime: float

    def line(self) -> str:
        return "session_log forced_path=%s existed=%s grew=%s delta=%d baseline_size=%d reason=%s" % (
            self.path or "(none)",
            self.existed,
            self.grew,
            self.grew_bytes,
            self.baseline_size,
            self.reason,
        )


REASON_TEXT = {
    "ok": "",
    "not_single": "强制会话日志基线不是唯一一条，拒绝多候选挑选",
    "missing": "强制会话日志路径不存在或开跑前未存在",
    "mtime_outside": "强制会话日志的 mtime 不在本场运行窗口内，无法归属本场",
    "rotated": "强制会话日志比基线小（被轮转或截断），无法归属本场",
    "none_grew": "本次运行期间强制会话日志没有增长",
}


def choose_session(
    baselines: list[Baseline], window_start: float, window_end: float
) -> Choice:
    detail: list[str] = []
    if len(baselines) != 1:
        return Choice(forced_log_path(), 0, 0, False, bool(baselines), "not_single", detail, 0.0)
    b = baselines[0]
    detail.append("forced=%s baseline_existed=%s baseline_size=%d" % (b.path, b.existed, b.size))
    if not b.existed:
        return Choice(b.path, b.size, 0, False, False, "missing", detail, 0.0)
    try:
        st = b.path.stat()
    except OSError:
        detail.append("%s after=absent" % b.path)
        return Choice(b.path, b.size, 0, False, False, "missing", detail, 0.0)
    delta = st.st_size - b.size
    detail.append(
        "%s size_before=%d size_after=%d delta=%d mtime=%.0f"
        % (b.path, b.size, st.st_size, delta, st.st_mtime)
    )
    if delta < 0:
        return Choice(b.path, b.size, delta, False, True, "rotated", detail, st.st_mtime)
    if delta == 0:
        return Choice(b.path, b.size, 0, False, True, "none_grew", detail, st.st_mtime)
    if st.st_mtime < window_start - 1.0 or st.st_mtime > window_end + 5.0:
        return Choice(b.path, b.size, delta, False, True, "mtime_outside", detail, st.st_mtime)
    return Choice(b.path, b.size, delta, True, True, "ok", detail, st.st_mtime)


@dataclass
class LogScan:
    path: str
    existed: bool
    size_before: int
    size_after: int
    grew: bool
    closed_marker: bool
    error_lines: list[str]
    accessed_lines: list[str]
    bp_error_lines: list[str]
    pie_error_lines: list[str]
    scanned_lines: int

    @property
    def failed(self) -> bool:
        return bool(
            self.error_lines
            or self.accessed_lines
            or self.bp_error_lines
            or self.pie_error_lines
            or not self.grew
            or (not self.existed)
        )

    def summary(self) -> str:
        parts = [
            "path=%s" % self.path,
            "existed=%s" % self.existed,
            "grew=%s (%d→%d)" % (self.grew, self.size_before, self.size_after),
            "closed_marker=%s" % self.closed_marker,
            "Error=%d" % len(self.error_lines),
            "AccessedNone=%d" % len(self.accessed_lines),
            "BPRuntimeError=%d" % len(self.bp_error_lines),
            "PIEError=%d" % len(self.pie_error_lines),
            "lines=%d" % self.scanned_lines,
        ]
        return "；".join(parts)


def _tail_from(path: Path, offset: int) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(offset)
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def scan_since(path: Path, offset: int) -> LogScan:
    existed = path.is_file()
    size_after = path.stat().st_size if existed else 0
    closed = False
    if existed:
        try:
            with open(path, "rb") as fh:
                fh.seek(max(0, size_after - 1024))
                closed = "Log file closed" in fh.read().decode("utf-8", "replace")
        except OSError:
            pass
    text = _tail_from(path, offset) if existed else ""
    # If file rotated smaller, rescan whole file
    if existed and size_after < offset:
        text = _tail_from(path, 0)
        offset = 0
    lines = text.splitlines()
    errors = [ln for ln in lines if ERROR_RE.search(ln)]
    accessed = [ln for ln in lines if ACCESS_RE.search(ln)]
    bp_errs = [ln for ln in lines if BP_RUNTIME_RE.search(ln)]
    pie_errs = [ln for ln in lines if PIE_ERROR_RE.search(ln)]
    return LogScan(
        path=str(path),
        existed=existed,
        size_before=offset,
        size_after=size_after,
        grew=existed and size_after > offset,
        closed_marker=closed,
        error_lines=errors,
        accessed_lines=accessed,
        bp_error_lines=bp_errs,
        pie_error_lines=pie_errs,
        scanned_lines=len(lines),
    )
