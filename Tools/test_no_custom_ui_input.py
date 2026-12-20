# -*- coding: utf-8 -*-
from __future__ import annotations

from check_no_custom_ui_input import scan_text


def main():
    forbidden = [
        "Show" + "Window",
        "Post" + "MessageW",
        "Send" + "Input",
        "ctypes.windll." + "user32",
        "py" + "autogui",
    ]
    failures = 0
    for token in forbidden:
        if not scan_text("value = " + token):
            print("FAIL not detected:", token)
            failures += 1
    clean = "SetKeyboardFocus(Widget)\nWriteGraphDsl(plan)\n"
    if scan_text(clean):
        print("FAIL clean sample matched")
        failures += 1
    print("NO_CUSTOM_UI_INPUT_TEST failures=%d" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
