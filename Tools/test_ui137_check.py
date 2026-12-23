# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))

import ui137_check as U


def row(card, kind, text, ax, ay, aw, ah, dw=None, dh=None):
    return {
        "card": card, "kind": kind, "text": text,
        "ax": ax, "ay": ay, "aw": aw, "ah": ah,
        "dw": aw if dw is None else dw, "dh": ah if dh is None else dh,
    }


def wrapped_fixture(desc_lines=2):
    rows = [row(-1, "Viewport", "", 0, 0, 2560, 1440, 0, 0)]
    for card in range(3):
        x = 620.0 + card * 404.0
        y = 520.0
        rows.append(row(card, "Card", "", x, y, 380, 320, 0, 0))
        rows.append(row(card, "CardBox", "", x, y, 380, 320, 0, 0))
        rows.append(row(card, "Title", "吸血强化", x + 20, y + 20, 340, 40, 200, 40))
        rows.append(row(card, "Desc", "吸血 +2.0%/级，单次上限 1.0 点，每秒上限 1.0 点", x + 20, y + 70, 340, 26 * desc_lines, 340, 26 * desc_lines))
        rows.append(row(card, "Lv", "已强化 99 次", x + 20, y + 70 + 26 * desc_lines + 8, 340, 24, 140, 24))
        rows.append(row(card, "Button", "", x + 90, y + 260, 200, 44, 0, 0))
        rows.append(row(card, "Pick", "按 1 选择", x + 90, y + 260, 200, 44, 120, 30))
    return rows


def main():
    good = wrapped_fixture()
    failures = []
    if U.layout_problems(good):
        failures.append("wrapped fixture should pass: %s" % U.layout_problems(good))
    old = wrapped_fixture()
    for card in range(3):
        for item in old:
            if item["card"] == card and item["kind"] == "Desc":
                item["dw"] = 610.0
                item["dh"] = 26.0
    problems = U.layout_problems(old)
    if not any("文字渲染宽" in p for p in problems):
        failures.append("old single-line overflow must fail width bound: %s" % problems)
    clipped = wrapped_fixture()
    for item in clipped:
        if item["card"] == 0 and item["kind"] == "Desc":
            item["dh"] = 80.0
            item["ah"] = 52.0
    if not any("文字渲染高" in p for p in U.layout_problems(clipped)):
        failures.append("clipped text height must fail")
    overlap = wrapped_fixture()
    for item in overlap:
        if item["card"] == 1 and item["kind"] == "Lv":
            item["ay"] = 760.0
    if not any("压到按钮" in p for p in U.layout_problems(overlap)):
        failures.append("text over button must fail")
    unequal = wrapped_fixture()
    for item in unequal:
        if item["card"] == 2 and item["kind"] == "Card":
            item["ah"] = 340.0
    if not any("不等高" in p for p in U.layout_problems(unequal)):
        failures.append("unequal card height must fail")
    outside = wrapped_fixture()
    for item in outside:
        if item["card"] == 0 and item["kind"] == "Title":
            item["ax"] = 610.0
    if not any("卡内边界" in p for p in U.layout_problems(outside)):
        failures.append("text outside card content must fail")
    def toast_fixture():
        return [
            {"kind": "Viewport", "text": "", "vis": "Visible", "ax": 0.0, "ay": 0.0, "aw": 1284.0, "ah": 594.0, "dw": 0.0, "dh": 0.0},
            {"kind": "RootCanvas", "text": "", "vis": "Visible", "ax": 7.0, "ay": 137.0, "aw": 1284.0, "ah": 594.0, "dw": 0.0, "dh": 0.0},
            {"kind": "TowerToastBox", "text": "", "vis": "HitTestInvisible", "ax": 527.94, "ay": 150.0, "aw": 242.12, "ah": 39.99, "dw": 440.66, "dh": 72.78},
            {"kind": "TxtTowerToast", "text": "目标塔出现（1/8）", "vis": "HitTestInvisible", "ax": 542.23, "ay": 155.48, "aw": 213.55, "ah": 29.0, "dw": 388.66, "dh": 52.78},
        ]
    if U.toast_layout_problems(toast_fixture()):
        failures.append("toast fixture should pass: %s" % U.toast_layout_problems(toast_fixture()))
    over = toast_fixture()
    over[3]["dw"] = 520.0
    if not any("提示文字渲染宽" in p for p in U.toast_layout_problems(over)):
        failures.append("toast overflowing text width must fail")
    shifted = toast_fixture()
    shifted[2]["ax"] += 24.0
    if not any("未水平居中" in p for p in U.toast_layout_problems(shifted)):
        failures.append("off-centre toast box must fail")
    blocky = toast_fixture()
    blocky[2]["vis"] = "Visible"
    if not any("拦截鼠标" in p for p in U.toast_layout_problems(blocky)):
        failures.append("mouse-blocking toast box must fail")
    tiny = toast_fixture()
    tiny[2]["ah"] = 18.0
    tiny[2]["dh"] = 18.0
    if not any("设计高" in p for p in U.toast_layout_problems(tiny)):
        failures.append("tiny toast box must fail")
    parsed = U.parse_hud_report("kind=TxtTowerToast|ax=1|ay=2|aw=3|ah=4|dw=5|dh=6|vis=HitTestInvisible|text=目标塔出现（1/8）")
    if not parsed or parsed[0]["text"] != "目标塔出现（1/8）" or parsed[0]["vis"] != "HitTestInvisible":
        failures.append("parse_hud_report lost text/vis")
    print("UI137_CHECK_TEST failures=%d" % len(failures))
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
