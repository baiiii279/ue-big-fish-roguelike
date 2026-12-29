import json
import time

from pool_probe_common import CLASS_PATHS as ALL_CLASS_PATHS
from pool_probe_common import GONE_CODE
from pool_probe_common import POOL_KEYS as ALL_POOL_KEYS
from pool_probe_common import parse_mark, pool_of, read_marked_state
from pool_probe_common import wait_for as wait_for_state
from ue_session import ROOT, UESession

MARK = "POOL_STATE|"
POOL_KEYS = {key: ALL_POOL_KEYS[key] for key in ("opening", "enemy", "xp")}
CLASS_PATHS = {key: ALL_CLASS_PATHS[key] for key in POOL_KEYS}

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
print('POOL_VERIFY_SETUP|ok')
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
    try:
        names = {}
        for key, cls_path in __CLASS_PATHS__.items():
            cls = unreal.load_class(None, cls_path)
            names[key] = sorted(str(a.get_name()) for a in unreal.GameplayStatics.get_all_actors_of_class(w, cls))
        item['actors'] = names
    except Exception as exc:
        item['actors_error'] = str(exc)[:300]
print('POOL_STATE|' + json.dumps(item))
'''

EXHAUST = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
report = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w)))
pools = report.get('pools') or {}
result = {}
cls_paths = __CLASS_PATHS__
for key, acq_name, rel_name in (
    ('opening', 'acquire_opening_projectile', 'release_opening_projectile'),
    ('enemy', 'acquire_enemy_projectile', 'release_enemy_projectile'),
    ('xp', 'acquire_xp_gem', 'release_xp_gem'),
):
    info = pools.get(__POOL_KEYS__[key]) or {}
    count = int(info.get('capacity') or 0) + 7
    acq = getattr(unreal.BigFishRunLibrary, acq_name)
    rel = getattr(unreal.BigFishRunLibrary, rel_name)
    cls = unreal.load_class(None, cls_paths[key])
    made = []
    names = []
    for index in range(count):
        if key == 'opening':
            tf = unreal.Transform(location=unreal.Vector(100000.0 + index, 100000.0, 0.0), rotation=unreal.Rotator(0.0, 0.0, 0.0), scale=unreal.Vector(1.0, 1.0, 1.0))
            actor = acq(w, cls, tf, 1.0, 1800.0)
        elif key == 'enemy':
            actor = acq(w, cls, unreal.Vector(100000.0 + index, 100000.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
        else:
            tf = unreal.Transform(location=unreal.Vector(100000.0 + index, 100000.0, 0.0), rotation=unreal.Rotator(0.0, 0.0, 0.0), scale=unreal.Vector(1.0, 1.0, 1.0))
            actor = acq(w, cls, tf)
        made.append(actor)
        try:
            names.append(str(actor.get_name()) if actor else None)
        except Exception:
            names.append(None)
    for actor in made:
        try:
            rel(actor)
        except Exception:
            pass
    for actor in made:
        try:
            rel(actor)
        except Exception:
            pass
    gone = 0
    overflow = 0
    for index, actor in enumerate(made):
        if index < int(info.get('capacity') or 0):
            continue
        overflow += 1
        alive = False
        try:
            alive = bool(unreal.SystemLibrary.is_valid(actor))
        except Exception:
            alive = False
        if not alive:
            gone += 1
    after = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w))).get('pools') or {}
    result[key] = {
        'requested': count,
        'returned': sum(1 for n in names if n),
        'unique': len(set(n for n in names if n)),
        'overflow_requested': overflow,
        'overflow_gone': gone,
        'after': after.get(__POOL_KEYS__[key]) or {},
    }
print('POOL_EXHAUST|' + json.dumps(result))
'''

RESTART = r'''
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
builtins.__pool_old_world = w
builtins.__pool_old_actor = None
cls = unreal.load_class(None, '/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
actors = list(unreal.GameplayStatics.get_all_actors_of_class(w, cls))
if actors:
    builtins.__pool_old_actor = actors[0]
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.editor_request_end_play()
print('POOL_VERIFY_END_PLAY')
'''

END_STATE = r'''
import builtins
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
old = getattr(builtins, '__pool_old_world', None)
old_actor = getattr(builtins, '__pool_old_actor', None)
''' + GONE_CODE + r'''
item = {
    'old_world_gone': gone(old),
    'old_actor_gone': gone(old_actor),
    'world_changed': old is not None and w is not None and old != w,
}
print('POOL_RESTART_STATE|' + json.dumps(item))
'''

IDLE_TICK_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
cls = unreal.load_class(None, '/Game/Game/Pickups/BP_XPGem.BP_XPGem_C')
enabled = []
if w and cls:
    for actor in unreal.GameplayStatics.get_all_actors_of_class(w, cls):
        try:
            if actor and unreal.SystemLibrary.is_valid(actor) and actor.is_actor_tick_enabled():
                enabled.append(str(actor.get_name()))
        except Exception:
            pass
print('POOL_IDLE_TICK|' + json.dumps({'count': len(enabled), 'enabled': enabled[:20]}))
'''

SPLIT_OVERFLOW_CODE = r'''
import json
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
cfg = unreal.get_default_object(unreal.load_class(None, '/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cls = unreal.load_class(None, __OPENING_CLASS_PATH__)
result = {'ok': False}
held = []
spawned = []
try:
    report = json.loads(str(unreal.BigFishRunLibrary.get_combat_pool_report(w)))
    capacity = int(((report.get('pools') or {}).get('BP_OpeningProjectile_C') or {}).get('capacity') or 0)
    unreal.BigFishRunLibrary.set_combat_activation_budget(w, 128)
    for actor in list(unreal.GameplayStatics.get_all_actors_of_class(w, cls)):
        if actor and unreal.SystemLibrary.is_valid(actor) and bool(unreal.BigFishRunLibrary.is_combat_actor_active(actor)):
            unreal.BigFishRunLibrary.release_opening_projectile(actor)
    result['speed_upgrades'] = [bool(unreal.BigFishWeaponLibrary.apply_upgrade_option(w, 11)) for _ in range(3)]
    result['split_upgrade'] = bool(unreal.BigFishWeaponLibrary.apply_upgrade_option(w, 7))
    expected = float(cfg.get_editor_property('OpeningProjectileSpeed')) + float(cfg.get_editor_property('UpgradeProjectileSpeedAdd')) * 3.0
    result['expected_speed'] = expected
    result['capacity'] = capacity
    for index in range(capacity):
        tf = unreal.Transform(location=unreal.Vector(0.0, 0.0, 100.0 + index), rotation=unreal.Rotator(0.0, 0.0, 0.0), scale=unreal.Vector(1.0, 1.0, 1.0))
        actor = unreal.BigFishRunLibrary.acquire_opening_projectile(w, cls, tf, 1.0, 1800.0)
        if not actor:
            break
        held.append(actor)
        try:
            actor.set_actor_tick_enabled(False)
            pmc = actor.get_component_by_class(unreal.ProjectileMovementComponent)
            if pmc:
                pmc.set_component_tick_enabled(False)
                pmc.set_editor_property('velocity', unreal.Vector(0.0, 0.0, 0.0))
            actor.set_actor_enable_collision(False)
            actor.set_actor_location(unreal.Vector(0.0, 0.0, 100.0), False, True)
        except Exception:
            pass
    result['held'] = len(held)
    held_names = set(str(actor.get_name()) for actor in held)
    before_names = set(str(actor.get_name()) for actor in unreal.GameplayStatics.get_all_actors_of_class(w, cls) if actor and unreal.SystemLibrary.is_valid(actor))
    if len(held) == capacity and held:
        result['spawned'] = int(unreal.BigFishWeaponLibrary.spawn_split_missiles(w, held[0], cls))
        for actor in unreal.GameplayStatics.get_all_actors_of_class(w, cls):
            if not actor or not unreal.SystemLibrary.is_valid(actor):
                continue
            name = str(actor.get_name())
            if name not in held_names and name not in before_names:
                spawned.append(actor)
        details = []
        for actor in spawned:
            pmc = actor.get_component_by_class(unreal.ProjectileMovementComponent)
            item = {'name': str(actor.get_name()), 'launch_speed': float(actor.get_editor_property('LaunchSpeed'))}
            if pmc:
                item['initial_speed'] = float(pmc.get_editor_property('initial_speed'))
                item['max_speed'] = float(pmc.get_editor_property('max_speed'))
                velocity = pmc.get_editor_property('velocity')
                item['velocity_speed'] = float(velocity.length())
            details.append(item)
        result['actors'] = details
        result['new_count'] = len(spawned)
        result['ok'] = result['spawned'] > 0 and len(spawned) == result['spawned']
except Exception as exc:
    result['error'] = str(exc)[:500]
finally:
    for actor in list(held) + list(spawned):
        try:
            unreal.BigFishRunLibrary.release_opening_projectile(actor)
        except Exception:
            pass
    try:
        unreal.BigFishRunLibrary.set_combat_activation_budget(w, 24)
    except Exception:
        pass
print('POOL_SPLIT_OVERFLOW|' + json.dumps(result))
'''


def replace_tokens(code):
    return (
        code.replace("__CLASS_PATHS__", repr(CLASS_PATHS))
        .replace("__POOL_KEYS__", repr({k: v for k, v in POOL_KEYS.items()}))
    )


def read_state(session):
    return read_marked_state(session, replace_tokens(STATE), MARK)


def wait_for(session, predicate, timeout, description):
    return wait_for_state(lambda: read_state(session), predicate, timeout, description)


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
            return all(
                pool_of(state, key).get("created", 0) > 0
                and pool_of(state, key).get("active", 0) == 0
                for key in POOL_KEYS
            )

        state = wait_for(session, lambda s: bool(s.get("has_world")) and bool(s.get("active")) and ready(s), 120.0, "active run with prewarmed pools")
        first = state["pool"]
        report["first"] = first
        report["first_actors"] = {k: len(v) for k, v in (state.get("actors") or {}).items()}
        for key in POOL_KEYS:
            info = pool_of(state, key)
            if int(info.get("created", 0)) != int(info.get("capacity", -1)):
                failures.append(f"{key} prewarm created {info.get('created')} != capacity {info.get('capacity')}")
            if int(info.get("idle", 0)) != int(info.get("created", -1)):
                failures.append(f"{key} prewarm idle {info.get('idle')} != created {info.get('created')}")
            expected = int(info.get("created", 0))
            actual = len((state.get("actors") or {}).get(key, []))
            if actual != expected:
                failures.append(f"{key} world actor count {actual} != prewarmed {expected}")

        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 20.0)
print('POOL_VERIFY_ACCEL')
""")

        def saw_reuse(s):
            return (
                int(pool_of(s, "opening").get("reuses", 0)) >= 12
                and int(pool_of(s, "xp").get("reuses", 0)) >= 12
                and int(pool_of(s, "enemy").get("reuses", 0)) >= 4
            )

        deadline = time.time() + 150.0
        last = None
        reuse_seen = None
        while time.time() < deadline:
            last = read_state(session)
            if reuse_seen is None and saw_reuse(last):
                reuse_seen = last
                report["during"] = last
                report["reuse_seen_elapsed"] = last.get("elapsed")
            if last.get("ended"):
                break
            time.sleep(0.1)
        if reuse_seen is None:
            report["during"] = last
            failures.append(
                "reuse not observed: "
                + json.dumps({k: {f: pool_of(last, k).get(f) for f in ("acquires", "reuses", "created", "exhausted", "overflow_created", "active", "idle")} for k in POOL_KEYS})
            )
            for key in POOL_KEYS:
                info = pool_of(last, key)
                if int(info.get("reuses", 0)) <= 0:
                    failures.append(f"{key} reuses {info.get('reuses')}")
                if int(info.get("acquires", 0)) < int(info.get("reuses", 0)):
                    failures.append(f"{key} acquires {info.get('acquires')} < reuses {info.get('reuses')}")
                if int(info.get("created", 0)) <= 0:
                    failures.append(f"{key} created count missing")
        report["actors_after"] = {k: len(v) for k, v in (last.get("actors") or {}).items()}

        def reset_after_run(state):
            pool = state.get("pool") or {}
            if not state.get("ended") or int(pool.get("reset_count") or 0) < 1:
                return False
            return all(int(pool_of(state, key).get("active", -1)) == 0 for key in POOL_KEYS)

        try:
            state = wait_for(session, reset_after_run, 150.0, "run end release")
        except Exception as exc:
            failures.append(str(exc)[:400])
            state = read_state(session)
        report["after_run"] = state.get("pool")
        report["after_run_state"] = {k: state.get(k) for k in ("ended", "elapsed", "xp", "kills")}
        if not state.get("ended"):
            failures.append("accelerated run did not end")
        for key in POOL_KEYS:
            info = pool_of(state, key)
            if int(info.get("active", -1)) != 0:
                failures.append(f"{key} active after run end {info.get('active')}")
            if int(info.get("idle", -1)) != int(info.get("created", -2)):
                failures.append(f"{key} idle {info.get('idle')} != created {info.get('created')} after run end")

        idle_tick = parse_mark(session.run(IDLE_TICK_CODE), "POOL_IDLE_TICK|")
        report["idle_tick"] = idle_tick
        if int(idle_tick.get("count", 1)) != 0:
            failures.append(f"idle XP gems still have tick enabled: {idle_tick}")

        session.run("""
import unreal
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_game_world()
unreal.GameplayStatics.set_global_time_dilation(w, 1.0)
print('POOL_VERIFY_NORMAL')
""")

        exhaust = parse_mark(session.run(replace_tokens(EXHAUST)), "POOL_EXHAUST|")
        report["exhaustion"] = exhaust
        for key, item in exhaust.items():
            if item.get("returned") != item.get("requested"):
                failures.append(f"{key} exhaustion returned {item.get('returned')} of {item.get('requested')}")
            if item.get("unique") != item.get("requested"):
                failures.append(f"{key} exhaustion returned duplicate actors {item.get('unique')} of {item.get('requested')}")
            if item.get("overflow_requested", 0) < 1:
                failures.append(f"{key} exhaustion did not request overflow")
            if item.get("overflow_gone") != item.get("overflow_requested"):
                failures.append(f"{key} overflow actors not destroyed on release {item.get('overflow_gone')} of {item.get('overflow_requested')}")
            after = item.get("after") or {}
            if int(after.get("active", -1)) != 0:
                failures.append(f"{key} active after release {after.get('active')}")
            if int(after.get("idle", -1)) != int(after.get("created", -2)):
                failures.append(f"{key} idle {after.get('idle')} != created {after.get('created')} after release")
            if int(after.get("exhausted", 0)) < 1:
                failures.append(f"{key} exhausted counter not incremented")

        state_after = read_state(session)
        report["after_exhaustion"] = state_after.get("pool")
        for key in POOL_KEYS:
            info = pool_of(state_after, key)
            if int(info.get("active", -1)) != 0:
                failures.append(f"{key} active after exhaustion cleanup {info.get('active')}")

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
print('POOL_VERIFY_RESTART')
""")
        state = wait_for(session, lambda s: bool(s.get("has_world")) and bool(s.get("active")) and ready(s), 120.0, "restart with prewarmed pools")
        report["restart"] = state["pool"]
        validity = parse_mark(session.run(END_STATE), "POOL_RESTART_STATE|")
        report["restart_validity"] = validity
        if not validity.get("old_world_gone"):
            failures.append("old PIE world still valid after restart")
        if not validity.get("old_actor_gone"):
            failures.append("old pooled actor still valid after restart")
        if not validity.get("world_changed"):
            failures.append("PIE restart did not create a new world")
        if first.get("world_id") == (state.get("pool") or {}).get("world_id"):
            failures.append("restart pool report kept old world identity")
        for key in POOL_KEYS:
            info = pool_of(state, key)
            if int(info.get("active", -1)) != 0:
                failures.append(f"{key} active on restarted world {info.get('active')}")
            if int(info.get("created", 0)) != int(info.get("capacity", -1)):
                failures.append(f"{key} restarted world created {info.get('created')} != capacity {info.get('capacity')}")
            if int(info.get("acquires", -1)) != 0 or int(info.get("reuses", -1)) != 0:
                failures.append(f"{key} restarted world counters not reset")

        split_overflow = parse_mark(
            session.run(SPLIT_OVERFLOW_CODE.replace("__OPENING_CLASS_PATH__", repr(CLASS_PATHS["opening"]))),
            "POOL_SPLIT_OVERFLOW|",
        )
        report["split_overflow"] = split_overflow
        if not split_overflow.get("ok"):
            failures.append(f"split missile overflow probe failed: {split_overflow}")
        expected_speed = float(split_overflow.get("expected_speed") or 0.0)
        if expected_speed <= 0.0:
            failures.append(f"split missile speed expectation missing: {split_overflow}")
        for actor in split_overflow.get("actors") or []:
            for field in ("launch_speed", "initial_speed", "max_speed", "velocity_speed"):
                value = actor.get(field)
                if value is not None and abs(float(value) - expected_speed) > 0.5:
                    failures.append(f"split overflow {field} {value} != upgraded speed {expected_speed}")

        report["failures"] = failures
        print("PROJECTILE_POOL_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        if failures:
            print("PROJECTILE_POOL_VERIFY_FAIL", len(failures))
            return 1
        print("PROJECTILE_POOL_VERIFY_PASS")
        return 0
    except Exception as exc:
        failures.append(str(exc)[:600])
        report["failures"] = failures
        print("PROJECTILE_POOL_VERIFY_REPORT|" + json.dumps(report, ensure_ascii=False))
        print("PROJECTILE_POOL_VERIFY_FAIL", len(failures))
        return 1
    finally:
        session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
