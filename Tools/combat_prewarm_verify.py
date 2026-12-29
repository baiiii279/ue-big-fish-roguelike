import json
import sys
import time

from ue_session import ROOT, UESession

MARK = "PREWARM_STATE|"
LOG = ROOT / "Saved" / "Logs" / "BigFishRoguelike.log"

REQUIRED_ASSETS = [
    "/Game/Game/Audio/SFX/S_SFX_Hit.S_SFX_Hit",
    "/Game/Game/Audio/SFX/S_SFX_HitB.S_SFX_HitB",
    "/Game/Game/Audio/SFX/S_SFX_HitC.S_SFX_HitC",
    "/Game/Game/Audio/SFX/S_SFX_BossHit.S_SFX_BossHit",
    "/Game/Game/Art/M_HitFlash.M_HitFlash",
    "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C",
    "/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C",
    "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C",
    "/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning_C",
    "/Game/Game/UI/BP_DamageText.BP_DamageText_C",
    "/Game/Game/Harbor/SM_HarborLane.SM_HarborLane",
    "/Game/Game/Harbor/SM_HarborAura.SM_HarborAura",
]

SETUP = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg = unreal.get_default_object(unreal.load_class(None, '/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth', 999999.0)
cfg.set_editor_property('BaseXPToLevel', 999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('PREWARM_VERIFY_SETUP|ok')
'''

STATE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
item = {'has_world': bool(w)}
if w:
    gm = unreal.GameplayStatics.get_game_mode(w)
    item['active'] = bool(gm.get_editor_property('bRunActive')) if gm else False
    item['ended'] = bool(gm.get_editor_property('bRunEnded')) if gm else True
    item['elapsed'] = float(gm.get_editor_property('Elapsed')) if gm else 0.0
    try:
        text = str(unreal.BigFishRunLibrary.get_combat_prewarm_report(w))
        item['report'] = json.loads(text)
    except Exception as exc:
        item['prewarm_error'] = str(exc)[:300]
print('PREWARM_STATE|' + json.dumps(item))
'''


def read_state(session):
    output = session.run(STATE)
    for line in output.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise RuntimeError("No prewarm state output: " + output[-400:])


def read_log():
    if not LOG.exists():
        return []
    return LOG.read_text(encoding="utf-8", errors="replace").splitlines()


def log_has(marker):
    return any(marker in line for line in read_log())


def wait_state(session, predicate, timeout, description):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = read_state(session)
        if predicate(last):
            return last
        time.sleep(0.03)
    raise RuntimeError(f"Timed out waiting for {description}: {last}")


def wait_log(marker, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if log_has(marker):
            return
        time.sleep(0.05)
    raise RuntimeError(f"Timed out waiting for log marker {marker}")


def report_is_complete(state):
    report = state.get("report")
    return isinstance(report, dict) and bool(report.get("complete"))


def check_required_assets(report, failures, prefix):
    assets = set(report.get("assets") or [])
    missing = [path for path in REQUIRED_ASSETS if path not in assets]
    if missing:
        failures.append(prefix + " missing required assets: " + ", ".join(missing))
    if report.get("requested") != report.get("loaded"):
        failures.append(prefix + f" loaded {report.get('loaded')} != requested {report.get('requested')}")


def wait_ready(session, failures, prefix, observations):
    deadline = time.time() + 90.0
    while time.time() < deadline:
        state = read_state(session)
        report = state.get("report")
        observations.append({
            "active": state.get("active"),
            "has_report": isinstance(report, dict),
            "complete": report.get("complete") if isinstance(report, dict) else None,
            "gate_blocks": report.get("gate_blocks") if isinstance(report, dict) else None,
        })
        if state.get("has_world") and state.get("active") and not report_is_complete(state):
            if isinstance(report, dict):
                failures.append(prefix + " run active before prewarm complete")
            else:
                failures.append(prefix + " run active without prewarm report: " + str(state.get("prewarm_error")))
            return None
        if state.get("has_world") and state.get("active") and report_is_complete(state):
            return state
        time.sleep(0.02)
    failures.append(prefix + " run did not activate with complete prewarm")
    return None


def main():
    failures = []
    report = {"failures": failures}
    session = UESession()
    try:
        session.start(sound=True, wait_seconds=240)
        session.run(SETUP)
        state = wait_ready(session, failures, "first", report.setdefault("observations", []))
        if state is None:
            raise RuntimeError("first run did not reach ready active state")
        first_report = state["report"]
        report["first"] = first_report
        check_required_assets(first_report, failures, "first")
        if not first_report.get("started") or not first_report.get("complete"):
            failures.append("first prewarm report is not started and complete")
        if int(first_report.get("gate_blocks") or 0) < 1:
            failures.append("cold start never gated TryStartRun on prewarm")
        session.run("print('PREWARM_VERIFY_ACTIVE')")
        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 1.0)
print('PREWARM_VERIFY_WINDOW|normal')
""")
        wait_log("HITFX sound variant=0", 50.0)
        wait_log("HITFX flash begin id=1", 20.0)
        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 20.0)
""")
        wait_state(session, lambda s: float(s.get("elapsed") or 0.0) >= 28.0, 40.0, "elapsed 28 seconds")
        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 1.0)
print('PREWARM_VERIFY_WINDOW_END')
""")
        time.sleep(0.2)
        lines = read_log()
        active_index = next((i for i, line in enumerate(lines) if "PREWARM_VERIFY_ACTIVE" in line), None)
        end_index = next((i for i in range(len(lines) - 1, -1, -1) if "PREWARM_VERIFY_WINDOW_END" in lines[i]), len(lines) - 1)
        window = lines[active_index:end_index + 1] if active_index is not None else []
        flushes = [line for line in window if "FlushAsyncLoading" in line]
        report["log_window"] = {
            "has_hit_sound": any("HITFX sound variant=0" in line for line in window),
            "has_hit_flash": any("HITFX flash begin id=1" in line for line in window),
            "sync_flush_lines": flushes,
        }
        if active_index is None:
            failures.append("active log marker missing")
        if not report["log_window"]["has_hit_sound"]:
            failures.append("first hit sound was not observed")
        if not report["log_window"]["has_hit_flash"]:
            failures.append("first hit flash was not observed")
        if flushes:
            failures.append(f"sync FlushAsyncLoading observed after run activation: {len(flushes)}")

        session.run("""
import builtins
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
builtins.__prewarm_old_world = w
builtins.__prewarm_old_game_mode = unreal.GameplayStatics.get_game_mode(w)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.editor_request_end_play()
print('PREWARM_VERIFY_END_PLAY')
""")
        deadline = time.time() + 30.0
        while time.time() < deadline:
            if not read_state(session).get("has_world"):
                break
            time.sleep(0.05)
        else:
            failures.append("PIE world did not end")
        session.run("""
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.editor_request_begin_play()
print('PREWARM_VERIFY_RESTARTED')
""")
        state = wait_ready(session, failures, "restart", report.setdefault("restart_observations", []))
        if state is None:
            raise RuntimeError("restart run did not reach ready active state")
        restart_report = state["report"]
        report["restart"] = restart_report
        check_required_assets(restart_report, failures, "restart")
        validity = session.run("""
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
old = getattr(builtins, '__prewarm_old_world', None)
old_gm = getattr(builtins, '__prewarm_old_game_mode', None)
def gone(obj):
    if obj is None:
        return True
    try:
        return not bool(unreal.SystemLibrary.is_valid(obj))
    except Exception:
        pass
    try:
        obj.get_name()
        return False
    except Exception:
        return True
item = {'old_world_gone': gone(old), 'old_game_mode_gone': gone(old_gm), 'world_changed': old is not None and w is not None and old != w}
print('PREWARM_RESTART_STATE|' + json.dumps(item))
""")
        validity_line = next(line for line in validity.splitlines() if line.startswith("PREWARM_RESTART_STATE|"))
        validity_data = json.loads(validity_line.split("|", 1)[1])
        report["restart_validity"] = validity_data
        if not validity_data.get("old_world_gone"):
            failures.append("old PIE world was still valid after restart")
        if not validity_data.get("old_game_mode_gone"):
            failures.append("old PIE game mode was still valid after restart")
        if not validity_data.get("world_changed"):
            failures.append("PIE restart did not create a new world")
        if first_report.get("world_id") == restart_report.get("world_id"):
            failures.append("restart report kept the old world identity")

        stable = session.run("""
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
before = json.loads(str(unreal.BigFishRunLibrary.get_combat_prewarm_report(w)))
for _ in range(3):
    unreal.BigFishRunLibrary.is_combat_prewarm_ready(w)
after = json.loads(str(unreal.BigFishRunLibrary.get_combat_prewarm_report(w)))
print('PREWARM_IDEMPOTENT|' + json.dumps({'same_loaded': before.get('loaded') == after.get('loaded'), 'same_requested': before.get('requested') == after.get('requested'), 'same_assets': before.get('assets') == after.get('assets'), 'before': before, 'after': after}))
""")
        idem_line = next(line for line in stable.splitlines() if line.startswith("PREWARM_IDEMPOTENT|"))
        idem = json.loads(idem_line.split("|", 1)[1])
        report["idempotent"] = idem
        if not idem.get("same_loaded") or not idem.get("same_requested") or not idem.get("same_assets"):
            failures.append("repeated prewarm check changed prewarm state")

        report["failures"] = failures
        print("COMBAT_PREWARM_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        if failures:
            print("COMBAT_PREWARM_VERIFY_FAIL", len(failures))
            return 1
        print("COMBAT_PREWARM_VERIFY_PASS")
        return 0
    except Exception as exc:
        failures.append(str(exc)[:500])
        report["failures"] = failures
        print("COMBAT_PREWARM_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        print("COMBAT_PREWARM_VERIFY_FAIL", len(failures))
        return 1
    finally:
        session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
