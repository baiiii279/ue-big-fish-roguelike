# -*- coding: utf-8 -*-
"""课设新：对局核心循环可重复测试（不自动开停 PIE，不改 playcheck 用途）。

依据：
  - AGENTS.md / Tools/README：Tools 脚本 + 不自动开停 PIE
  - .scratch/game-plan/spec.md Testing Decisions：最高接缝是 PIE；playcheck 只是静态
  - 旧工程 Tools/playcheck_runtime.py、test_logic.py（只读参照）：MCP 抽样运行时
  - 官方 UE：Editor Python / MCP 编辑器侧检查；不做 C++ Automation 框架

从仓库根目录运行：
    python Tools/core_loop_tests.py
    python Tools/core_loop_tests.py --layer config
    python Tools/core_loop_tests.py --layer graph
    python Tools/core_loop_tests.py --layer runtime

退出码：
  0 全部断言通过（runtime 无 PIE 时记 SKIP，不算失败）
  1 有失败断言
  2 MCP/编辑器不可用等基础设施错误
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

URL = "http://127.0.0.1:8000/mcp"
BP = "editor_toolset.toolsets.blueprint.BlueprintTools"
AT = "editor_toolset.toolsets.asset.AssetTools"
OT = "editor_toolset.toolsets.object.ObjectTools"
ED = "EditorToolset.EditorAppToolset"
SC = "editor_toolset.toolsets.scene.SceneTools"

CFG_BP = "/Game/Game/Data/BP_GameConfig.BP_GameConfig"
CFG_CDO = "/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C"
GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
GEM_BP = "/Game/Game/Pickups/BP_XPGem.BP_XPGem"
WAVE_CDO = "/Game/Game/Waves/BP_WaveSpawner.Default__BP_WaveSpawner_C"
WAVE_CLASS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner_C"
GM_PIE = "/Game/Game/Maps/UEDPIE_0_L_Arena.L_Arena:PersistentLevel.BP_GameMode_C_0"

# 正式默认（与过夜恢复一致；Contact 字段名为 EnemyContact*）
FORMAL_CFG = {
    "OpeningProjectileDamage": 20.0,
    "OpeningProjectileSpeed": 1800.0,
    "EnemyMaxHealth": 100.0,
    "EnemyMoveSpeed": 200.0,
    "BaseXPToLevel": 10,
    "PlayerMaxHealth": 100.0,
    "EnemyXP": 1,
    "EnemyContactDamage": 5.0,
    "EnemyContactInterval": 0.5,
    "EnemyContactRadius": 160.0,
}
FORMAL_WAVE = {
    "SpawnTierEnd1": 60.0,
    "SpawnTierEnd2": 180.0,
    "SpawnTierEnd3": 300.0,
    "SpawnTierEnd4": 480.0,
    "SpawnInterval1": 1.5,
    "SpawnInterval2": 1.0,
    "SpawnInterval3": 0.8,
    "SpawnInterval4": 0.6,
    "SpawnInterval5": 0.5,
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
    "SpawnWeightNormalLate": 4.0,
    "SpawnWeightFastLate": 3.0,
    "SpawnWeightHeavyLate": 3.0,
}
FORMAL_GEM_PICKUP_B = 200.0

SID: str | None = None
_id = 1


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def ref(path: Any) -> dict:
    if isinstance(path, dict):
        if "refPath" in path:
            return path
        return path
    return {"refPath": str(path)}


def _headers() -> dict:
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if SID:
        h["Mcp-Session-Id"] = SID
    return h


def mcp(payload: dict, timeout: float = 60) -> dict:
    global SID
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(URL, data=data, method="POST")
    for k, v in _headers().items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if not SID:
            for k, v in resp.headers.items():
                if k.lower() == "mcp-session-id":
                    SID = v
        body = resp.read().decode("utf-8", "replace")
    text = body
    if text.startswith("event:") or "\ndata:" in text[:80] or text.startswith("data:"):
        text = "\n".join(ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:"))
    return json.loads(text) if text else {}


def new_session(name: str = "core-loop-tests") -> None:
    global SID, _id
    SID = None
    _id = 1
    res = mcp(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": name, "version": "1.0"},
            },
        },
        timeout=20,
    )
    if res.get("error"):
        raise RuntimeError("initialize failed: %s" % res["error"])
    mcp({"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=10)


def _next_id() -> int:
    global _id
    _id += 1
    return _id


def _unwrap(value: Any) -> Any:
    cur = value
    for _ in range(6):
        if isinstance(cur, str):
            text = cur.strip()
            if text[:1] in "{[":
                try:
                    cur = json.loads(text)
                    continue
                except Exception:
                    return cur
            return cur
        if isinstance(cur, dict) and "returnValue" in cur and set(cur.keys()) <= {
            "returnValue", "jsonrpc", "id", "result", "content", "type", "text",
        }:
            cur = cur["returnValue"]
            continue
        if isinstance(cur, dict) and set(cur.keys()) == {"returnValue"}:
            cur = cur["returnValue"]
            continue
        return cur
    return cur


def call(toolset: str, tool: str, args: dict | None = None, timeout: float = 60) -> Any:
    obj = mcp(
        {
            "jsonrpc": "2.0",
            "id": _next_id(),
            "method": "tools/call",
            "params": {
                "name": "call_tool",
                "arguments": {
                    "toolset_name": toolset,
                    "tool_name": tool,
                    "arguments": args or {},
                },
            },
        },
        timeout=timeout,
    )
    if "error" in obj:
        err = obj["error"]
        raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
    result = obj.get("result", obj)
    if isinstance(result, dict) and result.get("isError"):
        content = result.get("content") or []
        text = ""
        if content and isinstance(content[0], dict):
            text = content[0].get("text") or json.dumps(content, ensure_ascii=False)
        raise RuntimeError(text or json.dumps(result, ensure_ascii=False))
    content = result.get("content") if isinstance(result, dict) else None
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and "text" in first:
            return _unwrap(first.get("text", ""))
        return _unwrap(first)
    return _unwrap(result)


class Results:
    def __init__(self) -> None:
        self.passed: list[str] = []
        self.failed: list[str] = []
        self.skipped: list[str] = []
        self.notes: list[str] = []

    def ok(self, msg: str) -> None:
        self.passed.append(msg)
        print("PASS", msg)

    def fail(self, msg: str) -> None:
        self.failed.append(msg)
        print("FAIL", msg)

    def skip(self, msg: str) -> None:
        self.skipped.append(msg)
        print("SKIP", msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)
        print("NOTE", msg)


def _num_eq(a: Any, b: Any, eps: float = 1e-3) -> bool:
    try:
        return abs(float(a) - float(b)) <= eps
    except Exception:
        return a == b


def layer_config(r: Results) -> None:
    r.note("layer=config formal CDO @ %s" % now())
    # Prefer ObjectTools get_properties on CDO; fall back per-field
    try:
        props = call(OT, "get_properties", {"instance": ref(CFG_CDO), "properties": list(FORMAL_CFG.keys())}, timeout=40)
        if not isinstance(props, dict):
            raise RuntimeError("unexpected props type %s" % type(props))
        for k, expect in FORMAL_CFG.items():
            got = props.get(k)
            if _num_eq(got, expect):
                r.ok("GameConfig.%s == %s" % (k, expect))
            else:
                r.fail("GameConfig.%s want %s got %s" % (k, expect, got))
    except Exception as e:
        # CDO path sometimes rejected; use editor py via noting failure as infra
        r.fail("GameConfig CDO read failed: %s" % str(e)[:200])
        r.note("若 CDO refPath 无效，可用编辑器 py 读 /Game/Game/Data/BP_GameConfig 默认对象")

    try:
        wprops = call(OT, "get_properties", {"instance": ref(WAVE_CDO), "properties": list(FORMAL_WAVE.keys())}, timeout=40)
        if isinstance(wprops, dict):
            for k, expect in FORMAL_WAVE.items():
                got = wprops.get(k)
                if _num_eq(got, expect):
                    r.ok("WaveSpawnerCDO.%s == %s" % (k, expect))
                else:
                    r.fail("WaveSpawnerCDO.%s want %s got %s" % (k, expect, got))
        else:
            r.fail("WaveSpawner CDO props not dict: %s" % wprops)
    except Exception as e:
        r.fail("WaveSpawner CDO read failed: %s" % str(e)[:200])


def _dump_graph(bp: str, graph_name: str) -> list[dict]:
    g = call(BP, "get_graph", {"blueprint": ref(bp), "graph_name": graph_name}, timeout=40)
    gp = g["refPath"] if isinstance(g, dict) else g
    nodes = call(BP, "find_nodes", {"graph": ref(gp), "title": ""}, timeout=90)
    if not nodes:
        return []
    if not isinstance(nodes, list):
        raise RuntimeError("find_nodes returned %s" % type(nodes))
    clean = [ref(n) for n in nodes if n is not None]
    if not clean:
        return []
    infos: list[dict] = []
    batch = 25
    for i in range(0, len(clean), batch):
        part = call(BP, "get_node_infos", {"nodes": clean[i : i + batch]}, timeout=240)
        if isinstance(part, list):
            infos.extend(part)
        elif part is None:
            raise RuntimeError("get_node_infos returned None for batch %d" % i)
        else:
            raise RuntimeError("get_node_infos unexpected %s" % type(part))
    return infos


def layer_graph(r: Results) -> None:
    r.note("layer=graph wiring @ %s" % now())
    # PickOption: must consume XP (SetXP) and bump Level (SetLevel)
    try:
        infos = _dump_graph(GM_BP, "PickOption")
        tids = [str(it.get("type_id") or "") for it in infos]
        has_set_xp = any(t.endswith("|SetXP") or t == "|SetXP" for t in tids)
        has_set_lv = any(("|SetLevel" in t or t.endswith("|SetLevel")) and "LevelUp" not in t for t in tids)
        has_consume = any("TryConsumePendingLevelUps" in t for t in tids)
        has_gate = any("SetGateMode" in t for t in tids)
        if has_set_xp:
            r.ok("PickOption has SetXP (XP consume)")
        else:
            r.fail("PickOption missing SetXP — level-up will reopen")
        if has_set_lv:
            r.ok("PickOption has SetLevel")
        else:
            r.fail("PickOption missing SetLevel")
        if has_consume:
            r.ok("PickOption calls TryConsumePendingLevelUps")
        else:
            r.fail("PickOption missing TryConsumePendingLevelUps")
        if has_gate:
            r.ok("PickOption sets GateMode")
        else:
            r.fail("PickOption missing SetGateMode")
    except Exception as e:
        r.fail("PickOption graph dump failed: %s" % str(e)[:200])

    # TryConsumePendingLevelUps exists and calls BeginLevelUp
    try:
        infos = _dump_graph(GM_BP, "TryConsumePendingLevelUps")
        tids = [str(it.get("type_id") or "") for it in infos]
        if any("BeginLevelUp" in t for t in tids):
            r.ok("TryConsumePendingLevelUps can BeginLevelUp")
        else:
            r.fail("TryConsumePendingLevelUps missing BeginLevelUp")
        vars_ = call(BP, "list_variables", {"blueprint": ref(GM_BP)}, timeout=30)
        if isinstance(vars_, list) and "GateMode" in vars_:
            r.ok("BP_GameMode has GateMode")
        else:
            r.fail("BP_GameMode missing GateMode var (got %s)" % vars_)
    except Exception as e:
        r.fail("TryConsume/GateMode check failed: %s" % str(e)[:200])

    # Gem Tick pickup distance B == 200
    try:
        infos = _dump_graph(GEM_BP, "EventGraph")
        found = False
        val = None
        for it in infos:
            tid = str(it.get("type_id") or "")
            if "float<=float" in tid:
                for p in it.get("input_pins") or []:
                    if p.get("name") == "B":
                        found = True
                        val = p.get("value")
                        break
        if not found:
            r.fail("XPGem EventGraph missing float<= distance compare")
        elif _num_eq(val, FORMAL_GEM_PICKUP_B):
            r.ok("XPGem Tick pickup distance B == %s" % FORMAL_GEM_PICKUP_B)
        else:
            r.fail("XPGem Tick pickup B want %s got %s" % (FORMAL_GEM_PICKUP_B, val))
        # ApplyPickup / DoPickup path present
        tids = [str(it.get("type_id") or "") for it in infos]
        if any("ApplyPickup" in t or "DoPickup" in t for t in tids):
            r.ok("XPGem has ApplyPickup/DoPickup")
        else:
            r.fail("XPGem missing ApplyPickup/DoPickup")
    except Exception as e:
        r.fail("XPGem graph check failed: %s" % str(e)[:200])

    # DummyEnemy has contact ApplyPlayerDamage on Tick path
    try:
        dummy = "/Game/Game/Enemies/BP_DummyEnemy.BP_DummyEnemy"
        infos = _dump_graph(dummy, "EventGraph")
        tids = [str(it.get("type_id") or "") for it in infos]
        if any("ApplyPlayerDamage" in t for t in tids):
            r.ok("DummyEnemy EventGraph calls ApplyPlayerDamage")
        else:
            r.fail("DummyEnemy missing ApplyPlayerDamage")
        vars_ = call(BP, "list_variables", {"blueprint": ref(dummy)}, timeout=30)
        for name in ("ContactDamage", "ContactInterval", "ContactRadius", "ContactCooldown"):
            if isinstance(vars_, list) and name in vars_:
                r.ok("DummyEnemy has %s" % name)
            else:
                r.fail("DummyEnemy missing %s" % name)
    except Exception as e:
        r.fail("DummyEnemy contact graph check failed: %s" % str(e)[:200])


def layer_runtime(r: Results) -> None:
    r.note("layer=runtime PIE sample @ %s" % now())
    try:
        pie = call(ED, "IsPIERunning", {}, timeout=15)
    except Exception as e:
        r.fail("IsPIERunning failed: %s" % str(e)[:160])
        return
    if not pie:
        r.skip("no PIE — runtime layer not run (will not StartPIE; enter L_Arena yourself then re-run)")
        return

    # Sample GameMode
    try:
        gm = call(
            OT,
            "get_properties",
            {
                "instance": ref(GM_PIE),
                "properties": [
                    "Health", "MaxHealth", "XP", "XPToNext", "Level", "GateMode",
                    "bLevelUpOpen", "bRunActive", "bRunEnded", "bManualPaused",
                    "RunDamageBonus", "GoldBanked",
                ],
            },
            timeout=30,
        )
        r.note("GM live: %s" % json.dumps(gm, ensure_ascii=False, default=str)[:500])
        if not isinstance(gm, dict):
            r.fail("PIE GameMode props not dict")
            return
        if gm.get("bRunActive") is True or gm.get("bRunActive") == True:
            r.ok("PIE bRunActive true")
        else:
            # may be result screen
            if gm.get("bRunEnded"):
                r.ok("PIE bRunEnded (result path reachable)")
            else:
                r.fail("PIE neither bRunActive nor bRunEnded: %s" % gm.get("bRunActive"))

        gate = gm.get("GateMode")
        if gate in (0, 1, 2, 3, 0.0, 1.0, 2.0, 3.0):
            r.ok("GateMode in {0,1,2,3} got %s" % gate)
        else:
            r.fail("GateMode unexpected %s" % gate)

        # Enemies / gems
        wave = call(
            OT,
            "get_properties",
            {"instance": ref(WAVE_CDO), "properties": ["EnemyClassNormal", "EnemyClassFast", "EnemyClassHeavy"]},
            timeout=30,
        )
        counters = {}
        spawners = [
            a
            for a in (call(SC, "find_actors", {"name": "", "tag": "", "collision_channels": [],
                                               "actor_type": ref(WAVE_CLASS)}, timeout=30) or [])
            if "UEDPIE" in str(a)
        ]
        if spawners:
            counters = call(
                OT,
                "get_properties",
                {
                    "instance": spawners[0],
                    "properties": ["TotalSpawned", "Elapsed", "CurrentInterval", "CurrentBatch", "CurrentCap"],
                },
                timeout=30,
            ) or {}
        enemy_classes = []
        if isinstance(wave, dict):
            for name in ("EnemyClassNormal", "EnemyClassFast", "EnemyClassHeavy"):
                got = wave.get(name)
                if isinstance(got, dict) and got.get("refPath"):
                    enemy_classes.append(got["refPath"])
        enemies = []
        for cls in enemy_classes:
            enemies.extend(
                call(
                    SC,
                    "find_actors",
                    {"name": "", "tag": "", "collision_channels": [], "actor_type": ref(cls)},
                    timeout=30,
                )
                or []
            )
        gems = call(SC, "find_actors", {"name": "BP_XPGem", "tag": "", "collision_channels": []}, timeout=30) or []
        ne = sum(1 for a in enemies if "UEDPIE" in str(a)) if isinstance(enemies, list) else -1
        ng = sum(1 for a in gems if "UEDPIE" in str(a)) if isinstance(gems, list) else -1

        def _int(src: Any, key: str) -> int:
            try:
                return int(src.get(key) or 0)
            except (AttributeError, TypeError, ValueError):
                return 0

        spawned = _int(counters, "TotalSpawned")
        r.note(
            "PIE enemies=%s gems=%s enemy_classes=%s spawner=%s TotalSpawned=%s Elapsed=%s 间隔=%s 每批=%s 上限=%s"
            % (ne, ng, ",".join(c.rsplit(".", 1)[-1] for c in enemy_classes) or "(读不到)",
               "yes" if spawners else "none", spawned, counters.get("Elapsed"),
               counters.get("CurrentInterval"), counters.get("CurrentBatch"), counters.get("CurrentCap"))
        )
        # 时间驱动连续刷怪：判据只看刷怪器自己的时钟与累计生成量，不看波次。
        if len(enemy_classes) != 3:
            r.fail("敌人：BP_WaveSpawner 的三类 EnemyClass 只读到 %d 个" % len(enemy_classes))
        elif not spawners:
            r.fail("敌人：PIE 场景里找不到 BP_WaveSpawner 实例，无法判连续刷怪")
        elif spawned <= 0:
            r.fail("敌人：刷怪器一个都没生成（TotalSpawned=0）")
        elif ne <= spawned:
            r.ok("敌人：场上有 %d 个，累计生成 TotalSpawned=%d（时间驱动，无波次概念）" % (ne, spawned))
        else:
            r.fail("敌人：场上 %d 个超过累计生成 TotalSpawned=%d" % (ne, spawned))

        # Document known limitation: B=200 requires walking
        r.note("gem formal B=200: idle player may not pick distant gems; that is expected, not a config fail")
    except Exception as e:
        r.fail("runtime sample failed: %s" % str(e)[:240])


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser(description="课设新核心循环测试（不自动开停 PIE）")
    ap.add_argument(
        "--layer",
        choices=["all", "config", "graph", "runtime"],
        default="all",
        help="只跑某一层；默认 all",
    )
    args = ap.parse_args()
    r = Results()
    print("core_loop_tests start", now())
    print("root", Path(__file__).resolve().parents[1])
    try:
        new_session("core-loop-tests")
    except Exception as e:
        print("INFRA MCP init failed:", e)
        return 2

    layers = []
    if args.layer == "all":
        layers = ["config", "graph", "runtime"]
    else:
        layers = [args.layer]

    for name in layers:
        if name == "config":
            layer_config(r)
        elif name == "graph":
            layer_graph(r)
        elif name == "runtime":
            layer_runtime(r)

    print("---")
    print("PASS %d  FAIL %d  SKIP %d" % (len(r.passed), len(r.failed), len(r.skipped)))
    for s in r.skipped:
        print("  skip:", s)
    if r.failed:
        print("core_loop_tests FAIL")
        return 1
    print("core_loop_tests PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
