# -*- coding: utf-8 -*-
"""Current-session log scanner for verify gate.

The editor may write its log either into the project's Saved/Logs or into the
engine's per-user Saved/Logs. Both are baselined before a run; the file that
actually grew during the run is the one scanned for errors.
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


def _matching(base: Path, name: str) -> list[Path]:
    if not base.is_dir():
        return []
    return sorted(
        p for p in base.glob(name + "*.log") if "-backup-" not in p.name and p.is_file()
    )


def candidate_dirs() -> list[Path]:
    dirs = [ROOT / "Saved" / "Logs"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        engine = Path(local) / "UnrealEngine"
        if engine.is_dir():
            dirs += [
                p / "Saved" / "Logs"
                for p in sorted(engine.iterdir())
                if (p / "Saved" / "Logs").is_dir()
            ]
    return dirs


def candidates() -> list[Path]:
    override = os.environ.get("UE_VERIFY_SESSION_LOG")
    if override:
        return [Path(override)]
    name = project_name()
    out: list[Path] = []
    for base in candidate_dirs():
        out += _matching(base, name)
    return out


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
        return "session_log chosen=%s grew=%d reason=%s" % (
            self.path or "(none)",
            self.grew_bytes,
            self.reason,
        )


REASON_TEXT = {
    "ok": "",
    "multi": "多份候选日志同时增长，无法归属本场会话，不自行挑选",
    "mtime_outside": "唯一增长的那份 mtime 不在本场运行窗口内，无法归属本场",
    "rotated": "主日志被轮转成 -backup- 且新文件比基线小，无法归属本场",
    "none_grew": "本次运行期间所有候选日志均未增长",
}


def choose_session(
    baselines: list[Baseline], window_start: float, window_end: float
) -> Choice:
    detail: list[str] = []
    grown: list[tuple[Baseline, int, float]] = []
    shrank: list[Path] = []
    for b in baselines:
        try:
            st = b.path.stat()
        except OSError:
            detail.append("%s existed=%s size=%d after=absent" % (b.path, b.existed, b.size))
            continue
        delta = st.st_size - b.size
        detail.append(
            "%s existed=%s size=%d after=%d delta=%d mtime=%.0f"
            % (b.path, b.existed, b.size, st.st_size, delta, st.st_mtime)
        )
        if delta > 0:
            grown.append((b, delta, st.st_mtime))
        elif delta < 0 and b.size > 0:
            shrank.append(b.path)

    if len(grown) > 1:
        return Choice(Path(""), 0, sum(g[1] for g in grown), False, True, "multi", detail, 0.0)
    if len(grown) == 1:
        b, delta, mtime = grown[0]
        if mtime < window_start - 1.0 or mtime > window_end + 5.0:
            return Choice(b.path, b.size, delta, False, True, "mtime_outside", detail, mtime)
        return Choice(b.path, b.size, delta, True, True, "ok", detail, mtime)
    if shrank:
        return Choice(Path(""), 0, 0, False, True, "rotated", detail, 0.0)
    return Choice(Path(""), 0, 0, False, bool(baselines), "none_grew", detail, 0.0)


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
