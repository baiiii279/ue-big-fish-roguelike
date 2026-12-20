# -*- coding: utf-8 -*-
"""#123 GPT 技能编辑器接线 MCP 草案。

默认 dry-run，只打印阶段、字段与宿主同步清单，不导入 MCP 客户端也不连接 UE。
显式传入 --execute 与 --mcp-url（或设置 UE_MCP_URL）才会连接。

阶段:
  config      BP_GameConfig 的 22 个数值字段、写初值、回读、保存
  projectile  创建或修复 BP_EnemyProjectile（静态网格组件与外观基础参数）
  warning     创建 BP_GptSkillWarning 骨架（形状外观与事件图待现场确认）
  class_refs  3 个类引用字段（当前 BlueprintTools 不含类引用变量类型，先手工添加；PENDING-SCHEMA）
  verify      只读回读

MCP schema 依据 UE_5.8 EditorToolset 的 blueprint.py、actor.py、object.py、asset.py 源码
与本仓库 #119/#129 已运行的脚本。确认不了的步骤输出 PENDING-SCHEMA，不伪造成功。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import formal_defaults as F
import gpt_skill_check as GSC

CFG_ASSET = F.CFG_ASSET
CFG_BP = CFG_ASSET + ".BP_GameConfig"
CFG_CDO = F.CFG_CDO
PROJECTILE_FOLDER = "/Game/Game/Weapons"
PROJECTILE_NAME = "BP_EnemyProjectile"
PROJECTILE_ASSET = PROJECTILE_FOLDER + "/" + PROJECTILE_NAME
PROJECTILE_BP = PROJECTILE_ASSET + "." + PROJECTILE_NAME
WARNING_FOLDER = "/Game/Game/Enemies"
WARNING_NAME = "BP_GptSkillWarning"
WARNING_ASSET = WARNING_FOLDER + "/" + WARNING_NAME
WARNING_BP = WARNING_ASSET + "." + WARNING_NAME
NATIVE_PROJECTILE = "/Script/BigFishRoguelike.BigFishEnemyProjectile"
NATIVE_WARNING = "/Script/BigFishRoguelike.BigFishGptSkillWarning"
SM_BULLET = "/Game/Game/Weapons/SM_Bullet.SM_Bullet"
M_BULLET = "/Game/Game/Weapons/M_Bullet.M_Bullet"
OPENING_PROJECTILE_BP = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile"
OPENING_PROJECTILE_BODY = "Body_GEN_VARIABLE"
PROJECTILE_MESH_COMPONENT = "ProjectileMesh"
WARNING_MANUAL_PENDING = (
    "BP_GptSkillWarning 的形状外观与 OnGptWarningStarted/Updated/Ended 事件图："
    "当前 MCP 草案只建正确父类与骨架资产；事件覆盖写法、材质参数与扇形网格需编辑器现场确认"
)

EXTRA_DOUBLE_DEFAULTS = {
    "GptFanSpreadDeg": 60.0,
    "GptFanProjectileSpeed": 550.0,
    "GptFanProjectileRange": 1800.0,
    "GptFanProjectileRadius": 30.0,
    "GptSkillRecover": 0.4,
    "GptSummonWindup": 0.8,
    "GptSummonRadius": 180.0,
}

CLASS_TARGETS = {
    "GptFanProjectileClass": {
        "value": PROJECTILE_BP + "_C",
        "asset": PROJECTILE_ASSET,
        "keyword": PROJECTILE_NAME,
        "base": NATIVE_PROJECTILE,
        "manual": "Class Reference, base class BigFishEnemyProjectile",
    },
    "GptSummonEnemyClass": {
        "value": "/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C",
        "asset": "/Game/Game/Enemies/BP_Enemy_Normal",
        "keyword": "BP_Enemy_Normal",
        "base": "/Script/Engine.Actor",
        "manual": "Class Reference, base class Actor (BP_Enemy_Normal or summon subclass)",
    },
    "GptWarningActorClass": {
        "value": WARNING_BP + "_C",
        "asset": WARNING_ASSET,
        "keyword": WARNING_NAME,
        "base": NATIVE_WARNING,
        "manual": "Class Reference, base class BigFishGptSkillWarning",
    },
}

STAGE_ORDER = ("config", "class_refs", "projectile", "warning", "verify")
DEFAULT_EXECUTE_STAGES = ("config", "projectile", "warning")


def load_balance_config() -> dict:
    payload = json.loads((ROOT / "Tools" / "balance_r5.json").read_text(encoding="utf-8"))
    return payload.get("config", {})


def build_specs() -> list[dict]:
    balance = load_balance_config()
    specs: list[dict] = []
    for name in GSC.MODEL_FIELDS:
        if name in GSC.INT_FIELDS:
            value = balance[name]
            specs.append({"name": name, "kind": "int", "type_name": "int", "value": int(value), "source": "balance_r5.json"})
        else:
            value = float(balance[name])
            specs.append({"name": name, "kind": "float", "type_name": "float", "value": value, "source": "balance_r5.json"})
    for name in GSC.EXTRA_DOUBLE_FIELDS:
        specs.append({"name": name, "kind": "float", "type_name": "float", "value": float(EXTRA_DOUBLE_DEFAULTS[name]), "source": "实现建议初值"})
    for name in GSC.EXTRA_CLASS_FIELDS:
        target = CLASS_TARGETS[name]
        specs.append({"name": name, "kind": "class", "value": target["value"], "source": "类引用，待现场确认/手工建字段", "target": target})
    return specs


def numeric_specs() -> list[dict]:
    return [spec for spec in build_specs() if spec["kind"] != "class"]


def class_specs() -> list[dict]:
    return [spec for spec in build_specs() if spec["kind"] == "class"]


def dump(value) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def emit_defaults() -> int:
    specs = build_specs()
    print("FORMAL_CFG 同步片段（22 个数值字段）:")
    for spec in specs:
        if spec["kind"] == "int":
            print('    "%s": %d,' % (spec["name"], spec["value"]))
        elif spec["kind"] == "float":
            print('    "%s": %s,' % (spec["name"], repr(float(spec["value"]))))
    print("")
    print("FORMAL_CLASS_CFG 同步片段（3 个类引用字段，单独登记；不要混入数值 FORMAL_CFG）:")
    print("FORMAL_CLASS_CFG = {")
    for spec in class_specs():
        print('    "%s": "%s",' % (spec["name"], spec["value"]))
    print("}")
    print("")
    print("Tools/verify_gate.py 的 config_member_check 成员集合需同时接受 FORMAL_CLASS_CFG 的 3 个键。")
    return 0


def print_host_steps() -> None:
    print("")
    print("宿主同步步骤（MCP 阶段成功后；资产基线必须在编辑器关闭后记录）")
    print("1. Tools/formal_defaults.py：把 --emit-defaults 输出的 22 个数值字段加入 FORMAL_CFG；3 个类引用字段放 FORMAL_CLASS_CFG 并让 verify_gate.config_member_check 接受这 3 个名字")
    print("2. python Tools/balance_model.py report   重算模型报告，再用 python Tools/test_balance_model.py 自检")
    print("3. Tools/check_asset_hash.py 的 ASSETS 增加 Content/Game/Weapons/BP_EnemyProjectile.uasset 与 Content/Game/Enemies/BP_GptSkillWarning.uasset")
    print("   关闭编辑器后依次执行:")
    print("   python Tools/check_asset_hash.py record --force")
    print("   python Tools/check_asset_hash.py backup")
    print("   python Tools/check_asset_hash.py verify")
    print("4. python Tools/gpt_skill_check.py 与 python Tools/playcheck.py 重跑；缺字段告警与 PIE 验证按 docs/r5-123-gpt-skills-editor-checklist.md 执行")
    print("5. 资产变化后再提交，不要提交 Saved/ 下的临时探测文件")


def print_plan(stages: list[str]) -> int:
    specs = build_specs()
    nums = numeric_specs()
    classes = class_specs()
    print("SETUP_123 dry-run（默认不连接 UE；只有 --execute 且显式 MCP 地址才会连接）")
    print("工作树:", ROOT)
    print("字段合计 %d：数值 %d（int %d / float %d），类引用 %d" % (
        len(specs), len(nums), len(GSC.INT_FIELDS), len(nums) - len(GSC.INT_FIELDS), len(classes)))
    for spec in specs:
        if spec["kind"] == "class":
            print("  %-24s class  -> %-55s [%s] PENDING-SCHEMA" % (spec["name"], spec["value"], spec["source"]))
        else:
            print("  %-24s %-6s = %-12s  [%s]" % (spec["name"], spec["kind"], spec["value"], spec["source"]))
    print("")
    for stage in stages:
        if stage == "config":
            print("[config] BP_GameConfig=%s" % CFG_BP)
            print("  BlueprintTools.list_variables -> add_variable（int 用 type_name=int，其余用 float）-> compile_blueprint")
            print("  ObjectTools.set_properties 写 CDO=%s 的 %d 个数值字段 -> compile_blueprint -> get_properties 逐项回读" % (CFG_CDO, len(nums)))
            print("  AssetTools.save_assets 只保存 %s，并确认 is_dirty=False" % CFG_ASSET)
            print("  可用字段：%s" % " ".join(spec["name"] for spec in nums))
        elif stage == "class_refs":
            print("[class_refs] PENDING-SCHEMA: 当前 UE_5.8 BlueprintTools 只有 add_variable（基础/结构体）与 add_object_variable（对象引用，不是 Class Reference）")
            print("  先在编辑器里给 BP_GameConfig 手工新增 3 个 Class Reference 成员，再重跑本阶段填 CDO 值并回读:")
            for spec in classes:
                print("    %-24s %s" % (spec["name"], spec["target"]["manual"]))
            print("  若现场发现 MCP 有类引用变量工具，再替换本阶段的 PENDING 分支")
        elif stage == "projectile":
            print("[projectile] 目标 %s，父类 %s" % (PROJECTILE_BP, NATIVE_PROJECTILE))
            print("  已存在则核对 get_parent；不存在用 BlueprintTools.create(folder_path=%s, asset_name=%s, asset_type=%s)" % (PROJECTILE_FOLDER, PROJECTILE_NAME, NATIVE_PROJECTILE))
            print("  get_default_object -> ActorTools.get_components 找 %s；缺则 ActorTools.add_component(owner=blueprint, component_type=/Script/Engine.StaticMeshComponent, name=%s)" % (PROJECTILE_MESH_COMPONENT, PROJECTILE_MESH_COMPONENT))
            print("  ObjectTools.set_properties: StaticMesh=%s，OverrideMaterials=[%s]，相对缩放/旋转复制自 %s 的 %s（动态读取，不写死数值）" % (SM_BULLET, M_BULLET, OPENING_PROJECTILE_BP, OPENING_PROJECTILE_BODY))
            print("  尝试关闭 CastShadow/Collision（读回确认，失败则列 PENDING）；compile_blueprint -> save_assets(%s) -> is_dirty=False" % PROJECTILE_BP)
            print("  门控与玩法参数不接蓝图：C++ Tick 的门控与 boss Launch 传入的 Damage/Speed/MaxRange/HitRadius/Direction 已覆盖")
        elif stage == "warning":
            print("[warning] 目标 %s，父类 %s" % (WARNING_BP, NATIVE_WARNING))
            print("  已存在则核对 get_parent；不存在用 BlueprintTools.create(folder_path=%s, asset_name=%s, asset_type=%s)" % (WARNING_FOLDER, WARNING_NAME, NATIVE_WARNING))
            print("  compile_blueprint -> save_assets(%s) -> is_dirty=False；只建骨架，不改父类逻辑" % WARNING_BP)
            print("  PENDING-SCHEMA: %s" % WARNING_MANUAL_PENDING)
            print("  形状提示待现场接线：Fan=从 Origin 沿 Direction 的扇形，半径 Range，总角 SpreadDegrees；Charge=Origin 沿 Direction 长 Range 窄条；Summon=Origin 圆心 Range 半径整环")
        elif stage == "verify":
            print("[verify] 只读：list_variables 查 22 个数值字段与 3 个类字段；get_properties 读 CDO；AssetTools.exists/get_parent 查两个新蓝图；不保存")
    print_host_steps()
    print("")
    print("SETUP_123 DRY_RUN 完成，未连接 UE，未改 uasset")
    return 0


def _to_name(item) -> str:
    if isinstance(item, dict):
        return str(item.get("name") or item.get("refPath") or "")
    return str(item)


def _names(result) -> list[str]:
    if isinstance(result, str):
        text = result.strip()
        if text[:1] in "[{":
            try:
                result = json.loads(text)
            except ValueError:
                return [text] if text else []
    if isinstance(result, dict):
        for key in ("names", "values", "returnValue"):
            if key in result:
                return _names(result[key])
        return []
    return [_to_name(item) for item in (result or []) if _to_name(item)]


def _num_eq(actual, expected) -> bool:
    try:
        return abs(float(actual) - float(expected)) <= 1e-4
    except Exception:
        return actual == expected


def self_check() -> int:
    problems: list[str] = []
    specs = build_specs()
    nums = numeric_specs()
    classes = class_specs()
    names = [spec["name"] for spec in specs]
    expected = set(GSC.MODEL_FIELDS) | set(GSC.EXTRA_DOUBLE_FIELDS) | set(GSC.EXTRA_CLASS_FIELDS)
    if len(names) != len(set(names)):
        problems.append("字段名重复")
    if set(names) != expected:
        problems.append("字段集合与 gpt_skill_check 不一致: 多=%s 少=%s" % (sorted(set(names) - expected), sorted(expected - set(names))))
    if len(specs) != 25:
        problems.append("字段数不是 25: %d" % len(specs))
    if len(nums) != 22 or len(classes) != 3:
        problems.append("数值/类引用数量不是 22/3: %d/%d" % (len(nums), len(classes)))
    if set(GSC.INT_FIELDS) != {spec["name"] for spec in nums if spec["kind"] == "int"}:
        problems.append("int 字段集合与 gpt_skill_check 不一致")
    if set(EXTRA_DOUBLE_DEFAULTS) != set(GSC.EXTRA_DOUBLE_FIELDS):
        problems.append("EXTRA_DOUBLE_DEFAULTS 与 gpt_skill_check 不一致")
    if set(CLASS_TARGETS) != set(GSC.EXTRA_CLASS_FIELDS):
        problems.append("CLASS_TARGETS 与 gpt_skill_check 不一致")
    balance = load_balance_config()
    for name in GSC.MODEL_FIELDS:
        if name not in balance:
            problems.append("balance_r5.json 缺模型字段 %s" % name)
    for spec in nums:
        if spec["kind"] == "int":
            if not isinstance(spec["value"], int):
                problems.append("%s 应为 int" % spec["name"])
        elif not isinstance(spec["value"], float):
            problems.append("%s 应为 float" % spec["name"])
    for spec in classes:
        target = spec["target"]
        if not target.get("value") or not target.get("keyword"):
            problems.append("%s 缺类引用目标" % spec["name"])
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Import) and any(alias.name == "mcp_ue" for alias in node.names):
            problems.append("mcp_ue 不能在模块顶层导入")
        if isinstance(node, ast.ImportFrom) and node.module == "mcp_ue":
            problems.append("mcp_ue 不能在模块顶层导入")
    run_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    for token in ("ABigFishEnemyProjectile", "ABigFishGptSkillWarning", "IsCombatBlocked(Enemy)", "IsCombatBlocked(this)"):
        if token not in run_cpp and not (Path(TOOLS / ".." / "Source" / "BigFishRoguelike" / "Private" / "BigFishEnemyProjectile.cpp")).read_text(encoding="utf-8").count(token):
            problems.append("C++ 源码缺 GPT 接线锚点: %s" % token)
    rc = GSC.main()
    if rc != 0:
        problems.append("gpt_skill_check 未通过")
    print("SETUP_123_SELF_CHECK fields=%d numeric=%d int=%d float=%d class=%d problems=%d" % (
        len(specs), len(nums), len(GSC.INT_FIELDS), len(nums) - len(GSC.INT_FIELDS), len(classes), len(problems)))
    for item in problems:
        print(" - " + item)
    return 1 if problems else 0


class Live:
    def __init__(self, args, m, M):
        self.args = args
        self.m = m
        self.M = M
        self.pending: list[str] = []
        self.failures: list[str] = []
        self.notes: list[str] = []

    def call(self, toolset, tool, arguments=None, timeout=180):
        return self.M.unwrap(self.m.call(toolset, tool, arguments or {}, timeout))

    def bp(self, tool, arguments=None, timeout=300):
        return self.call(self.M.TS_BP, tool, arguments, timeout)

    def as_ref(self, value):
        if isinstance(value, dict):
            return value if value.get("refPath") else None
        if value:
            return {"refPath": str(value)}
        return None

    def list_variables(self, blueprint: str) -> list[str]:
        result = self.bp("list_variables", {"blueprint": {"refPath": blueprint}})
        return [name for name in _names(result) if name]

    def component(self, actor_ref, name: str):
        actor_ref = self.as_ref(actor_ref)
        if not actor_ref:
            return None
        comps = self.call(self.M.TS_ACTOR, "get_components", {"actor": actor_ref}) or []
        refs = [self.M.ref_path(c) for c in comps if self.M.ref_path(c)]
        for ref in refs:
            leaf = ref.rsplit(":", 1)[-1]
            if name in leaf:
                return {"refPath": ref}
        return None

    def safe_parent(self, blueprint: str) -> str:
        try:
            return dump(self.bp("get_parent", {"blueprint": {"refPath": blueprint}}))
        except Exception as exc:
            return "ERR " + str(exc)[:200]

    def ensure_blueprint(self, asset_path: str, bp_ref: str, asset_name: str, folder: str, parent: str, parent_keyword: str) -> bool:
        exists = bool(self.call(self.M.TS_ASSET, "exists", {"path": asset_path}, 30))
        if exists:
            parent_text = self.safe_parent(bp_ref)
            if parent_keyword not in parent_text:
                self.failures.append("已有 %s 的父类不是 %s: %s" % (bp_ref, parent_keyword, parent_text[:200]))
                return False
            print("EXISTS", bp_ref, flush=True)
            return True
        try:
            created = self.bp("create", {"folder_path": folder, "asset_name": asset_name, "asset_type": {"refPath": parent}})
            print("CREATED", asset_name, dump(created)[:300], flush=True)
        except Exception as exc:
            self.failures.append("创建 %s 失败: %s" % (asset_name, str(exc)[:300]))
            return False
        if not bool(self.call(self.M.TS_ASSET, "exists", {"path": asset_path}, 30)):
            self.failures.append("创建后 AssetTools.exists 仍为 False: %s" % asset_path)
            return False
        return True

    def stage_config(self) -> None:
        wanted = numeric_specs()
        names = self.list_variables(CFG_BP)
        if not names:
            self.failures.append("BP_GameConfig list_variables 为空，蓝图路径或 MCP 可能不对")
            return
        added = []
        for spec in wanted:
            if spec["name"] in names:
                continue
            self.bp("add_variable", {"blueprint": {"refPath": CFG_BP}, "name": spec["name"], "type_name": spec["type_name"], "container_type": None})
            added.append(spec["name"])
        print("CONFIG added", len(added), " ".join(added), flush=True)
        self.bp("compile_blueprint", {"blueprint": {"refPath": CFG_BP}, "warnings_as_errors": False})
        values = {spec["name"]: spec["value"] for spec in wanted}
        ok = self.M.set_props(self.m, {"refPath": CFG_CDO}, values)
        print("CONFIG set_props", ok, flush=True)
        self.bp("compile_blueprint", {"blueprint": {"refPath": CFG_BP}, "warnings_as_errors": False})
        got = self.M.get_props(self.m, {"refPath": CFG_CDO}, list(values.keys()))
        if not isinstance(got, dict):
            got = {}
        bad = []
        for name, want in values.items():
            if not _num_eq(got.get(name), want):
                bad.append("%s want=%s got=%s" % (name, want, got.get(name)))
        if bad or not ok:
            self.failures.extend("CONFIG 回读不符: " + item for item in bad)
            if not ok and not bad:
                self.failures.append("CONFIG set_properties 返回 False")
            return
        saved = self.M.save_assets(self.m, [CFG_ASSET])
        dirty = self.M.is_dirty(self.m, CFG_ASSET)
        print("CONFIG save", saved, "dirty", dirty, flush=True)
        if not saved or dirty:
            self.failures.append("BP_GameConfig 保存未确认落盘")
        after = self.list_variables(CFG_BP)
        missing = [spec["name"] for spec in wanted if spec["name"] not in after]
        if missing:
            self.failures.append("BP_GameConfig 新增后仍缺字段: %s" % " ".join(missing))

    def stage_class_refs(self) -> None:
        specs = class_specs()
        names = self.list_variables(CFG_BP)
        missing = [spec["name"] for spec in specs if spec["name"] not in names]
        if missing:
            self.pending.append("class_refs: BP_GameConfig 缺类引用字段 %s；需先在编辑器手工新增 Class Reference（当前 BlueprintTools 无该类型）" % " ".join(missing))
            print("PENDING_SCHEMA class_refs missing", " ".join(missing), flush=True)
            for spec in specs:
                print("  MANUAL %s: %s" % (spec["name"], spec["target"]["manual"]), flush=True)
            return
        values = {spec["name"]: {"refPath": spec["target"]["value"]} for spec in specs}
        ok = self.M.set_props(self.m, {"refPath": CFG_CDO}, values)
        got = self.M.get_props(self.m, {"refPath": CFG_CDO}, list(values.keys()))
        if not isinstance(got, dict):
            got = {}
        print("CLASS_REFS set_props", ok, dump(got)[:800], flush=True)
        bad = []
        for spec in specs:
            if spec["target"]["keyword"] not in dump(got.get(spec["name"])):
                bad.append(spec["name"])
        if bad or not ok:
            self.pending.append("class_refs: set_properties 对类引用字段的取值形态需现场确认，未读回 %s" % " ".join(bad))
            return
        self.bp("compile_blueprint", {"blueprint": {"refPath": CFG_BP}, "warnings_as_errors": False})
        saved = self.M.save_assets(self.m, [CFG_ASSET])
        dirty = self.M.is_dirty(self.m, CFG_ASSET)
        print("CLASS_REFS save", saved, "dirty", dirty, flush=True)
        if not saved or dirty:
            self.failures.append("BP_GameConfig 保存未确认落盘（class_refs）")

    def stage_projectile(self) -> None:
        if not self.ensure_blueprint(PROJECTILE_ASSET, PROJECTILE_BP, PROJECTILE_NAME, PROJECTILE_FOLDER, NATIVE_PROJECTILE, "BigFishEnemyProjectile"):
            return
        self.bp("compile_blueprint", {"blueprint": {"refPath": PROJECTILE_BP}, "warnings_as_errors": False})
        cdo = self.bp("get_default_object", {"blueprint": {"refPath": PROJECTILE_BP}})
        comp_ref = self.component(cdo, PROJECTILE_MESH_COMPONENT)
        if not comp_ref:
            created = self.call(self.M.TS_ACTOR, "add_component", {"owner": {"refPath": PROJECTILE_BP}, "component_type": {"refPath": "/Script/Engine.StaticMeshComponent"}, "name": PROJECTILE_MESH_COMPONENT})
            print("PROJECTILE add_component", dump(created)[:300], flush=True)
            self.bp("compile_blueprint", {"blueprint": {"refPath": PROJECTILE_BP}, "warnings_as_errors": False})
            cdo = self.bp("get_default_object", {"blueprint": {"refPath": PROJECTILE_BP}})
            comp_ref = self.component(cdo, PROJECTILE_MESH_COMPONENT)
        if not comp_ref:
            self.failures.append("BP_EnemyProjectile 找不到 %s 组件模板" % PROJECTILE_MESH_COMPONENT)
            return
        print("PROJECTILE component", self.M.ref_path(comp_ref), flush=True)
        if not self.M.set_props(self.m, comp_ref, {"StaticMesh": {"refPath": SM_BULLET}}):
            self.failures.append("BP_EnemyProjectile 设置 StaticMesh 返回 False")
        got = self.M.get_props(self.m, comp_ref, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "RelativeRotation"])
        if "SM_Bullet" not in dump(got):
            self.failures.append("BP_EnemyProjectile StaticMesh 回读不含 SM_Bullet")
        if not self.M.set_props(self.m, comp_ref, {"OverrideMaterials": [{"refPath": M_BULLET}]}):
            self.notes.append("BP_EnemyProjectile OverrideMaterials 首次设置返回 False（可能字段大小写或默认材质需要现场确认）")
        opening = self.bp("get_default_object", {"blueprint": {"refPath": OPENING_PROJECTILE_BP}})
        body = self.component(opening, OPENING_PROJECTILE_BODY)
        for key in ("RelativeScale3D", "RelativeRotation", "RelativeLocation"):
            try:
                if body:
                    source = self.M.get_props(self.m, body, [key])
                    if isinstance(source, dict) and key in source:
                        self.M.set_props(self.m, comp_ref, {key: source[key]})
            except Exception as exc:
                self.notes.append("BP_EnemyProjectile 复制 %s 失败: %s" % (key, str(exc)[:200]))
        for key, val in (("CastShadow", False), ("GenerateOverlapEvents", False), ("CollisionEnabled", "NoCollision")):
            try:
                ok = self.M.set_props(self.m, comp_ref, {key: val})
                check = self.M.get_props(self.m, comp_ref, [key])
                print("PROJECTILE set", key, ok, dump(check)[:160], flush=True)
            except Exception as exc:
                self.notes.append("BP_EnemyProjectile %s 设置异常（现场确认）: %s" % (key, str(exc)[:160]))
        self.bp("compile_blueprint", {"blueprint": {"refPath": PROJECTILE_BP}, "warnings_as_errors": False})
        saved = self.M.save_assets(self.m, [PROJECTILE_BP])
        dirty = self.M.is_dirty(self.m, PROJECTILE_BP)
        print("PROJECTILE save", saved, "dirty", dirty, flush=True)
        if not saved or dirty:
            self.failures.append("BP_EnemyProjectile 保存未确认落盘")
        self.notes.append("BP_EnemyProjectile 外观颜色/尺寸需用户目视确认，建议使用与玩家子弹可区分的敌方材质")

    def stage_warning(self) -> None:
        if not self.ensure_blueprint(WARNING_ASSET, WARNING_BP, WARNING_NAME, WARNING_FOLDER, NATIVE_WARNING, "BigFishGptSkillWarning"):
            return
        self.bp("compile_blueprint", {"blueprint": {"refPath": WARNING_BP}, "warnings_as_errors": False})
        saved = self.M.save_assets(self.m, [WARNING_BP])
        dirty = self.M.is_dirty(self.m, WARNING_BP)
        print("WARNING save", saved, "dirty", dirty, flush=True)
        if not saved or dirty:
            self.failures.append("BP_GptSkillWarning 保存未确认落盘")
        self.pending.append(WARNING_MANUAL_PENDING)
        print("PENDING_SCHEMA warning:", WARNING_MANUAL_PENDING, flush=True)

    def stage_verify(self) -> None:
        names = self.list_variables(CFG_BP)
        missing_numeric = [spec["name"] for spec in numeric_specs() if spec["name"] not in names]
        missing_class = [spec["name"] for spec in class_specs() if spec["name"] not in names]
        print("VERIFY vars total=%d missing_numeric=%s missing_class=%s" % (len(names), missing_numeric, missing_class), flush=True)
        if missing_numeric:
            self.failures.append("verify: 缺数值字段 %s" % " ".join(missing_numeric))
        if missing_class:
            self.pending.append("verify: 缺类引用字段 %s" % " ".join(missing_class))
        if not missing_numeric:
            got = self.M.get_props(self.m, {"refPath": CFG_CDO}, [spec["name"] for spec in numeric_specs()])
            if not isinstance(got, dict):
                got = {}
            bad = [spec["name"] for spec in numeric_specs() if not _num_eq(got.get(spec["name"]), spec["value"])]
            print("VERIFY numeric readback bad=%s" % bad, flush=True)
            if bad:
                self.failures.append("verify: 数值与初值不一致 %s" % " ".join(bad))
        for asset_path, bp_ref, parent_keyword in (
            (PROJECTILE_ASSET, PROJECTILE_BP, "BigFishEnemyProjectile"),
            (WARNING_ASSET, WARNING_BP, "BigFishGptSkillWarning"),
        ):
            exists = bool(self.call(self.M.TS_ASSET, "exists", {"path": asset_path}, 30))
            print("VERIFY asset", bp_ref, "exists", exists, "parent", self.safe_parent(bp_ref)[:200], flush=True)
            if not exists:
                self.failures.append("verify: 资产不存在 %s" % bp_ref)
            elif parent_keyword not in self.safe_parent(bp_ref):
                self.failures.append("verify: %s 父类不含 %s" % (bp_ref, parent_keyword))
        print("VERIFY dirty CFG=%s PROJECTILE=%s WARNING=%s" % (
            self.M.is_dirty(self.m, CFG_ASSET), self.M.is_dirty(self.m, PROJECTILE_BP), self.M.is_dirty(self.m, WARNING_BP)), flush=True)


def parse_stages(raw: str | None, execute: bool) -> list[str]:
    if not raw:
        return list(STAGE_ORDER if not execute else DEFAULT_EXECUTE_STAGES)
    if raw.strip() == "all":
        return list(STAGE_ORDER)
    wanted = [part.strip() for part in raw.split(",") if part.strip()]
    unknown = [part for part in wanted if part not in STAGE_ORDER]
    if unknown:
        raise SystemExit("未知阶段: %s（可选 %s）" % (" ".join(unknown), ",".join(STAGE_ORDER)))
    return [stage for stage in STAGE_ORDER if stage in wanted]


def run_live(args, stages: list[str]) -> int:
    import mcp_ue as M

    url = args.mcp_url or os.environ.get("UE_MCP_URL") or M.MCP_URL
    port = urlsplit(url).port or 80
    if port == 8000 and not args.allow_default_port:
        print("REFUSE --execute: MCP 端口 8000 是共享默认端口，必须用 --mcp-url 指定本工作树专用端口，或显式加 --allow-default-port")
        return 2
    ok, text = M.probe_mcp(url, timeout=1.5)
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    m = M.Mcp(url=url, client_name="r5-123-gpt-skills")
    m.initialize(timeout=60)
    if M.is_pie_running(m):
        print("REFUSE --execute: PIE 正在运行")
        return 3
    marker_dir = ROOT / "Saved"
    marker_dir.mkdir(parents=True, exist_ok=True)
    marker = marker_dir / "r5_123_gpt_skills.marker.txt"
    token = "r5-123-gpt-skills:" + str(ROOT)
    marker.write_text(token, encoding="utf-8")
    try:
        remote = str(M.unwrap(m.call(M.TS_ASSET, "read_file", {"file_path": str(marker)}, 30)))
    except Exception as exc:
        print("REFUSE --execute: 当前 MCP 不属于本工作树（读取工作树 Saved 标记失败）:", str(exc)[:200])
        return 2
    if token not in remote:
        print("REFUSE --execute: MCP 项目身份不匹配，标记内容不符")
        return 2
    print("PROJECT_OK", ROOT, flush=True)

    live = Live(args, m, M)
    for stage in stages:
        print("=== STAGE %s ===" % stage, flush=True)
        if stage == "config":
            live.stage_config()
        elif stage == "class_refs":
            live.stage_class_refs()
        elif stage == "projectile":
            live.stage_projectile()
        elif stage == "warning":
            live.stage_warning()
        elif stage == "verify":
            live.stage_verify()
    for note in live.notes:
        print("NOTE", note)
    for item in live.pending:
        print("PENDING", item)
    for item in live.failures:
        print("FAIL", item)
    if live.failures:
        print("SETUP_123 RESULT FAIL failures=%d pending=%d" % (len(live.failures), len(live.pending)))
        return 1
    print_host_steps()
    if live.pending:
        print("SETUP_123 RESULT PENDING failures=0 pending=%d" % len(live.pending))
        return 4
    print("SETUP_123 RESULT OK")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="#123 GPT 技能编辑器接线 MCP 草案（默认 dry-run）")
    parser.add_argument("--execute", action="store_true", help="显式连接 UE MCP 执行阶段；默认只打印计划")
    parser.add_argument("--dry-run", action="store_true", help="显式 dry-run（默认行为）")
    parser.add_argument("--self-check", action="store_true", help="只做离线字段/源码自检，不连接 UE")
    parser.add_argument("--emit-defaults", action="store_true", help="打印同步 formal_defaults 的片段，不连接 UE")
    parser.add_argument("--mcp-url", default=None, help="MCP 地址；默认读 UE_MCP_URL 或 http://127.0.0.1:8000/mcp")
    parser.add_argument("--stages", default=None, help="逗号分隔: %s 或 all" % ",".join(STAGE_ORDER))
    parser.add_argument("--allow-default-port", action="store_true", help="允许 --execute 连接默认 8000 端口（可能是别的编辑器）")
    args = parser.parse_args(argv)
    if sum(1 for flag in (args.execute, args.self_check, args.emit_defaults) if flag) > 1:
        parser.error("--execute / --self-check / --emit-defaults 只能选一个")
    if args.self_check:
        return self_check()
    if args.emit_defaults:
        return emit_defaults()
    stages = parse_stages(args.stages, args.execute)
    if args.dry_run and args.execute:
        parser.error("--execute 与 --dry-run 不能同时使用")
    if args.execute:
        return run_live(args, stages)
    return print_plan(stages)


if __name__ == "__main__":
    raise SystemExit(main())
