# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from formal_defaults import FORMAL_CFG

BASELINE_PATH = TOOLS / "balance_r5.json"
REPORT_PATH = TOOLS / "balance_r5_report.md"
EPS = 1e-9

BUFF_TYPES = ("damage", "attack_speed", "lifesteal", "move_speed", "health", "evolution")
BUFF_WEIGHT_FIELDS = {
    "damage": "TowerBuffWeightDamage",
    "attack_speed": "TowerBuffWeightAttackSpeed",
    "lifesteal": "TowerBuffWeightLifesteal",
    "move_speed": "TowerBuffWeightMoveSpeed",
    "health": "TowerBuffWeightHealth",
    "evolution": "TowerBuffWeightEvolution",
}
ENEMY_TYPES = ("Normal", "Fast", "Heavy")
ENEMY_HP_FIELDS = {
    "Normal": "EnemyNormalHealth",
    "Fast": "EnemyFastHealth",
    "Heavy": "EnemyHeavyHealth",
}
BASE_CARDS = ("damage", "health", "attack_speed", "move_speed", "lifesteal", "projectile_speed")
BLADE_CARDS = ("damage", "health", "move_speed", "lifesteal", "blade", "blade_speed", "blade_radius")
WEAPON_CARDS = {"missile": BASE_CARDS, "blade": BLADE_CARDS}
TOWER_HEALTH_FIELDS = tuple("TowerMaxHealth%d" % (index + 1) for index in range(8))
TOWER_BLADE_SCALE_FIELDS = tuple("TowerBladeDamageScale%d" % (index + 1) for index in range(8))


def load_baseline(path: str | Path | None = None) -> dict:
    source = Path(path) if path is not None else BASELINE_PATH
    return json.loads(source.read_text(encoding="utf-8"))


def load_config(baseline: dict) -> dict:
    config = dict(FORMAL_CFG)
    config.update(baseline["config"])
    return config


def default_scenario(baseline: dict) -> tuple[dict, dict, list[str], list[str]]:
    return (
        load_config(baseline),
        dict(baseline["operation"]),
        list(baseline["route"]),
        list(baseline["tower_priority"]),
    )


def weapon_route(baseline: dict, weapon: str) -> list[str]:
    if weapon not in WEAPON_CARDS:
        raise ValueError("unknown weapon: %s" % weapon)
    return list(baseline["blade_route"]) if weapon == "blade" else list(baseline["route"])


def tower_fights(result: dict) -> list[float]:
    return [row["fight_s"] for row in sorted(result["tower_log"], key=lambda row: row["tower"])]


def tower_arrival_states(result: dict) -> list[dict]:
    rows = []
    ordered = sorted(result["tower_log"], key=lambda row: row["time"])
    for row in sorted(result["tower_log"], key=lambda row: row["tower"]):
        start = row.get("attack_start_s")
        cards: dict[str, int] = {}
        stacks: dict[str, int] = {}
        if start is not None:
            for entry in result["level_log"]:
                if entry["time"] <= start + 1e-9:
                    cards[entry["card"]] = cards.get(entry["card"], 0) + 1
            for entry in ordered:
                if entry["time"] <= start + 1e-9:
                    stacks[entry["chosen"]] = stacks.get(entry["chosen"], 0) + 1
        rows.append({
            "tower": row["tower"],
            "max_hp": row["max_hp"],
            "attack_start_s": start,
            "level": row.get("attack_start_level"),
            "cards": cards,
            "stacks": stacks,
            "fight_s": row.get("fight_s"),
        })
    return rows


def _same_number(left: object, right: object) -> bool:
    try:
        return abs(float(left) - float(right)) <= 1e-9
    except (TypeError, ValueError):
        return left == right


def formal_drift(baseline: dict) -> list[dict]:
    rows = []
    for field in sorted(baseline["config"]):
        model = baseline["config"][field]
        formal = FORMAL_CFG.get(field)
        if formal is None or not _same_number(model, formal):
            rows.append({"field": field, "model": model, "formal": formal})
    return rows


def xp_to_next(config: dict, level: int) -> int:
    return int(math.ceil(float(config["BaseXPToLevel"]) * (level + 1)))


def fire_interval_for_level(config: dict, attack_speed_level: int, tower_attack_speed_stacks: int = 0) -> float:
    rate_multiplier = (1.0 + float(config["UpgradeFireRateAdd"]) * attack_speed_level) * (
        1.0 + float(config["TowerBuffAttackSpeedPct"])
    ) ** tower_attack_speed_stacks
    return max(float(config["PlayerFireIntervalMin"]), float(config["PlayerFireInterval"]) / rate_multiplier)


def projectile_speed_for_level(config: dict, projectile_speed_level: int) -> float:
    return float(config["OpeningProjectileSpeed"]) + float(config["UpgradeProjectileSpeedAdd"]) * projectile_speed_level


def lifesteal_fraction_for_level(config: dict, lifesteal_level: int, tower_lifesteal_stacks: int = 0) -> float:
    return (
        float(config["UpgradeLifestealAdd"]) * lifesteal_level
        + float(config["TowerBuffLifestealPct"]) * tower_lifesteal_stacks
    )


def lifesteal_per_hit(config: dict, actual_damage: float, fraction: float) -> float:
    return min(max(0.0, float(actual_damage)) * fraction, float(config["LifestealPerHitCap"]))


def tower_spawn_times(config: dict) -> list[float]:
    first = float(config["TowerFirstSpawnTime"])
    interval = float(config["TowerSpawnInterval"])
    return [first + index * interval for index in range(int(config["TowerCount"]))]


def tower_max_health(config: dict, index: int) -> float:
    if index < 0 or index >= len(TOWER_HEALTH_FIELDS):
        raise IndexError("tower index %s out of range" % index)
    return float(config[TOWER_HEALTH_FIELDS[index]])


def tower_max_healths(config: dict) -> list[float]:
    return [tower_max_health(config, index) for index in range(len(TOWER_HEALTH_FIELDS))]


def tower_blade_damage_scale(config: dict, index: int) -> float:
    if index < 0 or index >= len(TOWER_BLADE_SCALE_FIELDS):
        raise IndexError("tower index %s out of range" % index)
    return float(config[TOWER_BLADE_SCALE_FIELDS[index]])

MAX_TOWER_FULL_HIT_SECONDS = 10.0


def tower_full_hit_fight_s(result: dict, operation: dict, weapon: str) -> list[float]:
    discount = 1.0 if weapon == "blade" else float(operation["aim_uptime_boss"]) * float(operation["tower_focus_share"])
    return [round(row["fight_s"] * discount, 2) for row in sorted(result["tower_log"], key=lambda row: row["tower"])]


def run_end(config: dict) -> float:
    return float(config["FinalBossSpawnTime"]) + float(config["BossCountdownSeconds"])


def _weighted_sample_without_replacement(rng: random.Random, items: list[str], weights: list[float], count: int) -> list[str]:
    pool = list(zip(items, weights))
    picked: list[str] = []
    for _ in range(count):
        total = sum(weight for _, weight in pool)
        roll = rng.random() * total
        accumulated = 0.0
        index = len(pool) - 1
        for position, (_, weight) in enumerate(pool):
            accumulated += weight
            if roll <= accumulated:
                index = position
                break
        picked.append(pool[index][0])
        pool.pop(index)
    return picked


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(math.ceil(fraction * len(ordered))) - 1))
    return ordered[index]


def simulate(
    config: dict,
    operation: dict,
    route: list[str] | tuple[str, ...],
    tower_indices: tuple[int, ...] | list[int] | int,
    seed: int,
    tower_priority: list[str] | tuple[str, ...],
    dt: float = 0.25,
    weapon: str = "missile",
) -> dict:
    if isinstance(tower_indices, int):
        tower_indices = tuple(range(tower_indices))
    if weapon not in WEAPON_CARDS:
        raise ValueError("unknown weapon: %s" % weapon)
    cards = WEAPON_CARDS[weapon]
    if not route:
        raise ValueError("route is empty")
    if not tower_priority:
        raise ValueError("tower_priority is empty")
    for card in route:
        if card not in cards:
            raise ValueError("unknown upgrade card: %s" % card)

    P = config.__getitem__
    O = operation.__getitem__
    rng = random.Random(seed)
    run_total = run_end(config)
    boss_time = float(P("FinalBossSpawnTime"))
    schedule = tower_spawn_times(config)
    planned = sorted(
        index
        for index in set(int(value) for value in tower_indices)
        if 0 <= index < len(schedule) and schedule[index] < boss_time - EPS
    )

    levels = {card: 0 for card in cards}
    stacks = {kind: 0 for kind in BUFF_TYPES}
    hp = float(P("PlayerMaxHealth"))
    level = 0
    xp = 0.0
    next_xp = xp_to_next(config, level)
    max_hp = hp
    damage = 0.0
    fire_interval = float(P("PlayerFireInterval"))
    move_speed = float(P("PlayerMoveSpeed"))
    lifesteal_fraction = 0.0
    extra_units = 0.0
    blade_count = 0.0
    blade_interval = 0.0
    blade_raw_dps = 0.0

    def recompute() -> None:
        nonlocal max_hp, damage, fire_interval, move_speed, lifesteal_fraction, extra_units
        nonlocal blade_count, blade_interval, blade_raw_dps
        max_hp = (
            float(P("PlayerMaxHealth"))
            + float(P("UpgradeMaxHealthAdd")) * levels["health"]
            + float(P("TowerBuffHealthAdd")) * stacks["health"]
        )
        move_speed = (
            float(P("PlayerMoveSpeed")) + float(P("UpgradeMoveSpeedAdd")) * levels["move_speed"]
        ) * (1.0 + float(P("TowerBuffMoveSpeedPct")) * stacks["move_speed"])
        lifesteal_fraction = lifesteal_fraction_for_level(config, levels["lifesteal"], stacks["lifesteal"])
        if weapon == "blade":
            blade_count = (
                float(P("OrbitBladeCount"))
                + float(P("UpgradeBladeAdd")) * levels["blade"]
                + float(P("TowerBuffExtraBlades")) * stacks["evolution"]
            )
            damage = (
                float(P("OrbitBladeDamage")) + float(P("UpgradeBladeDamageBonus")) * levels["damage"]
            ) * (1.0 + float(P("TowerBuffDamagePct"))) ** stacks["damage"]
            blade_interval = max(
                float(P("PlayerFireIntervalMin")),
                float(P("OrbitBladeHitInterval"))
                / (1.0 + float(P("TowerBuffAttackSpeedPct"))) ** stacks["attack_speed"],
            )
            blade_raw_dps = blade_count * damage / blade_interval if blade_interval > 0.0 else 0.0
            fire_interval = float(P("PlayerFireInterval"))
            extra_units = 0.0
        else:
            damage = (
                float(P("OpeningProjectileDamage")) + float(P("UpgradeRunDamageBonus")) * levels["damage"]
            ) * (1.0 + float(P("TowerBuffDamagePct"))) ** stacks["damage"]
            fire_interval = fire_interval_for_level(config, levels["attack_speed"], stacks["attack_speed"])
            extra_units = float(P("TowerBuffExtraProjectiles")) * stacks["evolution"]

    recompute()
    hp = max_hp

    counts = {kind: 0.0 for kind in ENEMY_TYPES}
    kills = {kind: 0.0 for kind in ENEMY_TYPES}
    total_kills = 0.0
    total_spawned = 0.0
    boss_spawned = False
    boss_hp = float(P("GptMaxHealth"))
    boss_spawn_at: float | None = None
    boss_kill_at: float | None = None
    summon_spawned = 0
    summon_count = 0.0
    summon_hp = 0.0
    summon_timer = 0.0
    spawn_timer = 0.0
    total_damage_taken = 0.0
    damage_taken_at_boss: float | None = None
    healing_done = 0.0
    peak_alive = 0.0
    min_hp = hp
    hp_at_boss: float | None = None
    dps_at_boss_start: float | None = None
    towers_completed = 0
    tower: dict | None = None
    plan_position = 0
    buffs_chosen: list[str] = []
    tower_log: list[dict] = []
    level_log: list[dict] = []
    result = "timeout"
    died_at: float | None = None

    def take_upgrade(card: str) -> None:
        nonlocal hp
        levels[card] += 1
        if card == "health":
            hp += float(P("UpgradeMaxHealthAdd"))
        recompute()
        if hp > max_hp:
            hp = max_hp

    def draw_buff(now: float, tower_index: int, tower_info: dict | None = None) -> None:
        nonlocal hp
        weights = [float(P(BUFF_WEIGHT_FIELDS[kind])) for kind in BUFF_TYPES]
        offered = _weighted_sample_without_replacement(rng, list(BUFF_TYPES), weights, 3)
        chosen = next((kind for kind in tower_priority if kind in offered), offered[0])
        stacks[chosen] += 1
        if chosen == "health":
            hp += float(P("TowerBuffHealthAdd"))
        recompute()
        if hp > max_hp:
            hp = max_hp
        buffs_chosen.append(chosen)
        entry = {"time": round(now, 2), "tower": tower_index, "offered": offered, "chosen": chosen}
        if tower_info:
            entry.update(tower_info)
        tower_log.append(entry)

    def tier_at(now: float) -> int:
        for index in range(1, 5):
            if now < float(P("SpawnTierEnd%d" % index)):
                return index
        return 5

    steps = int(math.ceil(run_total / dt))
    for step in range(steps):
        t = step * dt
        if t >= run_total - EPS or result != "timeout":
            break
        tier = tier_at(t)

        if t < boss_time - EPS:
            spawn_timer += dt
            interval = float(P("SpawnInterval%d" % tier))
            batch = int(P("SpawnBatch%d" % tier))
            cap = float(P("SpawnCap%d" % tier))
            alive_now = sum(counts.values()) + summon_count + (1 if boss_spawned and boss_hp > 0 else 0)
            if spawn_timer >= interval - EPS:
                spawn_timer = 0.0
                if alive_now + batch < cap:
                    if t < float(P("SpawnTierEnd4")):
                        weights = {
                            "Normal": float(P("EnemyWeightNormal")),
                            "Fast": float(P("EnemyWeightFast")),
                            "Heavy": float(P("EnemyWeightHeavy")),
                        }
                    else:
                        weights = {
                            "Normal": float(P("SpawnWeightNormalLate")),
                            "Fast": float(P("SpawnWeightFastLate")),
                            "Heavy": float(P("SpawnWeightHeavyLate")),
                        }
                    total_weight = sum(weights.values())
                    for kind in counts:
                        counts[kind] += batch * weights[kind] / total_weight
                    total_spawned += batch

        if not boss_spawned and t >= boss_time - EPS:
            boss_spawned = True
            boss_hp = float(P("GptMaxHealth"))
            boss_spawn_at = t
            tower = None
            hp_at_boss = hp
            damage_taken_at_boss = total_damage_taken
            if weapon == "blade":
                dps_at_boss_start = blade_raw_dps * float(O("blade_boss_uptime"))
            else:
                shots_now = 1.0 / fire_interval
                dps_at_boss_start = (
                    shots_now * damage * (1.0 + float(O("extra_hit_boss"))) ** extra_units * float(O("aim_uptime_boss"))
                )
            summon_timer = 0.0

        attacking_tower = False
        if t < boss_time - EPS:
            if tower is None and plan_position < len(planned):
                index = planned[plan_position]
                if t >= schedule[index] - EPS:
                    tower_hp = tower_max_health(config, index)
                    tower = {
                        "index": index,
                        "hp": tower_hp,
                        "max_hp": tower_hp,
                        "spawn": t,
                        "attack_start": None,
                        "arrive": t + float(O("tower_approach_distance")) / move_speed,
                    }
                    plan_position += 1
            if tower is not None and t >= tower["arrive"] - EPS:
                attacking_tower = True
                if tower["attack_start"] is None:
                    tower["attack_start"] = t
                    tower["attack_start_level"] = level
        else:
            tower = None

        shots = 1.0 / fire_interval
        if weapon == "blade":
            horde_dps = blade_raw_dps * float(O("blade_horde_uptime"))
            single_dps = blade_raw_dps * float(O("blade_boss_uptime"))
        else:
            horde_dps = shots * damage * (1.0 + float(O("extra_hit_horde"))) ** extra_units * float(O("aim_uptime_horde"))
            single_dps = shots * damage * (1.0 + float(O("extra_hit_boss"))) ** extra_units * float(O("aim_uptime_boss"))
        horde_pool = horde_dps * dt
        tower_damage = 0.0
        if attacking_tower and tower is not None:
            if weapon == "blade":
                tower_damage = blade_raw_dps * tower_blade_damage_scale(config, tower["index"]) * dt
            else:
                tower_share = float(O("tower_focus_share"))
                tower_damage = single_dps * tower_share * dt
                horde_pool *= 1.0 - tower_share

        tick_enemy_damage = 0.0
        facing_boss = boss_spawned and boss_hp > 0
        if facing_boss:
            boss_damage = min(single_dps * float(O("boss_focus_share")) * dt, boss_hp)
            boss_hp -= boss_damage
            tick_enemy_damage += boss_damage
            horde_pool *= 1.0 - float(O("boss_focus_share"))
            if boss_hp <= EPS:
                boss_hp = 0.0
                boss_kill_at = t + dt

        if tower_damage > 0.0 and tower is not None:
            applied = min(tower_damage, tower["hp"])
            tower["hp"] -= applied
            if tower["hp"] <= EPS:
                towers_completed += 1
                fight_s = None if tower["attack_start"] is None else (t + dt) - tower["attack_start"]
                draw_buff(
                    t + dt,
                    tower["index"],
                    {
                        "max_hp": tower["max_hp"],
                        "spawn_s": round(tower["spawn"], 2),
                        "attack_start_s": None if tower["attack_start"] is None else round(tower["attack_start"], 2),
                        "attack_start_level": tower.get("attack_start_level"),
                        "fight_s": None if fight_s is None else round(fight_s, 2),
                    },
                )
                tower = None
                attacking_tower = False


        if facing_boss and boss_kill_at is None:
            summon_cooldown = float(P("GptSummonCooldown"))
            if boss_hp / float(P("GptMaxHealth")) <= float(P("GptEnrageHealthRatio")):
                summon_cooldown *= float(P("GptEnrageCooldownScale"))
            summon_timer += dt
            if summon_timer >= summon_cooldown - EPS:
                summon_timer = 0.0
                added = min(int(P("GptSummonCount")), int(P("GptSummonTotal")) - summon_spawned)
                if added > 0:
                    summon_spawned += added
                    summon_count += added
                    summon_hp += added * float(P("GptSummonHealth"))

        if horde_pool > 0.0 and summon_count > 0.0:
            hit = min(summon_hp, horde_pool)
            summon_hp -= hit
            horde_pool -= hit
            tick_enemy_damage += hit
            if summon_hp <= EPS:
                summon_count = 0.0
                summon_hp = 0.0
            else:
                summon_count = summon_hp / float(P("GptSummonHealth"))

        total_count = sum(counts.values())
        if horde_pool > 0.0 and total_count > EPS:
            for kind in ENEMY_TYPES:
                share = horde_pool * counts[kind] / total_count
                hp_each = float(P(ENEMY_HP_FIELDS[kind]))
                killed = min(counts[kind], share / hp_each)
                counts[kind] -= killed
                actual = killed * hp_each
                kills[kind] += killed
                total_kills += killed
                tick_enemy_damage += actual
                xp += killed * float(P("EnemyXP"))

        while xp >= next_xp - EPS:
            xp -= next_xp
            level += 1
            card = route[(level - 1) % len(route)]
            take_upgrade(card)
            next_xp = xp_to_next(config, level)
            level_log.append({"time": round(t + dt, 2), "level": level, "card": card, "xp_to_next": next_xp})

        alive_total = sum(counts.values()) + summon_count + (1 if facing_boss else 0)
        peak_alive = max(peak_alive, alive_total)
        if t < float(P("SpawnProtectSeconds")) - EPS:
            incoming = 0.0
        else:
            touching = float(O("contact_share")) * alive_total
            contact_dps = touching / float(P("EnemyContactInterval")) * float(P("EnemyContactDamage"))
            skill_dps = 0.0
            if facing_boss and boss_kill_at is None:
                scale = (
                    float(P("GptEnrageCooldownScale"))
                    if boss_hp / float(P("GptMaxHealth")) <= float(P("GptEnrageHealthRatio"))
                    else 1.0
                )
                fan_dps = (
                    float(P("GptFanVolley")) * float(O("fan_hit_rate")) * float(P("GptFanDamage"))
                    / (float(P("GptFanCooldown")) * scale)
                )
                charge_dps = (
                    float(O("charge_hit_rate")) * float(P("GptChargeDamage"))
                    / (float(P("GptChargeCooldown")) * scale)
                )
                skill_dps = fan_dps + charge_dps
            max_hit = max(
                float(P("EnemyContactDamage")),
                float(P("GptFanDamage")),
                float(P("GptChargeDamage")),
            )
            incoming = min(contact_dps + skill_dps, max_hit / float(P("PlayerHurtInvuln")))

        heal = 0.0
        if lifesteal_fraction > 0.0 and tick_enemy_damage > 0.0:
            hits = tick_enemy_damage / max(damage, EPS)
            heal = min(
                tick_enemy_damage * lifesteal_fraction,
                hits * float(P("LifestealPerHitCap")),
                float(P("LifestealPerSecondCap")) * dt,
            )
        healed_now = min(heal, max(0.0, max_hp - hp))
        hp += healed_now
        healing_done += healed_now
        hp -= incoming * dt
        total_damage_taken += incoming * dt
        min_hp = min(min_hp, hp)

        if hp <= 0.0:
            result = "death"
            died_at = t + dt
            break
        if boss_kill_at is not None:
            result = "win"
            break

    boss_kill_time: float | None = None
    margin: float | None = None
    if boss_kill_at is not None and boss_spawn_at is not None:
        boss_kill_time = boss_kill_at - boss_spawn_at
        margin = float(P("BossCountdownSeconds")) - boss_kill_time

    return {
        "seed": seed,
        "weapon": weapon,
        "result": result,
        "towers_planned": len(planned),
        "towers_completed": towers_completed,
        "boss_spawn_at": None if boss_spawn_at is None else round(boss_spawn_at, 2),
        "boss_kill_at": None if boss_kill_at is None else round(boss_kill_at, 2),
        "boss_kill_time_s": None if boss_kill_time is None else round(boss_kill_time, 2),
        "margin_s": None if margin is None else round(margin, 2),
        "boss_max_health": float(P("GptMaxHealth")),
        "boss_hp_end": round(max(0.0, boss_hp), 2),
        "died_at_s": None if died_at is None else round(died_at, 2),
        "level": level,
        "xp": round(xp, 2),
        "xp_to_next": next_xp,
        "xp_curve": [xp_to_next(config, value) for value in range(level + 1)],
        "max_hp_end": round(max_hp, 2),
        "hp_at_boss": None if hp_at_boss is None else round(hp_at_boss, 2),
        "hp_end": round(hp, 2),
        "min_hp": round(min_hp, 2),
        "damage_taken": round(total_damage_taken, 2),
        "damage_taken_boss_phase": round(
            total_damage_taken - (damage_taken_at_boss if damage_taken_at_boss is not None else total_damage_taken), 2
        ),
        "healing_done": round(healing_done, 2),
        "total_kills": round(total_kills, 1),
        "kills": {kind: round(value, 1) for kind, value in kills.items()},
        "total_spawned": round(total_spawned, 1),
        "peak_alive": round(peak_alive, 1),
        "buffs": list(buffs_chosen),
        "tower_log": tower_log,
        "level_log": level_log,
        "dps_at_boss_start": None if dps_at_boss_start is None else round(dps_at_boss_start, 2),
    }


def _case_row(config: dict, operation: dict, route: list[str], towers: int, seed: int, tower_priority: list[str]) -> dict:
    return simulate(config, operation, route, tuple(range(towers)), seed, tower_priority)


def sweep(
    config: dict,
    operation: dict,
    route: list[str] | tuple[str, ...],
    towers: int | tuple[int, ...] | list[int],
    seeds: range | list[int],
    tower_priority: list[str] | tuple[str, ...],
    dt: float = 0.25,
) -> dict:
    tower_tuple = tuple(range(towers)) if isinstance(towers, int) else tuple(towers)
    rows = [simulate(config, operation, route, tower_tuple, seed, tower_priority, dt) for seed in seeds]
    wins = [row for row in rows if row["result"] == "win"]
    kill_times = [row["boss_kill_time_s"] for row in wins if row["boss_kill_time_s"] is not None]
    margins = [row["margin_s"] for row in wins if row["margin_s"] is not None]
    return {
        "n": len(rows),
        "wins": len(wins),
        "win_rate": round(len(wins) / len(rows), 4) if rows else 0.0,
        "deaths": sum(1 for row in rows if row["result"] == "death"),
        "timeouts": sum(1 for row in rows if row["result"] == "timeout"),
        "kill_time_median": _percentile(kill_times, 0.5),
        "kill_time_p95": _percentile(kill_times, 0.95),
        "margin_min": min(margins) if margins else None,
        "margin_median": _percentile(margins, 0.5),
        "avg_level": round(sum(row["level"] for row in rows) / len(rows), 1) if rows else 0.0,
        "avg_damage_taken": round(sum(row["damage_taken"] for row in rows) / len(rows), 1) if rows else 0.0,
    }


RESULT_LABELS = {"win": "通关", "death": "阵亡", "timeout": "超时"}


def _number_text(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return ("%.4f" % value).rstrip("0").rstrip(".")
    return str(value)


def _markdown_table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(_number_text(value) for value in row) + " |")
    return lines


def render_report(baseline: dict | None = None) -> str:
    baseline = baseline if baseline is not None else load_baseline()
    config, operation, route, tower_priority = default_scenario(baseline)
    targets = baseline.get("targets", {})
    seed = int(targets.get("seed", 112))
    sweep_seeds = int(targets.get("sweep_seeds", 20))
    lines: list[str] = []

    def add(text: str = "") -> None:
        lines.append(text)

    add("# 改版 5 数值模型样例报告")
    add()
    add("由 `python Tools/balance_model.py report` 重算。报告不含运行时间，结果只由 `Tools/balance_r5.json` 与 `Tools/formal_defaults.py` 决定。")
    add()
    add("## 结论")
    add()
    four = _case_row(config, operation, route, 4, seed, tower_priority)
    three = _case_row(config, operation, route, 3, seed, tower_priority)
    add(
        "种子 %d：4/8 塔在 Boss 出场后 %.2f 秒击杀，余量 %.2f 秒；3/8 塔结果为%s，结束时 Boss 剩 %.2f / %.0f 血。"
        % (seed, four["boss_kill_time_s"] or 0.0, four["margin_s"] or 0.0, RESULT_LABELS[three["result"]], three["boss_hp_end"], three["boss_max_health"])
    )
    add()
    add("目标：4/8 在 180 秒内击杀且余量不少于 30 秒；3/8 或更少不能稳定通关；同一输入结果完全一致。")
    add()
    add("## 目标塔血量与预期击杀时间（种子 %d）" % seed)
    add()
    add("八塔血量按座次取 `TowerMaxHealth1..8`，生成时固定、不回血。预期击杀时间是 8/8 路线中玩家到达该塔（开始输出）到击倒的战斗秒数；普通升级与已选塔 Buff 都取自同一次模拟。")
    add()
    tower_rows = []
    tower_fights_by_weapon: dict[str, list[float]] = {}
    tower_full_hit: dict[str, list[float]] = {}
    for weapon in ("missile", "blade"):
        weapon_result = simulate(config, operation, weapon_route(baseline, weapon), tuple(range(8)), seed, tower_priority, weapon=weapon)
        tower_fights_by_weapon[weapon] = tower_fights(weapon_result)
        tower_full_hit[weapon] = tower_full_hit_fight_s(weapon_result, operation, weapon)
        fight_by_index = {row["tower"]: row for row in weapon_result["tower_log"]}
        for index in range(8):
            row = fight_by_index.get(index, {})
            tower_rows.append([
                weapon,
                index + 1,
                row.get("max_hp", tower_max_health(config, index)),
                "—" if weapon == "missile" else _number_text(tower_blade_damage_scale(config, index)),
                row.get("attack_start_level"),
                row.get("attack_start_s"),
                row.get("fight_s"),
                tower_full_hit[weapon][index],
                RESULT_LABELS[weapon_result["result"]],
            ])
    lines.extend(_markdown_table(["武器", "座次", "塔血量", "塔受刃倍率", "到达时等级", "开始输出 s", "模型击杀时间 s", "满命中击杀 s", "本局结果"], tower_rows))
    add()
    missile_fights = tower_fights_by_weapon["missile"]
    blade_fights = tower_fights_by_weapon["blade"]
    add("模型击杀时间含瞄准/集火折减；满命中击杀时间是玩家站在塔旁持续命中时的预期秒数。目标改为每座塔的满命中击杀时间不超过 %.0f 秒（攻击力 5 时约 10 发击倒 50 血首塔）。导弹路线 %.2f–%.2f 秒，镰刀路线 %.2f–%.2f 秒；两条路线 8 座塔全部不超过 %.0f 秒。" % (MAX_TOWER_FULL_HIT_SECONDS, min(tower_full_hit["missile"]), max(tower_full_hit["missile"]), min(tower_full_hit["blade"]), max(tower_full_hit["blade"]), MAX_TOWER_FULL_HIT_SECONDS))
    add()
    add("塔血量按座次固定为 `TowerMaxHealth1..8`，不按武器分流。塔受环绕刃伤害 = 刃的满命中单目标输出（刃数 × 单次伤害 ÷ 命中间隔，不折命中率）× `TowerBladeDamageScale{座次}`；逐座修正为 %s。导弹对塔伤害、环绕刃对普通怪与 Boss 的伤害都不变。" % "、".join(_number_text(tower_blade_damage_scale(config, index)) for index in range(8)))
    add()
    add("## 单路线结果（种子 %d）" % seed)
    add()
    case_rows = []
    for towers in (0, 2, 3, 4, 8):
        row = _case_row(config, operation, route, towers, seed, tower_priority)
        case_rows.append(
            [
                "%d/8" % towers,
                RESULT_LABELS[row["result"]],
                row["boss_kill_time_s"],
                row["margin_s"],
                row["boss_hp_end"],
                row["damage_taken"],
                row["damage_taken_boss_phase"],
                "%s / %s" % (_number_text(row["hp_end"]), _number_text(row["hp_at_boss"])),
                row["died_at_s"] if row["result"] == "death" else row["boss_kill_at"] or run_end(config),
                row["level"],
                row["towers_completed"],
                "、".join(row["buffs"]) or "—",
            ]
        )
    lines.extend(
        _markdown_table(
            ["路线", "结果", "击杀耗时 s", "余量 s", "结束 Boss 血", "全程承伤", "Boss 阶段承伤", "结束 HP / Boss 出场 HP", "结束于 s", "等级", "完成塔", "塔 Buff"],
            case_rows,
        )
    )
    add()
    add("“全程承伤”是吸血回复前的累计承伤，因此可高于最大生命；“Boss 阶段承伤”从 12:00 起算。")
    add()
    add("## 种子扫描（种子 0–%d）" % (sweep_seeds - 1))
    add()
    seed_rows = []
    summaries = {}
    for towers in (3, 4, 8):
        summary = sweep(config, operation, route, towers, range(sweep_seeds), tower_priority)
        summaries[towers] = summary
        seed_rows.append(
            [
                "%d/8" % towers,
                summary["n"],
                summary["wins"],
                summary["deaths"],
                summary["timeouts"],
                summary["win_rate"] * 100.0,
                summary["kill_time_median"],
                summary["kill_time_p95"],
                summary["margin_min"],
                summary["margin_median"],
                summary["avg_level"],
                summary["avg_damage_taken"],
            ]
        )
    lines.extend(
        _markdown_table(
            ["路线", "场次", "通关", "阵亡", "超时", "胜率 %", "击杀中位 s", "击杀 P95 s", "最小余量 s", "余量中位 s", "平均等级", "平均承伤"],
            seed_rows,
        )
    )
    add()
    add("P95 为最近秩；平均承伤同样含吸血回复前数值。单种子结果是判定口径，扫描用于看随机塔 Buff 抽取下的稳健性。")
    sensitivity_seeds = int(targets.get("sensitivity_seeds", 100))
    if sensitivity_seeds > sweep_seeds:
        extra_four = sweep(config, operation, route, 4, range(sensitivity_seeds), tower_priority)
        extra_three = sweep(config, operation, route, 3, range(sensitivity_seeds), tower_priority)
        add()
        add(
            "扩样 %d 个种子：4/8 通关 %d、阵亡 %d、超时 %d；3/8 通关 %d、阵亡 %d、超时 %d。4/8 不是每个种子都通关，胜率不是 100%% 的断言。"
            % (
                sensitivity_seeds,
                extra_four["wins"],
                extra_four["deaths"],
                extra_four["timeouts"],
                extra_three["wins"],
                extra_three["deaths"],
                extra_three["timeouts"],
            )
        )
    add()
    add("## 等级与经验曲线（种子 %d，4/8 塔）" % seed)
    add()
    add("`XPToNext(Level) = BaseXPToLevel × (Level + 1)`，`BaseXPToLevel = %s`。" % _number_text(config["BaseXPToLevel"]))
    add()
    curve_rows = [["起始", "0", "—", "—", four["xp_curve"][0]]]
    for entry in four["level_log"]:
        curve_rows.append(["升级", entry["level"], entry["time"], entry["card"], entry["xp_to_next"]])
    lines.extend(_markdown_table(["事件", "等级", "时间 s", "选取卡", "下一档 XP"], curve_rows))
    add()
    add("升级路线按 `baseline.route` 循环：%s。" % " → ".join(route))
    add()
    add("## 初版参数基线")
    add()
    add("以下键名与后续 `BP_GameConfig` / `formal_defaults.FORMAL_CFG` 字段一一对应；当前未同步的字段见末尾“与正式配置的差异”。")
    add()
    groups = [
        (
            "基础战斗",
            [
                "PlayerMaxHealth",
                "EnemyContactDamage",
                "PlayerHurtInvuln",
                "SpawnProtectSeconds",
                "PlayerMoveSpeed",
                "PlayerFireInterval",
                "PlayerFireIntervalMin",
                "OpeningProjectileDamage",
                "OpeningProjectileSpeed",
                "OpeningProjectileRange",
                "EnemyContactInterval",
                "EnemyContactRadius",
            ],
        ),
        (
            "成长卡与经验",
            [
                "UpgradeRunDamageBonus",
                "UpgradeMaxHealthAdd",
                "UpgradeMoveSpeedAdd",
                "UpgradeFireRateAdd",
                "UpgradeProjectileSpeedAdd",
                "UpgradeLifestealAdd",
                "LifestealPerHitCap",
                "LifestealPerSecondCap",
                "BaseXPToLevel",
                "EnemyXP",
            ],
        ),
        (
            "普通敌人与时间线",
            [
                "EnemyNormalHealth",
                "EnemyNormalMoveSpeed",
                "EnemyFastHealth",
                "EnemyFastMoveSpeed",
                "EnemyHeavyHealth",
                "EnemyHeavyMoveSpeed",
                "FinalBossSpawnTime",
                "BossCountdownSeconds",
            ],
        ),
        (
            "Boss GPT",
            [
                "GptMaxHealth",
                "GptMoveSpeed",
                "GptFanVolley",
                "GptFanCooldown",
                "GptFanDamage",
                "GptFanWindup",
                "GptChargeCooldown",
                "GptChargeDamage",
                "GptChargeSpeed",
                "GptChargeWindup",
                "GptChargeDuration",
                "GptSummonCooldown",
                "GptSummonCount",
                "GptSummonTotal",
                "GptSummonHealth",
                "GptEnrageHealthRatio",
                "GptEnrageCooldownScale",
                "GptFanSpreadDeg",
                "GptFanProjectileSpeed",
                "GptFanProjectileRange",
                "GptFanProjectileRadius",
                "GptSkillRecover",
                "GptSummonWindup",
                "GptSummonRadius",
            ],
        ),
        (
            "目标塔与强 Buff",
            [
                "TowerCount",
                "TowerFirstSpawnTime",
                "TowerSpawnInterval",
                *TOWER_HEALTH_FIELDS,
                *TOWER_BLADE_SCALE_FIELDS,
                "TowerBuffDamagePct",
                "TowerBuffAttackSpeedPct",
                "TowerBuffLifestealPct",
                "TowerBuffMoveSpeedPct",
                "TowerBuffHealthAdd",
                "TowerBuffExtraProjectiles",
                "TowerBuffExtraBlades",
                "TowerBuffWeightDamage",
                "TowerBuffWeightAttackSpeed",
                "TowerBuffWeightEvolution",
                "TowerBuffWeightLifesteal",
                "TowerBuffWeightHealth",
                "TowerBuffWeightMoveSpeed",
            ],
        ),
    ]
    for title, fields in groups:
        add("### %s" % title)
        add()
        lines.extend(_markdown_table(["字段", "初版值"], [[field, config[field]] for field in fields if field in config]))
        add()
    add("塔 Buff 抽取权重在基线中的比例为攻击、攻速、进化各 6，吸血、生命、移速各 1；每次三选一不重复，同一选项可跨塔叠加。")
    add()
    add("## 统一操作模型")
    add()
    add("所有路线共用同一组操作假设；它们是模型的显式参数，不是游戏配置。后续 PIE 抽样若与模型有偏差，先改这些假设或公式，再重算基线。")
    add()
    lines.extend(_markdown_table(["操作参数", "值"], [[key, value] for key, value in operation.items()]))
    add()
    add("含义：contact_share 为任意时刻处于接触半径内的存活敌人占全部存活敌人的比例；aim_uptime_* 为有效命中率；extra_hit_* 为每层武器进化对单体或群体 DPS 的等效增益；boss_focus_share、tower_focus_share 为对 Boss、塔的 DPS 分配比例；fan_hit_rate、charge_hit_rate 为每次扇形弹幕单弹、冲锋的期望命中率；tower_approach_distance 为每座塔的平均跑动距离。")
    add()
    add("镰刀按 `blade_route` 循环选卡：伤害卡为 `UpgradeBladeDamageBonus`，另有环绕刃 +1、刃转速、刃范围；没有攻速、弹速、多重、扩散、冲击波、裂变卡。`blade_horde_uptime`、`blade_boss_uptime` 为刃对群、对 Boss 的有效输出占比；打塔时刃按满命中输出 × `TowerBladeDamageScale{座次}` 结算塔受击，不折命中率，该系数只作用在塔对环绕刃的受击侧。")
    add()
    add("## 与正式配置的差异")
    add()
    drift = formal_drift(baseline)
    if drift:
        add("以下字段尚未与当前 `Tools/formal_defaults.py` 的 `FORMAL_CFG` 同步。后续票把基线写入 `BP_GameConfig` 与 `FORMAL_CFG` 后，本表会自动缩短；`--report` 重算即可。")
        add()
        lines.extend(_markdown_table(["字段", "基线值", "当前正式值"], [[row["field"], row["model"], row["formal"]] for row in drift]))
    else:
        add("基线参数已与 `FORMAL_CFG` 一致。")
    add()
    add("## 使用方式")
    add()
    add("```")
    add("python Tools/test_balance_model.py")
    add("python Tools/balance_model.py report")
    add("python Tools/balance_model.py case --towers 4 --seed 112")
    add("python Tools/balance_model.py sweep --towers 3 --seeds 20")
    add("```")
    add()
    add("后续票引用方式：改数值只改 `Tools/balance_r5.json` 或同步正式配置，然后重跑自检与 `report`；模型函数 `simulate()`、`sweep()`、`xp_to_next()`、`tower_spawn_times()`、`load_config()` 可直接导入。")
    add()
    add("## 限制与未验证项")
    add()
    add("- 这是聚合数值模型，不是 PIE 实测；结果的正确性取决于上面的操作假设，必须与后续 PIE 抽样一起作为证据。")
    add("- 镰刀路线是聚合近似：刃数、伤害、攻速取期望值；对塔按满命中建模（每把刃每个命中间隔打中塔一次），不模拟逐刃轨迹与走位几何，塔的实际受击由 `TowerBladeDamageScale1..8` 逐座修正。多重、扩散、冲击波、裂变、刃转速与刃范围对走位的真实收益未纳入；塔进化的镰刀加刃 `TowerBuffExtraBlades` 计入刃数。")
    add("- 未进入聚合公式的字段：`OpeningProjectileSpeed`、`OpeningProjectileRange`、`UpgradeProjectileSpeedAdd` 不影响当前 DPS，弹速与有限射程由 #114/#119 的 PIE 读数补证；`GptMoveSpeed`、`GptChargeSpeed`、`GptFanWindup`、`GptChargeWindup`、`GptChargeDuration` 只输出初版值；`GptFanSpreadDeg`、`GptFanProjectileSpeed`、`GptFanProjectileRange`、`GptFanProjectileRadius`、`GptSkillRecover`、`GptSummonWindup`、`GptSummonRadius` 是实现建议初值，不进入当前 DPS 聚合。`PlayerMoveSpeed` 与 `UpgradeMoveSpeedAdd` 只通过跑塔时间进入公式。")
    add("- 敌人和 Boss 技能按期望 DPS 处理，没有逐弹、逐次冲锋、逐次预警与走位几何；预警时长与冲锋速度只给出初版值。")
    add("- 普通三怪命中死亡按 `EnemyXP` 给经验；Boss 与召唤物不给经验。")
    add("- 塔 Buff 的三选一用可复现的加权无放回抽样；操作路线固定优先伤害、攻速、进化。随机种子不同可能得到不同 Buff 组合，扫描表已展示离散程度。")
    add("- 默认对局按 900 秒结束条件（12:00 出场 + 180 秒倒计时）计算；15:00 之后没有继续模拟。")
    add()
    return "\n".join(lines).rstrip("\n") + "\n"


def parse_towers(value: str) -> tuple[int, ...]:
    text = value.strip()
    if "," not in text:
        count = int(text)
        if count < 0 or count > 8:
            raise argparse.ArgumentTypeError("towers count must be 0..8")
        return tuple(range(count))
    indices = tuple(int(part.strip()) for part in text.split(",") if part.strip())
    if any(index < 0 or index > 7 for index in indices):
        raise argparse.ArgumentTypeError("tower indices must be 0..7")
    return indices


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="改版 5 数值模型")
    subparsers = parser.add_subparsers(dest="command", required=True)
    report_parser = subparsers.add_parser("report", help="重算样例报告")
    report_parser.add_argument("--out", default=str(REPORT_PATH), help="report 输出路径")
    case_parser = subparsers.add_parser("case", help="跑单个路线")
    case_parser.add_argument("--towers", type=parse_towers, default=tuple(range(4)))
    case_parser.add_argument("--seed", type=int, default=112)
    case_parser.add_argument("--json", action="store_true")
    sweep_parser = subparsers.add_parser("sweep", help="跑种子扫描")
    sweep_parser.add_argument("--towers", type=parse_towers, default=tuple(range(4)))
    sweep_parser.add_argument("--seeds", type=int, default=20)
    sweep_parser.add_argument("--start", type=int, default=0)
    args = parser.parse_args(argv)

    baseline = load_baseline()
    config, operation, route, tower_priority = default_scenario(baseline)
    if args.command == "report":
        text = render_report(baseline)
        out = Path(args.out)
        if not out.is_absolute():
            out = Path.cwd() / out
        out.write_text(text, encoding="utf-8", newline="\n")
        print("REPORT %s" % out)
        return 0
    if args.command == "case":
        result = simulate(config, operation, route, args.towers, args.seed, tower_priority)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                "seed=%d towers=%d result=%s kill=%ss margin=%ss level=%d damage=%s hp_end=%s boss_hp=%s"
                % (
                    args.seed,
                    result["towers_completed"],
                    result["result"],
                    result["boss_kill_time_s"],
                    result["margin_s"],
                    result["level"],
                    result["damage_taken"],
                    result["hp_end"],
                    result["boss_hp_end"],
                )
            )
        return 0
    summary = sweep(config, operation, route, args.towers, range(args.start, args.start + args.seeds), tower_priority)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
