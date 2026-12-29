import json
import time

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

GONE_CODE = r'''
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
'''


def read_marked_state(session, code, mark):
    output = session.run(code)
    return parse_mark(output, mark)


def parse_mark(output, prefix):
    for line in output.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix):])
    raise RuntimeError("Missing " + prefix + " in " + output[-600:])


def wait_for(read_state, predicate, timeout, description):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = read_state()
        if predicate(last):
            return last
        time.sleep(0.05)
    raise RuntimeError(f"Timed out waiting for {description}: {str(last)[:700]}")


def pool_of(state, key):
    return ((state.get("pool") or {}).get("pools") or {}).get(POOL_KEYS[key]) or {}


def budget_of(state):
    return (state.get("pool") or {}).get("budget") or {}
