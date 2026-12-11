# -*- coding: utf-8 -*-
"""Forced current-session log scanner for verify gate."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

# User mandate: do NOT use project Saved/Logs (often stale). Always this path.
FORCED_SESSION_LOG = Path(
    os.environ.get(
        "UE_VERIFY_SESSION_LOG",
        r"C:\Users\baiiii\AppData\Local\UnrealEngine\5.8\Saved\Logs\ue课设新.log",
    )
)

ERROR_RE = re.compile(r"Log\w+:\s*Error:", re.IGNORECASE)
# Blueprint runtime / Accessed None
ACCESS_RE = re.compile(r"Accessed None", re.IGNORECASE)
BP_RUNTIME_RE = re.compile(
    r"(LogScript:\s*Error:|Blueprint Runtime Error|Error:\s*Accessed None)",
    re.IGNORECASE,
)
PIE_ERROR_RE = re.compile(r"(PIE:\s*Error|LogPlayLevel:.*Error)", re.IGNORECASE)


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
            or (self.existed and not self.grew and self.closed_marker)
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


def mark_offset(path: Path | None = None) -> tuple[Path, int, bool, bool]:
    p = path or FORCED_SESSION_LOG
    if not p.is_file():
        return p, 0, False, False
    size = p.stat().st_size
    # peek last 1KB for closed marker
    try:
        with open(p, "rb") as fh:
            fh.seek(max(0, size - 1024))
            tail = fh.read().decode("utf-8", "replace")
    except OSError:
        tail = ""
    closed = "Log file closed" in tail
    return p, size, True, closed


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
    # Dedup overlap into primary buckets; Accessed None also counted separately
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
