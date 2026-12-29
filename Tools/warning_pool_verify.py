import json
import time

from ue_session import ROOT, UESession

MARK = "WARNING_POOL_STATE|"
POOL_KEYS = {
    "opening": "BP_OpeningProjectile_C",
    "enemy": "BP_EnemyProjectile_C",
    "xp": "BP_XPGem_C",
    "warning": "BP_GptSkillWarning_C",
    "damage_text": "BP_DamageText_C",
}
CLASS_PATHS = {
    "opening": "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C",
    "enemy": "/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C",
    "xp": "/Game/Game/Pickups/BP_XPGem.BP_XPGem_C",
    "warning": "/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning_C",
    "damage_text": "/Game/Game/UI/BP_DamageText.BP_DamageText_C",
}
DEFAULT_BUDGET = 24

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
print('WARNING_POOL_SETUP|ok')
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
    item['xp'] = int(gm.get_editor_property('XP')) if gm else 0
    item['kills'] = int(gm.get_editor_property('Kills')) if gm else 0
    try:
        item['pool'] = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w)))
    except Exception as exc:
        item['pool_error'] = str(exc)[:300]
print('WARNING_POOL_STATE|' + json.dumps(item))
'''

ACQUIRE = r'''
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
cls = unreal.load_class(None, '/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile_C')
actors = []
names = []
for index in range(12):
    actor = unreal.BigFishRunLibrary.acquire_enemy_projectile(w, cls, unreal.Vector(100000.0 + index * 100.0, 100000.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
    actors.append(actor)
    try:
        names.append(str(actor.get_path_name()) if actor else None)
    except Exception:
        names.append(None)
builtins.__warning_pool_actors = actors
report = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w)))
print('WARNING_POOL_ACQUIRE|' + json.dumps({'names': names, 'budget': report.get('budget') or {}, 'enemy': (report.get('pools') or {}).get('BP_EnemyProjectile_C') or {}}))
'''

RELEASE = r'''
import builtins
import json
import unreal
actors = getattr(builtins, '__warning_pool_actors', [])
for actor in actors:
    try:
        unreal.BigFishRunLibrary.release_enemy_projectile(actor)
    except Exception:
        pass
builtins.__warning_pool_actors = []
print('WARNING_POOL_RELEASE|' + json.dumps({'released': len(actors)}))
'''

RESTART = r'''
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
builtins.__warning_pool_old_world = w
builtins.__warning_pool_old_actor = None
cls = unreal.load_class(None, '/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning_C')
actors = list(unreal.GameplayStatics.get_all_actors_of_class(w, cls)) if (w and cls) else []
if actors:
    builtins.__warning_pool_old_actor = actors[0]
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.editor_request_end_play()
print('WARNING_POOL_END_PLAY')
'''

END_STATE = r'''
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
old = getattr(builtins, '__warning_pool_old_world', None)
old_actor = getattr(builtins, '__warning_pool_old_actor', None)
def gone(obj):
    if obj is None:
        return True
    try:
        return not bool(unreal.SystemLibrary.is_valid(obj))
    except Exception:
        return True
item = {
    'old_world_gone': gone(old),
    'old_warning_gone': gone(old_actor),
    'world_changed': old is not None and w is not None and old != w,
}
print('WARNING_POOL_RESTART_STATE|' + json.dumps(item))
'''

HIT_FINAL = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
cls = unreal.load_class(None, '/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C')
targets = list(unreal.GameplayStatics.get_all_actors_of_class(w, cls)) if (w and cls) else []
damage = []
if targets:
    damage.append(float(unreal.BigFishWeaponLibrary.deal_player_damage(w, targets[0], 1.0)))
print('WARNING_POOL_HIT|' + json.dumps({'targets': len(targets), 'damage': damage}))
'''


def read_state(session):
    output = session.run(STATE)
    for line in output.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise RuntimeError("No warning pool state output: " + output[-500:])


def parse_mark(output, prefix):
    for line in output.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix):])
    raise RuntimeError("Missing " + prefix + " in " + output[-600:])


def wait_for(session, predicate, timeout, description):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = read_state(session)
        if predicate(last):
            return last
        time.sleep(0.05)
    raise RuntimeError(f"Timed out waiting for {description}: {str(last)[:700]}")


def pool_of(state, key):
    return ((state.get("pool") or {}).get("pools") or {}).get(POOL_KEYS[key]) or {}


def budget_of(state):
    return (state.get("pool") or {}).get("budget") or {}


def main():
    failures = []
    report = {"failures": failures}
    session = UESession()
    try:
        session.start(sound=True, wait_seconds=240)
        session.run(SETUP)

        def ready(state):
            pool = state.get("pool") or {}
            if not pool.get("prewarmed"):
                return False
            return all(pool_of(state, key).get("created", 0) > 0 and pool_of(state, key).get("active", 0) == 0 for key in POOL_KEYS)

        state = wait_for(session, lambda s: bool(s.get("has_world")) and bool(s.get("active")) and ready(s), 45.0, "active run with prewarmed warning pool")
        first = state["pool"]
        report["first"] = first
        warning = pool_of(state, "warning")
        if int(warning.get("created", 0)) != int(warning.get("capacity", -1)):
            failures.append(f"warning prewarm created {warning.get('created')} != capacity {warning.get('capacity')}")
        if int(warning.get("idle", 0)) != int(warning.get("created", -1)):
            failures.append(f"warning prewarm idle {warning.get('idle')} != created {warning.get('created')}")
        budget = budget_of(state)
        if int(budget.get("per_frame", -1)) != DEFAULT_BUDGET:
            failures.append(f"default activation budget {budget.get('per_frame')} != {DEFAULT_BUDGET}")
        if int(budget.get("pending", -1)) != 0:
            failures.append(f"pending activations at run start: {budget.get('pending')}")
        if int(budget.get("pending_enemies", -1)) != 0:
            failures.append(f"pending enemy spawns at run start: {budget.get('pending_enemies')}")

        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 0.01)
print('WARNING_POOL_SLOW')
""")
        time.sleep(0.2)
        baseline = read_state(session)
        baseline_active = int(pool_of(baseline, "enemy").get("active", 0))
        report["baseline_active"] = baseline_active
        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.BigFishRunLibrary.set_combat_activation_budget(w, 3)
print('WARNING_POOL_BUDGET_SET')
""")
        acquired = parse_mark(session.run(ACQUIRE), "WARNING_POOL_ACQUIRE|")
        report["acquired"] = acquired
        names = acquired.get("names") or []
        if len(names) != 12 or any(not name for name in names):
            failures.append(f"budget acquire returned missing actors: {names}")
        if len(set(name for name in names if name)) != len([name for name in names if name]):
            failures.append(f"budget acquire returned duplicate actors: {names}")
        immediate_budget = acquired.get("budget") or {}
        if int(immediate_budget.get("per_frame", -1)) != 3:
            failures.append(f"probe budget did not apply: {immediate_budget}")
        if int(immediate_budget.get("pending", 0)) < 1:
            failures.append(f"budget probe did not defer excess activations: {immediate_budget}")
        if int(immediate_budget.get("deferred", 0)) < 1:
            failures.append(f"budget deferred counter not incremented: {immediate_budget}")
        if int(immediate_budget.get("max_frame_activated", 99)) > 3:
            failures.append(f"frame activation peak exceeded budget: {immediate_budget}")
        if int((acquired.get("enemy") or {}).get("active", 0)) > baseline_active + 3:
            failures.append(f"immediate active enemy projectiles exceeded budget: {acquired.get('enemy')} baseline {baseline_active}")

        state = wait_for(session, lambda s: int(budget_of(s).get("pending", -1)) == 0, 15.0, "deferred activations drained")
        drained = pool_of(state, "enemy")
        budget = budget_of(state)
        report["drained"] = {"enemy": drained, "budget": budget}
        if int(budget.get("max_frame_activated", 99)) > 3:
            failures.append(f"frame activation peak exceeded budget after drain: {budget}")
        if int(drained.get("active", 0)) < baseline_active + 12:
            failures.append(f"deferred enemy projectiles were dropped: active {drained.get('active')} baseline {baseline_active}")
        if int(budget.get("deferred", 0)) + int(budget.get("per_frame", 0)) < 12:
            failures.append(f"deferred accounting lost requests: {budget}")
        if int(drained.get("overflow_created", 0)) != 0:
            failures.append(f"budget probe unexpectedly created overflow: {drained}")

        session.run(RELEASE)
        time.sleep(0.15)
        after_release = read_state(session)
        report["after_release"] = {"enemy": pool_of(after_release, "enemy"), "budget": budget_of(after_release)}
        if int(pool_of(after_release, "enemy").get("active", 0)) > baseline_active + 2:
            failures.append(f"released budget probe actors stayed active: {pool_of(after_release, 'enemy')}")
        if int(budget_of(after_release).get("pending", -1)) != 0:
            failures.append(f"pending remained after release: {budget_of(after_release)}")
        if int(pool_of(after_release, "enemy").get("idle", -1)) != int(pool_of(after_release, "enemy").get("created", -2)):
            failures.append(f"enemy idle != created after releasing budget probe actors: {pool_of(after_release, 'enemy')}")

        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.BigFishRunLibrary.set_combat_activation_budget(w, 24)
unreal.GameplayStatics.set_global_time_dilation(w, 20.0)
print('WARNING_POOL_ACCEL')
""")
        start = time.time()
        last = None
        saw_warning_active = 0
        hit_final = False
        while time.time() - start < 180.0:
            last = read_state(session)
            saw_warning_active = max(saw_warning_active, int(pool_of(last, "warning").get("active", 0)))
            if last.get("ended"):
                break
            if not hit_final and float(last.get("elapsed") or 0.0) >= 288.0 and int(pool_of(last, "damage_text").get("acquires", 0)) == 0:
                hit_final = True
                session.run(HIT_FINAL)
            time.sleep(0.08)
        report["end_probe"] = {"ended": last.get("ended"), "elapsed": last.get("elapsed"), "warning": pool_of(last, "warning"), "budget": budget_of(last), "max_warning_active": saw_warning_active}
        if not last.get("ended"):
            failures.append(f"accelerated run did not end: {last.get('elapsed')}")
        warning = pool_of(last, "warning")
        if int(warning.get("acquires", 0)) <= 0 or int(warning.get("reuses", 0)) <= 0:
            failures.append(f"warning pool was not reused during combat: {warning}")
        if int(warning.get("acquires", 0)) < int(warning.get("reuses", -1)):
            failures.append(f"warning acquires < reuses: {warning}")
        if int(warning.get("exhausted", 0)) != 0 or int(warning.get("overflow_created", 0)) != 0:
            failures.append(f"warning pool exhausted in normal combat: {warning}")
        damage_text = pool_of(last, "damage_text")
        if int(damage_text.get("acquires", 0)) <= 0 or int(damage_text.get("reuses", 0)) <= 0:
            failures.append(f"damage text pool was not reused during combat: {damage_text}")
        if int(damage_text.get("exhausted", 0)) != 0 or int(damage_text.get("overflow_created", 0)) != 0:
            failures.append(f"damage text pool exhausted in normal combat: {damage_text}")
        if int(warning.get("idle", -1)) + int(warning.get("active", 0)) != int(warning.get("created", -2)):
            failures.append(f"warning pool could not account for all actors at run end: {warning}")
        if int(warning.get("active", -1)) != 0:
            failures.append(f"warning pool active after run end: {warning}")
        if saw_warning_active < 1:
            failures.append("no active warning observed during accelerated combat")
        budget = budget_of(last)
        if int(budget.get("max_frame_activated", 0)) > 24:
            failures.append(f"frame activation peak exceeded default budget during combat: {budget}")

        state = wait_for(session, lambda s: bool(s.get("ended")) and int((s.get("pool") or {}).get("reset_count", 0)) >= 1 and all(int(pool_of(s, key).get("active", -1)) == 0 for key in POOL_KEYS), 30.0, "run end release")
        report["after_run"] = state.get("pool")
        for key in POOL_KEYS:
            info = pool_of(state, key)
            if int(info.get("active", -1)) != 0:
                failures.append(f"{key} active after run end {info.get('active')}")
            if int(info.get("idle", -1)) != int(info.get("created", -2)):
                failures.append(f"{key} idle {info.get('idle')} != created {info.get('created')} after run end")
        budget = budget_of(state)
        if int(budget.get("pending", -1)) != 0:
            failures.append(f"pending after run end: {budget}")
        if int(budget.get("pending_enemies", -1)) != 0:
            failures.append(f"pending enemies after run end: {budget}")

        session.run(RESTART)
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
print('WARNING_POOL_RESTART')
""")
        state = wait_for(session, lambda s: bool(s.get("has_world")) and bool(s.get("active")) and ready(s), 120.0, "restart with prewarmed warning pool")
        report["restart"] = state["pool"]
        validity = parse_mark(session.run(END_STATE), "WARNING_POOL_RESTART_STATE|")
        report["restart_validity"] = validity
        if not validity.get("old_world_gone"):
            failures.append("old PIE world still valid after restart")
        if not validity.get("old_warning_gone"):
            failures.append("old pooled warning still valid after restart")
        if not validity.get("world_changed"):
            failures.append("PIE restart did not create a new world")
        if (first.get("world_id")) == (state.get("pool") or {}).get("world_id"):
            failures.append("restart pool report kept old world identity")
        warning = pool_of(state, "warning")
        if int(warning.get("active", -1)) != 0:
            failures.append(f"warning active on restarted world: {warning}")
        if int(warning.get("created", 0)) != int(warning.get("capacity", -1)):
            failures.append(f"warning restarted created {warning.get('created')} != capacity {warning.get('capacity')}")
        if int(warning.get("acquires", -1)) != 0 or int(warning.get("reuses", -1)) != 0:
            failures.append(f"warning restarted counters not reset: {warning}")
        budget = budget_of(state)
        if int(budget.get("pending", -1)) != 0 or int(budget.get("per_frame", -1)) != DEFAULT_BUDGET:
            failures.append(f"restart budget state not reset: {budget}")

        report["failures"] = failures
        print("WARNING_POOL_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        if failures:
            print("WARNING_POOL_VERIFY_FAIL", len(failures))
            return 1
        print("WARNING_POOL_VERIFY_PASS")
        return 0
    except Exception as exc:
        failures.append(str(exc)[:600])
        report["failures"] = failures
        print("WARNING_POOL_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        print("WARNING_POOL_VERIFY_FAIL", len(failures))
        return 1
    finally:
        session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
