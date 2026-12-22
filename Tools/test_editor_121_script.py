# -*- coding: utf-8 -*-
from __future__ import annotations

import ast
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "Tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import editor_121_target_tower as E
from formal_defaults import FORMAL_CFG


def _pin(name: str, type_id: str, index: int, targets: list[str] | None = None) -> dict:
    conns = [{"node": {"refPath": t}, "index_id": i} for t, i in (targets or [])]
    return {"name": name, "type_id": type_id, "pin_id": {"index_id": index}, "connected_pins": conns}


def _node(type_id: str, inputs: list[dict], outputs: list[dict]) -> dict:
    return {"type_id": type_id, "input_pins": inputs, "output_pins": outputs}


def main() -> int:
    passed = 0
    problems: list[str] = []

    def check(ok: bool, label: str) -> None:
        nonlocal passed
        if ok:
            passed += 1
            print("PASS " + label)
        else:
            problems.append(label)
            print("FAIL " + label)

    source = (TOOLS / "editor_121_target_tower.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_imports = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            top_imports.append(node.module or "")
    check("mcp_ue" not in top_imports, "editor 脚本模块顶层不 import mcp_ue")
    check("urllib" not in top_imports and "socket" not in top_imports, "editor 脚本顶层无网络库")

    plan = E.field_plan()
    check(len(plan) == 37 and len(E.TOWER_FIELDS) == 37, "配置写入草案含 #121 塔字段、#122 TowerSpacingMin、环绕刃塔进化字段、八座塔血量与受刃系数")
    check(all("TowerBladeDamageScale%d" % (index + 1) in plan and plan["TowerBladeDamageScale%d" % (index + 1)][0] == "float" for index in range(8)),
          "配置写入草案按座次创建 TowerBladeDamageScale1..8 浮点字段")
    check(all("TowerMaxHealth%d" % (index + 1) in plan and plan["TowerMaxHealth%d" % (index + 1)][0] == "float" for index in range(8)),
          "配置写入草案按座次创建 TowerMaxHealth1..8 浮点字段")
    check("TowerMaxHealth" not in plan, "配置写入草案不再创建单一 TowerMaxHealth")
    for name in E.TOWER_FIELDS:
        check(name in FORMAL_CFG and E.values_equal(plan[name][1], FORMAL_CFG[name]),
              "配置草案 %s 取 FORMAL_CFG" % name)
    for name in ("TowerCount", "TowerBuffExtraProjectiles", "TowerBuffExtraBlades", "TowerRandomSeed"):
        check(plan[name][0] == "int", "%s 创建为整数变量" % name)
    for name in ("TowerBuffDamagePct", "TowerBuffHealthAdd", "TowerSpacingMin", "TowerHitRadius"):
        check(plan[name][0] == "float", "%s 创建为浮点变量" % name)

    args_default = E.parse_args([])
    check(args_default.execute is False, "默认参数 execute=False")
    check(args_default.phases == ["config", "tower", "gmvar"], "默认 dry-run 列出三阶段且不含 graphs")
    args_exec = E.parse_args(["--execute"])
    check(args_exec.execute is True and args_exec.phases == ["config", "tower", "gmvar"],
          "--execute 默认仍不含 graphs")
    args_graphs = E.parse_args(["--execute", "--graphs"])
    check("graphs" in args_graphs.phases, "--execute --graphs 才包含图阶段")
    args_only = E.parse_args(["--execute", "--only", "config"])
    check(args_only.phases == ["config"], "--only 可限定阶段")

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = E.main([])
    out = buf.getvalue()
    check(rc == 0 and "DRY-RUN OK" in out, "无参数 main() 走 dry-run 并成功")
    check("不连接编辑器" in out and "DRY-RUN" in out, "dry-run 明示不连接编辑器")
    check("将执行阶段: config, tower, gmvar" in out, "默认 dry-run 不列 graphs 阶段")
    check("TowerBaseline" not in out and "TowerPlayerMinDistance (float) = 600.0" in out,
          "dry-run 列出塔几何字段正式值")

    buf2 = io.StringIO()
    with redirect_stdout(buf2):
        rc2 = E.main(["--graphs"])
    check(rc2 == 0 and "graphs" in buf2.getvalue().splitlines()[1], "--graphs 无 --execute 仍只 dry-run")

    for token in (
        "TowerClassTemplate",
        "TowerClass",
        "BeginTowerReward",
        "TryBeginTowerReward",
        "IsTowerRewardOpen",
        "PickTowerRewardOption",
        "BeginLevelUp",
        "break_pins",
        "compile_blueprint",
        "is_pie_running",
        "is_dirty",
        "snapshot.json",
        "save_assets",
        "backup",
    ):
        check(token in source, "editor 脚本含 %s" % token)

    check("if not args.execute:" in source and "print_dry_run(args.phases" in source,
          "main 在 execute=False 时只打印计划并返回")
    check("make_backup(session, args.tag)" in source, "执行前做 uasset 与图快照备份")
    check("require(not busy, \"IsPIERunning=True" in source, "PIE 运行时拒绝执行")
    check("phase_config(session)" in source and "phase_tower(session)" in source and "phase_gmvar(session)" in source,
          "执行路径含 config/tower/gmvar 三阶段")
    check("phase_graph_pick(session)" in source and "phase_graph_begin(session)" in source,
          "图阶段拆为 PickOption 与 BeginTowerReward 两段")

    check(E.tail("BigFishWeaponLibrary|TryBeginTowerReward") == "TryBeginTowerReward", "tail 取函数尾名")
    check(E.norm("World Context Object") == "worldcontextobject", "norm 统一引脚名")

    refresh1 = "/Game/x.BP:PickOption.Refresh1"
    refresh2 = "/Game/x.BP:PickOption.Refresh2"
    refresh3 = "/Game/x.BP:PickOption.Refresh3"
    a1 = "/Game/x.BP:PickOption.A1"
    a2 = "/Game/x.BP:PickOption.A2"
    a3 = "/Game/x.BP:PickOption.A3"
    common = "/Game/x.BP:PickOption.CloseTail"
    after = "/Game/x.BP:PickOption.After"
    by = {
        refresh1: _node("|RefreshXPToNext", [], [_pin("then", "执行", 0, [(a1, 1)])]),
        refresh2: _node("|RefreshXPToNext", [], [_pin("then", "执行", 0, [(a2, 1)])]),
        refresh3: _node("|RefreshXPToNext", [], [_pin("then", "执行", 0, [(a3, 1)])]),
        a1: _node("|SetLevel", [_pin("execute", "执行", 1, [])], [_pin("then", "执行", 0, [(common, 1)])]),
        a2: _node("|SetLevel", [_pin("execute", "执行", 1, [])], [_pin("then", "执行", 0, [(common, 1)])]),
        a3: _node("|SetLevel", [_pin("execute", "执行", 1, [])], [_pin("then", "执行", 0, [(common, 1)])]),
        common: _node("|HideLevelUp", [_pin("execute", "执行", 1, [])], [_pin("then", "执行", 0, [(after, 1)])]),
        after: _node("|Return", [_pin("execute", "执行", 1, [])], []),
    }
    check(E.common_tail_after_refreshes(by) == common, "三分支 RefreshXPToNext 公共尾识别为汇合后的 CloseTail")
    check(E.exec_reachable(by, [a1, a2, a3])[-1] == after, "exec_reachable 跨公共尾可达终点")

    self_ref = "/Game/x.BP:PickOption.SelfRef"
    fill = "/Game/x.BP:PickOption.FillUpgradeOptions"
    wc_by = {
        self_ref: _node("Variables|Self-Reference", [], [_pin("self", "Object", 0, [])]),
        fill: _node(
            "|FillUpgradeOptions",
            [_pin("WorldContextObject", "Object", 2, [(self_ref, 0)])],
            [_pin("ReturnValue", "bool", 3, [])],
        ),
    }
    src = E.world_context_source(wc_by)
    check(src is not None and src["ref"] == self_ref and src["type_id"] == "Variables|Self-Reference"
          and src["index_id"] == 0, "world_context_source 找到 FillUpgradeOptions 的 Self 来源")
    check(E.find_entry_nodes({"a": _node("|PickOption", [], []), "b": _node("|Branch", [], [])}, "PickOption") == ["a"],
          "入口节点按 type 尾名识别")
    check(E.resolve_ref({"G.K2Node_1": {}}, "G.K2Node_1") == "G.K2Node_1", "resolve_ref 精确匹配")

    print("EDITOR_121_SCRIPT %d PASS / %d FAIL" % (passed, len(problems)))
    for problem in problems:
        print("PROBLEM " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
