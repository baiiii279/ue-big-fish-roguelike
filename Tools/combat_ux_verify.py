import json
import re
import sys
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


def main():
    failures = []
    session = UESession()
    try:
        session.start(sound=False)
        session.run(r'''
import unreal
bp=unreal.load_asset('/Game/Game/Core/BP_GameMode')
for name in ('bPawnPossessed','bRunActive','PlayerCharacterRef'):
    unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(bp,name,True)
print('RUN_START_META|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(bp)))
''')
        failures.extend(verify_player_hud(session))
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

        wait_until(session, lambda x: x["elapsed"] >= 22.0, 30)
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
        if len(full["potions"]) != 1 or abs(full["health"] - full["max"]) > 0.01:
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
            if len(picked["potions"]) != 0:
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

        wait_until(session, lambda x: x["elapsed"] >= 286.0, 40)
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
