# -*- coding: utf-8 -*-
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import close_done_issues as C


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "112-a.md").write_text("**Status:** done\n", encoding="utf-8")
        (d / "128-b.md").write_text("**Status:** ready-for-agent\n", encoding="utf-8")
        (d / "130-c.md").write_text("**Status:** done（待人工）\n", encoding="utf-8")
        assert C.done_issue_numbers(d) == [112, 130]
    doc = (ROOT / "docs" / "agents" / "issue-tracker.md").read_text(encoding="utf-8")
    assert "close_done_issues.py" in doc
    print("CLOSE_DONE_ISSUES_TEST failures=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
