# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = re.compile(r"^\*\*Status:\*\*\s*(.*)$", re.M)
UNCHECKED = re.compile(r"^\s*-\s*\[\s\]\s", re.M)
CAVEATS = ("未验", "未完成", "未跑", "待人工")


def done_ticket_problems(text: str) -> list[str]:
    match = STATUS.search(text)
    if not match or "done" not in match.group(1).lower():
        return []
    problems = []
    if UNCHECKED.search(text):
        problems.append("done 票还有未勾选 `- [ ]` 验收项")
    for word in CAVEATS:
        if word in text:
            problems.append("done 票还有未验词：%s" % word)
    return problems


def staged_ticket_files() -> list[Path]:
    try:
        out = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "--", ".scratch/game-plan/issues"],
            cwd=ROOT, text=True,
        )
    except Exception:
        return []
    return [ROOT / line.strip() for line in out.splitlines() if line.strip().endswith(".md")]


def check_paths(paths: list[Path]) -> list[str]:
    problems = []
    for path in paths:
        if not path.is_file():
            continue
        for problem in done_ticket_problems(path.read_text(encoding="utf-8")):
            try:
                name = path.relative_to(ROOT).as_posix()
            except ValueError:
                name = str(path)
            problems.append("%s: %s" % (name, problem))
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("tickets", nargs="*")
    args = parser.parse_args(argv)
    if args.tickets:
        files = [Path(item) if Path(item).is_absolute() else ROOT / item for item in args.tickets]
    else:
        files = staged_ticket_files()
    problems = check_paths(files)
    for problem in problems:
        print("FAIL " + problem)
    print("TICKET_DONE_CHECK files=%d problems=%d" % (len(files), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
