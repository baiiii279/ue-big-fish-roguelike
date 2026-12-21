# -*- coding: utf-8 -*-
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import check_ticket_done as C


def main() -> int:
    ready = "**Status:** ready-for-agent\n- [ ] 待做\n未验\n"
    clean = "**Status:** done\n- [x] 已完成\n证据见 Tools/out/x.txt\n"
    unchecked = "**Status:** done\n- [ ] 未做\n"
    caveat = "**Status:** done\n- [x] 已完成\n未验：默认流程未跑。\n"
    assert C.done_ticket_problems(ready) == []
    assert C.done_ticket_problems(clean) == []
    assert any("未勾选" in item for item in C.done_ticket_problems(unchecked))
    assert any("未验词" in item for item in C.done_ticket_problems(caveat))
    hook = (ROOT / ".githooks" / "pre-commit").read_text(encoding="utf-8")
    assert "check_ticket_done.py" in hook
    print("TICKET_DONE_CHECK_TEST failures=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
