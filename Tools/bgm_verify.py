import json
import time

from ue_session import UESession

PRE = r'''
import unreal, json
ues=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w=ues.get_game_world()
gm=unreal.GameplayStatics.get_game_mode(w) if w else None
'''


def main():
    session = UESession()
    try:
        session.start(sound=True)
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
print('BGM_TEST_STARTED')
''')
        time.sleep(2.0)
        probe = PRE + r'''
try:
    print('BGMSTATE|'+json.dumps({'bgm':bool(unreal.BigFishRunLibrary.is_sound_audibly_playing(w,'S_BGM_Loop')),'audible':int(unreal.BigFishRunLibrary.get_audible_sound_count(w))}))
except Exception as e:
    print('BGMSTATE|'+json.dumps({'error':str(e)[:200]}))
'''
        def bgm_state():
            out = session.run(probe)
            for line in out.splitlines():
                if line.startswith("BGMSTATE|"):
                    return json.loads(line[len("BGMSTATE|"):])
            raise RuntimeError("No BGMSTATE output: " + out[-500:])

        before = None
        deadline = time.time() + 30
        while time.time() < deadline:
            before = bgm_state()
            if before.get("bgm"):
                break
            time.sleep(0.1)
        if not before or not before.get("bgm"):
            print("BGM_TEST_REPORT", json.dumps({"error": "BGM was not audibly playing", "before": before}))
            print("BGM_VERIFY_FAIL")
            return 1

        for _ in range(6):
            session.run(PRE + r'''
s=unreal.load_asset('/Game/Game/Audio/SFX/S_SFX_Hit.S_SFX_Hit')
for i in range(80):
    unreal.GameplayStatics.play_sound2d(w, s, 1.0, 1.0, 0.0, None, None, False)
''')
            time.sleep(0.02)
            after = bgm_state()
            print("BGM_BURST", json.dumps(after))
            if after.get("audible", 0) >= 32:
                break
        else:
            after = bgm_state()
        saturated = bgm_state()
        print("BGM_TEST_REPORT", json.dumps({"before": before, "after": saturated}, ensure_ascii=False))
        if saturated.get("audible", 0) < 32:
            print("BGM_VERIFY_FAIL", "audio voice limit was not reached")
            return 1
        if not saturated.get("bgm"):
            print("BGM_VERIFY_FAIL", "BGM was culled under 32-channel saturation")
            return 1
        print("BGM_VERIFY_PASS")
        return 0
    finally:
        session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
