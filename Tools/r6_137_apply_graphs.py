# -*- coding: utf-8 -*-
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import mcp_ue as M

URL = "http://127.0.0.1:8137/mcp"
HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
LEVELUP = "/Game/Game/UI/WBP_LevelUp.WBP_LevelUp"
GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"


def call(m, ts, tool, args, timeout=120):
    return M.unwrap(m.call(ts, tool, args, timeout))


def main():
    m = M.Mcp(url=URL, client_name="r6-137-graphs"); m.initialize()
    if M.is_pie_running(m):
        print("PIE running"); return 3

    gm_dsl = call(m, M.TS_BP, "read_graph_dsl", {"graph": {"refPath": GM + ":BuildHUDView"}}, 180)
    gm_dsl = str(gm_dsl)
    if "FillHUDShowValues" not in gm_dsl:
        gm_dsl = gm_dsl.replace("(Class|SHUDView|SetTowerTotal (BigFish|Tower|GetTowerTotalCount) _hudviewref)",
                                "(Class|SHUDView|SetTowerTotal (BigFish|Tower|GetTowerTotalCount) _hudviewref)\n      (BigFish|Run|FillHUDShowValues)")
        gm_dsl = gm_dsl.replace("(Class|SHUDView|SetTowerTotal (BigFish|Tower|GetTowerTotalCount) _returnvalue_4)",
                                "(Class|SHUDView|SetTowerTotal (BigFish|Tower|GetTowerTotalCount) _returnvalue_4)\n      (BigFish|Run|FillHUDShowValues)")
        print("GM dsl fill count", gm_dsl.count("FillHUDShowValues"))
        call(m, M.TS_BP, "write_graph_dsl", {"graph": {"refPath": GM + ":BuildHUDView"}, "code": gm_dsl}, 300)

    hud_dsl = str(call(m, M.TS_BP, "read_graph_dsl", {"graph": {"refPath": HUD + ":ApplyHUDView"}}, 180))
    new_dsl = hud_dsl
    new_dsl = new_dsl.replace("(Class|BigFishGptSkillWarning|GetElapsed View)", "(@TIME@ View)")
    new_dsl = new_dsl.replace("(Class|SHUDView|GetElapsed View)", "(@TIME@ View)")
    new_dsl = new_dsl.replace("(Class|SHUDView|GetMoveSpeed View)", "(@SPEED@ View)")
    new_dsl = new_dsl.replace("(@TIME@ View)", "(Class|SHUDView|GetTimeRemaining View)")
    new_dsl = new_dsl.replace("(@SPEED@ View)", "(Class|SHUDView|GetMoveSpeedDisplay View)")
    if "GetTxtTowerToast" not in new_dsl:
        marker = "(Widget|SetText(Text) (Variables|WBP_HUD|GetTxtTower) (BigFish|Run|FormatTowerProgress (Class|BigFishRunUpgradeState|GetTowerDefeated View) (Class|SHUDView|GetTowerTotal View)))"
        if marker not in new_dsl:
            print("MARKER NOT FOUND; has tower line:", "FormatTowerProgress" in new_dsl)
        new_dsl = new_dsl.replace(marker, marker + "\n      (Widget|SetText(Text) (Variables|WBP_HUD|GetTxtTowerToast) (BigFish|Run|FormatTowerToast (Class|SHUDView|GetTowerToastIndex View) (Class|SHUDView|GetTowerTotal View)))")
    print("HUD new has time", "GetTimeRemaining" in new_dsl, "speed", "GetMoveSpeedDisplay" in new_dsl, "toast", "GetTxtTowerToast" in new_dsl)
    if new_dsl != hud_dsl:
        call(m, M.TS_BP, "write_graph_dsl", {"graph": {"refPath": HUD + ":ApplyHUDView"}, "code": new_dsl}, 300)
    for bp in (GM, HUD, LEVELUP):
        call(m, M.TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 300)
    back = str(call(m, M.TS_BP, "read_graph_dsl", {"graph": {"refPath": HUD + ":ApplyHUDView"}}, 180))
    print("READBACK HUD APPLY:\n", back[:2200])
    print("READBACK GM fill", str(call(m, M.TS_BP, "read_graph_dsl", {"graph": {"refPath": GM + ":BuildHUDView"}}, 180)).count("FillHUDShowValues"))
    saved = M.save_assets(m, ["/Game/Game/UI/WBP_HUD", "/Game/Game/Core/BP_GameMode", "/Game/Game/UI/WBP_LevelUp"])
    print("SAVED", saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
