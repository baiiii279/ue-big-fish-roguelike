import json
import time

from ue_session import UESession

PRE = r'''
import unreal
ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w=ues.get_game_world()
gm=unreal.GameplayStatics.get_game_mode(w) if w else None
'''

HUD_HELPERS = r'''
def collect_hud_state():
    views={}
    for tb in unreal.ObjectIterator(unreal.TextBlock):
        try:
            if tb.get_world()==w and str(tb.get_name()) in ('TxtTime','TxtBossTime','TxtTower','TxtTowerToast'):
                views[str(tb.get_name())]=str(tb.get_text())
        except Exception:
            pass
    view=gm.get_editor_property('HUDViewRef')
    elapsed=float(gm.get_editor_property('Elapsed'))
    time_remaining=float(view.get_editor_property('TimeRemaining'))
    boss_countdown=float(view.get_editor_property('BossCountdown'))
    tower_defeated=int(view.get_editor_property('TowerDefeated'))
    tower_total=int(view.get_editor_property('TowerTotal'))
    toast_index=int(view.get_editor_property('TowerToastIndex'))
    expected={
        'TxtTime':str(unreal.BigFishRunLibrary.format_run_time(time_remaining)),
        'TxtBossTime':str(unreal.BigFishRunLibrary.format_boss_countdown(boss_countdown)),
        'TxtTower':str(unreal.BigFishRunLibrary.format_tower_progress(tower_defeated,tower_total)),
        'TxtTowerToast':str(unreal.BigFishRunLibrary.format_tower_toast(toast_index,tower_total)),
    }
    return {'elapsed':elapsed,'active':bool(gm.get_editor_property('bRunActive')),'gate':int(gm.get_editor_property('GateMode')),'views':views,'expected':expected,'view_time':time_remaining,'view_toast':toast_index,'boss_countdown':boss_countdown}
'''

READY = PRE + r'''
import json
print('READY|'+json.dumps({
    'elapsed':float(gm.get_editor_property('Elapsed')) if gm else -1.0,
    'active':bool(gm.get_editor_property('bRunActive')) if gm else False,
    'gate':int(gm.get_editor_property('GateMode')) if gm else -1,
    'ended':bool(gm.get_editor_property('bRunEnded')) if gm else False,
}))
'''

SNAPSHOT = PRE + HUD_HELPERS + r'''
import json
print('HUDSTATE|'+json.dumps(collect_hud_state(), ensure_ascii=False))
'''

PROJECTILES = PRE + r'''
import json
cls=unreal.load_class(None,'/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
actors=[a for a in unreal.GameplayStatics.get_all_actors_of_class(w,cls) if unreal.SystemLibrary.is_valid(a) and bool(unreal.BigFishRunLibrary.is_combat_actor_active(a))] if cls and w else []
print('PROJECTILES|'+json.dumps({'count':len(actors),'names':[str(a.get_path_name()) for a in actors[:8]]}))
'''

BOUNDARY_PREP = PRE + r'''
import json
cls=unreal.load_class(None,'/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
actors=[a for a in unreal.GameplayStatics.get_all_actors_of_class(w,cls) if unreal.SystemLibrary.is_valid(a) and bool(unreal.BigFishRunLibrary.is_combat_actor_active(a))] if cls and w else []
if cls and w:
    for index in range(2 - len(actors)):
        tf=unreal.Transform(location=unreal.Vector(0.0,0.0,0.0),rotation=unreal.Rotator(0.0,0.0,0.0),scale=unreal.Vector(1.0,1.0,1.0))
        extra=unreal.BigFishRunLibrary.acquire_opening_projectile(w,cls,tf,1.0,1800.0)
        if extra:
            actors.append(extra)
if len(actors) < 2:
    print('BOUNDARY_PREP|'+json.dumps({'ok':False,'count':len(actors)}))
else:
    def neutralize(actor, location):
        try:
            actor.set_actor_tick_enabled(False)
        except Exception:
            pass
        try:
            pmc=actor.get_component_by_class(unreal.ProjectileMovementComponent)
            if pmc:
                pmc.set_component_tick_enabled(False)
                pmc.set_editor_property('initial_speed',0.0)
                pmc.set_editor_property('max_speed',0.0)
                pmc.set_editor_property('velocity',unreal.Vector(0.0,0.0,0.0))
        except Exception:
            pass
        try:
            actor.set_actor_enable_collision(False)
        except Exception:
            pass
        try:
            actor.set_life_span(1000.0)
        except Exception:
            pass
        for name, value in (('Life',1000.0),('MaxRange',1000000000.0),('InitialLifeSpan',1000.0)):
            try:
                actor.set_editor_property(name,value)
            except Exception:
                pass
        actor.set_actor_location(location, False, True)
    outside, inside = actors[0], actors[1]
    neutralize(outside, unreal.Vector(3970.0,0.0,100.0))
    neutralize(inside, unreal.Vector(2500.0,0.0,100.0))
    print('BOUNDARY_PREP|'+json.dumps({'ok':True,'t0':float(unreal.GameplayStatics.get_time_seconds(w)),'outside':str(outside.get_path_name()),'inside':str(inside.get_path_name())}))
'''

BOUNDARY_POLL = PRE + r'''
import json
cls=unreal.load_class(None,'/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
paths=set(__PATHS__)
found={}
if cls and w:
    for a in unreal.GameplayStatics.get_all_actors_of_class(w,cls):
        p=str(a.get_path_name())
        if p in paths:
            found[p]=bool(unreal.SystemLibrary.is_valid(a)) and bool(unreal.BigFishRunLibrary.is_combat_actor_active(a))
print('BOUNDARY_STATE|'+json.dumps({'time':float(unreal.GameplayStatics.get_time_seconds(w)),'found':found}))
'''

BOUNDARY_CLEAN = PRE + r'''
import json
cls=unreal.load_class(None,'/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
paths=set(__PATHS__)
if cls and w:
    for a in unreal.GameplayStatics.get_all_actors_of_class(w,cls):
        if str(a.get_path_name()) in paths and unreal.SystemLibrary.is_valid(a):
            try:
                unreal.BigFishRunLibrary.release_opening_projectile(a)
            except Exception:
                try:
                    a.destroy_actor()
                except Exception:
                    pass
print('BOUNDARY_CLEAN|done')
'''


def marked(output, marker):
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return line[len(marker):]
    raise RuntimeError('missing ' + marker + ' in ' + output[-800:])


def read_hud(session):
    return json.loads(marked(session.run(SNAPSHOT), 'HUDSTATE|'))


def verify_hud(failures, label, state, require=None):
    views = state.get('views') or {}
    expected = state.get('expected') or {}
    print('HUD', label, json.dumps(state, ensure_ascii=False), flush=True)
    for key in ('TxtTime', 'TxtBossTime', 'TxtTower', 'TxtTowerToast'):
        if key not in views:
            failures.append('missing HUD text block ' + key)
        elif views[key] != expected.get(key):
            failures.append(f'HUD {key} at {label}: {views[key]!r} != {expected.get(key)!r}')
    for key, value in (require or {}).items():
        if views.get(key) != value:
            failures.append(f'HUD {key} at {label}: {views.get(key)!r}, expected {value!r}')


def advance(session, failures, label, target, timeout, dilation, require=None):
    session.run(PRE + f"unreal.GameplayStatics.set_global_time_dilation(w, {float(dilation)!r})\n")
    started = time.time()
    saw_toast = False
    state = read_hud(session)
    while True:
        views = state.get('views') or {}
        expected = state.get('expected') or {}
        if state.get('view_toast', 0) > 0 and views.get('TxtTowerToast') == expected.get('TxtTowerToast'):
            saw_toast = True
        if float(state.get('elapsed', 0.0)) >= target or time.time() - started >= timeout:
            break
        time.sleep(0.02)
        state = read_hud(session)
    reached = float(state.get('elapsed', 0.0)) >= target
    session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 1.0)\n")
    time.sleep(0.35)
    state = read_hud(session)
    views = state.get('views') or {}
    expected = state.get('expected') or {}
    if state.get('view_toast', 0) > 0 and views.get('TxtTowerToast') == expected.get('TxtTowerToast'):
        saw_toast = True
    state['reached'] = reached
    state['saw_toast'] = saw_toast
    verify_hud(failures, label, state, require)
    if not reached:
        failures.append(f'HUD {label} did not reach {target}, elapse {state.get("elapsed")}')
    return state


def check_boundary(session, failures):
    deadline = time.time() + 10.0
    count = 0
    while time.time() < deadline:
        found = json.loads(marked(session.run(PROJECTILES), 'PROJECTILES|'))
        count = int(found.get('count', 0))
        if count >= 2:
            break
        time.sleep(0.2)
    if count < 2:
        failures.append(f'boundary probe needs two live opening projectiles, saw {count}')
        return
    prep = json.loads(marked(session.run(BOUNDARY_PREP), 'BOUNDARY_PREP|'))
    if not prep.get('ok'):
        failures.append('boundary probe could not prepare projectiles: ' + json.dumps(prep))
        return
    paths = json.dumps([prep['outside'], prep['inside']])
    poll = BOUNDARY_POLL.replace('__PATHS__', paths)
    t0 = float(prep['t0'])
    alive_at_01 = False
    inside_ok = True
    destroyed_at = None
    deadline = time.time() + 3.0
    while time.time() < deadline:
        state = json.loads(marked(session.run(poll), 'BOUNDARY_STATE|'))
        now = float(state['time'])
        present = state.get('found') or {}
        if now - t0 >= 0.1:
            if present.get(prep['outside']):
                alive_at_01 = True
            if not present.get(prep['inside']):
                inside_ok = False
        if not present.get(prep['outside']):
            destroyed_at = now
            break
        time.sleep(0.02)
    state = json.loads(marked(session.run(poll), 'BOUNDARY_STATE|'))
    inside_alive = bool((state.get('found') or {}).get(prep['inside']))
    session.run(BOUNDARY_CLEAN.replace('__PATHS__', paths))
    result = {'t0': t0, 'destroyed_at': destroyed_at, 'alive_at_01': alive_at_01, 'inside_ok': inside_ok, 'inside_alive': inside_alive}
    print('BOUNDARY', json.dumps(result), flush=True)
    if destroyed_at is None:
        failures.append('outside projectile was not destroyed within 3s')
    else:
        delay = destroyed_at - t0
        if delay < 0.2:
            failures.append(f'outside projectile destroyed before 0.25s grace: {delay:.3f}s')
        if delay > 1.2:
            failures.append(f'outside projectile destroyed too late: {delay:.3f}s')
        if not alive_at_01:
            failures.append('outside projectile was not alive at 0.1s')
    if not inside_ok or not inside_alive:
        failures.append('inside projectile was destroyed')


def main():
    failures = []
    session = UESession()
    try:
        session.start(sound=False, wait_seconds=300.0)
        setup_output = session.run(r'''
import unreal
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth',999999.0)
cfg.set_editor_property('BaseXPToLevel',999999)
print('TOAST_SECONDS|'+str(cfg.get_editor_property('TowerToastSeconds')))
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('STARTED')
''')
        toast_seconds = 3.0
        for line in setup_output.splitlines():
            if line.startswith('TOAST_SECONDS|'):
                toast_seconds = float(line.split('|', 1)[1])
        print('TOAST_SECONDS', toast_seconds, flush=True)
        deadline = time.time() + 60.0
        ready = {}
        while time.time() < deadline:
            ready = json.loads(marked(session.run(READY), 'READY|'))
            if ready.get('active') and int(ready.get('gate', -1)) == 0 and float(ready.get('elapsed', 0.0)) >= 0.5:
                break
            time.sleep(0.1)
        else:
            failures.append('Arena PIE did not become active: ' + json.dumps(ready))
            raise SystemExit(1)

        early = read_hud(session)
        verify_hud(failures, 'early', early, {'TxtBossTime': '', 'TxtTowerToast': ''})
        check_boundary(session, failures)

        tower = advance(session, failures, 'tower_toast', 18.02, 25.0, 1.0)
        if not (tower.get('views') or {}).get('TxtTowerToast'):
            failures.append('tower toast text was empty near first tower spawn')
        if not tower.get('saw_toast'):
            failures.append('tower toast text never matched the HUD view during tower spawn')
        if not (tower.get('views') or {}).get('TxtTime'):
            failures.append('run time text was empty near first tower spawn')

        toast_end = 18.02 + max(toast_seconds, 0.5) + 0.5
        later = advance(session, failures, 'after_toast', toast_end, 10.0, 1.0, {'TxtTowerToast': '', 'TxtBossTime': ''})
        if early.get('views', {}).get('TxtTime') == later.get('views', {}).get('TxtTime'):
            failures.append('run time text did not advance with elapsed time')

        boss = advance(session, failures, 'final_boss_countdown', 360.1, 30.0, 20.0)
        if not (boss.get('views') or {}).get('TxtBossTime'):
            failures.append('boss countdown text was empty after final boss spawn time')

        print('FRAME_OVERHEAD_REPORT', json.dumps({'failures': failures}, ensure_ascii=False), flush=True)
        if failures:
            print('FRAME_OVERHEAD_VERIFY_FAIL', len(failures), flush=True)
            return 1
        print('FRAME_OVERHEAD_VERIFY_PASS', flush=True)
        return 0
    except SystemExit:
        print('FRAME_OVERHEAD_REPORT', json.dumps({'failures': failures}, ensure_ascii=False), flush=True)
        print('FRAME_OVERHEAD_VERIFY_FAIL', len(failures), flush=True)
        return 1
    except Exception:
        import traceback
        print('FRAME_OVERHEAD_ERROR', traceback.format_exc(), flush=True)
        return 1
    finally:
        session.stop()


if __name__ == '__main__':
    raise SystemExit(main())
