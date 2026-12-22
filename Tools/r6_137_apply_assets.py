# -*- coding: utf-8 -*-
import json, shutil, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
URL = "http://127.0.0.1:8137/mcp"
import mcp_ue as M
from formal_defaults import CFG_CDO

HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
HUD_ASSET = "/Game/Game/UI/WBP_HUD"
LEVELUP = "/Game/Game/UI/WBP_LevelUp.WBP_LevelUp"
LEVELUP_ASSET = "/Game/Game/UI/WBP_LevelUp"
STRUCT = "/Game/Game/Data/S_HUDView.S_HUDView"
STRUCT_ASSET = "/Game/Game/Data/S_HUDView"
CFG_BP = "/Game/Game/Data/BP_GameConfig.BP_GameConfig"
CFG_ASSET = "/Game/Game/Data/BP_GameConfig"


def call(m, ts, tool, args, timeout=120):
    return M.unwrap(m.call(ts, tool, args, timeout))


def vars_of(m, bp):
    return [str(v) for v in (call(m, M.TS_BP, "list_variables", {"blueprint": {"refPath": bp}}, 120) or [])]


def backup():
    folder = ROOT / "Tools" / "out" / ("r6-137-backup-" + time.strftime("%Y%m%d-%H%M%S"))
    folder.mkdir(parents=True, exist_ok=False)
    for asset in ("Content/Game/UI/WBP_HUD.uasset", "Content/Game/UI/WBP_LevelUp.uasset",
                  "Content/Game/Data/S_HUDView.uasset", "Content/Game/Data/BP_GameConfig.uasset",
                  "Content/Game/Core/BP_GameMode.uasset"):
        shutil.copy2(ROOT / asset, folder / Path(asset).name)
    print("BACKUP", folder, flush=True)


def main():
    m = M.Mcp(url=URL, client_name="r6-137-apply")
    m.initialize()
    if M.is_pie_running(m):
        print("PIE running, refuse"); return 3
    backup()
    if "TowerToastSeconds" not in vars_of(m, CFG_BP):
        call(m, M.TS_BP, "add_variable", {"blueprint": {"refPath": CFG_BP}, "name": "TowerToastSeconds", "type_name": "float"}, 120)
        print("CFG add TowerToastSeconds")
    call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": CFG_BP}, "warnings_as_errors": False}, 300)
    ok = M.set_props(m, {"refPath": CFG_CDO}, {"TowerToastSeconds": 5.0})
    print("CFG set", ok, M.get_props(m, {"refPath": CFG_CDO}, ["TowerToastSeconds"]))

    current = vars_of(m, STRUCT)
    for name, typ in (("MoveSpeedDisplay", "float"), ("TimeRemaining", "float"), ("TowerToastIndex", "int")):
        if name not in current:
            call(m, M.TS_BP, "add_variable", {"blueprint": {"refPath": STRUCT}, "name": name, "type_name": typ}, 120)
            print("STRUCT add", name, typ)
    call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": STRUCT}, "warnings_as_errors": False}, 300)
    print("STRUCT vars", vars_of(m, STRUCT)[-6:])
    print("STRUCT defaults", M.get_props(m, {"refPath": "/Game/Game/Data/S_HUDView.Default__S_HUDView_C"}, ["MoveSpeedDisplay", "TimeRemaining", "TowerToastIndex"]))

    widgets = call(m, M.TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD}}, 120) or {}
    toast = next((w for w in widgets.get("widgets") or [] if w.get("widgetName") == "TxtTowerToast"), None)
    if toast is None:
        res = call(m, M.TS_UMG, "AddWidget", {"widgetBlueprint": {"refPath": HUD}, "widgetClass": {"refPath": "/Script/UMG.TextBlock"},
                                                "widgetDisplayName": "TxtTowerToast", "parentWidget": {"refPath": HUD + ":WidgetTree.RootCanvas"}, "childIndex": -1}, 120)
        print("ADD WIDGET", json.dumps(res, ensure_ascii=False)[:500])
        widgets = call(m, M.TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD}}, 120) or {}
        toast = next((w for w in widgets.get("widgets") or [] if w.get("widgetName") == "TxtTowerToast"), None)
    print("TOAST", json.dumps(toast, ensure_ascii=False)[:600])
    if toast is None:
        print("FAIL no TxtTowerToast"); return 1
    wpath = (toast.get("widget") or {}).get("refPath") or (HUD + ":WidgetTree.TxtTowerToast")
    if not toast.get("bIsVariable"):
        call(m, M.TS_UMG, "ToggleWidgetAsVariable", {"widgetBlueprint": {"refPath": HUD}, "widget": {"refPath": wpath}, "bIsVariable": True}, 120)
        print("TOGGLE var")
    cur = M.get_props(m, {"refPath": wpath}, ["visibility", "justification", "font", "text", "horizontalAlignment"])
    print("TOAST props before", json.dumps(cur, ensure_ascii=False)[:500])
    font = dict(cur.get("font") or {})
    font["size"] = 24
    vals = {"visibility": "HitTestInvisible", "justification": "Center", "text": "", "font": font}
    print("TOAST set", M.set_props(m, {"refPath": wpath}, vals))
    print("TOAST props after", json.dumps(M.get_props(m, {"refPath": wpath}, ["visibility", "justification", "font", "text"]), ensure_ascii=False)[:500])
    slot = toast.get("slot") or {}
    slot_path = slot.get("refPath") if isinstance(slot, dict) else None
    print("SLOT", slot_path)
    if slot_path:
        layout = {"anchors": {"minimum": {"x": 0.5, "y": 0.0}, "maximum": {"x": 0.5, "y": 0.0}},
                  "alignment": {"x": 0.5, "y": 0.0},
                  "offsets": {"left": 0.0, "top": 24.0, "right": 0.0, "bottom": 0.0}}
        ok = M.set_props(m, {"refPath": slot_path}, {"layoutData": layout, "bAutoSize": True, "zOrder": 10})
        print("SLOT set", ok, json.dumps(M.get_props(m, {"refPath": slot_path}, ["layoutData", "bAutoSize", "zOrder"]), ensure_ascii=False)[:600])

    for bp in (HUD, LEVELUP, STRUCT, CFG_BP):
        call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 300)
    saved = M.save_assets(m, [HUD_ASSET, LEVELUP_ASSET, STRUCT_ASSET, CFG_ASSET])
    print("SAVED", saved)
    print("DIRTY", {a: M.is_dirty(m, a) for a in (HUD_ASSET, LEVELUP_ASSET, STRUCT_ASSET, CFG_ASSET)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
