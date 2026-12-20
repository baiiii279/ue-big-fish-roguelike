# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
SKIP_DIRS = {
    ".git", ".vs", "Binaries", "DerivedDataCache", "Intermediate", "Saved",
    "out", "__pycache__", ".venv", "node_modules",
}
SUFFIXES = {".py", ".ps1", ".psm1", ".bat", ".cmd", ".vbs", ".js", ".mjs", ".cjs", ".sh"}
RULES = {
    "win32-window-input": re.compile(
        r"\b(?:ShowWindow(?:Async)?|EnumWindows|GetWindowThreadProcessId|"
        r"PostMessageW?|SendMessageW|SendInput|keybd_event|mouse_event|"
        r"SetForegroundWindow|BringWindowToTop|AttachThreadInput|SetCursorPos|"
        r"GetCursorPos|ClipCursor|ShowCursor)\b"
    ),
    "custom-ui-automation": re.compile(
        r"\b(?:win32gui|win32api|pywinauto|pyautogui|uiautomation|AutoHotkey|"
        r"xdotool|pynput)\b|ctypes\.windll\.user32|windll\.user32"
    ),
}


def scan_text(text: str) -> list[tuple[str, int, str]]:
    found = []
    for rule, pattern in RULES.items():
        for match in pattern.finditer(text):
            found.append((rule, text.count("\n", 0, match.start()) + 1, match.group(0)))
    return found


def iter_files(root: Path = ROOT):
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        if path.suffix.lower() not in SUFFIXES or path.resolve() == SELF:
            continue
        yield path


def main() -> int:
    problems = []
    count = 0
    for path in iter_files():
        count += 1
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            continue
        for rule, line, token in scan_text(text):
            problems.append("%s:%d [%s] %s" % (path.relative_to(ROOT).as_posix(), line, rule, token))
    for problem in problems:
        print("FAIL " + problem)
    print("NO_CUSTOM_UI_INPUT files=%d problems=%d" % (count, len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
