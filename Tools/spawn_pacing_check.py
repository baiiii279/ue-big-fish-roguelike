# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

EXPECTED_URL = os.environ.get("UE_MCP_URL") or "http://127.0.0.1:8001/mcp"
if not EXPECTED_URL.startswith("http://127.0.0.1:") or EXPECTED_URL.endswith(":8000/mcp"):
    raise SystemExit("UE_MCP_URL 必须是专用本地 MCP（不得用主编辑器 8000），实际 %r" % EXPECTED_URL)
os.environ["UE_MCP_URL"] = EXPECTED_URL

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import mcp_ue as M
import formal_defaults as F
from formal_defaults import CFG_ASSET, CFG_CDO, WAVE_ASSET, WAVE_CDO
from session_log import mark_session, scan_since

EXPECTED_URL = os.environ.get("UE_MCP_URL") or M.MCP_URL


def mcp_endpoint_problem():
    if EXPECTED_URL.endswith(":8000/mcp"):
        return "UE_MCP_URL 不能指向用户的 8000：%r" % (EXPECTED_URL,)
    if not os.environ.get("UE_MCP_URL"):
        return "未设置 UE_MCP_URL（拒绝默认连 8000），本进程只适合 check_formal"
    return ""

PACING_KEYS = tuple("SpawnInterval%d" % i for i in range(1, 6))
TARGET_INTERVALS = (0.8, 0.65, 0.55, 0.5, 0.5)
LEGACY_INTERVALS = (1.5, 1.0, 0.8, 0.6, 0.5)
LEGACY_LABEL = "改版3仓库旧值 1.5/1.0/0.8/0.6/0.5"
FROZEN_NON_PACING_HASH = "2ebc1d8d2b73fdfb6282e56179db0d7623380e2243b8249fa5569e8d9c15936c"
FROZEN_WAVE_HASH = "ed7808234ac75ffa820dbfc658fc4de0d0c5fe849e038d26fb200d4daae6e536"
FORMAL_CFG_COUNT = 121
INVARIANTS = {
    "SpawnTierEnd1": 60.0,
    "SpawnTierEnd2": 180.0,
    "SpawnTierEnd3": 300.0,
    "SpawnTierEnd4": 480.0,
    "SpawnBatch1": 1,
    "SpawnBatch2": 2,
    "SpawnBatch3": 3,
    "SpawnBatch4": 4,
    "SpawnBatch5": 4,
    "SpawnCap1": 30,
    "SpawnCap2": 80,
    "SpawnCap3": 150,
    "SpawnCap4": 150,
    "SpawnCap5": 200,
    "EnemyWeightNormal": 6.0,
    "EnemyWeightFast": 3.0,
    "EnemyWeightHeavy": 1.0,
    "SpawnWeightNormalLate": 4.0,
    "SpawnWeightFastLate": 3.0,
    "SpawnWeightHeavyLate": 3.0,
}
SPAWNER_PROPS = [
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
COMPRESSED_TIERS = {
    "SpawnTierEnd1": 5.0,
    "SpawnTierEnd2": 15.0,
    "SpawnTierEnd3": 25.0,
    "SpawnTierEnd4": 40.0,
}
TIER_EXPECT = (
    (1, 0.8, 1, 30, 6.0, 3.0, 1.0, 1.5),
    (2, 0.65, 2, 80, 6.0, 3.0, 1.0, 1.0),
    (3, 0.55, 3, 150, 6.0, 3.0, 1.0, 0.8),
    (4, 0.5, 4, 150, 6.0, 3.0, 1.0, 0.6),
    (5, 0.5, 4, 200, 4.0, 3.0, 3.0, 0.5),
)
SURVIVE_OVERRIDES = {
    "PlayerMaxHealth": 99999.0,
    "EnemyContactDamage": 0.0,
    "OpeningProjectileDamage": 0.0,
}
CLEAR_OVERRIDES = {
    "PlayerMaxHealth": 99999.0,
    "EnemyContactDamage": 0.0,
    "OpeningProjectileDamage": 0.0,
    "EnemyMaxHealth": 1.0,
    "SpawnProtectSeconds": 0.0,
    "OrbitBladeRadius": 900.0,
    "OrbitBladeContactRadius": 800.0,
    "OrbitBladeDamage": 999.0,
    "OrbitBladeAngularSpeed": 720.0,
    "OrbitBladeHitInterval": 0.05,
}


def _canon_hash(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _near(value, want, eps=1e-3):
    got = _num(value)
    return got is not None and abs(got - want) <= eps


def _verdict(checks, problems, ok, msg, **extra):
    entry = {"ok": bool(ok), "msg": msg}
    entry.update(extra)
    checks.append(entry)
    if not ok:
        problems.append(msg)
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    return bool(ok)


def check_formal():
    problems = []
    details = {}
    intervals = [F.FORMAL_CFG.get(key) for key in PACING_KEYS]
    details["intervals"] = intervals
    details["legacy_intervals"] = list(LEGACY_INTERVALS)
    details["legacy_label"] = LEGACY_LABEL
    if len(F.FORMAL_CFG) != FORMAL_CFG_COUNT:
        problems.append("FORMAL_CFG 成员数 %d，应为 %d" % (len(F.FORMAL_CFG), FORMAL_CFG_COUNT))
    for key, want, got in zip(PACING_KEYS, TARGET_INTERVALS, intervals):
        if not _near(got, want):
            problems.append("formal_defaults.FORMAL_CFG.%s=%s，应为 %s" % (key, got, want))
    for key, want in INVARIANTS.items():
        got = F.FORMAL_CFG.get(key)
        if not _near(got, want):
            problems.append("formal_defaults.FORMAL_CFG.%s=%s，应保持 %s" % (key, got, want))
    other = {key: value for key, value in F.FORMAL_CFG.items() if key not in PACING_KEYS}
    other_hash = _canon_hash(other)
    details["non_pacing_count"] = len(other)
    details["non_pacing_hash"] = other_hash
    if other_hash != FROZEN_NON_PACING_HASH:
        problems.append("FORMAL_CFG 除五档间隔外的字段指纹变化：%s != %s" % (other_hash, FROZEN_NON_PACING_HASH))
    wave_hash = _canon_hash(F.FORMAL_WAVE)
    details["wave_hash"] = wave_hash
    if wave_hash != FROZEN_WAVE_HASH:
        problems.append("FORMAL_WAVE 被改动：%s != %s" % (wave_hash, FROZEN_WAVE_HASH))
    details["wave_intervals"] = [F.FORMAL_WAVE.get(key) for key in PACING_KEYS]
    return {"ok": not problems, "problems": problems, "details": details}


def check_cdo(client_name="spawn-pacing-cdo"):
    result = {"ok": False, "busy": False, "problems": [], "config": {}, "wave": {}}
    endpoint = mcp_endpoint_problem()
    if endpoint:
        result["problems"].append(endpoint)
        return result
    try:
        m = M.Mcp(M.MCP_URL, client_name=client_name)
        m.initialize()
    except M.McpError as exc:
        result["problems"].append("MCP 连不上 %s：%s" % (EXPECTED_URL, str(exc)[:200]))
        return result
    if M.is_pie_running(m):
        result["busy"] = True
        result["problems"].append("IsPIERunning=True，未读正式 CDO，不抢局")
        return result
    cfg = M.get_props(m, {"refPath": CFG_CDO}, list(F.FORMAL_CFG.keys()))
    wave = M.get_props(m, {"refPath": WAVE_CDO}, list(F.FORMAL_WAVE.keys()))
    result["config"] = cfg
    result["wave"] = wave
    for key in F.FORMAL_CFG:
        if key not in cfg:
            result["problems"].append("BP_GameConfig CDO 字段读不到：%s" % key)
    for key in F.FORMAL_WAVE:
        if key not in wave:
            result["problems"].append("BP_WaveSpawner CDO 字段读不到：%s" % key)
    _ok_cfg, bad_cfg = F.check_map(cfg, F.FORMAL_CFG, "GameConfig")
    _ok_wave, bad_wave = F.check_map(wave, F.FORMAL_WAVE, "WaveSpawner")
    result["problems"].extend("CDO 与 formal_defaults 不一致：" + line for line in bad_cfg)
    result["problems"].extend("WaveSpawner CDO 与 FORMAL_WAVE 不一致：" + line for line in bad_wave)
    for key, want in INVARIANTS.items():
        if not _near(cfg.get(key), want):
            result["problems"].append("CDO.%s=%s，应保持 %s" % (key, cfg.get(key), want))
    intervals = [cfg.get(key) for key in PACING_KEYS]
    result["intervals"] = intervals
    for key, want, got in zip(PACING_KEYS, TARGET_INTERVALS, intervals):
        if not _near(got, want):
            result["problems"].append("CDO.%s=%s，应为 %s" % (key, got, want))
    try:
        result["cfg_dirty"] = M.is_dirty(m, CFG_ASSET)
        result["wave_dirty"] = M.is_dirty(m, WAVE_ASSET)
    except M.McpError as exc:
        result["problems"].append("读取资产 dirty 状态失败：%s" % str(exc)[:160])
    if result.get("cfg_dirty"):
        result["problems"].append("BP_GameConfig 未保存（is_dirty=True）")
    if result.get("wave_dirty"):
        result["problems"].append("BP_WaveSpawner 未保存（is_dirty=True）")
    result["ok"] = not result["problems"]
    return result


def _spawner_sample(m, enemy_classes):
    spawners = M.find_actors(m, actor_type=F.WAVE_CLASS)
    if not spawners:
        return None, None
    props = M.get_props(m, spawners[0], SPAWNER_PROPS)
    if not props:
        return None, None
    alive = 0
    for cls in enemy_classes:
        if cls:
            alive += len(M.find_actors(m, actor_type=cls))
    props["Alive"] = alive
    return props, spawners[0]


def _wait_spawner(m, enemy_classes, timeout=15.0):
    deadline = time.time() + timeout
    sample = None
    ref = None
    while time.time() < deadline:
        sample, ref = _spawner_sample(m, enemy_classes)
        current = _num((sample or {}).get("CurrentInterval"))
        if sample and current is not None and current > 0.0:
            return sample, ref
        time.sleep(0.1)
    return sample, ref


def _run_phase(m, overrides, phase, body):
    checks = phase["checks"]
    problems = phase["problems"]
    lease = M.PropsLease(m, overrides)
    started = False
    try:
        lease.enter()
        if M.is_pie_running(m):
            raise RuntimeError("IsPIERunning=True，未启动本阶段 PIE，不抢局")
        M.start_pie(m)
        started = True
        phase["pie_started"] = True
        body(checks, problems)
    except Exception as exc:
        problems.append("阶段异常 %s: %s" % (type(exc).__name__, str(exc)[:400]))
        phase["traceback"] = traceback.format_exc()
    finally:
        if started:
            try:
                M.stop_pie(m)
            except M.McpError as exc:
                problems.append("StopPIE 失败：%s" % str(exc)[:160])
            time.sleep(0.8)
        phase["lease_restored"] = bool(lease.exit())
        phase["lease_problems"] = list(lease.problems)
        if not phase["lease_restored"]:
            problems.append("PropsLease 还原失败：" + "; ".join(lease.problems))
        try:
            cfg_now = M.get_props(m, {"refPath": CFG_CDO}, list(F.FORMAL_CFG.keys()))
            _ok, bad = F.check_map(cfg_now, F.FORMAL_CFG, "restore")
            if bad:
                problems.append("还原后 GameConfig 与 FORMAL_CFG 不一致：" + "; ".join(bad[:3]))
            else:
                if M.is_dirty(m, CFG_ASSET):
                    saved = M.save_assets(m, [CFG_ASSET])
                    phase["restore_save_ok"] = bool(saved)
                    if not saved:
                        problems.append("还原后保存 BP_GameConfig 失败")
                phase["cfg_dirty_after"] = M.is_dirty(m, CFG_ASSET)
                phase["wave_dirty_after"] = M.is_dirty(m, WAVE_ASSET)
                phase["gi_dirty_after"] = M.is_dirty(m, F.GI_ASSET)
        except Exception as exc:
            problems.append("还原读回异常：%s" % str(exc)[:200])


def _probe_cap_phase(m, enemy_classes, phase):
    overrides = dict(SURVIVE_OVERRIDES)
    overrides.update(COMPRESSED_TIERS)
    ends = tuple(COMPRESSED_TIERS[key] for key in ("SpawnTierEnd1", "SpawnTierEnd2", "SpawnTierEnd3", "SpawnTierEnd4"))

    def tier_of(elapsed):
        for index, end in enumerate(ends, start=1):
            if elapsed < end:
                return index
        return 5

    def body(checks, problems):
        sample, ref = _wait_spawner(m, enemy_classes)
        _verdict(checks, problems, sample is not None, "阶段A：PIE 刷怪器出现并读到 Current 状态", sample=sample)
        if not sample:
            return
        phase["initial"] = sample
        _verdict(
            checks,
            problems,
            _near(sample.get("CurrentInterval"), 0.8)
            and int(_num(sample.get("CurrentBatch")) or 0) == 1
            and int(_num(sample.get("CurrentCap")) or 0) == 30
            and _near(sample.get("EnemyWeightNormal"), 6.0)
            and _near(sample.get("EnemyWeightFast"), 3.0)
            and _near(sample.get("EnemyWeightHeavy"), 1.0),
            "阶段A 初始档位：间隔 %s / 每批 %s / 上限 %s / 权重 %s:%s:%s，应为 0.8 / 1 / 30 / 6:3:1"
            % (
                sample.get("CurrentInterval"),
                sample.get("CurrentBatch"),
                sample.get("CurrentCap"),
                sample.get("EnemyWeightNormal"),
                sample.get("EnemyWeightFast"),
                sample.get("EnemyWeightHeavy"),
            ),
        )

        series = []
        t0 = time.time()
        while time.time() - t0 < 95.0:
            probe, _ref = _spawner_sample(m, enemy_classes)
            if probe and (_num(probe.get("CurrentInterval")) or 0.0) > 0.0:
                series.append(probe)
                if (_num(probe.get("Elapsed")) or 0.0) >= 50.0:
                    break
            time.sleep(0.5)
        phase["series"] = series
        if not series:
            _verdict(checks, problems, False, "阶段A：没有采到刷怪器样本")
            return

        grouped = {}
        for s in series:
            elapsed = _num(s.get("Elapsed"))
            if elapsed is None:
                continue
            if any(abs(elapsed - end) < 0.75 for end in ends):
                continue
            grouped.setdefault(tier_of(elapsed), []).append(s)
        present = sorted(grouped)
        _verdict(
            checks,
            problems,
            present == [1, 2, 3, 4, 5],
            "阶段A 档位推进：实际 Tick 按临时压缩档界 5/15/25/40 秒观察到档位 %s，样本 %d 条"
            % ("-".join(str(i) for i in present), len(series)),
        )

        summaries = []
        for tier, interval, batch, cap, wn, wf, wh, legacy_interval in TIER_EXPECT:
            tier_samples = grouped.get(tier, [])
            if not tier_samples:
                _verdict(checks, problems, False, "阶段A 档位%d：未观察到样本" % tier)
                continue
            mismatches = []
            for s in tier_samples:
                matched = (
                    _near(s.get("CurrentInterval"), interval)
                    and int(_num(s.get("CurrentBatch")) or 0) == batch
                    and int(_num(s.get("CurrentCap")) or 0) == cap
                    and _near(s.get("EnemyWeightNormal"), wn)
                    and _near(s.get("EnemyWeightFast"), wf)
                    and _near(s.get("EnemyWeightHeavy"), wh)
                )
                if not matched:
                    mismatches.append(s)
            max_alive = max(int(_num(s.get("Alive")) or 0) for s in tier_samples)
            first_elapsed = _num(tier_samples[0].get("Elapsed")) or 0.0
            last_elapsed = _num(tier_samples[-1].get("Elapsed")) or 0.0
            if tier == 4:
                span = [s for s in tier_samples if int(_num(s.get("Alive")) or 0) < cap - 4]
                if len(span) < 2:
                    span = tier_samples
            else:
                span = tier_samples
            span_dt = (_num(span[-1].get("Elapsed")) or 0.0) - (_num(span[0].get("Elapsed")) or 0.0)
            delta = int(_num(span[-1].get("TotalSpawned")) or 0) - int(_num(span[0].get("TotalSpawned")) or 0)
            observed_rate = delta / span_dt if span_dt > 0 else 0.0
            configured_rate = float(batch) / interval
            legacy_rate = float(batch) / legacy_interval
            if tier <= 3:
                rate_ok = span_dt >= 1.0 and observed_rate > legacy_rate * 1.05
            elif tier == 4:
                rate_ok = span_dt >= 1.0 and observed_rate > legacy_rate
            else:
                rate_ok = abs(configured_rate - legacy_rate) <= 1e-3
            description = (
                "阶段A 档位%d：Elapsed %.2f→%.2f，样本 %d，读回 间隔 %s / 每批 %s / 上限 %s / 权重 %s:%s:%s；"
                "未匹配样本 %d；%.2fs 内 TotalSpawned +%d，实测 %.2f 只/秒（配置 %.2f，%s %.2f 只/秒）"
                % (
                    tier,
                    first_elapsed,
                    last_elapsed,
                    len(tier_samples),
                    interval,
                    batch,
                    cap,
                    int(wn),
                    int(wf),
                    int(wh),
                    len(mismatches),
                    span_dt,
                    delta,
                    observed_rate,
                    configured_rate,
                    LEGACY_LABEL,
                    legacy_rate,
                )
            )
            _verdict(
                checks,
                problems,
                not mismatches and rate_ok,
                description,
                tier=tier,
                count=len(tier_samples),
                mismatches=mismatches[:2],
                max_alive=max_alive,
                observed_rate=round(observed_rate, 3),
                configured_rate=round(configured_rate, 3),
                legacy_rate=round(legacy_rate, 3),
            )
            summaries.append({
                "tier": tier,
                "first_elapsed": round(first_elapsed, 3),
                "last_elapsed": round(last_elapsed, 3),
                "sample_count": len(tier_samples),
                "mismatch_count": len(mismatches),
                "max_alive": max_alive,
                "observed_rate": round(observed_rate, 3),
                "configured_rate": round(configured_rate, 3),
                "legacy_rate": round(legacy_rate, 3),
                "ok": bool(not mismatches and rate_ok),
            })
        phase["tier_summaries"] = summaries

        tier4 = grouped.get(4, [])
        tier5 = grouped.get(5, [])
        max4 = max((int(_num(s.get("Alive")) or 0) for s in tier4), default=0)
        max5 = max((int(_num(s.get("Alive")) or 0) for s in tier5), default=0)
        final = series[-1]
        final_alive = int(_num(final.get("Alive")) or 0)
        final_elapsed = _num(final.get("Elapsed")) or 0.0
        tail = [s for s in series if (_num(s.get("Elapsed")) or 0.0) >= final_elapsed - 2.0]
        tail_totals = [int(_num(s.get("TotalSpawned")) or 0) for s in tail]
        plateau_ok = len(tail) >= 2 and final_elapsed >= 48.5 and all(t == tail_totals[0] for t in tail_totals)
        tier4_end_total = int(_num(tier4[-1].get("TotalSpawned")) or 0) if tier4 else 0
        tier5_end_total = int(_num(tier5[-1].get("TotalSpawned")) or 0) if tier5 else 0

        _verdict(
            checks,
            problems,
            max4 <= 150 and max4 >= 146,
            "阶段A 档位4 同屏上限：临时压缩到 25-40s，Alive 峰值 %d（应 ≤150 且触顶 ≥146）" % max4,
            max_alive_tier4=max4,
        )
        _verdict(
            checks,
            problems,
            max5 >= 195 and max5 <= 200 and final_alive >= 190 and final_alive <= 200,
            "阶段A 档位5 同屏上限：Alive 峰值 %d（应 195..200）、最终 %d（批次间采样可低 1-5 只，不超 200）"
            % (max5, final_alive),
            max_alive_tier5=max5,
            final_alive=final_alive,
        )
        _verdict(
            checks,
            problems,
            plateau_ok,
            "阶段A 档位5 平台：Elapsed %.2f，最后 2 秒 TotalSpawned 平台 %s" % (final_elapsed, tail_totals[:4]),
            tail_totals=tail_totals,
        )
        _verdict(
            checks,
            problems,
            tier5_end_total - tier4_end_total >= 20,
            "阶段A 档位5 提上限后继续刷：档位4 结束 TotalSpawned=%d，档位5 结束 TotalSpawned=%d（+%d）"
            % (tier4_end_total, tier5_end_total, tier5_end_total - tier4_end_total),
            tier4_end_total=tier4_end_total,
            tier5_end_total=tier5_end_total,
        )
        phase["cap"] = {
            "max_alive_tier4": max4,
            "max_alive_tier5": max5,
            "final_alive": final_alive,
            "final_elapsed": final_elapsed,
            "plateau_ok": plateau_ok,
            "tail_totals": tail_totals,
            "tier4_end_total": tier4_end_total,
            "tier5_end_total": tier5_end_total,
            "wall_seconds": round(time.time() - t0, 2),
        }

    _run_phase(m, {CFG_CDO: overrides}, phase, body)


def _probe_clear_phase(m, enemy_classes, phase):
    def body(checks, problems):
        sample, ref = _wait_spawner(m, enemy_classes)
        _verdict(checks, problems, sample is not None, "阶段B：PIE 刷怪器出现", sample=sample)
        if not sample:
            return
        blades = M.find_actors(m, actor_type=F.ORBIT_BLADE_CLASS)
        _verdict(
            checks,
            problems,
            len(blades) >= int(F.FORMAL_CFG["OrbitBladeCount"]),
            "阶段B：镰刀局武器激活，OrbitBlade 数量 %d（应 ≥%s）" % (len(blades), F.FORMAL_CFG["OrbitBladeCount"]),
        )
        _verdict(
            checks,
            problems,
            _near(sample.get("CurrentInterval"), 0.8)
            and int(_num(sample.get("CurrentBatch")) or 0) == 1
            and int(_num(sample.get("CurrentCap")) or 0) == 30,
            "阶段B 初始档位仍为正式间隔 0.8 / 每批 1 / 上限 30",
        )

        series = []
        t0 = time.time()
        while time.time() - t0 < 12.5:
            probe, _ref2 = _spawner_sample(m, enemy_classes)
            if probe:
                series.append(probe)
            time.sleep(0.3)
        phase["clear_series"] = series
        if not series:
            _verdict(checks, problems, False, "阶段B 清场继续刷：没有样本")
            return
        delta = int(_num(series[-1].get("TotalSpawned")) or 0) - int(_num(series[0].get("TotalSpawned")) or 0)
        peak = max(int(_num(s.get("Alive")) or 0) for s in series)
        minimum = min(int(_num(s.get("Alive")) or 0) for s in series)
        _verdict(
            checks,
            problems,
            len(series) >= 8 and delta >= 10 and peak <= 8 and delta > peak + 4,
            "阶段B 清场继续刷（档位1，12s）：TotalSpawned +%d，Alive 峰值 %d，Alive 最小 %d，样本 %d"
            % (delta, peak, minimum, len(series)),
            delta=delta,
            peak_alive=peak,
            min_alive=minimum,
            samples=len(series),
        )

    _run_phase(
        m,
        {CFG_CDO: dict(CLEAR_OVERRIDES), F.GI_CDO: {"StartWeaponId": F.START_WEAPON_BLADE}},
        phase,
        body,
    )


def run_pie():
    result = {
        "ok": False,
        "busy": False,
        "problems": [],
        "phases": {},
        "method": (
            "阶段A 只临时把 SpawnTierEnd1..4 压缩为 5/15/25/40 秒（正式值的 1/12），五档 SpawnInterval/SpawnBatch/SpawnCap/"
            "权重完全保持正式值，按 PIE 实际 Tick 的 Elapsed 连续采样至约 50 秒，核对每次档位状态、实测增量速率、"
            "档位4/5 同屏上限与平台；阶段B 保持正式间隔 0.8/每批 1，用临时镰刀清场验证清场后继续刷。"
        ),
        "limits": (
            "未做完整 5 分钟真实等待，档界按 1/12 压缩验证状态切换逻辑；阶段A/阶段B 为保活与清场临时覆盖生存/伤害/"
            "清场相关非刷怪字段及 GI startWeaponId，只在编辑器内存生效、不保存，测后快照还原并读回校验；"
            "#109 性能门槛未改动，本脚本不替代性能门禁。"
        ),
        "overrides": {
            "phaseA": dict(SURVIVE_OVERRIDES, **COMPRESSED_TIERS),
            "phaseB": dict(CLEAR_OVERRIDES),
            "phaseB_GiStartWeaponId": F.START_WEAPON_BLADE,
        },
    }
    lock = M.GateLock()
    ok_lock, lock_text = lock.acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        result["busy"] = True
        result["problems"].append(lock_text)
        return result
    m = None
    original_level = None
    loaded_level = None
    try:
        cdo_before = check_cdo("spawn-pacing-pie-before")
        result["cdo_before"] = cdo_before
        if cdo_before.get("busy"):
            result["busy"] = True
            return result
        if not cdo_before["ok"]:
            result["problems"].extend(cdo_before["problems"])
            return result
        m = M.Mcp(M.MCP_URL, "spawn-pacing-pie")
        m.initialize()
        if M.is_pie_running(m):
            result["busy"] = True
            result["problems"].append("IsPIERunning=True，不抢局")
            return result
        enemy_classes = M.resolve_enemy_classes(m, WAVE_CDO)
        result["enemy_classes"] = enemy_classes
        original_level = M.current_level(m)
        result["original_level"] = original_level
        if original_level != F.ARENA_LEVEL:
            M.load_level(m, F.ARENA_LEVEL)
            loaded_level = F.ARENA_LEVEL
            result["loaded_level"] = loaded_level
        baseline = mark_session()[0]
        offset = baseline.size if baseline.existed else 0
        result["log_baseline"] = baseline.line()
        print("LOG_BASELINE %s" % baseline.line(), flush=True)

        phase_a = {"checks": [], "problems": [], "overrides": dict(SURVIVE_OVERRIDES, **COMPRESSED_TIERS)}
        _probe_cap_phase(m, enemy_classes, phase_a)
        result["phases"]["phaseA_cap"] = phase_a
        print("PHASE_A_DONE problems=%d" % len(phase_a["problems"]), flush=True)

        phase_b = {
            "checks": [],
            "problems": [],
            "overrides": dict(CLEAR_OVERRIDES),
            "gi_override": {"StartWeaponId": F.START_WEAPON_BLADE},
        }
        _probe_clear_phase(m, enemy_classes, phase_b)
        result["phases"]["phaseB_clear"] = phase_b
        print("PHASE_B_DONE problems=%d" % len(phase_b["problems"]), flush=True)

        for phase_name, phase in result["phases"].items():
            for line in phase["problems"]:
                result["problems"].append("%s: %s" % (phase_name, line))

        time.sleep(0.5)
        scan = scan_since(baseline.path, offset)
        result["pie_log"] = {
            "summary": scan.summary(),
            "existed": scan.existed,
            "grew": scan.grew,
            "scanned_lines": scan.scanned_lines,
            "error_count": len(scan.error_lines),
            "accessed_none_count": len(scan.accessed_lines),
            "bp_runtime_error_count": len(scan.bp_error_lines),
            "pie_error_count": len(scan.pie_error_lines),
            "error_lines": scan.error_lines[:10],
            "accessed_lines": scan.accessed_lines[:10],
            "bp_error_lines": scan.bp_error_lines[:10],
            "pie_error_lines": scan.pie_error_lines[:10],
        }
        print("PIE_LOG %s" % scan.summary(), flush=True)
        if not scan.existed or not scan.grew:
            result["problems"].append("PIE 日志未增长或不存在：%s" % scan.summary())
        if scan.error_lines or scan.accessed_lines or scan.bp_error_lines or scan.pie_error_lines:
            result["problems"].append(
                "PIE 日志新增错误：Error=%d AccessedNone=%d BPRuntimeError=%d PIEError=%d"
                % (len(scan.error_lines), len(scan.accessed_lines), len(scan.bp_error_lines), len(scan.pie_error_lines))
            )

        cdo_after = check_cdo("spawn-pacing-pie-after")
        result["cdo_after"] = cdo_after
        if cdo_after.get("busy"):
            result["problems"].append("PIE 结束后编辑器又被占用，未完成最终 CDO 复核")
        elif not cdo_after["ok"]:
            result["problems"].extend("PIE结束后 " + line for line in cdo_after["problems"])
    except Exception as exc:
        result["problems"].append("PIE probe 异常 %s: %s" % (type(exc).__name__, str(exc)[:400]))
        result["traceback"] = traceback.format_exc()
    finally:
        if m is not None:
            try:
                if M.is_pie_running(m) and any(p.get("pie_started") for p in result.get("phases", {}).values()):
                    M.stop_pie(m)
                    time.sleep(0.8)
            except Exception as exc:
                result["problems"].append("最终 StopPIE 异常：%s" % str(exc)[:160])
            if loaded_level and original_level and original_level != loaded_level:
                try:
                    if not M.is_pie_running(m):
                        M.load_level(m, original_level)
                except Exception as exc:
                    result["problems"].append("回切关卡异常：%s" % str(exc)[:160])
        lock.release()
    result["ok"] = not result["problems"]
    return result


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="R4-C 刷怪间隔门禁（读 UE_MCP_URL，拒绝 8000）")
    ap.add_argument("--static-only", action="store_true", help="只核对 formal_defaults 与冻结基线，不连 MCP")
    ap.add_argument("--pie", action="store_true", help="在 GateLock + IsPIERunning=False 时跑可重复 PIE 档位/上限/清场采样")
    ap.add_argument("--evidence", default="", help="证据 JSON 输出路径")
    args = ap.parse_args()

    report = {
        "started": datetime.now().isoformat(timespec="seconds"),
        "ue_mcp_url": EXPECTED_URL,
        "mode": "pie" if args.pie else ("static" if args.static_only else "readback"),
        "formal": check_formal(),
        "problems": [],
    }
    problems = report["problems"]
    problems.extend(report["formal"]["problems"])
    status = 0
    if args.pie:
        if report["formal"]["ok"]:
            pie = run_pie()
            report["pie"] = pie
            problems.extend(pie.get("problems", []))
            if pie.get("busy"):
                status = 2
        else:
            report["pie"] = {"skipped": "formal_defaults 未达目标，先修正式默认表再跑 PIE"}
            status = 1
    elif not args.static_only:
        cdo = check_cdo("spawn-pacing-check")
        report["cdo"] = cdo
        problems.extend(cdo.get("problems", []))
        if cdo.get("busy"):
            status = 2
    if status == 0 and problems:
        status = 1
    report["ok"] = status == 0 and not problems
    report["status"] = "PASS" if report["ok"] else ("BUSY" if status == 2 else "FAIL")
    print("RESULT %s mode=%s problems=%d" % (report["status"], report["mode"], len(problems)), flush=True)
    for line in problems:
        print("PROBLEM " + line, flush=True)
    if args.evidence:
        path = Path(args.evidence)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("EVIDENCE %s" % path, flush=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
