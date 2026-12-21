# -*- coding: utf-8 -*-
"""验证门禁总入口（改完必须过）。

从仓库根目录：
  python Tools/verify_gate.py

默认流程：
  1) 静态：Tools/playcheck.py（不自动开停 PIE）
  2) PIE 烟测：Tools/verify_pie.py --short
  3) 短整局：Tools/sim_full_run.py --tag gate

适用条件（用户批准的 AGENTS「不要自动开停 PIE」例外）：
  - 编辑器已打开，官方 MCP 已在 http://127.0.0.1:8000/mcp 监听
    （控制台：ModelContextProtocol.StartServer 8000）
  - IsPIERunning=False（用户没在试玩）。若为 True，立即非 0 退出，不抢局。
  - 测完恢复正式默认并 StopPIE（仅停止本脚本开的局）

MCP 探测：进入 PIE 与短整局之前先探 127.0.0.1:8000。探不通就跳过后两步并以 2 退出，
不启动子进程，因此不会覆写 Tools/out/verify_pie_report.txt 与
Tools/out/sim_full_run_gate_report.txt 这两份已入库的通过证据。

这不是用户验收。手感 / 镜头 / 美术仍归用户看。脚本绿 ≠ 验收通过。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent

sys.path.insert(0, str(TOOLS))

from formal_defaults import (  # noqa: E402
    BOSS_HP_WIRING,
    BOSS_TIMELINE_IMPLEMENTED,
    CFG_ASSET,
    CFG_CDO,
    CHARGE_NODE_MARKERS,
    CHARGE_OWNER_ASSET,
    CHARGE_VARS,
    ELITE_CLASS,
    ENEMY_ALL_ASSETS,
    ENEMY_BASE_ASSET,
    ENEMY_BASE_CLASS,
    ENEMY_CDO_ZERO_PROPS,
    ENEMY_CDO_ZERO_PROPS_BY_ASSET,
    ENEMY_CLASSES,
    ENEMY_KINDS,
    FINALBOSS_CLASS,
    FORMAL_CFG,
    FORMAL_CLASS_CFG,
    FORMAL_WAVE,
    MIDBOSS_CLASS,
    MOVE_SPEED_FUNC,
    ORBIT_BLADE_PROPS,
    PAWN_CLASS,
    RETIRED_ENEMY_FLAGS,
    SPECIAL_ENEMY_ASSETS,
    WAVE_ASSET,
    WAVE_CDO,
    WEAPON_PARENTS,
    check_map,
)
from mcp_ue import (  # noqa: E402
    GateLock,
    MCP_URL,
    TS_ACTOR,
    TS_ASSET,
    TS_BP,
    TS_STATICMESH,
    TS_UMG,
    Mcp,
    McpError,
    get_props,
    is_dirty,
    mcp_endpoint,
    probe_mcp,
    ref_path,
    resolve_enemy_classes,
    unwrap,
)


BASE_SPEED_CALL_TYPE = "BigFish|Run|GetEnemyMoveSpeed"


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


EVIDENCE_FILES = (
    TOOLS / "out" / "verify_pie_report.txt",
    TOOLS / "out" / "sim_full_run_gate_report.txt",
)
# 上面两份固定名报告是 2026-12-12 之前的历史证据，已冻结不再覆盖；
# 现行 verify_pie / sim_full_run 写带时间戳的新文件，门禁不触碰历史报告。

CONTENT = ROOT / "Content"
ASSET_SUFFIXES = {".uasset", ".umap"}
# BP_GameConfig 字节可变（短局写入与还原会重存），但正式值必须全部等于 formal_defaults.FORMAL_CFG，见 config_formal_check。
DRIFT_WHITELIST = {"Content/Game/Data/BP_GameConfig.uasset"}


def snapshot_assets() -> dict[str, tuple[str, int]]:
    import hashlib

    out: dict[str, tuple[str, int]] = {}
    if not CONTENT.is_dir():
        return out
    for path in CONTENT.rglob("*"):
        if path.suffix.lower() not in ASSET_SUFFIXES or not path.is_file():
            continue
        data = path.read_bytes()
        out[path.relative_to(ROOT).as_posix()] = (hashlib.sha256(data).hexdigest(), len(data))
    return out


def asset_drift(before: dict[str, tuple[str, int]], after: dict[str, tuple[str, int]]) -> list[str]:
    problems: list[str] = []
    for name in sorted(set(before) | set(after)):
        if name in DRIFT_WHITELIST:
            continue
        old = before.get(name)
        new = after.get(name)
        if old == new:
            continue
        if old is None:
            problems.append("资产被新增：%s %s %d 字节" % (name, new[0][:12], new[1]))
        elif new is None:
            problems.append("资产被删除：%s 原 %s %d 字节" % (name, old[0][:12], old[1]))
        else:
            problems.append(
                "资产被改动：%s %s→%s %d→%d 字节" % (name, old[0][:12], new[0][:12], old[1], new[1])
            )
    return problems


def config_formal_check() -> list[str]:
    problems: list[str] = []
    try:
        mcp = Mcp(client_name="verify-gate-config-check")
        mcp.initialize()
    except McpError as exc:
        return ["GameConfig 正式值核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    cfg = get_props(mcp, {"refPath": CFG_CDO}, list(FORMAL_CFG.keys()))
    for key in FORMAL_CFG:
        if key not in cfg:
            problems.append("GameConfig 字段读不到：%s，判 FAIL（不回退默认）" % key)
    _ok, bad = check_map(cfg, FORMAL_CFG, "GameConfig")
    for line in bad:
        problems.append("GameConfig 正式值不符：" + line + "（短局临时值未还原）")
    wave = get_props(mcp, {"refPath": WAVE_CDO}, list(FORMAL_WAVE.keys()))
    for key in FORMAL_WAVE:
        if key not in wave:
            problems.append("WaveSpawner 字段读不到：%s，判 FAIL（不回退默认）" % key)
    _ok_w, bad_w = check_map(wave, FORMAL_WAVE, "WaveSpawner")
    for line in bad_w:
        problems.append("WaveSpawner 正式值不符：" + line)
    if is_dirty(mcp, CFG_ASSET):
        problems.append("BP_GameConfig 未保存或状态未知，正式值未确认落盘，判 FAIL")
    return problems


CFG_BP = CFG_ASSET + "." + CFG_ASSET.rsplit("/", 1)[-1]


def config_member_names() -> set[str]:
    return set(FORMAL_CFG) | set(FORMAL_CLASS_CFG)


def config_member_check() -> list[str]:
    try:
        mcp = Mcp(client_name="verify-gate-member-check")
        mcp.initialize()
    except McpError as exc:
        return ["GameConfig 成员集合核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    try:
        names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": CFG_BP}}, 120))
    except McpError as exc:
        return ["GameConfig 成员集合读不到，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    names = [n if isinstance(n, str) else str(n.get("name", "")) for n in names or []]
    members = config_member_names()
    problems: list[str] = []
    for name in sorted(set(names) - members):
        problems.append("GameConfig 多出成员 %s，formal_defaults 里没有（同步 formal_defaults 或删掉该成员）" % name)
    for name in sorted(members - set(names)):
        problems.append("GameConfig 缺少成员 %s（formal_defaults 要求它存在）" % name)
    print(
        "MEMBERS GameConfig=%d FORMAL_CFG=%d FORMAL_CLASS_CFG=%d 多=%d 少=%d"
        % (len(names), len(FORMAL_CFG), len(FORMAL_CLASS_CFG), len(set(names) - members), len(members - set(names))),
        flush=True,
    )
    return problems


WAVE_BP = WAVE_ASSET + "." + WAVE_ASSET.rsplit("/", 1)[-1]


def enemy_tree_check() -> list[str]:
    problems: list[str] = []
    for asset in [ENEMY_BASE_ASSET] + [cls.rsplit(".", 1)[0] for cls in ENEMY_CLASSES]:
        rel = "Content" + asset.split("/Game", 1)[1] + ".uasset"
        if not (ROOT / rel).is_file():
            problems.append("敌人类资产不存在盘上：%s" % rel)
    try:
        mcp = Mcp(client_name="verify-gate-enemy-tree")
        mcp.initialize()
    except McpError as exc:
        return problems + ["敌人类树核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    base_problems = 0
    for kind, cls in zip(ENEMY_KINDS, ENEMY_CLASSES):
        asset = cls.rsplit(".", 1)[0]
        short = asset.rsplit("/", 1)[-1]
        bp = asset + "." + short
        try:
            parent = unwrap(mcp.call(TS_BP, "get_parent", {"blueprint": {"refPath": bp}}, 60))
        except McpError as exc:
            problems.append("父类读不到：%s（%s）" % (short, str(exc)[:120]))
            base_problems += 1
            parent = None
        got = parent.get("refPath") if isinstance(parent, dict) else str(parent or "")
        if parent is not None and got != ENEMY_BASE_CLASS:
            problems.append("%s 父类=%s，应为 %s" % (short, got or "(读不到)", ENEMY_BASE_CLASS))
        cdo = asset + ".Default__" + cls.rsplit(".", 1)[-1]
        try:
            props = get_props(mcp, {"refPath": cdo}, ["EnemyKind"])
        except McpError as exc:
            problems.append("%s CDO 读不到（%s）" % (short, str(exc)[:120]))
            continue
        want = float(ENEMY_KINDS.index(kind) + 1)
        have = props.get("EnemyKind")
        ok_kind = isinstance(have, (int, float)) and abs(float(have) - want) < 1e-6
        if not ok_kind:
            problems.append("%s CDO EnemyKind=%s，应为 %s" % (short, have, want))
    wave_classes = resolve_enemy_classes(mcp, WAVE_CDO)
    if wave_classes != ENEMY_CLASSES:
        problems.append("刷怪器三软类=%s，应为 %s" % (wave_classes, ENEMY_CLASSES))
    try:
        names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": WAVE_BP}}, 120))
    except McpError as exc:
        problems.append("刷怪器成员集合读不到，判 FAIL（读不到不兜底）：%s" % str(exc)[:120])
        names = []
    names = [n if isinstance(n, str) else str(n.get("name", "")) for n in names or []]
    need = (
        set(FORMAL_WAVE)
        | {"EnemyClass" + kind for kind in ENEMY_KINDS}
        | {"EnemyWeight" + kind for kind in ENEMY_KINDS}
    )
    for name in sorted(need - set(names)):
        problems.append("刷怪器缺少成员 %s（三类软类、三权重、五档刷怪参数必须都在）" % name)
    print(
        "ENEMY_TREE 子类=%d 刷怪器成员=%d 需要=%d 问题=%d"
        % (len(ENEMY_CLASSES), len(names), len(need), len(problems)),
        flush=True,
    )
    return problems


def enemy_cdo_zero_check() -> list[str]:
    problems: list[str] = []
    try:
        mcp = Mcp(client_name="verify-gate-enemy-cdo")
        mcp.initialize()
    except McpError as exc:
        return ["敌人 CDO 数值核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    checked = 0
    field_count = 0
    for asset in ENEMY_ALL_ASSETS:
        short = asset.rsplit("/", 1)[-1]
        fields = tuple(ENEMY_CDO_ZERO_PROPS) + tuple(ENEMY_CDO_ZERO_PROPS_BY_ASSET.get(asset, ()))
        props = get_props(mcp, {"refPath": asset + ".Default__" + short + "_C"}, list(fields))
        if not props:
            problems.append("%s CDO 读不到，判 FAIL（读不到不兜底）" % short)
            continue
        checked += 1
        field_count = max(field_count, len(fields))
        for name in fields:
            if name not in props:
                problems.append("%s CDO 缺字段 %s" % (short, name))
                continue
            have = props[name]
            try:
                val = float(have)
            except (TypeError, ValueError):
                problems.append("%s CDO %s=%r 不是数值" % (short, name, have))
                continue
            if abs(val) > 1e-6:
                problems.append("%s CDO %s=%s，玩法数值必须从 BP_GameConfig 读" % (short, name, have))
    print(
        "ENEMY_CDO 资产=%d 每资产字段=%d 问题=%d" % (checked, field_count, len(problems)),
        flush=True,
    )
    return problems


def _bp_graph_names(mcp, bp: str) -> list[str]:
    graphs = unwrap(mcp.call(TS_BP, "list_graphs", {"blueprint": {"refPath": bp}}, 300)) or []
    out = []
    for g in graphs:
        ref = str(g.get("refPath", "")) if isinstance(g, dict) else str(g)
        if ref:
            out.append(ref.rsplit(":", 1)[-1])
    return out


def _graph_infos(mcp, bp: str, graph: str) -> list[dict]:
    nodes = unwrap(
        mcp.call(
            TS_BP,
            "find_nodes",
            {"graph": {"refPath": bp + ":" + graph}, "title": "", "entry_points_only": False},
            300,
        )
    ) or []
    refs = []
    for n in nodes:
        ref = str(n.get("refPath", "")) if isinstance(n, dict) else str(n)
        if ref:
            refs.append(ref)
    if not refs:
        return []
    infos = unwrap(mcp.call(TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900)) or []
    return [i for i in infos if isinstance(i, dict)]



WAVE_CHAIN_REQUIRED = ("|SetCurrentInterval", "|SetCurrentBatch", "|SetCurrentCap", "|SetTotalSpawned", "|SetSpawnTimer")
EXEC_PIN_TYPES = ("执行", "Exec")
LEGACY_WAVE_TOKENS = ("|SetWavesSpawned", "|SetTimeUntilNextWave", "|SetLastWaveCount", "AddEventSpawnWave")
VALID_GUARD_TOKENS = ("IsValidSoftClassReference", "IsValidClass", "|IsValid", "|有效")


def _is_spawn_actor(tid) -> bool:
    return "SpawnActor" in str(tid or "")


def _is_valid_guard(by_ref, ref) -> bool:
    tid = str((by_ref.get(_pin_source(by_ref, ref, "Condition")) or {}).get("type_id") or "")
    return any(tok in tid for tok in VALID_GUARD_TOKENS)


def _reaches(by_ref, edges, starts, pred) -> bool:
    seen = set()
    queue = list(starts)
    while queue:
        cur = queue.pop()
        if cur in seen:
            continue
        seen.add(cur)
        if pred((by_ref.get(cur) or {}).get("type_id")):
            return True
        for _name, tgt in edges.get(cur, []):
            queue.append(tgt)
    return False


def weapon_tree_check() -> list[str]:
    problems: list[str] = []
    for asset in sorted(WEAPON_PARENTS):
        rel = "Content" + asset.split("/Game", 1)[1] + ".uasset"
        if not (ROOT / rel).is_file():
            problems.append("武器资产不存在盘上：%s" % rel)
    try:
        mcp = Mcp(client_name="verify-gate-weapon-tree")
        mcp.initialize()
    except McpError as exc:
        return problems + ["武器类树核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    for asset in sorted(WEAPON_PARENTS):
        want = WEAPON_PARENTS[asset]
        short = asset.rsplit("/", 1)[-1]
        bp = asset + "." + short
        try:
            parent = unwrap(mcp.call(TS_BP, "get_parent", {"blueprint": {"refPath": bp}}, 60))
        except McpError as exc:
            problems.append("父类读不到：%s（%s）" % (short, str(exc)[:120]))
            continue
        got = parent.get("refPath") if isinstance(parent, dict) else str(parent or "")
        if got != want:
            problems.append("%s 父类=%s，应为 %s" % (short, got or "(读不到)", want))
    pawn_asset = PAWN_CLASS.rsplit(".", 1)[0]
    pawn = pawn_asset + "." + pawn_asset.rsplit("/", 1)[-1]
    try:
        graphs = _bp_graph_names(mcp, pawn)
    except McpError as exc:
        return problems + ["玩家图列表读不到，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    want_nodes = (("TryApplyRunInit", "ApplyRunLoadout"), ("EventGraph", "MaxWalkSpeed"))
    for graph, needle in want_nodes:
        if graph not in graphs:
            problems.append("玩家蓝图缺图 %s（武器加载/移速写入的挂点）" % graph)
            continue
        try:
            infos = _graph_infos(mcp, pawn, graph)
        except McpError as exc:
            problems.append("%s 节点读不到（%s）" % (graph, str(exc)[:120]))
            continue
        if not any(needle in str(i.get("type_id", "")) for i in infos):
            problems.append("%s 里没有含 %s 的节点（调用被删了）" % (graph, needle))
    print(
        "WEAPON_TREE 资产=%d 父类核对=%d 玩家图=%d 问题=%d"
        % (len(WEAPON_PARENTS), len(WEAPON_PARENTS), len(graphs), len(problems)),
        flush=True,
    )
    return problems


def spawn_cap_check(by_ref) -> list[str]:
    problems: list[str] = []
    cap_cmp = ""
    for ref, info in by_ref.items():
        src = ""
        for pin in info.get("input_pins") or []:
            if pin.get("name") != "B":
                continue
            for conn in pin.get("connected_pins") or []:
                src = str((conn.get("node") or {}).get("refPath", ""))
        tid = str((by_ref.get(src) or {}).get("type_id") or "")
        if tid.endswith("|GetCurrentCap"):
            cap_cmp = ref
    if not cap_cmp:
        return ["刷怪器上限判据里找不到取 CurrentCap 的比较节点（上限失效）"]
    tid = str((by_ref.get(cap_cmp) or {}).get("type_id") or "")
    if "<" not in tid:
        problems.append("刷怪器上限判据 %s 不是小于比较（%s）" % (cap_cmp.rsplit(".", 1)[-1], tid))
    left = _pin_source(by_ref, cap_cmp, "A")
    left_tid = str((by_ref.get(left) or {}).get("type_id") or "")
    if "+" not in left_tid:
        return problems + ["刷怪器上限判据左侧不是存活数加批次（%s）" % (left_tid or "空")]
    batch = _pin_source(by_ref, left, "B")
    if not str((by_ref.get(batch) or {}).get("type_id") or "").endswith("|GetCurrentBatch"):
        problems.append("刷怪器上限判据的加数不是 CurrentBatch（%s）" % (str((by_ref.get(batch) or {}).get("type_id") or "空")))
    lengths = 0
    seen = set()
    stack = [_pin_source(by_ref, left, "A")]
    while stack:
        cur = stack.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        cur_tid = str((by_ref.get(cur) or {}).get("type_id") or "")
        if "Length" in cur_tid:
            lengths += 1
            continue
        for pin in (by_ref.get(cur) or {}).get("input_pins") or []:
            for conn in pin.get("connected_pins") or []:
                stack.append(str((conn.get("node") or {}).get("refPath", "")))
    if lengths != len(ENEMY_KINDS):
        problems.append("刷怪器上限判据的存活数由 %d 个 Length 组成，应为 %d" % (lengths, len(ENEMY_KINDS)))
    print(
        "SPAWN_CAP 判据=%s 存活链 Length=%d" % (cap_cmp.rsplit(".", 1)[-1], lengths),
        flush=True,
    )
    return problems


def wave_chain_check(mcp, wave_infos) -> list[str]:
    problems: list[str] = []
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in wave_infos}
    edges = {}
    start = ""
    for ref, info in by_ref.items():
        tid = str(info.get("type_id") or "")
        if "SpawnBatch" in tid and ("AddEvent" in tid or "Custom" in tid):
            start = ref
        for pin in info.get("output_pins") or []:
            if str(pin.get("type_id") or "") not in EXEC_PIN_TYPES:
                continue
            for conn in pin.get("connected_pins") or []:
                tgt = str((conn.get("node") or {}).get("refPath", ""))
                if tgt:
                    edges.setdefault(ref, []).append((str(pin.get("name") or ""), tgt))
    if not start:
        return ["BP_WaveSpawner:EventGraph 找不到 SpawnBatch 自定义事件入口"]
    seen = {start}
    queue = [start]
    while queue:
        cur = queue.pop()
        for _name, tgt in edges.get(cur, []):
            if tgt not in seen:
                seen.add(tgt)
                queue.append(tgt)
    reached = {str(by_ref[r].get("type_id") or "") for r in seen if r in by_ref}
    for want in WAVE_CHAIN_REQUIRED:
        if not any(t.endswith(want) for t in reached):
            problems.append("刷怪器 SpawnBatch 链执行不到 %s（链断）" % want.lstrip("|"))
    if not any(_is_spawn_actor(t) for t in reached):
        problems.append("刷怪器 SpawnBatch 链执行不到生成节点（SpawnActorFromClass）")
    problems.extend(spawn_cap_check(by_ref))
    for ref in sorted(seen):
        info = by_ref.get(ref)
        if not info:
            continue
        tid = str(info.get("type_id") or "")
        if not (tid.endswith("|分支") or tid.endswith("|Branch")):
            continue
        outs = {
            str(p.get("name") or ""): list(p.get("connected_pins") or [])
            for p in info.get("output_pins") or []
            if str(p.get("type_id") or "") in EXEC_PIN_TYPES
        }
        for branch in ("then", "else"):
            if outs.get(branch):
                continue
            if branch == "else" and _is_valid_guard(by_ref, ref):
                continue
            problems.append(
                "刷怪器刷怪链分支 %s 的 %s 空着（后续刷怪整段被跳过）"
                % (ref.rsplit(".", 1)[-1], branch)
            )
        if _is_valid_guard(by_ref, ref):
            thens = [str((c.get("node") or {}).get("refPath", "")) for c in outs.get("then") or []]
            if not _reaches(by_ref, edges, thens, _is_spawn_actor):
                problems.append(
                    "刷怪器守卫分支 %s 的 then 走不到生成节点" % ref.rsplit(".", 1)[-1]
                )
    for ref, info in by_ref.items():
        tid = str(info.get("type_id") or "")
        for token in LEGACY_WAVE_TOKENS:
            if tid.endswith(token):
                problems.append("刷怪器还留着旧波次节点 %s（%s）" % (token.lstrip("|"), ref.rsplit(".", 1)[-1]))
    return problems


def _pin_source(by_ref, ref, pin_name):
    info = by_ref.get(ref) or {}
    for pin in info.get("input_pins") or []:
        if pin.get("name") != pin_name:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                return src
        return ""
    return ""


def _pin_type(by_ref, ref, pin_name):
    src = _pin_source(by_ref, ref, pin_name)
    if not src:
        return ""
    return str((by_ref.get(src) or {}).get("type_id") or "")


def _downstream_types(by_ref, ref):
    types = set()
    for pin in (by_ref.get(ref) or {}).get("output_pins") or []:
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            types.add(str((by_ref.get(src) or {}).get("type_id") or ""))
    return types


RETURN_NODE_TIDS = ("返回节点", "ReturnNode")


def _tail(tid) -> str:
    return str(tid or "").rsplit("|", 1)[-1]


def _pin_ref_index(by_ref, ref, pin_name):
    info = by_ref.get(ref) or {}
    for pin in info.get("input_pins") or []:
        if pin.get("name") != pin_name:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                return src, conn.get("index_id")
        return "", None
    return "", None


def _member_of(by_ref, src, index_id):
    for pin in (by_ref.get(src) or {}).get("output_pins") or []:
        if (pin.get("pin_id") or {}).get("index_id") == index_id:
            return str(pin.get("name") or "")
    return ""


def _upstream_facts(by_ref, ref, index_id=None, depth=4):
    tails, members = set(), set()
    seen = set()
    stack = [(ref, index_id, 0)]
    while stack:
        cur, idx, lvl = stack.pop()
        if not cur or (cur, idx) in seen or lvl > depth:
            continue
        seen.add((cur, idx))
        info = by_ref.get(cur) or {}
        tid = str(info.get("type_id") or "")
        tails.add(_tail(tid))
        if "GetClassDefaults" in tid and idx is not None:
            members.add(_member_of(by_ref, cur, idx))
        for pin in info.get("input_pins") or []:
            for conn in pin.get("connected_pins") or []:
                stack.append((str((conn.get("node") or {}).get("refPath", "")), conn.get("index_id"), lvl + 1))
    return tails, members


BOSS_TIME_SLOTS = (
    (ELITE_CLASS, "精英", "", ()),
    (MIDBOSS_CLASS, "中途头目", "MidBossSpawnTime", ("GetbMidBossSpawned",)),
    (FINALBOSS_CLASS, "最终头目", "FinalBossSpawnTime", ("GetbGptSpawned",)),
)
BOSS_CFG_FIELDS = (
    "EliteSpawnStartTime",
    "EliteSpawnIntervalTime",
    "EliteSpawnTotal",
    "MidBossSpawnTime",
    "FinalBossSpawnTime",
)
RUN_END_TOKENS = ("EndRun", "GetRunDuration")


def _is_branch(info) -> bool:
    return _tail((info or {}).get("type_id")) in ("分支", "Branch")


def boss_timeline_check(mcp, wave_infos) -> list[str]:
    problems: list[str] = []
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in wave_infos}
    if not by_ref:
        return ["BP_WaveSpawner:EventGraph 读不到节点，头目时间轴判据无法核对（读不到不兜底）"]
    spawn_refs = [r for r, i in by_ref.items() if _is_spawn_actor(i.get("type_id"))]
    boss_gates: dict[str, str] = {}
    for cls, label, field, flags in BOSS_TIME_SLOTS:
        nodes = [
            r
            for r in spawn_refs
            if any(p.get("name") == "Class" and p.get("value") == cls for p in (by_ref[r].get("input_pins") or []))
        ]
        if not nodes:
            problems.append("刷怪器没有%s生成节点（Class=%s）" % (label, cls.rsplit("/", 1)[-1]))
            continue
        ref = nodes[0]
        if not _pin_source(by_ref, ref, "SpawnTransform"):
            problems.append("%s生成节点 SpawnTransform 没接（出生点无来源）" % label)
        gate = _pin_source(by_ref, ref, "execute")
        if not _is_branch(by_ref.get(gate)):
            problems.append(
                "%s生成节点的执行前置不是分支（%s），出场时间条件无法成立"
                % (label, gate.rsplit(".", 1)[-1] if gate else "空")
            )
            continue
        boss_gates[ref] = gate
        cond_ref, cond_idx = _pin_ref_index(by_ref, gate, "Condition")
        tails, members = _upstream_facts(by_ref, cond_ref, cond_idx)
        if "GetElapsed" not in tails:
            problems.append("%s出场条件没读 |GetElapsed（不按对局时间）" % label)
        if field and field not in members:
            problems.append("%s出场条件没读 BP_GameConfig.%s（时间写死或另有来源）" % (label, field))
        if not any(tok in t for t in tails for tok in ("<", ">")):
            problems.append("%s出场条件没有比较运算" % label)
        for flag in flags:
            if flag not in tails:
                problems.append("%s出场条件没读 |%s（会重复生成）" % (label, flag))
        if label == "精英":
            for term in ("GetEliteSpawned", "GetEliteNextTime"):
                if term not in tails:
                    problems.append("精英出场条件没读 |%s" % term)
            if "EliteSpawnTotal" not in members:
                problems.append("精英出场条件没读 BP_GameConfig.EliteSpawnTotal（只数不看上限）")
        marker = {"中途头目": "SetbMidBossSpawned", "最终头目": "SetbGptSpawned"}.get(label)
        if marker:
            marks = [r for r, i in by_ref.items() if _tail(i.get("type_id")) == marker]
            if not marks:
                problems.append("%s生成后没有置位 %s（会重复生成）" % (label, marker))
            else:
                exec_src = _pin_source(by_ref, marks[0], "execute")
                if _tail((by_ref.get(exec_src) or {}).get("type_id")) != _tail(by_ref[ref].get("type_id")):
                    problems.append("%s的 %s 没接在生成节点之后" % (label, marker))
    seed_ok = incr_ok = counter_ok = elite_step_ok = False
    for ref, info in by_ref.items():
        tail = _tail(info.get("type_id"))
        if tail == "SetEliteNextTime":
            src, idx = _pin_ref_index(by_ref, ref, "EliteNextTime")
            tails, members = _upstream_facts(by_ref, src, idx, 3)
            if "EliteSpawnStartTime" in members:
                seed_ok = True
            if "EliteSpawnIntervalTime" in members and "GetEliteNextTime" in tails and any("+" in t for t in tails):
                incr_ok = True
        elif tail == "SetEliteSpawned":
            src, idx = _pin_ref_index(by_ref, ref, "EliteSpawned")
            tails, _members = _upstream_facts(by_ref, src, idx, 3)
            if "GetEliteSpawned" in tails and any("+" in t for t in tails):
                counter_ok = True
            exec_src = _pin_source(by_ref, ref, "execute")
            if _is_spawn_actor((by_ref.get(exec_src) or {}).get("type_id")):
                elite_step_ok = True
    if not seed_ok:
        problems.append("EliteNextTime 没有按 BP_GameConfig.EliteSpawnStartTime 播种（首只精英时间不可调）")
    if not incr_ok:
        problems.append("EliteNextTime 没有按 BP_GameConfig.EliteSpawnIntervalTime 递增（间隔不可调）")
    if not counter_ok:
        problems.append("EliteSpawned 没有自增（GetEliteSpawned+1）")
    if not elite_step_ok:
        problems.append("EliteSpawned 自增没接在精英生成之后（计数与出场脱节）")
    stop_gate = False
    for ref, info in by_ref.items():
        if not _is_branch(info) or ref in boss_gates.values():
            continue
        cond_ref, cond_idx = _pin_ref_index(by_ref, ref, "Condition")
        tails, _members = _upstream_facts(by_ref, cond_ref, cond_idx)
        if "GetbGptSpawned" in tails and "NOTBoolean" in tails:
            stop_gate = True
    if not stop_gate:
        problems.append("最终头目出场后普通刷怪没有闸门（条件里缺 NOT |GetbGptSpawned）")
    for ref, info in by_ref.items():
        tid = str(info.get("type_id") or "")
        hit = [tok for tok in RUN_END_TOKENS if tok in tid]
        if hit:
            problems.append("刷怪器图里出现 %s（结束条件只能由 BP_GameMode 判定）" % hit[0])
    try:
        cfg = get_props(mcp, {"refPath": CFG_CDO}, list(BOSS_CFG_FIELDS)) or {}
    except McpError as exc:
        cfg = {}
        problems.append("BP_GameConfig 时间轴字段读不到：%s" % str(exc)[:120])
    missing = [n for n in BOSS_CFG_FIELDS if n not in cfg]
    if missing:
        problems.append("BP_GameConfig 缺时间轴字段：%s" % "、".join(missing))
    elif cfg:
        start = float(cfg["EliteSpawnStartTime"])
        interval = float(cfg["EliteSpawnIntervalTime"])
        total = float(cfg["EliteSpawnTotal"])
        mid = float(cfg["MidBossSpawnTime"])
        final = float(cfg["FinalBossSpawnTime"])
        if start <= 0:
            problems.append("BP_GameConfig.EliteSpawnStartTime=%s，应大于 0" % start)
        if interval <= 0:
            problems.append("BP_GameConfig.EliteSpawnIntervalTime=%s，应大于 0" % interval)
        if total < 1:
            problems.append("BP_GameConfig.EliteSpawnTotal=%s，至少 1 只" % total)
        if not start < mid < final:
            problems.append(
                "时间轴顺序错：精英 %s / 中途头目 %s / 最终头目 %s，应严格递增" % (start, mid, final)
            )
    print("BOSS_TIMELINE 生成节点=%d 停刷闸门=%s 问题=%d" % (len(spawn_refs), stop_gate, len(problems)), flush=True)
    return problems


def charge_wiring_check(mcp) -> list[str]:
    grok = CHARGE_OWNER_ASSET + "." + CHARGE_OWNER_ASSET.rsplit("/", 1)[-1]
    label = "BP_Enemy_Grok:" + MOVE_SPEED_FUNC
    try:
        infos = _graph_infos(mcp, grok, MOVE_SPEED_FUNC)
    except McpError as exc:
        return ["%s 节点读不到：%s" % (label, str(exc)[:120])]
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
    if not by_ref:
        return ["%s 读不到节点，冲锋判据无法核对（读不到不兜底）" % label]
    problems: list[str] = []
    sel = ""
    for ref, info in by_ref.items():
        if _tail(info.get("type_id")) != "SelectFloat":
            continue
        if _pin_type(by_ref, ref, "A") == "|GetChargeSpeed":
            sel = ref
            break
    if not sel:
        return ["%s 找不到 A←|GetChargeSpeed 的 SelectFloat（精英冲锋速度源断）" % label]
    if _pin_type(by_ref, sel, "B") != "|GetMoveSpeed":
        problems.append("BP_Enemy_Grok 冲锋 SelectFloat 的 B 没接 |GetMoveSpeed（窗口外该走基速）")
    pick_type = _pin_type(by_ref, sel, "bPickA")
    if _tail(pick_type) != "InRange(Float)":
        problems.append(
            "BP_Enemy_Grok 冲锋 SelectFloat 的 bPickA 接的是 %s，应接 InRange(Float)（窗口判据）"
            % (pick_type or "空")
        )
        return problems
    rng = _pin_source(by_ref, sel, "bPickA")
    if _pin_type(by_ref, rng, "Max") != "|GetChargeDuration":
        problems.append("BP_Enemy_Grok 冲锋 InRange 的 Max 没接 |GetChargeDuration")
    if _tail(_pin_type(by_ref, rng, "Value")) != "%(Float)":
        problems.append("BP_Enemy_Grok 冲锋 InRange 的 Value 没接 %(Float)")
        return problems
    mod = _pin_source(by_ref, rng, "Value")
    if _pin_type(by_ref, mod, "A") != "Actor|GetGameTimeSinceCreation":
        problems.append("BP_Enemy_Grok 冲锋 %(Float) 的 A 没接 Actor|GetGameTimeSinceCreation（节拍源）")
    if _pin_type(by_ref, mod, "B") != "|GetChargeCooldown":
        got = _pin_source(by_ref, mod, "B")
        problems.append(
            "BP_Enemy_Grok 冲锋 %(Float) 的 B 接的是 %s，应接 |GetChargeCooldown"
            % (got.rsplit(".", 1)[-1] if got else "空")
        )
    if not any(_tail(t) in RETURN_NODE_TIDS for t in _downstream_types(by_ref, sel)):
        problems.append("BP_Enemy_Grok:%s 的 SelectFloat 输出没接返回节点（冲锋速度没出口）" % MOVE_SPEED_FUNC)
    return problems


def base_charge_free_check(mcp, eb, base_names, eb_types, eb_infos) -> list[str]:
    problems: list[str] = []
    for name in CHARGE_VARS:
        if name in base_names:
            problems.append("BP_EnemyBase 还有冲锋变量 %s（冲锋归精英子类）" % name)
    for name in RETIRED_ENEMY_FLAGS:
        if name in base_names:
            problems.append("BP_EnemyBase 还有身份标记 %s（身份由类决定，不靠标记）" % name)
    for marker in CHARGE_NODE_MARKERS:
        if any(marker in t for t in eb_types):
            problems.append("BP_EnemyBase:EventGraph 还有 %s（冲锋节点回流基类）" % marker)
    if any(_tail(t) == "MapRangeClamped" for t in eb_types):
        problems.append("BP_EnemyBase:EventGraph 还有 MapRangeClamped（接近带变连续减速，杂兵就不匀速）")
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in eb_infos}
    if any(str(info.get("type_id") or "") == "|" + MOVE_SPEED_FUNC for info in eb_infos):
        problems.append(
            "BP_EnemyBase:EventGraph 直接调自己的 %s（蓝图纯函数编译期绑基类，子类覆盖不生效）"
            % MOVE_SPEED_FUNC
        )
    callers = [
        ref
        for ref, info in by_ref.items()
        if str(info.get("type_id") or "") == BASE_SPEED_CALL_TYPE
    ]
    if not callers:
        problems.append(
            "BP_EnemyBase:EventGraph 没有走 C++ 取速节点 %s（位移吃不到子类覆盖的速度）"
            % BASE_SPEED_CALL_TYPE
        )
    elif not any(_tail(t) == "float*float" for ref in callers
                 for t in _downstream_types(by_ref, ref)):
        problems.append(
            "BP_EnemyBase:EventGraph 的 %s 输出没进 float*float（速度乘 dt 断）" % BASE_SPEED_CALL_TYPE
        )
    try:
        finfos = _graph_infos(mcp, eb, MOVE_SPEED_FUNC)
    except McpError as exc:
        problems.append("BP_EnemyBase:%s 节点读不到：%s" % (MOVE_SPEED_FUNC, str(exc)[:120]))
        return problems
    fby = {str(i.get("node", {}).get("refPath", "")): i for i in finfos}
    if not fby:
        problems.append("BP_EnemyBase:%s 读不到节点，基速判据无法核对（读不到不兜底）" % MOVE_SPEED_FUNC)
        return problems
    ftypes = {str(i.get("type_id") or "") for i in finfos}
    for marker in CHARGE_NODE_MARKERS:
        if any(marker in t for t in ftypes):
            problems.append("BP_EnemyBase:%s 里出现 %s（冲锋回流基类）" % (MOVE_SPEED_FUNC, marker))
    results = [r for r, i in fby.items() if _tail(i.get("type_id")) in RETURN_NODE_TIDS]
    if not results:
        problems.append("BP_EnemyBase:%s 没有返回节点" % MOVE_SPEED_FUNC)
    elif _pin_type(fby, results[0], "ReturnValue") != "|GetMoveSpeed":
        got = _pin_type(fby, results[0], "ReturnValue")
        problems.append(
            "BP_EnemyBase:%s 的返回值接的是 %s，应接 |GetMoveSpeed（基类不许自带冲锋）"
            % (MOVE_SPEED_FUNC, got or "空")
        )
    return problems


BOSS_CALLBACK_CALLS = (
    ("NotifyGLMSpawned", "ShowBossHP", ("HideBossHP",)),
    ("NotifyGLMHealth", "UpdateBossHP", ("HideBossHP",)),
    ("NotifyGLMDefeated", "HideBossHP", ("ShowBossHP", "UpdateBossHP")),
    ("NotifyGPTSpawned", "ShowBossHP", ("HideBossHP",)),
    ("NotifyGPTHealth", "UpdateBossHP", ("HideBossHP",)),
    ("NotifyGPTDefeated", None, ("ShowBossHP", "UpdateBossHP")),
)


def boss_hp_chain_check(mcp) -> list[str]:
    problems: list[str] = []
    gm = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    gm_var = BOSS_HP_WIRING["gm_var"]
    for graph, call, forbidden in BOSS_CALLBACK_CALLS:
        try:
            infos = _graph_infos(mcp, gm, graph)
        except McpError as exc:
            problems.append("BP_GameMode:%s 节点读不到：%s" % (graph, str(exc)[:120]))
            continue
        types = {str(i.get("type_id") or "") for i in infos}
        if call is None:
            if not any(t.endswith("|EndRun") for t in types):
                problems.append("BP_GameMode:%s 里没有调用 EndRun（通关结算断）" % graph)
            by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
            won_ok = False
            for ref, info in by_ref.items():
                if not str(info.get("type_id") or "").endswith("|EndRun"):
                    continue
                for pin in info.get("input_pins") or []:
                    if pin.get("name") == "bWon" and str(pin.get("value")).lower() == "true":
                        won_ok = True
            if not won_ok:
                problems.append("BP_GameMode:%s 的 EndRun bWon 不是 true（会判负）" % graph)
            continue
        if not any(t.endswith("|" + call) for t in types):
            problems.append("BP_GameMode:%s 里没有调用 %s（头目血条回调断）" % (graph, call))
            continue
        for bad in forbidden:
            if any(t.endswith("|" + bad) for t in types):
                problems.append("BP_GameMode:%s 里夹了 %s（该图只做 %s）" % (graph, bad, call))
        if call == "HideBossHP":
            continue
        by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
        view_ok = False
        for ref, info in by_ref.items():
            if not str(info.get("type_id") or "").endswith("|" + call):
                continue
            src = _pin_source(by_ref, ref, "View")
            if src and str((by_ref.get(src) or {}).get("type_id") or "") == "|Get" + gm_var:
                view_ok = True
        if not view_ok:
            problems.append("BP_GameMode:%s 的 %s 没接 View←|Get%s" % (graph, call, gm_var))
    try:
        uf_infos = _graph_infos(mcp, "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "HideBossHP")
    except McpError as exc:
        problems.append("AC_UIFlow:HideBossHP 节点读不到：%s" % str(exc)[:120])
        uf_infos = []
    vis = ""
    for info in uf_infos:
        if str(info.get("type_id") or "").endswith("|SetVisibility"):
            for pin in info.get("input_pins") or []:
                if pin.get("name") == "InVisibility":
                    vis = str(pin.get("value") or "")
    if vis not in ("Hidden", "Collapsed"):
        problems.append("AC_UIFlow:HideBossHP 的 SetVisibility 是 %r，血条会残留" % vis)
    return problems


def special_enemy_check() -> list[str]:
    problems: list[str] = []
    want_assets = [a for a, _k, _f, _o in SPECIAL_ENEMY_ASSETS] + [BOSS_HP_WIRING["widget_asset"]]
    for asset in want_assets:
        rel = "Content" + asset.split("/Game", 1)[1] + ".uasset"
        if not (ROOT / rel).is_file():
            problems.append("资产不存在盘上：%s" % rel)
    try:
        mcp = Mcp(client_name="verify-gate-special-enemy")
        mcp.initialize()
    except McpError as exc:
        return problems + ["精英/头目核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    for asset, kind, on_flags, off_flags in SPECIAL_ENEMY_ASSETS:
        short = asset.rsplit("/", 1)[-1]
        cdo = asset + ".Default__" + short + "_C"
        fields = ["EnemyKind"] + list(on_flags) + list(off_flags)
        props = get_props(mcp, {"refPath": cdo}, fields)
        if not props:
            problems.append("%s CDO 读不到，判 FAIL（读不到不兜底）" % short)
            continue
        for name in fields:
            if name not in props:
                problems.append("%s CDO 缺字段 %s" % (short, name))
        value = props.get("EnemyKind")
        if not (isinstance(value, (int, float)) and abs(float(value) - kind) < 1e-6):
            problems.append("%s CDO EnemyKind=%s，应为 %d" % (short, value, kind))
        for name in on_flags:
            if not props.get(name):
                problems.append("%s CDO %s=%r，应为 True" % (short, name, props.get(name)))
        for name in off_flags:
            if props.get(name):
                problems.append("%s CDO %s=%r，应为 False（标记互斥）" % (short, name, props.get(name)))

    eb = ENEMY_BASE_ASSET + "." + ENEMY_BASE_ASSET.rsplit("/", 1)[-1]
    try:
        base_names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": eb}}, 120)) or []
    except McpError as exc:
        problems.append("BP_EnemyBase 成员集合读不到：%s" % str(exc)[:120])
        base_names = []
    base_names = [n if isinstance(n, str) else str(n.get("name", "")) for n in base_names]
    grok_bp = CHARGE_OWNER_ASSET + "." + CHARGE_OWNER_ASSET.rsplit("/", 1)[-1]
    try:
        grok_names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": grok_bp}}, 120)) or []
    except McpError as exc:
        problems.append("BP_Enemy_Grok 成员集合读不到：%s" % str(exc)[:120])
        grok_names = []
    grok_names = [n if isinstance(n, str) else str(n.get("name", "")) for n in grok_names]
    for name in CHARGE_VARS:
        if name not in grok_names:
            problems.append("BP_Enemy_Grok 缺变量 %s（冲锋是精英子类的招式）" % name)

    graph_calls = (
        ("EventGraph", ("NotifyGLMSpawned", "NotifyGPTSpawned")),
        ("TakeHit", ("NotifyGLMHealth", "NotifyGLMDefeated", "NotifyGPTHealth", "NotifyGPTDefeated")),
    )
    eb_types: set[str] = set()
    eb_infos: list[dict] = []
    for graph, calls in graph_calls:
        try:
            infos = _graph_infos(mcp, eb, graph)
        except McpError as exc:
            problems.append("BP_EnemyBase:%s 节点读不到：%s" % (graph, str(exc)[:120]))
            continue
        types = {str(i.get("type_id") or "") for i in infos}
        if graph == "EventGraph":
            eb_types = types
            eb_infos = infos
        for call in calls:
            if not any(t.endswith("|" + call) for t in types):
                problems.append("BP_EnemyBase:%s 缺 %s 调用" % (graph, call))
    problems.extend(base_charge_free_check(mcp, eb, base_names, eb_types, eb_infos))
    problems.extend(charge_wiring_check(mcp))
    problems.extend(boss_hp_chain_check(mcp))

    wave_bp = WAVE_ASSET + "." + WAVE_ASSET.rsplit("/", 1)[-1]
    try:
        wave_infos = _graph_infos(mcp, wave_bp, "EventGraph")
    except McpError as exc:
        wave_infos = []
        problems.append("BP_WaveSpawner:EventGraph 节点读不到：%s" % str(exc)[:120])
    spawn_classes: set[str] = set()
    for info in wave_infos:
        for pin in info.get("input_pins") or []:
            if pin.get("name") == "Class":
                val = pin.get("value")
                if isinstance(val, str) and val:
                    spawn_classes.add(val)
    for want in (ELITE_CLASS, MIDBOSS_CLASS, FINALBOSS_CLASS):
        if not BOSS_TIMELINE_IMPLEMENTED:
            print(
                "PENDING T2: 刷怪器头目出场节点（票 #40），本轮跳过 Class=%s 检查" % want.rsplit(".", 1)[-1],
                flush=True,
            )
            continue
        if want not in spawn_classes:
            problems.append("刷怪器 EventGraph 没有 Class=%s 的生成节点" % want)
    problems.extend(wave_chain_check(mcp, wave_infos))
    problems.extend(boss_timeline_check(mcp, wave_infos))

    wiring = (
        ("/Game/Game/Core/BP_GameMode.BP_GameMode", BOSS_HP_WIRING["gm_var"], BOSS_HP_WIRING["gm_graphs"]),
        ("/Game/Game/UI/AC_UIFlow.AC_UIFlow", BOSS_HP_WIRING["uiflow_var"], BOSS_HP_WIRING["uiflow_graphs"]),
    )
    for bp, var, graphs in wiring:
        label = bp.rsplit("/", 1)[-1].split(".")[-1]
        try:
            names = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": bp}}, 120)) or []
        except McpError as exc:
            problems.append("%s 成员集合读不到：%s" % (label, str(exc)[:120]))
            names = []
        names = [n if isinstance(n, str) else str(n.get("name", "")) for n in names]
        if var not in names:
            problems.append("%s 缺变量 %s（头目血条接线）" % (label, var))
        try:
            gnames = _bp_graph_names(mcp, bp)
        except McpError as exc:
            problems.append("%s 函数图列表读不到：%s" % (label, str(exc)[:120]))
            gnames = []
        for graph in graphs:
            if graph not in gnames:
                problems.append("%s 缺函数图 %s（头目血条接线）" % (label, graph))

    print(
        "SPECIAL_ENEMY 资产=%d CDO=%d 刷怪生成类=%d 问题=%d"
        % (len(want_assets), len(SPECIAL_ENEMY_ASSETS), len(spawn_classes), len(problems)),
        flush=True,
    )
    return problems


def changed_uassets() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except OSError as exc:
        print("CHANGED git status 跑不了：%s" % exc, flush=True)
        return []
    paths: list[str] = []
    for line in (out.stdout or "").splitlines():
        if len(line) < 4:
            continue
        status, rel = line[:2], line[3:].strip().strip('"')
        if "D" in status:
            continue
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip().strip('"')
        rel = rel.replace("\\", "/")
        if rel.startswith("Content/") and rel.lower().endswith(".uasset"):
            paths.append(rel)
    return sorted(set(paths))


def changed_blueprint_check() -> tuple[list[str], int]:
    rels = changed_uassets()
    print("CHANGED uasset %d 个：%s" % (len(rels), " ".join(rels) if rels else "(无)"), flush=True)
    if not rels:
        return [], 0
    try:
        mcp = Mcp(client_name="verify-gate-compile-check")
        mcp.initialize()
    except McpError as exc:
        return ["改动蓝图编译校验连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]], 0
    problems: list[str] = []
    checked = 0
    for rel in rels:
        ref = "/Game/" + rel[len("Content/") : -len(".uasset")]
        bp = ref + "." + ref.rsplit("/", 1)[-1]
        try:
            mcp.call(TS_BP, "list_graphs", {"blueprint": {"refPath": bp}}, 120)
        except McpError as exc:
            print("SKIP %s 不是蓝图（list_graphs 失败：%s）" % (rel, str(exc)[:100]), flush=True)
            continue
        checked += 1
        try:
            mcp.call(TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp}, "warnings_as_errors": False}, 300)
            print("PASS 编译改动蓝图 %s" % rel, flush=True)
        except McpError as exc:
            problems.append("改动蓝图编译失败 %s：%s" % (rel, str(exc)[:240]))
    return problems, checked


FOLD_TYPE = "BigFish|Run|FoldHeadStartBonus"
FOLD_ADD_SOURCES = (
    ("UpgradeMaxHealthAdd", "SetMaxHealth"),
    ("UpgradeRunDamageBonus", "SetRunDamageBonus"),
    ("UpgradeMoveSpeedAdd", "SetMoveSpeedRef"),
)
GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"


def _pin_conn(by_ref, ref, pin_name):
    info = by_ref.get(ref) or {}
    for pin in info.get("input_pins") or []:
        if pin.get("name") != pin_name:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                return conn.get("index_id"), src
        return None
    return None


def _pin_name_by_index(by_ref, ref, index_id):
    if index_id is None:
        return ""
    for pin in (by_ref.get(ref) or {}).get("output_pins") or []:
        pid = pin.get("pin_id") or {}
        got = pid.get("index_id", pin.get("index_id"))
        if got == index_id and str(pid.get("direction") or "") in ("", "EGPD_Output"):
            return str(pin.get("name") or "")
    return ""


def _is_class_default(tid) -> bool:
    tid = str(tid or "")
    return tid == "类|获取类默认" or tid.endswith("|GetClassDefaults")


def _upstream_chain(by_ref, ref, depth=0, seen=None):
    seen = seen if seen is not None else set()
    if ref in seen or depth > 6:
        return []
    seen.add(ref)
    info = by_ref.get(ref) or {}
    out = [(ref, str(info.get("type_id") or ""), None)]
    for pin in info.get("input_pins") or []:
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if not src:
                continue
            out.append((src, str((by_ref.get(src) or {}).get("type_id") or ""), conn.get("index_id")))
            out.extend(_upstream_chain(by_ref, src, depth + 1, seen))
    return out


def head_start_fold_check(mcp) -> list[str]:
    try:
        infos = _graph_infos(mcp, GM_BP, "TryStartRun")
    except McpError as exc:
        return ["BP_GameMode:TryStartRun 节点读不到，先机折入判据无法核对（读不到不兜底）：%s" % str(exc)[:160]]
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
    folds = [i for i in infos if str(i.get("type_id") or "") == FOLD_TYPE]
    if len(folds) != len(FOLD_ADD_SOURCES):
        return [
            "BP_GameMode:TryStartRun 的 FoldHeadStartBonus 节点 %d 个，应为 %d 个（生命/伤害/移速各一）"
            % (len(folds), len(FOLD_ADD_SOURCES))
        ]
    problems: list[str] = []
    seen = set()
    for info in folds:
        ref = str(info.get("node", {}).get("refPath", ""))
        short = ref.rsplit(".", 1)[-1]
        conn = _pin_conn(by_ref, ref, "AddPerLevel")
        if not conn:
            problems.append("%s 的 AddPerLevel 没接（先机每级加量无来源）" % short)
            continue
        add_idx, add_node = conn
        if not _is_class_default((by_ref.get(add_node) or {}).get("type_id")):
            problems.append("%s 的 AddPerLevel 来源不是 GameConfig 类默认" % short)
            continue
        add_name = _pin_name_by_index(by_ref, add_node, add_idx)
        expect = dict(FOLD_ADD_SOURCES).get(add_name)
        if expect is None:
            problems.append(
                "%s 的 AddPerLevel 接在 GameConfig.%s，不在先机三项内" % (short, add_name or add_idx)
            )
            continue
        seen.add(add_name)
        if not _pin_source(by_ref, ref, "Value"):
            problems.append("%s 的 Value 没接（原有开局算式断了）" % short)
        if expect == "SetMoveSpeedRef":
            chain = _upstream_chain(by_ref, ref)
            if any(t.endswith("|GetMoveSpeedRef") for _r, t, _i in chain):
                problems.append(
                    "%s 的 Value 基数读 pawn 自身 MoveSpeedRef，同一角色重复 TryStartRun 会叠加（须取 GameConfig.PlayerMoveSpeed）"
                    % short
                )
            if not any(
                _is_class_default(t) and _pin_name_by_index(by_ref, r, i) == "PlayerMoveSpeed"
                for r, t, i in chain
            ):
                problems.append("%s 的 Value 基数没有取 GameConfig.PlayerMoveSpeed" % short)
        if not _pin_type(by_ref, ref, "HeadStartLevel").endswith("|GetHeadStartLv"):
            problems.append("%s 的 HeadStartLevel 没接 GI.SaveRef.HeadStartLv" % short)
        downs = []
        for pin in info.get("output_pins") or []:
            for link in pin.get("connected_pins") or []:
                down = str((link.get("node") or {}).get("refPath", ""))
                if down:
                    downs.append(str((by_ref.get(down) or {}).get("type_id") or ""))
        if not any(d.endswith("|" + expect) for d in downs):
            names = "/".join(d.rsplit("|", 1)[-1] for d in downs if d) or "空"
            problems.append("%s 的返回值没接到 %s（下游 %s）" % (short, expect, names))
    if seen and len(seen) != len(FOLD_ADD_SOURCES):
        problems.append("先机三项加量引脚不齐：只接上 %s" % "/".join(sorted(seen)))
    print(
        "FOLD 节点=%d 加量引脚=%s"
        % (len(folds), "/".join(sorted(seen)) if seen else "无"),
        flush=True,
    )
    return problems


MM_BP = "/Game/Game/UI/WBP_MainMenu.WBP_MainMenu"
UIFLOW_BP = "/Game/Game/UI/AC_UIFlow.AC_UIFlow"
WEAPON_MENU_WIDGETS = ("BtnWeaponMissile", "BtnWeaponBlade", "TxtWeapon")
WEAPON_MENU_CHOICES = (
    ("AddEvent|OnClicked(BtnWeaponMissile)", "0"),
    ("AddEvent|OnClicked(BtnWeaponBlade)", "1"),
)


def _pin_value(by_ref, ref, pin_name):
    for pin in (by_ref.get(ref) or {}).get("input_pins") or []:
        if pin.get("name") == pin_name:
            return str(pin.get("value") or "")
    return ""


def _pin_downstream(by_ref, ref, pin_name):
    out = []
    for pin in (by_ref.get(ref) or {}).get("output_pins") or []:
        if pin.get("name") != pin_name:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                out.append(src)
    return out


def _exec_upstream_refs(by_ref, ref, depth=0, seen=None):
    seen = seen if seen is not None else set()
    if ref in seen or depth > 8:
        return []
    seen.add(ref)
    out = [ref]
    for pin in (by_ref.get(ref) or {}).get("input_pins") or []:
        if str(pin.get("type_id") or "") not in EXEC_PIN_TYPES:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                out.extend(_exec_upstream_refs(by_ref, src, depth + 1, seen))
    return out


def _exec_upstream_events(by_ref, ref):
    out = []
    for r in _exec_upstream_refs(by_ref, ref):
        tid = str((by_ref.get(r) or {}).get("type_id") or "")
        if tid.startswith("AddEvent|"):
            out.append(tid)
    return sorted(set(out))


def weapon_choice_check(mcp) -> list[str]:
    problems: list[str] = []
    try:
        widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": MM_BP}}, 200)) or {}
    except McpError as exc:
        return ["主菜单控件树读不到，武器二选一无法核对（读不到不兜底）：%s" % str(exc)[:160]]
    names = [str(w.get("widgetName") or "") for w in widgets.get("widgets") or []]
    for want in WEAPON_MENU_WIDGETS:
        if want not in names:
            problems.append("主菜单缺控件 %s（武器二选一的按钮/回显）" % want)

    try:
        ev_infos = _graph_infos(mcp, MM_BP, "EventGraph")
    except McpError as exc:
        return problems + ["主菜单事件图读不到（%s）" % str(exc)[:160]]
    by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in ev_infos}
    expect_by_event = dict(WEAPON_MENU_CHOICES)
    chooses = [i for i in ev_infos if str(i.get("type_id") or "").endswith("|RequestChooseWeapon")]
    if len(chooses) != len(WEAPON_MENU_CHOICES):
        problems.append(
            "主菜单 RequestChooseWeapon 节点 %d 个，应为 %d 个（导弹/镰刀各一）" % (len(chooses), len(WEAPON_MENU_CHOICES))
        )
    for info in chooses:
        ref = str(info["node"]["refPath"])
        short = ref.rsplit(".", 1)[-1]
        value = _pin_value(by_ref, ref, "WeaponId")
        events = _exec_upstream_events(by_ref, ref)
        if len(events) != 1:
            problems.append(
                "%s 的 exec 上游事件 %d 个（%s），应恰好 1 个" % (short, len(events), "/".join(events) or "无")
            )
            continue
        expect = expect_by_event.get(events[0])
        if expect is None:
            problems.append("%s 的入口事件是 %s，不在武器两按钮内" % (short, events[0]))
            continue
        if value != expect:
            problems.append("%s 的 WeaponId=%s，应为 %s（%s）" % (short, value or "空", expect, events[0]))
        downs = _pin_downstream(by_ref, ref, "then")
        if not any(str((by_ref.get(d) or {}).get("type_id") or "").endswith("|RequestRefreshMenu") for d in downs):
            problems.append("%s 之后没接 RequestRefreshMenu（选完不回刷菜单）" % short)

    starts = [i for i in ev_infos if str(i.get("type_id") or "").endswith("|RequestStartRun")]
    if len(starts) != 1:
        problems.append("主菜单 RequestStartRun 节点 %d 个，应为 1 个（只有开始按钮进对局）" % len(starts))
    for info in starts:
        events = _exec_upstream_events(by_ref, str(info["node"]["refPath"]))
        if events != ["AddEvent|OnClicked(BtnStart)"]:
            problems.append(
                "RequestStartRun 的 exec 上游事件 %s，应只有 AddEvent|OnClicked(BtnStart)"
                % ("/".join(events) or "无")
            )

    try:
        flow_infos = _graph_infos(mcp, UIFLOW_BP, "RequestChooseWeapon")
    except McpError as exc:
        flow_infos = []
        problems.append("AC_UIFlow:RequestChooseWeapon 节点读不到（%s）" % str(exc)[:120])
    if flow_infos and not any("SetStartWeaponId" in str(i.get("type_id") or "") for i in flow_infos):
        problems.append("AC_UIFlow:RequestChooseWeapon 没写 StartWeaponId（选了没落 GI）")

    try:
        level_infos = _graph_infos(mcp, GM_BP, "BeginLevelUp")
    except McpError as exc:
        level_infos = []
        problems.append("BP_GameMode:BeginLevelUp 节点读不到（%s）" % str(exc)[:120])
    level_types = [str(i.get("type_id") or "") for i in level_infos]
    for want in ("|GetWeaponDamageUpgradeStep", "|GetWeaponDamageUpgradeLevel"):
        if not any(t.endswith(want) for t in level_types):
            problems.append("BP_GameMode:BeginLevelUp 缺 %s（伤害升级没按武器分叉）" % want.lstrip("|"))
    if any("UpgradeRunDamageBonus" in t for t in level_types):
        problems.append("BP_GameMode:BeginLevelUp 仍直读 UpgradeRunDamageBonus（伤害升级没按武器分叉）")

    pawn_asset = PAWN_CLASS.rsplit(".", 1)[0]
    pawn_bp = pawn_asset + "." + pawn_asset.rsplit("/", 1)[-1]
    try:
        fire_infos = _graph_infos(mcp, pawn_bp, "FireOpeningShot")
    except McpError as exc:
        fire_infos = []
        problems.append("BP_PlayerCharacter:FireOpeningShot 节点读不到（%s）" % str(exc)[:120])
    fire_by = {str(i.get("node", {}).get("refPath", "")): i for i in fire_infos}
    if fire_infos and not any("UsesOpeningProjectile" in str(i.get("type_id") or "") for i in fire_infos):
        problems.append("FireOpeningShot 没有 UsesOpeningProjectile（选镰刀也不发导弹，门缺失）")
    spawns = [i for i in fire_infos if _is_spawn_actor(i.get("type_id"))]
    if fire_infos and not spawns:
        problems.append("FireOpeningShot 没有 SpawnActor 节点（开局导弹链路断了）")
    for info in spawns:
        chain = _exec_upstream_refs(fire_by, str(info["node"]["refPath"]))
        gated = False
        for r in chain:
            if "|Branch" not in str((fire_by.get(r) or {}).get("type_id") or ""):
                continue
            src = _pin_source(fire_by, r, "Condition")
            if src and "UsesOpeningProjectile" in str((fire_by.get(src) or {}).get("type_id") or ""):
                gated = True
                break
        if not gated:
            problems.append("FireOpeningShot 的 spawn 没被 UsesOpeningProjectile 分支挡住（选镰刀仍发导弹）")

    try:
        apply_infos = _graph_infos(mcp, MM_BP, "ApplyMenuView")
    except McpError as exc:
        apply_infos = []
        problems.append("主菜单 ApplyMenuView 节点读不到（%s）" % str(exc)[:120])
    apply_by = {str(i.get("node", {}).get("refPath", "")): i for i in apply_infos}
    if apply_infos:
        echo_ok = False
        for info in apply_infos:
            if not str(info.get("type_id") or "").endswith("|SetText(Text)"):
                continue
            ref = str(info["node"]["refPath"])
            self_src = _pin_source(apply_by, ref, "self")
            text_src = _pin_source(apply_by, ref, "InText")
            if not self_src or not text_src:
                continue
            if "|GetTxtWeapon" not in str((apply_by.get(self_src) or {}).get("type_id") or ""):
                continue
            if not str((apply_by.get(text_src) or {}).get("type_id") or "").endswith("|Select"):
                continue
            index_src = _pin_source(apply_by, text_src, "Index")
            if index_src and "|GetWeaponChoice" in str((apply_by.get(index_src) or {}).get("type_id") or ""):
                echo_ok = True
                break
        if not echo_ok:
            problems.append("ApplyMenuView 没把 GetWeaponChoice 回显到 TxtWeapon（选完看不到当前武器）")

    print(
        "WEAPON_CHOICE 控件=%d 二选一节点=%d 开始节点=%d 问题=%d"
        % (len(names), len(chooses), len(starts), len(problems)),
        flush=True,
    )
    return problems


def quality_card_check(mcp) -> list[str]:
    problems: list[str] = []
    try:
        level_infos = _graph_infos(mcp, GM_BP, "BeginLevelUp")
    except McpError as exc:
        return ["BP_GameMode:BeginLevelUp 读不到，三选一质变卡无法核对（读不到不兜底）：%s" % str(exc)[:160]]
    level_types = [str(i.get("type_id") or "") for i in level_infos]
    if not any(t.endswith("|FillUpgradeOptions") for t in level_types):
        problems.append("BeginLevelUp 没调 FillUpgradeOptions（三选一卡池没接 C++ 抽卡）")
    for want in ("|GetWeaponDamageUpgradeStep", "|GetWeaponDamageUpgradeLevel"):
        if not any(t.endswith(want) for t in level_types):
            problems.append("BeginLevelUp 缺 %s（T3 按武器分伤害步长被破坏）" % want.lstrip("|"))
    if any("UpgradeRunDamageBonus" in t for t in level_types):
        problems.append("BeginLevelUp 仍直读 UpgradeRunDamageBonus（伤害升级没按武器分叉）")

    try:
        pick_infos = _graph_infos(mcp, GM_BP, "PickOption")
    except McpError as exc:
        pick_infos = []
        problems.append("BP_GameMode:PickOption 读不到（%s）" % str(exc)[:160])
    pick_types = [str(i.get("type_id") or "") for i in pick_infos]
    applies = sum(1 for t in pick_types if t.endswith("|ApplyUpgradeOption"))
    if pick_infos and applies != 3:
        problems.append("PickOption 的 ApplyUpgradeOption %d 个，应为 3 个（三张卡各一条应用链）" % applies)
    if any(t.endswith("|AddWeaponDamageUpgrade") for t in pick_types):
        problems.append("PickOption 仍直接 AddWeaponDamageUpgrade（绕过 ApplyUpgradeOption 统一入口）")

    pawn_asset = PAWN_CLASS.rsplit(".", 1)[0]
    pawn_bp = pawn_asset + "." + pawn_asset.rsplit("/", 1)[-1]
    try:
        fire_infos = _graph_infos(mcp, pawn_bp, "FireOpeningShot")
    except McpError as exc:
        fire_infos = []
        problems.append("BP_PlayerCharacter:FireOpeningShot 读不到（%s）" % str(exc)[:160])
    fire_by = {str(i.get("node", {}).get("refPath", "")): i for i in fire_infos}
    fire_types = [str(i.get("type_id") or "") for i in fire_infos]
    for want in ("|GetOpeningShotOffsets", "|GetOpeningShotDirection"):
        if fire_infos and not any(t.endswith(want) for t in fire_types):
            problems.append("FireOpeningShot 缺 %s（齐射角度没走 C++ 分角）" % want.lstrip("|"))
    spawns = [i for i in fire_infos if _is_spawn_actor(i.get("type_id"))]
    for info in spawns:
        ref = str(info["node"]["refPath"])
        loops = [
            r
            for r in _exec_upstream_refs(fire_by, ref)
            if "ForEachLoop" in str((fire_by.get(r) or {}).get("type_id") or "")
        ]
        if not loops:
            problems.append("%s 的 exec 上游没有 ForEachLoop（每发只出一颗，多重射击无效）" % ref.rsplit(".", 1)[-1])
            continue
        ok = False
        for r in loops:
            src = _pin_source(fire_by, r, "Array")
            if src and str((fire_by.get(src) or {}).get("type_id") or "").endswith("|GetOpeningShotOffsets"):
                ok = True
                break
        if not ok:
            problems.append("%s 的 ForEachLoop 数组来源不是 GetOpeningShotOffsets（齐射偏移没接上）" % ref.rsplit(".", 1)[-1])
    for info in fire_infos:
        if not str(info.get("type_id") or "").endswith("|MakeRotFromX"):
            continue
        ref = str(info["node"]["refPath"])
        src = _pin_source(fire_by, ref, "X")
        if not src or not str((fire_by.get(src) or {}).get("type_id") or "").endswith("|GetOpeningShotDirection"):
            problems.append("%s 的 X 方向不是 GetOpeningShotDirection（扩散角度没接上）" % ref.rsplit(".", 1)[-1])

    print(
        "QUALITY_CARD BeginLevelUp=%d PickOption=%d ApplyUpgradeOption=%d FireOpeningShot=%d spawn=%d 问题=%d"
        % (len(level_infos), len(pick_infos), applies, len(fire_infos), len(spawns), len(problems)),
        flush=True,
    )
    return problems


PROJ_BP = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile"
PROJ_CDO = "/Game/Game/Weapons/BP_OpeningProjectile.Default__BP_OpeningProjectile_C"
SKILL_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
T8_GM_VARS = ("RunShockwaveLevel", "RunShockwaveReadyTime", "RunSplitLevel", "RunBladeSpeedBonus", "RunBladeRadiusBonus")
T8_CPP_TOKENS = (
    "UpgradeWeightShockwave",
    "UpgradeWeightSplit",
    "UpgradeWeightBladeSpeed",
    "UpgradeWeightBladeRadius",
    "UpgradeWeightFireRate",
    "UpgradeWeightProjectileSpeed",
    "UpgradeWeightLifesteal",
    "UpgradeSplitCount",
    "UpgradeShockwaveCooldown",
    'WriteBoolField(Missile, TEXT("bCanSplit"), false)',
    "CardId == 8",
    "CardId == 9",
    "PlayerFireIntervalMin",
    "LifestealPerHitCap",
    "LifestealPerSecondCap",
    "GetRunFireInterval",
    "GetRunProjectileSpeed",
    "GetRunLifestealFraction",
    "DealPlayerDamage",
    "ApplyLifestealFromActualDamage",
)


def upgrade_skill_check(mcp) -> list[str]:
    problems: list[str] = []
    try:
        gm_vars = [str(v) for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": GM_BP}}, 200)) or [])]
    except McpError as exc:
        gm_vars = []
        problems.append("BP_GameMode 变量读不到，升级技能无法核对（读不到不兜底）：%s" % str(exc)[:160])
    for name in T8_GM_VARS:
        if gm_vars and name not in gm_vars:
            problems.append("BP_GameMode 缺变量 %s（升级技能的本局状态没地方存）" % name)

    pawn_asset = PAWN_CLASS.rsplit(".", 1)[0]
    pawn_bp = pawn_asset + "." + pawn_asset.rsplit("/", 1)[-1]
    try:
        tick_infos = _graph_infos(mcp, pawn_bp, "EventGraph")
    except McpError as exc:
        tick_infos = []
        problems.append("BP_PlayerCharacter:EventGraph 读不到（%s）" % str(exc)[:160])
    tick_by = {str(i.get("node", {}).get("refPath", "")): i for i in tick_infos}
    shock_refs = [ref for ref, info in tick_by.items() if _tail(info.get("type_id")) == "TryFireShockwave"]
    if tick_infos and not shock_refs:
        problems.append("BP_PlayerCharacter:EventGraph 没有 TryFireShockwave（冲击波不会释放）")
    for ref in shock_refs:
        if not any("EventTick" in e for e in _exec_upstream_events(tick_by, ref)):
            problems.append("%s 的 exec 上游不是 EventTick（冲击波没挂在每帧冷却链上）" % ref.rsplit(".", 1)[-1])

    try:
        proj_vars = [str(v) for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": PROJ_BP}}, 200)) or [])]
    except McpError as exc:
        proj_vars = []
        problems.append("BP_OpeningProjectile 变量读不到（%s）" % str(exc)[:160])
    if proj_vars and "bCanSplit" not in proj_vars:
        problems.append("BP_OpeningProjectile 缺 bool 变量 bCanSplit（C++ 分裂判断读不到）")
    try:
        cdo = get_props(mcp, {"refPath": PROJ_CDO}, ["bCanSplit"]) or {}
    except McpError as exc:
        cdo = {}
        problems.append("BP_OpeningProjectile CDO 读不到（%s）" % str(exc)[:160])
    if cdo and cdo.get("bCanSplit") is not True:
        problems.append("BP_OpeningProjectile CDO 的 bCanSplit 不是 True（主弹不分裂，子弹出不来）")

    try:
        proj_infos = _graph_infos(mcp, PROJ_BP, "EventGraph")
    except McpError as exc:
        proj_infos = []
        problems.append("BP_OpeningProjectile:EventGraph 读不到（%s）" % str(exc)[:160])
    proj_by = {str(i.get("node", {}).get("refPath", "")): i for i in proj_infos}
    split_refs = [ref for ref, info in proj_by.items() if _tail(info.get("type_id")) == "SpawnSplitMissiles"]
    if proj_infos and not split_refs:
        problems.append("BP_OpeningProjectile:EventGraph 没有 SpawnSplitMissiles（命中不分裂）")
    for ref in split_refs:
        short = ref.rsplit(".", 1)[-1]
        ups = [_tail((proj_by.get(r) or {}).get("type_id")) for r in _exec_upstream_refs(proj_by, ref)]
        if not any(name in ups for name in ("TakeHit", "DealPlayerDamage")):
            problems.append("%s 的 exec 上游没有 TakeHit/DealPlayerDamage（分裂没挂在命中之后）" % short)
        if not any(_tail((proj_by.get(r) or {}).get("type_id")) == "DestroyActor" for r in _pin_downstream(proj_by, ref, "then") + _pin_downstream(proj_by, ref, "ReturnValue")):
            problems.append("%s 下游没有 DestroyActor（命中后主弹不消失）" % short)
        src = _pin_source(proj_by, ref, "Source")
        if not src or _tail((proj_by.get(src) or {}).get("type_id")) not in ("Self-Reference", "Getareferencetoself"):
            problems.append("%s 的 Source 没接 Self（分裂拿不到自身当母弹）" % short)

    if SKILL_CPP.is_file():
        text = SKILL_CPP.read_text(encoding="utf-8", errors="replace")
        for token in T8_CPP_TOKENS:
            if token not in text:
                problems.append("C++ 卡池缺 %s（升级技能没进三选一或没按武器门控）" % token)
        if text.count("ApplyBladeOrbit(") < 3:
            problems.append("C++ ApplyBladeOrbit 调用不足 3 处（镰刀专属卡选中后没立即生效）")
    else:
        problems.append("找不到 %s，升级技能卡池无法核对" % SKILL_CPP)

    print(
        "UPGRADE_SKILL GM=%d EventTick=%d Split=%d self=%d 问题=%d"
        % (len(gm_vars), len(shock_refs), len(split_refs), len([r for r in split_refs if _pin_source(proj_by, r, "Source")]), len(problems)),
        flush=True,
    )
    return problems


HUD_VIEW_BP = "/Game/Game/Data/S_HUDView.S_HUDView"
HUD_WIDGET_BP = "/Game/Game/UI/WBP_HUD.WBP_HUD"
HUD_VIEW_FIELDS = ("AttackPower", "MoveSpeed")
HUD_LEGACY_TEXTS = ("TxtTime", "TxtLevel", "TxtXP", "TxtKills", "TxtRunGold")


def hud_stats_check(mcp) -> list[str]:
    problems: list[str] = []
    try:
        view_vars = [str(v) for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": HUD_VIEW_BP}}, 200)) or [])]
    except McpError as exc:
        view_vars = []
        problems.append("S_HUDView 变量读不到，HUD 数值无法核对（读不到不兜底）：%s" % str(exc)[:160])
    for name in HUD_VIEW_FIELDS:
        if view_vars and name not in view_vars:
            problems.append("S_HUDView 缺字段 %s（算好的数值没地方放）" % name)

    try:
        gm_infos = _graph_infos(mcp, GM_BP, "BuildHUDView")
    except McpError as exc:
        return problems + ["BP_GameMode:BuildHUDView 节点读不到，HUD 数值无法核对：%s" % str(exc)[:160]]
    gm_by = {str(i.get("node", {}).get("refPath", "")): i for i in gm_infos}
    if not gm_by:
        return problems + ["BP_GameMode:BuildHUDView 读不到节点，HUD 数值无法核对"]

    def g_tail(ref):
        return _tail((gm_by.get(ref) or {}).get("type_id"))

    def g_src(ref, pin_name):
        conn = _pin_conn(gm_by, ref, pin_name)
        if not conn:
            return "", "", ""
        index_id, src = conn
        return src, src, _pin_name_by_index(gm_by, src, index_id)

    def g_with(tid_tail):
        return [r for r in gm_by if g_tail(r) == tid_tail]

    select_refs = g_with("SelectFloat")
    if not select_refs:
        problems.append("BuildHUDView 没有 SelectFloat（攻击力没按武器二选一）")
    attack_sets = g_with("SetAttackPower")
    move_sets = g_with("SetMoveSpeed")
    if len(attack_sets) != 2:
        problems.append("BuildHUDView 的 SetAttackPower 不是 2 处（复用与新建两条分支各要一处，实际 %d）" % len(attack_sets))
    if len(move_sets) != 2:
        problems.append("BuildHUDView 的 SetMoveSpeed 不是 2 处（复用与新建两条分支各要一处，实际 %d）" % len(move_sets))

    add_expect = (
        ("A", "RunDamageBonus", "OpeningProjectileDamage", "导弹伤害"),
        ("B", "BladeDamageBonus", "OrbitBladeDamage", "镰刀伤害"),
    )
    for ref in select_refs:
        for slot, bonus_pin, base_pin, label in add_expect:
            _, add_ref, add_pin = g_src(ref, slot)
            if g_tail(add_ref) != "float+float":
                problems.append("SelectFloat.%s 不是两个 float 相加的结果（%s没折加成）" % (slot, label))
                continue
            if add_pin != "ReturnValue":
                problems.append("SelectFloat.%s 取的不是加法的 ReturnValue（%s来源不对）" % (slot, label))
            _, _, bonus_src_pin = g_src(add_ref, "A")
            if bonus_src_pin != bonus_pin:
                problems.append("%s 的加法 A 不是 %s（本局加成没折进去）" % (label, bonus_pin))
            _, base_ref, base_src_pin = g_src(add_ref, "B")
            if base_src_pin != base_pin:
                problems.append("%s 的加法 B 不是 %s（配置基础值没读进来）" % (label, base_pin))
            if not _is_class_default((gm_by.get(base_ref) or {}).get("type_id")):
                problems.append("%s 的基础值来源不是 GetClassDefaults（没从 BP_GameConfig 读）" % label)
        _, pick_ref, pick_pin = g_src(ref, "bPickA")
        if g_tail(pick_ref) != "UsesOpeningProjectile" or pick_pin != "ReturnValue":
            problems.append("SelectFloat.bPickA 不是 UsesOpeningProjectile 的返回值（选哪套伤害没跟武器走）")

    for ref in attack_sets:
        short = ref.rsplit(".", 1)[-1]
        _, src_ref, _ = g_src(ref, "AttackPower")
        if not src_ref or src_ref not in select_refs:
            problems.append("%s 的 AttackPower 不是 SelectFloat 的直接输出（攻击力没算加成）" % short)

    move_self = {}
    for ref in move_sets:
        self_short, _, _ = g_src(ref, "self")
        move_self[self_short] = ref
        _, value_ref, value_pin = g_src(ref, "MoveSpeed")
        if value_pin != "MoveSpeedRef":
            problems.append("%s 的 MoveSpeed 不是角色 MoveSpeedRef（移速没从配置读）" % ref.rsplit(".", 1)[-1])
            continue
        gself_pin = g_src(value_ref, "self")[2]
        if gself_pin != "PlayerCharacterRef":
            problems.append("%s 的 MoveSpeedRef 不是从 PlayerCharacterRef 取（移速没读角色当前值）" % ref.rsplit(".", 1)[-1])

    self_tails = sorted({g_tail(g_src(r, "self")[0]) for r in attack_sets})
    if attack_sets and (len(self_tails) != 2 or "GetHUDViewRef" not in self_tails):
        problems.append(
            "SetAttackPower 的 self 只覆盖 %s，复用(HUDViewRef)与新建(AddSHUDView 返回值)两条分支缺一条" % "/".join(self_tails)
        )
    for ref in attack_sets:
        short = ref.rsplit(".", 1)[-1]
        self_short, _, _ = g_src(ref, "self")
        if g_tail(g_src(ref, "execute")[1]) != "SetRunGold":
            problems.append("%s 的 exec 上游不是 SetRunGold（数值 set 没接在 HUD 同步链上）" % short)
        move_ref = move_self.get(self_short, "")
        if not move_ref:
            problems.append("%s 与 SetMoveSpeed 不是同一个视图对象（两条 set 落到不同 self）" % short)
            continue
        if move_ref not in _pin_downstream(gm_by, ref, "then"):
            problems.append("%s 的 then 没接 SetMoveSpeed（移到移速那步断了）" % short)
        seen = set()
        stack = [move_ref]
        reaches_return = False
        while stack and len(seen) < 32:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            if g_tail(cur) in RETURN_NODE_TIDS:
                reaches_return = True
                break
            for pin in (gm_by.get(cur) or {}).get("output_pins") or []:
                if str(pin.get("type_id") or "") not in ("Exec", "执行"):
                    continue
                for conn in pin.get("connected_pins") or []:
                    nxt = str((conn.get("node") or {}).get("refPath", ""))
                    if nxt:
                        stack.append(nxt)
        if not reaches_return:
            problems.append("%s 的 then 下游 exec 链没到返回节点（HUD 视图没交回调用方）" % short)

    try:
        w_infos = _graph_infos(mcp, HUD_WIDGET_BP, "ApplyHUDView")
    except McpError as exc:
        return problems + ["WBP_HUD:ApplyHUDView 节点读不到，控件赋值无法核对：%s" % str(exc)[:160]]
    w_by = {str(i.get("node", {}).get("refPath", "")): i for i in w_infos}
    if not w_by:
        return problems + ["WBP_HUD:ApplyHUDView 读不到节点，控件赋值无法核对"]

    def w_tail(ref):
        return _tail((w_by.get(ref) or {}).get("type_id"))

    def w_src(ref, pin_name):
        conn = _pin_conn(w_by, ref, pin_name)
        if not conn:
            return "", "", ""
        index_id, src = conn
        return src, src, _pin_name_by_index(w_by, src, index_id)

    settext = {}
    for ref in w_by:
        if w_tail(ref) != "SetText(Text)":
            continue
        settext.setdefault(w_src(ref, "self")[2], []).append(ref)

    for pin_name, field, label in (("TxtAttack", "AttackPower", "攻击力"), ("TxtSpeed", "MoveSpeed", "移速")):
        refs = settext.get(pin_name) or []
        if not refs:
            problems.append("ApplyHUDView 没有给 %s 赋值的 SetText（%s不上屏）" % (pin_name, label))
            continue
        for ref in refs:
            _, text_ref, _ = w_src(ref, "InText")
            if w_tail(text_ref) != "ToText(Float)":
                problems.append("%s 的文本不是 ToText(Float)（%s没按数值转文本）" % (pin_name, label))
                continue
            _, value_ref, value_pin = w_src(text_ref, "Value")
            if value_pin != field:
                problems.append("%s 的 ToText 取的不是 %s（%s没从视图数据读）" % (pin_name, field, label))
            if w_tail(value_ref) != "Get" + field:
                problems.append("%s 的数值来源不是视图字段 getter Get%s（控件自己拿数，违反 Apply 契约）" % (pin_name, field))
                continue
            if w_src(value_ref, "self")[2] != "View":
                problems.append("%s 的数值不是从 ApplyHUDView 的 View 参数取（控件自己拿数，违反 Apply 契约）" % pin_name)

    health_refs = settext.get("TxtHealth") or []
    if not health_refs:
        problems.append("ApplyHUDView 没有给 TxtHealth 赋值的 SetText（生命不上屏）")
    for ref in health_refs:
        _, text_ref, _ = w_src(ref, "InText")
        if w_tail(text_ref) != "FormatText":
            problems.append("TxtHealth 的文本不是 FormatText（生命没按 当前/上限 拼）")
            continue
        _, cur_ref, cur_pin = w_src(text_ref, "0")
        if w_tail(cur_ref) != "GetHealth" or cur_pin != "Health":
            problems.append("TxtHealth 的 FormatText 参数 0 不是 Health（当前生命没进来）")
        _, max_ref, max_pin = w_src(text_ref, "1")
        if w_tail(max_ref) != "GetMaxHealth" or max_pin != "MaxHealth":
            problems.append("TxtHealth 的 FormatText 参数 1 不是 MaxHealth（上限没进来）")

    for pin_name in HUD_LEGACY_TEXTS:
        refs = settext.get(pin_name) or []
        if not refs:
            problems.append("ApplyHUDView 不再给 %s 赋值（原有显示被删）" % pin_name)
            continue
        for ref in refs:
            ups = [_tail((w_by.get(r) or {}).get("type_id")) for r in _exec_upstream_refs(w_by, ref)]
            if not any(t == "IsValid" for t in ups):
                problems.append("%s 的 exec 上游没有 IsValid 守卫（赋值链断了）" % pin_name)

    print(
        "HUD_STATS view_vars=%d Select=%d Set=%d/%d Apply=%d 问题=%d"
        % (len(view_vars), len(select_refs), len(attack_sets), len(move_sets), len(settext), len(problems)),
        flush=True,
    )
    return problems


HITFX_ENEMY_BP = ENEMY_BASE_ASSET + "." + ENEMY_BASE_ASSET.rsplit("/", 1)[-1]
HITFX_BAR_BP = "/Game/Game/UI/BP_EnemyHPBar.BP_EnemyHPBar"
HITFX_TEXT_BP = "/Game/Game/UI/BP_DamageText.BP_DamageText"
HITFX_BAR_WIDGET = "/Game/Game/UI/WBP_EnemyHPBar.WBP_EnemyHPBar"
HITFX_TEXT_WIDGET = "/Game/Game/UI/WBP_DamageText.WBP_DamageText"
HITFX_FLASH_MATERIAL = "/Game/Game/Art/M_HitFlash.M_HitFlash"


def enemy_hitfx_check(mcp) -> list[str]:
    problems: list[str] = []

    def table(bp, graph):
        try:
            infos = _graph_infos(mcp, bp, graph)
        except McpError as exc:
            problems.append("%s:%s 节点读不到，受击反馈无法核对：%s" % (bp.rsplit("/", 1)[-1], graph, str(exc)[:120]))
            return {}
        out = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
        if not out:
            problems.append("%s:%s 读不到节点，受击反馈无法核对" % (bp.rsplit("/", 1)[-1], graph))
        return out

    def tail(by, ref):
        return _tail((by.get(ref) or {}).get("type_id"))

    def src(by, ref, pin):
        s, idx = _pin_ref_index(by, ref, pin)
        return s, tail(by, s), _member_of(by, s, idx)

    def with_tail(by, name):
        return [r for r in by if tail(by, r) == name]

    def facts(by, ref, pin):
        s, idx = _pin_ref_index(by, ref, pin)
        return _upstream_facts(by, s, idx)

    def not_guard(by, ref):
        for r in _exec_upstream_refs(by, ref):
            if tail(by, r) != "Branch":
                continue
            cond, ct, _ = src(by, r, "Condition")
            if ct != "NOTBoolean":
                return "Branch 条件不是 NOTBoolean（%s）" % (ct or "空")
            if src(by, cond, "A")[1] not in ("GetbAlways", "Setup"):
                return "NOTBoolean 取反的不是常显标记（%s）" % (src(by, cond, "A")[1] or "空")
            return ""
        return "外面没有 Branch 门控"

    hit_by = table(HITFX_ENEMY_BP, "TakeHit")
    hit_calls = with_tail(hit_by, "ShowEnemyHPBar")
    if hit_by and not hit_calls:
        problems.append("BP_EnemyBase:TakeHit 没调 ShowEnemyHPBar（受击不出血条/飘字/闪白）")
    for ref in hit_calls:
        ups = [tail(hit_by, r) for r in _exec_upstream_refs(hit_by, ref)]
        if "SetHealth" not in ups:
            problems.append("TakeHit 的 ShowEnemyHPBar 不在 SetHealth 之后（血条拿到旧血量）")
        _, st, sp = src(hit_by, ref, "Damage")
        if st != "TakeHit" or sp != "Damage":
            problems.append("TakeHit 的 ShowEnemyHPBar 伤害来源不是入口 Damage（飘字数值不对）")

    flash_by = table(HITFX_ENEMY_BP, "FlashBody")
    begin_calls = [r for r in flash_by if tail(flash_by, r) == "BeginEnemyHitFlash"]
    if flash_by and not begin_calls:
        problems.append("FlashBody 没调 BeginEnemyHitFlash（受击闪白不走硬上限状态机）")
    for ref in begin_calls:
        if not _exec_source(flash_by, ref):
            problems.append("FlashBody 的 BeginEnemyHitFlash 没接 exec（受击不触发闪白）")
    end_by = table(HITFX_ENEMY_BP, "FlashBodyEnd")
    end_calls = [r for r in end_by if tail(end_by, r) == "EndEnemyHitFlash"]
    if end_by and not end_calls:
        problems.append("FlashBodyEnd 没调 EndEnemyHitFlash（计时结束不恢复原材质）")
    for ref in end_calls:
        if not _exec_source(end_by, ref):
            problems.append("FlashBodyEnd 的 EndEnemyHitFlash 没接 exec（白闪不会收）")

    init_by = table(HITFX_ENEMY_BP, "InitEnemyData")
    if init_by and not with_tail(init_by, "SpawnActorBPEnemyHPBar"):
        problems.append("InitEnemyData 没 spawn BP_EnemyHPBar（敌人头上没有血条）")
    attach = with_tail(init_by, "AttachActorToActor")
    if init_by and not attach:
        problems.append("InitEnemyData 没把血条挂到敌人身上（血条不跟随）")
    for ref in attach:
        if src(init_by, ref, "ParentActor")[1] != "Self-Reference":
            problems.append("InitEnemyData 的挂接父对象不是敌人自己（血条不跟随）")
    setups = with_tail(init_by, "Setup")
    if init_by and not setups:
        problems.append("InitEnemyData 没调血条 Setup（精英/头目常显没传进去）")
    for ref in setups:
        _, st, _ = src(init_by, ref, "Always")
        if st != "integer>=integer":
            problems.append("血条 Setup 的 Always 不是 EnemyKind 阈值比较（%s）" % (st or "空"))
            continue
        if src(init_by, src(init_by, ref, "Always")[0], "A")[1] != "GetEnemyKind":
            problems.append("血条 Setup 的 Always 比较项不是 EnemyKind（精英/头目判错）")
    if init_by and not with_tail(init_by, "SetbBarReady"):
        problems.append("InitEnemyData 没置 bBarReady（血条就绪标记丢了）")
    if init_by and not with_tail(init_by, "InitEnemyChargeData"):
        problems.append("InitEnemyData 没调 InitEnemyChargeData（子类玩法初始化没有入口）")

    for asset in ENEMY_ALL_ASSETS:
        if asset == ENEMY_BASE_ASSET:
            continue
        name = asset.rsplit("/", 1)[-1]
        sub_bp = asset + "." + name
        try:
            funcs = unwrap(mcp.call(TS_BP, "list_functions", {"blueprint": {"refPath": sub_bp}}, 300)) or []
        except McpError as exc:
            problems.append("%s 函数列表读不到：%s" % (name, str(exc)[:100]))
            funcs = []
        if any(str(f.get("name")) == "InitEnemyData" for f in funcs if isinstance(f, dict)):
            problems.append("%s 覆盖了基类 InitEnemyData（血条段被顶掉，HPBarActor 不会建）" % name)
        try:
            events = _graph_infos(mcp, sub_bp, "EventGraph")
        except McpError as exc:
            problems.append("%s:EventGraph 读不到：%s" % (name, str(exc)[:100]))
            events = []
        for info in events:
            if _tail(info.get("type_id")) == "EventInitEnemyData":
                problems.append("%s 用 EventInitEnemyData 顶掉了基类 InitEnemyData（血条段不执行）" % name)

    charge_asset = CHARGE_OWNER_ASSET
    charge_name = charge_asset.rsplit("/", 1)[-1]
    try:
        charge_events = _graph_infos(mcp, charge_asset + "." + charge_name, "EventGraph")
    except McpError as exc:
        problems.append("%s:EventGraph 读不到：%s" % (charge_name, str(exc)[:100]))
        charge_events = []
    if not any(_tail(i.get("type_id")) == "EventInitEnemyChargeData" for i in charge_events):
        problems.append("%s 没实现 InitEnemyChargeData（冲锋参数读不到配置）" % charge_name)

    show_by = table(HITFX_ENEMY_BP, "ShowEnemyHPBar")
    spawns = [r for r in with_tail(show_by, "Show")]
    if show_by and not spawns:
        problems.append("ShowEnemyHPBar 没调 BP_DamageText:Show（不出伤害飘字）")
    for ref in spawns:
        if "SpawnActorBPDamageText" not in [tail(show_by, r) for r in _exec_upstream_refs(show_by, ref)]:
            problems.append("ShowEnemyHPBar 的 Show 不在飘字 spawn 之后（飘字没有对象）")
        _, st, sp = src(show_by, ref, "Amount")
        if st != "ShowEnemyHPBar" or sp != "Damage":
            problems.append("飘字数值不是入口 Damage（显示的不是这一下伤害）")
    bar_calls = with_tail(show_by, "ShowHPBar")
    if show_by and not bar_calls:
        problems.append("ShowEnemyHPBar 没调血条 ShowHPBar（血条不刷新）")
    for ref in bar_calls:
        ratio_ref, st, _ = src(show_by, ref, "Ratio")
        if st != "float/float":
            problems.append("ShowHPBar 的 Ratio 不是 Health/MaxHealth（血条比例不对）")
            continue
        if src(show_by, ratio_ref, "A")[1] != "GetHealth" or src(show_by, ratio_ref, "B")[1] != "GetMaxHealth":
            problems.append("ShowHPBar 的 Ratio 分子分母不是 Health/MaxHealth（血条比例不对）")
    if show_by and not with_tail(show_by, "FlashBody"):
        problems.append("ShowEnemyHPBar 没调 FlashBody（受击不闪白）")

    bar_by = table(HITFX_BAR_BP, "ShowHPBar")
    unhide = with_tail(bar_by, "SetActorHiddenInGame")
    if bar_by and not unhide:
        problems.append("BP_EnemyHPBar:ShowHPBar 没取消隐藏（打过的敌人血条不再出现）")
    for ref in unhide:
        if _pin_value(bar_by, ref, "bNewHidden") not in ("false", "False", ""):
            problems.append("BP_EnemyHPBar:ShowHPBar 的 SetActorHiddenInGame 传的是 true（越打越隐藏）")
    applies = with_tail(bar_by, "ApplyEnemyHPBarView")
    if bar_by and not applies:
        problems.append("BP_EnemyHPBar:ShowHPBar 没调 ApplyEnemyHPBarView（控件不更新）")
    for ref in applies:
        _, st, sp = src(bar_by, ref, "Ratio")
        if st != "ShowHPBar" or sp != "Ratio":
            problems.append("ApplyEnemyHPBarView 的 Ratio 不是函数入口参数（控件自己算派生值）")
    hide_timers = [r for r in with_tail(bar_by, "SetTimerbyFunctionName") if _pin_value(bar_by, r, "FunctionName") == "HideHPBar"]
    if bar_by and not hide_timers:
        problems.append("BP_EnemyHPBar:ShowHPBar 没起 HideHPBar 计时器（血条不会消失）")
    for ref in hide_timers:
        _, st, _ = src(bar_by, ref, "Time")
        if st != "GetEnemyHPBarShowTime":
            problems.append("血条消失计时不是 EnemyHPBarShowTime（%s）" % (st or "空"))
        bad = not_guard(bar_by, ref)
        if bad:
            problems.append("血条消失计时没按常显门控：%s（精英/头目的血条也会消失）" % bad)
    for ref in with_tail(bar_by, "SetbAlways"):
        _, st, sp = src(bar_by, ref, "bAlways")
        if st != "Setup" or sp != "Always":
            problems.append("BP_EnemyHPBar:Setup 没把 Always 写进 bAlways（常显判据丢了）")

    setup_by = table(HITFX_BAR_BP, "Setup")
    if setup_by and not with_tail(setup_by, "HideHPBar"):
        problems.append("BP_EnemyHPBar:Setup 没在非常显时先隐藏（一次血条会挂到打完）")
    hide_refs = with_tail(setup_by, "HideHPBar")
    for ref in hide_refs:
        bad = not_guard(setup_by, ref)
        if bad:
            problems.append("BP_EnemyHPBar:Setup 隐藏血条门控不对：%s" % bad)

    bar_ev_by = table(HITFX_BAR_BP, "EventGraph")
    ready_sets = with_tail(bar_ev_by, "SetEnemyHPBarShowTime")
    if bar_ev_by and not ready_sets:
        problems.append("BP_EnemyHPBar 没从配置读 EnemyHPBarShowTime（血条时长写死）")
    for ref in ready_sets:
        _, _, member = src(bar_ev_by, ref, "EnemyHPBarShowTime")
        if member != "EnemyHPBarShowTime":
            problems.append("BP_EnemyHPBar 的 EnemyHPBarShowTime 来源不是 BP_GameConfig（%s）" % (member or "空"))

    text_by = table(HITFX_TEXT_BP, "Show")
    text_applies = with_tail(text_by, "ApplyDamageTextView")
    if text_by and not text_applies:
        problems.append("BP_DamageText:Show 没调 ApplyDamageTextView（飘字不上屏）")
    for ref in text_applies:
        _, st, _ = src(text_by, ref, "Text")
        if st != "ToString(Text)":
            problems.append("飘字文本不是 Amount 转出来的（%s）" % (st or "空"))
    lives = with_tail(text_by, "SetLifeSpan")
    if text_by and not lives:
        problems.append("BP_DamageText:Show 没设寿命（飘字不散）")
    for ref in lives:
        _, st, _ = src(text_by, ref, "InLifespan")
        if st != "GetDamageTextLife":
            problems.append("飘字寿命不是 DamageTextLife 变量（%s）" % (st or "空"))
    text_ev_by = table(HITFX_TEXT_BP, "EventGraph")
    life_sets = with_tail(text_ev_by, "SetDamageTextLife")
    if text_ev_by and not life_sets:
        problems.append("BP_DamageText 没从配置读 DamageTextLife（飘字时长写死）")
    for ref in life_sets:
        _, _, member = src(text_ev_by, ref, "DamageTextLife")
        if member != "DamageTextLife":
            problems.append("BP_DamageText 的 DamageTextLife 来源不是 BP_GameConfig（%s）" % (member or "空"))

    bar_w_by = table(HITFX_BAR_WIDGET, "ApplyEnemyHPBarView")
    percents = with_tail(bar_w_by, "SetPercent")
    if bar_w_by and not percents:
        problems.append("WBP_EnemyHPBar:ApplyEnemyHPBarView 没设 BarHP 百分比（血条不变化）")
    for ref in percents:
        _, st, sp = src(bar_w_by, ref, "InPercent")
        if st != "ApplyEnemyHPBarView" or sp != "Ratio":
            problems.append("BarHP 百分比不是视图入参 Ratio（控件自己算派生值）")
    text_w_by = table(HITFX_TEXT_WIDGET, "ApplyDamageTextView")
    if text_w_by and not with_tail(text_w_by, "SetText(Text)"):
        problems.append("WBP_DamageText:ApplyDamageTextView 没设 TxtDamage 文本")
    for ref in with_tail(text_w_by, "SetText(Text)"):
        _, st, _ = src(text_w_by, ref, "InText")
        if st != "ToText(String)":
            problems.append("TxtDamage 文本不是入参 Text 转出来的（%s）" % (st or "空"))

    print(
        "HITFX TakeHit=%d 闪白=%d 血条=%d 飘字=%d 问题=%d"
        % (len(hit_calls), len(begin_calls), len(with_tail(bar_by, "ApplyEnemyHPBarView")), len(text_applies), len(problems)),
        flush=True,
    )
    return problems


HUNYUAN_PLACEHOLDER_MESH = (
    "/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7"
)
HUNYUAN_TARGETS = (
    ("/Game/Game/Enemies/BP_Enemy_Grok", "/Game/Game/Characters/Grok_Q"),
    ("/Game/Game/Enemies/BP_Enemy_GLM", "/Game/Game/Characters/GLM_Q"),
)
HUNYUAN_TEMPLATE_SUFFIX = ":Body_0_GEN_VARIABLE"
HUNYUAN_WORLD_HEIGHT = 180.0
HUNYUAN_HEIGHT_TOLERANCE = 2.0
HUNYUAN_MAX_LOD0_TRIS = 200000
HUNYUAN_MIN_LODS = 3
HUNYUAN_SOURCE_DIR = ROOT / "设计" / "美术" / "Q版AI娘" / "3D"


def hunyuan_model_check(mcp) -> list[str]:
    problems: list[str] = []
    pairs = 0

    def referencers(asset: str) -> list:
        try:
            got = mcp.call(TS_ASSET, "get_referencers", {"asset_path": asset}, 120)
        except McpError as exc:
            problems.append("%s 引用者读不到：%s" % (asset.rsplit("/", 1)[-1], str(exc)[:120]))
            return []
        return [ref_path(item) for item in got] if isinstance(got, list) else []

    def mesh_ref(mesh: str) -> dict:
        return {"refPath": mesh + "." + mesh.rsplit("/", 1)[-1]}

    blocked = referencers(HUNYUAN_PLACEHOLDER_MESH)
    for bp_asset, folder in HUNYUAN_TARGETS:
        short = bp_asset.rsplit("/", 1)[-1]
        folder_name = folder.rsplit("/", 1)[-1]
        mesh = folder + "/SM_" + folder_name
        mesh_name = mesh.rsplit("/", 1)[-1]

        if bp_asset in blocked:
            problems.append("%s 还引用占位模型 SM_GPT_Q_Bailong_V7（外观没换）" % short)
        if not (CONTENT / "Game" / "Characters" / folder_name / "README.md").is_file():
            problems.append("%s 目录缺 README.md" % folder_name)
        source = HUNYUAN_SOURCE_DIR / ("hunyuan_" + folder_name.lower() + "_web.glb")
        if not source.is_file() or source.stat().st_size <= 0:
            problems.append("%s 缺模型源文件 %s" % (folder_name, source.name))

        try:
            kept = bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": mesh}, 120)))
        except McpError as exc:
            kept = False
            problems.append("%s 存在性读不到：%s" % (mesh_name, str(exc)[:120]))
        if not kept:
            problems.append("%s 不存在（模型没导入或没保存）" % mesh_name)
            continue

        try:
            slots = mcp.call(TS_STATICMESH, "get_material_slots", {"mesh": mesh_ref(mesh)}, 120)
        except McpError as exc:
            slots = []
            problems.append("%s 材质槽读不到：%s" % (mesh_name, str(exc)[:120]))
        slots = [str(item) for item in slots] if isinstance(slots, list) else []
        if not slots:
            problems.append("%s 没有材质槽（白模上阵）" % mesh_name)
        for slot in slots:
            try:
                has_mat = bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": folder + "/" + slot}, 120)))
            except McpError:
                has_mat = False
            if not has_mat:
                problems.append("%s 的材质 %s 不在 %s" % (mesh_name, slot, folder_name))

        try:
            tris = int(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": mesh_ref(mesh)}, 120))
        except (McpError, TypeError, ValueError) as exc:
            tris = 0
            problems.append("%s 三角面数读不到：%s" % (mesh_name, str(exc)[:120]))
        if tris <= 0:
            problems.append("%s 没有三角面（空网格）" % mesh_name)
        if tris > HUNYUAN_MAX_LOD0_TRIS:
            problems.append("%s LOD0 面数 %d，超过 %d（没降面）" % (mesh_name, tris, HUNYUAN_MAX_LOD0_TRIS))

        try:
            lod_count = int(mcp.call(TS_STATICMESH, "get_lod_count", {"mesh": mesh_ref(mesh)}, 120))
        except (McpError, TypeError, ValueError) as exc:
            lod_count = 0
            problems.append("%s LOD 数读不到：%s" % (mesh_name, str(exc)[:120]))
        if lod_count < HUNYUAN_MIN_LODS:
            problems.append("%s LOD 只有 %d 级，应至少 %d 级" % (mesh_name, lod_count, HUNYUAN_MIN_LODS))

        try:
            bounds = mcp.call(TS_STATICMESH, "get_bounds", {"mesh": mesh_ref(mesh)}, 120)
        except McpError as exc:
            bounds = {}
            problems.append("%s 包围盒读不到：%s" % (mesh_name, str(exc)[:120]))
        bounds = bounds if isinstance(bounds, dict) else {}
        try:
            z_lo = float((bounds.get("min") or {}).get("z"))
            z_hi = float((bounds.get("max") or {}).get("z"))
        except (TypeError, ValueError):
            z_lo = z_hi = 0.0
            problems.append("%s 包围盒 Z 轴缺数据" % mesh_name)
        if abs(z_lo) > 0.5:
            problems.append("%s 脚底不在 Z=0（min.z=%.3f）" % (mesh_name, z_lo))

        try:
            comps = mcp.call(
                TS_ACTOR, "get_components", {"actor": {"refPath": bp_asset + ".Default__" + short + "_C"}}, 120
            )
        except McpError as exc:
            problems.append("%s 组件读不到：%s" % (short, str(exc)[:120]))
            continue
        templates = [ref_path(item) for item in comps if isinstance(item, dict)] if isinstance(comps, list) else []
        own = [item for item in templates if item.startswith(bp_asset) and item.endswith(HUNYUAN_TEMPLATE_SUFFIX)]
        if not own:
            problems.append("%s 没有 %s 组件模板" % (short, HUNYUAN_TEMPLATE_SUFFIX.lstrip(":")))
            continue
        props = get_props(mcp, own[0], ["StaticMesh", "RelativeScale3D"])
        if not props:
            problems.append("%s 的 Body 模板属性读不到" % short)
            continue
        got_mesh = ref_path(props.get("StaticMesh"))
        if got_mesh.split(".")[0] != mesh:
            problems.append(
                "%s 外观模型是 %s，应为 %s" % (short, got_mesh.rsplit("/", 1)[-1] or "空", mesh_name)
            )
        scale = props.get("RelativeScale3D") or {}
        try:
            sx = float(scale.get("x"))
            sy = float(scale.get("y"))
            sz = float(scale.get("z"))
        except (TypeError, ValueError):
            sx = sy = sz = 0.0
            problems.append("%s 缩放读不到" % short)
        if max(abs(sx - sy), abs(sy - sz), abs(sx - sz)) > 1e-3:
            problems.append("%s 三轴缩放不等（%.4f/%.4f/%.4f）" % (short, sx, sy, sz))
        if sx <= 0.0:
            problems.append("%s 缩放非正（模型看不到）" % short)
        height = (z_hi - z_lo) * sx
        if abs(height - HUNYUAN_WORLD_HEIGHT) > HUNYUAN_HEIGHT_TOLERANCE:
            problems.append("%s 世界高度 %.2f，应约 %.0f" % (short, height, HUNYUAN_WORLD_HEIGHT))

        if bp_asset not in referencers(mesh):
            problems.append("%s 没引用 %s（敌人没用上新模型）" % (short, mesh_name))
        pairs += 1

    print("HUNYUAN 外观 %d/%d 对，问题=%d" % (pairs, len(HUNYUAN_TARGETS), len(problems)), flush=True)
    return problems


ANIM_CFG_KEYS = (
    "AnimIdleBobAmp",
    "AnimIdleBobFreq",
    "AnimWalkBobAmp",
    "AnimWalkBobFreq",
    "AnimSwayAngle",
    "AnimNodAngle",
    "AnimTailAngle",
    "AnimSquash",
    "AnimBlendSpeed",
    "AnimWalkSpeedRef",
)
ANIM_PLAYER_GRAPHS = ("UpdateRunAnim", "UpdateIdleAnim")
ANIM_ENEMY_GRAPH = "UpdateAnim"
ANIM_COMPONENT_CLASS = "/Script/Engine.ActorComponent"
_PLAYER_ASSET = PAWN_CLASS.rsplit(".", 1)[0]
ANIM_PLAYER_BP = _PLAYER_ASSET + "." + _PLAYER_ASSET.rsplit("/", 1)[-1]
ANIM_ENEMY_BP = ENEMY_BASE_ASSET + "." + ENEMY_BASE_ASSET.rsplit("/", 1)[-1]


def _exec_source(by_ref, ref):
    for pin in (by_ref.get(ref) or {}).get("input_pins") or []:
        if str(pin.get("type_id") or "") not in EXEC_PIN_TYPES:
            continue
        for conn in pin.get("connected_pins") or []:
            src = str((conn.get("node") or {}).get("refPath", ""))
            if src:
                return src
    return ""


def _pin_value_of(by_ref, ref, pin_name):
    for pin in (by_ref.get(ref) or {}).get("input_pins") or []:
        if pin.get("name") == pin_name:
            return str(pin.get("value") or "")
    return ""


def _reaches_tick(by_ref, start, limit=60) -> bool:
    seen: set[str] = set()
    queue = [start]
    while queue:
        cur = queue.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        tid = str((by_ref.get(cur) or {}).get("type_id") or "")
        if tid.startswith("AddEvent|") and "EventTick" in tid:
            return True
        if len(seen) > limit:
            continue
        for pin in (by_ref.get(cur) or {}).get("input_pins") or []:
            if str(pin.get("type_id") or "") not in EXEC_PIN_TYPES:
                continue
            for conn in pin.get("connected_pins") or []:
                queue.append(str((conn.get("node") or {}).get("refPath", "")))
    return False


def anim_check(mcp) -> list[str]:
    problems: list[str] = []
    cfg = get_props(mcp, {"refPath": CFG_CDO}, list(ANIM_CFG_KEYS))
    vals: dict[str, float] = {}
    for key in ANIM_CFG_KEYS:
        if key not in cfg:
            problems.append("GameConfig 字段读不到：%s，判 FAIL（不回退默认）" % key)
            continue
        try:
            vals[key] = float(cfg[key])
        except (TypeError, ValueError):
            problems.append("GameConfig 的 %s 不是数值：%r" % (key, cfg[key]))
    if len(vals) == len(ANIM_CFG_KEYS):
        for key in ("AnimIdleBobAmp", "AnimWalkBobAmp"):
            if vals[key] <= 0.0:
                problems.append("%s=%g 非正，模型不会上下弹" % (key, vals[key]))
        if vals["AnimWalkBobAmp"] <= vals["AnimIdleBobAmp"]:
            problems.append(
                "AnimWalkBobAmp=%g 不大于 AnimIdleBobAmp=%g，走路弹不出比待机更大的幅度"
                % (vals["AnimWalkBobAmp"], vals["AnimIdleBobAmp"])
            )
        for key in ("AnimIdleBobFreq", "AnimWalkBobFreq", "AnimBlendSpeed"):
            if vals[key] <= 0.0:
                problems.append("%s=%g 非正，相位或混合不会推进" % (key, vals[key]))
        for key in ("AnimSwayAngle", "AnimNodAngle", "AnimTailAngle"):
            if vals[key] <= 0.0:
                problems.append("%s=%g 非正，手脚尾巴头不摆" % (key, vals[key]))
        if vals["AnimSquash"] < 0.0:
            problems.append("AnimSquash=%g 为负" % vals["AnimSquash"])
        speeds = [
            float(FORMAL_CFG[key])
            for key in ("EnemyNormalMoveSpeed", "EnemyFastMoveSpeed", "EnemyHeavyMoveSpeed")
            if key in FORMAL_CFG
        ]
        slowest = min(speeds) if speeds else 0.0
        ref = vals["AnimWalkSpeedRef"]
        if not (0.0 < ref < slowest):
            problems.append(
                "AnimWalkSpeedRef=%g 不在 (0, 最慢敌速 %g) 内，走路混合会卡 0 或恒 1" % (ref, slowest)
            )

    player_graphs = 0
    for graph in ANIM_PLAYER_GRAPHS:
        try:
            infos = _graph_infos(mcp, ANIM_PLAYER_BP, graph)
        except McpError as exc:
            problems.append("玩家 %s 节点读不到（%s）" % (graph, str(exc)[:120]))
            continue
        by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
        if not by_ref:
            problems.append("玩家 %s 读不到节点，判 FAIL（读不到不兜底）" % graph)
            continue
        player_graphs += 1
        for call_tail in ("SetRelativeLocation", "SetWorldRotation"):
            hits = [
                ref
                for ref, info in by_ref.items()
                if _tail(info.get("type_id")) == call_tail and _tail(_pin_type(by_ref, ref, "self")) == "GetBodyMesh"
            ]
            if not hits:
                problems.append("玩家 %s 缺 %s 且 Target 接 GetBodyMesh（摆动落点不在模型上）" % (graph, call_tail))
        if not any("VectorLengthXY" in str(i.get("type_id") or "") for i in infos):
            problems.append("玩家 %s 没有 VectorLengthXY，待机与走路分不开" % graph)

    try:
        init_infos = _graph_infos(mcp, ANIM_ENEMY_BP, "InitAnimParams")
    except McpError as exc:
        init_infos = []
        problems.append("BP_EnemyBase:InitAnimParams 节点读不到（%s）" % str(exc)[:120])
    init_by = {str(i.get("node", {}).get("refPath", "")): i for i in init_infos}
    comps = [ref for ref, info in init_by.items() if "GetComponentsByClass" in str(info.get("type_id") or "")]
    if not comps:
        problems.append("BP_EnemyBase:InitAnimParams 没有 GetComponentsByClass，BodyMesh 缓存没建")
    elif not any(_pin_value_of(init_by, ref, "ComponentClass") == "/Script/Engine.StaticMeshComponent" for ref in comps):
        problems.append("BP_EnemyBase:InitAnimParams 的 GetComponentsByClass 组件类不是 /Script/Engine.StaticMeshComponent")
    if not any(_tail(i.get("type_id")) == "SetBodyMesh" for i in init_infos):
        problems.append("BP_EnemyBase:InitAnimParams 没有 SetBodyMesh，BodyMesh 缓存没写入")

    enemy_by_ref: dict[str, dict] = {}
    try:
        enemy_infos = _graph_infos(mcp, ANIM_ENEMY_BP, ANIM_ENEMY_GRAPH)
        enemy_by_ref = {str(i.get("node", {}).get("refPath", "")): i for i in enemy_infos}
    except McpError as exc:
        problems.append("BP_EnemyBase:%s 节点读不到（%s）" % (ANIM_ENEMY_GRAPH, str(exc)[:120]))
    if not enemy_by_ref:
        problems.append("BP_EnemyBase:%s 读不到节点，判 FAIL（读不到不兜底）" % ANIM_ENEMY_GRAPH)
    else:
        getters = [ref for ref, info in enemy_by_ref.items() if _tail(info.get("type_id")) == "GetBodyMesh"]
        if not getters:
            problems.append("BP_EnemyBase:%s 没有 GetBodyMesh，动画落点没有缓存组件" % ANIM_ENEMY_GRAPH)
        body_calls = [ref for ref, info in enemy_by_ref.items() if _tail(info.get("type_id")) == "ApplyEnemyBodyAnim"]
        if not body_calls:
            problems.append("BP_EnemyBase:%s 没有调用 ApplyEnemyBodyAnim（弹跳与摆动没落点）" % ANIM_ENEMY_GRAPH)
        else:
            guard = _exec_source(enemy_by_ref, body_calls[0])
            guard_tail = _tail((enemy_by_ref.get(guard) or {}).get("type_id"))
            if guard_tail != "IsValid":
                problems.append("BP_EnemyBase:%s 的 ApplyEnemyBodyAnim exec 上游是 %s，应是 IsValid 守卫（BodyMesh 可能已失效）" % (ANIM_ENEMY_GRAPH, guard_tail or "空"))
            else:
                guard_src = _pin_source(enemy_by_ref, guard, "InputObject")
                guard_src_tail = _tail((enemy_by_ref.get(guard_src) or {}).get("type_id"))
                if guard_src_tail != "GetBodyMesh":
                    problems.append("BP_EnemyBase:%s 的 IsValid 守卫 InputObject 来自 %s，应来自 GetBodyMesh" % (ANIM_ENEMY_GRAPH, guard_src_tail or "空"))
            rot_facts, _rot_members = _upstream_facts(enemy_by_ref, body_calls[0], depth=6)
            for need in ("GetAnimSwayAngle", "GetAnimNodAngle", "GetAnimTailAngle"):
                if need not in rot_facts:
                    problems.append("BP_EnemyBase:%s 的摆动上游缺 %s" % (ANIM_ENEMY_GRAPH, need))
        prev_sets = [ref for ref, info in enemy_by_ref.items() if _tail(info.get("type_id")) == "SetAnimPrevLoc"]
        if not prev_sets:
            problems.append("BP_EnemyBase:%s 没有 SetAnimPrevLoc，下帧位移差算不出来" % ANIM_ENEMY_GRAPH)
        blend_sets = [ref for ref, info in enemy_by_ref.items() if _tail(info.get("type_id")) == "SetAnimBlend"]
        if not blend_sets:
            problems.append("BP_EnemyBase:%s 没有 SetAnimBlend，待机与走路不会混合" % ANIM_ENEMY_GRAPH)
        else:
            facts, _members = _upstream_facts(enemy_by_ref, blend_sets[0])
            for need in ("GetAnimWalkSpeedRef", "FInterpTo"):
                if need not in facts:
                    problems.append("BP_EnemyBase:%s 的 AnimBlend 上游缺 %s" % (ANIM_ENEMY_GRAPH, need))
        speeds_src = [ref for ref, info in enemy_by_ref.items() if _tail(info.get("type_id")) == "GetActorLocation"]
        if not speeds_src:
            problems.append("BP_EnemyBase:%s 没有 GetActorLocation，速度源断了" % ANIM_ENEMY_GRAPH)
        if not any(_tail(i.get("type_id")) == "VectorLength" for i in enemy_infos):
            problems.append("BP_EnemyBase:%s 没有 VectorLength，位移差不转成速度" % ANIM_ENEMY_GRAPH)
        run_cpp_text = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
        if not all(t in run_cpp_text for t in ("TickEnemy", "TickEnemyAnim", "ApplyEnemyBodyAnim", "BodyMesh")):
            problems.append("BigFishRunLibrary.cpp 缺 TickEnemy/TickEnemyAnim/ApplyEnemyBodyAnim/BodyMesh（敌人逐帧逻辑或动画没搬完）")

    tick_sites = 0
    for bp, label, funcs in (
        (ANIM_PLAYER_BP, "玩家", ANIM_PLAYER_GRAPHS),
        (ANIM_ENEMY_BP, "敌人", ("TickEnemy",)),
    ):
        try:
            event_infos = _graph_infos(mcp, bp, "EventGraph")
        except McpError as exc:
            problems.append("%s EventGraph 读不到（%s）" % (label, str(exc)[:120]))
            continue
        event_ref = {str(i.get("node", {}).get("refPath", "")): i for i in event_infos}
        for func in funcs:
            sites = [ref for ref, info in event_ref.items() if _tail(info.get("type_id")) == func]
            if not sites:
                problems.append("%s EventGraph 里没有调用 %s，每帧不跑动画" % (label, func))
                continue
            if not any(_reaches_tick(event_ref, ref) for ref in sites):
                problems.append("%s EventGraph 的 %s 调用不在 EventTick 链上，每帧不跑动画" % (label, func))
                continue
            tick_sites += 1

    print(
        "ANIM 玩家图=%d 敌人图=%d tick挂点=%d 字段=%d 问题=%d"
        % (player_graphs, 1 if enemy_by_ref else 0, tick_sites, len(vals), len(problems)),
        flush=True,
    )
    return problems


PROGRESS_SAV = ROOT / "Saved" / "SaveGames" / "Progress.sav"


class SaveGuard:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.blob: bytes | None = None
        self.size = 0
        self.md5 = ""

    def snapshot(self) -> None:
        if not self.path.is_file():
            print("SAVE before 不存在 %s" % self.path, flush=True)
            return
        self.blob = self.path.read_bytes()
        self.size = len(self.blob)
        self.md5 = hashlib.md5(self.blob).hexdigest().upper()
        print("SAVE before %d 字节 md5 %s" % (self.size, self.md5), flush=True)

    def restore(self) -> list[str]:
        if self.blob is None:
            if self.path.is_file():
                self.path.unlink()
                print("SAVE after  跑前不存在，已删掉本次写出的存档", flush=True)
            return []
        current = self.path.read_bytes() if self.path.is_file() else b""
        if current != self.blob:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(self.blob)
            current = self.path.read_bytes() if self.path.is_file() else b""
            print("SAVE after  本次运行改写了存档，已按快照还原", flush=True)
        got = hashlib.md5(current).hexdigest().upper() if current else "无"
        print("SAVE after  %d 字节 md5 %s" % (len(current), got), flush=True)
        if current != self.blob:
            return [
                "Progress.sav 还原后与跑前快照不一致：%d 字节 md5 %s，快照 %d 字节 md5 %s"
                % (len(current), got, self.size, self.md5)
            ]
        return []


AUDIO_SFX = (
    "S_SFX_Shot",
    "S_SFX_Hit",
    "S_SFX_Kill",
    "S_SFX_Hurt",
    "S_SFX_LevelUp",
    "S_SFX_CardConfirm",
    "S_SFX_XPPickup",
    "S_SFX_Button",
    "S_SFX_GptSpawn",
    "S_SFX_ResultWin",
    "S_SFX_ResultLose",
    "S_SFX_HitB",
    "S_SFX_HitC",
    "S_SFX_BladeHit",
    "S_SFX_BossHit",
    "S_SFX_Shockwave",
)
AUDIO_BGM = "S_BGM_Loop"
AUDIO_SITES = (
    ("导弹射出", "/Game/Game/Weapons/BP_Projectile.BP_Projectile", "EventGraph", ("S_SFX_Shot",)),
    ("命中/击杀", "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase", "TakeHit", ("S_SFX_Kill",)),
    ("受伤", "/Game/Game/Core/BP_GameMode.BP_GameMode", "ApplyPlayerDamage", ("S_SFX_Hurt",)),
    ("升级弹出", "/Game/Game/Core/BP_GameMode.BP_GameMode", "BeginLevelUp", ("S_SFX_LevelUp",)),
    ("选卡确认", "/Game/Game/Core/BP_GameMode.BP_GameMode", "PickOption", ("S_SFX_CardConfirm",)),
    ("拾取经验", "/Game/Game/Pickups/BP_XPGem.BP_XPGem", "ApplyPickup", ("S_SFX_XPPickup",)),
    ("GPT 出场", "/Game/Game/Core/BP_GameMode.BP_GameMode", "NotifyGPTSpawned", ("S_SFX_GptSpawn",)),
    ("结算成功", "/Game/Game/Core/BP_GameMode.BP_GameMode", "NotifyGPTDefeated", ("S_SFX_ResultWin",)),
    ("结算失败", "/Game/Game/Core/BP_GameMode.BP_GameMode", "NotifyPlayerDead", ("S_SFX_ResultLose",)),
    ("按钮-开始", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestStartRun", ("S_SFX_Button",)),
    ("按钮-重试", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestRetry", ("S_SFX_Button",)),
    ("按钮-回主菜单", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestOpenMenu", ("S_SFX_Button",)),
    ("按钮-暂停", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestTogglePause", ("S_SFX_Button",)),
    ("按钮-购买", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestPurchase", ("S_SFX_Button",)),
    ("按钮-选武器", "/Game/Game/UI/AC_UIFlow.AC_UIFlow", "RequestChooseWeapon", ("S_SFX_Button",)),
)


def _exec_edges(infos: list[dict]) -> dict[str, list[str]]:
    edges: dict[str, list[str]] = {}
    for info in infos:
        src = info["node"]["refPath"]
        out: list[str] = []
        for pin in info.get("output_pins") or []:
            if str(pin.get("type_id")) in ("Exec", "执行"):
                for conn in pin.get("connected_pins") or []:
                    out.append(conn["node"]["refPath"])
        edges[src] = out
    return edges


def _exec_reachable(edges: dict[str, list[str]], start: str, target: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        cur = stack.pop()
        if cur == target:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(edges.get(cur, []))
    return False


def _exec_roots(infos: list[dict]) -> list[str]:
    roots: list[str] = []
    for info in infos:
        tid = str(info.get("type_id") or "")
        if not (tid.startswith("|") or tid.startswith("AddEvent")):
            continue
        has_exec_in = any(str(p.get("type_id")) in ("Exec", "执行") for p in info.get("input_pins") or [])
        if not has_exec_in:
            roots.append(info["node"]["refPath"])
    return roots


def audio_check(mcp) -> list[str]:
    problems: list[str] = []
    for name in AUDIO_SFX:
        rel = Path("Content/Game/Audio/SFX") / (name + ".uasset")
        if not (ROOT / rel).is_file():
            problems.append("缺音效资产 %s" % rel)
    bgm_rel = Path("Content/Game/Audio/BGM") / (AUDIO_BGM + ".uasset")
    if not (ROOT / bgm_rel).is_file():
        problems.append("缺 BGM 资产 %s" % bgm_rel)
    else:
        try:
            looping = get_props(mcp, {"refPath": "/Game/Game/Audio/BGM/S_BGM_Loop.S_BGM_Loop"}, ["bLooping"])
            if not looping.get("bLooping"):
                problems.append("BGM S_BGM_Loop 未开循环（bLooping=%s）" % looping)
        except McpError as exc:
            problems.append("读 S_BGM_Loop.bLooping 失败：%s" % str(exc)[:160])

    cache: dict[tuple[str, str], list[dict]] = {}

    def infos_of(bp: str, graph: str) -> list[dict]:
        key = (bp, graph)
        if key not in cache:
            cache[key] = _graph_infos(mcp, bp, graph)
        return cache[key]

    def play_nodes(infos: list[dict], sound: str) -> list[str]:
        hits: list[str] = []
        for info in infos:
            if "PlaySound2D" not in str(info.get("type_id") or ""):
                continue
            for pin in info.get("input_pins") or []:
                if pin.get("name") == "Sound" and sound + "." in str(pin.get("value") or ""):
                    hits.append(info["node"]["refPath"])
        return hits

    found: dict[tuple[str, str, str], str] = {}
    for label, bp, graph, sounds in AUDIO_SITES:
        infos = infos_of(bp, graph)
        gname = bp.rsplit("/", 1)[-1] + ":" + graph
        if not infos:
            problems.append("%s：%s 节点读不到" % (label, gname))
            continue
        edges = _exec_edges(infos)
        roots = _exec_roots(infos)
        if not roots:
            problems.append("%s：%s 找不到事件或函数入口" % (label, gname))
            continue
        for snd in sounds:
            hits = play_nodes(infos, snd)
            if not hits:
                problems.append("%s：%s 没有播放 %s 的 PlaySound2D 节点" % (label, gname, snd))
                continue
            if not any(_exec_reachable(edges, r, h) for r in roots for h in hits):
                problems.append("%s：%s 的 PlaySound2D 没接在入口执行链上" % (label, gname))
                continue
            found[(bp, graph, snd)] = hits[0]

    gm = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    eb = "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase"
    xg = "/Game/Game/Pickups/BP_XPGem.BP_XPGem"

    kill = found.get((eb, "TakeHit", "S_SFX_Kill"))
    if kill:
        infos = infos_of(eb, "TakeHit")
        edges = _exec_edges(infos)
        spawn = [i["node"]["refPath"] for i in infos if "SpawnActorBPXPGem" in str(i.get("type_id") or "")]
        if not spawn or not _exec_reachable(edges, spawn[0], kill):
            problems.append("击杀音效不在死亡分支（应在生成经验球之后）")

    hit_infos = infos_of(eb, "TakeHit")
    hit_edges = _exec_edges(hit_infos)
    hit_roots = _exec_roots(hit_infos)
    hit_calls = [i["node"]["refPath"] for i in hit_infos if "PlayEnemyHitSound" in str(i.get("type_id") or "")]
    if not hit_calls:
        problems.append("命中/击杀：BP_EnemyBase:TakeHit 没有调 PlayEnemyHitSound（普通命中不出声）")
    elif not any(_exec_reachable(hit_edges, r, h) for r in hit_roots for h in hit_calls):
        problems.append("命中/击杀：BP_EnemyBase:TakeHit 的 PlayEnemyHitSound 没接在入口执行链上")

    hurt = found.get((gm, "ApplyPlayerDamage", "S_SFX_Hurt"))
    if hurt:
        infos = infos_of(gm, "ApplyPlayerDamage")
        edges = _exec_edges(infos)
        set_hp = [i["node"]["refPath"] for i in infos if str(i.get("type_id") or "") == "|SetHealth"]
        if not set_hp or not _exec_reachable(edges, set_hp[0], hurt):
            problems.append("受伤音效不在扣血之后（应在 SetHealth 下游）")

    pickup = found.get((xg, "ApplyPickup", "S_SFX_XPPickup"))
    if pickup:
        infos = infos_of(xg, "ApplyPickup")
        edges = _exec_edges(infos)
        consume = [i["node"]["refPath"] for i in infos if str(i.get("type_id") or "") == "|TryConsumePendingLevelUps"]
        destroy = [i["node"]["refPath"] for i in infos if str(i.get("type_id") or "") == "Actor|DestroyActor"]
        if not consume or not _exec_reachable(edges, consume[0], pickup):
            problems.append("拾取音效不在 TryConsumePendingLevelUps 之后")
        if destroy:
            if not _exec_reachable(edges, pickup, destroy[0]):
                problems.append("拾取音效没接回 DestroyActor（经验球不会消失）")
        else:
            ev_infos = infos_of(xg, "EventGraph")
            ev_edges = _exec_edges(ev_infos)
            ev_roots = _exec_roots(ev_infos)
            ev_destroy = [i["node"]["refPath"] for i in ev_infos if str(i.get("type_id") or "") == "Actor|DestroyActor"]
            if not ev_destroy or not any(_exec_reachable(ev_edges, r, d) for r in ev_roots for d in ev_destroy):
                problems.append("经验球没有销毁出口（ApplyPickup 无 DestroyActor，EventGraph 动画结束也没接 DestroyActor）")

    eg = infos_of(gm, "EventGraph")
    spawn_nodes = [i for i in eg if "SpawnSound2D" in str(i.get("type_id") or "")]
    if not spawn_nodes:
        problems.append("BP_GameMode:EventGraph 没有 SpawnSound2D（BGM 没接）")
    else:
        snd_node = spawn_nodes[0]
        sref = snd_node["node"]["refPath"]
        sound_pin = [p for p in snd_node.get("input_pins") or [] if p.get("name") == "Sound"]
        if not sound_pin or AUDIO_BGM + "." not in str(sound_pin[0].get("value") or ""):
            problems.append("BGM SpawnSound2D 的 Sound 不是 S_BGM_Loop")
        vol_pin = [p for p in snd_node.get("input_pins") or [] if p.get("name") == "VolumeMultiplier"]
        conns = (vol_pin[0].get("connected_pins") or []) if vol_pin else []
        if not conns:
            problems.append("BGM SpawnSound2D 的 VolumeMultiplier 悬空，没读 BP_GameConfig.BgmVolume")
        else:
            src_ref = conns[0]["node"]["refPath"]
            src_idx = conns[0]["index_id"]
            src = next((x for x in eg if x["node"]["refPath"] == src_ref), None)
            out_name = ""
            if src:
                for pin in src.get("output_pins") or []:
                    if pin["pin_id"]["index_id"] == src_idx:
                        out_name = str(pin.get("name") or "")
            if "GetClassDefaults" not in str((src or {}).get("type_id") or "") or out_name != "BgmVolume":
                problems.append(
                    "BGM 音量来源不是 BP_GameConfig.BgmVolume（实际 %s.%s）" % ((src or {}).get("type_id"), out_name)
                )
            else:
                class_pin = [p for p in src.get("input_pins") or [] if p.get("name") == "Class"]
                if not class_pin or "BP_GameConfig" not in str(class_pin[0].get("value") or ""):
                    problems.append("BGM 的 GetClassDefaults 没指向 BP_GameConfig")
        edges = _exec_edges(eg)
        ev = [i["node"]["refPath"] for i in eg if str(i.get("type_id") or "") == "AddEvent|EventBeginPlay"]
        ready = [i["node"]["refPath"] for i in eg if str(i.get("type_id") or "") == "|SetbGameModeReady"]
        if not ev or not _exec_reachable(edges, ev[0], sref):
            problems.append("BGM SpawnSound2D 不在 EventBeginPlay 执行链上")
        if not ready or not _exec_reachable(edges, sref, ready[0]):
            problems.append("BGM SpawnSound2D 之后没接回 SetbGameModeReady")
    return problems


REVIEW_LIB_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
REVIEW_BASE_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp"


def _cpp_section(text: str, start: str, end: str) -> str:
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start))
    return text[i:j] if j > 0 else text[i:]


def review_fix_check(mcp) -> list[str]:
    problems: list[str] = []
    formal_text = (TOOLS / "formal_defaults.py").read_text(encoding="utf-8", errors="replace")
    for token in ("含波次出场号", "第 8 波出场"):
        if token in formal_text:
            problems.append("formal_defaults.py 残留旧波次措辞「%s」，应改为 ADR-0026 的 15 分钟时间线与 Boss 倒计时说法" % token)

    if REVIEW_LIB_CPP.is_file():
        lib_text = REVIEW_LIB_CPP.read_text(encoding="utf-8", errors="replace")
        apply_sec = _cpp_section(
            lib_text, "bool UBigFishWeaponLibrary::ApplyUpgradeOption", "TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets"
        )
        case2 = _cpp_section(apply_sec, "case 2:", "case 3:")
        if not case2:
            problems.append("C++ ApplyUpgradeOption 里找不到 case 2（移速强化分支）")
        else:
            if "MoveSpeedRef" not in case2:
                problems.append("C++ ApplyUpgradeOption case 2 没写 MoveSpeedRef")
            if "MaxWalkSpeed" not in case2:
                problems.append("C++ ApplyUpgradeOption case 2 没写 MaxWalkSpeed（移速升级只改 MoveSpeedRef，实际行走不跟着变）")
        offsets_sec = _cpp_section(
            lib_text, "TArray<float> UBigFishWeaponLibrary::GetOpeningShotOffsets", "FVector UBigFishWeaponLibrary::GetOpeningShotDirection"
        )
        if "const int32 Count = 1 + MultiShot + ExtraProjectiles;" not in offsets_sec:
            problems.append("C++ GetOpeningShotOffsets 的弹数不是 1 + MultiShot + 塔进化弹数（扩散不能再贡献弹数）")
        if "MultiShot + SpreadLevel" in offsets_sec:
            problems.append("C++ GetOpeningShotOffsets 仍把 SpreadLevel 计入弹数（扩散偷偷加弹）")
        if "TowerBuffExtraProjectiles" not in offsets_sec:
            problems.append("C++ GetOpeningShotOffsets 没读 TowerBuffExtraProjectiles（塔进化不生效）")
        if "SpreadLevel * SpreadAdd" not in offsets_sec:
            problems.append("C++ GetOpeningShotOffsets 的扇形角没含 SpreadLevel * SpreadAdd（扩散不是纯角度）")
        blade_sec = _cpp_section(lib_text, "double ReadBladeDamageBonus(", "double ReadWeaponDamageBonus(")
        if not blade_sec or "RunDamageBonus" not in blade_sec or "Bonus + SharpBonus" not in blade_sec:
            problems.append("C++ ReadBladeDamageBonus 不含 RunDamageBonus（商店锋利对镰刀不生效）")
        if "GetOrbitBladeCurrentDamage" not in lib_text:
            problems.append("C++ BigFishWeaponLibrary 缺 GetOrbitBladeCurrentDamage（镰刀拿不到含锋利的当前伤害）")
    else:
        problems.append("找不到 %s，C++ 修复无法核对" % REVIEW_LIB_CPP)

    if REVIEW_BASE_CPP.is_file():
        base_text = REVIEW_BASE_CPP.read_text(encoding="utf-8", errors="replace")
        if "GetOrbitBladeCurrentDamage" not in base_text or "WeaponDamage = CurrentDamage" not in base_text:
            problems.append("BigFishWeaponBase 每帧没把含锋利的镰刀伤害写回 WeaponDamage（SharpLv 仍进不了近战）")
    else:
        problems.append("找不到 %s，镰刀伤害无法核对" % REVIEW_BASE_CPP)

    pawn_asset = PAWN_CLASS.rsplit(".", 1)[0]
    pawn_bp = pawn_asset + "." + pawn_asset.rsplit("/", 1)[-1]
    try:
        player_infos = _graph_infos(mcp, pawn_bp, "EventGraph")
    except McpError as exc:
        player_infos = []
        problems.append("BP_PlayerCharacter:EventGraph 读不到（%s）" % str(exc)[:160])
    player_by = {str(i.get("node", {}).get("refPath", "")): i for i in player_infos}
    walk_sets = [ref for ref, info in player_by.items() if _tail(info.get("type_id")) == "SetMaxWalkSpeed"]
    if player_infos and not walk_sets:
        problems.append("BP_PlayerCharacter:EventGraph 没有 SetMaxWalkSpeed（移速变化不会同步到行走）")
    for ref in walk_sets:
        src_type = _pin_type(player_by, ref, "MaxWalkSpeed")
        if "GetMoveSpeedRef" not in src_type:
            problems.append("%s 的 MaxWalkSpeed 来源不是 GetMoveSpeedRef（实际行走没读升级后的移速）" % ref.rsplit(".", 1)[-1])
        if "EventTick" not in " ".join(_exec_upstream_events(player_by, ref)):
            problems.append("%s 的 exec 上游摸不到 EventTick（每帧同步没挂上）" % ref.rsplit(".", 1)[-1])
    return problems


def _fingerprint() -> str:
    import hashlib

    parts = []
    for path in EVIDENCE_FILES:
        if not path.is_file():
            parts.append("%s=absent" % path.name)
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        parts.append("%s=%s" % (path.name, digest))
    return " ".join(parts)


def run_step(title: str, argv: list[str]) -> int:
    print("=" * 60, flush=True)
    print("STEP", title, flush=True)
    print("CMD", " ".join(argv), flush=True)
    print("TIME", now(), flush=True)
    proc = subprocess.run(argv, cwd=str(ROOT))
    print("EXIT", title, proc.returncode, flush=True)
    return proc.returncode


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新验证门禁总入口")
    ap.add_argument("--skip-static", action="store_true", help="跳过 playcheck 静态")
    ap.add_argument("--skip-pie", action="store_true", help="跳过 verify_pie")
    ap.add_argument("--skip-sim", action="store_true", help="跳过 sim_full_run 短整局")
    ap.add_argument("--pie-seconds", type=float, default=12.0)
    ap.add_argument("--sim-wall", type=float, default=90.0)
    ap.add_argument("--tag", default="gate")
    ap.add_argument("--gpt-r5", action="store_true", help="额外运行 #128 GPT R5 外观回读门禁（默认不跑；导入前会红）")
    args = ap.parse_args()

    lock = GateLock()
    ok_lock, lock_text = lock.acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        print("=" * 60)
        print("FAIL 另一个门禁正在运行，本次不启动任何子步骤，也不写证据报告", flush=True)
        return 2

    print("verify_gate start", now())
    print("root", ROOT)
    print(
        "说明：本入口在编辑器空闲时可自动开停 PIE；"
        "强制读工程 Saved/Logs/<project>.log 会话日志（UE_VERIFY_SESSION_LOG 可覆盖）；测完恢复正式默认。"
        "脚本通过 ≠ 用户验收通过。"
    )

    codes: list[tuple[str, int]] = []

    if not args.skip_static:
        playcheck = TOOLS / "playcheck.py"
        if playcheck.is_file():
            codes.append(("playcheck", run_step("playcheck(static)", [sys.executable, str(playcheck)])))
        else:
            print("SKIP playcheck（文件不存在）")
            codes.append(("playcheck", 0))

    need_mcp = not args.skip_pie or not args.skip_sim
    probe_ok = True
    probe_text = ""
    if need_mcp:
        print("EVIDENCE before", _fingerprint(), flush=True)
        probe_ok, probe_text = probe_mcp(MCP_URL)
        host, port = mcp_endpoint(MCP_URL)
        print("PROBE %s:%d %s" % (host, port, "OK" if probe_ok else "CLOSED"), flush=True)

    if not probe_ok:
        print("=" * 60)
        print("FAIL " + probe_text, flush=True)
        print("     跳过 verify_pie 与 sim_full_run，没有覆写：", flush=True)
        for path in EVIDENCE_FILES:
            print("       " + str(path), flush=True)
        print("EVIDENCE after ", _fingerprint(), flush=True)
        codes.append(("mcp", 2))
        print("=" * 60)
        print("总验证汇总")
        for name, code in codes:
            status = "PASS" if code == 0 else ("BUSY" if code == 3 else ("INFRA" if code == 2 else "FAIL"))
            print("%s %s (exit=%d)" % (status, name, code))
        print("verify_gate", "FAIL", now())
        evidence = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie"
        evidence.mkdir(parents=True, exist_ok=True)
        summary = evidence / ("verify-gate-run-%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
        lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT, "probe=closed"]
        for name, code in codes:
            lines.append("%s exit=%d" % (name, code))
        lines.append("overall=FAIL")
        summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        print("summary", summary)
        return 2

    assets_before = snapshot_assets()
    print("ASSETS before %d files" % len(assets_before), flush=True)
    member_problems = config_member_check()
    enemy_problems = enemy_tree_check()
    cdo_problems = enemy_cdo_zero_check()
    weapon_problems = weapon_tree_check()
    special_problems = special_enemy_check()
    compile_problems, compile_checked = changed_blueprint_check()
    fold_problems: list[str] = []
    save_problems: list[str] = []
    try:
        mcp_fold = Mcp(client_name="verify-gate-fold")
        mcp_fold.initialize()
        fold_problems = head_start_fold_check(mcp_fold)
    except McpError as exc:
        fold_problems = ["先机折入核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    weapon_choice_problems: list[str] = []
    try:
        mcp_weapon = Mcp(client_name="verify-gate-weapon-choice")
        mcp_weapon.initialize()
        weapon_choice_problems = weapon_choice_check(mcp_weapon)
    except McpError as exc:
        weapon_choice_problems = ["武器选择核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    quality_card_problems: list[str] = []
    try:
        mcp_card = Mcp(client_name="verify-gate-quality-card")
        mcp_card.initialize()
        quality_card_problems = quality_card_check(mcp_card)
    except McpError as exc:
        quality_card_problems = ["三选一质变卡核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]
    upgrade_skill_problems: list[str] = []
    try:
        mcp_skill = Mcp(client_name="verify-gate-upgrade-skill")
        mcp_skill.initialize()
        upgrade_skill_problems = upgrade_skill_check(mcp_skill)
    except McpError as exc:
        upgrade_skill_problems = ["升级技能核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    hud_problems: list[str] = []
    try:
        mcp_hud = Mcp(client_name="verify-gate-hud-stats")
        mcp_hud.initialize()
        hud_problems = hud_stats_check(mcp_hud)
    except McpError as exc:
        hud_problems = ["HUD 数值核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    hitfx_problems: list[str] = []
    try:
        mcp_hitfx = Mcp(client_name="verify-gate-hitfx")
        mcp_hitfx.initialize()
        hitfx_problems = enemy_hitfx_check(mcp_hitfx)
    except McpError as exc:
        hitfx_problems = ["受击反馈核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    hunyuan_problems: list[str] = []
    try:
        mcp_hunyuan = Mcp(client_name="verify-gate-hunyuan")
        mcp_hunyuan.initialize()
        hunyuan_problems = hunyuan_model_check(mcp_hunyuan)
    except McpError as exc:
        hunyuan_problems = ["混元外观核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    gpt_r5_problems: list[str] = []
    if args.gpt_r5:
        try:
            from gpt_r5_model_check import gpt_r5_model_check

            mcp_gpt_r5 = Mcp(client_name="verify-gate-gpt-r5")
            mcp_gpt_r5.initialize()
            gpt_r5_problems = gpt_r5_model_check(mcp_gpt_r5)
        except Exception as exc:
            gpt_r5_problems = ["GPT R5 外观核对连不上 MCP 或异常：%s" % str(exc)[:160]]

    anim_problems: list[str] = []
    try:
        mcp_anim = Mcp(client_name="verify-gate-anim")
        mcp_anim.initialize()
        anim_problems = anim_check(mcp_anim)
    except McpError as exc:
        anim_problems = ["骨骼动画核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    audio_problems: list[str] = []
    try:
        mcp_audio = Mcp(client_name="verify-gate-audio")
        mcp_audio.initialize()
        audio_problems = audio_check(mcp_audio)
    except McpError as exc:
        audio_problems = ["音效核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    review_problems: list[str] = []
    try:
        mcp_review = Mcp(client_name="verify-gate-review")
        mcp_review.initialize()
        review_problems = review_fix_check(mcp_review)
    except McpError as exc:
        review_problems = ["code review 修复核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    round2_problems: list[str] = []
    try:
        from round2_gate import round2_static_check

        mcp_round2 = Mcp(client_name="verify-gate-round2")
        mcp_round2.initialize()
        round2_problems = round2_static_check(mcp_round2)
    except Exception as exc:
        round2_problems = ["改版2静态核对连不上 MCP 或异常，判 FAIL（读不到不兜底）：%s" % str(exc)[:160]]

    save_guard = SaveGuard(PROGRESS_SAV)
    save_guard.snapshot()
    try:
        if not args.skip_pie:
            codes.append(
                (
                    "verify_pie",
                    run_step(
                        "verify_pie(--short)",
                        [
                            sys.executable,
                            str(TOOLS / "verify_pie.py"),
                            "--short",
                            "--seconds",
                            str(args.pie_seconds),
                        ],
                    ),
                )
            )

            codes.append(
                (
                    "round2_check",
                    run_step(
                        "round2_check",
                        [
                            sys.executable,
                            str(TOOLS / "round2_check.py"),
                            "--tag",
                            args.tag,
                        ],
                    ),
                )
            )

        if not args.skip_sim:
            codes.append(
                (
                    "sim_full_run",
                    run_step(
                        "sim_full_run(short)",
                        [
                            sys.executable,
                            str(TOOLS / "sim_full_run.py"),
                            "--tag",
                            args.tag,
                            "--wall",
                            str(args.sim_wall),
                        ],
                    ),
                )
            )
    finally:
        save_problems = save_guard.restore()

    if need_mcp:
        print("EVIDENCE after  ", _fingerprint(), flush=True)

    drift = asset_drift(assets_before, snapshot_assets())
    cfg_problems = config_formal_check()
    print("=" * 60)
    print("总验证汇总")
    labels = {0: "PASS", 1: "FAIL", 2: "INFRA", 3: "NOT_RUN"}
    worst = 0
    for name, code in codes:
        print("%s %s (exit=%d)" % (labels.get(code, "FAIL"), name, code))
        if code == 1:
            worst = 1
        elif code == 2 and worst == 0:
            worst = 2
        elif code == 3 and worst == 0:
            worst = 3
    if drift:
        for text in drift:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 资产零漂移（%d 个 uasset/umap，白名单仅 BP_GameConfig）" % len(assets_before))
    if cfg_problems:
        for text in cfg_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS GameConfig 正式值全部等于 formal_defaults.FORMAL_CFG（%d 项）" % len(FORMAL_CFG))
    if member_problems:
        for text in member_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS GameConfig 成员集合恰好等于 FORMAL_CFG + FORMAL_CLASS_CFG（%d 项，多一少一都 FAIL）" % len(config_member_names()))
    if enemy_problems:
        for text in enemy_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS 敌人类树：三子类父类=BP_EnemyBase_C、CDO EnemyKind=1/2/3、刷怪器三软类与成员集合齐全（%d 项）"
            % len(ENEMY_CLASSES)
        )
    if cdo_problems:
        for text in cdo_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS 敌人 CDO 不持玩法数值：%d 个资产核到全 0（数值只在 BP_GameConfig）"
            % len(ENEMY_ALL_ASSETS)
        )
    if weapon_problems:
        for text in weapon_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS 武器类树：BP_WeaponBase=WeaponBase、BP_OrbitBlade/BP_OpeningProjectile 继承到位，玩家 ApplyRunLoadout 与 MaxWalkSpeed 节点在（%d 项）"
            % len(ORBIT_BLADE_PROPS)
        )
    if special_problems:
        for text in special_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS 精英/头目：Grok(kind=4)/GLM(kind=5) CDO 标记互斥、冲锋拉取链在、刷怪器两生成类、头目血条四处接线齐全"
        )
    if compile_problems:
        for text in compile_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 改动蓝图全部编译通过（%d 个）" % compile_checked)
    if fold_problems:
        for text in fold_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 先机折入：TryStartRun 三个 FoldHeadStartBonus 分别接 UpgradeMaxHealthAdd/UpgradeRunDamageBonus/UpgradeMoveSpeedAdd 与 HeadStartLv，下游落 SetMaxHealth/SetRunDamageBonus/SetMoveSpeedRef")
    if weapon_choice_problems:
        for text in weapon_choice_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 开局武器：主菜单二选一按钮各调 RequestChooseWeapon(0/1) 接 RequestRefreshMenu，只有 BtnStart 调 RequestStartRun，RequestChooseWeapon 写 GI.StartWeaponId，FireOpeningShot 由 UsesOpeningProjectile 门控，BeginLevelUp 按武器取伤害升级，ApplyMenuView 回显 TxtWeapon")
    if quality_card_problems:
        for text in quality_card_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 三选一质变卡：BeginLevelUp 调 FillUpgradeOptions 并保住按武器分伤害步长，PickOption 三支各调 ApplyUpgradeOption，FireOpeningShot 走 GetOpeningShotOffsets 循环 + GetOpeningShotDirection 分角")
    if upgrade_skill_problems:
        for text in upgrade_skill_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 升级技能：GameMode 持冲击波/分裂/刃转速范围五项本局状态，EventTick 链调 TryFireShockwave，裂变弹命中后 TakeHit→SpawnSplitMissiles→DestroyActor 且 Source 接 Self，C++ 卡池含四条技能权重与镰刀专属门控、子弹 bCanSplit 置 false、ApplyBladeOrbit 三处立即生效")
    if hud_problems:
        for text in hud_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS HUD 数值：BuildHUDView 两条分支各写 AttackPower=SelectFloat(配置基础值+本局加成, bPickA=UsesOpeningProjectile) 与 MoveSpeed=PlayerCharacterRef.MoveSpeedRef，ApplyHUDView 用 FormatText 出 当前/上限、ToText 出攻击力与移速，原有五项仍在链上")
    if hitfx_problems:
        for text in hitfx_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS T5 受击反馈：TakeHit 在 SetHealth 后调 ShowEnemyHPBar(Damage)，血条/飘字挂到敌人身上并在 EnemyHPBarShowTime 后消失，精英头目按 EnemyKind>=4 常显，FlashBody/FlashBodyEnd 调 C++ BeginEnemyHitFlash/EndEnemyHitFlash（0.15s 硬上限+0.12s 冷却+恢复原材质），控件只吃 Apply*View 的派生值")
    if hunyuan_problems:
        for text in hunyuan_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS T11 混元外观：Grok/GLM 的 Body_0 模板改用各自 SM_*_Q，占位 SM_GPT_Q_Bailong_V7 不再被两只引用，材质槽接得上、缩放三轴相等、世界高约 180、脚底 Z=0"
        )
    if args.gpt_r5:
        if gpt_r5_problems:
            for text in gpt_r5_problems:
                print("FAIL " + text)
            worst = 1
        else:
            print(
                "PASS T11b GPT R5 外观：Body_0 模板指向 SM_GPT_Q_Bailong_R5，唯一槽指 MIC_GPT_Q_Bailong_R5，Param=T_GPT_Q_Bailong_R5_BaseColor，LOD0 149,866 面（OBJ 149,999，UE 导入去掉 133 个近零面积三角）、3 级 LOD 与阈值正确，缩放 1.732801、世界高约 180，CastShadow=false，BP_Enemy_GPT 不再引用 V7，四件资产已保存"
            )
    else:
        print("PENDING #128 GPT R5 外观：未加 --gpt-r5，本项未检查")
    if anim_problems:
        for text in anim_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS T12 骨骼动画：待机/走路共十项调到 BP_GameConfig，玩家两段程序化动画每帧写 BodyMesh(位置+旋转)，敌人 EventTick 调 C++ TickEnemy（移动/停步/朝向/分离/接触/程序化动画），InitAnimParams 缓存 BodyMesh，UpdateAnim 仍保留 IsValid 守卫 + C++ ApplyEnemyBodyAnim"
        )
    if audio_problems:
        for text in audio_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS T13 音效/BGM：16 个 SoundWave 与 S_BGM_Loop 在盘且 bLooping，15 个触发点（10 类事件含 6 个按钮入口）各挂指向正确资产的 PlaySound2D 并在入口执行链上（命中走 PlayEnemyHitSound 三变体轮换 + Boss/镰刀/冲击波专属音），击杀在死亡分支、受伤在扣血后、拾取在 TryConsume 之后 Destroy 之前，EventBeginPlay 的 SpawnSound2D 播循环 BGM 且 VolumeMultiplier 来自 BP_GameConfig.BgmVolume"
        )
    if review_problems:
        for text in review_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print(
            "PASS code review 修复：formal_defaults 无旧波次措辞；ApplyUpgradeOption case 2 同写 MoveSpeedRef 与 MaxWalkSpeed，玩家 EventTick 的 SetMaxWalkSpeed 取自 GetMoveSpeedRef；GetOpeningShotOffsets 弹数=1+MultiShot 且扩散只进扇形角；锋利(RunDamageBonus)并入 ReadBladeDamageBonus，镰刀每帧写回含锋利的 WeaponDamage；sim_full_run.assert_hud_view 核 MaxWalkSpeed==MoveSpeedRef"
        )
    if save_problems:
        for text in save_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 存档守卫：Progress.sav 跑前后字节一致（快照-还原-读回比对）")
    if round2_problems:
        for text in round2_problems:
            print("FAIL " + text)
        worst = 1
    else:
        print("PASS 改版2/4 静态与接线核对：旧反馈项、战斗门控、刷怪档位、小地图和镰刀朝向")
    if worst == 3:
        print("门禁未运行：编辑器被占用（IsPIERunning），不是判据失败", flush=True)
    print("verify_gate", labels.get(worst, "FAIL"), now())

    # Write a compact summary for handoff
    evidence = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie"
    evidence.mkdir(parents=True, exist_ok=True)
    summary = evidence / ("verify-gate-run-%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S"))
    lines = ["verify_gate summary %s" % now(), "root=%s" % ROOT]
    for name, code in codes:
        lines.append("%s exit=%d" % (name, code))
    lines.append("assets=%d drift=%d cfg_problems=%d enemy_problems=%d" % (
        len(assets_before), len(drift), len(cfg_problems), len(enemy_problems)))
    lines.append("fold_problems=%d save_problems=%d" % (len(fold_problems), len(save_problems)))
    for text in fold_problems:
        lines.append("fold " + text)
    lines.append("weapon_choice_problems=%d" % len(weapon_choice_problems))
    for text in weapon_choice_problems:
        lines.append("weapon_choice " + text)
    lines.append("quality_card_problems=%d" % len(quality_card_problems))
    for text in quality_card_problems:
        lines.append("quality_card " + text)
    lines.append("upgrade_skill_problems=%d" % len(upgrade_skill_problems))
    for text in upgrade_skill_problems:
        lines.append("upgrade_skill " + text)
    lines.append("hud_problems=%d" % len(hud_problems))
    for text in hud_problems:
        lines.append("hud " + text)
    lines.append("hitfx_problems=%d" % len(hitfx_problems))
    for text in hitfx_problems:
        lines.append("hitfx " + text)
    lines.append("hunyuan_problems=%d" % len(hunyuan_problems))
    for text in hunyuan_problems:
        lines.append("hunyuan " + text)
    if args.gpt_r5:
        lines.append("gpt_r5_problems=%d" % len(gpt_r5_problems))
        for text in gpt_r5_problems:
            lines.append("gpt_r5 " + text)
    lines.append("anim_problems=%d" % len(anim_problems))
    for text in anim_problems:
        lines.append("anim " + text)
    lines.append("audio_problems=%d" % len(audio_problems))
    for text in audio_problems:
        lines.append("audio " + text)
    lines.append("review_problems=%d" % len(review_problems))
    for text in review_problems:
        lines.append("review " + text)
    lines.append("round2_problems=%d" % len(round2_problems))
    for text in round2_problems:
        lines.append("round2 " + text)
    for text in save_problems:
        lines.append("save " + text)
    for text in drift:
        lines.append("drift " + text)
    for text in cfg_problems:
        lines.append("config " + text)
    for text in weapon_problems:
        lines.append("weapon " + text)
    lines.append("overall=%s" % labels.get(worst, "FAIL"))
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    print("summary", summary)
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
