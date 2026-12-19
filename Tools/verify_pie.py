# -*- coding: utf-8 -*-
"""New-project PIE smoke gate (adapted from old verify_pie mode).

- Only auto start/stop PIE when editor is idle (IsPIERunning=False).
- Never StopPIE a session this script did not start.
- Scans only the forced project session log (<ROOT>/Saved/Logs/<project>.log,
  overridden by UE_VERIFY_SESSION_LOG).
- Restores formal defaults after any temp overrides.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from formal_defaults import (
    ARENA_LEVEL,
    CFG_CDO,
    ELITE_CLASS,
    ENEMY_CLASSES,
    ENEMY_KINDS,
    FINALBOSS_CLASS,
    FORMAL_CFG,
    FORMAL_WAVE,
    GATE_SAVE_ASSETS,
    GI_ASSET,
    GI_CDO,
    GM_CLASS,
    MENU_LEVEL,
    MIDBOSS_CLASS,
    ORBIT_BLADE_CLASS,
    ORBIT_BLADE_PROPS,
    PAWN_CLASS,
    START_WEAPON_BLADE,
    START_WEAPON_MISSILE,
    PROJECTILE_CLASS,
    SHORT_CFG,
    WAVE_CDO,
    WAVE_CLASS,
    check_map,
)
from sim_full_run import (  # noqa: E402
    assert_result_copy,
    collect_widget_texts,
    read_slate_live_texts,
)
from mcp_ue import (  # noqa: E402
    GateLock,
    Mcp,
    McpError,
    TS_APP,
    current_level,
    find_actors,
    get_props,
    is_pie_running,
    load_level,
    probe_mcp,
    PropsLease,
    ref_path,
    resolve_enemy_classes,
    start_pie,
    stop_pie,
)
from session_log import (  # noqa: E402
    REASON_TEXT,
    candidates,
    choose_session,
    forced_log_path,
    mark_session,
    scan_since,
)

EVIDENCE_DIR = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie" / "verify-gate"
VERIFY_SHORT_CFG = dict(SHORT_CFG)
VERIFY_SHORT_CFG.update({"BaseXPToLevel": 100000, "EnemyXP": 0})

SHARED_STAT_KEYS = [
    ("PlayerStopDistance", "PlayerStopDistance"),
    ("PlayerApproachBand", "PlayerApproachBand"),
    ("SeparationRadius", "EnemySeparationRadius"),
    ("SeparationSpeed", "EnemySeparationSpeed"),
    ("SeparationDamping", "EnemySeparationDamping"),
]
ENEMY_STAT_PROPS = ["MaxHealth", "MoveSpeed"] + [prop for prop, _ in SHARED_STAT_KEYS]
ENEMY_STAT_KEYS = {
    kind: [("MaxHealth", "Enemy%sHealth" % kind), ("MoveSpeed", "Enemy%sMoveSpeed" % kind)] + SHARED_STAT_KEYS
    for kind in ENEMY_KINDS
}


def _loc(mcp, ref):
    if not ref:
        return None
    v = get_props(mcp, ref, ["RelativeLocation"]).get("RelativeLocation")
    if not isinstance(v, dict):
        return None
    try:
        return (float(v.get("x", v.get("X"))), float(v.get("y", v.get("Y"))))
    except (TypeError, ValueError):
        return None


def _root_loc(mcp, actor):
    root = get_props(mcp, actor, ["RootComponent"]).get("RootComponent")
    ref = root.get("refPath") if isinstance(root, dict) else ""
    return _loc(mcp, ref) if ref else None


def orbit_blade_check(mcp, expect, enemy_classes, record, notes, choice) -> None:
    count = int(expect["OrbitBladeCount"])
    blades = find_actors(mcp, actor_type=ORBIT_BLADE_CLASS)
    if choice == START_WEAPON_BLADE:
        record(len(blades) == count, "环绕刃：镰刀局运行时数量 %d；配置 OrbitBladeCount=%d" % (len(blades), count))
        if len(blades) != count:
            return
    else:
        record(not blades, "环绕刃：导弹局运行时数量 %d（选导弹不自带镰刀，须为 0）" % len(blades))
        return
    pawns = find_actors(mcp, actor_type=PAWN_CLASS)
    ploc = _root_loc(mcp, pawns[0]) if pawns else None
    if ploc is None:
        record(False, "环绕刃：玩家根组件位置读不到，无法核半径/旋转中心")
        return
    radius = float(expect["OrbitBladeRadius"])
    speed = float(expect["OrbitBladeAngularSpeed"])
    contact = float(expect["OrbitBladeContactRadius"])
    gms = find_actors(mcp, actor_type=GM_CLASS)
    gm_props = get_props(mcp, gms[0], ["RunDamageBonus"]) if gms else {}
    run_bonus = float(gm_props.get("RunDamageBonus") or 0.0)
    blade_damage = float(expect["OrbitBladeDamage"]) + run_bonus
    dmg = blade_damage
    angles = {}
    for blade in blades:
        blade_path = ref_path(blade)
        short = blade_path.rsplit(".", 1)[-1]
        props = get_props(mcp, blade, list(ORBIT_BLADE_PROPS) + ["bOrbit", "OrbitAngle"])
        for prop, key in ORBIT_BLADE_PROPS.items():
            if prop == "WeaponDamage":
                want = blade_damage
            else:
                want = float(expect[key])
            have = props.get(prop)
            ok = isinstance(have, (int, float)) and abs(float(have) - want) < 1e-3
            if prop == "WeaponDamage":
                record(ok, "环绕刃：%s %s=%s；配置 %s=%s + RunDamageBonus=%s" % (
                    short, prop, have, key, want - run_bonus, run_bonus))
            else:
                record(ok, "环绕刃：%s %s=%s；配置 %s=%s" % (short, prop, have, key, want))
        record(bool(props.get("bOrbit")), "环绕刃：%s bOrbit=%s（必须绕角色旋转）" % (short, props.get("bOrbit")))
        loc = _loc(mcp, blade_path + ".BladeMesh")
        if loc is None:
            record(False, "环绕刃：%s 的 BladeMesh 位置读不到" % short)
        else:
            dist = math.hypot(loc[0] - ploc[0], loc[1] - ploc[1])
            record(
                abs(dist - radius) <= 2.0,
                "环绕刃：%s 到玩家 %.2f；配置 OrbitBladeRadius=%.2f（容差 2）" % (short, dist, radius),
            )
        angles[blade_path] = (props.get("OrbitAngle"), time.time())
    time.sleep(1.0)
    for blade_path, (a0, t0) in angles.items():
        short = blade_path.rsplit(".", 1)[-1]
        a1 = get_props(mcp, blade_path, ["OrbitAngle"]).get("OrbitAngle")
        dt = time.time() - t0
        if isinstance(a0, (int, float)) and isinstance(a1, (int, float)) and dt > 0.2:
            rate = (float(a1) - float(a0)) / dt
            tol = max(10.0, speed * 0.15)
            record(
                abs(rate - speed) <= tol,
                "环绕刃：%s 转速 %.1f°/s（%.1f→%.1f / %.2fs）；配置 OrbitBladeAngularSpeed=%.1f，容差 %.1f"
                % (short, rate, float(a0), float(a1), dt, speed, tol),
            )
        else:
            record(False, "环绕刃：%s 的 OrbitAngle 两次采样读不到，转速无法核" % short)
    reach = radius + contact + 60.0
    hits = []
    other = []
    prev = {}
    deadline = time.time() + 6.0
    while time.time() < deadline and is_pie_running(mcp):
        alive = []
        for cls in enemy_classes:
            if cls:
                alive.extend(find_actors(mcp, actor_type=cls))
        blade_locs = [p for p in (_loc(mcp, ref_path(b) + ".BladeMesh") for b in blades) if p]
        for enemy in alive:
            short = ref_path(enemy).rsplit(".", 1)[-1]
            hp = get_props(mcp, enemy, ["health"]).get("health")
            if not isinstance(hp, (int, float)):
                continue
            before = prev.get(short)
            prev[short] = float(hp)
            if before is None or before - float(hp) <= 1e-6:
                continue
            loc = _root_loc(mcp, enemy)
            near = min((math.hypot(loc[0] - b[0], loc[1] - b[1]) for b in blade_locs), default=None) if loc else None
            drop = before - float(hp)
            if abs(drop - dmg) < 1e-3:
                hits.append((short, drop, near))
            else:
                other.append((short, drop, near))
        time.sleep(0.5)
    good = [h for h in hits if h[2] is not None and h[2] <= reach]
    if hits:
        notes.append(
            "刃击 %d 次（%.0f 血）：%s"
            % (len(hits), dmg, "; ".join("%s-%.0f@%s" % (h[0], h[1], "-" if h[2] is None else "%.0f" % h[2]) for h in hits))
        )
    if other:
        notes.append(
            "窗口内非刃伤害 %d 次（导弹 20 等）：%s"
            % (len(other), "; ".join("%s-%.0f@%s" % (o[0], o[1], "-" if o[2] is None else "%.0f" % o[2]) for o in other[:8]))
        )
    record(
        len(good) >= 3,
        "环绕刃：窗口内出现 %d 次恰好 %.0f 点掉血且敌人离刃 ≤%.0f 内（需 ≥3）" % (len(good), dmg, reach),
    )


def orbit_blade_segment(mcp, record, notes, restore, choice) -> None:
    override = dict(SPAWN_SURVIVE_OVERRIDE)
    override.update({
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.3,
        "SpawnBatch1": 2,
        "SpawnCap1": 40,
    })
    lease = PropsLease(mcp, {CFG_CDO: override, GI_CDO: {"StartWeaponId": choice}}, GATE_SAVE_ASSETS)
    try:
        if is_pie_running(mcp):
            stop_pie(mcp)
            time.sleep(1.0)
        restore()
        lease.enter()
        enemy_classes = resolve_enemy_classes(mcp, WAVE_CDO)
        start_pie(mcp)
        time.sleep(3.0)
    except McpError as exc:
        record(False, "环绕刃：武器 %d 样本下重启 PIE 失败：%s" % (choice, str(exc)[:160]))
        stop_pie(mcp)
        lease.exit()
        return
    expect = dict(FORMAL_CFG)
    expect.update(override)
    try:
        orbit_blade_check(mcp, expect, enemy_classes, record, notes, choice)
    finally:
        stop_pie(mcp)
        time.sleep(0.8)
        lease.exit()
        for line in lease.problems:
            record(False, "还原守卫(环绕刃)：" + line)
            _guard_error("还原守卫(环绕刃)：" + line)


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def read_formal(mcp: Mcp) -> tuple[dict, dict]:
    cfg = get_props(mcp, {"refPath": CFG_CDO}, list(FORMAL_CFG.keys()))
    wave = get_props(mcp, {"refPath": WAVE_CDO}, list(FORMAL_WAVE.keys()))
    return cfg, wave


def _guard_error(text: str) -> None:
    print("Error: " + text, flush=True)
    print("Error: " + text, file=sys.stderr, flush=True)


SPAWN_SAMPLE_PROPS = [
    "Elapsed",
    "SpawnTimer",
    "CurrentInterval",
    "CurrentBatch",
    "CurrentCap",
    "TotalSpawned",
    "EnemyWeightNormal",
    "EnemyWeightFast",
    "EnemyWeightHeavy",
]
SPAWN_SURVIVE_OVERRIDE = {"PlayerMaxHealth": 99999.0, "EnemyContactDamage": 0.0}


def _spawner_sample(mcp: Mcp, enemy_classes: list[str]) -> dict | None:
    spawners = find_actors(mcp, actor_type=WAVE_CLASS)
    if not spawners:
        return None
    props = get_props(mcp, spawners[0], SPAWN_SAMPLE_PROPS)
    if not props:
        return None
    alive = 0
    for cls in enemy_classes:
        if cls:
            alive += len(find_actors(mcp, actor_type=cls))
    props["Alive"] = alive
    return props


def _collect(mcp: Mcp, enemy_classes: list[str], seconds: float) -> list[dict]:
    series: list[dict] = []
    t0 = time.time()
    while time.time() - t0 < seconds and is_pie_running(mcp):
        sample = _spawner_sample(mcp, enemy_classes)
        if sample:
            series.append(sample)
        time.sleep(0.5)
    return series


def _num(sample: dict, key: str):
    value = sample.get(key)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def spawn_tier_segment(mcp: Mcp, record, notes, enemy_classes: list[str], do_restore) -> None:
    """五档档位 + 8:00 权重切换 + 清场后继续刷（压缩时间轴）。"""
    override = dict(SPAWN_SURVIVE_OVERRIDE)
    override.update({
        "SpawnTierEnd1": 3.0,
        "SpawnTierEnd2": 6.0,
        "SpawnTierEnd3": 9.0,
        "SpawnTierEnd4": 12.0,
        "SpawnInterval1": 0.4,
    })
    tiers = [(3.0, "SpawnInterval1", "SpawnBatch1", "SpawnCap1"),
             (6.0, "SpawnInterval2", "SpawnBatch2", "SpawnCap2"),
             (9.0, "SpawnInterval3", "SpawnBatch3", "SpawnCap3"),
             (12.0, "SpawnInterval4", "SpawnBatch4", "SpawnCap4"),
             (1e9, "SpawnInterval5", "SpawnBatch5", "SpawnCap5")]
    lease = PropsLease(mcp, {CFG_CDO: override}, GATE_SAVE_ASSETS)
    series: list[dict] = []
    try:
        stop_pie(mcp)
        time.sleep(0.5)
        lease.enter()
        start_pie(mcp)
        time.sleep(0.8)
        record(True, "档位采样：临时压缩档位边界到 3/6/9/12 秒")
        series = _collect(mcp, enemy_classes, 14.5)
    except McpError as exc:
        record(False, "档位采样失败：%s" % str(exc)[:160])
    finally:
        stop_pie(mcp)
        time.sleep(0.4)
        lease.exit()
        for line in lease.problems:
            record(False, "还原守卫(档位)：" + line)
            _guard_error("还原守卫(档位)：" + line)
    if not series:
        record(False, "档位采样：没有读到刷怪器样本")
        return

    def want(key):
        return override.get(key, FORMAL_CFG[key])

    def want_tier(ikey, bkey, ckey):
        return (float(want(ikey)), int(want(bkey)), int(want(ckey)))

    early = [s for s in series if 0.6 <= (_num(s, "Elapsed") or 0.0) < 2.6]
    interval1, batch1, cap1 = want_tier("SpawnInterval1", "SpawnBatch1", "SpawnCap1")
    ok_early = bool(early) and all(
        abs((_num(s, "CurrentInterval") or -1) - interval1) < 1e-3
        and int(_num(s, "CurrentBatch") or -1) == batch1
        and int(_num(s, "CurrentCap") or -1) == cap1
        for s in early
    )
    record(ok_early, "档位 1（<3 秒）：间隔 %s 每批 %s 上限 %s，样本 %d 条"
           % (interval1, batch1, cap1, len(early)))

    tier_of = {}
    for idx, (_limit, ikey, bkey, ckey) in enumerate(tiers, start=1):
        ival, batch, cap = want_tier(ikey, bkey, ckey)
        tier_of[(round(ival, 3), batch, cap)] = idx
    seq = []
    unknown = []
    for sample in series:
        elapsed = _num(sample, "Elapsed")
        if elapsed is None or elapsed < 0.6:
            continue
        got = (round(float(_num(sample, "CurrentInterval") or -1.0), 3),
               int(_num(sample, "CurrentBatch") or -1),
               int(_num(sample, "CurrentCap") or -1))
        idx = tier_of.get(got)
        if idx is None:
            unknown.append("Elapsed=%.1f %s" % (elapsed, got))
        else:
            seq.append(idx)
    mono = all(b >= a for a, b in zip(seq, seq[1:]))
    seen = sorted(set(seq))
    record(not unknown and mono and seen == list(range(1, len(tiers) + 1)),
           "档位随 Elapsed 推进：样本 %d 条，档位序列 %s，单调 %s，无法识别 %d 条%s"
           % (len(seq), "-".join(str(i) for i in seen), "是" if mono else "否", len(unknown),
              "" if not unknown else "（" + unknown[0] + "）"))

    late = [s for s in series if (_num(s, "Elapsed") or 0.0) >= 12.5]
    ok_late = bool(late) and all(
        abs((_num(s, "EnemyWeightNormal") or -1) - float(want("SpawnWeightNormalLate"))) < 1e-3
        and abs((_num(s, "EnemyWeightFast") or -1) - float(want("SpawnWeightFastLate"))) < 1e-3
        and abs((_num(s, "EnemyWeightHeavy") or -1) - float(want("SpawnWeightHeavyLate"))) < 1e-3
        for s in late
    )
    first_w = series[0]
    ok_early_w = (
        abs((_num(first_w, "EnemyWeightNormal") or -1) - float(want("EnemyWeightNormal"))) < 1e-3
        and abs((_num(first_w, "EnemyWeightFast") or -1) - float(want("EnemyWeightFast"))) < 1e-3
        and abs((_num(first_w, "EnemyWeightHeavy") or -1) - float(want("EnemyWeightHeavy"))) < 1e-3
    )
    record(ok_early_w, "权重前段：Normal/Fast/Heavy = %s/%s/%s（配置 6/3/1）"
           % (_num(first_w, "EnemyWeightNormal"), _num(first_w, "EnemyWeightFast"),
              _num(first_w, "EnemyWeightHeavy")))
    record(ok_late, "权重切换（8:00 档）：Normal/Fast/Heavy = 4/3/3，样本 %d 条" % len(late))

    notes.append("档位采样：TotalSpawned 峰值 %d，场上峰值 %d，样本 %d 条"
                 % (max(int(_num(s, "TotalSpawned") or 0) for s in series),
                    max(int(_num(s, "Alive") or 0) for s in series), len(series)))


def spawn_cap_segment(mcp: Mcp, record, notes, enemy_classes: list[str], do_restore) -> None:
    """上限：第一档上限压到 4，场上不得越过。"""
    override = dict(SPAWN_SURVIVE_OVERRIDE)
    override.update({
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.2,
        "SpawnBatch1": 3,
        "SpawnCap1": 4,
    })
    lease = PropsLease(mcp, {CFG_CDO: override}, GATE_SAVE_ASSETS)
    series: list[dict] = []
    try:
        stop_pie(mcp)
        time.sleep(0.5)
        lease.enter()
        start_pie(mcp)
        time.sleep(0.8)
        series = _collect(mcp, enemy_classes, 6.0)
    except McpError as exc:
        record(False, "上限采样失败：%s" % str(exc)[:160])
    finally:
        stop_pie(mcp)
        time.sleep(0.4)
        lease.exit()
        for line in lease.problems:
            record(False, "还原守卫(上限)：" + line)
            _guard_error("还原守卫(上限)：" + line)
    if not series:
        record(False, "上限采样：没有读到刷怪器样本")
        return
    cap = int(override["SpawnCap1"])
    peak = max(int(_num(s, "Alive") or 0) for s in series)
    total = max(int(_num(s, "TotalSpawned") or 0) for s in series)
    record(peak <= cap and peak >= 1,
           "上限：上限压到 %d，场上峰值 %d，TotalSpawned 峰值 %d（越界则 >%d）"
           % (cap, peak, total, cap))
    notes.append("上限采样：场上峰值 %d，TotalSpawned 峰值 %d，样本 %d 条" % (peak, total, len(series)))


def spawn_clear_segment(mcp: Mcp, record, notes, enemy_classes: list[str], do_restore) -> None:
    """清场后仍继续刷：只留第一档（低密度），场上被清空后看总刷怪数继续涨。"""
    override = dict(SPAWN_SURVIVE_OVERRIDE)
    override.update({
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 2.0,
        "SpawnBatch1": 1,
        "SpawnCap1": 4,
        "OpeningProjectileDamage": 999.0,
        "OrbitBladeDamage": 999.0,
        "OrbitBladeRadius": 900.0,
        "OrbitBladeContactRadius": 800.0,
        "OrbitBladeAngularSpeed": 720.0,
        "OrbitBladeHitInterval": 0.1,
        "EnemyMaxHealth": 1.0,
    })
    lease = PropsLease(mcp, {CFG_CDO: override, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}}, GATE_SAVE_ASSETS)
    series: list[dict] = []
    try:
        stop_pie(mcp)
        time.sleep(0.5)
        lease.enter()
        start_pie(mcp)
        time.sleep(0.8)
        series = _collect(mcp, enemy_classes, 18.0)
    except McpError as exc:
        record(False, "清场采样失败：%s" % str(exc)[:160])
    finally:
        stop_pie(mcp)
        time.sleep(0.4)
        lease.exit()
        for line in lease.problems:
            record(False, "还原守卫(清场)：" + line)
            _guard_error("还原守卫(清场)：" + line)
    if not series:
        record(False, "清场采样：没有读到刷怪器样本")
        return
    empty = [i for i, s in enumerate(series) if int(_num(s, "Alive") or 0) == 0]
    found = None
    for i in empty:
        before = _num(series[i], "TotalSpawned") or 0.0
        for j in range(i + 1, len(series)):
            after = _num(series[j], "TotalSpawned") or 0.0
            alive = int(_num(series[j], "Alive") or 0)
            if after > before:
                found = (i, before, j, after, alive)
                break
        if found:
            break
    record(found is not None,
           "清场后仍刷：场上清空样本 %d 次，%s"
           % (len(empty),
              "第 %d 条清零后 TotalSpawned %s→%s、场上 %s 只"
              % (found[0], found[1], found[3], found[4]) if found else "未出现清零后继续出怪"))
    notes.append("清场采样：场上峰值 %d，Alive 清零样本 %d 条，TotalSpawned %d→%d，样本 %d 条"
                 % (max(int(_num(s, "Alive") or 0) for s in series), len(empty),
                    int(_num(series[0], "TotalSpawned") or 0),
                    int(_num(series[-1], "TotalSpawned") or 0), len(series)))


BOSS_SAMPLE_PROPS = [
    "Elapsed",
    "TotalSpawned",
    "EliteSpawned",
    "EliteNextTime",
    "bMidBossSpawned",
    "bGptSpawned",
]
BOSS_GM_PROPS = ["bRunEnded", "bWon", "bRunActive", "Kills"]
BOSS_OVERRIDE = {
    "PlayerMaxHealth": 99999.0,
    "EnemyContactDamage": 0.0,
    "BaseXPToLevel": 100000,
    "EnemyMaxHealth": 1.0,
    "SpawnTierEnd1": 9999.0,
    "SpawnInterval1": 0.2,
    "SpawnBatch1": 1,
    "SpawnCap1": 4,
    "EliteSpawnStartTime": 2.0,
    "EliteSpawnIntervalTime": 2.0,
    "EliteSpawnTotal": 3,
    "MidBossSpawnTime": 9.0,
    "FinalBossSpawnTime": 26.0,
    "GrokMaxHealth": 60.0,
    "MidBossMaxHealth": 60.0,
    "GptMaxHealth": 120.0,
}


def _boss_sample(mcp: Mcp) -> dict | None:
    spawners = find_actors(mcp, actor_type=WAVE_CLASS)
    if not spawners:
        return None
    sample = get_props(mcp, spawners[0], BOSS_SAMPLE_PROPS)
    if not sample:
        return None
    gms = find_actors(mcp, actor_type=GM_CLASS)
    sample["gm"] = get_props(mcp, gms[0], BOSS_GM_PROPS) if gms else {}
    for label, cls in (("Grok", ELITE_CLASS), ("GLM", MIDBOSS_CLASS), ("GPT", FINALBOSS_CLASS)):
        sample[label] = len(find_actors(mcp, actor_type=cls))
    return sample


def boss_timeline_segment(mcp: Mcp, record, notes, enemy_classes: list[str], do_restore) -> None:
    """压缩时间轴：精英 2/4/6 秒、GLM 9 秒、GPT 16 秒，击杀 GPT 进通关结算。"""
    override = dict(BOSS_OVERRIDE)
    override["OrbitBladeDamage"] = 999.0
    lease = PropsLease(mcp, {CFG_CDO: override, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}}, GATE_SAVE_ASSETS)
    series: list[dict] = []
    gm_last: dict = {}
    live: list[str] = []
    live_err = ""
    try:
        stop_pie(mcp)
        time.sleep(0.5)
        lease.enter()
        start_pie(mcp)
        time.sleep(1.0)
        t0 = time.time()
        while time.time() - t0 < 40.0 and is_pie_running(mcp):
            sample = _boss_sample(mcp)
            if sample:
                series.append(sample)
                if sample.get("gm"):
                    gm_last = sample["gm"]
                if (sample.get("gm") or {}).get("bRunEnded"):
                    break
            time.sleep(0.35)
        if gm_last.get("bRunEnded"):
            time.sleep(0.8)
            live, live_err = read_slate_live_texts(mcp)
    except McpError as exc:
        record(False, "头目时间轴采样失败：%s" % str(exc)[:160])
    finally:
        stop_pie(mcp)
        time.sleep(0.4)
        lease.exit()
        for line in lease.problems:
            record(False, "还原守卫(头目)：" + line)
            _guard_error("还原守卫(头目)：" + line)
    if not series:
        record(False, "头目时间轴：没有读到刷怪器样本")
        return

    want_start = float(override["EliteSpawnStartTime"])
    want_interval = float(override["EliteSpawnIntervalTime"])
    want_total = int(override["EliteSpawnTotal"])
    want_mid = float(override["MidBossSpawnTime"])
    want_final = float(override["FinalBossSpawnTime"])

    elite_max = max(int(s.get("EliteSpawned") or 0) for s in series)
    record(elite_max == want_total,
           "精英：EliteSpawned 峰值 %d，配置 EliteSpawnTotal=%d" % (elite_max, want_total))
    first_elite = next((s for s in series if int(s.get("EliteSpawned") or 0) >= 1), None)
    ok_first = first_elite is not None and abs((_num(first_elite, "Elapsed") or -99.0) - want_start) <= 2.0
    record(ok_first,
           "精英：首只出现在 Elapsed=%s，配置起点 %s"
           % (_num(first_elite or {}, "Elapsed"), want_start))
    next_ok = True
    next_seen = []
    for count in range(1, want_total + 1):
        hit = next((s for s in series if int(s.get("EliteSpawned") or 0) == count), None)
        if hit is None:
            next_ok = False
            break
        want_next = want_start + count * want_interval
        got_next = _num(hit, "EliteNextTime")
        next_seen.append("%s→%s" % (count, got_next))
        if got_next is None or abs(got_next - want_next) > 0.01:
            next_ok = False
    record(next_ok,
           "精英：EliteNextTime 按间隔 %s 递增，期望 %s，实读 %s"
           % (want_interval,
              "-".join(str(want_start + i * want_interval) for i in range(1, want_total + 1)),
              "-".join(next_seen)))
    record(max(int(s.get("Grok") or 0) for s in series) >= 1, "精英：Grok 场上出现过")

    mid_sample = next((s for s in series if s.get("bMidBossSpawned")), None)
    ok_mid_time = mid_sample is not None and abs((_num(mid_sample, "Elapsed") or -99.0) - want_mid) <= 2.0
    record(ok_mid_time,
           "中途头目：bMidBossSpawned 翻真于 Elapsed=%s，配置 MidBossSpawnTime=%s"
           % (_num(mid_sample or {}, "Elapsed"), want_mid))
    record(max(int(s.get("GLM") or 0) for s in series) >= 1, "中途头目：GLM 场上出现过")
    glm_alive = [i for i, s in enumerate(series) if int(s.get("GLM") or 0) >= 1]
    after_mid = [s for s in series[glm_alive[-1] + 1:] if not s.get("bGptSpawned")] if glm_alive else []
    ok_continue = bool(after_mid) and not any((s.get("gm") or {}).get("bRunEnded") for s in after_mid)
    grown = bool(after_mid) and max(int(s.get("TotalSpawned") or 0) for s in after_mid) > int(
        series[glm_alive[-1]].get("TotalSpawned") or 0) if glm_alive else False
    record(ok_continue and grown,
           "中途头目：GLM 消失后对局未结束，普通刷怪继续（样本 %d 条，TotalSpawned 继续增长 %s）"
           % (len(after_mid), "是" if grown else "否"))

    gpt_first = next((i for i, s in enumerate(series) if s.get("bGptSpawned")), None)
    gpt_sample = series[gpt_first] if gpt_first is not None else None
    ok_gpt_time = gpt_sample is not None and abs((_num(gpt_sample, "Elapsed") or -99.0) - want_final) <= 2.0
    record(ok_gpt_time,
           "最终头目：bGptSpawned 翻真于 Elapsed=%s，配置 FinalBossSpawnTime=%s"
           % (_num(gpt_sample or {}, "Elapsed"), want_final))
    record(max(int(s.get("GPT") or 0) for s in series) >= 1, "最终头目：GPT 场上出现过")
    ok_not_end = gpt_sample is not None and not (gpt_sample.get("gm") or {}).get("bRunEnded")
    record(ok_not_end,
           "最终头目：到点那一刻对局未结束（bRunEnded=%s）"
           % ((gpt_sample or {}).get("gm") or {}).get("bRunEnded"))

    after_gpt = series[gpt_first:] if gpt_first is not None else []
    totals = [int(s.get("TotalSpawned") or 0) for s in after_gpt]
    ok_stop = len(totals) >= 3 and (max(totals) - totals[0]) <= 1
    record(ok_stop,
           "最终头目：GPT 出现后普通刷怪停止（TotalSpawned %s→%s，样本 %d 条）"
           % (totals[0] if totals else "-", max(totals) if totals else "-", len(totals)))

    ended = bool(gm_last.get("bRunEnded"))
    won = bool(gm_last.get("bWon"))
    record(ended and won,
           "通关：击杀 GPT 后 bRunEnded=%s bWon=%s bRunActive=%s Kills=%s"
           % (ended, won, gm_last.get("bRunActive"), gm_last.get("Kills")))
    if live_err:
        record(False, "通关：读不到 PIE 结算界面文本：" + live_err)
    else:
        record(any("通关成功" in t for t in live),
               "通关：PIE 结算界面标题含「通关成功」（活文本 %d 条）" % len(live))
    ok_copy, msg = assert_result_copy(collect_widget_texts(mcp, gm_last) + live, gm_last)
    record(ok_copy and ended, msg)
    notes.append("头目时间轴：样本 %d 条，精英 %d 只，GLM 于 Elapsed=%s，GPT 于 Elapsed=%s，结束于 %s"
                 % (len(series), elite_max, _num(mid_sample or {}, "Elapsed"),
                    _num(gpt_sample or {}, "Elapsed"), gm_last.get("bWon")))


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新 verify_pie：空闲时开停 PIE + 强制会话日志")
    ap.add_argument("--seconds", type=float, default=12.0, help="PIE 采样秒数（短烟测）")
    ap.add_argument("--short", action="store_true", help="开局前写入短局临时数值，结束必须恢复")
    ap.add_argument("--level", default=ARENA_LEVEL, help="要打开的关卡路径")
    args = ap.parse_args()

    lock = GateLock()
    ok_lock, lock_text = lock.inherit_or_acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        print("FAIL 另一个门禁正在运行，本次不启动 PIE，也不写证据报告", flush=True)
        return 2

    print("verify_pie start", now())
    print("root", ROOT)
    print("session_log candidates", len(candidates()))
    print("session_log forced_path", forced_log_path())

    ok_mcp, mcp_text = probe_mcp()
    print("PROBE", "OK" if ok_mcp else "CLOSED", flush=True)
    if not ok_mcp:
        print("FAIL " + mcp_text, flush=True)
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report_<时间戳>.txt"), flush=True)
        return 2

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    results: list[tuple[bool, str]] = []
    notes: list[str] = []
    we_started_pie = False

    def record(ok: bool, text: str) -> None:
        results.append((ok, text))
        print(("[PASS] " if ok else "[FAIL] ") + text, flush=True)

    mcp = Mcp(client_name="verify-pie-new")
    try:
        mcp.initialize()
    except McpError as exc:
        record(False, "连接：" + str(exc))
        print("未写报告，也未截断：%s" % (EVIDENCE_DIR / "verify_pie_report_<时间戳>.txt"), flush=True)
        return 2

    if is_pie_running(mcp):
        record(False, "用户可能在试玩，未抢 PIE（IsPIERunning=True）。本脚本不会 StopPIE 别人的局。")
        _write_report(results, notes, mirror=False)
        return 3

    # Baseline every candidate log before we touch anything
    window_start = time.time()
    baselines = mark_session()
    print("session_log forced_path", forced_log_path())
    notes.append("开跑前强制日志：%d 份" % len(baselines))
    for b in baselines:
        notes.append("  基线 " + b.line())
    if not baselines or not any(b.existed for b in baselines):
        record(False, "日志：强制会话日志开跑前不存在（%s）" % forced_log_path())

    restore_done = False
    restore_ok = True
    lease = PropsLease(mcp, {CFG_CDO: VERIFY_SHORT_CFG}, GATE_SAVE_ASSETS) if args.short else None
    expect = dict(FORMAL_CFG)
    if args.short:
        expect.update(VERIFY_SHORT_CFG)

    def do_restore() -> bool:
        nonlocal restore_done, restore_ok
        if restore_done:
            return restore_ok
        restore_done = True
        if lease is not None:
            restore_ok = lease.exit()
            for line in lease.problems:
                results.append((False, "还原守卫：" + line))
                _guard_error("还原守卫：" + line)
        return restore_ok

    try:
        # Optional short overrides (lease: snapshot -> override -> restore exact)
        if lease is not None:
            try:
                lease.enter()
                record(True, "短局临时数值已写入 GameConfig CDO（快照已存）")
            except RuntimeError as exc:
                record(False, "短局临时数值写入失败：" + str(exc))
                do_restore()
                _write_report(results, notes)
                return 1

        # Open level if needed
        try:
            before = current_level(mcp)
            if args.level.split("/")[-1] not in before:
                now_level = load_level(mcp, args.level)
            else:
                now_level = before
            record(args.level.split("/")[-1] in now_level, "关卡：%s（前 %s，现 %s）" % (args.level, before or "?", now_level or "?"))
        except McpError as exc:
            record(False, "关卡打开失败：" + str(exc))
            do_restore()
            _write_report(results, notes)
            return 1

        # Start PIE (we own this session)
        try:
            start_pie(mcp)
            time.sleep(0.8)
            started = is_pie_running(mcp)
            we_started_pie = started
            record(started, "启动：PIE %s" % ("已启动" if started else "未启动"))
        except McpError as exc:
            record(False, "StartPIE 失败：" + str(exc))
            do_restore()
            _write_report(results, notes)
            return 1

        # Sample world briefly
        enemy_classes = resolve_enemy_classes(mcp, WAVE_CDO)
        record(
            enemy_classes == ENEMY_CLASSES,
            "敌人类：刷怪器实际 %s；formal_defaults %s"
            % ([c or "(读不到)" for c in enemy_classes], ENEMY_CLASSES),
        )
        enemy_short = ",".join(c.rsplit(".", 1)[-1] for c in enemy_classes if c) or "(未知)"
        def sample_window(seconds: float) -> dict:
            t0 = time.time()
            out = {
                "pawn": 0,
                "proj": 0,
                "opening": None,
                "peak": 0,
                "over": None,
                "spawn": 0,
                "peak_by_class": {cls: 0 for cls in enemy_classes if cls},
                "stat": {},
            }
            while time.time() - t0 < seconds and is_pie_running(mcp):
                pawns = find_actors(mcp, actor_type=PAWN_CLASS)
                enemies = []
                for cls in enemy_classes:
                    if not cls:
                        continue
                    found = find_actors(mcp, actor_type=cls)
                    out["peak_by_class"][cls] = max(out["peak_by_class"][cls], len(found))
                    enemies.extend(found)
                    if found and cls not in out["stat"]:
                        out["stat"][cls] = get_props(mcp, found[0], ENEMY_STAT_PROPS)
                projs = find_actors(mcp, actor_type=PROJECTILE_CLASS)
                out["pawn"] = max(out["pawn"], len(pawns))
                out["proj"] = max(out["proj"], len(projs))
                alive = len(enemies)
                if out["opening"] is None and alive > 0:
                    out["opening"] = alive
                out["peak"] = max(out["peak"], alive)
                spawners = find_actors(mcp, actor_type=WAVE_CLASS)
                total = 0
                if spawners:
                    total = get_props(mcp, spawners[0], ["TotalSpawned"]).get("TotalSpawned") or 0
                try:
                    out["spawn"] = max(out["spawn"], int(total))
                except (TypeError, ValueError):
                    pass
                if total and alive > total:
                    out["over"] = alive
                time.sleep(0.5)
            return out

        first = sample_window(args.seconds)
        record(first["pawn"] >= 1, "玩家：采样期间 Pawn 峰值 %d" % first["pawn"])
        if first["opening"] is None:
            record(False, "敌人：采样期间 %s 始终为 0" % enemy_short)
        else:
            record(
                first["spawn"] >= 1,
                "敌人：刷怪器连续刷怪 TotalSpawned 峰值 %d；首帧场上 %d"
                % (first["spawn"], first["opening"]),
            )

        stats = dict(first["stat"])
        peaks = dict(first["peak_by_class"])
        missing = [(kind, cls) for kind, cls in zip(ENEMY_KINDS, enemy_classes) if cls and cls not in stats]
        for kind, cls in missing:
            wkey = "EnemyWeight%s" % kind
            override = {k: 0.0 for k in ("EnemyWeightNormal", "EnemyWeightFast", "EnemyWeightHeavy") if k != wkey}
            override[wkey] = 1.0
            lz = PropsLease(mcp, {CFG_CDO: override}, GATE_SAVE_ASSETS)
            got: dict = {}
            try:
                stop_pie(mcp)
                time.sleep(0.5)
                lz.enter()
                start_pie(mcp)
                time.sleep(0.8)
                got = sample_window(args.seconds)
            except McpError as exc:
                results.append((False, "补采失败：%s（%s）" % (wkey, exc)))
                _guard_error("补采失败：%s（%s）" % (wkey, exc))
            finally:
                stop_pie(mcp)
                lz.exit()
                for line in lz.problems:
                    results.append((False, "还原守卫(权重)：" + line))
                    _guard_error("还原守卫(权重)：" + line)
            stats.update(got.get("stat") or {})
            for c, v in (got.get("peak_by_class") or {}).items():
                peaks[c] = max(peaks.get(c, 0), v)
            notes.append(
                "补采：仅开 %s 后 TotalSpawned=%d，%s 峰值 %d"
                % (wkey, got.get("spawn", 0), cls.rsplit(".", 1)[-1], (got.get("peak_by_class") or {}).get(cls, 0))
            )

        for cls, pk in peaks.items():
            record(pk >= 1, "敌人：%s 采样峰值 %d" % (cls.rsplit(".", 1)[-1], pk))
        for kind, cls in zip(ENEMY_KINDS, enemy_classes):
            if not cls:
                continue
            got = stats.get(cls) or {}
            for prop, key in ENEMY_STAT_KEYS[kind]:
                want = float(expect[key])
                have = got.get(prop)
                ok_num = isinstance(have, (int, float)) and abs(float(have) - want) < 1e-3
                record(
                    ok_num,
                    "属性：%s %s=%s；配置 %s=%s"
                    % (cls.rsplit(".", 1)[-1], prop, have, key, want),
                )
        record(
            first["over"] is None,
            "敌人：采样期间存量未超过 TotalSpawned（峰值 %d%s）"
            % (first["peak"], "" if first["over"] is None else "，越界 %d" % first["over"]),
        )
        notes.append("飞弹峰值 %d（开局可能尚未开火，仅记录）" % first["proj"])

        spawn_tier_segment(mcp, record, notes, enemy_classes, do_restore)
        spawn_clear_segment(mcp, record, notes, enemy_classes, do_restore)
        spawn_cap_segment(mcp, record, notes, enemy_classes, do_restore)
        boss_timeline_segment(mcp, record, notes, enemy_classes, do_restore)

        orbit_blade_segment(mcp, record, notes, do_restore, START_WEAPON_BLADE)
        orbit_blade_segment(mcp, record, notes, do_restore, START_WEAPON_MISSILE)

        # Stop only if we started
        if we_started_pie:
            stopped = stop_pie(mcp)
            time.sleep(1.0)
            still = is_pie_running(mcp)
            record(not still, "收尾：StopPIE 后 IsPIERunning=%s（stop_pie 返回 %s）" % (still, stopped))
        else:
            record(False, "收尾：未由本脚本启动 PIE，故未 StopPIE")

        # Restore the lease always after short; policy read in both modes
        if args.short:
            do_restore()
        cfg, wave = read_formal(mcp)
        ok_c, bad_c = check_map(cfg, FORMAL_CFG, "GameConfig")
        for line in ok_c:
            record(True, "正式默认仍在：" + line)
        for line in bad_c:
            record(False, "正式默认被改坏：" + line)
        _ok_w, bad_w = check_map(
            wave,
            dict(FORMAL_WAVE),
            "WaveSpawner",
        )
        for line in bad_w:
            record(False, "正式默认被改坏：" + line)
    finally:
        do_restore()

    # Session log scan: exactly one candidate must have grown inside this run
    choice = choose_session(baselines, window_start, time.time())
    for line in choice.detail:
        print("session_log", line)
        notes.append("  " + line)
    print(choice.line(), flush=True)
    notes.append("日志选择：" + choice.line())
    log_infra = not choice.grew
    if not choice.grew:
        record(False, "日志：" + REASON_TEXT[choice.reason])
    else:
        scan = scan_since(choice.path, choice.baseline_size)
        notes.append("日志扫描：" + scan.summary())
        if scan.error_lines:
            notes.append("Error 首行：" + scan.error_lines[0][:240])
        if scan.accessed_lines:
            notes.append("Accessed None 首行：" + scan.accessed_lines[0][:240])
        if scan.bp_error_lines:
            notes.append("蓝图运行时 Error 首行：" + scan.bp_error_lines[0][:240])
        ok_log = (
            len(scan.error_lines) == 0
            and len(scan.accessed_lines) == 0
            and len(scan.bp_error_lines) == 0
            and len(scan.pie_error_lines) == 0
        )
        record(ok_log, "日志：" + scan.summary())

    all_ok = all(ok for ok, _ in results)
    report = _write_report(results, notes, mirror=all_ok)
    print("报告：", report)
    if not restore_ok:
        _guard_error("还原守卫：未回到快照原值，本次判 FAIL")
    if all_ok and restore_ok:
        return 0
    other_ok = all(ok for ok, text in results if not text.startswith("日志："))
    if log_infra and restore_ok and other_ok:
        return 2
    return 1


def _write_report(results: list[tuple[bool, str]], notes: list[str], mirror: bool = True) -> Path:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE_DIR / ("verify_pie_report_%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
    lines = ["verify_pie 报告  %s" % now(), ""]
    for ok, text in results:
        lines.append(("[PASS] " if ok else "[FAIL] ") + text)
    passed = sum(1 for ok, _ in results if ok)
    lines.append("")
    lines.append("合计 通过 %d / 失败 %d / 共 %d" % (passed, len(results) - passed, len(results)))
    if notes:
        lines.append("")
        lines.append("摘记：")
        lines.extend("  " + n for n in notes)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    if not mirror:
        return report
    # also mirror under Tools/out when possible
    out = ROOT / "Tools" / "out"
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / report.name).write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    except OSError:
        pass
    return report


if __name__ == "__main__":
    raise SystemExit(main())
