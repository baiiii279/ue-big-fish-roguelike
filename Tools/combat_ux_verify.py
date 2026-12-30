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
print('RUN_START_META|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(bp))+'|'+str(unreal.BlueprintEditorLibrary.compile_blueprint(gi)))
''')
        failures.extend(verify_player_hud(session))
        life_failures, life_report = run_life_reply_checks(session)
        failures.extend(life_failures)
        print("LIFE_REPLY_REPORT", json.dumps(life_report, ensure_ascii=False))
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
