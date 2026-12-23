# -*- coding: utf-8 -*-
"""Always-run verification entry. No PIE start/stop. Does not call verify_pie, sim_full_run, or sim_probe."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLEANUP = ROOT / "Tools" / "check_cleanup.py"


def main() -> int:
    print("playcheck")
    print("root", ROOT)
    if not CLEANUP.is_file():
        print("FAIL missing Tools/check_cleanup.py")
        return 1
    print("step 1 check_cleanup")
    result = subprocess.run([sys.executable, str(CLEANUP)], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 2 check_no_custom_ui_input")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "check_no_custom_ui_input.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 3 test_no_custom_ui_input")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_no_custom_ui_input.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 4 test_session_log")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_session_log.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 5 test_base_growth_cards")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_base_growth_cards.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 6 shockwave_fx_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "shockwave_fx_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 7 test_shockwave_fx_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_shockwave_fx_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 8 upgrade_audit_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "upgrade_audit_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 9 test_upgrade_audit_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_upgrade_audit_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 10 test_tower_loop")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_tower_loop.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 11 test_editor_121_script")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_editor_121_script.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 12 test_eight_towers")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_eight_towers.py")], cwd=str(ROOT))

    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 12b test_balance_model")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_balance_model.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 13 test_rt_perf")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_rt_perf.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 14 test_123_gpt_skills")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_123_gpt_skills.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    for step, script in (
        (15, "test_pie_protocol.py"),
        (16, "test_check_ticket_done.py"),
        (17, "test_close_done_issues.py"),
    ):
        print("step %d %s" % (step, script))
        result = subprocess.run([sys.executable, str(ROOT / "Tools" / script)], cwd=str(ROOT))
        if result.returncode != 0:
            print("playcheck FAIL")
            return 1
    print("step 18 v7_white_dragon_check offline")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "v7_white_dragon_check.py"), "--offline"], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 19 test_v7_white_dragon_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_v7_white_dragon_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 20 test_fence_gate")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_fence_gate.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 21 r6_135_dafeiyu_candidate_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "r6_135_dafeiyu_candidate_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 22 r6_135_dafeiyu_candidate_records")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "r6_135_dafeiyu_candidate_check.py"), "--records"], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 23 test_r6_135_dafeiyu_candidate_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_r6_135_dafeiyu_candidate_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 24 test_model_uv_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_model_uv_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 25 model_uv_check dafeiyu OBJ")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "model_uv_check.py"), "--dafeiyu"], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 26 test_player_uv_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_player_uv_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("step 27 test_ui137_check")
    result = subprocess.run([sys.executable, str(ROOT / "Tools" / "test_ui137_check.py")], cwd=str(ROOT))
    if result.returncode != 0:
        print("playcheck FAIL")
        return 1
    print("playcheck PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
