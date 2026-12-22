# -*- coding: utf-8 -*-
"""#121 target tower editor wiring assistant.

Default mode is a pure offline dry-run: it never imports a live MCP session
and never connects to the editor. Pass --execute to connect to the editor
that owns UE_MCP_URL. Pass --graphs as well to attempt the experimental
Blueprint graph wiring draft.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "Tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import formal_defaults as F

CFG_OBJECT = "/Game/Game/Data/BP_GameConfig.BP_GameConfig"
CFG_ASSET = "/Game/Game/Data/BP_GameConfig"
CFG_CDO = "/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C"
GM_OBJECT = "/Game/Game/Core/BP_GameMode.BP_GameMode"
GM_ASSET = "/Game/Game/Core/BP_GameMode"
GM_CDO = "/Game/Game/Core/BP_GameMode.Default__BP_GameMode_C"
TOWER_FOLDER = "/Game/Game/Towers"
TOWER_NAME = "BP_TargetTower"
TOWER_ASSET = TOWER_FOLDER + "/" + TOWER_NAME
TOWER_OBJECT = TOWER_ASSET + "." + TOWER_NAME
TOWER_CDO = TOWER_FOLDER + "/BP_TargetTower.Default__BP_TargetTower_C"
TOWER_PARENT = "/Script/BigFishRoguelike.BigFishTargetTower"
TOWER_TEMPLATE_PROPERTY = "TowerClassTemplate"
TOWER_TEMPLATE_CLASS = "/Script/CoreUObject.Object"
BASE_MESH_COMPONENT = "TowerBaseMesh"
HIGHLIGHT_MESH_COMPONENT = "TowerHighlightMesh"
MESH_BASE = "/Game/Game/Art/Env/SM_Rock_SmallA.SM_Rock_SmallA"
MESH_HIGHLIGHT = "/Engine/BasicShapes/Cone.Cone"
MAT_YELLOW = "/Game/Game/Art/Env/M_Kenney_colorYellow.M_Kenney_colorYellow"
PROJECTILE_ASSET = "/Game/Game/Weapons/BP_OpeningProjectile"
PROJECTILE_OBJECT = PROJECTILE_ASSET + ".BP_OpeningProjectile"

TOWER_FIELDS = (
    "TowerCount",
    "TowerFirstSpawnTime",
    "TowerSpawnInterval",
    "TowerMaxHealth1",
    "TowerMaxHealth2",
    "TowerMaxHealth3",
    "TowerMaxHealth4",
    "TowerMaxHealth5",
    "TowerMaxHealth6",
    "TowerMaxHealth7",
    "TowerMaxHealth8",
    "TowerBladeDamageScale1",
    "TowerBladeDamageScale2",
    "TowerBladeDamageScale3",
    "TowerBladeDamageScale4",
    "TowerBladeDamageScale5",
    "TowerBladeDamageScale6",
    "TowerBladeDamageScale7",
    "TowerBladeDamageScale8",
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
    "TowerPlayerMinDistance",
    "TowerEdgeMargin",
    "TowerSpacingMin",
    "TowerHitRadius",
    "TowerRandomSeed",
)
INT_FIELDS = ("TowerCount", "TowerBuffExtraProjectiles", "TowerBuffExtraBlades", "TowerRandomSeed")
EXEC_TYPES = ("执行", "Exec")
ALL_PHASES = ("config", "tower", "gmvar", "graphs")


class Editor121Error(RuntimeError):
    pass


def emit(text: str) -> None:
    print(text, flush=True)


def require(condition: object, message: str) -> None:
    if not condition:
        raise Editor121Error(message)


def norm(text: object) -> str:
    return str(text or "").replace(" ", "").replace("_", "").lower()


def tail(type_id: object) -> str:
    return str(type_id or "").split("|")[-1]


def resolve_ref(by: dict, ref: str) -> str:
    if ref in by:
        return ref
    short = ref.rsplit(".", 1)[-1]
    hits = [k for k in by if k.rsplit(".", 1)[-1] == short]
    if len(hits) == 1:
        return hits[0]
    raise Editor121Error("图中找不到节点 %s" % ref)


def pin_index(pin: dict) -> int:
    try:
        return int((pin.get("pin_id") or {}).get("index_id"))
    except (TypeError, ValueError):
        return -1


def pin_desc(node_ref: str, direction: str, pin: dict) -> dict:
    return {"node": {"refPath": node_ref}, "direction": direction, "index_id": pin_index(pin)}


def exec_outgoing(by: dict, ref: str) -> list[tuple[dict, str, int]]:
    out = []
    for pin in (by.get(ref) or {}).get("output_pins") or []:
        if str(pin.get("type_id") or "") not in EXEC_TYPES:
            continue
        for conn in pin.get("connected_pins") or []:
            target = str((conn.get("node") or {}).get("refPath") or "")
            if target:
                out.append((pin, target, int(conn.get("index_id") or 0)))
    return out


def exec_input_pin(info: dict) -> dict | None:
    for pin in (info or {}).get("input_pins") or []:
        if str(pin.get("type_id") or "") in EXEC_TYPES:
            return pin
    return None


def output_named(info: dict, name: str) -> dict | None:
    for pin in (info or {}).get("output_pins") or []:
        if str(pin.get("name")) == name:
            return pin
    return None


def input_named(info: dict, name: str) -> dict | None:
    for pin in (info or {}).get("input_pins") or []:
        if str(pin.get("name")) == name:
            return pin
    return None


def input_contains(info: dict, *parts: str) -> list[dict]:
    needles = [norm(p) for p in parts]
    hits = []
    for pin in (info or {}).get("input_pins") or []:
        if str(pin.get("type_id") or "") in EXEC_TYPES:
            continue
        name = norm(pin.get("name"))
        if any(needle and needle in name for needle in needles):
            hits.append(pin)
    return hits


def output_contains(info: dict, *parts: str) -> list[dict]:
    needles = [norm(p) for p in parts]
    hits = []
    for pin in (info or {}).get("output_pins") or []:
        if str(pin.get("type_id") or "") in EXEC_TYPES:
            continue
        name = norm(pin.get("name"))
        if any(needle and needle in name for needle in needles):
            hits.append(pin)
    return hits


def exec_reachable(by: dict, starts: list[str]) -> list[str]:
    seen: list[str] = []
    queue = [s for s in starts if s]
    while queue:
        cur = queue.pop(0)
        if not cur or cur in seen:
            continue
        seen.append(cur)
        for _pin, target, _idx in exec_outgoing(by, cur):
            if target not in seen:
                queue.append(target)
    return seen


def exec_distances(by: dict, starts: list[str]) -> dict:
    dist: dict = {}
    queue = [(s, 0) for s in starts if s]
    while queue:
        cur, depth = queue.pop(0)
        if cur in dist:
            continue
        dist[cur] = depth
        for _pin, target, _idx in exec_outgoing(by, cur):
            if target not in dist:
                queue.append((target, depth + 1))
    return dist


def find_entry_nodes(by: dict, graph_name: str) -> list[str]:
    return [ref for ref, info in by.items() if tail(info.get("type_id")) == graph_name]


def find_return_nodes(by: dict) -> list[str]:
    hits = []
    for ref, info in by.items():
        tid = str(info.get("type_id") or "")
        if tail(tid) in ("ReturnNode", "返回节点") or "functionresult" in tid.lower():
            hits.append(ref)
    return hits


def common_tail_after_refreshes(by: dict) -> str | None:
    refresh = [ref for ref, info in by.items() if tail(info.get("type_id")) == "RefreshXPToNext"]
    if not refresh:
        return None
    reach = []
    dists = []
    for ref in refresh:
        starts = [target for _pin, target, _idx in exec_outgoing(by, ref)]
        if not starts:
            return None
        reach.append(set(exec_reachable(by, starts)))
        dists.append(exec_distances(by, starts))
    common = set.intersection(*reach) if reach else set()
    if not common:
        return None
    return min(common, key=lambda node: sum(d.get(node, 999) for d in dists))


def world_context_source(by: dict) -> dict | None:
    names = ("FillUpgradeOptions", "ApplyUpgradeOption", "RefreshXPToNext", "RefreshOpeningFireTimer")
    for ref, info in by.items():
        if tail(info.get("type_id")) not in names:
            continue
        for pin in info.get("input_pins") or []:
            if "worldcontext" not in norm(pin.get("name")) and "上下文" not in str(pin.get("name")):
                continue
            conns = pin.get("connected_pins") or []
            if not conns:
                continue
            conn = conns[0]
            src = str((conn.get("node") or {}).get("refPath") or "")
            if not src:
                continue
            src_info = by.get(src) or {}
            src_idx = int(conn.get("index_id") or 0)
            src_pin_name = ""
            for out_pin in src_info.get("output_pins") or []:
                if pin_index(out_pin) == src_idx:
                    src_pin_name = str(out_pin.get("name") or "")
                    break
            return {
                "ref": src,
                "type_id": str(src_info.get("type_id") or ""),
                "index_id": src_idx,
                "pin_name": src_pin_name,
                "input_pin_name": str(pin.get("name") or ""),
            }
    return None


def field_plan() -> dict:
    plan = {}
    for name in TOWER_FIELDS:
        require(name in F.FORMAL_CFG, "FORMAL_CFG 缺塔字段 %s" % name)
        value = F.FORMAL_CFG[name]
        plan[name] = ("int" if name in INT_FIELDS else "float", value)
    return plan


def print_dry_run(phases: list[str], graphs: bool) -> None:
    emit("DRY-RUN 仅打印计划，不导入 mcp_ue、不连接编辑器、不写任何文件")
    emit("将执行阶段: " + ", ".join(phases))
    fields = field_plan()
    emit("")
    emit("[config] %s" % CFG_OBJECT)
    emit("  将补齐 %d 个 BP_GameConfig 字段（已有同名变量则跳过创建），写入正式值后编译保存并读回校验:" % len(TOWER_FIELDS))
    for name in TOWER_FIELDS:
        kind, value = fields[name]
        emit("  - %s (%s) = %s" % (name, kind, value))
    emit("  安全: 只对上述 %d 个字段 set_properties；改前快照其他成员，改后逐个比对不变；仅 save_assets([BP_GameConfig])" % len(TOWER_FIELDS))
    emit("")
    emit("[tower] %s" % TOWER_OBJECT)
    emit("  若资产不存在则先建 /Game/Game/Towers 再 create(parent=%s)" % TOWER_PARENT)
    emit("  添加并读回校验: %s (StaticMesh %s, Material %s, Collision NoCollision)" % (BASE_MESH_COMPONENT, MESH_BASE, MAT_YELLOW))
    emit("  添加并读回校验: %s (StaticMesh %s, Material %s, Collision NoCollision)" % (HIGHLIGHT_MESH_COMPONENT, MESH_HIGHLIGHT, MAT_YELLOW))
    emit("  只改上述组件；外观缩放/摆位仍需 Editor 人工目视调整。仅 save_assets([BP_TargetTower])")
    emit("")
    emit("[gmvar] %s" % GM_OBJECT)
    emit("  add_object_variable %s : UObject 对象引用（Actor 类型变量会被引擎标为不可在 CDO 改默认值）" % TOWER_TEMPLATE_PROPERTY)
    emit("  set default -> BP_TargetTower CDO；C++ TickTowerTimeline 读 TowerClass(FClassProperty) 或 TowerClassTemplate(object) 后 Cast<ABigFishTargetTower>")
    emit("  安全: 改前快照已有成员/值，改后读回并确认其他字段不变；仅 save_assets([BP_GameMode])")
    emit("")
    emit("[graphs] 仅 --graphs 时执行（实验性蓝图图接线草案，需人工确认）")
    emit("  1. PickOption 在 HideLevelUp 之后插 IsTowerRewardOpen → Branch；then → PickTowerRewardOption(Slot) → TryConsumePendingLevelUps；else 接回原 SetXP→SetLevel→RefreshXPToNext 链（入口与普通三条 Apply 链不变）")
    emit("  2. 新建 BeginTowerReward 函数图: TryBeginTowerReward(Self) → Branch → then 调既有 BeginLevelUp；else 直接返回")
    emit("     C++ FillUpgradeOptions 在 bTowerRewardOpen=true 时直接返回 true，保留已填的塔选项，不重抽普通卡")
    emit("     BeginLevelUp 成功后沿用原门控/LevelUpView/ShowLevelUp 尾链；不扣 XP、不加 Level")
    emit("  3. BP_OpeningProjectile: 敌方 Cast 失败后新增 CastToBigFishTargetTower（then 接回 bHitDone Branch），DealPlayerDamage.Target 改接 OtherActor，使导弹/分裂弹也能打有 TakeHit 的塔；非敌非塔仍不处理")
    emit("  4. 图阶段先做只读预检；任何节点/引脚不匹配即抛错停止，不写半张图")
    emit("")
    emit("实际执行: python Tools/editor_121_target_tower.py --execute [--graphs] [--only config,tower,gmvar,graphs]")
    emit("执行前要求: 独占编辑器、IsPIERunning=False、目标资产无未保存修改；脚本会先备份 uasset 与图快照到 Tools/out/editor121-backup-*")
    if not graphs and "graphs" not in phases:
        emit("注意: 未选 --graphs 时不会改任何蓝图图接线。")
    emit("DRY-RUN OK")


class Session:
    def __init__(self, mcp):
        import mcp_ue as U

        self.U = U
        self.mcp = mcp
        self.backup_dir = None
        self.saved: list[str] = []

    def call(self, toolset: str, tool: str, args: dict | None = None, timeout: int = 120):
        U = self.U
        try:
            return U.unwrap(self.mcp.call(toolset, tool, args or {}, timeout))
        except U.McpError as exc:
            raise Editor121Error("%s.%s: %s" % (toolset.rsplit(".", 1)[-1], tool, exc)) from exc

    def exists(self, asset_path: str) -> bool:
        return bool(self.call(self.U.TS_ASSET, "exists", {"path": asset_path}, 60))

    def is_dirty(self, asset_path: str) -> bool:
        val = self.call(self.U.TS_ASSET, "is_dirty", {"asset_path": asset_path}, 60)
        return bool(self.U.truthy(val))

    def save(self, assets: list[str]) -> None:
        assets = [a for a in assets if a]
        require(bool(assets), "save_assets 空列表禁止")
        ok = self.call(self.U.TS_ASSET, "save_assets", {"asset_paths": assets}, 300)
        require(bool(ok), "save_assets 未确认: %s" % assets)
        self.saved.extend(assets)

    def compile_bp(self, bp_ref: str) -> None:
        self.call(self.U.TS_BP, "compile_blueprint", {"blueprint": {"refPath": bp_ref}, "warnings_as_errors": False}, 300)

    def bp_vars(self, bp_ref: str) -> list[str]:
        res = self.call(self.U.TS_BP, "list_variables", {"blueprint": {"refPath": bp_ref}}, 120) or []
        names = []
        for item in res:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                names.append(str(item.get("name") or ""))
        return [n for n in names if n]

    def get_values(self, ref: str, names: list[str]) -> dict:
        if not names:
            return {}
        res = self.call(self.U.TS_OBJECT, "get_properties", {"instance": {"refPath": ref}, "properties": list(names)}, 120)
        if isinstance(res, str):
            res = json.loads(res)
        require(isinstance(res, dict), "get_properties(%s) 返回非字典" % ref)
        return res

    def set_values(self, ref: str, values: dict) -> None:
        ok = self.call(self.U.TS_OBJECT, "set_properties", {"instance": {"refPath": ref}, "values": json.dumps(values, ensure_ascii=False)}, 120)
        require(self.U.truthy(ok), "set_properties(%s) 未确认" % ref)

    def default_object(self, bp_ref: str) -> str:
        res = self.call(self.U.TS_BP, "get_default_object", {"blueprint": {"refPath": bp_ref}}, 120)
        out = self.U.ref_path(res)
        require(bool(out), "get_default_object(%s) 为空" % bp_ref)
        return out

    def graph_infos(self, bp_ref: str, graph: str) -> list[dict]:
        graph_ref = bp_ref + ":" + graph
        nodes = self.call(self.U.TS_BP, "find_nodes", {"graph": {"refPath": graph_ref}, "title": "", "entry_points_only": False}, 300) or []
        refs = [self.U.ref_path(n) for n in nodes if isinstance(n, dict)]
        if not refs:
            return []
        infos = self.call(self.U.TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900) or []
        return [i for i in infos if isinstance(i, dict)]

    def by_ref(self, bp_ref: str, graph: str) -> dict:
        return {self.U.ref_path(i.get("node")): i for i in self.graph_infos(bp_ref, graph)}

    def list_graphs(self, bp_ref: str) -> list[str]:
        res = self.call(self.U.TS_BP, "list_graphs", {"blueprint": {"refPath": bp_ref}}, 120) or []
        return [self.U.ref_path(x) for x in res]

    def find_node_types(self, graph_ref: str, keyword: str) -> list[str]:
        res = self.call(self.U.TS_BP, "find_node_types", {"graph": {"refPath": graph_ref}, "type_id_filter": keyword, "context_pins": []}, 90) or []
        out = []
        for item in res:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                out.append(str(item.get("type_id") or item.get("name") or ""))
        return out

    def choose_node_type(self, graph_ref: str, name: str, by: dict | None = None) -> str:
        if by:
            for info in by.values():
                if tail(info.get("type_id")) == name:
                    return str(info.get("type_id"))
        types = self.find_node_types(graph_ref, name)
        exact = [t for t in types if tail(t) == name]
        if len(exact) == 1:
            return exact[0]
        if len(types) == 1:
            return types[0]
        raise Editor121Error("无法唯一确定节点类型 %s（候选=%s）" % (name, types[:12]))

    def create_node(self, graph_ref: str, type_id: str, x: int, y: int) -> str:
        res = self.call(self.U.TS_BP, "create_node", {"graph": {"refPath": graph_ref}, "type_id": type_id, "pos": {"x": x, "y": y}}, 90)
        ref = self.U.ref_path(res)
        require(bool(ref), "create_node(%s) 未返回节点" % type_id)
        return ref

    def connect(self, out_desc: dict, in_desc: dict) -> None:
        self.call(self.U.TS_BP, "connect_pins", {"output_pin": out_desc, "input_pin": in_desc}, 90)

    def break_link(self, out_desc: dict, in_desc: dict) -> None:
        self.call(self.U.TS_BP, "break_pins", {"output_pin": out_desc, "input_pin": in_desc}, 90)

    def read_dsl(self, bp_ref: str, graph: str) -> str:
        res = self.call(self.U.TS_BP, "read_graph_dsl", {"graph": {"refPath": bp_ref + ":" + graph}}, 300)
        return res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)


def read_snapshot(session: Session) -> dict:
    U = session.U
    snap: dict = {}
    cfg_vars = session.bp_vars(CFG_OBJECT)
    snap["cfg_vars"] = cfg_vars
    snap["cfg_values"] = session.get_values(CFG_CDO, cfg_vars)
    gm_vars = session.bp_vars(GM_OBJECT)
    snap["gm_vars"] = gm_vars
    gm_values = {}
    for name in gm_vars:
        try:
            got = session.get_values(GM_CDO, [name])
            if name in got:
                gm_values[name] = got[name]
        except Editor121Error:
            pass
    snap["gm_values"] = gm_values
    snap["tower_exists"] = session.exists(TOWER_ASSET)
    if snap["tower_exists"]:
        snap["tower_parent"] = U.ref_path(session.call(U.TS_BP, "get_parent", {"blueprint": {"refPath": TOWER_OBJECT}}, 60))
    graphs = {}
    for graph in ("PickOption", "BeginLevelUp", "EventGraph"):
        if not any(g.endswith(":" + graph) for g in session.list_graphs(GM_OBJECT)):
            continue
        try:
            infos = session.graph_infos(GM_OBJECT, graph)
            texts = []
            for info in infos:
                texts.append(
                    {
                        "ref": U.ref_path(info.get("node")),
                        "type_id": info.get("type_id"),
                        "input_pins": [
                            {"name": p.get("name"), "type_id": p.get("type_id"), "connected": len(p.get("connected_pins") or [])}
                            for p in info.get("input_pins") or []
                        ],
                        "output_pins": [
                            {"name": p.get("name"), "type_id": p.get("type_id"), "connected": len(p.get("connected_pins") or [])}
                            for p in info.get("output_pins") or []
                        ],
                    }
                )
            graphs[graph] = {"nodes": texts, "dsl": session.read_dsl(GM_OBJECT, graph)}
        except Editor121Error as exc:
            graphs[graph] = {"error": str(exc)}
    snap["graphs"] = graphs
    return snap


def make_backup(session: Session, tag: str) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = ROOT / "Tools" / "out" / ("editor121-backup-%s%s" % (stamp, ("-" + tag) if tag else ""))
    folder.mkdir(parents=True, exist_ok=False)
    files = [
        ROOT / "Content" / "Game" / "Data" / "BP_GameConfig.uasset",
        ROOT / "Content" / "Game" / "Core" / "BP_GameMode.uasset",
        ROOT / "Content" / "Game" / "Towers" / "BP_TargetTower.uasset",
        ROOT / "Content" / "Game" / "Weapons" / "BP_OpeningProjectile.uasset",
    ]
    copied = []
    for src in files:
        if src.is_file():
            dst = folder / src.name
            shutil.copy2(src, dst)
            copied.append(str(dst))
    snap = read_snapshot(session)
    (folder / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "copied.txt").write_text("\n".join(copied), encoding="utf-8")
    session.backup_dir = folder
    emit("BACKUP %s files=%d snapshot=snapshot.json" % (folder, len(copied)))
    return folder


def values_equal(a: object, b: object) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    try:
        return abs(float(a) - float(b)) <= 1e-6
    except (TypeError, ValueError):
        return a == b


def snapshot_unrelated(snapshot: dict, names: list[str], data: dict) -> dict:
    return {n: data.get(n) for n in names if n not in snapshot}


def phase_config(session: Session) -> None:
    emit("[config] start")
    before_vars = session.bp_vars(CFG_OBJECT)
    before_values = session.get_values(CFG_CDO, before_vars)
    fields = field_plan()
    missing = [f for f in TOWER_FIELDS if f not in before_vars]
    for name in missing:
        session.call(
            session.U.TS_BP,
            "add_variable",
            {"blueprint": {"refPath": CFG_OBJECT}, "name": name, "type_name": fields[name][0]},
            120,
        )
    emit("config add_variable=%d (already=%d)" % (len(missing), len(TOWER_FIELDS) - len(missing)))
    after_add = session.bp_vars(CFG_OBJECT)
    lack = [f for f in TOWER_FIELDS if f not in after_add]
    require(not lack, "BP_GameConfig 加字段后仍缺: %s" % lack)
    session.compile_bp(CFG_OBJECT)
    values = {name: fields[name][1] for name in TOWER_FIELDS}
    session.set_values(CFG_CDO, values)
    read1 = session.get_values(CFG_CDO, list(TOWER_FIELDS))
    bad = [name for name in TOWER_FIELDS if name not in read1 or not values_equal(read1[name], fields[name][1])]
    require(not bad, "BP_GameConfig 写入后读回不符: %s" % bad)
    unrelated = [n for n in before_vars if n not in TOWER_FIELDS]
    after_values = session.get_values(CFG_CDO, unrelated)
    changed = [n for n in unrelated if n not in after_values or not values_equal(after_values[n], before_values[n])]
    require(not changed, "BP_GameConfig 无关字段被改: %s" % changed)
    session.save([CFG_ASSET])
    read2 = session.get_values(CFG_CDO, list(TOWER_FIELDS))
    bad2 = [name for name in TOWER_FIELDS if name not in read2 or not values_equal(read2[name], fields[name][1])]
    require(not bad2, "BP_GameConfig 保存后读回不符: %s" % bad2)
    require(not session.is_dirty(CFG_ASSET), "BP_GameConfig 保存后仍 dirty")
    emit("config OK fields=%d unrelated_unchanged=%d saved=%s" % (len(TOWER_FIELDS), len(unrelated), CFG_ASSET))


def component_ref(session: Session, bp_cdo: str, name: str) -> str:
    comps = session.call(session.U.TS_ACTOR, "get_components", {"actor": {"refPath": bp_cdo}}, 120) or []
    for comp in comps:
        ref = session.U.ref_path(comp)
        if ref.endswith(":" + name + "_GEN_VARIABLE") or ref.endswith("." + name) or ref.endswith(":" + name):
            return ref
    return ""


def configure_mesh_component(session: Session, ref: str, mesh: str, material: str, name: str) -> None:
    variants = (
        {"StaticMesh": {"refPath": mesh}, "OverrideMaterials": [{"refPath": material}]},
        {"staticMesh": {"refPath": mesh}, "overrideMaterials": [{"refPath": material}]},
    )
    passed = False
    last = ""
    for vals in variants:
        try:
            ok = session.call(session.U.TS_OBJECT, "set_properties", {"instance": {"refPath": ref}, "values": json.dumps(vals, ensure_ascii=False)}, 120)
        except Editor121Error as exc:
            last = str(exc)
            continue
        if not session.U.truthy(ok):
            last = "set_properties=false"
            continue
        got = session.get_values(ref, ["StaticMesh", "OverrideMaterials"])
        blob = json.dumps(got, ensure_ascii=False)
        if mesh.split("/")[-1].split(".")[0] in blob:
            passed = True
            break
        last = "readback=" + blob[:300]
    require(passed, "塔组件 %s 网格/材质设置或读回失败: %s" % (name, last))
    collision_ok = False
    for key in ("BodyInstance", "bodyInstance"):
        try:
            ok = session.call(session.U.TS_OBJECT, "set_properties", {"instance": {"refPath": ref}, "values": json.dumps({key: {"collisionEnabled": "NoCollision", "collisionProfileName": "NoCollision"}}, ensure_ascii=False)}, 120)
        except Editor121Error as exc:
            last = str(exc)
            continue
        if not session.U.truthy(ok):
            last = "set_properties=false"
            continue
        got = session.get_values(ref, ["bodyInstance"])
        body = got.get("bodyInstance") if isinstance(got.get("bodyInstance"), dict) else got
        if body.get("collisionEnabled") == "NoCollision":
            collision_ok = True
            break
        last = "collisionReadback=" + json.dumps(got, ensure_ascii=False)[:300]
    require(collision_ok, "塔组件 %s 碰撞设置/读回失败: %s" % (name, last))
    emit("tower component %s OK mesh=%s collision=NoCollision" % (name, mesh.split("/")[-1]))


def phase_tower(session: Session) -> None:
    emit("[tower] start")
    exists = session.exists(TOWER_ASSET)
    if not exists:
        folders = session.call(session.U.TS_ASSET, "list_folders", {"root_path": "/Game/Game", "recursive": True}, 120) or []
        folder_paths = [session.U.ref_path(f) if isinstance(f, dict) else str(f) for f in folders]
        if TOWER_FOLDER not in folder_paths and not any(str(p).endswith(TOWER_FOLDER) for p in folder_paths):
            ok = session.call(session.U.TS_ASSET, "create_folder", {"path": TOWER_FOLDER}, 90)
            emit("tower create_folder %s -> %s" % (TOWER_FOLDER, ok))
        created = session.call(
            session.U.TS_BP,
            "create",
            {"folder_path": TOWER_FOLDER, "asset_name": TOWER_NAME, "asset_type": {"refPath": TOWER_PARENT}},
            180,
        )
        emit("tower create -> %s" % session.U.ref_path(created))
        require(session.exists(TOWER_ASSET), "BP_TargetTower 创建后不存在")
    parent = session.U.ref_path(session.call(session.U.TS_BP, "get_parent", {"blueprint": {"refPath": TOWER_OBJECT}}, 60))
    require(parent == TOWER_PARENT, "BP_TargetTower 父类=%s，应为 %s" % (parent, TOWER_PARENT))
    session.compile_bp(TOWER_OBJECT)
    cdo = session.default_object(TOWER_OBJECT)
    vars_ = session.bp_vars(TOWER_OBJECT)
    emit("tower parent OK vars=%d cdo=%s" % (len(vars_), cdo))
    for comp_name, mesh in ((BASE_MESH_COMPONENT, MESH_BASE), (HIGHLIGHT_MESH_COMPONENT, MESH_HIGHLIGHT)):
        ref = component_ref(session, cdo, comp_name)
        if not ref:
            added = session.call(
                session.U.TS_ACTOR,
                "add_component",
                {"owner": {"refPath": TOWER_OBJECT}, "component_type": {"refPath": "/Script/Engine.StaticMeshComponent"}, "name": comp_name},
                120,
            )
            emit("tower add_component %s -> %s" % (comp_name, session.U.ref_path(added)))
            session.compile_bp(TOWER_OBJECT)
            cdo = session.default_object(TOWER_OBJECT)
            ref = component_ref(session, cdo, comp_name)
        require(bool(ref), "BP_TargetTower 找不到组件 %s" % comp_name)
        configure_mesh_component(session, ref, mesh, MAT_YELLOW, comp_name)
    session.compile_bp(TOWER_OBJECT)
    cdo = session.default_object(TOWER_OBJECT)
    for comp_name in (BASE_MESH_COMPONENT, HIGHLIGHT_MESH_COMPONENT):
        require(bool(component_ref(session, cdo, comp_name)), "保存前 BP_TargetTower 缺组件 %s" % comp_name)
    session.save([TOWER_ASSET])
    require(not session.is_dirty(TOWER_ASSET), "BP_TargetTower 保存后仍 dirty")
    emit("tower OK saved=%s" % TOWER_ASSET)


def phase_gmvar(session: Session) -> None:
    emit("[gmvar] start")
    before_vars = session.bp_vars(GM_OBJECT)
    before_values = {}
    for name in before_vars:
        try:
            got = session.get_values(GM_CDO, [name])
            if name in got:
                before_values[name] = got[name]
        except Editor121Error:
            pass
    def property_schema(name: str) -> dict:
        props = session.call(session.U.TS_OBJECT, "list_properties", {"instance": {"refPath": GM_CDO}}, 120) or {}
        for key, val in props.items():
            if str(key).lower() == name.lower() and isinstance(val, dict):
                return val
        return {}

    before_types = {n: str((property_schema(n) or {}).get("title") or "") for n in before_vars}
    need_add = TOWER_TEMPLATE_PROPERTY not in before_vars
    if TOWER_TEMPLATE_PROPERTY in before_vars and before_types.get(TOWER_TEMPLATE_PROPERTY) != TOWER_TEMPLATE_CLASS:
        session.call(
            session.U.TS_BP,
            "remove_variable",
            {"blueprint": {"refPath": GM_OBJECT}, "name": TOWER_TEMPLATE_PROPERTY},
            120,
        )
        session.compile_bp(GM_OBJECT)
        before_vars = [n for n in before_vars if n != TOWER_TEMPLATE_PROPERTY]
        emit("gmvar replace %s old_type=%s new_type=%s" % (TOWER_TEMPLATE_PROPERTY, before_types.get(TOWER_TEMPLATE_PROPERTY, "?"), TOWER_TEMPLATE_CLASS))
        need_add = True
    if need_add:
        session.call(
            session.U.TS_BP,
            "add_object_variable",
            {
                "blueprint": {"refPath": GM_OBJECT},
                "name": TOWER_TEMPLATE_PROPERTY,
                "object_class": {"refPath": TOWER_TEMPLATE_CLASS},
            },
            120,
        )
        emit("gmvar added %s" % TOWER_TEMPLATE_PROPERTY)
        session.compile_bp(GM_OBJECT)
    after_vars = session.bp_vars(GM_OBJECT)
    require(TOWER_TEMPLATE_PROPERTY in after_vars, "BP_GameMode 缺变量 %s" % TOWER_TEMPLATE_PROPERTY)
    after_schema = property_schema(TOWER_TEMPLATE_PROPERTY)
    require(str(after_schema.get("title") or "") == TOWER_TEMPLATE_CLASS, "TowerClassTemplate 类型=%s，无法写 CDO 默认值" % (after_schema or {}))
    require(session.exists(TOWER_ASSET), "请先执行 tower 阶段创建 BP_TargetTower")
    tower_cdo = session.default_object(TOWER_OBJECT)
    variants = (
        {"refPath": tower_cdo},
        tower_cdo,
    )
    set_ok = False
    last = ""
    for val in variants:
        try:
            ok = session.call(
                session.U.TS_OBJECT,
                "set_properties",
                {"instance": {"refPath": GM_CDO}, "values": json.dumps({TOWER_TEMPLATE_PROPERTY: val}, ensure_ascii=False)},
                120,
            )
        except Editor121Error as exc:
            last = str(exc)
            continue
        if not session.U.truthy(ok):
            last = "set_properties=false"
            continue
        got = session.get_values(GM_CDO, [TOWER_TEMPLATE_PROPERTY]).get(TOWER_TEMPLATE_PROPERTY)
        if tower_cdo in json.dumps(got, ensure_ascii=False):
            set_ok = True
            break
        last = "readback=" + json.dumps(got, ensure_ascii=False)[:200]
    require(set_ok, "TowerClassTemplate 默认值写入/读回失败: %s" % last)
    check_names = [n for n in before_vars if n not in (TOWER_TEMPLATE_PROPERTY,)]
    after_values = {}
    for name in check_names:
        got = session.get_values(GM_CDO, [name])
        if name in got:
            after_values[name] = got[name]
    changed = [n for n in after_values if n in before_values and json.dumps(after_values[n], sort_keys=True, ensure_ascii=False) != json.dumps(before_values[n], sort_keys=True, ensure_ascii=False)]
    require(not changed, "BP_GameMode 无关字段被改: %s" % changed)
    session.save([GM_ASSET])
    got = session.get_values(GM_CDO, [TOWER_TEMPLATE_PROPERTY]).get(TOWER_TEMPLATE_PROPERTY)
    require(tower_cdo in json.dumps(got, ensure_ascii=False), "BP_GameMode 保存后 TowerClassTemplate 读回不符")
    require(not session.is_dirty(GM_ASSET), "BP_GameMode 保存后仍 dirty")
    emit("gmvar OK %s->%s saved=%s checked_unrelated=%d" % (TOWER_TEMPLATE_PROPERTY, tower_cdo, GM_ASSET, len(after_values)))


def _preflight_or_none(session: Session, graph_name: str) -> dict:
    by = session.by_ref(GM_OBJECT, graph_name)
    require(bool(by), "读不到 BP_GameMode:%s 节点" % graph_name)
    return by


def _pick_slot_index_input(info: dict) -> dict:
    hits = input_contains(info, "slotindex")
    if not hits:
        hits = input_contains(info, "slot")
    require(len(hits) == 1, "PickTowerRewardOption 找不到唯一 SlotIndex 输入引脚: %s" % [p.get("name") for p in (info.get("input_pins") or [])])
    return hits[0]


def _world_context_input(info: dict) -> dict | None:
    hits = input_contains(info, "worldcontext")
    if not hits:
        hits = input_contains(info, "上下文")
    return hits[0] if hits else None


def _connect_input_to_source(session: Session, new_ref: str, new_info: dict, src: dict) -> None:
    pin = _world_context_input(new_info)
    if not pin:
        return
    desc = pin_desc(new_ref, "EGPD_Input", pin)
    session.connect({"node": {"refPath": src["ref"]}, "direction": "EGPD_Output", "index_id": src["index_id"]}, desc)


def phase_graph_pick(session: Session) -> None:
    emit("[graphs] PickOption preflight")
    require(session.exists(TOWER_ASSET), "tower 阶段未完成：缺 BP_TargetTower")
    require(TOWER_TEMPLATE_PROPERTY in session.bp_vars(GM_OBJECT), "gmvar 阶段未完成：缺 %s" % TOWER_TEMPLATE_PROPERTY)
    by = _preflight_or_none(session, "PickOption")
    existing = [r for r, i in by.items() if tail(i.get("type_id")) in ("PickTowerRewardOption", "IsTowerRewardOpen")]
    if existing:
        emit("[graphs] PickOption 已有塔相关节点，视为已接线，跳过（请人工核对）")
        return
    entries = find_entry_nodes(by, "PickOption")
    require(len(entries) == 1, "PickOption 入口节点数=%d" % len(entries))
    entry = entries[0]
    entry_info = by[entry]
    index_pins = output_contains(entry_info, "index", "slot")
    require(len(index_pins) >= 1, "PickOption 入口找不到 Index/Slot 输出引脚: %s" % [p.get("name") for p in entry_info.get("output_pins") or []])
    index_pin = index_pins[0]
    applies = [r for r, i in by.items() if tail(i.get("type_id")) == "ApplyUpgradeOption"]
    require(len(applies) == 3, "PickOption 的 ApplyUpgradeOption 节点数=%d，应为 3" % len(applies))
    hides = [r for r, i in by.items() if tail(i.get("type_id")) == "HideLevelUp"]
    require(len(hides) == 1, "PickOption 的 HideLevelUp 节点数=%d，应为 1" % len(hides))
    hide = hides[0]
    hide_execs = [p for p in by[hide].get("output_pins") or [] if str(p.get("type_id") or "") in EXEC_TYPES]
    require(len(hide_execs) == 1, "HideLevelUp 执行输出数=%d" % len(hide_execs))
    hide_exec = hide_execs[0]
    after_hide_targets = [str((c.get("node") or {}).get("refPath") or "") for c in hide_exec.get("connected_pins") or []]
    after_hide_targets = [t for t in after_hide_targets if t]
    require(len(after_hide_targets) == 1, "HideLevelUp 执行后继数=%d，应为 1" % len(after_hide_targets))
    after_hide = after_hide_targets[0]
    after_exec_in = exec_input_pin(by.get(after_hide) or {})
    require(after_exec_in is not None, "HideLevelUp 后继缺执行输入")
    after_types = [tail((by.get(r) or {}).get("type_id")) for r in exec_reachable(by, [after_hide])]
    require("RefreshXPToNext" in after_types and after_types.count("ApplyUpgradeOption") == 3, "HideLevelUp 之后不是原普通升级链，需人工接线")
    tries = [r for r, i in by.items() if tail(i.get("type_id")) == "TryConsumePendingLevelUps"]
    require(bool(tries), "PickOption 找不到 TryConsumePendingLevelUps 节点")
    graph_ref = GM_OBJECT + ":PickOption"
    try_type = session.choose_node_type(graph_ref, "TryConsumePendingLevelUps")
    branch_type = session.choose_node_type(graph_ref, "Branch", by)
    isopen_type = session.choose_node_type(graph_ref, "IsTowerRewardOpen")
    pick_type = session.choose_node_type(graph_ref, "PickTowerRewardOption")
    emit("[graphs] PickOption preflight OK hide=%s next=%s try=%s" % (hide.rsplit(".", 1)[-1], after_hide.rsplit(".", 1)[-1], tail(try_type)))

    is_ref = session.create_node(graph_ref, isopen_type, 1200, 600)
    branch_ref = session.create_node(graph_ref, branch_type, 1400, 600)
    pick_ref = session.create_node(graph_ref, pick_type, 1700, 760)
    try_ref = session.create_node(graph_ref, try_type, 1950, 760)
    by = session.by_ref(GM_OBJECT, "PickOption")
    is_ref = resolve_ref(by, is_ref)
    branch_ref = resolve_ref(by, branch_ref)
    pick_ref = resolve_ref(by, pick_ref)
    try_ref = resolve_ref(by, try_ref)
    is_info = by[is_ref]
    branch_info = by[branch_ref]
    pick_info = by[pick_ref]
    try_info = by[try_ref]
    ret_pin = output_named(is_info, "ReturnValue")
    require(ret_pin is not None, "IsTowerRewardOpen 输出缺 ReturnValue")
    cond_pin = input_named(branch_info, "Condition")
    require(cond_pin is not None, "Branch 输入缺 Condition")
    session.connect(pin_desc(is_ref, "EGPD_Output", ret_pin), pin_desc(branch_ref, "EGPD_Input", cond_pin))
    branch_exec_in = exec_input_pin(branch_info)
    require(branch_exec_in is not None, "Branch 缺执行输入")
    then_pin = output_named(branch_info, "then")
    else_pin = output_named(branch_info, "else")
    require(then_pin is not None and else_pin is not None, "Branch 缺 then/else 输出")
    session.break_link(pin_desc(hide, "EGPD_Output", hide_exec), pin_desc(after_hide, "EGPD_Input", after_exec_in))
    session.connect(pin_desc(hide, "EGPD_Output", hide_exec), pin_desc(branch_ref, "EGPD_Input", branch_exec_in))
    session.connect(pin_desc(branch_ref, "EGPD_Output", else_pin), pin_desc(after_hide, "EGPD_Input", after_exec_in))
    pick_exec_in = exec_input_pin(pick_info)
    require(pick_exec_in is not None, "PickTowerRewardOption 缺执行输入")
    session.connect(pin_desc(branch_ref, "EGPD_Output", then_pin), pin_desc(pick_ref, "EGPD_Input", pick_exec_in))
    slot_pin = _pick_slot_index_input(pick_info)
    session.connect(pin_desc(entry, "EGPD_Output", index_pin), pin_desc(pick_ref, "EGPD_Input", slot_pin))
    pick_exec_outs = [p for p in pick_info.get("output_pins") or [] if str(p.get("type_id") or "") in EXEC_TYPES]
    require(bool(pick_exec_outs), "PickTowerRewardOption 缺执行输出")
    try_exec_in = exec_input_pin(try_info)
    require(try_exec_in is not None, "新 TryConsumePendingLevelUps 节点缺执行输入")
    session.connect(pin_desc(pick_ref, "EGPD_Output", pick_exec_outs[0]), pin_desc(try_ref, "EGPD_Input", try_exec_in))
    session.compile_bp(GM_OBJECT)
    by2 = session.by_ref(GM_OBJECT, "PickOption")
    is_all = [r for r, i in by2.items() if tail(i.get("type_id")) == "IsTowerRewardOpen"]
    pick_all = [r for r, i in by2.items() if tail(i.get("type_id")) == "PickTowerRewardOption"]
    require(len(is_all) == 1 and len(pick_all) == 1, "PickOption 接线后塔节点数异常 isopen=%d pick=%d" % (len(is_all), len(pick_all)))
    is2, pick2 = is_all[0], pick_all[0]
    branches = []
    for r, i in by2.items():
        if tail(i.get("type_id")) != "Branch":
            continue
        cond = input_named(i, "Condition")
        if cond and any(str((c.get("node") or {}).get("refPath")) == is2 for c in cond.get("connected_pins") or []):
            branches.append(r)
    require(len(branches) == 1, "PickOption 接线后找不到由 IsTowerRewardOpen 控制的 Branch")
    br2 = branches[0]
    br_info = by2[br2]
    then_p = output_named(br_info, "then")
    else_p = output_named(br_info, "else")
    then_targets = [str((c.get("node") or {}).get("refPath")) for c in (then_p or {}).get("connected_pins") or []]
    else_targets = [str((c.get("node") or {}).get("refPath")) for c in (else_p or {}).get("connected_pins") or []]
    require(pick2.rsplit(".", 1)[-1] in [t.rsplit(".", 1)[-1] for t in then_targets], "PickOption 接线读回失败: Branch.then 未接 PickTowerRewardOption")
    require(after_hide.rsplit(".", 1)[-1] in [t.rsplit(".", 1)[-1] for t in else_targets], "PickOption 接线读回失败: Branch.else 未接原普通链")
    hides2 = [r for r, i in by2.items() if tail(i.get("type_id")) == "HideLevelUp"]
    require(len(hides2) == 1, "PickOption 接线后 HideLevelUp 节点数=%d" % len(hides2))
    require(any(t.rsplit(".", 1)[-1] == br2.rsplit(".", 1)[-1] for _p, t, _i in exec_outgoing(by2, hides2[0])), "PickOption 接线读回失败: HideLevelUp 未接塔分支")
    pick_reach = exec_reachable(by2, [pick2])
    pick_types = [tail((by2.get(r) or {}).get("type_id")) for r in pick_reach]
    require("TryConsumePendingLevelUps" in pick_types and "RefreshXPToNext" not in pick_types and "ApplyUpgradeOption" not in pick_types and "SetXP" not in pick_types and "SetLevel" not in pick_types, "PickOption 塔分支仍流入普通升级链: %s" % pick_types)
    require(len([r for r, i in by2.items() if tail(i.get("type_id")) == "ApplyUpgradeOption"]) == 3, "PickOption 接线后普通 ApplyUpgradeOption 节点数不是 3")
    emit("graphs PickOption OK")
    session.save([GM_ASSET])

def phase_graph_begin(session: Session) -> None:
    emit("[graphs] BeginTowerReward preflight")
    require(session.exists(TOWER_ASSET), "tower 阶段未完成：缺 BP_TargetTower")
    require(TOWER_TEMPLATE_PROPERTY in session.bp_vars(GM_OBJECT), "gmvar 阶段未完成：缺 %s" % TOWER_TEMPLATE_PROPERTY)
    require(session.exists(CFG_ASSET), "config 阶段未完成：缺 BP_GameConfig")
    graphs = session.list_graphs(GM_OBJECT)
    has_graph = any(g.endswith(":BeginTowerReward") for g in graphs)
    if not has_graph:
        added = session.call(session.U.TS_BP, "add_function_graph", {"blueprint": {"refPath": GM_OBJECT}, "graph_name": "BeginTowerReward"}, 120)
        emit("graphs add_function_graph BeginTowerReward -> %s" % session.U.ref_path(added))
        session.compile_bp(GM_OBJECT)
    graph_ref = GM_OBJECT + ":BeginTowerReward"
    by = session.by_ref(GM_OBJECT, "BeginTowerReward")
    existing = [r for r, i in by.items() if tail(i.get("type_id")) in ("TryBeginTowerReward", "BeginLevelUp")]
    if existing:
        emits = [r for r, i in by.items() if tail(i.get("type_id")) == "TryBeginTowerReward"]
        levels = [r for r, i in by.items() if tail(i.get("type_id")) == "BeginLevelUp"]
        if len(emits) == 1 and len(levels) == 1:
            emit("graphs BeginTowerReward 已存在塔接线节点，跳过（请人工核对）")
            return
        raise Editor121Error("BeginTowerReward 已有部分塔节点，需人工检查/删除该函数图后重跑")
    entries = find_entry_nodes(by, "BeginTowerReward")
    if len(entries) != 1:
        entries = [r for r, i in by.items() if exec_input_pin(i) is None and exec_outgoing(by, r)]
    require(len(entries) == 1, "BeginTowerReward 找不到唯一入口节点")
    entry = entries[0]
    entry_info = by[entry]
    entry_exec = [p for p in entry_info.get("output_pins") or [] if str(p.get("type_id") or "") in EXEC_TYPES]
    require(len(entry_exec) == 1, "BeginTowerReward 入口执行输出数=%d" % len(entry_exec))
    returns = find_return_nodes(by)
    if not returns:
        ret_types = session.find_node_types(graph_ref, "AddReturnNode")
        require(bool(ret_types), "BeginTowerReward 找不到 AddReturnNode 菜单类型")
        added_ret = session.create_node(graph_ref, ret_types[0], 1200, 120)
        emit("graphs add return node -> %s" % added_ret)
        by = session.by_ref(GM_OBJECT, "BeginTowerReward")
        returns = find_return_nodes(by)
    require(len(returns) == 1, "BeginTowerReward 返回节点数=%d" % len(returns))
    ret = returns[0]
    ret_info = by[ret]
    ret_exec = exec_input_pin(ret_info)
    require(ret_exec is not None, "BeginTowerReward 返回节点缺执行输入")
    pick_by = session.by_ref(GM_OBJECT, "PickOption")
    src = world_context_source(pick_by)
    if not src:
        begin_by = session.by_ref(GM_OBJECT, "BeginLevelUp")
        src = world_context_source(begin_by)
    branch_src_by = pick_by if any(tail(i.get("type_id")) == "Branch" for i in pick_by.values()) else session.by_ref(GM_OBJECT, "BeginLevelUp")
    branch_type = session.choose_node_type(graph_ref, "Branch", branch_src_by)
    try_type = session.choose_node_type(graph_ref, "TryBeginTowerReward")
    level_types = session.find_node_types(graph_ref, "BeginLevelUp")
    level_exact = [t for t in level_types if tail(t) == "BeginLevelUp"]
    require(bool(level_exact), "BeginTowerReward 找不到可调用的 BeginLevelUp 节点类型: %s" % level_types[:12])
    level_type = level_exact[0]
    emit("[graphs] BeginTowerReward preflight OK entry=%s return=%s worldcontext=%s" % (entry.rsplit(".", 1)[-1], ret.rsplit(".", 1)[-1], (src or {}).get("type_id", "-")))
    try_ref = session.create_node(graph_ref, try_type, 240, 120)
    branch_ref = session.create_node(graph_ref, branch_type, 600, 120)
    level_ref = session.create_node(graph_ref, level_type, 920, 120)
    by = session.by_ref(GM_OBJECT, "BeginTowerReward")
    try_ref = resolve_ref(by, try_ref)
    branch_ref = resolve_ref(by, branch_ref)
    level_ref = resolve_ref(by, level_ref)
    try_info = by[try_ref]
    branch_info = by[branch_ref]
    level_info = by[level_ref]
    try_exec_in = exec_input_pin(try_info)
    require(try_exec_in is not None, "TryBeginTowerReward 缺执行输入")
    session.connect(pin_desc(entry, "EGPD_Output", entry_exec[0]), pin_desc(try_ref, "EGPD_Input", try_exec_in))
    try_exec_outs = [p for p in try_info.get("output_pins") or [] if str(p.get("type_id") or "") in EXEC_TYPES]
    require(len(try_exec_outs) >= 1, "TryBeginTowerReward 缺执行输出")
    branch_exec_in = exec_input_pin(branch_info)
    require(branch_exec_in is not None, "Branch 缺执行输入")
    session.connect(pin_desc(try_ref, "EGPD_Output", try_exec_outs[0]), pin_desc(branch_ref, "EGPD_Input", branch_exec_in))
    ret_pin = output_named(try_info, "ReturnValue")
    cond_pin = input_named(branch_info, "Condition")
    require(ret_pin is not None and cond_pin is not None, "TryBeginTowerReward/ Branch 缺 ReturnValue/Condition")
    session.connect(pin_desc(try_ref, "EGPD_Output", ret_pin), pin_desc(branch_ref, "EGPD_Input", cond_pin))
    then_pin = output_named(branch_info, "then")
    else_pin = output_named(branch_info, "else")
    require(then_pin is not None and else_pin is not None, "Branch 缺 then/else 输出")
    level_exec_in = exec_input_pin(level_info)
    require(level_exec_in is not None, "BeginLevelUp 调用节点缺执行输入")
    session.connect(pin_desc(branch_ref, "EGPD_Output", then_pin), pin_desc(level_ref, "EGPD_Input", level_exec_in))
    level_exec_outs = [p for p in level_info.get("output_pins") or [] if str(p.get("type_id") or "") in EXEC_TYPES]
    require(len(level_exec_outs) >= 1, "BeginLevelUp 调用节点缺执行输出")
    session.connect(pin_desc(level_ref, "EGPD_Output", level_exec_outs[0]), pin_desc(ret, "EGPD_Input", ret_exec))
    session.connect(pin_desc(branch_ref, "EGPD_Output", else_pin), pin_desc(ret, "EGPD_Input", ret_exec))
    world_src_info = None
    if src and src.get("type_id"):
        try:
            sref = session.create_node(graph_ref, src["type_id"], 60, 120)
            by = session.by_ref(GM_OBJECT, "BeginTowerReward")
            sref = resolve_ref(by, sref)
            sinfo = by[sref]
            out_pins = sinfo.get("output_pins") or []
            chosen = None
            for p in out_pins:
                if src.get("pin_name") and str(p.get("name")) == src["pin_name"]:
                    chosen = p
                    break
            if chosen is None and out_pins:
                chosen = out_pins[0]
            require(chosen is not None, "新图中的 WorldContext 源节点没有输出引脚")
            pin = _world_context_input(try_info)
            if pin is not None:
                session.connect(pin_desc(sref, "EGPD_Output", chosen), pin_desc(try_ref, "EGPD_Input", pin))
                world_src_info = sref
        except Editor121Error:
            raise
    session.compile_bp(GM_OBJECT)
    by2 = session.by_ref(GM_OBJECT, "BeginTowerReward")
    tries = [r for r, i in by2.items() if tail(i.get("type_id")) == "TryBeginTowerReward"]
    levels = [r for r, i in by2.items() if tail(i.get("type_id")) == "BeginLevelUp"]
    require(len(tries) == 1 and len(levels) == 1, "BeginTowerReward 接线后节点数异常")
    rets = find_return_nodes(by2)
    require(len(rets) == 1, "BeginTowerReward 接线后返回节点数异常")
    brs = [r for r, i in by2.items() if tail(i.get("type_id")) == "Branch"]
    require(len(brs) == 1, "BeginTowerReward 接线后 Branch 数异常: %d" % len(brs))
    br2 = brs[0]
    tinfo = by2[tries[0]]
    linfo = by2[levels[0]]
    binfo = by2[br2]
    require(any(t.rsplit(".", 1)[-1] == br2.rsplit(".", 1)[-1] for _p, t, _i in exec_outgoing(by2, tries[0])), "BeginTowerReward 读回失败: TryBeginTowerReward 未接 Branch")
    require(any(t.rsplit(".", 1)[-1] == levels[0].rsplit(".", 1)[-1] for _p, t, _i in exec_outgoing(by2, br2)), "BeginTowerReward 读回失败: Branch.then 未接 BeginLevelUp")
    require(any(t.rsplit(".", 1)[-1] == rets[0].rsplit(".", 1)[-1] for _p, t, _i in exec_outgoing(by2, levels[0])), "BeginTowerReward 读回失败: BeginLevelUp 未接返回")
    else_pin2 = output_named(binfo, "else")
    ret_short = rets[0].rsplit(".", 1)[-1]
    require(any(str((c.get("node") or {}).get("refPath", "")).rsplit(".", 1)[-1] == ret_short for c in (else_pin2 or {}).get("connected_pins") or []), "BeginTowerReward 读回失败: Branch.else 未接返回")
    emit("graphs BeginTowerReward OK")
    session.save([GM_ASSET])


def phase_graph_projectile(session: Session) -> None:
    emit("[graphs] BP_OpeningProjectile preflight")
    infos = session.graph_infos(PROJECTILE_OBJECT, "EventGraph")
    by = {session.U.ref_path(i.get("node")): i for i in infos}
    require(bool(by), "读不到 BP_OpeningProjectile:EventGraph")

    def only(tail_name: str) -> str:
        hits = [r for r, i in by.items() if tail(i.get("type_id")) == tail_name]
        require(len(hits) == 1, "BP_OpeningProjectile 的 %s 节点数=%d" % (tail_name, len(hits)))
        return hits[0]

    def hit_branch_of(graph: dict) -> str:
        hits = []
        for r, i in graph.items():
            if tail(i.get("type_id")) != "Branch":
                continue
            cond = input_named(i, "Condition")
            if cond and any(tail((graph.get(str((c.get("node") or {}).get("refPath") or "")) or {}).get("type_id")) == "GetbHitDone" for c in cond.get("connected_pins") or []):
                hits.append(r)
        require(len(hits) == 1, "BP_OpeningProjectile 找不到唯一 bHitDone Branch，实际 %d" % len(hits))
        return hits[0]

    event = only("EventActorBeginOverlap")
    cast_enemy = only("CastToBP_EnemyBase")
    deal = only("DealPlayerDamage")
    hit_branch = hit_branch_of(by)
    event_info = by[event]
    cast_info = by[cast_enemy]
    deal_info = by[deal]
    other_pin = output_named(event_info, "OtherActor")
    require(other_pin is not None, "EventActorBeginOverlap 缺 OtherActor")
    target_pin = input_named(deal_info, "Target")
    require(target_pin is not None, "DealPlayerDamage 缺 Target")
    target_srcs = [str((c.get("node") or {}).get("refPath") or "") for c in target_pin.get("connected_pins") or []]
    tower_casts = [r for r, i in by.items() if tail(i.get("type_id")) == "CastToBigFishTargetTower"]
    if tower_casts:
        require(len(tower_casts) == 1 and event in target_srcs, "BP_OpeningProjectile 已有塔 Cast 但接线不完整，需人工检查")
        emit("[graphs] BP_OpeningProjectile 已是塔可命中接线，跳过")
        return
    require(cast_enemy in target_srcs, "DealPlayerDamage.Target 已非 CastToBP_EnemyBase 来源，需人工检查")
    cast_failed = output_named(cast_info, "CastFailed")
    require(cast_failed is not None, "CastToBP_EnemyBase 缺 CastFailed")
    require(not (cast_failed.get("connected_pins") or []), "CastToBP_EnemyBase.CastFailed 已有接线，需人工检查")
    hit_exec_in = exec_input_pin(by[hit_branch])
    require(hit_exec_in is not None, "bHitDone Branch 缺执行输入")
    src_pin = None
    for p in cast_info.get("output_pins") or []:
        if str(p.get("type_id") or "") in EXEC_TYPES:
            continue
        if any(str((c.get("node") or {}).get("refPath")) == deal for c in p.get("connected_pins") or []):
            src_pin = p
            break
    require(src_pin is not None, "找不到 CastToBP_EnemyBase 到 DealPlayerDamage.Target 的连线")
    graph_ref = PROJECTILE_OBJECT + ":EventGraph"
    cast_types = [t for t in session.find_node_types(graph_ref, "BigFishTargetTower") if tail(t) == "CastToBigFishTargetTower"]
    require(bool(cast_types), "找不到 CastToBigFishTargetTower 节点类型")
    tower_cast = session.create_node(graph_ref, cast_types[0], 600, 520)
    by = {session.U.ref_path(i.get("node")): i for i in session.graph_infos(PROJECTILE_OBJECT, "EventGraph")}
    tower_cast = resolve_ref(by, tower_cast)
    tc_info = by[tower_cast]
    tc_exec_in = exec_input_pin(tc_info)
    require(tc_exec_in is not None, "CastToBigFishTargetTower 缺执行输入")
    tc_obj_inputs = input_contains(tc_info, "object")
    require(len(tc_obj_inputs) >= 1, "CastToBigFishTargetTower 缺 Object 输入")
    tc_then = output_named(tc_info, "then")
    require(tc_then is not None, "CastToBigFishTargetTower 缺 then 输出")
    session.connect(pin_desc(cast_enemy, "EGPD_Output", cast_failed), pin_desc(tower_cast, "EGPD_Input", tc_exec_in))
    session.connect(pin_desc(event, "EGPD_Output", other_pin), pin_desc(tower_cast, "EGPD_Input", tc_obj_inputs[0]))
    session.connect(pin_desc(tower_cast, "EGPD_Output", tc_then), pin_desc(hit_branch, "EGPD_Input", hit_exec_in))
    session.break_link(pin_desc(cast_enemy, "EGPD_Output", src_pin), pin_desc(deal, "EGPD_Input", target_pin))
    session.connect(pin_desc(event, "EGPD_Output", other_pin), pin_desc(deal, "EGPD_Input", target_pin))
    session.compile_bp(PROJECTILE_OBJECT)
    by2 = {session.U.ref_path(i.get("node")): i for i in session.graph_infos(PROJECTILE_OBJECT, "EventGraph")}
    event2 = [r for r, i in by2.items() if tail(i.get("type_id")) == "EventActorBeginOverlap"][0]
    cast2 = [r for r, i in by2.items() if tail(i.get("type_id")) == "CastToBP_EnemyBase"][0]
    deal2 = [r for r, i in by2.items() if tail(i.get("type_id")) == "DealPlayerDamage"][0]
    tower_casts2 = [r for r, i in by2.items() if tail(i.get("type_id")) == "CastToBigFishTargetTower"]
    require(len(tower_casts2) == 1, "BP_OpeningProjectile 接线后塔 Cast 节点数=%d" % len(tower_casts2))
    tc2 = tower_casts2[0]
    hit_branch2 = hit_branch_of(by2)
    target_pin2 = input_named(by2[deal2], "Target")
    target_srcs2 = [str((c.get("node") or {}).get("refPath") or "") for c in (target_pin2 or {}).get("connected_pins") or []]
    require(event2 in target_srcs2, "BP_OpeningProjectile 接线读回失败: Target 未接 OtherActor")
    cf2 = output_named(by2[cast2], "CastFailed")
    require(any(str((c.get("node") or {}).get("refPath")) == tc2 for c in (cf2 or {}).get("connected_pins") or []), "BP_OpeningProjectile 接线读回失败: CastFailed 未接塔 Cast")
    tc_then2 = output_named(by2[tc2], "then")
    require(any(str((c.get("node") or {}).get("refPath")) == hit_branch2 for c in (tc_then2 or {}).get("connected_pins") or []), "BP_OpeningProjectile 接线读回失败: 塔 Cast.then 未接 bHitDone Branch")
    hit_exec2 = exec_input_pin(by2[hit_branch2])
    hit_srcs2 = [str((c.get("node") or {}).get("refPath") or "") for c in (hit_exec2 or {}).get("connected_pins") or []]
    require(cast2 in hit_srcs2 and tc2 in hit_srcs2, "BP_OpeningProjectile 接线读回失败: bHitDone Branch 执行来源没有同时保留敌/塔 Cast")
    tc_obj2 = input_contains(by2[tc2], "object")
    require(len(tc_obj2) >= 1 and any(str((c.get("node") or {}).get("refPath")) == event2 for c in tc_obj2[0].get("connected_pins") or []), "BP_OpeningProjectile 接线读回失败: 塔 Cast.Object 未接 OtherActor")
    tc_failed2 = output_named(by2[tc2], "CastFailed")
    require(not (tc_failed2 and (tc_failed2.get("connected_pins") or [])), "BP_OpeningProjectile 塔 Cast 失败分支不应处理其它 Actor")
    require("TakeHit" not in [tail(i.get("type_id")) for i in by2.values()], "BP_OpeningProjectile 不应直接调 TakeHit")
    emit("graphs BP_OpeningProjectile OK")
    session.save([PROJECTILE_ASSET])


def run_execute(args) -> int:
    import mcp_ue as U

    mcp = U.Mcp(client_name="r5-121-editor-wiring")
    try:
        mcp.initialize()
    except Exception as exc:
        raise Editor121Error("MCP 连接失败（确认编辑器在该工作树打开并已启动 MCP）：%s" % exc) from exc
    try:
        busy = U.is_pie_running(mcp)
    except Exception as exc:
        raise Editor121Error("IsPIERunning 读不到：%s" % exc) from exc
    require(not busy, "IsPIERunning=True，拒绝改资产")
    session = Session(mcp)
    for asset, label in ((CFG_ASSET, "BP_GameConfig"), (GM_ASSET, "BP_GameMode")):
        require(session.exists(asset), "目标资产不存在：%s" % asset)
        require(not session.is_dirty(asset), "%s 有未保存修改，先处理再执行" % label)
    if session.exists(TOWER_ASSET):
        require(not session.is_dirty(TOWER_ASSET), "BP_TargetTower 有未保存修改，先处理再执行")
    make_backup(session, args.tag)
    phases = args.phases
    if "config" in phases:
        phase_config(session)
    if "gmvar" in phases:
        require(session.exists(TOWER_ASSET) or "tower" in phases, "gmvar 需要先有 BP_TargetTower（同次执行请包含 tower 阶段）")
    if "tower" in phases:
        phase_tower(session)
    if "gmvar" in phases:
        phase_gmvar(session)
    if "graphs" in phases:
        phase_graph_pick(session)
        phase_graph_begin(session)
        phase_graph_projectile(session)
    emit("EXECUTE OK saved=%s" % ",".join(sorted(set(session.saved))))
    return 0


def parse_args(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="#121 target tower editor wiring; default is pure offline dry-run")
    parser.add_argument("--execute", action="store_true", help="connect to the editor MCP and apply selected phases")
    parser.add_argument("--graphs", action="store_true", help="with --execute also attempt experimental Blueprint graph wiring (PickOption branch, BeginTowerReward)")
    parser.add_argument("--only", default="", help="comma separated phases: config,tower,gmvar,graphs")
    parser.add_argument("--tag", default="", help="optional suffix for the backup folder")
    args = parser.parse_args(argv)
    requested = [p.strip() for p in args.only.split(",") if p.strip()] if args.only else [p for p in ALL_PHASES if p != "graphs"]
    for p in requested:
        require(p in ALL_PHASES, "未知阶段 %s" % p)
    if args.graphs and "graphs" not in requested:
        requested.append("graphs")
    args.phases = [p for p in ALL_PHASES if p in requested]
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        if not args.execute:
            print_dry_run(args.phases, "graphs" in args.phases)
            return 0
        return run_execute(args)
    except Editor121Error as exc:
        emit("FAIL " + str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
