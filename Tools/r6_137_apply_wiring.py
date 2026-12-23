# -*- coding: utf-8 -*-
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M
URL = "http://127.0.0.1:8137/mcp"
HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"


def call(m, ts, tool, args, timeout=120):
    return M.unwrap(m.call(ts, tool, args, timeout))


def infos(m, graph):
    nodes = call(m, M.TS_BP, "find_nodes", {"graph": {"refPath": graph}, "title": "", "entry_points_only": False}, 300) or []
    refs = [{"refPath": n.get("refPath")} for n in nodes if isinstance(n, dict) and n.get("refPath")]
    got = call(m, M.TS_BP, "get_node_infos", {"nodes": refs}, 600) or []
    return {str((i.get("node") or {}).get("refPath") or ""): i for i in got if isinstance(i, dict)}


def pin_desc(pin):
    pid = pin.get("pin_id") or {}
    return {"node": {"refPath": str((pid.get("node") or {}).get("refPath") or "")},
            "direction": str(pid.get("direction") or ""), "index_id": int(pid.get("index_id"))}


def pin(by, ref, name, direction):
    for p in by.get(ref, {}).get(direction + "_pins") or []:
        if p.get("name") == name:
            return p
    return None


def connect(m, by, out_ref, out_name, in_ref, in_name):
    o = pin(by, out_ref, out_name, "output")
    i = pin(by, in_ref, in_name, "input")
    if not o or not i:
        raise RuntimeError("pin missing %s.%s -> %s.%s (%s)" % (out_ref.rsplit(".", 1)[-1], out_name, in_ref.rsplit(".", 1)[-1], in_name, [p.get("name") for p in (by.get(in_ref, {}).get("input_pins") or [])]))
    call(m, M.TS_BP, "connect_pins", {"output_pin": pin_desc(o), "input_pin": pin_desc(i)}, 120)
    print("connect", out_ref.rsplit(".", 1)[-1], out_name, "->", in_ref.rsplit(".", 1)[-1], in_name)


def disconnect(m, by, out_ref, out_name, in_ref, in_name):
    o = pin(by, out_ref, out_name, "output")
    i = pin(by, in_ref, in_name, "input")
    if not o or not i:
        return
    call(m, M.TS_BP, "break_pins", {"output_pin": pin_desc(o), "input_pin": pin_desc(i)}, 120)
    print("break", out_ref.rsplit(".", 1)[-1], out_name, "->", in_ref.rsplit(".", 1)[-1], in_name)


def main():
    m = M.Mcp(url=URL, client_name="r6-137-wire"); m.initialize()
    if M.is_pie_running(m):
        print("PIE running"); return 3
    hud_graph = HUD + ":ApplyHUDView"
    by = infos(m, hud_graph)
    by_name = {ref.rsplit(".", 1)[-1]: ref for ref in by}
    entry = by_name["K2Node_FunctionEntry_0"]
    # remove accidental extra FillHUDShowValues node in HUD graph
    extra = by_name.get("K2Node_CallFunction_40")
    if extra and str(by[extra].get("type_id")) == "BigFish|Run|FillHUDShowValues":
        call(m, M.TS_BP, "delete_node", {"node": {"refPath": extra}}, 120)
        print("deleted extra FillHUDShowValues in HUD")
        by = infos(m, hud_graph)
        by_name = {ref.rsplit(".", 1)[-1]: ref for ref in by}
        entry = by_name["K2Node_FunctionEntry_0"]
    speed_get = by_name["K2Node_VariableGet_48"]
    time_get = by_name["K2Node_VariableGet_49"]
    toastidx_get = by_name["K2Node_VariableGet_50"]
    toast_fmt = by_name["K2Node_CallFunction_38"]
    toast_set = by_name["K2Node_CallFunction_39"]
    for g in (speed_get, time_get, toastidx_get):
        if not (pin(by, g, "self", "input") or {}).get("connected_pins"):
            connect(m, by, entry, "View", g, "self")
    # TxtSpeed ToText Value <- GetMoveSpeedDisplay
    totxt_speed = by_name["K2Node_CallFunction_14"]
    disconnect(m, by, by_name["K2Node_VariableGet_17"], "MoveSpeed", totxt_speed, "Value")
    connect(m, by, speed_get, "MoveSpeedDisplay", totxt_speed, "Value")
    # FormatRunTime Seconds <- TimeRemaining
    fmt_time = by_name["K2Node_CallFunction_22"]
    disconnect(m, by, by_name["K2Node_VariableGet_3"], "Elapsed", fmt_time, "Seconds")
    connect(m, by, time_get, "TimeRemaining", fmt_time, "Seconds")
    # Toast formatter inputs
    connect(m, by, toastidx_get, "TowerToastIndex", toast_fmt, "Index")
    connect(m, by, by_name["K2Node_VariableGet_168"], "TowerTotal", toast_fmt, "Total")
    # TxtTowerToast getter node
    toast_getter = next((ref for ref, i in by.items() if "GetTxtTowerToast" in str(i.get("type_id") or "")), "")
    if not toast_getter:
        res = call(m, M.TS_BP, "create_node", {"graph": {"refPath": hud_graph}, "type_id": "Variables|WBP_HUD|GetTxtTowerToast", "pos": {"x": 4400, "y": 900}}, 120)
        toast_getter = M.ref_path(res)
        print("created GetTxtTowerToast", toast_getter)
        by = infos(m, hud_graph)
    connect(m, by, toast_getter, "TxtTowerToast", toast_set, "self")
    connect(m, by, toast_fmt, "ReturnValue", toast_set, "InText")
    # insert toast SetText after TxtTower SetText
    tower_set = by_name["K2Node_CallFunction_105"]
    tower_next = (pin(by, tower_set, "then", "output") or {}).get("connected_pins") or []
    if tower_next:
        nxt = str((tower_next[0].get("node") or {}).get("refPath") or "")
        nxt_name = None
        # find input pin name on successor connected from tower_set then (always 'execute')
        nxt_name = "execute"
        disconnect(m, by, tower_set, "then", nxt, nxt_name)
        connect(m, by, tower_set, "then", toast_set, "execute")
        connect(m, by, toast_set, "then", nxt, nxt_name)
    else:
        connect(m, by, tower_set, "then", toast_set, "execute")
    call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": HUD}, "warnings_as_errors": False}, 300)

    gm_graph = GM + ":BuildHUDView"
    gmby = infos(m, gm_graph)
    gmnames = {ref.rsplit(".", 1)[-1]: ref for ref in gmby}
    fill_refs = [ref for ref, i in gmby.items() if str(i.get("type_id")) == "BigFish|Run|FillHUDShowValues"]
    for anchor in ("K2Node_VariableSet_84", "K2Node_VariableSet_86"):
        nxt = (pin(gmby, gmnames[anchor], "then", "output") or {}).get("connected_pins") or []
        if not nxt:
            print("no successor", anchor); continue
        nxt_ref = str((nxt[0].get("node") or {}).get("refPath") or "")
        if any(str(gmby.get(f, {}).get("node", {}).get("refPath", "")).endswith("FillHUDShowValues") for f in []):
            pass
        # already inserted?
        already = any(ref == nxt_ref for ref in fill_refs)
        if already:
            print(anchor, "already has FillHUDShowValues"); continue
        res = call(m, M.TS_BP, "create_node", {"graph": {"refPath": gm_graph}, "type_id": "BigFish|Run|FillHUDShowValues", "pos": {"x": 3800, "y": 200}}, 120)
        new_ref = M.ref_path(res)
        print("created GM fill", new_ref)
        gmby = infos(m, gm_graph)
        disconnect(m, gmby, gmnames[anchor], "then", nxt_ref, "execute")
        connect(m, gmby, gmnames[anchor], "then", new_ref, "execute")
        connect(m, gmby, new_ref, "then", nxt_ref, "execute")
    call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": GM}, "warnings_as_errors": False}, 300)
    saved = M.save_assets(m, ["/Game/Game/UI/WBP_HUD", "/Game/Game/Core/BP_GameMode"])
    print("SAVED", saved, M.is_dirty(m, "/Game/Game/UI/WBP_HUD"), M.is_dirty(m, "/Game/Game/Core/BP_GameMode"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
