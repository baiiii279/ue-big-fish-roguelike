# -*- coding: utf-8 -*-
import sys, hashlib, json
sys.path.insert(0, "Tools")
import mcp_ue

GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"
UIF = "/Game/Game/UI/AC_UIFlow.AC_UIFlow"
ASSET = "Content/Game/Core/BP_GameMode.uasset"


def main():
    m = mcp_ue.Mcp(client_name="check-upgrade-wiring")
    m.initialize()

    def cal(tool, args, t=300):
        try:
            return mcp_ue.unwrap(m.call(mcp_ue.TS_BP, tool, args, t))
        except Exception as e:
            return "ERR " + str(e).splitlines()[0][:300]

    def leaf(ref):
        return mcp_ue.ref_path(ref).rsplit(".", 1)[-1]

    print("=== A1 find_nodes per graph on BP_GameMode ===")
    graphs = cal("list_graphs", {"blueprint": {"refPath": GM}})
    if isinstance(graphs, str):
        print("list_graphs", graphs)
        graphs = []
    print("GRAPHS", len(graphs))
    add_total = 0
    fn_counts = {}
    for g in graphs:
        gp = mcp_ue.ref_path(g)
        name = gp.split(":")[-1]
        nodes = cal("find_nodes", {"graph": {"refPath": gp}, "title": ""})
        if isinstance(nodes, str):
            print("%-26s %s" % (name, nodes))
            continue
        fn_counts[name] = len(nodes)
        adds = [leaf(n) for n in nodes if "AddComponent" in mcp_ue.ref_path(n)]
        add_total += len(adds)
        print("%-26s nodes=%3d add=%d %s" % (name, len(nodes), len(adds), adds))
    print("ADD_TOTAL", add_total)

    print()
    print("=== A2 get_connected_subgraph counts (entry node) ===")
    for bp, fn in ((GM, "BeginLevelUp"), (GM, "PickOption"), (GM, "SetupRun"),
                   (GM, "UserConstructionScript"), (UIF, "SetupRun")):
        pre = bp + ":" + fn + "."
        r = cal("get_connected_subgraph", {"node": {"refPath": pre + "K2Node_FunctionEntry_0"}})
        if isinstance(r, str):
            print("%-22s %-22s %s" % (bp.rsplit("/", 1)[-1], fn, r))
        else:
            print("%-22s %-22s nodes=%d" % (bp.rsplit("/", 1)[-1], fn, len(r)))

    print()
    print("=== A3 UCS AddComponent detail (what class is added) ===")
    ucs = GM + ":UserConstructionScript."
    nodes = cal("find_nodes", {"graph": {"refPath": GM + ":UserConstructionScript"}, "title": ""})
    if isinstance(nodes, str):
        print("UCS find_nodes", nodes)
    else:
        for n in nodes:
            lf = leaf(n)
            info = cal("get_node_infos", {"nodes": [{"refPath": ucs + lf}]})
            if isinstance(info, str):
                print(lf, info)
                continue
            for it in info:
                print("UCS_NODE", lf, "|", it.get("title"), "|", it.get("type_id"))
                for p in it.get("input_pins", []) + it.get("output_pins", []):
                    cp = [leaf(c.get("node", {})) for c in (p.get("connected_pins") or [])]
                    if cp or p.get("value") not in (None, ""):
                        print("    pin %-22s val=%-40s -> %s" % (p.get("name"), str(p.get("value"))[:40], cp))

    print()
    print("=== B gate pins ===")
    G = GM + ":BeginLevelUp."
    for n in ("K2Node_IfThenElse_1", "K2Node_PromotableOperator_1", "K2Node_GetClassDefaults_3",
              "K2Node_VariableGet_10", "K2Node_VariableSet_7", "K2Node_VariableSet_12",
              "K2Node_VariableSet_17", "K2Node_VariableSet_0"):
        r = cal("get_node_infos", {"nodes": [{"refPath": G + n}]})
        if isinstance(r, str):
            print(n, r)
            continue
        for it in r:
            print("NODE", n, "|", it.get("title"), "|", it.get("type_id"))
            for p in it.get("input_pins", []) + it.get("output_pins", []):
                cp = [leaf(c.get("node", {})) for c in (p.get("connected_pins") or [])]
                print("    pin %-24s val=%-46s -> %s" % (p.get("name"), str(p.get("value"))[:46], cp))

    print()
    print("=== B2 literal-3 hunt inside BeginLevelUp ===")
    nodes = cal("find_nodes", {"graph": {"refPath": GM + ":BeginLevelUp"}, "title": ""})
    if isinstance(nodes, str):
        print("find_nodes", nodes)
    else:
        print("BeginLevelUp find_nodes total", len(nodes))
        lits = [leaf(n) for n in nodes if "Literal" in mcp_ue.ref_path(n) or "Constant" in mcp_ue.ref_path(n)]
        print("literal/constant nodes:", lits)
        for lf in lits:
            r = cal("get_node_infos", {"nodes": [{"refPath": G + lf}]})
            if isinstance(r, str):
                print("  ", lf, r)
                continue
            for it in r:
                vals = [(p.get("name"), p.get("value")) for p in it.get("output_pins", [])]
                print("  ", lf, it.get("title"), it.get("type_id"), vals)

    print()
    b = open(ASSET, "rb").read()
    print("FILE %s size=%d sha16=%s" % (ASSET, len(b), hashlib.sha256(b).hexdigest()[:16]))
    print("GM is_dirty", mcp_ue.is_dirty(m, GM))
    CFG = "/Game/Game/Data/BP_GameConfig.BP_GameConfig"
    print("CFG is_dirty", mcp_ue.is_dirty(m, CFG))


if __name__ == "__main__":
    main()