# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import mcp_ue as M
import formal_defaults as F
URL = "http://127.0.0.1:8142/mcp"

def main():
    m = M.Mcp(url=URL, client_name="r6-142-apply-config"); m.initialize(60)
    if M.is_pie_running(m): print("PIE running"); return 3
    vals = {k: F.FORMAL_CFG[k] for k in list(F.FORMAL_CFG) if k.startswith("TowerMaxHealth") or k.startswith("TowerBladeDamageScale")}
    print("FIELDS", len(vals))
    ok = M.set_props(m, {"refPath": F.CFG_CDO}, vals)
    got = M.get_props(m, {"refPath": F.CFG_CDO}, list(vals))
    bad = [k for k, v in vals.items() if abs(float(got.get(k) or 0.0) - float(v)) > 1e-6]
    print("CFG set", ok, "bad", bad)
    M.unwrap(m.call(M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": "/Game/Game/Data/BP_GameConfig.BP_GameConfig"}, "warnings_as_errors": False}, 300))
    print("CFG saved", M.save_assets(m, ["/Game/Game/Data/BP_GameConfig"]), "dirty", M.is_dirty(m, "/Game/Game/Data/BP_GameConfig"))
    tower_bp = "/Game/Game/Towers/BP_TargetTower.BP_TargetTower"
    tower_cdo = "/Game/Game/Towers/BP_TargetTower.Default__BP_TargetTower_C"
    ok = M.set_props(m, {"refPath": tower_cdo}, {"TowerHealthBarClass": {"refPath": "/Game/Game/UI/WBP_TowerHPBar.WBP_TowerHPBar_C"}})
    print("TOWER set class", ok, json.dumps(M.get_props(m, {"refPath": tower_cdo}, ["TowerHealthBarClass"]), ensure_ascii=False))
    M.unwrap(m.call(M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": tower_bp}, "warnings_as_errors": False}, 300))
    print("TOWER saved", M.save_assets(m, ["/Game/Game/Towers/BP_TargetTower"]), "dirty", M.is_dirty(m, "/Game/Game/Towers/BP_TargetTower"))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())