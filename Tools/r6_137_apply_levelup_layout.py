# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M
URL = "http://127.0.0.1:8137/mcp"
LEVELUP = "/Game/Game/UI/WBP_LevelUp.WBP_LevelUp"
BASE = LEVELUP + ":WidgetTree."


def main():
    m = M.Mcp(url=URL, client_name="r6-137-levelup"); m.initialize()
    if M.is_pie_running(m):
        print("PIE running"); return 3
    ok = True
    for i in range(3):
        ok &= M.set_props(m, {"refPath": BASE + "Card%dSize" % i}, {"heightOverride": 0.0})
        ok &= M.set_props(m, {"refPath": BASE + "HBoxCards.HorizontalBoxSlot_%d" % i}, {"verticalAlignment": "VAlign_Fill"})
        ok &= M.set_props(m, {"refPath": BASE + "Card%dBox" % i}, {"verticalAlignment": "VAlign_Fill"})
        for kind in ("Title", "Desc", "Lv"):
            ok &= M.set_props(m, {"refPath": BASE + "TxtOpt%d%s" % (i, kind)}, {"autoWrapText": True})
        ok &= M.set_props(m, {"refPath": BASE + "Card%d.VerticalBoxSlot_3" % i}, {"size": {"value": 1.0, "sizeRule": "Fill"}})
    print("LAYOUT set ok", ok)
    for i in range(3):
        print(i, M.get_props(m, {"refPath": BASE + "Card%dSize" % i}, ["heightOverride", "widthOverride"]),
              M.get_props(m, {"refPath": BASE + "HBoxCards.HorizontalBoxSlot_%d" % i}, ["verticalAlignment"]).get("verticalAlignment"),
              M.get_props(m, {"refPath": BASE + "Card%dBox" % i}, ["verticalAlignment"]).get("verticalAlignment"),
              M.get_props(m, {"refPath": BASE + "TxtOpt%dDesc" % i}, ["autoWrapText"]).get("autoWrapText"),
              M.get_props(m, {"refPath": BASE + "Card%d.VerticalBoxSlot_3" % i}, ["size"]))
    M.unwrap(m.call(M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": LEVELUP}, "warnings_as_errors": False}, 300))
    print("SAVED", M.save_assets(m, ["/Game/Game/UI/WBP_LevelUp"]), M.is_dirty(m, "/Game/Game/UI/WBP_LevelUp"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
