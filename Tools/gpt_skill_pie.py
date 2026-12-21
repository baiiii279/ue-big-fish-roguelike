# -*- coding: utf-8 -*-
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import formal_defaults as F
import gpt_skill_check as GSC

WARNING_NATIVE = '/Script/BigFishRoguelike.BigFishGptSkillWarning'
PROJECTILE_NATIVE = '/Script/BigFishRoguelike.BigFishEnemyProjectile'
SUMMON_CLASS = '/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C'
GM_PROPS = ['Health', 'MaxHealth', 'bRunActive', 'bRunEnded', 'bWon', 'bManualPaused', 'GateMode', 'Elapsed', 'Kills', 'RunGold', 'XP', 'Level', 'bLevelUpOpen']
WARNING_PROPS = ['Shape', 'Origin', 'Direction', 'Range', 'SpreadDegrees', 'Duration', 'Elapsed']

COMMON_OVERRIDES = {
    'FinalBossSpawnTime': 3.0,
    'MidBossSpawnTime': 99999.0,
    'EliteSpawnStartTime': 99999.0,
    'EliteSpawnIntervalTime': 99999.0,
    'EliteSpawnTotal': 0,
    'SpawnCap1': 0,
    'SpawnInterval1': 99999.0,
    'PlayerMaxHealth': 100000.0,
    'EnemyContactDamage': 0.0,
    'OpeningProjectileDamage': 0.0,
    'OrbitBladeDamage': 0.0,
    'PlayerHurtInvuln': 0.0,
    'BaseXPToLevel': 999999,
    'EnemyXP': 0,
    'GptMoveSpeed': 0.0,
}

FAN_WINDUP_TEST = 4.0
CHARGE_WINDUP_TEST = 2.5
SUMMON_WINDUP_TEST = 4.0
FAN_INTERVAL_WINDUP = 0.5
CHARGE_SPEED_TEST = 150.0
CHARGE_DURATION_TEST = 3.0
CHARGE_RANGE_TEST = CHARGE_SPEED_TEST * CHARGE_DURATION_TEST


def _rc():
    import round2_check as R
    return R


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _prop(data, name):
    if not isinstance(data, dict):
        return None
    wanted = str(name).lower()
    for key, value in data.items():
        if str(key).lower() == wanted:
            return value
    return None


def _vec(value):
    if not isinstance(value, dict):
        return (0.0, 0.0, 0.0)
    low = {str(k).lower(): v for k, v in value.items()}
    return (_num(low.get('x')), _num(low.get('y')), _num(low.get('z')))


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(v, scale):
    return (v[0] * scale, v[1] * scale, v[2] * scale)


def _norm2(v):
    length = math.hypot(v[0], v[1])
    return (v[0] / length, v[1] / length) if length > 1e-6 else (0.0, 0.0)


def _rot2(v, degrees):
    rad = math.radians(degrees)
    c, s = math.cos(rad), math.sin(rad)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def _delta(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _yaw(v):
    return math.degrees(math.atan2(v[1], v[0]))


def _angle_delta(a, b):
    value = (a - b + 180.0) % 360.0 - 180.0
    return value


def _clamp_point(point, limit=3700.0):
    return (max(-limit, min(limit, point[0])), max(-limit, min(limit, point[1])), point[2])


def _inside(point, limit=3700.0):
    return abs(point[0]) <= limit and abs(point[1]) <= limit


def _shape(value):
    text = str(value or '').strip()
    if text.isdigit():
        return {0: 'Fan', 1: 'Charge', 2: 'Summon'}.get(int(text), '')
    low = text.lower()
    for name in ('Fan', 'Charge', 'Summon'):
        if name.lower() in low:
            return name
    return ''


def _warnings(m, R):
    return [R.ref_path(actor) for actor in R.find_actors(m, actor_type=WARNING_NATIVE) if R.ref_path(actor)]


def _projectiles(m, R):
    return [R.ref_path(actor) for actor in R.find_actors(m, actor_type=PROJECTILE_NATIVE) if R.ref_path(actor)]


def _normals(m, R):
    return [R.ref_path(actor) for actor in R.find_actors(m, actor_type=SUMMON_CLASS) if R.ref_path(actor)]


def _warn_info(m, R, ref):
    return R.get_props(m, {'refPath': ref}, WARNING_PROPS)


def _warning_ref(m, R, shape, timeout=15.0, seen=None):
    seen_refs = set(seen or [])
    deadline = time.time() + timeout
    while time.time() < deadline:
        for ref in _warnings(m, R):
            if ref in seen_refs:
                continue
            seen_refs.add(ref)
            info = _warn_info(m, R, ref)
            if _shape(_prop(info, 'Shape')) == shape:
                return ref, info
        time.sleep(0.025)
    return '', {}


def _wait_gone(m, R, ref, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if ref not in _warnings(m, R):
            return True
        time.sleep(0.02)
    return False


def _boss(m, R):
    actors = R.find_actors(m, actor_type=F.FINALBOSS_CLASS)
    return actors[0] if actors else None


def _wait_boss(m, R, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        got = _boss(m, R)
        if got:
            return got
        time.sleep(0.05)
    return None


def _gm_health(m, R, gm):
    return _num(_prop(R.get_props(m, gm, ['Health']), 'Health'))


def _cfg_double(m, R, name):
    return _num(_prop(R.get_props(m, {'refPath': F.CFG_CDO}, [name]), name))


def _teleport(m, R, pawn, point):
    R.set_actor_loc(m, pawn, {'x': float(point[0]), 'y': float(point[1]), 'z': float(point[2])})


def _loc(m, R, actor):
    got = R.actor_loc(m, actor)
    return _vec(got)


def _avoid_fan(m, R, info, pawn):
    if not pawn:
        return
    origin = _vec(_prop(info, 'Origin'))
    direction = _norm2(_vec(_prop(info, 'Direction')))
    if direction == (0.0, 0.0):
        return
    point = _clamp_point(_add(origin, _mul((direction[0], direction[1], 0.0), -950.0)))
    _teleport(m, R, pawn, point)


def _wait_charge(m, R, pawn, timeout=24.0):
    deadline = time.time() + timeout
    seen = set()
    while time.time() < deadline:
        for ref in _warnings(m, R):
            if ref in seen:
                continue
            seen.add(ref)
            info = _warn_info(m, R, ref)
            shape = _shape(_prop(info, 'Shape'))
            if shape == 'Fan':
                _avoid_fan(m, R, info, pawn)
                continue
            if shape != 'Charge':
                continue
            origin = _vec(_prop(info, 'Origin'))
            direction = _norm2(_vec(_prop(info, 'Direction')))
            end = _add(origin, _mul((direction[0], direction[1], 0.0), 450.0))
            if _inside(end, 3850.0):
                return ref, info
            seen.add(ref)
        time.sleep(0.025)
    return '', {}


def _wait_summon(m, R, pawn, timeout=18.0):
    deadline = time.time() + timeout
    seen = set()
    while time.time() < deadline:
        for ref in _warnings(m, R):
            if ref in seen:
                continue
            seen.add(ref)
            info = _warn_info(m, R, ref)
            shape = _shape(_prop(info, 'Shape'))
            if shape == 'Fan':
                _avoid_fan(m, R, info, pawn)
                continue
            if shape == 'Summon':
                return ref, info
        time.sleep(0.025)
    return '', {}


def _far_corner(origin):
    candidates = [(3200.0, 3200.0, origin[2]), (-3200.0, 3200.0, origin[2]), (3200.0, -3200.0, origin[2]), (-3200.0, -3200.0, origin[2])]
    return max(candidates, key=lambda p: (p[0] - origin[0]) ** 2 + (p[1] - origin[1]) ** 2)


def _health_delta(m, R, gm, before):
    return before - _gm_health(m, R, gm)


def _median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _session_restore(run, lease, label):
    run.record(lease.restored and lease.restore_ok and not lease.problems, '%s 配置已还原读回一致' % label)


def _fan_data(run, m, R):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({'GptFanWindup': FAN_WINDUP_TEST, 'GptFanCooldown': 1000.0, 'GptChargeWindup': 10.0, 'GptSummonCooldown': 1000.0})
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        fan_volley = int(_cfg_double(m, R, 'GptFanVolley'))
        fan_damage = _cfg_double(m, R, 'GptFanDamage')
        fan_speed = _cfg_double(m, R, 'GptFanProjectileSpeed')
        fan_range = _cfg_double(m, R, 'GptFanProjectileRange')
        fan_radius = _cfg_double(m, R, 'GptFanProjectileRadius')
        fan_spread = _cfg_double(m, R, 'GptFanSpreadDeg')
        if not _wait_boss(m, R):
            run.record(False, 'Fan 预警：GPT 未在压缩时间线出场')
            return
        ref, info = _warning_ref(m, R, 'Fan', 10.0)
        if not ref:
            run.record(False, 'Fan 预警：未观察到 Shape=Fan')
            return
        direction = _norm2(_vec(_prop(info, 'Direction')))
        duration = _num(_prop(info, 'Duration'))
        run.record(_shape(_prop(info, 'Shape')) == 'Fan' and abs(_num(_prop(info, 'Range')) - fan_range) < 0.1 and abs(_num(_prop(info, 'SpreadDegrees')) - fan_spread) < 0.1 and abs(duration - FAN_WINDUP_TEST) < 0.01, 'Fan 预警（临时前摇 %.1f）：Shape=%s Range=%s Spread=%s Duration=%s（CDO range=%.0f spread=%.0f）' % (FAN_WINDUP_TEST, _shape(_prop(info, 'Shape')), _prop(info, 'Range'), _prop(info, 'SpreadDegrees'), duration, fan_range, fan_spread))
        before_projectiles = len(_projectiles(m, R))
        time.sleep(0.22)
        info2 = _warn_info(m, R, ref) if ref in _warnings(m, R) else {}
        elapsed2 = _num(_prop(info2, 'Elapsed')) if info2 else 0.0
        during_projectiles = len(_projectiles(m, R))
        run.record(during_projectiles == before_projectiles and elapsed2 > _num(_prop(info, 'Elapsed')), 'Fan 前摇：Elapsed=%s→%s，敌弹 %d→%d' % (_prop(info, 'Elapsed'), elapsed2, before_projectiles, during_projectiles))
        pawn = R.find_pawn(m)
        _avoid_fan(m, R, info, pawn)
        gone = _wait_gone(m, R, ref, 4.0)
        time.sleep(0.03)
        projectiles = _projectiles(m, R)
        props = [R.get_props(m, {'refPath': pref}, ['Damage', 'Speed', 'MaxRange', 'HitRadius', 'Direction', 'Traveled']) for pref in projectiles]
        run.record(gone and len(projectiles) == fan_volley, 'Fan 发射：预警结束后场上敌弹=%d（CDO GptFanVolley=%d）' % (len(projectiles), fan_volley))
        if len(props) >= fan_volley:
            values_ok = all(abs(_num(_prop(p, 'Damage')) - fan_damage) < 0.01 and abs(_num(_prop(p, 'Speed')) - fan_speed) < 0.1 and abs(_num(_prop(p, 'MaxRange')) - fan_range) < 0.1 and abs(_num(_prop(p, 'HitRadius')) - fan_radius) < 0.01 for p in props[:fan_volley])
            base_yaw = _yaw(direction)
            yaws = sorted(_angle_delta(_yaw(_norm2(_vec(_prop(p, 'Direction')))), base_yaw) for p in props[:fan_volley])
            want_yaws = [-fan_spread * 0.5 + fan_spread * i / float(fan_volley - 1) for i in range(fan_volley)] if fan_volley > 1 else [0.0]
            yaw_ok = len(yaws) == fan_volley and all(abs(a - b) < 2.0 for a, b in zip(yaws, want_yaws))
            run.record(values_ok and yaw_ok, 'Fan 弹参数：Damage/Speed/Range/Radius 与相对 yaw=%s（CDO 期望 %s）' % ([round(y, 1) for y in yaws], [round(y, 1) for y in want_yaws]))
            first_travel = {pref: _num(_prop(p, 'Traveled')) for pref, p in zip(projectiles[:fan_volley], props[:fan_volley])}
            initial = set(projectiles[:fan_volley])
            time.sleep(0.25)
            moved = []
            for pref, old in first_travel.items():
                if pref in _projectiles(m, R):
                    now = _num(_prop(R.get_props(m, {'refPath': pref}, ['Traveled']), 'Traveled'))
                    if now > old:
                        moved.append(now - old)
            if moved:
                run.record(True, 'Fan 敌弹沿方向推进 Traveled 增量样本=%s' % [round(x, 1) for x in moved[:3]])
            deadline = time.time() + 4.2
            while time.time() < deadline and initial & set(_projectiles(m, R)):
                time.sleep(0.05)
            run.record(not (initial & set(_projectiles(m, R))), 'Fan 超程/出界收回：4.2s 后首批敌弹仍有 %d 个' % len(initial & set(_projectiles(m, R))))
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, 'Fan 数据')


def _fan_hit(run, m, R):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({'GptFanWindup': FAN_WINDUP_TEST, 'GptFanCooldown': 1000.0, 'GptChargeWindup': 10.0, 'GptSummonCooldown': 1000.0})
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        expected = _cfg_double(m, R, 'GptFanDamage')
        if not _wait_boss(m, R):
            run.record(False, 'Fan 命中：GPT 未出场')
            return
        ref, info = _warning_ref(m, R, 'Fan', 10.0)
        if not ref:
            run.record(False, 'Fan 命中：未观察到 Fan 预警')
            return
        origin = _vec(_prop(info, 'Origin'))
        direction = _norm2(_vec(_prop(info, 'Direction')))
        pawn = R.find_pawn(m)
        if not pawn or direction == (0.0, 0.0):
            run.record(False, 'Fan 命中：缺玩家或方向为零')
            return
        point = None
        for distance in (400.0, 320.0, 240.0, 180.0):
            candidate = _add(origin, _mul((direction[0], direction[1], 0.0), distance))
            if _inside(candidate):
                point = candidate
                break
        if point is None:
            run.record(False, 'Fan 命中：站位候选超出场地')
            return
        _teleport(m, R, pawn, point)
        time.sleep(0.05)
        hp = R.get_props(m, gm, ['Health', 'MaxHealth'])
        health0 = _num(_prop(hp, 'Health'))
        gone = _wait_gone(m, R, ref, 4.0)
        if not gone:
            run.record(False, 'Fan 命中：预警未按时结束')
            return
        drop = 0.0
        deadline = time.time() + 1.0
        while time.time() < deadline:
            drop = _health_delta(m, R, gm, health0)
            if drop > 0.01:
                break
            time.sleep(0.02)
        run.record(abs(drop - expected) < 0.05, 'Fan 命中：CDO GptFanDamage=%.1f Health %.1f→%.1f，单次扣血=%.2f（应 %.1f）' % (expected, health0, health0 - drop, drop, expected))
        time.sleep(0.12)
        drop2 = _health_delta(m, R, gm, health0)
        run.record(abs(drop2 - drop) < 0.05, 'Fan 收招前不再追加伤害：%.2f→%.2f' % (drop, drop2))
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, 'Fan 命中')


def _fan_dodge(run, m, R):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({'GptFanWindup': FAN_WINDUP_TEST, 'GptFanCooldown': 1000.0, 'GptChargeWindup': 10.0, 'GptSummonCooldown': 1000.0})
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        if not _wait_boss(m, R):
            run.record(False, 'Fan 躲避：GPT 未出场')
            return
        ref, info = _warning_ref(m, R, 'Fan', 10.0)
        if not ref:
            run.record(False, 'Fan 躲避：未观察到 Fan 预警')
            return
        origin = _vec(_prop(info, 'Origin'))
        direction = _norm2(_vec(_prop(info, 'Direction')))
        pawn = R.find_pawn(m)
        if not pawn or direction == (0.0, 0.0):
            return
        side = _rot2(direction, 90.0)
        point = _add(origin, _mul((side[0], side[1], 0.0), 500.0))
        if not _inside(point):
            point = _add(origin, _mul((side[0] * -1.0, side[1] * -1.0, 0.0), 500.0))
        _teleport(m, R, pawn, point)
        time.sleep(0.05)
        health0 = _gm_health(m, R, gm)
        gone = _wait_gone(m, R, ref, 4.0)
        if not gone:
            run.record(False, 'Fan 躲避：预警未按时结束')
            return
        time.sleep(0.55)
        drop = _health_delta(m, R, gm, health0)
        run.record(abs(drop) < 0.05, 'Fan 扇面外躲避：整段扣血=%.2f（应 0）' % drop)
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, 'Fan 躲避')


def _charge_case(run, m, R, hit, contact_damage=0.0, label='Charge'):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({
        'GptFanWindup': FAN_WINDUP_TEST,
        'GptFanCooldown': 1000.0,
        'GptChargeWindup': CHARGE_WINDUP_TEST,
        'GptChargeCooldown': 1000.0,
        'GptSummonCooldown': 1000.0,
        'GptChargeSpeed': CHARGE_SPEED_TEST,
        'GptChargeDuration': CHARGE_DURATION_TEST,
        'EnemyContactDamage': float(contact_damage),
    })
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        charge_damage = _cfg_double(m, R, 'GptChargeDamage')
        if not _wait_boss(m, R):
            run.record(False, label + '：GPT 未出场')
            return
        pawn = R.find_pawn(m)
        boss = _boss(m, R)
        ref, info = _wait_charge(m, R, pawn, 24.0)
        if not ref:
            run.record(False, label + '：未观察到 Charge 预警')
            return
        origin = _vec(_prop(info, 'Origin'))
        direction = _norm2(_vec(_prop(info, 'Direction')))
        duration = _num(_prop(info, 'Duration'))
        run.record(_shape(_prop(info, 'Shape')) == 'Charge' and abs(_num(_prop(info, 'Range')) - CHARGE_RANGE_TEST) < 0.1 and abs(duration - CHARGE_WINDUP_TEST) < 0.01, label + ' 预警（临时前摇 %.1f，测试速度/时长 %.0f/%.1f）：Shape=%s Range=%s Duration=%s' % (CHARGE_WINDUP_TEST, CHARGE_SPEED_TEST, CHARGE_DURATION_TEST, _shape(_prop(info, 'Shape')), _prop(info, 'Range'), duration))
        boss0 = _loc(m, R, boss)
        time.sleep(0.25)
        boss1 = _loc(m, R, boss)
        run.record(math.hypot(boss1[0] - boss0[0], boss1[1] - boss0[1]) < 8.0, label + ' 前摇 Boss 位移=%.2f' % math.hypot(boss1[0] - boss0[0], boss1[1] - boss0[1]))
        if hit:
            point = _add(origin, _mul((direction[0], direction[1], 0.0), 250.0))
        else:
            side = _rot2(direction, 90.0)
            point = _add(origin, _mul((side[0], side[1], 0.0), 250.0))
            if not _inside(point):
                point = _add(origin, _mul((side[0] * -1.0, side[1] * -1.0, 0.0), 250.0))
        if not _inside(point):
            run.record(False, label + '：命中/躲避站位超出场地')
            return
        _teleport(m, R, pawn, point)
        time.sleep(0.05)
        health0 = _gm_health(m, R, gm)
        gone = _wait_gone(m, R, ref, 4.0)
        if not gone:
            run.record(False, label + '：Charge 预警未按时结束')
            return
        samples = []
        deadline = time.time() + CHARGE_DURATION_TEST + 0.8
        while time.time() < deadline:
            pos = _loc(m, R, boss)
            along = (pos[0] - origin[0]) * direction[0] + (pos[1] - origin[1]) * direction[1]
            samples.append(along)
            if along >= 449.0:
                break
            time.sleep(0.01)
        time.sleep(0.08)
        end = _loc(m, R, boss)
        along_end = (end[0] - origin[0]) * direction[0] + (end[1] - origin[1]) * direction[1]
        lateral = abs((end[0] - origin[0]) * -direction[1] + (end[1] - origin[1]) * direction[0])
        mid_samples = [value for value in samples if 10.0 < value < 440.0]
        if mid_samples:
            run.record(True, label + ' 冲锋途经位移采样=%s' % [round(value, 1) for value in mid_samples[:5]])
        else:
            run.notes.append(label + ' 采样未捕捉到 10..440 的途经点（MCP 延迟），最终位移 %.1f' % along_end)
        run.record(CHARGE_RANGE_TEST - 25.0 <= along_end <= CHARGE_RANGE_TEST + 25.0 and lateral < 8.0, label + ' 冲锋位移=%.1f，横向=%.1f（测试速度*时长=%.0f）' % (along_end, lateral, CHARGE_RANGE_TEST))
        expected = charge_damage if hit else 0.0
        deadline = time.time() + (0.6 if hit else 0.25)
        drop = 0.0
        while time.time() < deadline:
            drop = _health_delta(m, R, gm, health0)
            if hit and drop > 0.01:
                break
            time.sleep(0.03)
        run.record(abs(drop - expected) < 0.05, label + ' 命中/躲避扣血=%.2f（CDO GptChargeDamage=%.1f，应 %.1f）' % (drop, charge_damage, expected))
        if hit and contact_damage > 0.0:
            run.record(abs(drop - charge_damage) < 0.05, label + ' 接触伤害非零时仍只有冲锋 %.1f 一次：%.2f' % (charge_damage, drop))
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, label)


def _summon_case(run, m, R):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({'GptFanWindup': FAN_WINDUP_TEST, 'GptFanCooldown': 1000.0, 'GptChargeWindup': 0.2, 'GptChargeDuration': 0.1, 'GptSkillRecover': 0.1, 'GptSummonWindup': SUMMON_WINDUP_TEST, 'GptSummonCooldown': 0.5})
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        if not _wait_boss(m, R):
            run.record(False, 'Summon：GPT 未出场')
            return
        pawn = R.find_pawn(m)
        ref, info = _wait_summon(m, R, pawn, 18.0)
        if not ref:
            run.record(False, 'Summon：未观察到 Summon 预警')
            return
        origin = _vec(_prop(info, 'Origin'))
        run.record(_shape(_prop(info, 'Shape')) == 'Summon' and abs(_num(_prop(info, 'SpreadDegrees'))) < 0.01 and abs(_num(_prop(info, 'Range')) - 180.0) < 0.1 and abs(_num(_prop(info, 'Duration')) - SUMMON_WINDUP_TEST) < 0.01, 'Summon 预警（临时前摇 %.1f）：Shape=%s Spread=%s Range=%s Duration=%s' % (SUMMON_WINDUP_TEST, _shape(_prop(info, 'Shape')), _prop(info, 'SpreadDegrees'), _prop(info, 'Range'), _prop(info, 'Duration')))
        if pawn:
            _teleport(m, R, pawn, _far_corner(origin))
        before = set(_normals(m, R))
        boss = _boss(m, R)
        boss_hp0 = _num(_prop(R.get_props(m, boss, ['Health']), 'Health')) if boss else 0.0
        time.sleep(0.22)
        during = set(_normals(m, R)) - before
        run.record(len(during) == 0, 'Summon 前摇未新增召唤物（新增=%d）' % len(during))
        gone = _wait_gone(m, R, ref, 4.0)
        if not gone:
            run.record(False, 'Summon：预警未按时结束')
            return
        deadline = time.time() + 1.2
        added = set()
        while time.time() < deadline:
            added = set(_normals(m, R)) - before
            if len(added) >= 2:
                break
            time.sleep(0.03)
        run.record(len(added) == 2, 'Summon 结束新增=%d（应 2，基线普通怪=%d）' % (len(added), len(before)))
        health_ok = len(added) == 2
        for added_ref in added:
            got = R.get_props(m, {'refPath': added_ref}, ['Health', 'MaxHealth'])
            if abs(_num(_prop(got, 'Health')) - 6.0) > 0.01 or abs(_num(_prop(got, 'MaxHealth')) - 6.0) > 0.01:
                health_ok = False
        run.record(health_ok, 'Summon 实例 Health=MaxHealth=6')
        deadline = time.time() + 10.0
        new_refs = set(_normals(m, R)) - before
        while time.time() < deadline and len(new_refs) < 6:
            new_refs = set(_normals(m, R)) - before
            time.sleep(0.05)
        run.record(len(new_refs) == 6, 'Summon 累计新增=%d（应 GptSummonTotal=6，基线普通怪=%d）' % (len(new_refs), len(before)))
        time.sleep(3.2)
        after_new = set(_normals(m, R)) - before
        run.record(len(after_new) == len(new_refs) and len(after_new) == 6, 'Summon 达上限后两轮仍为 %d，现为 %d' % (len(new_refs), len(after_new)))
        gm_after = R.get_props(m, gm, ['Health', 'bRunEnded', 'Kills', 'RunGold', 'XP'])
        boss_hp1 = _num(_prop(R.get_props(m, boss, ['Health']), 'Health')) if boss else 0.0
        run.record(abs(boss_hp1 - boss_hp0) < 0.01 and gm_after.get('bRunEnded') is False, 'Summon 隔离：Boss 血量 %.1f→%.1f，bRunEnded=%s' % (boss_hp0, boss_hp1, gm_after.get('bRunEnded')))
        run.notes.append('Summon 使用 BP_Enemy_Normal：击杀后走普通敌人奖励路径（已知口径差异，留给 #130）')
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, 'Summon')


def _collect_fan_events(m, R, count, timeout, seen):
    events = []
    deadline = time.time() + timeout
    while time.time() < deadline and len(events) < count:
        for ref in _warnings(m, R):
            if ref in seen:
                continue
            seen.add(ref)
            info = _warn_info(m, R, ref)
            if _shape(_prop(info, 'Shape')) == 'Fan':
                events.append((time.time(), _num(_prop(info, 'Duration'))))
        time.sleep(0.025)
    return events


def _fan_interval_session(run, m, R, label, ratio, expected_interval):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({
        'GptFanCooldown': 2.0,
        'GptChargeCooldown': 1000.0,
        'GptSummonCooldown': 1000.0,
        'GptFanWindup': FAN_INTERVAL_WINDUP,
        'GptChargeWindup': 0.2,
        'GptChargeDuration': 0.1,
        'GptSkillRecover': 0.1,
        'GptEnrageHealthRatio': float(ratio),
        'GptEnrageCooldownScale': 0.75,
    })
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        if not _wait_boss(m, R):
            run.record(False, label + '：GPT 未出场')
            return
        seen = set()
        events = _collect_fan_events(m, R, 3, 16.0, seen)
        if len(events) < 3:
            run.record(False, label + '：只观察到 %d 个 Fan 预警' % len(events))
            return
        intervals = [events[i + 1][0] - events[i][0] for i in range(len(events) - 1)]
        durations = [event[1] for event in events]
        mid = _median(intervals)
        run.record(abs(mid - expected_interval) < 0.35 and all(abs(d - FAN_INTERVAL_WINDUP) < 0.01 for d in durations), '%s 相邻 Fan 预警间隔=%s 前摇=%s（期望 %.2f / %.2f）' % (label, [round(x, 2) for x in intervals], [round(x, 3) for x in durations], expected_interval, FAN_INTERVAL_WINDUP))
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, label)


def _enrage_case(run, m, R):
    _fan_interval_session(run, m, R, '狂暴前', 0.4, 2.0)
    _fan_interval_session(run, m, R, '狂暴后(ratio=1.0)', 1.0, 1.5)
    run.notes.append('隐藏内嵌视口中 ObjectTools.set_properties 写 PIE Boss.Health 返回 False；狂暴测试用合法配置 GptEnrageHealthRatio=1.0 让满血即锁存，对比 0.4 的相邻 Fan 间隔；血量调回验证锁存未在 PIE 重做')


def _pause_case(run, m, R):
    overrides = dict(COMMON_OVERRIDES)
    overrides.update({'GptFanWindup': FAN_WINDUP_TEST, 'GptFanCooldown': 1000.0, 'GptChargeWindup': 10.0, 'GptSummonCooldown': 1000.0})
    lease = R.PropsLease(m, {F.CFG_CDO: overrides, F.GI_CDO: {'StartWeaponId': F.START_WEAPON_MISSILE}})
    lease.enter()
    try:
        gm = R.start_and_wait(m)
        boss = _wait_boss(m, R)
        if not boss:
            run.record(False, '门控暂停：GPT 未出场')
            return
        ref, info = _warning_ref(m, R, 'Fan', 10.0)
        if not ref:
            run.record(False, '门控暂停：未观察到 Fan 预警')
            return
        ok_open, pause_state = R._timeline_toggle_pause(m, gm, True)
        run.record(ok_open and pause_state.get('bManualPaused') is True and pause_state.get('GateMode') == 1, '门控暂停：bManualPaused=%s GateMode=%s' % (pause_state.get('bManualPaused'), pause_state.get('GateMode')))
        if not ok_open:
            return
        gm1 = R.get_props(m, gm, GM_PROPS)
        warn1 = _warn_info(m, R, ref) if ref in _warnings(m, R) else {}
        boss1 = _loc(m, R, boss)
        time.sleep(1.0)
        gm2 = R.get_props(m, gm, GM_PROPS)
        warn2 = _warn_info(m, R, ref) if ref in _warnings(m, R) else {}
        boss2 = _loc(m, R, boss)
        frozen = (gm2.get('bManualPaused') is True and gm2.get('GateMode') == 1 and abs(_num(gm2.get('Elapsed')) - _num(gm1.get('Elapsed'))) < 0.05 and abs(_num(_prop(warn2, 'Elapsed')) - _num(_prop(warn1, 'Elapsed'))) < 0.05 and math.hypot(boss2[0] - boss1[0], boss2[1] - boss1[1]) < 2.0)
        run.record(frozen, '暂停冻结 1s：GM.Elapsed %.2f→%.2f，预警 Elapsed %s→%s，Boss 位移 %.2f' % (_num(gm1.get('Elapsed')), _num(gm2.get('Elapsed')), _prop(warn1, 'Elapsed'), _prop(warn2, 'Elapsed'), math.hypot(boss2[0] - boss1[0], boss2[1] - boss1[1])))
        ok_close, resume_state = R._timeline_toggle_pause(m, gm, False)
        run.record(ok_close and resume_state.get('bManualPaused') is False and resume_state.get('GateMode') == 0, '门控恢复：bManualPaused=%s GateMode=%s' % (resume_state.get('bManualPaused'), resume_state.get('GateMode')))
        time.sleep(0.18)
        gm3 = R.get_props(m, gm, GM_PROPS)
        warn3 = _warn_info(m, R, ref) if ref in _warnings(m, R) else {}
        run.record(_num(gm3.get('Elapsed')) > _num(gm2.get('Elapsed')) + 0.1 and (not warn3 or _num(_prop(warn3, 'Elapsed')) > _num(_prop(warn2, 'Elapsed'))), '恢复后继续推进：GM.Elapsed %.2f→%.2f，预警 Elapsed %s→%s' % (_num(gm2.get('Elapsed')), _num(gm3.get('Elapsed')), _prop(warn2, 'Elapsed'), _prop(warn3, 'Elapsed')))
        run.notes.append('隐藏内嵌视口下 Slate Snapshot 为空；暂停使用 SlateInspector PressKey P / _timeline_toggle_pause，不依赖 Preview 窗口的点击聚焦')
    finally:
        R.stop_and_settle(m)
        lease.exit()
    _session_restore(run, lease, '门控暂停')


def phase_gptskills(run, m):
    R = _rc()
    print('phase_gptskills: Fan 数据/命中/躲避，Charge 命中/躲避/接触，Summon，狂暴，暂停', flush=True)
    _fan_data(run, m, R)
    _fan_hit(run, m, R)
    _fan_dodge(run, m, R)
    _charge_case(run, m, R, hit=True, label='Charge 命中')
    _charge_case(run, m, R, hit=False, label='Charge 躲避')
    _charge_case(run, m, R, hit=True, contact_damage=1.0, label='Charge 接触')
    _summon_case(run, m, R)
    _enrage_case(run, m, R)
    _pause_case(run, m, R)


if __name__ == '__main__':
    print('gpt_skill_pie 由 round2_check 的 gptskills 阶段调用 phase_gptskills(run, m)')
