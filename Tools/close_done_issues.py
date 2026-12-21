# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = re.compile(r"^\*\*Status:\*\*\s*(.*)$", re.M)


def done_issue_numbers(issues_dir: Path) -> list[int]:
    numbers = set()
    for path in sorted(issues_dir.glob("*.md")):
        head = path.name.split("-", 1)[0]
        if not head.isdigit():
            continue
        match = STATUS.search(path.read_text(encoding="utf-8"))
        if match and "done" in match.group(1).lower():
            numbers.add(int(head))
    return sorted(numbers)


def open_issue_numbers(repo: str) -> set[int]:
    out = subprocess.check_output(
        ["gh", "issue", "list", "--repo", repo, "--state", "open", "--limit", "200", "--json", "number"],
        text=True,
    )
    return {int(item["number"]) for item in json.loads(out)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="baiiii279/ue-big-fish-roguelike")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--comment", default="已在本地票面标记 done。")
    parser.add_argument("--issues-dir", default=str(ROOT / ".scratch" / "game-plan" / "issues"))
    args = parser.parse_args(argv)
    done = done_issue_numbers(Path(args.issues_dir))
    if not args.apply:
        print("CLOSE_DONE_ISSUES dry-run done=%d numbers=%s" % (len(done), done))
        return 0
    try:
        targets = sorted(set(done) & open_issue_numbers(args.repo))
    except Exception as exc:
        print("CLOSE_DONE_ISSUES gh failed: %s" % exc)
        return 1
    failed = []
    for number in targets:
        result = subprocess.run(["gh", "issue", "close", str(number), "--repo", args.repo, "--comment", args.comment])
        if result.returncode != 0:
            failed.append(number)
    print("CLOSE_DONE_ISSUES closed=%d numbers=%s failed=%s" % (len(targets) - len(failed), targets, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
