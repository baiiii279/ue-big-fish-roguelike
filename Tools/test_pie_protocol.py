# -*- coding: utf-8 -*-
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue


class FakeMcp:
    def __init__(self):
        self.calls = []

    def call(self, toolset, tool, args=None, timeout=0):
        self.calls.append((toolset, tool, args))
        return None


def main() -> int:
    assert mcp_ue.PIE_PLAY_MODE == "PlayMode_InViewPort"
    fake = FakeMcp()
    mcp_ue.start_pie(fake)
    assert fake.calls[0][1] == "StartPIE"
    assert fake.calls[0][2]["options"]["playMode"] == mcp_ue.PIE_PLAY_MODE
    fake2 = FakeMcp()
    try:
        mcp_ue.start_pie(fake2, "PlayMode_InEditorFloating")
    except ValueError:
        pass
    else:
        raise AssertionError("floating PIE should be rejected")
    assert not fake2.calls
    doc = (ROOT / "Tools" / "UE_BACKGROUND.md").read_text(encoding="utf-8")
    for token in ("PlayMode_InViewPort", "PackageRestoreData.json", "PressKey", "Snapshot"):
        assert token in doc, token
    print("PIE_PROTOCOL_TEST failures=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
