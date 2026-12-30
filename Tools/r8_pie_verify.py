import atexit
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ue_guard import acquire_automation_lock, release_automation_lock, wait_for_no_unreal_editors
from ue_session import project_editor_running

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EDITOR = Path(os.environ.get("UE_ROOT", r"D:\UE_5.8")) / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
DEFAULT_PROJECT = ROOT / "BigFishRoguelike.uproject"
MARK = "R8STATE|"

EXPECTED_BOSSES = {
    "R8MidBoss1": (700.0, 1.12),
    "R8MidBoss2": (1100.0, 1.24),
    "R8MidBoss3": (1700.0, 1.37),
    "R8MidBoss4": (13000.0, 1.48),
    "R8MidBoss5": (20000.0, 1.60),
}
EXPECTED_FINAL = (72000.0, 1.72)
EXPECTED_CONFIG = {
    "FinalBossSpawnTime": 360.0,
    "BossCountdownSeconds": 120.0,
    "GptMaxHealth": 72000.0,
    "TowerFirstSpawnTime": 18.0,
    "TowerSpawnInterval": 30.0,
    "SpawnInterval5": 0.4,
    "SpawnTierEnd1": 24.0,
    "SpawnTierEnd2": 72.0,
    "SpawnTierEnd3": 120.0,
    "SpawnTierEnd4": 180.0,
    "SpawnCap3": 150,
    "SpawnCap4": 150,
    "SpawnCap5": 150,
}

STATE_CODE = """
import json
import unreal
ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w=ues.get_game_world()
gm=unreal.GameplayStatics.get_game_mode(w) if w else None
if not w or not gm:
    print('R8STATE|' + json.dumps({'no_game': True}))
else:
    actors=unreal.GameplayStatics.get_all_actors_of_class(w,unreal.Actor)
    small=0
    regular_small=0
    midbosses=0
    ranged={'Sniper':0,'Fan':0}
    bosses={}
    final=None
    growth={}
    towers=0
    potions=0
    spawner_total=-1
    spawner_gpt=False
    for a in actors:
        n=a.get_class().get_name()
        tags=[str(t) for t in a.tags]
        tier = next((t for t in tags if t.startswith('R8MidBoss')), None)
        if n in ('BP_Enemy_Normal_C','BP_Enemy_Fast_C','BP_Enemy_Heavy_C'):
            small+=1
            if tier is None:
                regular_small+=1
        if tier:
            midbosses+=1
        if n=='BP_TargetTower_C':
            towers+=1
        if n=='BigFishHealthPotion':
            potions+=1
        if n=='BP_WaveSpawner_C':
            try:
                spawner_total=int(a.get_editor_property('TotalSpawned'))
                spawner_gpt=bool(a.get_editor_property('bGptSpawned'))
            except Exception:
                pass
        if 'R8RangedSniper' in tags:
            ranged['Sniper']+=1
        if 'R8RangedFan' in tags:
            ranged['Fan']+=1
        if 'R8Grown' in tags:
            try:
                growth[str(round(float(a.get_editor_property('MaxHealth')),2))]=1
            except Exception:
                pass
        is_final = n=='BP_Enemy_GPT_C'
        if is_final or tier:
            item={}
            try:
                item['hp']=round(float(a.get_editor_property('MaxHealth')),2)
                item['health']=round(float(a.get_editor_property('Health')),2)
                s=a.get_actor_scale3d()
                item['scale']=round(s.x,3)
            except Exception as e:
                item['error']=str(e)[:160]
            try:
                body=a.get_editor_property('BodyMesh')
                mat=body.get_material(0)
                item['mat']=mat.get_class().get_name() if mat else None
                if isinstance(mat,unreal.MaterialInstanceDynamic):
                    c=mat.get_vector_parameter_value('BaseColorFactor')
                    item['color']=[round(c.r,3),round(c.g,3),round(c.b,3)]
            except Exception as e:
                item['color_error']=str(e)[:160]
            labels=[]
            try:
                for c in a.get_components_by_class(unreal.TextRenderComponent):
                    labels.append(str(c.get_editor_property('text')))
                item['labels']=sorted(labels)
            except Exception as e:
                item['label_error']=str(e)[:160]
            if is_final:
                final=item
            else:
                bosses[tier]=item
    boss_bars=[]
    if final:
        try:
            for tb in unreal.ObjectIterator(unreal.TextBlock):
                if tb.get_world()==w and str(tb.get_name()).startswith('BossBarName'):
                    value=str(tb.get_text())
                    if value:
                        boss_bars.append(value)
        except Exception:
            pass
    view=gm.get_editor_property('HUDViewRef')
    if view:
        time_remaining=float(view.get_editor_property('TimeRemaining'))
        boss_countdown=float(view.get_editor_property('BossCountdown'))
    else:
        time_remaining=-999.0
        boss_countdown=-999.0
    print('R8STATE|' + json.dumps({'t':gm.get_editor_property('Elapsed'),'ended':gm.get_editor_property('bRunEnded'),'won':gm.get_editor_property('bWon'),'small':small,'regular_small':regular_small,'midbosses':midbosses,'ranged':ranged,'bosses':bosses,'final':final,'growth':sorted(growth.keys()),'towers':towers,'potions':potions,'spawner_total':spawner_total,'spawner_gpt':spawner_gpt,'boss_bars':boss_bars,'time_remaining':time_remaining,'boss_countdown':boss_countdown}))
"""


def run(remote, code):
    result = remote.run_command(code, exec_mode=remote_execution.MODE_EXEC_FILE)
    if not result.get("success"):
        raise RuntimeError(result.get("result", "remote command failed"))
    return "".join(item.get("output", "") for item in result.get("output", []))


def read_state(remote):
    output = run(remote, STATE_CODE)
    for line in output.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return {"no_game": True, "raw": output[:300]}


def wait_for_node(remote, project, seconds=180):
    deadline = time.time() + seconds
    while time.time() < deadline:
        for node in remote.remote_nodes:
            root = Path(node.get("project_root", ""))
            try:
                if root.resolve() in (project, project.parent):
                    return node["node_id"]
            except OSError:
                continue
        time.sleep(0.25)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--editor", default=str(DEFAULT_EDITOR))
    parser.add_argument("--project", default=str(DEFAULT_PROJECT))
    parser.add_argument("--timeout", type=float, default=90.0)
    args = parser.parse_args()
    editor = Path(args.editor)
    project = Path(args.project).resolve()
    if not editor.exists():
        raise SystemExit(f"UE editor not found: {editor}")
    if not project.exists():
        raise SystemExit(f"UE project not found: {project}")
    if project_editor_running(project):
        raise SystemExit("Close UnrealEditor before running this check.")
    acquire_automation_lock("r8_pie_verify")
    atexit.register(release_automation_lock)
    remaining = wait_for_no_unreal_editors(30.0)
    if remaining:
        raise SystemExit("Close every UnrealEditor before running this check.")
    remote_python = editor.parents[2] / "Plugins" / "Experimental" / "PythonScriptPlugin" / "Content" / "Python"
    sys.path.insert(0, str(remote_python))
    global remote_execution
    import remote_execution

    proc = subprocess.Popen(
        [str(editor), str(project), "-unattended", "-nosplash", "-nosound", "-RenderOffscreen", "-windowed", "-ResX=1280", "-ResY=720"],
        cwd=str(project.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(25.0)
    remote = remote_execution.RemoteExecution()
    remote.start()
    node_id = wait_for_node(remote, project, 120.0)
    failures = []
    report = {}
    try:
        if remote is None or not node_id:
            raise RuntimeError("Editor did not register a remote-execution node")
        remote.open_command_connection(node_id)
        setup = """
import json
import unreal
les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
cfg=unreal.get_default_object(unreal.load_class(None,'/Game/Game/Data/BP_GameConfig.BP_GameConfig_C'))
keys=['FinalBossSpawnTime','BossCountdownSeconds','GptMaxHealth','TowerFirstSpawnTime','TowerSpawnInterval','SpawnInterval5','SpawnTierEnd1','SpawnTierEnd2','SpawnTierEnd3','SpawnTierEnd4','SpawnCap3','SpawnCap4','SpawnCap5']+['TowerBladeCooldownFactor%d'%i for i in range(1,9)]
print('R8CONFIG|'+json.dumps({k:cfg.get_editor_property(k) for k in keys}))
bgm=unreal.load_asset('/Game/Game/Audio/BGM/S_BGM_Loop')
print('R8AUDIO|'+json.dumps({'priority':float(bgm.get_editor_property('priority')) if bgm else -1.0}))
cfg.set_editor_property('PlayerMaxHealth',999999.0)
cfg.set_editor_property('BaseXPToLevel',999999)
if les.is_in_play_in_editor():
    les.editor_request_end_play()
les.load_level('/Game/Game/Maps/L_Arena')
les.editor_request_begin_play()
print('R8BEGIN')
"""
        setup_out = run(remote, setup)
        config = {}
        audio = {}
        for line in setup_out.splitlines():
            if line.startswith("R8CONFIG|"):
                config = json.loads(line[len("R8CONFIG|"):])
            elif line.startswith("R8AUDIO|"):
                audio = json.loads(line[len("R8AUDIO|"):])
        report["config"] = config
        report["audio"] = audio
        for key, expected in EXPECTED_CONFIG.items():
            actual = config.get(key)
            if isinstance(expected, float):
                if actual is None or abs(float(actual) - expected) > 0.001:
                    failures.append(f"config {key}: expected {expected}, got {actual}")
            elif actual != expected:
                failures.append(f"config {key}: expected {expected}, got {actual}")
        for index in range(1, 9):
            key = f"TowerBladeCooldownFactor{index}"
            if abs(float(config.get(key, -1)) - 1.0) > 0.001:
                failures.append(f"config {key}: expected 1.0, got {config.get(key)}")
        if abs(float(audio.get("priority", -1)) - 100.0) > 0.001:
            failures.append(f"BGM priority: expected 100, got {audio.get('priority')}")

        state = {"no_game": True}
        for _ in range(80):
            state = read_state(remote)
            if not state.get("no_game"):
                break
            time.sleep(0.25)
        if state.get("no_game"):
            raise RuntimeError("Arena PIE did not start")
        run(remote, """
import unreal
ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w=ues.get_game_world()
if w: unreal.GameplayStatics.set_global_time_dilation(w,20.0)
print('R8DIL')
""")
        seen_bosses = {}
        seen_final = None
        seen_growth = set()
        seen_labels = {}
        seen_colors = {}
        max_small = 0
        max_regular_small = 0
        max_ranged = 0
        max_ranged_split = 0
        max_towers = 0
        max_potions = 0
        final_spawner_first = None
        final_spawner_max = -1
        seen_boss_bars = set()
        first_seen = {}
        first_final = None
        initial_hud = None
        final_hud = None
        start = time.time()
        while time.time() - start < args.timeout:
            state = read_state(remote)
            if state.get("no_game"):
                time.sleep(0.1)
                continue
            state_time = float(state.get("t", 0.0))
            if initial_hud is None and float(state.get("time_remaining", -999.0)) > 0.0:
                initial_hud = {k: state.get(k) for k in ("t", "time_remaining", "boss_countdown")}
            for tier in (state.get("bosses") or {}):
                first_seen.setdefault(tier, state_time)
            if state.get("final") and first_final is None:
                first_final = state_time
                final_hud = {k: state.get(k) for k in ("t", "time_remaining", "boss_countdown")}
            max_small = max(max_small, int(state.get("small", 0)))
            max_regular_small = max(max_regular_small, int(state.get("regular_small", 0)))
            rng = state.get("ranged") or {}
            rng_total = int(rng.get("Sniper", 0)) + int(rng.get("Fan", 0))
            max_ranged = max(max_ranged, rng_total)
            max_ranged_split = max(max_ranged_split, int(rng.get("Sniper", 0) > 0) + int(rng.get("Fan", 0) > 0))
            max_towers = max(max_towers, int(state.get("towers", 0)))
            max_potions = max(max_potions, int(state.get("potions", 0)))
            for value in (state.get("boss_bars") or []):
                seen_boss_bars.add(str(value))
            seen_growth.update(float(v) for v in state.get("growth", []))
            for tier, item in (state.get("bosses") or {}).items():
                seen_bosses.setdefault(tier, item)
                if item.get("labels"):
                    seen_labels.setdefault(tier, set()).update(item["labels"])
                if item.get("color"):
                    seen_colors.setdefault(tier, set()).add(tuple(item["color"]))
            if state.get("final"):
                seen_final = state["final"]
                spawned = state.get("spawner_total", -1)
                if isinstance(spawned, (int, float)) and spawned >= 0:
                    if final_spawner_first is None:
                        final_spawner_first = int(spawned)
                    final_spawner_max = max(final_spawner_max, int(spawned))
                if seen_final.get("labels"):
                    seen_labels.setdefault("FINAL", set()).update(seen_final["labels"])
                if seen_final.get("color"):
                    seen_colors.setdefault("FINAL", set()).add(tuple(seen_final["color"]))
            if state.get("ended"):
                report["end"] = {k: state.get(k) for k in ("t", "ended", "won", "small", "towers")}
                break
            time.sleep(0.06)
        else:
            failures.append("PIE run did not reach the 8:00 result within the timeout")
        report.update({"bosses": seen_bosses, "final": seen_final, "growth": sorted(seen_growth), "labels": {k: sorted(v) for k, v in seen_labels.items()}, "colors": {k: [list(c) for c in sorted(v)] for k, v in seen_colors.items()}, "max_small": max_small, "max_regular_small": max_regular_small, "max_ranged": max_ranged, "max_towers": max_towers, "ranged_types_seen": max_ranged_split, "max_potions": max_potions, "boss_bars": sorted(seen_boss_bars), "final_spawner_first": final_spawner_first, "final_spawner_max": final_spawner_max, "first_seen": first_seen, "first_final": first_final, "initial_hud": initial_hud, "final_hud": final_hud})
        expected_spawn_times = {"R8MidBoss1": 60.0, "R8MidBoss2": 120.0, "R8MidBoss3": 180.0, "R8MidBoss4": 240.0, "R8MidBoss5": 300.0}
        for tier, expected_time in expected_spawn_times.items():
            actual_time = first_seen.get(tier)
            if actual_time is None:
                continue
            if actual_time < expected_time - 0.001:
                failures.append(f"{tier} spawned before {expected_time:.1f}s: observed at {actual_time:.2f}")
            elif actual_time > expected_time + 8.0:
                failures.append(f"{tier} spawned late: expected {expected_time:.1f}s, observed {actual_time:.2f}")
        if first_final is not None:
            if first_final < 360.0 - 0.001:
                failures.append(f"final boss spawned before 360.0s: observed at {first_final:.2f}")
            elif first_final > 360.0 + 8.0:
                failures.append(f"final boss spawned late: expected 360.0s, observed {first_final:.2f}")
        if initial_hud is None:
            failures.append("initial global countdown was not observed")
        else:
            if abs(float(initial_hud.get("time_remaining", -1)) - (480.0 - float(initial_hud.get("t", 0.0)))) > 1.0:
                failures.append(f"initial global countdown did not derive from 8:00: {initial_hud}")
            if float(initial_hud.get("boss_countdown", 0)) >= 0:
                failures.append(f"boss countdown shown before final boss: {initial_hud}")
        if final_hud is None:
            failures.append("final boss countdown was not observed")
        else:
            if float(final_hud.get("time_remaining", -999)) >= 0:
                failures.append(f"global countdown still shown after final boss: {final_hud}")
            if not (0.0 < float(final_hud.get("boss_countdown", 0)) <= 120.0):
                failures.append(f"boss countdown did not derive from 2:00: {final_hud}")
        if report.get("end") and abs(float(report["end"].get("t", 0.0)) - 480.0) > 8.0:
            failures.append(f"run did not fail at 8:00: {report['end']}")
        for tier, (hp, scale) in EXPECTED_BOSSES.items():
            item = seen_bosses.get(tier)
            if not item:
                failures.append(f"missing {tier}")
                continue
            if abs(float(item.get("hp", -1)) - hp) > 0.1:
                failures.append(f"{tier} MaxHealth: expected {hp}, got {item.get('hp')}")
            if abs(float(item.get("scale", -1)) - scale) > 0.01:
                failures.append(f"{tier} scale: expected {scale}, got {item.get('scale')}")
            expected_label = "BOSS " + ["I", "II", "III", "IV", "V"][int(tier[-1]) - 1]
            if expected_label not in (seen_labels.get(tier) or set()):
                failures.append(f"{tier} missing label {expected_label}")
        if not seen_final:
            failures.append("missing final boss")
        else:
            if abs(float(seen_final.get("hp", -1)) - EXPECTED_FINAL[0]) > 0.1:
                failures.append(f"final MaxHealth: expected {EXPECTED_FINAL[0]}, got {seen_final.get('hp')}")
            if abs(float(seen_final.get("scale", -1)) - EXPECTED_FINAL[1]) > 0.01:
                failures.append(f"final scale: expected {EXPECTED_FINAL[1]}, got {seen_final.get('scale')}")
            if "FINAL" not in (seen_labels.get("FINAL") or set()):
                failures.append("final missing FINAL label")
        if len(seen_colors) != 6 or any(not v for v in seen_colors.values()):
            failures.append(f"boss tints missing: {seen_colors}")
        unique_colors = set()
        for values in seen_colors.values():
            unique_colors.update(values)
        if seen_colors and len(unique_colors) < 6:
            failures.append(f"boss tints not distinct: {seen_colors}")
        if max_regular_small > 150:
            failures.append(f"regular small enemy cap exceeded: {max_regular_small}")
        if max_ranged > 40:
            failures.append(f"ranged enemy cap exceeded: {max_ranged}")
        if max_ranged_split < 2:
            failures.append(f"both ranged roles not observed: {max_ranged_split}")
        if max_towers < 8:
            failures.append(f"towers not spawned: max {max_towers}")
        if not seen_growth or max(seen_growth) < 7.19:
            failures.append(f"growth top bucket not observed: {sorted(seen_growth)}")
        if max_potions != 3:
            failures.append(f"potion cap/regeneration missing: max potions {max_potions}")
        if "最终 Boss" not in seen_boss_bars:
            failures.append(f"new boss bar missing final label: {sorted(seen_boss_bars)}")
        if final_spawner_first is None or final_spawner_max <= final_spawner_first:
            failures.append(f"small enemy spawn did not continue after final boss: {final_spawner_first} -> {final_spawner_max}")
        if report.get("end"):
            if not report["end"].get("ended") or report["end"].get("won"):
                failures.append(f"unexpected final result: {report['end']}")
        report["failures"] = failures
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if failures:
            print("R8_VERIFY_FAIL", len(failures))
            return 1
        print("R8_VERIFY_PASS")
        return 0
    finally:
        if remote is not None:
            try:
                remote.run_command("import unreal\nunreal.SystemLibrary.quit_editor()", exec_mode=remote_execution.MODE_EXEC_FILE)
            except Exception:
                pass
            remote.stop()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
