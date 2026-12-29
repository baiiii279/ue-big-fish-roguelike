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
    cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
    view=gm.get_editor_property('HUDViewRef')
    e=float(gm.get_editor_property('Elapsed'))
    fbst=float(cfg.get_editor_property('FinalBossSpawnTime'))
    bcs=float(cfg.get_editor_property('BossCountdownSeconds'))
    tfst=float(cfg.get_editor_property('TowerFirstSpawnTime'))
    tsi=float(cfg.get_editor_property('TowerSpawnInterval'))
    tts=float(cfg.get_editor_property('TowerToastSeconds'))
    total=int(unreal.BigFishWeaponLibrary.get_tower_total_count(w))
    defeated=int(unreal.BigFishWeaponLibrary.get_tower_defeated_count(w))
    toast_index=int(view.get_editor_property('TowerToastIndex'))
    expected={
        'TxtTime':str(unreal.BigFishRunLibrary.format_run_time(unreal.BigFishRunLibrary.get_global_countdown(e,fbst,bcs))),
        'TxtBossTime':str(unreal.BigFishRunLibrary.format_boss_countdown(unreal.BigFishRunLibrary.get_boss_countdown(e,fbst,bcs))),
        'TxtTower':str(unreal.BigFishRunLibrary.format_tower_progress(defeated,total)),
        'TxtTowerToast':str(unreal.BigFishRunLibrary.format_tower_toast(toast_index,total)),
    }
    return {'elapsed':e,'views':views,'expected':expected,'view_time':float(view.get_editor_property('TimeRemaining')),'view_toast':toast_index,'boss_countdown':float(view.get_editor_property('BossCountdown'))}
'''

SNAPSHOT = PRE + HUD_HELPERS + r'''
import json
print('HUDSTATE|'+json.dumps(collect_hud_state(), ensure_ascii=False))
'''

ADVANCE = PRE + HUD_HELPERS + r'''
import json, time
target=__TARGET__
real_seconds=__REAL_BUDGET__
dilation=__DILATION__
unreal.GameplayStatics.set_global_time_dilation(w,dilation)
started=time.time()
deadline=started+real_seconds
while time.time()<deadline and float(gm.get_editor_property('Elapsed'))<target:
    time.sleep(0.002)
unreal.GameplayStatics.set_global_time_dilation(w,1.0)
time.sleep(0.3)
state=collect_hud_state()
state['target']=target
state['reached']=bool(state['elapsed']>=target)
state['waited']=round(time.time()-started,3)
print('HUDSTATE|'+json.dumps(state, ensure_ascii=False))
'''

BOUNDARY = PRE + r'''
import time, json, unreal
cls=unreal.load_class(None,'/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile_C')
def spawn_projectile(x,y):
    tr=unreal.Transform(location=unreal.Vector(x,y,100.0),rotation=unreal.Rotator(0,0,0),scale=unreal.Vector(1,1,1))
    actor=unreal.GameplayStatics.begin_deferred_actor_spawn_from_class(w,cls,tr,False,False)
    try:
        actor.set_actor_tick_enabled(False)
        actor.set_editor_property('MaxRange',1000000000.0)
        actor.set_editor_property('Life',1000.0)
        actor.set_editor_property('Lifespan',1000.0)
        actor.set_editor_property('InitialLifeSpan',1000.0)
    except Exception:
        pass
    pmc=actor.get_component_by_class(unreal.ProjectileMovementComponent)
    if pmc:
        try:
            pmc.set_editor_property('initial_speed',0.0)
            pmc.set_editor_property('max_speed',0.0)
            pmc.set_editor_property('velocity',unreal.Vector(0.0,0.0,0.0))
            pmc.set_component_tick_enabled(False)
        except Exception:
            pass
    unreal.GameplayStatics.finish_spawning_actor(actor,tr)
    return actor
try:
    inside=spawn_projectile(0.0,0.0)
    outside=spawn_projectile(3970.0,0.0)
    if not unreal.SystemLibrary.is_valid(outside) or not unreal.SystemLibrary.is_valid(inside):
        print('BOUNDARY|'+json.dumps({'ok':False,'error':'spawn_failed'}))
    else:
        t0=float(w.get_time_seconds())
        alive_at_01=False
        destroyed_at=None
        deadline=t0+2.0
        while float(w.get_time_seconds())<deadline:
            valid=unreal.SystemLibrary.is_valid(outside)
            now=float(w.get_time_seconds())
            if not valid:
                destroyed_at=now
                break
            if now-t0>=0.1:
                alive_at_01=True
            time.sleep(0.005)
        inside_alive=bool(unreal.SystemLibrary.is_valid(inside))
        if unreal.SystemLibrary.is_valid(inside):
            inside.destroy()
        if unreal.SystemLibrary.is_valid(outside):
            outside.destroy()
        print('BOUNDARY|'+json.dumps({'ok':True,'t0':t0,'destroyed_at':destroyed_at,'alive_at_01':alive_at_01,'inside_alive':inside_alive,'elapsed':float(w.get_time_seconds())-t0}))
except Exception as exc:
    import traceback
    print('BOUNDARY|'+json.dumps({'ok':False,'error':str(exc),'trace':traceback.format_exc()}))
'''


def marked(output, marker):
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return line[len(marker):]
    raise RuntimeError('missing ' + marker + ' in ' + output[-800:])


def check_hud(session, failures, label, require=None):
    state = json.loads(marked(session.run(SNAPSHOT), 'HUDSTATE|'))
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
    return state


def advance(session, failures, label, target, real_budget, dilation, require=None):
    code = (ADVANCE.replace('__TARGET__', repr(float(target)))
            .replace('__REAL_BUDGET__', repr(float(real_budget)))
            .replace('__DILATION__', repr(float(dilation))))
    state = json.loads(marked(session.run(code), 'HUDSTATE|'))
    views = state.get('views') or {}
    expected = state.get('expected') or {}
    print('HUD', label, json.dumps(state, ensure_ascii=False), flush=True)
    if not state.get('reached'):
        failures.append(f'HUD {label} did not reach {target}, elapse {state.get("elapsed")}')
    for key in ('TxtTime', 'TxtBossTime', 'TxtTower', 'TxtTowerToast'):
        if key not in views:
            failures.append('missing HUD text block ' + key)
        elif views[key] != expected.get(key):
            failures.append(f'HUD {key} at {label}: {views[key]!r} != {expected.get(key)!r}')
    for key, value in (require or {}).items():
        if views.get(key) != value:
            failures.append(f'HUD {key} at {label}: {views.get(key)!r}, expected {value!r}')
    return state


def main():
    failures = []
    session = UESession()
    try:
        session.start(sound=False, wait_seconds=300.0)
        session.run(r'''
import unreal
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth',999999.0)
cfg.set_editor_property('BaseXPToLevel',999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('STARTED')
''')
        deadline = time.time() + 60.0
        while time.time() < deadline:
            out = session.run(PRE + "import json\nprint('ELAPSED|'+json.dumps(float(gm.get_editor_property('Elapsed')) if gm else -1.0))\n")
            if float(marked(out, 'ELAPSED|')) >= 0.5:
                break
            time.sleep(0.1)
        else:
            failures.append('Arena PIE did not start')
            raise SystemExit(1)

        early = check_hud(session, failures, 'early', {'TxtBossTime': '', 'TxtTowerToast': ''})
        boundary = json.loads(marked(session.run(BOUNDARY), 'BOUNDARY|'))
        print('BOUNDARY', json.dumps(boundary), flush=True)
        if not boundary.get('ok'):
            failures.append('boundary probe did not spawn: ' + str(boundary))
        else:
            destroyed = boundary.get('destroyed_at')
            if destroyed is None:
                failures.append('outside projectile was not destroyed within 2s')
            else:
                delay = float(destroyed) - float(boundary['t0'])
                if delay < 0.2:
                    failures.append(f'outside projectile destroyed before 0.25s grace: {delay:.3f}s')
                if delay > 1.2:
                    failures.append(f'outside projectile destroyed too late: {delay:.3f}s')
                if not boundary.get('alive_at_01'):
                    failures.append('outside projectile was not alive at 0.1s')
            if not boundary.get('inside_alive'):
                failures.append('inside projectile was destroyed')

        tower = advance(session, failures, 'tower_toast', 18.02, 10.0, 6.0)
        if not (tower.get('views') or {}).get('TxtTowerToast'):
            failures.append('tower toast text was empty near first tower spawn')
        if not (tower.get('views') or {}).get('TxtTime'):
            failures.append('run time text was empty near first tower spawn')

        later = advance(session, failures, 'after_toast', 21.0, 10.0, 6.0, {'TxtTowerToast': '', 'TxtBossTime': ''})
        if early.get('views', {}).get('TxtTime') == later.get('views', {}).get('TxtTime'):
            failures.append('run time text did not advance with elapsed time')

        boss = advance(session, failures, 'final_boss_countdown', 288.1, 30.0, 20.0)
        if not (boss.get('views') or {}).get('TxtBossTime'):
            failures.append('boss countdown text was empty after final boss spawn time')

        print('FRAME_OVERHEAD_REPORT', json.dumps({'failures': failures}, ensure_ascii=False), flush=True)
        if failures:
            print('FRAME_OVERHEAD_VERIFY_FAIL', len(failures), flush=True)
            return 1
        print('FRAME_OVERHEAD_VERIFY_PASS', flush=True)
        return 0
    except Exception:
        import traceback
        print('FRAME_OVERHEAD_ERROR', traceback.format_exc(), flush=True)
        return 1
    finally:
        session.stop()


if __name__ == '__main__':
    raise SystemExit(main())
