# -*- coding: utf-8 -*-
"""#138 BP_GameConfig 塔血量/塔受刃系数：TowerMaxHealth1..8 与 TowerBladeDamageScale1..8（默认 dry-run）。"""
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
OLD_FIELD = "TowerMaxHealth"
NEW_FIELDS = tuple("TowerMaxHealth%d" % (index + 1) for index in range(8)) + tuple(
    "TowerBladeDamageScale%d" % (index + 1) for index in range(8)
)


def emit(text: str) -> None:
    print(text, flush=True)


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def var_names(value: object) -> list[str]:
    names = []
    for item in value or []:
        names.append(item if isinstance(item, str) else str((item or {}).get("name") or ""))
    return [name for name in names if name]


def num_eq(left: object, right: object) -> bool:
    try:
        return abs(float(left) - float(right)) <= 1e-6
    except (TypeError, ValueError):
        return left == right


def print_plan() -> None:
    emit("DRY-RUN 仅打印计划，不导入 mcp_ue、不连接编辑器")
    emit("删除 BP_GameConfig 变量 %s（若在），补齐 %d 个 float 变量并写正式默认：" % (OLD_FIELD, len(NEW_FIELDS)))
    for name in NEW_FIELDS:
        emit("  - %s = %s" % (name, F.FORMAL_CFG[name]))
    emit("编译、只保存 %s、读回全部 %d 项并确认无关字段不变与 dirty=False" % (CFG_ASSET, len(NEW_FIELDS)))
    emit("执行: 设置 UE_MCP_URL 后 python Tools/editor_138_tower_health.py --execute")
    emit("DRY-RUN OK")


def backup_asset() -> Path:
    source = ROOT / "Content" / "Game" / "Data" / "BP_GameConfig.uasset"
    require(source.is_file(), "BP_GameConfig.uasset 不存在：%s" % source)
    folder = TOOLS / "out" / ("r6-138-backup-%s" % time.strftime("%Y%m%d-%H%M%S"))
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(source, folder / "BP_GameConfig.uasset")
    emit("BACKUP %s" % (folder / "BP_GameConfig.uasset"))
    return folder


def execute() -> int:
    import mcp_ue as M

    require(M.MCP_URL.startswith("http://127.0.0.1:") and not M.MCP_URL.endswith(":8000/mcp"),
            "UE_MCP_URL 必须是本地专用 MCP 且不得指向 8000：%r" % M.MCP_URL)
    mcp = M.Mcp(client_name="r6-138-editor")
    mcp.initialize()
    require(not M.is_pie_running(mcp), "IsPIERunning=True，不抢局")
    require(not M.is_dirty(mcp, CFG_ASSET), "BP_GameConfig 有未保存修改，先让 owner 处理")
    backup_asset()
    bp = {"refPath": CFG_OBJECT}
    before_vars = var_names(M.unwrap(mcp.call(M.TS_BP, "list_variables", {"blueprint": bp}, 120)))
    require(len(before_vars) > 0, "list_variables 为空")
    protected = [name for name in before_vars if name != OLD_FIELD and name not in NEW_FIELDS]
    before_values = M.get_props(mcp, {"refPath": CFG_CDO}, protected)
    require(len(before_values) == len(protected), "无关字段快照不完整：%d/%d" % (len(before_values), len(protected)))
    if OLD_FIELD in before_vars:
        M.unwrap(mcp.call(M.TS_BP, "remove_variable", {"blueprint": bp, "name": OLD_FIELD}, 120))
        emit("remove_variable %s" % OLD_FIELD)
    for name in NEW_FIELDS:
        if name in before_vars:
            continue
        M.unwrap(mcp.call(M.TS_BP, "add_variable", {"blueprint": bp, "name": name, "type_name": "float"}, 120))
        emit("add_variable %s float" % name)
    M.unwrap(mcp.call(M.TS_BP, "compile_blueprint", {"blueprint": bp, "warnings_as_errors": False}, 300))
    after_vars = var_names(M.unwrap(mcp.call(M.TS_BP, "list_variables", {"blueprint": bp}, 120)))
    require(OLD_FIELD not in after_vars, "旧字段仍在：%s" % OLD_FIELD)
    missing = [name for name in NEW_FIELDS if name not in after_vars]
    require(not missing, "加字段后仍缺：%s" % missing)
    values = {name: float(F.FORMAL_CFG[name]) for name in NEW_FIELDS}
    ok = M.set_props(mcp, {"refPath": CFG_CDO}, values)
    require(ok, "set_properties 返回 False")
    got = M.get_props(mcp, {"refPath": CFG_CDO}, list(values.keys()))
    bad = [name for name in NEW_FIELDS if not num_eq(got.get(name), values[name])]
    require(not bad, "写入后读回不符：%s" % bad)
    after_protected = M.get_props(mcp, {"refPath": CFG_CDO}, protected)
    changed = [name for name in protected if not num_eq(after_protected.get(name), before_values[name])]
    require(not changed, "无关字段被改：%s" % changed)
    M.unwrap(mcp.call(M.TS_BP, "compile_blueprint", {"blueprint": bp, "warnings_as_errors": False}, 300))
    require(M.save_assets(mcp, [CFG_ASSET]), "save_assets 未确认")
    require(not M.is_dirty(mcp, CFG_ASSET), "保存后仍 dirty")
    final_vars = var_names(M.unwrap(mcp.call(M.TS_BP, "list_variables", {"blueprint": bp}, 120)))
    require(OLD_FIELD not in final_vars, "保存后旧字段仍在")
    require(all(name in final_vars for name in NEW_FIELDS), "保存后缺新字段")
    final_values = M.get_props(mcp, {"refPath": CFG_CDO}, list(values.keys()))
    require(all(num_eq(final_values.get(name), values[name]) for name in NEW_FIELDS), "保存后读回不符")
    emit("EDITOR_138 OK fields=%d values=%s removed=%s saved=%s dirty=%s" % (
        len(NEW_FIELDS), json.dumps(final_values, ensure_ascii=False), OLD_FIELD, CFG_ASSET, M.is_dirty(mcp, CFG_ASSET)))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="R6 #138 BP_GameConfig 塔血量字段")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print_plan()
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
