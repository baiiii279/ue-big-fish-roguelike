# -*- coding: utf-8 -*-
import copy, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M
URL = "http://127.0.0.1:8142/mcp"
HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
LU = "/Game/Game/UI/WBP_LevelUp.WBP_LevelUp"
EB = "/Game/Game/UI/WBP_EnemyHPBar.WBP_EnemyHPBar"
TB = "/Game/Game/UI/WBP_TowerHPBar.WBP_TowerHPBar"

def call(m, ts, tool, args, timeout=180):
    return M.unwrap(m.call(ts, tool, args, timeout))

def widgets(m, bp):
    got = call(m, M.TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": bp}}, 180) or {}
    return (got.get("widgets") if isinstance(got, dict) else got) or []

def wref(name):
    return {"refPath": bp_global + ":WidgetTree." + name}

def main():
    global bp_global
    m = M.Mcp(url=URL, client_name="r6-142-apply-ui"); m.initialize(60)
    if M.is_pie_running(m): print("PIE RUNNING abort"); return 3
    # ---- tower hp bar widget ----
    exists = call(m, M.TS_ASSET, "exists", {"path": "/Game/Game/UI/WBP_TowerHPBar"}, 60)
    if not exists:
        dup = call(m, M.TS_ASSET, "duplicate", {"path": "/Game/Game/UI/WBP_EnemyHPBar", "new_path": "/Game/Game/UI/WBP_TowerHPBar"}, 120)
        print("DUP", json.dumps(dup, ensure_ascii=False)[:200])
        time.sleep(0.5)
    ws = widgets(m, TB)
    print("TB widgets", [(w.get("widgetName"), (w.get("parent") or {}).get("refPath","").rsplit(".",1)[-1] if isinstance(w.get("parent"), dict) else w.get("parent")) for w in ws])
    if not any(w.get("widgetName") == "TowerHPOverlay" for w in ws):
        bar = next(w for w in ws if w.get("widgetName") == "BarHP")
        res = call(m, M.TS_UMG, "WrapWidgets", {"widgetBlueprint": {"refPath": TB}, "widgets": [bar["widget"]], "wrapperClass": {"refPath": "/Script/UMG.Overlay"}}, 120)
        print("WRAP", json.dumps(res, ensure_ascii=False)[:500])
        time.sleep(0.3)
        ws = widgets(m, TB)
        overlay = next(w for w in ws if str((w.get("widgetClassPath") or {}).get("refPath")) == "/Script/UMG.Overlay")
        oref = overlay["widget"]["refPath"]
        try:
            call(m, M.TS_UMG, "RenameWidget", {"widgetBlueprint": {"refPath": TB}, "widget": {"refPath": oref}, "newDisplayName": "TowerHPOverlay"}, 60)
        except Exception as e: print("rename warn", str(e)[:100])
        ws = widgets(m, TB)
        overlay = next(w for w in ws if str((w.get("widgetClassPath") or {}).get("refPath")) == "/Script/UMG.Overlay")
        oref = overlay["widget"]["refPath"]
        res = call(m, M.TS_UMG, "AddWidget", {"widgetBlueprint": {"refPath": TB}, "widgetClass": {"refPath": "/Script/UMG.TextBlock"}, "widgetDisplayName": "TxtHP", "parentWidget": {"refPath": oref}, "childIndex": -1}, 120)
        print("ADD TxtHP", json.dumps(res, ensure_ascii=False)[:400])
        time.sleep(0.3)
        ws = widgets(m, TB)
    byname = {w.get("widgetName"): w for w in ws}
    tref = byname["TxtHP"]["widget"]["refPath"]
    ts = (byname["TxtHP"].get("slot") or {}).get("refPath")
    barref = byname["BarHP"]["widget"]["refPath"]
    bs = (byname["BarHP"].get("slot") or {}).get("refPath")
    print("TREF", tref, "slot", ts, "bar", barref, "slot", bs)
    font = (M.get_props(m, {"refPath": tref}, ["font"]).get("font") or {})
    font["size"] = 20
    font["typefaceFontName"] = "Bold"
    ok = M.set_props(m, {"refPath": tref}, {"text": "50/50", "justification": "Center", "font": font,
        "colorAndOpacity": {"specifiedColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}, "colorUseRule": "UseColor_Specified"},
        "visibility": "HitTestInvisible", "autoWrapText": False, "shadowOffset": {"x": 1.0, "y": 1.0},
        "shadowColorAndOpacity": {"r": 0.0, "g": 0.0, "b": 0.0, "a": 0.85}})
    print("TxtHP props set", ok)
    for sp, vals in ((ts, {"horizontalAlignment": "HAlign_Center", "verticalAlignment": "VAlign_Center"}), (bs, {"horizontalAlignment": "HAlign_Fill", "verticalAlignment": "VAlign_Fill"})):
        if sp:
            print("SLOT", sp.rsplit(".",1)[-1], M.set_props(m, {"refPath": sp}, vals))
    print("Bar fill", M.set_props(m, {"refPath": barref}, {"FillColorAndOpacity": {"r": 1.0, "g": 0.42, "b": 0.24, "a": 1.0}, "percent": 0.5}))
    call(m, M.TS_UMG, "CompileWidgetBlueprint", {"widgetBlueprint": {"refPath": TB}}, 180)
    # ---- HUD toast box ----
    ws = widgets(m, HUD)
    byname = {w.get("widgetName"): w for w in ws}
    toast = byname["TxtTowerToast"]
    if "TowerToastBox" not in byname:
        old_slot = toast["slot"]["refPath"]
        old_layout = M.get_props(m, {"refPath": old_slot}, ["layoutData", "zOrder"])
        print("OLD TOAST SLOT", json.dumps(old_layout, ensure_ascii=False)[:500])
        res = call(m, M.TS_UMG, "AddWidget", {"widgetBlueprint": {"refPath": HUD}, "widgetClass": {"refPath": "/Script/UMG.Border"}, "widgetDisplayName": "TowerToastBox", "parentWidget": {"refPath": HUD + ":WidgetTree.RootCanvas"}, "childIndex": -1}, 120)
        print("ADD BOX", json.dumps(res, ensure_ascii=False)[:500])
        time.sleep(0.3)
        ws = widgets(m, HUD); byname = {w.get("widgetName"): w for w in ws}
        box = byname["TowerToastBox"]
        boxref = box["widget"]["refPath"]
        res = call(m, M.TS_UMG, "MoveWidget", {"widgetBlueprint": {"refPath": HUD}, "widget": toast["widget"], "newParent": {"refPath": boxref}, "childIndex": -1}, 120)
        print("MOVE TOAST", json.dumps(res, ensure_ascii=False)[:500])
        time.sleep(0.3)
        ws = widgets(m, HUD); byname = {w.get("widgetName"): w for w in ws}
        box = byname["TowerToastBox"]; toast = byname["TxtTowerToast"]
        boxslot = (box.get("slot") or {}).get("refPath")
        if boxslot:
            print("BOXSLOT set", M.set_props(m, {"refPath": boxslot}, {"layoutData": old_layout.get("layoutData"), "bAutoSize": True, "zOrder": 10}))
            print("BOXSLOT", json.dumps(M.get_props(m, {"refPath": boxslot}, ["layoutData", "bAutoSize", "zOrder"]), ensure_ascii=False)[:500])
        else:
            print("NO boxslot", json.dumps(box, ensure_ascii=False)[:400])
    else:
        toast = byname["TxtTowerToast"]; box = byname["TowerToastBox"]
    boxref = box["widget"]["refPath"]
    cardbg = M.get_props(m, {"refPath": LU + ":WidgetTree.Card0Box"}, ["background"]).get("background")
    bg = copy.deepcopy(cardbg)
    bg["drawAs"] = "RoundedBox"
    bg.setdefault("outlineSettings", {})
    bg["outlineSettings"]["cornerRadii"] = {"x": 14.0, "y": 14.0, "z": 14.0, "w": 14.0}
    bg["outlineSettings"]["color"] = {"specifiedColor": {"r": 0.95, "g": 0.74, "b": 0.38, "a": 0.75}, "colorUseRule": "UseColor_Specified"}
    bg["outlineSettings"]["width"] = 1.5
    bg["outlineSettings"]["roundingType"] = "FixedRadius"
    print("BOX props", M.set_props(m, {"refPath": boxref}, {"background": bg, "brushColor": {"r": 0.0392, "g": 0.0588, "b": 0.0902, "a": 0.9},
        "padding": {"left": 26.0, "top": 10.0, "right": 26.0, "bottom": 10.0}, "visibility": "HitTestInvisible",
        "contentColorAndOpacity": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}}))
    tref = toast["widget"]["refPath"]
    tslot = toast.get("slot") or {}
    print("TOAST new slot", json.dumps(tslot, ensure_ascii=False)[:300])
    if isinstance(tslot, dict) and tslot.get("refPath"):
        print("TSLOT props", M.set_props(m, {"refPath": tslot["refPath"]}, {"horizontalAlignment": "HAlign_Center", "verticalAlignment": "VAlign_Center", "padding": {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}}))
    font = (M.get_props(m, {"refPath": tref}, ["font"]).get("font") or {})
    font["size"] = 34
    font["typefaceFontName"] = "Bold"
    print("TOAST props", M.set_props(m, {"refPath": tref}, {"font": font, "justification": "Center", "visibility": "HitTestInvisible",
        "colorAndOpacity": {"specifiedColor": {"r": 1.0, "g": 0.93, "b": 0.76, "a": 1.0}, "colorUseRule": "UseColor_Specified"}, "autoWrapText": False}))
    call(m, M.TS_UMG, "CompileWidgetBlueprint", {"widgetBlueprint": {"refPath": HUD}}, 180)
    saved = M.save_assets(m, ["/Game/Game/UI/WBP_HUD", "/Game/Game/UI/WBP_TowerHPBar"])
    print("SAVED", saved, M.is_dirty(m, "/Game/Game/UI/WBP_HUD"), M.is_dirty(m, "/Game/Game/UI/WBP_TowerHPBar"))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())