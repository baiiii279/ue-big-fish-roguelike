# -*- coding: utf-8 -*-
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M
URL = "http://127.0.0.1:8137/mcp"
HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
GRAPH = HUD + ":ApplyHUDView"


def call(m, ts, tool, args, timeout=120):
    return M.unwrap(m.call(ts, tool, args, timeout))


def infos(m):
    nodes = call(m, M.TS_BP, "find_nodes", {"graph": {"refPath": GRAPH}, "title": "", "entry_points_only": False}, 300) or []
    refs = [{"refPath": n.get("refPath")} for n in nodes if isinstance(n, dict) and n.get("refPath")]
    got = call(m, M.TS_BP, "get_node_infos", {"nodes": refs}, 600) or []
    return {str((i.get("node") or {}).get("refPath") or ""): i for i in got if isinstance(i, dict)}


def pin(by, ref, name, direction):
    for p in by.get(ref, {}).get(direction + "_pins") or []:
        if p.get("name") == name:
            return p
    return None


def desc(p):
    pid = p.get("pin_id") or {}
    return {"node": {"refPath": str((pid.get("node") or {}).get("refPath") or "")}, "direction": str(pid.get("direction") or ""), "index_id": int(pid.get("index_id"))}


def link(m, by, out_ref, out_name, in_ref, in_name, on=True):
    o = pin(by, out_ref, out_name, "output"); i = pin(by, in_ref, in_name, "input")
    if not o or not i:
        raise RuntimeError("missing pins %s.%s -> %s.%s" % (out_ref, out_name, in_ref, in_name))
    call(m, M.TS_BP, "connect_pins" if on else "break_pins", {"output_pin": desc(o), "input_pin": desc(i)}, 120)


def nxt(by, ref, out_name):
    outs = pin(by, ref, out_name, "output")
    cons = (outs or {}).get("connected_pins") or []
    return str((cons[0].get("node") or {}).get("refPath") or "") if cons else ""


def main():
    m = M.Mcp(url=URL, client_name="r6-137-move"); m.initialize()
    by = infos(m)
    names = {r.rsplit(".", 1)[-1]: r for r in by}
    toast = names["K2Node_CallFunction_39"]
    tower = names["K2Node_CallFunction_105"]
    speed = names["K2Node_CallFunction_17"]
    # move toast to after TxtSpeed SetText
    speed_next = nxt(by, speed, "then")
    tower_next = nxt(by, tower, "then")
    print("toast", toast.rsplit(".", 1)[-1], "tower_next", tower_next.rsplit(".", 1)[-1], "speed_next", speed_next.rsplit(".", 1)[-1])
    if tower_next == toast:
        link(m, by, tower, "then", toast, "execute", on=False)
        link(m, by, tower, "then", speed_next if False else names["K2Node_CallFunction_5"], "execute", on=True)
    if speed_next != toast:
        link(m, by, speed, "then", speed_next, "execute", on=False)
        link(m, by, speed, "then", toast, "execute", on=True)
        link(m, by, toast, "then", speed_next, "execute", on=True)
    call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": HUD}, "warnings_as_errors": False}, 300)
    print("SAVED", M.save_assets(m, ["/Game/Game/UI/WBP_HUD"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
