# -*- coding: utf-8 -*-
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M
URL = "http://127.0.0.1:8142/mcp"
PLAYER = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
GEM = "/Game/Game/Pickups/BP_XPGem.BP_XPGem"

def call(m, ts, tool, args, timeout=180):
    return M.unwrap(m.call(ts, tool, args, timeout))

def infos(m, bp, graph):
    nodes = call(m, M.TS_BP, "find_nodes", {"graph": {"refPath": bp + ":" + graph}, "title": "", "entry_points_only": False}, 300) or []
    refs = [n.get("refPath") for n in nodes if isinstance(n, dict) and n.get("refPath")]
    got = call(m, M.TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900) or []
    return [i for i in got if isinstance(i, dict)]

def pin(info, name, direction):
    key = "output_pins" if direction == "output" else "input_pins"
    for p in info.get(key) or []:
        if str(p.get("name")) == name:
            return p
    return None

def desc(ref, pininfo, direction):
    return {"node": {"refPath": ref}, "direction": direction, "index_id": int((pininfo.get("pin_id") or {}).get("index_id"))}

def connect(m, src_ref, src_info, src_name, dst_ref, dst_info, dst_name):
    op = pin(src_info, src_name, "output"); ip = pin(dst_info, dst_name, "input")
    if not op or not ip: raise RuntimeError("no pins %s.%s -> %s.%s" % (src_ref, src_name, dst_ref, dst_name))
    call(m, M.TS_BP, "connect_pins", {"output_pin": desc(src_ref, op, "EGPD_Output"), "input_pin": desc(dst_ref, ip, "EGPD_Input")}, 120)

def break_pin(m, src_ref, src_info, src_name, dst_ref, dst_info, dst_name):
    op = pin(src_info, src_name, "output"); ip = pin(dst_info, dst_name, "input")
    if not op or not ip: return
    call(m, M.TS_BP, "break_pins", {"output_pin": desc(src_ref, op, "EGPD_Output"), "input_pin": desc(dst_ref, ip, "EGPD_Input")}, 120)

def create(m, graph_ref, type_id, x, y):
    got = call(m, M.TS_BP, "create_node", {"graph": {"refPath": graph_ref}, "type_id": type_id, "pos": {"x": x, "y": y}}, 120)
    ref = M.ref_path(got)
    if not ref: raise RuntimeError("create_node failed %s %r" % (type_id, got))
    return ref

def set_pin_value(m, node_ref, info, name, value):
    p = pin(info, name, "input")
    if p is None: raise RuntimeError("no input pin %s on %s" % (name, node_ref))
    got = call(m, M.TS_BP, "set_pin_value", {"pin": desc(node_ref, p, "EGPD_Input"), "value": value}, 120)
    print("SET_PIN", node_ref.rsplit(".", 1)[-1], name, value, got)

def fix_graph(m, graph):
    bp, gname = PLAYER, graph
    inf = infos(m, bp, gname)
    by = {M.ref_path(i.get("node")): i for i in inf}
    if any(str(i.get("type_id")) == "Math|Rotator|CombineRotators" for i in inf) and sum(1 for i in inf if str(i.get("type_id")) == "Math|Rotator|CombineRotators") > (1 if gname == "UpdateRunAnim" else 2):
        print("GRAPH already patched", gname); return 0
    targets = []
    for ref, i in by.items():
        if str(i.get("type_id")) != "Transformation|SetWorldRotation": continue
        selfp = pin(i, "self", "input"); nr = pin(i, "NewRotation", "input")
        selfsrc = (selfp or {}).get("connected_pins") or []
        if not selfsrc or not any("GetBodyMesh" in str((c.get("node") or {}).get("type_id") or "") for c in selfsrc):
            self_ref = str((selfsrc[0].get("node") or {}).get("refPath")) if selfsrc else ""
            if "GetBodyMesh" not in str((by.get(self_ref) or {}).get("type_id") or ""): continue
        nrs = ((nr or {}).get("connected_pins") or [])
        if not nrs: continue
        src = str((nrs[0].get("node") or {}).get("refPath") or "")
        src_info = by.get(src)
        if not src_info or str(src_info.get("type_id")) != "Math|Rotator|CombineRotators": continue
        targets.append((ref, i, src, src_info))
    print("GRAPH", gname, "targets", [t[0].rsplit(".", 1)[-1] for t in targets])
    n = 0
    for setref, setinfo, combref, combin in targets:
        base_x = 4000 + n * 400; base_y = 1800
        make = create(m, bp + ":" + gname, "Math|Rotator|MakeRotator", base_x, base_y)
        mi = {M.ref_path(i.get("node")): i for i in infos(m, bp, gname)}[make]
        set_pin_value(m, make, mi, "Yaw", "90.0")
        mi = {M.ref_path(i.get("node")): i for i in infos(m, bp, gname)}[make]
        comb2 = create(m, bp + ":" + gname, "Math|Rotator|CombineRotators", base_x + 220, base_y)
        by2 = {M.ref_path(i.get("node")): i for i in infos(m, bp, gname)}
        ci = by2[comb2]; mi = by2[make]; si = by2[setref]; oi = by2[combref]
        connect(m, make, mi, "ReturnValue", comb2, ci, "A")
        connect(m, combref, oi, "ReturnValue", comb2, ci, "B")
        break_pin(m, combref, oi, "ReturnValue", setref, si, "NewRotation") if False else None
        connect(m, comb2, ci, "ReturnValue", setref, si, "NewRotation")
        print("PATCHED", setref.rsplit(".", 1)[-1], "offset yaw from", make.rsplit(".", 1)[-1])
        n += 1
    return n

def fix_xp(m):
    inf = infos(m, GEM, "EventGraph")
    by = {M.ref_path(i.get("node")): i for i in inf}
    if any(str(i.get("type_id")) == "Transformation|GetHorizontalDistanceTo" for i in inf):
        print("XP already patched"); return 0
    old = [(r, i) for r, i in by.items() if str(i.get("type_id")) == "Transformation|GetDistanceTo"]
    if len(old) != 1: raise RuntimeError("expected one GetDistanceTo, got %d" % len(old))
    oref, oi = old[0]
    op = pin(oi, "OtherActor", "input"); oo = pin(oi, "ReturnValue", "output")
    srcs = op.get("connected_pins") or []; dsts = oo.get("connected_pins") or []
    print("XP old connections", [(str((c.get("node") or {}).get("refPath", "")).rsplit(".", 1)[-1], c.get("index_id")) for c in srcs], [(str((c.get("node") or {}).get("refPath", "")).rsplit(".", 1)[-1], c.get("index_id")) for c in dsts])
    new = create(m, GEM + ":EventGraph", "Transformation|GetHorizontalDistanceTo", 5200, 2400)
    by2 = {M.ref_path(i.get("node")): i for i in infos(m, GEM, "EventGraph")}
    ni = by2[new]
    # connect input from original source
    for c in srcs:
        sref = str((c.get("node") or {}).get("refPath") or ""); sinfo = by2.get(sref)
        if not sinfo: continue
        for pinfo in sinfo.get("output_pins") or []:
            if pinfo.get("pin_id", {}).get("index_id") == c.get("index_id"):
                connect(m, sref, sinfo, str(pinfo.get("name")), new, ni, "OtherActor")
    for c in dsts:
        dref = str((c.get("node") or {}).get("refPath") or ""); dinfo = by2.get(dref)
        if not dinfo: continue
        for pinfo in dinfo.get("input_pins") or []:
            if pinfo.get("pin_id", {}).get("index_id") == c.get("index_id"):
                connect(m, new, ni, "ReturnValue", dref, dinfo, str(pinfo.get("name")))
                print("XP rewire ->", dref.rsplit(".", 1)[-1], pinfo.get("name"))
    call(m, M.TS_BP, "delete_node", {"node": {"refPath": oref}}, 120)
    print("deleted old GetDistanceTo", oref.rsplit(".", 1)[-1])
    return 1

def main():
    m = M.Mcp(url=URL, client_name="r6-142-apply"); m.initialize(60)
    if M.is_pie_running(m): print("PIE RUNNING, abort"); return 3
    n = 0
    n += fix_graph(m, "UpdateRunAnim")
    n += fix_graph(m, "UpdateIdleAnim")
    n += fix_xp(m)
    # gem mesh sits on ground (sphere radius 18 -> z=18)
    gp = "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C:GemMesh_GEN_VARIABLE"
    ok = M.set_props(m, {"refPath": gp}, {"RelativeLocation": {"x": 0.0, "y": 0.0, "z": 18.0}})
    print("GEM MESH z set", ok, M.get_props(m, {"refPath": gp}, ["RelativeLocation", "relativeLocation"]))
    for bp in (PLAYER, GEM):
        call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 300)
    saved = M.save_assets(m, ["/Game/Game/Player/BP_PlayerCharacter", "/Game/Game/Pickups/BP_XPGem"])
    print("SAVED", saved, M.is_dirty(m, "/Game/Game/Player/BP_PlayerCharacter"), M.is_dirty(m, "/Game/Game/Pickups/BP_XPGem"))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())