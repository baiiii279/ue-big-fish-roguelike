import json
import os
import re
import sys
import tempfile
import time

from ue_session import UESession

PRE = r'''
import unreal, json
ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w=ues.get_game_world()
gm=unreal.GameplayStatics.get_game_mode(w) if w else None
p=unreal.GameplayStatics.get_player_pawn(w,0) if w else None
'''

STATE_CODE = PRE + r'''
try:
    actors=unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor)
    pots=[a for a in actors if a.get_class().get_name()=='BigFishHealthPotion']
    gpts=sum(1 for a in actors if a.get_class().get_name()=='BP_Enemy_GPT_C')
    pl=p.get_actor_location()
    cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
    contact_damage=float(cfg.get_editor_property('EnemyContactDamage'))
    contact_enemies=0
    small=0
    for a in actors:
        if a.get_class().get_name() not in ('BP_Enemy_Normal_C','BP_Enemy_Fast_C','BP_Enemy_Heavy_C'):
            continue
        small+=1
        try:
            al=a.get_actor_location()
            dx=float(al.x)-float(pl.x)
            dy=float(al.y)-float(pl.y)
            radius=float(a.get_editor_property('ContactRadius'))+5.0
            if dx*dx+dy*dy<=radius*radius:
                contact_enemies+=1
        except Exception:
            pass
    print('PSTATE|'+json.dumps({'elapsed':round(float(gm.get_editor_property('Elapsed')),3),'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth')),'potions':[[round(a.get_actor_location().x,2),round(a.get_actor_location().y,2),round(a.get_actor_location().z,2)] for a in pots],'player':[round(pl.x,2),round(pl.y,2),round(pl.z,2)],'gpts':gpts,'small':small,'active':bool(gm.get_editor_property('bRunActive')),'possessed':bool(gm.get_editor_property('bPawnPossessed')),'ref':bool(gm.get_editor_property('PlayerCharacterRef')),'contact_damage':contact_damage,'contact_enemies':contact_enemies}))
except Exception as e:
    print('PSTATE|'+json.dumps({'error':str(e)[:200]}))
'''

WARN_CODE = PRE + r'''
try:
    actors=unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor)
    found=[]
    for a in actors:
        if a.get_class().get_name()!='BP_GptSkillWarning_C':
            continue
        try:
            shape=str(a.get_editor_property('Shape'))
            count=int(a.get_editor_property('LineCount'))
            if count<=0:
                continue
            lines=[]
            for c in a.get_components_by_class(unreal.StaticMeshComponent):
                name=c.get_name()
                if not name.startswith('WarningLine'):
                    continue
                visible=False
                try:
                    visible=bool(c.is_visible())
                except Exception:
                    visible=bool(c.get_editor_property('visible'))
                if not visible:
                    continue
                r=c.get_editor_property('relative_rotation')
                s=c.get_editor_property('relative_scale3d')
                lines.append({'name':name,'yaw':float(r.yaw),'sx':float(s.x),'sy':float(s.y)})
            found.append({'shape':shape,'count':count,'range':float(a.get_editor_property('Range')),'spread':float(a.get_editor_property('SpreadDegrees')),'lines':lines})
        except Exception:
            pass
    print('WARN|'+json.dumps(found))
except Exception as e:
    print('WARN|'+json.dumps({'error':str(e)[:200]}))
'''

HUD_HEALTH_CODE = PRE + r'''
import json
if not w or not gm:
    print('HUDHEALTH|'+json.dumps({'no_game':True}))
else:
    try:
        data={'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth')),'active':bool(gm.get_editor_property('bRunActive')),'gate':int(gm.get_editor_property('GateMode')),'text':None,'bar':None}
        for tb in unreal.ObjectIterator(unreal.TextBlock):
            try:
                if tb.get_world()==w and str(tb.get_name())=='TxtHealth':
                    data['text']=str(tb.get_text())
            except Exception:
                pass
        for bar in unreal.ObjectIterator(unreal.ProgressBar):
            try:
                if bar.get_world()==w and str(bar.get_name())=='BarHealth':
                    data['bar']=float(bar.get_editor_property('percent'))
            except Exception:
                pass
        print('HUDHEALTH|'+json.dumps(data, ensure_ascii=False))
    except Exception as e:
        print('HUDHEALTH|'+json.dumps({'error':str(e)[:200]}))
'''


def state(session):
    output = session.run(STATE_CODE)
    for line in output.splitlines():
        if line.startswith("PSTATE|"):
            return json.loads(line[len("PSTATE|"):])
    raise RuntimeError("No PSTATE output: " + output[-500:])


def warnings(session):
    output = session.run(WARN_CODE)
    for line in output.splitlines():
        if line.startswith("WARN|"):
            value = json.loads(line[len("WARN|"):])
            return value if isinstance(value, list) else []
    return []


def hud_health(session):
    output = session.run(HUD_HEALTH_CODE)
    for line in output.splitlines():
        if line.startswith("HUDHEALTH|"):
            return json.loads(line[len("HUDHEALTH|"):])
    raise RuntimeError("No HUDHEALTH output: " + output[-500:])


def set_dilation(session, value):
    session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, " + str(value) + ")\n")


def angle_delta(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def check_lines(item):
    problems = []
    count = int(item.get("count", 0))
    lines = item.get("lines", [])
    if len(lines) != count:
        problems.append(f"line component count {len(lines)} != LineCount {count}")
    spread = float(item.get("spread", 0.0))
    for line in lines:
        try:
            index = int(line["name"][len("WarningLine"):])
        except ValueError:
            problems.append(f"bad line name {line.get('name')}")
            continue
        if "RING" in item["shape"].upper():
            expected = 360.0 * index / max(count, 1)
        else:
            expected = -spread * 0.5 + spread * index / (count - 1) if count > 1 else 0.0
        if angle_delta(float(line["yaw"]), expected) > 0.5:
            problems.append(f"{line['name']} yaw {line['yaw']} != {expected}")
        if abs(float(line["sx"]) * 100.0 - float(item["range"])) > 0.5:
            problems.append(f"{line['name']} length {float(line['sx']) * 100.0} != range {item['range']}")
        if abs(float(line["sy"]) * 200.0 - 12.0) > 0.5:
            problems.append(f"{line['name']} width {float(line['sy']) * 200.0} != 12")
    return problems


def wait_until(session, predicate, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = state(session)
        if "error" not in current and predicate(current):
            return current
        time.sleep(0.05)
    raise RuntimeError("Timed out waiting for game state")


def isolate_contact_damage(session):
    session.run(PRE + r'''
import unreal
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('EnemyContactDamage',0.0)
for a in unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor):
    if a.get_class().get_name() not in ('BP_Enemy_Normal_C','BP_Enemy_Fast_C','BP_Enemy_Heavy_C'):
        continue
    try:
        a.set_editor_property('ContactDamage',0.0)
    except Exception:
        pass
print('CONTACT_ISOLATED')
''')


def bring_contact_enemy(session):
    return session.run(PRE + r'''
import json
import unreal
actors=unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor)
candidates=[a for a in actors if a.get_class().get_name() in ('BP_Enemy_Normal_C','BP_Enemy_Fast_C','BP_Enemy_Heavy_C')]
candidates.sort(key=lambda a: 0 if a.get_class().get_name()=='BP_Enemy_Heavy_C' else 1)
pl=p.get_actor_location()
if candidates:
    target=candidates[0]
    try:
        target.set_editor_property('MaxHealth',1000000.0)
        target.set_editor_property('Health',1000000.0)
    except Exception:
        pass
    target.set_actor_location(unreal.Vector(pl.x+20.0,pl.y,pl.z),False,True)
    print('CONTACT_BRING|'+json.dumps({'name':str(target.get_name()),'class':target.get_class().get_name(),'candidates':len(candidates)}))
else:
    print('CONTACT_BRING|'+json.dumps({'candidates':0}))
''')


def verify_player_hud(session):
    failures = []
    report = {}
    setup = session.run(PRE + r'''
import json
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
keys=['PlayerMaxHealth','EnemyContactDamage','SpawnProtectSeconds','PlayerHurtInvuln','UpgradeMaxHealthAdd','TowerBuffHealthAdd','BaseXPToLevel']
print('HUDCFG|'+json.dumps({k:cfg.get_editor_property(k) for k in keys}))
cfg.set_editor_property('EnemyContactDamage',0.0)
cfg.set_editor_property('SpawnProtectSeconds',0.0)
cfg.set_editor_property('PlayerHurtInvuln',0.0)
cfg.set_editor_property('BaseXPToLevel',999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('HUD_PIE_STARTED')
''')
    config = {}
    for line in setup.splitlines():
        if line.startswith("HUDCFG|"):
            config = json.loads(line[len("HUDCFG|"):])
    report["config"] = config
    initial_max = float(config.get("PlayerMaxHealth", 20.0))

    def matches(current, health, max_health):
        try:
            if abs(float(current.get("health", 0.0)) - health) > 1e-5:
                return False
            if abs(float(current.get("max", 0.0)) - max_health) > 1e-5:
                return False
            bar = current.get("bar")
            if bar is None or abs(float(bar) - health / max_health) > 1e-3:
                return False
            shown = str(current.get("text", "")).replace(" ", "").split("/")
            if len(shown) != 2:
                return False
            return abs(float(shown[0]) - health) <= 0.0051 and abs(float(shown[1]) - max_health) <= 0.0051
        except (TypeError, ValueError, ZeroDivisionError):
            return False

    def wait_for(predicate, timeout=10.0):
        deadline = time.time() + timeout
        current = {"no_game": True}
        while time.time() < deadline:
            current = hud_health(session)
            if "no_game" not in current and "error" not in current and predicate(current):
                return current
            time.sleep(0.05)
        return current

    def check(label, current, health, max_health):
        expected = f"{health:.2f}/{max_health:.2f}"
        text = current.get("text")
        report[label] = current
        print("HUD_HEALTH", label, json.dumps(current, ensure_ascii=False), flush=True)
        if "no_game" in current or "error" in current:
            failures.append(f"HUD health {label}: no game state ({current})")
            return
        if text != expected:
            failures.append(f"HUD health text at {label}: {text!r}, expected {expected!r}")
        if not isinstance(text, str) or re.fullmatch(r"[0-9]+\.[0-9]{2}/[0-9]+\.[0-9]{2}", text) is None:
            failures.append(f"HUD health text at {label} is not fixed two decimals: {text!r}")
        if abs(float(current.get("health", 0.0)) - health) > 1e-5:
            failures.append(f"stored health at {label}: {current.get('health')} != {health}")
        if abs(float(current.get("max", 0.0)) - max_health) > 1e-5:
            failures.append(f"stored max health at {label}: {current.get('max')} != {max_health}")
        bar = current.get("bar")
        if bar is None or abs(float(bar) - health / max_health) > 1e-3:
            failures.append(f"HUD health bar at {label}: {bar} != {health / max_health}")

    initial = wait_for(lambda x: x.get("active") and x.get("gate") == 0 and matches(x, initial_max, initial_max), 90.0)
    check("initial", initial, initial_max, initial_max)
    if "no_game" not in initial and "error" not in initial:
        health0 = float(initial.get("health", initial_max))
        max0 = float(initial.get("max", initial_max))
        if abs(health0 - max0) > 1e-6:
            failures.append(f"initial health {health0} != initial max {max0}")
        session.run(PRE + "unreal.BigFishRunLibrary.apply_player_damage_from_world(w, 3.37)\n")
        damage_health = health0 - 3.37
        damage = wait_for(lambda x: matches(x, damage_health, max0), 5.0)
        check("damage", damage, damage_health, max0)
        heal_health = damage_health + 1.234
        session.run(PRE + "unreal.BigFishRunLibrary.heal_player(w, 1.234)\n")
        heal = wait_for(lambda x: matches(x, heal_health, max0), 5.0)
        check("heal", heal, heal_health, max0)
        upgrade_add = float(config.get("UpgradeMaxHealthAdd", 0.0))
        upgrade_out = session.run(PRE + "print('UPGRADE_OK|'+str(unreal.BigFishWeaponLibrary.apply_upgrade_option(w, 1)))\n")
        if "UPGRADE_OK|True" not in upgrade_out:
            failures.append("health upgrade entry returned false")
        upgrade_health = heal_health + upgrade_add
        upgrade_max = max0 + upgrade_add
        upgrade = wait_for(lambda x: matches(x, upgrade_health, upgrade_max), 5.0)
        check("max_health_upgrade", upgrade, upgrade_health, upgrade_max)
        tower_add = float(config.get("TowerBuffHealthAdd", 0.0))
        tower_out = session.run(PRE + "print('TOWER_OK|'+str(unreal.BigFishWeaponLibrary.apply_tower_buff_option(w, 4)))\n")
        if "TOWER_OK|True" not in tower_out:
            failures.append("tower health buff entry returned false")
        tower_health = upgrade_health + tower_add
        tower_max = upgrade_max + tower_add
        tower = wait_for(lambda x: matches(x, tower_health, tower_max), 5.0)
        check("tower_health_buff", tower, tower_health, tower_max)
    session.run(PRE + r'''
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
print('HUD_PIE_END_REQUESTED')
''')
    deadline = time.time() + 20.0
    playing = True
    while time.time() < deadline:
        output = session.run(PRE + "print('INPLAY|'+str(unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).is_in_play_in_editor()))\n")
        playing = "INPLAY|True" in output
        if not playing:
            break
        time.sleep(0.1)
    if playing:
        failures.append("HUD verification PIE did not end")
    restore = ["cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))"]
    for key, value in config.items():
        restore.append(f"cfg.set_editor_property({key!r}, {value!r})")
    restore.append("print('HUD_CONFIG_RESTORED')")
    session.run(PRE + "\n".join(restore) + "\n")
    print("HUD_HEALTH_REPORT", json.dumps(report, ensure_ascii=False), flush=True)
    return failures


HEALTH_GROWTH_CODE = PRE + r'''
import json
import unreal
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
result={'config':{'UpgradeMaxHealthAdd':float(cfg.get_editor_property('UpgradeMaxHealthAdd')),'TowerBuffHealthAdd':float(cfg.get_editor_property('TowerBuffHealthAdd'))}}
def health_snapshot():
    return {'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth'))}
def find_option(card_id):
    for slot in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        comp=gm.get_editor_property(slot)
        if comp and int(comp.get_editor_property('optionId'))==card_id:
            return {'title':str(comp.get_editor_property('title')),'description':str(comp.get_editor_property('description')),'maxLv':int(comp.get_editor_property('maxLv'))}
    return None
try:
    step=float(lib.get_weapon_damage_upgrade_step(w))
    level=int(lib.get_weapon_damage_upgrade_level(w))
    result['health_option']=None
    for _ in range(200):
        if not lib.fill_upgrade_options(w,step,level):
            result['fill_upgrade_error']=True
            break
        found=find_option(1)
        if found:
            result['health_option']=found
            break
    result['health_steps']=[]
    for _ in range(2):
        before=health_snapshot()
        ok=bool(lib.apply_upgrade_option(w,1))
        after=health_snapshot()
        result['health_steps'].append({'ok':ok,'before':before,'after':after,'level':int(lib.get_run_upgrade_level(w,1))})
    result['tower_option']=None
    for _ in range(200):
        if not lib.fill_tower_buff_options(w):
            result['fill_tower_error']=True
            break
        found=find_option(4)
        if found:
            result['tower_option']=found
            break
    result['tower_steps']=[]
    for _ in range(2):
        before=health_snapshot()
        ok=bool(lib.apply_tower_buff_option(w,4))
        after=health_snapshot()
        result['tower_steps'].append({'ok':ok,'before':before,'after':after,'stacks':int(lib.get_tower_buff_stacks(w,4))})
    result['lifesteal_fraction']=float(lib.get_run_lifesteal_fraction(w))
except Exception as exc:
    result['error']=str(exc)[:400]
print('HEALTH_GROWTH|'+json.dumps(result,ensure_ascii=False))
'''


def check_health_growth(session):
    failures = []
    output = session.run(HEALTH_GROWTH_CODE)
    report = None
    for line in output.splitlines():
        if line.startswith("HEALTH_GROWTH|"):
            report = json.loads(line[len("HEALTH_GROWTH|"):])
    if report is None:
        return ["health growth probe produced no result: " + output[-400:]], None
    if report.get("error"):
        return ["health growth probe failed: " + report["error"]], report
    option = report.get("health_option")
    if not option:
        failures.append(f"生命强化 did not appear in the upgrade choices: {report}")
    else:
        if option.get("title") != "生命强化":
            failures.append(f"生命强化 title: {option.get('title')!r}")
        if option.get("description") != "生命上限 +8／级":
            failures.append(f"生命强化 description: {option.get('description')!r}")
    steps = report.get("health_steps") or []
    if len(steps) != 2:
        failures.append(f"生命强化 was not applied twice: {report}")
    for index, item in enumerate(steps):
        if not item.get("ok"):
            failures.append(f"生命强化 apply {index + 1} failed")
        if item.get("level") != index + 1:
            failures.append(f"生命强化 level after apply {index + 1}: {item.get('level')}")
        for field in ("health", "max"):
            delta = float(item["after"][field]) - float(item["before"][field])
            if abs(delta - 8.0) > 1e-6:
                failures.append(f"生命强化 {field} delta after apply {index + 1}: expected 8, got {delta}")
    option = report.get("tower_option")
    if not option:
        failures.append(f"健体 did not appear in the tower rewards: {report}")
    else:
        if option.get("title") != "健体":
            failures.append(f"健体 title: {option.get('title')!r}")
        if option.get("description") != "生命上限与当前生命 +12／层":
            failures.append(f"健体 description: {option.get('description')!r}")
    steps = report.get("tower_steps") or []
    if len(steps) != 2:
        failures.append(f"健体 was not applied twice: {report}")
    for index, item in enumerate(steps):
        if not item.get("ok"):
            failures.append(f"健体 apply {index + 1} failed")
        if item.get("stacks") != index + 1:
            failures.append(f"健体 stacks after apply {index + 1}: {item.get('stacks')}")
        for field in ("health", "max"):
            delta = float(item["after"][field]) - float(item["before"][field])
            if abs(delta - 12.0) > 1e-6:
                failures.append(f"健体 {field} delta after apply {index + 1}: expected 12, got {delta}")
    if abs(float(report.get("lifesteal_fraction", -1.0))) > 1e-9:
        failures.append(f"lifesteal must stay disabled, got {report.get('lifesteal_fraction')}")
    return failures, report


LIFE_REPLY_ID = 13
LIFE_REPLY_DESCRIPTION = "每 10 秒回复 1 点生命，仅限一次"
LIFE_CONFIG_KEYS = (
    "UpgradeWeightLifeReply",
    "UpgradeLifeReplyInterval",
    "UpgradeLifeReplyAmount",
    "UpgradeLifeReplyMaxStacks",
    "MaxUpgradeLevel",
    "UpgradeMaxHealthAdd",
    "TowerBuffHealthAdd",
    "UpgradeWeightLifesteal",
    "TowerBuffWeightLifesteal",
    "UpgradeLifestealAdd",
    "TowerBuffLifestealPct",
    "EnemyContactDamage",
)

LIFE_STATE_CODE = PRE + r'''
import json
try:
    print('LIFE_STATE|'+json.dumps({
        'elapsed': float(gm.get_editor_property('Elapsed')),
        'health': float(gm.get_editor_property('Health')),
        'max': float(gm.get_editor_property('MaxHealth')),
        'level': int(unreal.BigFishWeaponLibrary.get_run_upgrade_level(w, 13)),
        'lifesteal_level': int(unreal.BigFishWeaponLibrary.get_run_upgrade_level(w, 12)),
        'lifesteal': float(unreal.BigFishWeaponLibrary.get_run_lifesteal_fraction(w)),
        'active': bool(gm.get_editor_property('bRunActive')),
        'ended': bool(gm.get_editor_property('bRunEnded')),
        'paused': bool(gm.get_editor_property('bManualPaused')),
        'levelup': bool(gm.get_editor_property('bLevelUpOpen')),
        'gate': int(gm.get_editor_property('GateMode')),
        'tower_open': bool(unreal.BigFishWeaponLibrary.is_tower_reward_open(w)),
    }))
except Exception as exc:
    print('LIFE_STATE|'+json.dumps({'error': str(exc)[:400]}))
'''


def life_mark(output, marker):
    for line in output.splitlines():
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise RuntimeError("missing " + marker + " in: " + output[-600:])


def life_state(session):
    report = life_mark(session.run(LIFE_STATE_CODE), "LIFE_STATE|")
    if report.get("error"):
        raise RuntimeError("life state failed: " + report["error"])
    return report


def life_wait(session, predicate, timeout):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = life_state(session)
        if predicate(last):
            return last
        time.sleep(0.02)
    raise RuntimeError("Timed out waiting for life reply state: " + json.dumps(last))


def stop_life_pie(session):
    session.run(PRE + "unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()\nprint('LIFE_PIE_END')\n")
    deadline = time.time() + 30.0
    while time.time() < deadline:
        output = session.run(PRE + "ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)\nprint('LIFE_WORLD|'+('1' if ues.get_game_world() else '0'))\n")
        if any(line.strip() == "LIFE_WORLD|0" for line in output.splitlines()):
            return True
        time.sleep(0.1)
    return False


def begin_life_pie(session, values):
    payload = json.dumps(values)
    session.run(PRE + r'''
import json
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
for key, value in json.loads(__VALUES__).items():
    cfg.set_editor_property(key, value)
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('LIFE_PIE_BEGIN')
'''.replace("__VALUES__", repr(payload)))
    wait_until(session, lambda x: x["elapsed"] > 0.2, 60)
    wait_until(session, lambda x: x["active"] and x["possessed"] and x["ref"] and x["health"] > 0.0, 25)


def collect_life_samples(session, target, timeout):
    samples = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = life_state(session)
        samples.append(current)
        if float(current["health"]) >= target - 1e-6:
            return samples
        time.sleep(0.02)
    raise RuntimeError("Timed out waiting for life reply health target " + str(target))


def check_life_timing(samples, start, first_index, count, e0, interval, tolerance, label, failures, cap=None):
    evidence = []
    for offset in range(count):
        tick_index = first_index + offset
        expected = start + offset + 1.0
        if cap is not None and expected > cap:
            expected = cap
        due = e0 + interval * tick_index
        hit = None
        prior = None
        for index, sample in enumerate(samples):
            if float(sample["health"]) >= expected - 1e-6:
                hit = sample
                prior = samples[index - 1] if index > 0 else None
                break
        if hit is None:
            failures.append(f"{label} tick {tick_index} did not reach {expected}: {samples[-1] if samples else None}")
            continue
        if abs(float(hit["health"]) - expected) > 1e-6:
            failures.append(f"{label} tick {tick_index} health: expected {expected}, got {hit['health']}")
        if float(hit["elapsed"]) < due - 1e-4:
            failures.append(f"{label} tick {tick_index} fired early at {hit['elapsed']} (due {due})")
        if float(hit["elapsed"]) > due + tolerance:
            failures.append(f"{label} tick {tick_index} fired late at {hit['elapsed']} (due {due})")
        if prior is not None:
            if float(prior["elapsed"]) >= due - 1e-4:
                failures.append(f"{label} tick {tick_index} not applied while elapsed {prior['elapsed']} was past due {due}")
            prior_expected = start + offset
            if cap is not None and prior_expected > cap:
                prior_expected = cap
            if abs(float(prior["health"]) - prior_expected) > 1e-6:
                failures.append(f"{label} tick {tick_index} prior health: expected {prior_expected}, got {prior['health']}")
        evidence.append({"tick": tick_index, "due": round(due, 4), "elapsed": round(float(hit["elapsed"]), 4), "health": float(hit["health"])})
    return evidence


def read_life_defaults(session):
    output = session.run(PRE + r'''
import json
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
values={}
missing=[]
for key in json.loads(__KEYS__):
    try:
        values[key]=cfg.get_editor_property(key)
    except Exception:
        missing.append(key)
print('LIFE_DEFAULTS|'+json.dumps({'values': values, 'missing': missing}))
'''.replace("__KEYS__", repr(json.dumps(list(LIFE_CONFIG_KEYS)))))
    return life_mark(output, "LIFE_DEFAULTS|")


def run_life_reply_checks(session):
    failures = []
    report = {}
    defaults_info = read_life_defaults(session)
    defaults = defaults_info.get("values") or {}
    missing = defaults_info.get("missing") or []
    report["config"] = defaults
    if missing:
        failures.append("missing life reply config fields: " + ", ".join(missing))
        return failures, report
    expected_defaults = {
        "UpgradeWeightLifeReply": 1.0,
        "UpgradeLifeReplyInterval": 10.0,
        "UpgradeLifeReplyAmount": 1.0,
        "UpgradeLifeReplyMaxStacks": 1,
    }
    for key, expected in expected_defaults.items():
        actual = defaults.get(key)
        if actual is None or abs(float(actual) - float(expected)) > 1e-9:
            failures.append(f"config {key}: expected {expected}, got {actual}")
    for key in ("UpgradeWeightLifesteal", "TowerBuffWeightLifesteal", "UpgradeLifestealAdd", "TowerBuffLifestealPct"):
        if abs(float(defaults.get(key) or 0.0)) > 1e-9:
            failures.append(f"lifesteal config {key} must stay disabled: {defaults.get(key)}")
    original_contact = float(defaults.get("EnemyContactDamage") or 0.0)
    report["original_contact_damage"] = original_contact
    restore_values = {key: defaults[key] for key in LIFE_CONFIG_KEYS if key != "EnemyContactDamage"}
    restore_values["EnemyContactDamage"] = original_contact
    started = False
    try:
        phase_values = {key: defaults[key] for key in LIFE_CONFIG_KEYS if key not in ("EnemyContactDamage", "PlayerMaxHealth", "BaseXPToLevel")}
        phase_values.update({"EnemyContactDamage": 0.0, "PlayerMaxHealth": 999999.0, "BaseXPToLevel": 999999})
        started = True
        begin_life_pie(session, phase_values)
        pool = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gi=unreal.GameplayStatics.get_game_instance(w)
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId')),'title':str(component.get_editor_property('title')),'description':str(component.get_editor_property('description')),'maxLv':int(component.get_editor_property('maxLv')),'currentLv':int(component.get_editor_property('currentLv'))})
    return result
original_weapon=int(gi.get_editor_property('StartWeaponId'))
cfg.set_editor_property('UpgradeWeightLifeReply', 1000.0)
result={'routes':{}}
for choice in (0,1):
    gi.set_editor_property('StartWeaponId', choice)
    step=float(lib.get_weapon_damage_upgrade_step(w))
    level=int(lib.get_weapon_damage_upgrade_level(w))
    seen=set()
    info=None
    found=0
    nonbase=[]
    for _ in range(12):
        if not bool(lib.fill_upgrade_options(w, step, level)):
            break
        for item in options():
            seen.add(item['id'])
            if item['id']==13:
                found+=1
                if info is None:
                    info=item
            if item['id'] in (3,4,5,6,7,8,9):
                nonbase.append(item['maxLv'])
    result['routes'][str(choice)]={'found':found,'seen':sorted(seen),'info':info,'nonbase':sorted(set(nonbase))}
gi.set_editor_property('StartWeaponId', 0)
tower=set()
tower_titles={}
tower_error=None
for _ in range(60):
    if not bool(lib.fill_tower_buff_options(w)):
        tower_error='fill_failed'
        break
    for item in options():
        tower.add(item['id'])
        tower_titles[item['id']]=item['title']
result['tower_ids']=sorted(tower)
result['tower_titles']=tower_titles
result['tower_error']=tower_error
result['level']=int(lib.get_run_upgrade_level(w, 13))
result['lifesteal_level']=int(lib.get_run_upgrade_level(w, 12))
result['lifesteal']=float(lib.get_run_lifesteal_fraction(w))
result['lifesteal_weight']=float(cfg.get_editor_property('UpgradeWeightLifesteal'))
result['tower_lifesteal_weight']=float(cfg.get_editor_property('TowerBuffWeightLifesteal'))
cfg.set_editor_property('UpgradeWeightLifeReply', defaults_weight)
gi.set_editor_property('StartWeaponId', original_weapon)
print('LIFE_POOL|'+json.dumps(result,ensure_ascii=False))
'''.replace("defaults_weight", repr(float(defaults["UpgradeWeightLifeReply"])))), "LIFE_POOL|")
        report["pool"] = pool
        for choice in ("0", "1"):
            route = (pool.get("routes") or {}).get(choice) or {}
            info = route.get("info")
            if not info:
                failures.append(f"生命回复 did not appear in weapon route {choice} upgrade choices: {route}")
            else:
                if info.get("title") != "生命回复":
                    failures.append(f"生命回复 title in route {choice}: {info.get('title')!r}")
                if info.get("description") != LIFE_REPLY_DESCRIPTION:
                    failures.append(f"生命回复 description in route {choice}: {info.get('description')!r}")
                if int(info.get("maxLv", -1)) != 1:
                    failures.append(f"生命回复 maxLv in route {choice}: {info.get('maxLv')}")
                if int(info.get("currentLv", -1)) != 0:
                    failures.append(f"生命回复 currentLv in route {choice}: {info.get('currentLv')}")
            if int(route.get("found", 0)) < 2:
                failures.append(f"生命回复 lost eligibility without being selected in route {choice}: {route}")
            if 12 in (route.get("seen") or []):
                failures.append(f"lifesteal appeared in weapon route {choice} upgrade pool")
            nonbase = route.get("nonbase") or []
            if not nonbase or any(int(value) != 3 for value in nonbase):
                failures.append(f"non-base upgrade maxLv changed in route {choice}: {nonbase}")
        tower_ids = pool.get("tower_ids") or []
        if 13 in tower_ids:
            failures.append(f"生命回复 appeared in tower reward pool: {tower_ids}")
        if 2 in tower_ids:
            failures.append(f"lifesteal tower reward appeared: {tower_ids}")
        if pool.get("tower_error"):
            failures.append(f"tower reward fill failed: {pool.get('tower_error')}")
        if int(pool.get("level", -1)) != 0:
            failures.append(f"life reply level before selection: {pool.get('level')}")
        if abs(float(pool.get("lifesteal", 1.0))) > 1e-9 or int(pool.get("lifesteal_level", -1)) != 0:
            failures.append(f"lifesteal must stay disabled: level={pool.get('lifesteal_level')} fraction={pool.get('lifesteal')}")

        opened = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
cfg.set_editor_property('UpgradeWeightLifeReply', 1000.0)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId')),'title':str(component.get_editor_property('title')),'description':str(component.get_editor_property('description')),'maxLv':int(component.get_editor_property('maxLv'))})
    return result
step=float(lib.get_weapon_damage_upgrade_step(w))
level=int(lib.get_weapon_damage_upgrade_level(w))
found=None
for _ in range(10):
    if not bool(lib.fill_upgrade_options(w, step, level)):
        break
    matches=[item for item in options() if item['id']==13]
    if matches:
        found=matches[0]
        break
gm.set_editor_property('bLevelUpOpen', True)
gm.set_editor_property('GateMode', 2)
print('LIFE_LEVEL_OPEN|'+json.dumps({'found':found,'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'level':int(lib.get_run_upgrade_level(w,13))},ensure_ascii=False))
'''), "LIFE_LEVEL_OPEN|")
        if not opened.get("found"):
            failures.append(f"life reply option was not present for the selection gate: {opened}")
        if abs(float(opened.get("elapsed", 1.0)) - (-1000.0)) > 1e-6:
            failures.append(f"level-up gate did not hold elapsed: {opened}")
        time.sleep(0.6)
        held = life_state(session)
        report["levelup_gate"] = held
        if abs(held["elapsed"] - (-1000.0)) > 1e-6 or not held["levelup"] or held["gate"] != 2:
            failures.append(f"level-up gate did not freeze elapsed: {held}")
        if held["health"] != 50.0 or held["level"] != 0:
            failures.append(f"level-up gate changed health or consumed eligibility: {held}")

        applied = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('bLevelUpOpen', False)
gm.set_editor_property('GateMode', 0)
unreal.GameplayStatics.set_global_time_dilation(w, 2.0)
t0=float(gm.get_editor_property('Elapsed'))
ok=bool(lib.apply_upgrade_option(w, 13))
t1=float(gm.get_editor_property('Elapsed'))
cfg.set_editor_property('UpgradeWeightLifeReply', __DEFAULT_WEIGHT__)
second=bool(lib.apply_upgrade_option(w, 13))
level=int(lib.get_run_upgrade_level(w, 13))
cfg.set_editor_property('UpgradeWeightLifeReply', 1000.0)
step=float(lib.get_weapon_damage_upgrade_step(w))
lv=int(lib.get_weapon_damage_upgrade_level(w))
post_found=0
post_seen=set()
for _ in range(20):
    if not bool(lib.fill_upgrade_options(w, step, lv)):
        break
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            value=int(component.get_editor_property('optionId'))
            post_seen.add(value)
            if value==13:
                post_found+=1
cfg.set_editor_property('UpgradeWeightLifeReply', __DEFAULT_WEIGHT__)
print('LIFE_APPLIED|'+json.dumps({'ok':ok,'second':second,'level':level,'t0':t0,'t1':t1,'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth')),'post_found':post_found,'post_seen':sorted(post_seen),'lifesteal':float(lib.get_run_lifesteal_fraction(w)),'lifesteal_level':int(lib.get_run_upgrade_level(w,12))},ensure_ascii=False))
'''.replace("__DEFAULT_WEIGHT__", repr(float(defaults["UpgradeWeightLifeReply"])))), "LIFE_APPLIED|")
        report["applied"] = applied
        if not applied.get("ok") or int(applied.get("level", 0)) != 1:
            failures.append(f"life reply apply failed: {applied}")
        if applied.get("second"):
            failures.append("life reply was applied more than once")
        if abs(float(applied.get("t0", 0.0)) - float(applied.get("t1", 1.0))) > 1e-9 or abs(float(applied.get("t0", 0.0)) + 1000.0) > 1e-6:
            failures.append(f"life reply acquisition time changed during selection: {applied}")
        if int(applied.get("post_found", 1)) != 0 or 13 in (applied.get("post_seen") or []):
            failures.append(f"life reply still appeared after acquisition: {applied}")
        if abs(float(applied.get("lifesteal", 1.0))) > 1e-9 or int(applied.get("lifesteal_level", -1)) != 0:
            failures.append(f"life reply acquisition enabled lifesteal: {applied}")
        e0 = float(applied.get("t0", -1000.0))

        samples = collect_life_samples(session, 52.0, 60.0)
        report["default_timing"] = check_life_timing(samples, 50.0, 1, 2, e0, 10.0, 2.5, "生命回复", failures)

        ended = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 40.0)
gm.set_editor_property('bRunEnded', True)
gm.set_editor_property('GateMode', 3)
gm.set_editor_property('bRunActive', False)
gm.set_editor_property('bLevelUpOpen', False)
gm.set_editor_property('bManualPaused', False)
print('LIFE_ENDED|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'gate':int(gm.get_editor_property('GateMode')),'ended':bool(gm.get_editor_property('bRunEnded'))}))
'''), "LIFE_ENDED|")
        report["ended"] = ended
        if not ended.get("ended") or ended.get("gate") != 3:
            failures.append(f"run end state was not applied: {ended}")
        time.sleep(0.5)
        ended_held = life_state(session)
        if abs(ended_held["elapsed"] - ended["elapsed"]) > 1e-6 or ended_held["health"] != 40.0:
            failures.append(f"ended run changed elapsed or healed: {ended_held}")
        later = e0 + 35.0
        session.run(PRE + "import json\ngm.set_editor_property('Elapsed', " + repr(later) + ")\nprint('LIFE_END_ADVANCE|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health'))}))\n")
        time.sleep(0.3)
        ended_later = life_state(session)
        if ended_later["health"] != 40.0:
            failures.append(f"life reply healed after run end: {ended_later}")
        session.run(PRE + "gm.set_editor_property('bRunEnded', False)\ngm.set_editor_property('GateMode', 0)\ngm.set_editor_property('bRunActive', True)\nprint('LIFE_END_RESUMED')\n")
        time.sleep(0.5)
        ended_resumed = life_state(session)
        report["ended_resumed"] = ended_resumed
        if ended_resumed["health"] != 40.0:
            failures.append(f"life reply caught up after run end: {ended_resumed}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after life reply default phase")
        started = False

        phase2_values = {key: defaults[key] for key in LIFE_CONFIG_KEYS if key not in ("EnemyContactDamage", "PlayerMaxHealth", "BaseXPToLevel")}
        phase2_values.update({
            "UpgradeLifeReplyInterval": 3.0,
            "UpgradeLifeReplyAmount": 1.0,
            "UpgradeLifeReplyMaxStacks": 1,
            "EnemyContactDamage": 0.0,
            "PlayerMaxHealth": 999999.0,
            "BaseXPToLevel": 999999,
        })
        started = True
        begin_life_pie(session, phase2_values)
        config_card = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
cfg.set_editor_property('UpgradeWeightLifeReply', 1000.0)
def option_info():
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component and int(component.get_editor_property('optionId'))==13:
            return {'title':str(component.get_editor_property('title')),'description':str(component.get_editor_property('description')),'maxLv':int(component.get_editor_property('maxLv'))}
    return None
step=float(lib.get_weapon_damage_upgrade_step(w))
level=int(lib.get_weapon_damage_upgrade_level(w))
found=None
for _ in range(10):
    if not bool(lib.fill_upgrade_options(w, step, level)):
        break
    found=option_info()
    if found:
        break
print('LIFE_CONFIG_CARD|'+json.dumps({'found':found},ensure_ascii=False))
'''), "LIFE_CONFIG_CARD|")
        report["config_card"] = config_card
        found_info = config_card.get("found")
        if not found_info:
            failures.append("life reply option missing with in-memory interval config")
        else:
            if found_info.get("title") != "生命回复":
                failures.append(f"config-driven title: {found_info}")
            if found_info.get("description") != "每 3 秒回复 1 点生命，仅限一次":
                failures.append(f"life reply description did not read interval config: {found_info}")
            if int(found_info.get("maxLv", -1)) != 1:
                failures.append(f"config-driven maxLv: {found_info}")

        short_applied = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
t0=float(gm.get_editor_property('Elapsed'))
ok=bool(lib.apply_upgrade_option(w, 13))
t1=float(gm.get_editor_property('Elapsed'))
cfg.set_editor_property('UpgradeWeightLifeReply', __DEFAULT_WEIGHT__)
unreal.GameplayStatics.set_global_time_dilation(w, 1.5)
print('LIFE_SHORT_APPLIED|'+json.dumps({'ok':ok,'level':int(lib.get_run_upgrade_level(w,13)),'t0':t0,'t1':t1,'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth'))}))
'''.replace("__DEFAULT_WEIGHT__", repr(float(defaults["UpgradeWeightLifeReply"])))), "LIFE_SHORT_APPLIED|")
        report["short_applied"] = short_applied
        if not short_applied.get("ok") or int(short_applied.get("level", 0)) != 1:
            failures.append(f"short interval life reply apply failed: {short_applied}")
        e0 = float(short_applied.get("t0", -1000.0))
        if abs(e0 - float(short_applied.get("t1", 0.0))) > 1e-9 or abs(e0 + 1000.0) > 1e-6:
            failures.append(f"short interval acquisition time changed during apply: {short_applied}")

        samples = collect_life_samples(session, 52.0, 30.0)
        report["short_timing"] = check_life_timing(samples, 50.0, 1, 2, e0, 3.0, 1.5, "生命回复(3s)", failures)

        session.run(PRE + "gm.set_editor_property('Health', 100.0)\nprint('LIFE_FULL')\n")
        full_wait = life_wait(session, lambda x: x["elapsed"] >= e0 + 12.05, 30.0)
        if abs(full_wait["health"] - 100.0) > 1e-6:
            failures.append(f"full health changed before wastage probe: {full_wait}")
        session.run(PRE + "gm.set_editor_property('Health', 97.0)\nprint('LIFE_DAMAGED')\n")
        time.sleep(0.25)
        damaged = life_state(session)
        if abs(damaged["health"] - 97.0) > 1e-6 or damaged["elapsed"] >= e0 + 15.0:
            failures.append(f"full-health attempts were stored immediately: {damaged}")
        samples = collect_life_samples(session, 98.0, 15.0)
        report["waste_timing"] = check_life_timing(samples, 97.0, 5, 1, e0, 3.0, 1.5, "生命回复满血作废", failures)
        session.run(PRE + "gm.set_editor_property('Health', 99.5)\nprint('LIFE_CAP_PREP')\n")
        samples = collect_life_samples(session, 100.0, 15.0)
        report["cap_timing"] = check_life_timing(samples, 99.5, 6, 1, e0, 3.0, 1.5, "生命回复封顶", failures, cap=100.0)
        latest = samples[-1]
        if latest["health"] > 100.0 + 1e-6:
            failures.append(f"life reply exceeded max health: {latest}")

        pause = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 90.0)
gm.set_editor_property('bManualPaused', True)
gm.set_editor_property('GateMode', 1)
print('LIFE_PAUSED|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'paused':bool(gm.get_editor_property('bManualPaused')),'gate':int(gm.get_editor_property('GateMode'))}))
'''), "LIFE_PAUSED|")
        time.sleep(2.5)
        held = life_state(session)
        report["pause_gate"] = {"before": pause, "held": held}
        if abs(held["elapsed"] - pause["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["paused"] or held["gate"] != 1:
            failures.append(f"manual pause did not freeze life reply: before={pause} held={held}")
        session.run(PRE + "gm.set_editor_property('bManualPaused', False)\ngm.set_editor_property('GateMode', 0)\nprint('LIFE_UNPAUSED')\n")
        samples = collect_life_samples(session, 91.0, 15.0)
        report["pause_resume_timing"] = check_life_timing(samples, 90.0, 7, 1, e0, 3.0, 1.5, "生命回复暂停恢复", failures)

        level_gate = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 90.0)
gm.set_editor_property('bLevelUpOpen', True)
gm.set_editor_property('GateMode', 2)
print('LIFE_LEVEL_GATE|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'levelup':bool(gm.get_editor_property('bLevelUpOpen')),'gate':int(gm.get_editor_property('GateMode'))}))
'''), "LIFE_LEVEL_GATE|")
        time.sleep(2.5)
        held = life_state(session)
        report["selection_gate"] = {"before": level_gate, "held": held}
        if abs(held["elapsed"] - level_gate["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["levelup"] or held["gate"] != 2:
            failures.append(f"level-up selection did not freeze life reply: before={level_gate} held={held}")
        session.run(PRE + "gm.set_editor_property('bLevelUpOpen', False)\ngm.set_editor_property('GateMode', 0)\nprint('LIFE_LEVEL_GATE_CLOSED')\n")
        samples = collect_life_samples(session, 91.0, 15.0)
        report["selection_resume_timing"] = check_life_timing(samples, 90.0, 8, 1, e0, 3.0, 1.5, "生命回复选卡恢复", failures)

        tower_gate = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
gm.set_editor_property('Health', 90.0)
opened=bool(lib.try_begin_tower_reward(w))
gm.set_editor_property('bLevelUpOpen', True)
gm.set_editor_property('GateMode', 2)
print('LIFE_TOWER_GATE|'+json.dumps({'opened':opened,'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'levelup':bool(gm.get_editor_property('bLevelUpOpen')),'gate':int(gm.get_editor_property('GateMode')),'tower_open':bool(lib.is_tower_reward_open(w))}))
'''), "LIFE_TOWER_GATE|")
        time.sleep(2.5)
        held = life_state(session)
        report["tower_gate"] = {"before": tower_gate, "held": held}
        if not tower_gate.get("opened") or abs(held["elapsed"] - tower_gate["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["levelup"] or held["gate"] != 2 or not held["tower_open"]:
            failures.append(f"tower reward selection did not freeze life reply: before={tower_gate} held={held}")
        session.run(PRE + "import unreal\nlib=unreal.BigFishWeaponLibrary\nlib.clear_tower_reward(w)\ngm.set_editor_property('bLevelUpOpen', False)\ngm.set_editor_property('GateMode', 0)\nprint('LIFE_TOWER_GATE_CLOSED')\n")
        samples = collect_life_samples(session, 91.0, 15.0)
        report["tower_resume_timing"] = check_life_timing(samples, 90.0, 9, 1, e0, 3.0, 1.5, "生命回复塔奖励恢复", failures)

        session.run(PRE + "gm.set_editor_property('Health', 0.0)\nprint('LIFE_DEAD')\n")
        time.sleep(2.5)
        dead = life_state(session)
        report["death"] = dead
        if dead["health"] != 0.0:
            failures.append(f"life reply healed a dead player: {dead}")
        session.run(PRE + "gm.set_editor_property('Health', 50.0)\nprint('LIFE_REVIVED')\n")
        time.sleep(2.5)
        revived = life_state(session)
        report["after_death"] = revived
        if abs(revived["health"] - 50.0) > 1e-6:
            failures.append(f"life reply caught up after death: {revived}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after life reply short phase")
        started = False
    except Exception as exc:
        failures.append(f"life reply probe failed: {exc}")
    finally:
        if started:
            stop_life_pie(session)
        try:
            session.run(PRE + r'''
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
for key, value in json.loads(__RESTORE__).items():
    cfg.set_editor_property(key, value)
print('LIFE_CONFIG_RESTORED')
'''.replace("__RESTORE__", repr(json.dumps(restore_values))))
        except Exception as exc:
            failures.append(f"life reply config restore failed: {exc}")
    return failures, report


TOWER_REGEN_ID = 6
TOWER_REGEN_DESCRIPTION = "每 5 秒回复 1 点生命，仅限一次"
TOWER_REGEN_MUTABLE_KEYS = (
    "TowerBuffWeightRegen",
    "TowerBuffRegenInterval",
    "TowerBuffRegenAmount",
    "TowerBuffRegenMaxStacks",
    "UpgradeLifeReplyInterval",
    "EnemyContactDamage",
    "PlayerMaxHealth",
    "BaseXPToLevel",
)
TOWER_REGEN_READ_KEYS = TOWER_REGEN_MUTABLE_KEYS + (
    "UpgradeWeightLifeReply",
    "UpgradeLifeReplyAmount",
    "UpgradeLifeReplyMaxStacks",
    "UpgradeMaxHealthAdd",
    "TowerBuffHealthAdd",
    "FinalBossSpawnTime",
    "BossCountdownSeconds",
    "UpgradeWeightLifesteal",
    "TowerBuffWeightLifesteal",
    "UpgradeLifestealAdd",
    "TowerBuffLifestealPct",
)

REGEN_STATE_CODE = PRE + r'''
import json
try:
    lib=unreal.BigFishWeaponLibrary
    print('REGEN_STATE|'+json.dumps({
        'elapsed': float(gm.get_editor_property('Elapsed')),
        'health': float(gm.get_editor_property('Health')),
        'max': float(gm.get_editor_property('MaxHealth')),
        'level': int(lib.get_run_upgrade_level(w, 13)),
        'tower_stacks': int(lib.get_tower_buff_stacks(w, 6)),
        'tower_lifesteal_stacks': int(lib.get_tower_buff_stacks(w, 2)),
        'lifesteal': float(lib.get_run_lifesteal_fraction(w)),
        'active': bool(gm.get_editor_property('bRunActive')),
        'ended': bool(gm.get_editor_property('bRunEnded')),
        'paused': bool(gm.get_editor_property('bManualPaused')),
        'levelup': bool(gm.get_editor_property('bLevelUpOpen')),
        'gate': int(gm.get_editor_property('GateMode')),
        'tower_open': bool(lib.is_tower_reward_open(w)),
    }))
except Exception as exc:
    print('REGEN_STATE|'+json.dumps({'error': str(exc)[:400]}))
'''


def regen_state(session):
    report = life_mark(session.run(REGEN_STATE_CODE), "REGEN_STATE|")
    if report.get("error"):
        raise RuntimeError("tower regen state failed: " + report["error"])
    return report


def regen_wait(session, predicate, timeout):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = regen_state(session)
        if predicate(last):
            return last
        time.sleep(0.02)
    raise RuntimeError("Timed out waiting for tower regen state: " + json.dumps(last))


def collect_regen_samples(session, target, timeout):
    samples = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = regen_state(session)
        samples.append(current)
        if float(current["health"]) >= target - 1e-6:
            return samples
        time.sleep(0.02)
    raise RuntimeError("Timed out waiting for tower regen health target " + str(target))


def check_health_milestones(samples, e0, milestones, tolerance, label, failures):
    evidence = []
    for due_offset, expected_health, prior_health in milestones:
        due = e0 + due_offset
        hit_index = None
        for index, sample in enumerate(samples):
            if float(sample["health"]) >= expected_health - 1e-6:
                hit_index = index
                break
        if hit_index is None:
            failures.append(f"{label} {due_offset}s did not reach {expected_health}: {samples[-1] if samples else None}")
            continue
        hit = samples[hit_index]
        if abs(float(hit["health"]) - expected_health) > 1e-6:
            failures.append(f"{label} {due_offset}s health: expected {expected_health}, got {hit['health']}")
        if float(hit["elapsed"]) < due - 1e-4:
            failures.append(f"{label} {due_offset}s fired early at {hit['elapsed']} (due {due})")
        if float(hit["elapsed"]) > due + tolerance:
            failures.append(f"{label} {due_offset}s fired late at {hit['elapsed']} (due {due})")
        if hit_index > 0:
            prior = samples[hit_index - 1]
            if float(prior["elapsed"]) >= due - 1e-4:
                failures.append(f"{label} {due_offset}s not applied while elapsed {prior['elapsed']} was past due {due}")
            if abs(float(prior["health"]) - prior_health) > 1e-6:
                failures.append(f"{label} {due_offset}s prior health: expected {prior_health}, got {prior['health']}")
        evidence.append({"due": round(due, 4), "elapsed": round(float(hit["elapsed"]), 4), "health": float(hit["health"])})
    return evidence


def read_config_values(session, keys):
    output = session.run(PRE + r'''
import json
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
values={}
missing=[]
for key in json.loads(__KEYS__):
    try:
        values[key]=cfg.get_editor_property(key)
    except Exception:
        missing.append(key)
print('REGEN_CONFIG|'+json.dumps({'values': values, 'missing': missing}))
'''.replace("__KEYS__", repr(json.dumps(list(keys)))))
    return life_mark(output, "REGEN_CONFIG|")


def run_tower_regen_checks(session):
    failures = []
    report = {}
    defaults_info = read_config_values(session, TOWER_REGEN_READ_KEYS)
    defaults = defaults_info.get("values") or {}
    missing = defaults_info.get("missing") or []
    report["config"] = defaults
    if missing:
        failures.append("missing tower regen config fields: " + ", ".join(missing))
        return failures, report
    for key, expected in {
        "TowerBuffWeightRegen": 1.0,
        "TowerBuffRegenInterval": 5.0,
        "TowerBuffRegenAmount": 1.0,
        "TowerBuffRegenMaxStacks": 1,
    }.items():
        actual = defaults.get(key)
        if actual is None or abs(float(actual) - float(expected)) > 1e-9:
            failures.append(f"config {key}: expected {expected}, got {actual}")
    for key, expected in {
        "UpgradeWeightLifeReply": 1.0,
        "UpgradeLifeReplyInterval": 10.0,
        "UpgradeLifeReplyAmount": 1.0,
        "UpgradeLifeReplyMaxStacks": 1,
        "UpgradeMaxHealthAdd": 8.0,
        "TowerBuffHealthAdd": 12.0,
        "FinalBossSpawnTime": 360.0,
        "BossCountdownSeconds": 120.0,
    }.items():
        actual = defaults.get(key)
        if actual is None or abs(float(actual) - float(expected)) > 1e-9:
            failures.append(f"preserved config {key}: expected {expected}, got {actual}")
    for key in ("UpgradeWeightLifesteal", "TowerBuffWeightLifesteal", "UpgradeLifestealAdd", "TowerBuffLifestealPct"):
        if abs(float(defaults.get(key) or 0.0)) > 1e-9:
            failures.append(f"lifesteal config {key} must stay disabled: {defaults.get(key)}")
    restore_values = {key: defaults[key] for key in TOWER_REGEN_MUTABLE_KEYS}
    started = False
    try:
        phase_values = {key: defaults[key] for key in TOWER_REGEN_MUTABLE_KEYS if key not in ("EnemyContactDamage", "PlayerMaxHealth", "BaseXPToLevel")}
        phase_values.update({"EnemyContactDamage": 0.0, "PlayerMaxHealth": 999999.0, "BaseXPToLevel": 999999})
        started = True
        begin_life_pie(session, phase_values)
        pool = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gi=unreal.GameplayStatics.get_game_instance(w)
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId')),'title':str(component.get_editor_property('title')),'description':str(component.get_editor_property('description')),'maxLv':int(component.get_editor_property('maxLv')),'currentLv':int(component.get_editor_property('currentLv'))})
    return result
result={'routes':{},'lifesteal':{}}
original_weapon=int(gi.get_editor_property('StartWeaponId'))
cfg.set_editor_property('TowerBuffWeightRegen', 1000.0)
for choice in (0,1):
    gi.set_editor_property('StartWeaponId', choice)
    step=float(lib.get_weapon_damage_upgrade_step(w))
    level=int(lib.get_weapon_damage_upgrade_level(w))
    seen=set()
    titles={}
    found=0
    fill_failed=False
    for _ in range(15):
        if not bool(lib.fill_upgrade_options(w, step, level)):
            fill_failed=True
            break
        for item in options():
            seen.add(item['id'])
            titles[item['id']]=item['title']
            if item['id']==6:
                found+=1
    result['routes'][str(choice)]={'seen':sorted(seen),'titles':titles,'regen_found':found,'fill_failed':fill_failed}
gi.set_editor_property('StartWeaponId', original_weapon)
tower_ids=set()
regen_found=0
regen_info=None
fills=0
fill_failed=0
distinct_ok=True
for _ in range(80):
    if not bool(lib.fill_tower_buff_options(w)):
        fill_failed+=1
        continue
    fills+=1
    items=options()
    if len(items)!=3 or len({item['id'] for item in items})!=3:
        distinct_ok=False
    for item in items:
        tower_ids.add(item['id'])
        if item['id']==6:
            regen_found+=1
            if regen_info is None:
                regen_info=item
result['tower_pool']={'ids':sorted(tower_ids),'regen_found':regen_found,'regen_info':regen_info,'fills':fills,'fill_failed':fill_failed,'distinct_ok':distinct_ok}
lifesteal_health_before=float(gm.get_editor_property('Health'))
lifesteal_heal=float(lib.apply_lifesteal_from_actual_damage(w, 1000.0))
lifesteal_health_after=float(gm.get_editor_property('Health'))
result['lifesteal']={'fraction':float(lib.get_run_lifesteal_fraction(w)),'level':int(lib.get_run_upgrade_level(w,12)),'tower_stacks':int(lib.get_tower_buff_stacks(w,2)),'tower_apply':bool(lib.apply_tower_buff_option(w,2)),'weights':[float(cfg.get_editor_property('UpgradeWeightLifesteal')),float(cfg.get_editor_property('TowerBuffWeightLifesteal'))],'damage_heal':lifesteal_heal,'health_before':lifesteal_health_before,'health_after':lifesteal_health_after}
print('REGEN_POOL|'+json.dumps(result,ensure_ascii=False))
'''), "REGEN_POOL|")
        report["pool"] = pool
        for choice in ("0", "1"):
            route = (pool.get("routes") or {}).get(choice) or {}
            if route.get("fill_failed"):
                failures.append(f"upgrade option fill failed in weapon route {choice}: {route}")
            if "回春" in (route.get("titles") or {}).values():
                failures.append(f"回春 appeared in weapon route {choice} upgrade pool: {route}")
            if any(int(card_id) > 13 for card_id in (route.get("titles") or {})):
                failures.append(f"tower reward id leaked into weapon route {choice} upgrade pool: {route}")
            if 12 in (route.get("seen") or []):
                failures.append(f"lifesteal appeared in weapon route {choice} upgrade pool: {route}")
        tower_pool = pool.get("tower_pool") or {}
        info = tower_pool.get("regen_info")
        if not info:
            failures.append(f"回春 did not appear in tower reward choices: {tower_pool}")
        else:
            if info.get("title") != "回春":
                failures.append(f"回春 title: {info.get('title')!r}")
            if info.get("description") != TOWER_REGEN_DESCRIPTION:
                failures.append(f"回春 description: {info.get('description')!r}")
            if int(info.get("currentLv", -1)) != 0:
                failures.append(f"回春 currentLv before acquisition: {info.get('currentLv')}")
        if int(tower_pool.get("regen_found", 0)) < 2:
            failures.append(f"回春 lost eligibility without being selected: {tower_pool}")
        if int(tower_pool.get("fill_failed", 1)) != 0 or int(tower_pool.get("fills", 0)) != 80 or not tower_pool.get("distinct_ok"):
            failures.append(f"tower reward triple fill failed: {tower_pool}")
        tower_ids = tower_pool.get("ids") or []
        if 2 in tower_ids:
            failures.append(f"lifesteal tower reward appeared: {tower_ids}")
        if 13 in tower_ids:
            failures.append(f"生命回复 appeared in tower reward pool: {tower_ids}")
        life = pool.get("lifesteal") or {}
        if life.get("tower_apply"):
            failures.append(f"lifesteal tower entry still applies: {life}")
        if abs(float(life.get("fraction", 1.0))) > 1e-9 or int(life.get("level", -1)) != 0 or int(life.get("tower_stacks", -1)) != 0:
            failures.append(f"lifesteal must stay disabled: {life}")
        if any(abs(float(value)) > 1e-9 for value in (life.get("weights") or [1.0])):
            failures.append(f"lifesteal weights must stay disabled: {life}")
        if abs(float(life.get("damage_heal", 1.0))) > 1e-9 or abs(float(life.get("health_after", 0.0)) - float(life.get("health_before", 1.0))) > 1e-9:
            failures.append(f"damage must not heal through lifesteal: {life}")

        acquired = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
cfg.set_editor_property('TowerBuffWeightRegen', 1000.0)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId')),'title':str(component.get_editor_property('title')),'description':str(component.get_editor_property('description'))})
    return result
picked=None
for attempt in range(1,31):
    if not bool(lib.try_begin_tower_reward(w)):
        continue
    items=options()
    slot=next((index for index,item in enumerate(items) if item['id']==6), None)
    if slot is None:
        lib.clear_tower_reward(w)
        continue
    t0=float(gm.get_editor_property('Elapsed'))
    h0=float(gm.get_editor_property('Health'))
    m0=float(gm.get_editor_property('MaxHealth'))
    ok=bool(lib.pick_tower_reward_option(w, slot))
    t1=float(gm.get_editor_property('Elapsed'))
    picked={'ok':ok,'slot':slot,'options':items,'t0':t0,'t1':t1,'health_before':h0,'health_after':float(gm.get_editor_property('Health')),'max_before':m0,'max_after':float(gm.get_editor_property('MaxHealth')),'attempts':attempt}
    break
result={'picked':picked}
result['stacks_after']=int(lib.get_tower_buff_stacks(w,6))
result['second_apply']=bool(lib.apply_tower_buff_option(w,6))
result['stacks_after_second']=int(lib.get_tower_buff_stacks(w,6))
result['tower_open']=bool(lib.is_tower_reward_open(w))
cfg.set_editor_property('TowerBuffWeightRegen', __DEFAULT_WEIGHT__)
post_fills=0
post_failed=0
post_distinct=True
post_seen=set()
post_regen=0
for _ in range(40):
    if not bool(lib.fill_tower_buff_options(w)):
        post_failed+=1
        continue
    post_fills+=1
    items=options()
    if len(items)!=3 or len({item['id'] for item in items})!=3:
        post_distinct=False
    for item in items:
        post_seen.add(item['id'])
        if item['id']==6:
            post_regen+=1
result['post_acquire']={'fills':post_fills,'failed':post_failed,'distinct_ok':post_distinct,'seen':sorted(post_seen),'regen_found':post_regen}
result['life_ok']=bool(lib.apply_upgrade_option(w, 13))
result['life_level']=int(lib.get_run_upgrade_level(w,13))
result['life_elapsed']=float(gm.get_editor_property('Elapsed'))
print('REGEN_ACQUIRE|'+json.dumps(result,ensure_ascii=False))
'''.replace("__DEFAULT_WEIGHT__", repr(float(defaults["TowerBuffWeightRegen"])))), "REGEN_ACQUIRE|")
        report["acquired"] = acquired
        picked = acquired.get("picked")
        if not picked or not picked.get("ok") or int(acquired.get("stacks_after", 0)) != 1:
            failures.append(f"回春 tower reward selection failed: {acquired}")
        else:
            if abs(picked["health_after"] - picked["health_before"]) > 1e-9 or abs(picked["max_after"] - picked["max_before"]) > 1e-9:
                failures.append(f"回春 acquisition changed health or max health: {picked}")
            if abs(picked["t0"] - picked["t1"]) > 1e-9 or abs(picked["t0"] + 1000.0) > 1e-6:
                failures.append(f"回春 acquisition time changed during selection: {picked}")
        if acquired.get("second_apply") or int(acquired.get("stacks_after_second", 0)) != 1:
            failures.append(f"回春 was applied more than once: {acquired}")
        post = acquired.get("post_acquire") or {}
        if int(post.get("failed", 1)) != 0 or int(post.get("fills", 0)) != 40 or not post.get("distinct_ok"):
            failures.append(f"tower reward pool did not keep filling three choices after 回春: {post}")
        if int(post.get("regen_found", 1)) != 0 or 6 in (post.get("seen") or []):
            failures.append(f"回春 remained in tower rewards after acquisition: {post}")
        if 2 in (post.get("seen") or []) or 13 in (post.get("seen") or []):
            failures.append(f"disabled or ordinary-only reward entered tower pool: {post}")
        if not acquired.get("life_ok") or int(acquired.get("life_level", 0)) != 1:
            failures.append(f"生命回复 acquisition alongside 回春 failed: {acquired}")
        if picked and picked.get("ok"):
            e0 = float(picked["t0"])
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 2.0)\nprint('REGEN_FAST')\n")
            samples = collect_regen_samples(session, 53.0, 40.0)
            report["default_timing"] = check_health_milestones(
                samples, e0, [(5.0, 51.0, 50.0), (10.0, 53.0, 51.0)], 2.5, "回春默认 5 秒", failures
            )
        if not stop_life_pie(session):
            failures.append("PIE did not end after tower regen default phase")
        started = False

        phase2_values = {key: defaults[key] for key in TOWER_REGEN_MUTABLE_KEYS}
        phase2_values.update({
            "TowerBuffWeightRegen": 1000.0,
            "TowerBuffRegenInterval": 3.0,
            "TowerBuffRegenAmount": 1.0,
            "TowerBuffRegenMaxStacks": 1,
            "UpgradeLifeReplyInterval": 6.0,
            "EnemyContactDamage": 0.0,
            "PlayerMaxHealth": 999999.0,
            "BaseXPToLevel": 999999,
        })
        started = True
        begin_life_pie(session, phase2_values)
        short = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
cfg.set_editor_property('TowerBuffWeightRegen', 1000.0)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId'))})
    return result
picked=None
for attempt in range(1,31):
    if not bool(lib.try_begin_tower_reward(w)):
        continue
    items=options()
    slot=next((index for index,item in enumerate(items) if item['id']==6), None)
    if slot is None:
        lib.clear_tower_reward(w)
        continue
    t0=float(gm.get_editor_property('Elapsed'))
    ok=bool(lib.pick_tower_reward_option(w, slot))
    t1=float(gm.get_editor_property('Elapsed'))
    picked={'ok':ok,'t0':t0,'t1':t1,'attempt':attempt}
    break
life_t0=float(gm.get_editor_property('Elapsed'))
life_ok=bool(lib.apply_upgrade_option(w, 13))
life_t1=float(gm.get_editor_property('Elapsed'))
out={'picked':picked,'life_ok':life_ok,'life_t0':life_t0,'life_t1':life_t1,'stacks':int(lib.get_tower_buff_stacks(w,6)),'level':int(lib.get_run_upgrade_level(w,13)),'health':float(gm.get_editor_property('Health')),'max':float(gm.get_editor_property('MaxHealth'))}
cfg.set_editor_property('TowerBuffWeightRegen', __DEFAULT_WEIGHT__)
print('REGEN_SHORT_ACQUIRE|'+json.dumps(out,ensure_ascii=False))
'''.replace("__DEFAULT_WEIGHT__", repr(float(defaults["TowerBuffWeightRegen"])))), "REGEN_SHORT_ACQUIRE|")
        report["short_acquire"] = short
        sp = short.get("picked")
        if not sp or not sp.get("ok") or int(short.get("stacks", 0)) != 1 or int(short.get("level", 0)) != 1 or not short.get("life_ok"):
            failures.append(f"short phase 回春+生命回复 acquisition failed: {short}")
        else:
            e0 = float(sp["t0"])
            if abs(float(sp["t0"]) - float(sp["t1"])) > 1e-9 or abs(float(sp["t0"]) + 1000.0) > 1e-6:
                failures.append(f"回春 acquisition time changed during selection: {sp}")
            if abs(float(short["life_t0"]) - e0) > 1e-9 or abs(float(short["life_t1"]) - e0) > 1e-9:
                failures.append(f"生命回复 acquisition not aligned with 回春 for shared-tick check: {short}")
            if abs(float(short.get("health", 0.0)) - 50.0) > 1e-6:
                failures.append(f"acquisition changed health in short phase: {short}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 1.5)\nprint('REGEN_SHORT_FAST')\n")
            samples = collect_regen_samples(session, 54.0, 45.0)
            report["short_timing"] = check_health_milestones(
                samples, e0, [(3.0, 51.0, 50.0), (6.0, 53.0, 51.0), (9.0, 54.0, 53.0)], 1.5, "回春与生命回复独立计时", failures
            )

            session.run(PRE + "gm.set_editor_property('Health', 100.0)\nprint('REGEN_FULL')\n")
            full = regen_wait(session, lambda x: x["elapsed"] >= e0 + 15.1, 25.0)
            report["full_health_wait"] = full
            if abs(full["health"] - 100.0) > 1e-6:
                failures.append(f"回春 overhealed or changed health at full health: {full}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 0.1)\ngm.set_editor_property('Health', 97.0)\nprint('REGEN_WASTED')\n")
            time.sleep(0.4)
            wasted = regen_state(session)
            report["wastage_probe"] = wasted
            if abs(wasted["health"] - 97.0) > 1e-6:
                failures.append(f"full-health 回春 ticks were stored and healed immediately: {wasted}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 1.5)\nprint('REGEN_RESUME')\n")
            samples = collect_regen_samples(session, 100.0, 25.0)
            report["waste_and_cap_timing"] = check_health_milestones(
                samples, e0, [(18.0, 99.0, 97.0), (21.0, 100.0, 99.0)], 1.5, "回春满血作废与上限", failures
            )
            full_due = regen_wait(session, lambda x: x["elapsed"] >= e0 + 24.1, 15.0)
            if abs(full_due["health"] - 100.0) > 1e-6:
                failures.append(f"回春 exceeded max health at full-health ticks: {full_due}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 0.05)\ngm.set_editor_property('Health', 99.5)\nprint('REGEN_CAP_PREP')\n")
            cap_held = regen_state(session)
            if abs(cap_held["health"] - 99.5) > 1e-6 or cap_held["elapsed"] >= e0 + 27.0:
                failures.append(f"cap probe setup failed: {cap_held}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 1.5)\nprint('REGEN_CAP_GO')\n")
            capped = regen_wait(session, lambda x: x["elapsed"] >= e0 + 27.1, 10.0)
            report["cap_probe"] = capped
            if abs(capped["health"] - 100.0) > 1e-6 or capped["health"] > capped["max"] + 1e-6:
                failures.append(f"回春 was not capped at max health: {capped}")

            pause = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 90.0)
gm.set_editor_property('bManualPaused', True)
gm.set_editor_property('GateMode', 1)
print('REGEN_PAUSED|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'paused':bool(gm.get_editor_property('bManualPaused')),'gate':int(gm.get_editor_property('GateMode'))}))
'''), "REGEN_PAUSED|")
            time.sleep(1.5)
            held = regen_state(session)
            report["pause_gate"] = {"before": pause, "held": held}
            if abs(held["elapsed"] - pause["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["paused"] or held["gate"] != 1:
                failures.append(f"manual pause did not freeze 回春: before={pause} held={held}")
            session.run(PRE + "gm.set_editor_property('bManualPaused', False)\ngm.set_editor_property('GateMode', 0)\nprint('REGEN_UNPAUSED')\n")
            samples = collect_regen_samples(session, 92.0, 12.0)
            report["pause_resume_timing"] = check_health_milestones(
                samples, e0, [(30.0, 92.0, 90.0)], 1.5, "回春暂停恢复", failures
            )

            level_gate = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 90.0)
gm.set_editor_property('bLevelUpOpen', True)
gm.set_editor_property('GateMode', 2)
print('REGEN_LEVEL_GATE|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'levelup':bool(gm.get_editor_property('bLevelUpOpen')),'gate':int(gm.get_editor_property('GateMode'))}))
'''), "REGEN_LEVEL_GATE|")
            time.sleep(1.5)
            held = regen_state(session)
            report["selection_gate"] = {"before": level_gate, "held": held}
            if abs(held["elapsed"] - level_gate["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["levelup"] or held["gate"] != 2:
                failures.append(f"level-up selection did not freeze 回春: before={level_gate} held={held}")
            session.run(PRE + "gm.set_editor_property('bLevelUpOpen', False)\ngm.set_editor_property('GateMode', 0)\nprint('REGEN_LEVEL_GATE_CLOSED')\n")
            samples = collect_regen_samples(session, 93.0, 12.0)
            report["selection_resume_timing"] = check_health_milestones(
                samples, e0, [(33.0, 91.0, 90.0), (36.0, 93.0, 91.0)], 1.5, "回春选卡恢复", failures
            )

            tower_gate = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
gm.set_editor_property('Health', 90.0)
opened=bool(lib.try_begin_tower_reward(w))
gm.set_editor_property('bLevelUpOpen', True)
gm.set_editor_property('GateMode', 2)
print('REGEN_TOWER_GATE|'+json.dumps({'opened':opened,'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'levelup':bool(gm.get_editor_property('bLevelUpOpen')),'gate':int(gm.get_editor_property('GateMode')),'tower_open':bool(lib.is_tower_reward_open(w))}))
'''), "REGEN_TOWER_GATE|")
            time.sleep(1.5)
            held = regen_state(session)
            report["tower_gate"] = {"before": tower_gate, "held": held}
            if not tower_gate.get("opened") or abs(held["elapsed"] - tower_gate["elapsed"]) > 1e-6 or held["health"] != 90.0 or not held["levelup"] or held["gate"] != 2 or not held["tower_open"]:
                failures.append(f"tower reward selection did not freeze 回春: before={tower_gate} held={held}")
            session.run(PRE + "import unreal\nlib=unreal.BigFishWeaponLibrary\nlib.clear_tower_reward(w)\ngm.set_editor_property('bLevelUpOpen', False)\ngm.set_editor_property('GateMode', 0)\nprint('REGEN_TOWER_GATE_CLOSED')\n")
            samples = collect_regen_samples(session, 91.0, 12.0)
            report["tower_resume_timing"] = check_health_milestones(
                samples, e0, [(39.0, 91.0, 90.0)], 1.5, "回春塔奖励恢复", failures
            )

            ended = life_mark(session.run(PRE + r'''
import json
gm.set_editor_property('Health', 40.0)
gm.set_editor_property('bRunEnded', True)
gm.set_editor_property('GateMode', 3)
gm.set_editor_property('bRunActive', False)
gm.set_editor_property('bLevelUpOpen', False)
gm.set_editor_property('bManualPaused', False)
print('REGEN_ENDED|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health')),'gate':int(gm.get_editor_property('GateMode')),'ended':bool(gm.get_editor_property('bRunEnded'))}))
'''), "REGEN_ENDED|")
            report["ended"] = ended
            if not ended.get("ended") or ended.get("gate") != 3:
                failures.append(f"run end state was not applied: {ended}")
            time.sleep(0.5)
            ended_held = regen_state(session)
            if abs(ended_held["elapsed"] - ended["elapsed"]) > 1e-6 or ended_held["health"] != 40.0:
                failures.append(f"ended run changed elapsed or healed 回春: {ended_held}")
            later = e0 + 200.0
            session.run(PRE + "import json\ngm.set_editor_property('Elapsed', " + repr(later) + ")\nprint('REGEN_END_ADVANCE|'+json.dumps({'elapsed':float(gm.get_editor_property('Elapsed')),'health':float(gm.get_editor_property('Health'))}))\n")
            time.sleep(0.3)
            ended_later = regen_state(session)
            if ended_later["health"] != 40.0:
                failures.append(f"回春 healed after run end: {ended_later}")
            session.run(PRE + "gm.set_editor_property('bRunEnded', False)\ngm.set_editor_property('GateMode', 0)\ngm.set_editor_property('bRunActive', True)\nprint('REGEN_END_RESUMED')\n")
            time.sleep(0.5)
            ended_resumed = regen_state(session)
            report["ended_resumed"] = ended_resumed
            if ended_resumed["health"] != 40.0:
                failures.append(f"回春 caught up after run end: {ended_resumed}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after tower regen short phase")
        started = False

        phase3_values = {key: defaults[key] for key in TOWER_REGEN_MUTABLE_KEYS}
        phase3_values.update({
            "TowerBuffWeightRegen": 1000.0,
            "TowerBuffRegenInterval": 3.0,
            "TowerBuffRegenAmount": 1.0,
            "TowerBuffRegenMaxStacks": 1,
            "EnemyContactDamage": 0.0,
            "PlayerMaxHealth": 999999.0,
            "BaseXPToLevel": 999999,
        })
        started = True
        begin_life_pie(session, phase3_values)
        death_acquired = life_mark(session.run(PRE + r'''
import json
lib=unreal.BigFishWeaponLibrary
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
gm.set_editor_property('Elapsed', -1000.0)
gm.set_editor_property('Health', 50.0)
gm.set_editor_property('MaxHealth', 100.0)
unreal.GameplayStatics.set_global_time_dilation(w, 0.02)
cfg.set_editor_property('TowerBuffWeightRegen', 1000.0)
def options():
    result=[]
    for name in ('UpgradeOptionA','UpgradeOptionB','UpgradeOptionC'):
        component=gm.get_editor_property(name)
        if component:
            result.append({'id':int(component.get_editor_property('optionId'))})
    return result
picked=None
for attempt in range(1,31):
    if not bool(lib.try_begin_tower_reward(w)):
        continue
    items=options()
    slot=next((index for index,item in enumerate(items) if item['id']==6), None)
    if slot is None:
        lib.clear_tower_reward(w)
        continue
    t0=float(gm.get_editor_property('Elapsed'))
    ok=bool(lib.pick_tower_reward_option(w, slot))
    t1=float(gm.get_editor_property('Elapsed'))
    picked={'ok':ok,'t0':t0,'t1':t1,'attempt':attempt}
    break
out={'picked':picked,'stacks':int(lib.get_tower_buff_stacks(w,6))}
cfg.set_editor_property('TowerBuffWeightRegen', __DEFAULT_WEIGHT__)
print('REGEN_DEATH_ACQUIRE|'+json.dumps(out,ensure_ascii=False))
'''.replace("__DEFAULT_WEIGHT__", repr(float(defaults["TowerBuffWeightRegen"])))), "REGEN_DEATH_ACQUIRE|")
        report["death_acquire"] = death_acquired
        dp = death_acquired.get("picked")
        if not dp or not dp.get("ok") or int(death_acquired.get("stacks", 0)) != 1:
            failures.append(f"death phase 回春 acquisition failed: {death_acquired}")
        else:
            e0 = float(dp["t0"])
            if abs(float(dp["t0"]) - float(dp["t1"])) > 1e-9 or abs(float(dp["t0"]) + 1000.0) > 1e-6:
                failures.append(f"回春 acquisition time changed during selection in death phase: {dp}")
            session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 2.0)\nprint('REGEN_DEATH_FAST')\n")
            samples = collect_regen_samples(session, 51.0, 25.0)
            report["death_timing"] = check_health_milestones(
                samples, e0, [(3.0, 51.0, 50.0)], 2.0, "回春死亡前", failures
            )
            session.run(PRE + "gm.set_editor_property('Health', 0.0)\nprint('REGEN_DEAD')\n")
            dead = regen_wait(session, lambda x: x["elapsed"] >= e0 + 9.1, 20.0)
            report["death"] = dead
            if dead["health"] != 0.0:
                failures.append(f"回春 healed a dead player: {dead}")
            session.run(PRE + "gm.set_editor_property('Health', 50.0)\nprint('REGEN_REVIVED')\n")
            revived = regen_wait(session, lambda x: x["elapsed"] >= e0 + 12.5, 15.0)
            report["after_death"] = revived
            if abs(revived["health"] - 50.0) > 1e-6:
                failures.append(f"回春 caught up after death: {revived}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after tower regen death phase")
        started = False
    except Exception as exc:
        failures.append(f"tower regen probe failed: {exc}")
        if started:
            stop_life_pie(session)
            started = False
    finally:
        if started:
            stop_life_pie(session)
        try:
            session.run(PRE + r'''
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
for key, value in json.loads(__RESTORE__).items():
    cfg.set_editor_property(key, value)
print('REGEN_CONFIG_RESTORED')
'''.replace("__RESTORE__", repr(json.dumps(restore_values))))
        except Exception as exc:
            failures.append(f"tower regen config restore failed: {exc}")
    return failures, report


MIDBOSS_BOUNDARIES = (60.0, 120.0, 180.0, 240.0, 300.0)
MIDBOSS_TIERS = ("R8MidBoss1", "R8MidBoss2", "R8MidBoss3", "R8MidBoss4", "R8MidBoss5")
FINAL_BOSS_BOUNDARY = 360.0
FINAL_BOSS_DEADLINE = 480.0

BOSS_STATE_CODE = PRE + r'''
try:
    view=gm.get_editor_property('HUDViewRef')
    midbosses={}
    final=None
    for a in unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor):
        name=a.get_class().get_name()
        tags=[str(t) for t in a.tags]
        tier=next((t for t in tags if t.startswith('R8MidBoss')),None)
        if tier:
            midbosses.setdefault(tier,[]).append(str(a.get_name()))
        if name=='BP_Enemy_GPT_C':
            final=str(a.get_name())
    txt_time=''
    txt_boss=''
    for tb in unreal.ObjectIterator(unreal.TextBlock):
        try:
            if tb.get_world()==w:
                name=str(tb.get_name())
                if name=='TxtTime':
                    txt_time=str(tb.get_text())
                elif name=='TxtBossTime':
                    txt_boss=str(tb.get_text())
        except Exception:
            pass
    print('BOSS_STATE|'+json.dumps({
        'elapsed':float(gm.get_editor_property('Elapsed')),
        'ended':bool(gm.get_editor_property('bRunEnded')),
        'won':bool(gm.get_editor_property('bWon')),
        'active':bool(gm.get_editor_property('bRunActive')),
        'paused':bool(gm.get_editor_property('bManualPaused')),
        'levelup':bool(gm.get_editor_property('bLevelUpOpen')),
        'gate':int(gm.get_editor_property('GateMode')),
        'health':float(gm.get_editor_property('Health')),
        'time_remaining':float(view.get_editor_property('TimeRemaining')),
        'boss_countdown':float(view.get_editor_property('BossCountdown')),
        'txt_time':txt_time,
        'txt_boss_time':txt_boss,
        'midbosses':midbosses,
        'final':final,
    }))
except Exception as exc:
    print('BOSS_STATE|'+json.dumps({'error':str(exc)[:400]}))
'''


def boss_state(session):
    output = session.run(BOSS_STATE_CODE)
    for line in output.splitlines():
        if line.startswith("BOSS_STATE|"):
            return json.loads(line[len("BOSS_STATE|"):])
    raise RuntimeError("No BOSS_STATE output: " + output[-600:])


def boss_wait(session, predicate, timeout):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = boss_state(session)
        if "error" not in last and predicate(last):
            return last
        time.sleep(0.02)
    raise RuntimeError("Timed out waiting for boss timeline state: " + json.dumps(last))


def hud_in_sync(current):
    try:
        elapsed = float(current.get("elapsed", 0.0))
        remaining = float(current.get("time_remaining", 0.0))
        boss = float(current.get("boss_countdown", 0.0))
    except (TypeError, ValueError):
        return False
    if elapsed < FINAL_BOSS_BOUNDARY:
        return abs(remaining - (FINAL_BOSS_DEADLINE - elapsed)) <= 0.15 and boss < 0.0 and current.get("txt_time") == format_run_clock(remaining) and not current.get("txt_boss_time")
    return remaining < 0.0 and abs(boss - max(0.0, FINAL_BOSS_DEADLINE - elapsed)) <= 0.15 and not current.get("txt_time") and current.get("txt_boss_time") == format_boss_clock(boss)


def boss_set_elapsed(session, value, wait_for=None, sync_hud=True):
    session.run(PRE + "unreal.GameplayStatics.set_global_time_dilation(w, 1.0)\ngm.set_editor_property('Elapsed', %r)\nfor a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):\n    if a.get_class().get_name()=='BP_WaveSpawner_C':\n        try:\n            a.set_editor_property('Elapsed', %r)\n        except Exception:\n            pass\nprint('BOSS_ELAPSED')\n" % (float(value), float(value)))
    if sync_hud:
        boss_wait(session, hud_in_sync, 3.0)
    if wait_for is not None:
        boss_wait(session, wait_for, 5.0)
    set_dilation(session, 0.02)
    return boss_state(session)


def boss_refresh_hud(session):
    session.run(PRE + "unreal.BigFishRunLibrary.fill_hud_show_values(w)\nprint('BOSS_HUD_REFRESHED')\n")


def boss_actor_names(midbosses):
    names = []
    for tier, actors in (midbosses or {}).items():
        names.extend(actors)
    return names


def format_run_clock(seconds):
    whole = max(0, int(seconds))
    return "%02d:%02d" % (whole // 60, whole % 60)


def format_boss_clock(seconds):
    whole = max(0, int(seconds))
    return "Boss %02d:%02d" % (whole // 60, whole % 60)


def check_countdown(failures, label, current, tolerance=0.25):
    elapsed = float(current.get("elapsed", 0.0))
    remaining = float(current.get("time_remaining", 0.0))
    boss = float(current.get("boss_countdown", 0.0))
    if elapsed < FINAL_BOSS_BOUNDARY:
        if abs(remaining - (FINAL_BOSS_DEADLINE - elapsed)) > tolerance:
            failures.append(f"global countdown at {label} did not derive from 8:00: elapsed={elapsed}, remaining={remaining}")
        if boss >= 0.0:
            failures.append(f"boss countdown at {label} visible before final boss: {boss}")
        if current.get("txt_time") != format_run_clock(remaining):
            failures.append(f"global countdown text at {label}: {current.get('txt_time')!r}, expected {format_run_clock(remaining)!r}")
        if current.get("txt_boss_time"):
            failures.append(f"boss countdown text at {label} shown before final boss: {current.get('txt_boss_time')!r}")
    else:
        if remaining >= 0.0:
            failures.append(f"global countdown at {label} still visible after final boss: {remaining}")
        if abs(boss - max(0.0, FINAL_BOSS_DEADLINE - elapsed)) > tolerance:
            failures.append(f"boss countdown at {label} did not derive from 2:00: elapsed={elapsed}, boss={boss}")
        if current.get("txt_time"):
            failures.append(f"global countdown text at {label} still shown after final boss: {current.get('txt_time')!r}")
        if current.get("txt_boss_time") != format_boss_clock(boss):
            failures.append(f"boss countdown text at {label}: {current.get('txt_boss_time')!r}, expected {format_boss_clock(boss)!r}")


def run_boss_timeline_checks(session):
    failures = []
    report = {}
    phase_values = {"EnemyContactDamage": 0.0, "PlayerMaxHealth": 999999.0, "BaseXPToLevel": 999999}
    started = False
    try:
        stop_life_pie(session)
        begin_life_pie(session, phase_values)
        started = True
        set_dilation(session, 0.02)
        boss_refresh_hud(session)
        initial = boss_wait(session, lambda s: bool(s.get("txt_time")) and float(s.get("time_remaining", 0.0)) > 0.0, 5.0)
        report["initial"] = initial
        check_countdown(failures, "initial", initial)
        if float(initial.get("time_remaining", 0.0)) > FINAL_BOSS_DEADLINE:
            failures.append(f"initial global countdown exceeded 8:00: {initial}")

        before = boss_set_elapsed(session, 59.5)
        if before.get("midbosses") or before.get("final"):
            failures.append(f"boss spawned before 1:00: {before}")
        check_countdown(failures, "before_1:00", before)
        if before.get("txt_time") != "07:00":
            failures.append(f"global countdown text before 1:00: {before.get('txt_time')!r}")

        alive_names = []
        for index, boundary in enumerate(MIDBOSS_BOUNDARIES):
            tier = MIDBOSS_TIERS[index]
            if index > 0:
                before = boss_set_elapsed(session, boundary - 0.5)
            if tier in (before.get("midbosses") or {}):
                failures.append(f"{tier} appeared before {boundary:.0f}s: {before}")
            if sorted((before.get("midbosses") or {}).keys()) != list(MIDBOSS_TIERS[:index]):
                failures.append(f"unexpected midbosses before {boundary:.0f}s: {before.get('midbosses')}")
            if before.get("final"):
                failures.append(f"final boss appeared before {boundary:.0f}s: {before}")
            expired = [name for name in alive_names if name not in boss_actor_names(before.get("midbosses"))]
            if expired:
                failures.append(f"earlier midbosses disappeared before {boundary:.0f}s: {expired}")
            check_countdown(failures, f"before_{boundary:.0f}", before)

            after = boss_set_elapsed(session, boundary + 0.05, wait_for=lambda s: tier in (s.get("midbosses") or {}))
            report["boss%d" % (index + 1)] = {"boundary": boundary, "after": after}
            elapsed = float(after.get("elapsed", 0.0))
            if elapsed < boundary or elapsed > boundary + 0.5:
                failures.append(f"{tier} spawn timing outside boundary: elapsed={elapsed}, expected {boundary}")
            if sorted((after.get("midbosses") or {}).keys()) != list(MIDBOSS_TIERS[:index + 1]):
                failures.append(f"midboss roster after {boundary:.0f}s: {after.get('midbosses')}")
            if len((after.get("midbosses") or {}).get(tier) or []) != 1:
                failures.append(f"{tier} did not appear exactly once: {after.get('midbosses')}")
            names = boss_actor_names(after.get("midbosses"))
            alive_names = names
            missing = [name for name in boss_actor_names(before.get("midbosses")) if name not in names]
            if missing:
                failures.append(f"earlier midbosses were removed when {tier} spawned: {missing}")
            check_countdown(failures, f"after_{boundary:.0f}", after)
            time.sleep(0.05)

        before_final = boss_set_elapsed(session, 359.5)
        report["before_final"] = before_final
        if before_final.get("final"):
            failures.append(f"final boss appeared before 6:00: {before_final}")
        if len(boss_actor_names(before_final.get("midbosses"))) != 5:
            failures.append(f"midbosses did not stay alive until final boss: {before_final.get('midbosses')}")
        check_countdown(failures, "before_6:00", before_final)
        if before_final.get("txt_time") != "02:00":
            failures.append(f"global countdown text before 6:00: {before_final.get('txt_time')!r}")

        spawned = boss_set_elapsed(session, 360.05, wait_for=lambda s: bool(s.get("final")))
        report["final_spawn"] = spawned
        elapsed = float(spawned.get("elapsed", 0.0))
        if elapsed < FINAL_BOSS_BOUNDARY or elapsed > FINAL_BOSS_BOUNDARY + 1.5:
            failures.append(f"final boss spawn timing outside boundary: elapsed={elapsed}")
        check_countdown(failures, "after_6:00", spawned)

        set_dilation(session, 1.0)
        boss_wait(session, hud_in_sync, 1.0)
        session.run(PRE + "gm.set_editor_property('bManualPaused',True)\ngm.set_editor_property('GateMode',1)\nprint('BOSS_PAUSED')\n")
        time.sleep(0.1)
        pause_a = boss_state(session)
        time.sleep(0.5)
        pause_b = boss_state(session)
        report["pause_freeze"] = {"before": pause_a, "after": pause_b}
        if not pause_a.get("paused") or pause_a.get("gate") != 1:
            failures.append(f"manual pause gate did not apply: {pause_a}")
        if abs(float(pause_a.get("elapsed", 0.0)) - float(pause_b.get("elapsed", -1.0))) > 1e-6:
            failures.append(f"manual pause did not freeze elapsed: {pause_a.get('elapsed')} -> {pause_b.get('elapsed')}")
        if abs(float(pause_a.get("boss_countdown", 0.0)) - float(pause_b.get("boss_countdown", -1.0))) > 1e-6 or pause_a.get("txt_boss_time") != pause_b.get("txt_boss_time"):
            failures.append(f"manual pause did not freeze boss countdown: {pause_a} -> {pause_b}")
        session.run(PRE + "gm.set_editor_property('bManualPaused',False)\ngm.set_editor_property('GateMode',0)\nprint('BOSS_UNPAUSED')\n")
        resumed = boss_wait(session, lambda s: float(s.get("elapsed", 0.0)) > float(pause_b.get("elapsed", 0.0)) + 0.15 and hud_in_sync(s), 5.0)
        check_countdown(failures, "after_pause", resumed)

        session.run(PRE + "gm.set_editor_property('bLevelUpOpen',True)\ngm.set_editor_property('GateMode',2)\nprint('BOSS_LEVEL_GATE')\n")
        time.sleep(0.1)
        selection_a = boss_state(session)
        time.sleep(0.5)
        selection_b = boss_state(session)
        report["selection_freeze"] = {"before": selection_a, "after": selection_b}
        if not selection_a.get("levelup") or selection_a.get("gate") != 2:
            failures.append(f"level-up selection gate did not apply: {selection_a}")
        if abs(float(selection_a.get("elapsed", 0.0)) - float(selection_b.get("elapsed", -1.0))) > 1e-6:
            failures.append(f"level-up selection did not freeze elapsed: {selection_a.get('elapsed')} -> {selection_b.get('elapsed')}")
        if abs(float(selection_a.get("boss_countdown", 0.0)) - float(selection_b.get("boss_countdown", -1.0))) > 1e-6 or selection_a.get("txt_boss_time") != selection_b.get("txt_boss_time"):
            failures.append(f"level-up selection did not freeze boss countdown: {selection_a} -> {selection_b}")
        session.run(PRE + "gm.set_editor_property('bLevelUpOpen',False)\ngm.set_editor_property('GateMode',0)\nprint('BOSS_LEVEL_CLOSED')\n")
        boss_wait(session, lambda s: float(s.get("elapsed", 0.0)) > float(selection_b.get("elapsed", 0.0)) + 0.15, 5.0)

        session.run(PRE + "gm.set_editor_property('bRunEnded',True)\ngm.set_editor_property('GateMode',3)\nprint('BOSS_SETTLED')\n")
        time.sleep(0.1)
        settle_a = boss_state(session)
        time.sleep(0.5)
        settle_b = boss_state(session)
        report["settlement_freeze"] = {"before": settle_a, "after": settle_b}
        if not settle_a.get("ended") or settle_a.get("gate") != 3:
            failures.append(f"settlement gate did not apply: {settle_a}")
        if abs(float(settle_a.get("elapsed", 0.0)) - float(settle_b.get("elapsed", -1.0))) > 1e-6:
            failures.append(f"settlement did not freeze elapsed: {settle_a.get('elapsed')} -> {settle_b.get('elapsed')}")
        if abs(float(settle_a.get("boss_countdown", 0.0)) - float(settle_b.get("boss_countdown", -1.0))) > 1e-6 or settle_a.get("txt_boss_time") != settle_b.get("txt_boss_time"):
            failures.append(f"settlement did not freeze boss countdown: {settle_a} -> {settle_b}")
        session.run(PRE + "gm.set_editor_property('bRunEnded',False)\ngm.set_editor_property('GateMode',0)\ngm.set_editor_property('bRunActive',True)\nprint('BOSS_SETTLEMENT_RESUMED')\n")
        boss_wait(session, lambda s: float(s.get("elapsed", 0.0)) > float(settle_b.get("elapsed", 0.0)) + 0.15, 5.0)

        before_deadline = boss_set_elapsed(session, 479.7)
        report["before_deadline"] = before_deadline
        if before_deadline.get("ended"):
            failures.append(f"run ended before 8:00: {before_deadline}")
        if not before_deadline.get("final"):
            failures.append(f"final boss was not alive before 8:00: {before_deadline}")
        check_countdown(failures, "before_8:00", before_deadline)

        boss_set_elapsed(session, 480.0, sync_hud=False)
        failed = boss_wait(session, lambda s: bool(s.get("ended")), 5.0)
        report["fail"] = failed
        if failed.get("won"):
            failures.append(f"run won at 8:00 with final boss alive: {failed}")
        if float(failed.get("elapsed", 0.0)) < FINAL_BOSS_DEADLINE:
            failures.append(f"run failed before 8:00: {failed}")
        if not failed.get("final"):
            failures.append(f"final boss was not alive when the run failed: {failed}")
        time.sleep(0.3)
        settled = boss_state(session)
        if abs(float(settled.get("elapsed", 0.0)) - float(failed.get("elapsed", -1.0))) > 1e-6:
            failures.append(f"elapsed changed after failure settlement: {failed.get('elapsed')} -> {settled.get('elapsed')}")

        if not stop_life_pie(session):
            failures.append("PIE did not end after boss timeline failure phase")
        started = False
        begin_life_pie(session, phase_values)
        started = True
        set_dilation(session, 0.02)
        early_win = boss_set_elapsed(session, 359.5)
        if early_win.get("final"):
            failures.append(f"final boss appeared before 6:00 in win phase: {early_win}")
        win_ready = boss_set_elapsed(session, 360.05, wait_for=lambda s: bool(s.get("final")))
        report["win_ready"] = win_ready
        killed = session.run(PRE + r'''
import json
target=None
for a in unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor):
    if a.get_class().get_name()=='BP_Enemy_GPT_C':
        target=a
        break
damage=unreal.BigFishWeaponLibrary.deal_player_damage(w,target,999999999.0) if target else -1.0
print('BOSS_KILL|'+json.dumps({'damage':damage}))
''')
        damage = -1.0
        for line in killed.splitlines():
            if line.startswith("BOSS_KILL|"):
                damage = float(json.loads(line[len("BOSS_KILL|"):]).get("damage", -1.0))
        won = boss_wait(session, lambda s: bool(s.get("ended")), 5.0)
        report["win"] = won
        if damage <= 0.0:
            failures.append(f"final boss did not take lethal damage: {damage}")
        if not won.get("won"):
            failures.append(f"final boss kill did not win immediately: {won}")
        if float(won.get("elapsed", 0.0)) >= FINAL_BOSS_DEADLINE:
            failures.append(f"final boss kill victory was too late: {won}")
        if float(won.get("elapsed", 0.0)) > float(win_ready.get("elapsed", 0.0)) + 5.0:
            failures.append(f"victory was not immediate: spawn={win_ready.get('elapsed')}, win={won.get('elapsed')}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after boss timeline win phase")
        started = False
    except Exception as exc:
        failures.append(f"boss timeline probe failed: {exc}")
    finally:
        if started:
            stop_life_pie(session)
    return failures, report


MENU_STATE_CODE = PRE + r'''
try:
    texts={}
    overlay=None
    for tb in unreal.ObjectIterator(unreal.TextBlock):
        try:
            if tb.get_world()==w and str(tb.get_name()) in ('JellyHelpBody','JellyHelpTitle','JellyHelpCloseLabel'):
                texts[str(tb.get_name())]=str(tb.get_text())
        except Exception:
            pass
    for panel in unreal.ObjectIterator(unreal.CanvasPanel):
        try:
            if panel.get_world()==w and str(panel.get_name())=='JellyHelpOverlay':
                overlay=str(panel.get_visibility())
        except Exception:
            pass
    print('MENU_STATE|'+json.dumps({'texts':texts,'overlay':overlay,'world':bool(w)}))
except Exception as exc:
    print('MENU_STATE|'+json.dumps({'error':str(exc)[:300]}))
'''


def menu_state(session):
    output = session.run(MENU_STATE_CODE)
    for line in output.splitlines():
        if line.startswith("MENU_STATE|"):
            return json.loads(line[len("MENU_STATE|"):])
    raise RuntimeError("No MENU_STATE output: " + output[-600:])


def verify_menu_copy(session):
    failures = []
    report = {}
    try:
        stop_life_pie(session)
        shot = os.path.join(tempfile.gettempdir(), "bigfish-185-menu.png")
        help_shot = os.path.join(tempfile.gettempdir(), "bigfish-185-menu-help.png")
        session.run(PRE + r'''
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level('/Game/Game/Maps/L_MainMenu')
les.editor_request_begin_play()
print('MENU_PIE_BEGAN')
''')
        deadline = time.time() + 40.0
        current = {"error": "menu not loaded"}
        while time.time() < deadline:
            current = menu_state(session)
            if "error" not in current and (current.get("texts") or {}).get("JellyHelpBody"):
                break
            time.sleep(0.2)
        report["initial"] = current
        if "error" in current or not (current.get("texts") or {}).get("JellyHelpBody"):
            failures.append(f"main menu overlay did not load: {current}")
            return failures, report
        body = current["texts"]["JellyHelpBody"]
        report["help_body"] = body
        for needle in ("8 分钟一局", "6:00 最终 Boss 出现", "8:00 前击倒它即可获胜", "1:00、2:00、3:00、4:00、5:00", "各出现一只中场 Boss"):
            if needle not in body:
                failures.append(f"menu help copy missing {needle!r}: {body!r}")
        for old in ("6 分钟一局", "4:48", "0:24"):
            if old in body:
                failures.append(f"menu help copy still mentions {old!r}: {body!r}")
        if "COLLAPSED" not in str(current.get("overlay", "")):
            failures.append(f"menu help overlay was not collapsed initially: {current.get('overlay')}")

        session.run(PRE + "print('MENU_SHOT|'+str(unreal.BigFishJellyMenuWidget.capture_menu_screenshot(w," + repr(shot) + ")))\n")
        clicked = session.run(PRE + r'''
clicked=False
for button in unreal.ObjectIterator(unreal.Button):
    try:
        if button.get_world()==w and str(button.get_name())=='JellyHelpButton':
            button.on_clicked.broadcast()
            clicked=True
    except Exception:
        pass
print('MENU_CLICK|'+str(clicked))
''')
        report["clicked"] = "MENU_CLICK|True" in clicked
        if not report["clicked"]:
            failures.append(f"main menu help button was not clicked: {clicked[-300:]}")
        opened = {"overlay": ""}
        deadline = time.time() + 5.0
        while time.time() < deadline:
            opened = menu_state(session)
            if "VISIBLE" in str(opened.get("overlay", "")):
                break
            time.sleep(0.05)
        report["opened"] = opened
        if "VISIBLE" not in str(opened.get("overlay", "")):
            failures.append(f"main menu help overlay did not open: {opened.get('overlay')}")
        session.run(PRE + "print('MENU_SHOT|'+str(unreal.BigFishJellyMenuWidget.capture_menu_screenshot(w," + repr(help_shot) + ")))\n")

        session.run(PRE + r'''
closed=False
for button in unreal.ObjectIterator(unreal.Button):
    try:
        if button.get_world()==w and str(button.get_name())=='JellyHelpCloseButton':
            button.on_clicked.broadcast()
            closed=True
    except Exception:
        pass
print('MENU_CLOSE|'+str(closed))
''')
        deadline = time.time() + 5.0
        while time.time() < deadline:
            closed = menu_state(session)
            if "COLLAPSED" in str(closed.get("overlay", "")):
                break
            time.sleep(0.05)
        if "COLLAPSED" not in str(closed.get("overlay", "")):
            failures.append(f"main menu help overlay did not close: {closed.get('overlay')}")
        if not stop_life_pie(session):
            failures.append("PIE did not end after main menu copy phase")
    except Exception as exc:
        failures.append(f"menu copy probe failed: {exc}")
    return failures, report


def main():
    failures = []
    session = UESession()
    try:
        session.start(sound=False)
        session.run(r'''
import unreal
bp=unreal.load_asset('/Game/Game/Core/BP_GameMode')
for name in ('bPawnPossessed','bRunActive','PlayerCharacterRef','Elapsed','Health','MaxHealth','bManualPaused','bLevelUpOpen','bRunEnded','GateMode'):
    try:
        unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(bp,name,True)
    except Exception:
        pass
gi=unreal.load_asset('/Game/Game/Core/GI_GameInstance')
try:
    unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(gi,'StartWeaponId',True)
except Exception:
    pass
spawner=unreal.load_asset('/Game/Game/Waves/BP_WaveSpawner')
try:
    unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(spawner,'Elapsed',True)
except Exception:
    pass
print('SPAWNER_META|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(spawner)))
print('RUN_START_META|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(bp))+'|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(gi)))
''')
        failures.extend(verify_player_hud(session))
        life_failures, life_report = run_life_reply_checks(session)
        failures.extend(life_failures)
        print("LIFE_REPLY_REPORT", json.dumps(life_report, ensure_ascii=False))
        regen_failures, regen_report = run_tower_regen_checks(session)
        failures.extend(regen_failures)
        print("TOWER_REGEN_REPORT", json.dumps(regen_report, ensure_ascii=False), flush=True)
        session.run(PRE + r'''
import unreal
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
cfg.set_editor_property('PlayerMaxHealth',999999.0)
cfg.set_editor_property('BaseXPToLevel',999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('COMBAT_STARTED')
''')
        wait_until(session, lambda x: x["elapsed"] > 0.2, 40)
        initial = state(session)
        wait_until(session, lambda x: x["active"] and x["possessed"] and x["ref"] and x["health"] > 0.0, 20)
        growth_failures, growth_report = check_health_growth(session)
        failures.extend(growth_failures)
        print("HEALTH_GROWTH_REPORT", json.dumps(growth_report, ensure_ascii=False))
        contact_report = {}
        wait_until(session, lambda x: int(x.get("small", 0)) >= 1, 20)
        bring_contact_enemy(session)
        contact_before = state(session)
        contact = None
        deadline = time.time() + 15.0
        while time.time() < deadline:
            current = state(session)
            if "error" not in current and current["health"] <= contact_before["health"] - 0.01:
                contact = current
                break
            time.sleep(0.05)
        expected_contact = float(contact_before.get("contact_damage") or 0.0)
        if expected_contact <= 0.0:
            failures.append(f"contact damage config must be positive: {contact_before.get('contact_damage')}")
        if contact is None:
            failures.append("contact damage was not observed while standing still")
        else:
            drop = float(contact_before["health"]) - float(contact["health"])
            contact_report = {
                "before_health": contact_before["health"],
                "after_health": contact["health"],
                "damage": drop,
                "expected_damage": expected_contact,
                "nearby_enemies": contact.get("contact_enemies"),
                "elapsed": contact.get("elapsed"),
            }
            print("CONTACT_DAMAGE", json.dumps(contact_report), flush=True)
            if abs(drop - expected_contact) > 0.01:
                failures.append(f"contact damage {drop} != configured {expected_contact}")
            if int(contact.get("contact_enemies") or 0) <= 0:
                failures.append("contact damage occurred without a small enemy inside contact radius")
        isolate_contact_damage(session)
        origin_z = initial["player"][2]
        set_dilation(session, 10.0)

        wait_until(session, lambda x: x["elapsed"] >= 59.0, 30)
        set_dilation(session, 0.25)
        fan = None
        deadline = time.time() + 30
        while time.time() < deadline and fan is None:
            for item in warnings(session):
                if "FAN" in item.get("shape", "").upper():
                    fan = item
                    break
            if fan is None:
                time.sleep(0.03)
        if fan is None:
            failures.append("did not capture a Fan line warning")
        else:
            print("FAN", json.dumps(fan))
            failures.extend(check_lines(fan))
        set_dilation(session, 10.0)

        first = wait_until(session, lambda x: len(x["potions"]) >= 1, 20)
        set_dilation(session, 0.02)
        time.sleep(0.2)
        first = state(session)
        potion = first["potions"][0]
        session.run(PRE + "print('HEAL', unreal.BigFishRunLibrary.heal_player(w, 99999999.0))\n")
        session.run(PRE + "p.set_actor_location(unreal.Vector(" + str(potion[0]) + "," + str(potion[1]) + "," + str(first["player"][2]) + "), False, True)\n")
        time.sleep(0.4)
        full = state(session)
        if len(full["potions"]) != len(first["potions"]) or abs(full["health"] - full["max"]) > 0.01:
            failures.append(f"full-health potion was consumed or health not full: {full}")

        set_dilation(session, 1.0)
        time.sleep(0.25)
        before = None
        picked = None
        for _ in range(15):
            before = state(session)
            session.run(PRE + "unreal.BigFishRunLibrary.apply_player_damage_from_world(w, 20.0)\n")
            time.sleep(0.12)
            current = state(session)
            if current["health"] < before["health"] - 0.5 or len(current["potions"]) < len(before["potions"]):
                time.sleep(0.2)
                picked = state(session)
                break
        if picked is None:
            failures.append("could not verify potion pickup after damage")
        else:
            print("POTION_FIRST_PICK", json.dumps({"before": before, "picked": picked}))
            if len(picked["potions"]) != len(before["potions"]) - 1:
                failures.append("first potion was not consumed")
            expected = before["health"] - 10.0
            if abs(picked["health"] - expected) > 1.0:
                failures.append(f"potion heal amount mismatch: expected {expected}, got {picked['health']}")

        session.run(PRE + "unreal.BigFishRunLibrary.heal_player(w, 99999999.0)\n")
        session.run(PRE + "p.set_actor_location(unreal.Vector(0.0,0.0," + str(origin_z) + "), False, True)\n")
        set_dilation(session, 10.0)
        wait_until(session, lambda x: x["elapsed"] >= 125.0, 30)
        three = state(session)
        if len(three["potions"]) != 3:
            failures.append(f"expected potion cap 3 at 125s, got {len(three['potions'])}")
        wait_until(session, lambda x: x["elapsed"] >= 162.0, 20)
        capped = state(session)
        if len(capped["potions"]) != 3:
            failures.append(f"potion count changed before next spawn: {len(capped['potions'])}")

        set_dilation(session, 0.02)
        target = capped["potions"][0]
        session.run(PRE + "p.set_actor_location(unreal.Vector(" + str(target[0]) + "," + str(target[1]) + "," + str(capped["player"][2]) + "), False, True)\n")
        time.sleep(0.3)
        second = state(session)
        print("POTION_CAP_PICK", json.dumps({"before": capped, "after": second}))
        if len(second["potions"]) != 2:
            failures.append("potion count did not drop from 3 to 2 at the cap")
        if abs((second["health"] - capped["health"]) - 10.0) > 2.0:
            failures.append(f"potions did not heal 10 at the cap: {capped['health']} -> {second['health']}")
        session.run(PRE + "unreal.BigFishRunLibrary.heal_player(w, 99999999.0)\n")
        session.run(PRE + "p.set_actor_location(unreal.Vector(0.0,0.0," + str(origin_z) + "), False, True)\n")
        set_dilation(session, 10.0)
        wait_until(session, lambda x: x["elapsed"] >= 185.0, 20)
        refill = state(session)
        if len(refill["potions"]) != 3:
            failures.append(f"potion did not refill to 3 at next 30s boundary: {len(refill['potions'])}")

        wait_until(session, lambda x: x["elapsed"] >= 358.0, 60)
        set_dilation(session, 1.0)
        wait_until(session, lambda x: x["gpts"] >= 1, 15)
        set_dilation(session, 0.25)
        ring = None
        deadline = time.time() + 40
        while time.time() < deadline and ring is None:
            for item in warnings(session):
                if "RING" in item.get("shape", "").upper():
                    ring = item
                    break
            if ring is None:
                time.sleep(0.03)
        if ring is None:
            failures.append("did not capture a Ring line warning")
        else:
            print("RING", json.dumps(ring))
            failures.extend(check_lines(ring))
            if int(ring.get("count", 0)) != 12:
                failures.append(f"Ring warning count is not 12: {ring.get('count')}")

        session.run(PRE + r'''
gm.set_editor_property('bPawnPossessed',False)
gm.set_editor_property('bRunActive',False)
gm.set_editor_property('PlayerCharacterRef',None)
print('RUN_START_BROKEN')
''')
        try:
            recovered = wait_until(session, lambda x: x["active"] and x["possessed"] and x["ref"], 5)
            print("RUN_START_RECOVERY", json.dumps({
                "active": recovered["active"],
                "possessed": recovered["possessed"],
                "ref": recovered["ref"],
            }))
        except RuntimeError:
            failures.append("run did not recover after a missed possession notification")

        boss_failures, boss_report = run_boss_timeline_checks(session)
        failures.extend(boss_failures)
        print("BOSS_TIMELINE_REPORT", json.dumps(boss_report, ensure_ascii=False), flush=True)
        menu_failures, menu_report = verify_menu_copy(session)
        failures.extend(menu_failures)
        print("MENU_COPY_REPORT", json.dumps(menu_report, ensure_ascii=False), flush=True)

        print("COMBAT_UX_REPORT", json.dumps({"failures": failures, "contact_damage": contact_report}, ensure_ascii=False))
        if failures:
            print("COMBAT_UX_VERIFY_FAIL", len(failures))
            return 1
        print("COMBAT_UX_VERIFY_PASS")
        return 0
    finally:
        session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
