# -*- coding: utf-8 -*-
"""#123 GPT 技能编辑器接线 MCP 脚本。

默认 dry-run，只打印阶段、字段与宿主同步清单，不导入 MCP 客户端也不连接 UE。
显式传入 --execute 与 --mcp-url（或设置 UE_MCP_URL）才会连接。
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
import gen_123_gpt_skill_meshes as GM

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
SUMMON_ASSET = "/Game/Game/Enemies/BP_Enemy_Normal"
SUMMON_BP = SUMMON_ASSET + ".BP_Enemy_Normal"
NATIVE_PROJECTILE = "/Script/BigFishRoguelike.BigFishEnemyProjectile"
NATIVE_WARNING = "/Script/BigFishRoguelike.BigFishGptSkillWarning"
SM_WHALE_PROJECTILE = "/Game/Game/Weapons/SM_WhaleProjectile.SM_WhaleProjectile"
M_WHALE_PROJECTILE = "/Game/Game/Weapons/M_WhaleProjectile.M_WhaleProjectile"
SM_DUST_RING = "/Game/Game/Art/Env/SM_DustRing.SM_DustRing"
M_DUST_RING = "/Game/Game/Art/Env/M_DustRing.M_DustRing"
MESH_FOLDER = "/Game/Game/Art/Env"
FAN_MESH_ASSET = MESH_FOLDER + "/" + GM.FAN_NAME
LANE_MESH_ASSET = MESH_FOLDER + "/" + GM.LANE_NAME
UOBJECT_CLASS = "/Script/CoreUObject.Object"
PROJECTILE_MESH_COMPONENT = "ProjectileMesh"
WARNING_COMPONENTS = ("FanMesh", "ChargeMesh", "SummonMesh")
WARNING_EVENT_GRAPH_PENDING = (
    "BP_GptSkillWarning 的 OnGptWarningStarted / OnGptWarningEnded 事件图尚未自动化；"
    "三个 StaticMeshComponent 已就绪，OnGptWarningStarted 的 Switch on Enum、SetVisibility 与 SetRelativeScale3D 仍需编辑器接线"
)

EXTRA_DOUBLE_DEFAULTS = {name: float(F.FORMAL_CFG[name]) for name in GSC.EXTRA_DOUBLE_FIELDS}

CLASS_TARGETS = {
    "GptFanProjectileClass": {
        "value": F.FORMAL_CLASS_CFG["GptFanProjectileClass"],
        "asset": PROJECTILE_ASSET,
        "keyword": "Default__BP_EnemyProjectile_C",
        "base": NATIVE_PROJECTILE,
        "object_class": UOBJECT_CLASS,
    },
    "GptSummonEnemyClass": {
        "value": F.FORMAL_CLASS_CFG["GptSummonEnemyClass"],
        "asset": SUMMON_ASSET,
        "keyword": "Default__BP_Enemy_Normal_C",
        "base": "/Script/Engine.Actor",
        "object_class": UOBJECT_CLASS,
    },
    "GptWarningActorClass": {
        "value": F.FORMAL_CLASS_CFG["GptWarningActorClass"],
        "asset": WARNING_ASSET,
        "keyword": "Default__BP_GptSkillWarning_C",
        "base": NATIVE_WARNING,
        "object_class": UOBJECT_CLASS,
    },
}

STAGE_ORDER = ("config", "meshes", "projectile", "warning", "class_refs", "verify")
DEFAULT_EXECUTE_STAGES = ("config", "meshes", "projectile", "warning", "class_refs")


def load_balance_config() -> dict:
    payload = json.loads((ROOT / "Tools" / "balance_r5.json").read_text(encoding="utf-8"))
    return payload.get("config", {})


def build_specs() -> list[dict]:
    specs: list[dict] = []
    for name in GSC.MODEL_FIELDS:
        if name in GSC.INT_FIELDS:
            specs.append({"name": name, "kind": "int", "type_name": "int", "value": int(F.FORMAL_CFG[name]), "source": "balance_r5.json / FORMAL_CFG"})
        else:
            specs.append({"name": name, "kind": "float", "type_name": "float", "value": float(F.FORMAL_CFG[name]), "source": "balance_r5.json / FORMAL_CFG"})
    for name in GSC.EXTRA_DOUBLE_FIELDS:
        specs.append({"name": name, "kind": "float", "type_name": "float", "value": float(F.FORMAL_CFG[name]), "source": "实现建议 / FORMAL_CFG"})
    for name in GSC.EXTRA_CLASS_FIELDS:
        target = CLASS_TARGETS[name]
        specs.append({"name": name, "kind": "class", "value": target["value"], "source": "对象引用默认对象", "target": target})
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
    print("FORMAL_CLASS_CFG 同步片段（3 个类引用字段，值是对象引用 CDO，不是 Class Reference）:")
    print("FORMAL_CLASS_CFG = {")
    for spec in class_specs():
        print('    "%s": "%s",' % (spec["name"], spec["value"]))
    print("}")
    print("")
    print("Tools/verify_gate.py 的 config_member_check 已按 FORMAL_CFG + FORMAL_CLASS_CFG 并集接受这 3 个名字。")
    return 0


def print_host_steps() -> None:
    print("")
    print("宿主同步步骤（MCP 阶段成功后；资产基线必须在编辑器关闭后记录）")
    print("1. Tools/formal_defaults.py 已有 22 个数值字段与 FORMAL_CLASS_CFG 3 个对象引用默认对象；verify_gate.config_member_check 已接受并集")
    print("2. python Tools/balance_model.py report  重算模型报告；python Tools/test_balance_model.py 自检")
    print("3. Tools/check_asset_hash.py 的 ASSETS 增加 BP_EnemyProjectile、BP_GptSkillWarning、SM_GptSkillFan、SM_GptSkillLane")
    print("   关闭编辑器后依次执行: python Tools/check_asset_hash.py record --force / backup / verify")
    print("4. python Tools/gpt_skill_check.py、python Tools/test_123_gpt_skills.py、python Tools/playcheck.py 重跑；PIE 阶段按 docs/r5-123-gpt-skills-editor-checklist.md 执行")
    print("5. BP_GptSkillWarning 的事件图完成前仍输出 PENDING（退出码 4），不要把它当作接线完成")
    print("6. 资产变化后再提交，不要提交 Saved/ 下的临时探测文件")


def print_plan(stages: list[str]) -> int:
    specs = build_specs()
    nums = numeric_specs()
    classes = class_specs()
    print("SETUP_123 dry-run（默认不连接 UE；只有 --execute 且显式 MCP 地址才会连接）")
    print("工作树:", ROOT)
    print("字段合计 %d：数值 %d（int %d / float %d），对象引用 %d" % (
        len(specs), len(nums), len(GSC.INT_FIELDS), len(nums) - len(GSC.INT_FIELDS), len(classes)))
    for spec in specs:
        if spec["kind"] == "class":
            print("  %-24s object_ref -> %-75s [%s]" % (spec["name"], spec["value"], spec["source"]))
        else:
            print("  %-24s %-6s = %-12s  [%s]" % (spec["name"], spec["kind"], spec["value"], spec["source"]))
    print("")
    for stage in stages:
        if stage == "config":
            print("[config] BP_GameConfig=%s" % CFG_BP)
            print("  改前快照旧成员与 CDO 值；BlueprintTools.list_variables -> add_variable（int %d 个，float %d 个）" % (len(GSC.INT_FIELDS), len(nums) - len(GSC.INT_FIELDS)))
            print("  compile_blueprint -> set_properties 写 CDO %d 个数值 -> 读回并核对旧成员不变 -> compile_blueprint" % len(nums))
            print("  AssetTools.save_assets 只保存包路径 %s（不 save 空列表）-> is_dirty=False" % CFG_ASSET)
        elif stage == "meshes":
            print("[meshes] 用 StaticMeshTools.import_file 导入 %s 与 %s（源 %s）" % (GM.FAN_NAME, GM.LANE_NAME, GM.SOURCE_DIR))
            print("  import_materials=False import_textures=False combine_meshes=True；回读三角面数与包围盒")
        elif stage == "projectile":
            print("[projectile] 目标 %s，父类 %s" % (PROJECTILE_BP, NATIVE_PROJECTILE))
            print("  已存在核对 get_parent；不存在用 BlueprintTools.create(folder_path=%s, asset_name=%s, asset_type=%s)" % (PROJECTILE_FOLDER, PROJECTILE_NAME, NATIVE_PROJECTILE))
            print("  StaticMeshComponent %s：StaticMesh=%s，OverrideMaterials=[%s]，缩放 (2,2,2)，旋转 0，NoCollision，无投影" % (PROJECTILE_MESH_COMPONENT, SM_WHALE_PROJECTILE, M_WHALE_PROJECTILE))
            print("  compile_blueprint -> save_assets 只保存包路径 %s -> is_dirty=False" % PROJECTILE_ASSET)
        elif stage == "warning":
            print("[warning] 目标 %s，父类 %s" % (WARNING_BP, NATIVE_WARNING))
            print("  三个 StaticMeshComponent：FanMesh=%s，ChargeMesh=%s，SummonMesh=%s；OverrideMaterials=[%s]" % (GM.FAN_NAME, GM.LANE_NAME, "SM_DustRing", M_DUST_RING))
            print("  RelativeLocation=(0,0,2)，RelativeRotation=0，RelativeScale3D=1，Mobility=Movable，bVisible=false，NoCollision，无投影，无重叠事件")
            print("  compile_blueprint -> save_assets 只保存包路径 %s -> is_dirty=False" % WARNING_ASSET)
            print("  PENDING-SCHEMA: %s" % WARNING_EVENT_GRAPH_PENDING)
        elif stage == "class_refs":
            print("[class_refs] 用 ObjectTools.set_properties 写 CDO 的 3 个对象引用默认对象（不是 Class Reference）")
            print("  缺字段或字段类型不是 %s 时，用 BlueprintTools.remove_variable + add_object_variable(object_class=%s) 重建" % (UOBJECT_CLASS, UOBJECT_CLASS))
            for spec in classes:
                print("    %-24s <- %s" % (spec["name"], spec["value"]))
            print("  逐个回读 Default__..._C；旧成员快照不变；compile_blueprint -> save_assets 只保存 %s -> is_dirty=False" % CFG_ASSET)
        elif stage == "verify":
            print("[verify] 只读：list_variables 查 22 个数值字段与 3 个对象引用字段；get_properties 读 25 个 CDO 值；检查两个新蓝图父类、导入网格与脏标记")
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


def _prop(data, name):
    if not isinstance(data, dict):
        return None
    wanted = str(name).lower()
    for key, value in data.items():
        if str(key).lower() == wanted:
            return value
    return None


def _vec_eq(value, want) -> bool:
    if not isinstance(value, dict):
        return False
    low = {str(k).lower(): v for k, v in value.items()}
    for axis in ("x", "y", "z"):
        if axis not in want:
            continue
        try:
            if abs(float(low.get(axis)) - float(want[axis])) > 1e-3:
                return False
        except (TypeError, ValueError):
            return False
    return True


def _rot_zero(value) -> bool:
    if not isinstance(value, dict):
        return False
    low = {str(k).lower(): v for k, v in value.items()}
    keys = ("pitch", "yaw", "roll") if any(k in low for k in ("pitch", "yaw", "roll")) else ("x", "y", "z")
    try:
        return all(abs(float(low.get(k, 0.0))) <= 1e-3 for k in keys)
    except (TypeError, ValueError):
        return False


def _is_false(value) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value is False
    try:
        return float(value) == 0.0
    except (TypeError, ValueError):
        return str(value).strip().lower() in ("false", "0", "no")


def _is_true(value) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value is True
    try:
        return float(value) != 0.0
    except (TypeError, ValueError):
        return str(value).strip().lower() in ("true", "1", "yes")


def _is_movable(value) -> bool:
    text = str(value).strip().lower()
    return text in ("movable", "ecomponentmobility::movable", "2", "2.0") or text.endswith("::movable")


def _collision_ok(value) -> bool:
    if not isinstance(value, dict):
        return False
    low = {str(k).lower(): v for k, v in value.items()}
    enabled = low.get("collisionenabled")
    profile = low.get("collisionprofilename")
    enabled_ok = enabled is not None and ("nocollision" in str(enabled).lower() or (not isinstance(enabled, bool) and enabled == 0))
    profile_ok = profile is None or "nocollision" in str(profile).lower()
    return bool(enabled_ok and profile_ok)


def _values_equal(left, right) -> bool:
    if isinstance(left, dict) and isinstance(right, dict):
        if set(left) != set(right):
            return False
        return all(_values_equal(left[key], right[key]) for key in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_values_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, bool) or isinstance(right, bool):
        return left == right
    try:
        return abs(float(left) - float(right)) <= 1e-3
    except (TypeError, ValueError):
        return left == right


def _bounds_ok(got, want) -> bool:
    for key in ("min", "max"):
        actual = _prop(got, key)
        if not isinstance(actual, dict):
            return False
        expected = want[key]
        for index, axis in enumerate(("x", "y", "z")):
            try:
                if abs(float(_prop(actual, axis)) - float(expected[index])) > 0.5:
                    return False
            except (TypeError, ValueError):
                return False
    return True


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
        problems.append("数值/对象引用数量不是 22/3: %d/%d" % (len(nums), len(classes)))
    if set(GSC.INT_FIELDS) != {spec["name"] for spec in nums if spec["kind"] == "int"}:
        problems.append("int 字段集合与 gpt_skill_check 不一致")
    if set(EXTRA_DOUBLE_DEFAULTS) != set(GSC.EXTRA_DOUBLE_FIELDS):
        problems.append("EXTRA_DOUBLE_DEFAULTS 与 gpt_skill_check 不一致")
    if set(CLASS_TARGETS) != set(GSC.EXTRA_CLASS_FIELDS):
        problems.append("CLASS_TARGETS 与 gpt_skill_check 不一致")
    balance = load_balance_config()
    for name in list(GSC.MODEL_FIELDS) + list(GSC.EXTRA_DOUBLE_FIELDS):
        if name not in F.FORMAL_CFG:
            problems.append("FORMAL_CFG 缺字段 %s" % name)
        if name not in balance:
            problems.append("balance_r5.json 缺数值字段 %s" % name)
        elif name in F.FORMAL_CFG and not _num_eq(balance[name], F.FORMAL_CFG[name]):
            problems.append("balance_r5.json.%s 与 FORMAL_CFG 不一致" % name)
    for name in GSC.EXTRA_CLASS_FIELDS:
        if name not in F.FORMAL_CLASS_CFG:
            problems.append("FORMAL_CLASS_CFG 缺字段 %s" % name)
        elif F.FORMAL_CLASS_CFG[name] != CLASS_TARGETS[name]["value"]:
            problems.append("FORMAL_CLASS_CFG.%s 与 CLASS_TARGETS 不一致" % name)
    for spec in nums:
        if spec["kind"] == "int":
            if not isinstance(spec["value"], int):
                problems.append("%s 应为 int" % spec["name"])
        elif not isinstance(spec["value"], float):
            problems.append("%s 应为 float" % spec["name"])
        if spec["name"] in F.FORMAL_CFG and not _num_eq(spec["value"], F.FORMAL_CFG[spec["name"]]):
            problems.append("%s 的 spec 值不等于 FORMAL_CFG" % spec["name"])
    for spec in classes:
        target = spec["target"]
        if not target.get("value") or not target.get("keyword"):
            problems.append("%s 缺对象引用目标" % spec["name"])
        if target.get("object_class") != UOBJECT_CLASS:
            problems.append("%s 的 object_class 必须是 %s，否则 CDO 默认对象不可写" % (spec["name"], UOBJECT_CLASS))
        if not str(target.get("value", "")).startswith(str(target.get("asset", "")) + ".Default__"):
            problems.append("%s 默认值不是 CDO 对象路径" % spec["name"])
        if not str(target.get("keyword", "")).startswith("Default__"):
            problems.append("%s keyword 必须锁定 CDO 对象" % spec["name"])
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Import) and any(alias.name == "mcp_ue" for alias in node.names):
            problems.append("mcp_ue 不能在模块顶层导入")
        if isinstance(node, ast.ImportFrom) and node.module == "mcp_ue":
            problems.append("mcp_ue 不能在模块顶层导入")
    for item in GM.geometry_problems() + GM.file_problems():
        problems.append("预警网格: " + item)
    run_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    projectile_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishEnemyProjectile.cpp").read_text(encoding="utf-8")
    for token in ("ABigFishEnemyProjectile", "ABigFishGptSkillWarning", "IsCombatBlocked(Enemy)", "IsCombatBlocked(this)"):
        if token not in run_cpp and token not in projectile_cpp:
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
        self._schema = None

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

    def asset_exists(self, asset_path: str) -> bool:
        return bool(self.call(self.M.TS_ASSET, "exists", {"path": asset_path}, 30))

    def get_values(self, ref, names: list[str]) -> dict:
        if not names:
            return {}
        got = self.M.get_props(self.m, ref, list(names))
        return got if isinstance(got, dict) else {}

    def property_schema(self, name: str) -> dict:
        if self._schema is None:
            got = self.call(self.M.TS_OBJECT, "list_properties", {"instance": {"refPath": CFG_CDO}}, 120)
            self._schema = got if isinstance(got, dict) else {}
        for key, value in self._schema.items():
            if str(key).lower() == str(name).lower():
                return value if isinstance(value, dict) else {}
        return {}

    def var_title(self, name: str) -> str:
        return str((self.property_schema(name) or {}).get("title") or "")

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

    def cdo_ref(self, blueprint: str) -> str:
        try:
            got = self.bp("get_default_object", {"blueprint": {"refPath": blueprint}})
        except Exception as exc:
            self.failures.append("get_default_object(%s) 失败: %s" % (blueprint, str(exc)[:200]))
            return ""
        path = self.M.ref_path(got)
        if not path:
            self.failures.append("get_default_object(%s) 为空" % blueprint)
        return path

    def compile_bp(self, blueprint: str) -> None:
        self.bp("compile_blueprint", {"blueprint": {"refPath": blueprint}, "warnings_as_errors": False})

    def ensure_blueprint(self, asset_path: str, bp_ref: str, asset_name: str, folder: str, parent: str, parent_keyword: str) -> bool:
        exists = self.asset_exists(asset_path)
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
        if not self.asset_exists(asset_path):
            self.failures.append("创建后 AssetTools.exists 仍为 False: %s" % asset_path)
            return False
        parent_text = self.safe_parent(bp_ref)
        if parent_keyword not in parent_text:
            self.failures.append("新建 %s 的父类不是 %s: %s" % (bp_ref, parent_keyword, parent_text[:200]))
            return False
        return True

    def save_only(self, packages: list[str], label: str) -> bool:
        assets = [package for package in packages if package]
        if not assets:
            self.failures.append("%s save_assets 空列表被拒绝" % label)
            return False
        saved = self.M.save_assets(self.m, assets)
        print("%s save %s" % (label, saved), flush=True)
        if not saved:
            self.failures.append("%s save_assets 未确认: %s" % (label, assets))
        return bool(saved)

    def ensure_clean(self, asset_path: str, label: str) -> bool:
        dirty = self.M.is_dirty(self.m, asset_path)
        print("%s dirty %s = %s" % (label, asset_path, dirty), flush=True)
        if dirty:
            self.failures.append("%s 保存后仍 dirty: %s" % (label, asset_path))
        return not dirty

    def try_prop(self, ref, name: str, candidate, check):
        try:
            ok = self.M.set_props(self.m, ref, {name: candidate})
        except Exception as exc:
            return False, "set exception: " + str(exc)[:160]
        got = self.get_values(ref, [name])
        value = _prop(got, name)
        if ok and check(value):
            return True, ""
        return False, "set=%s readback=%s" % (ok, dump(got)[:220])

    def require_prop(self, ref, name: str, candidates: list, check, label: str) -> bool:
        detail = ""
        for candidate in candidates:
            ok, why = self.try_prop(ref, name, candidate, check)
            if ok:
                print("%s %s OK" % (label, name), flush=True)
                return True
            detail = why
        self.failures.append("%s %s 设置/读回失败: %s" % (label, name, detail))
        return False

    def set_mesh(self, ref, mesh: str, material: str, label: str) -> bool:
        variants = (
            {"StaticMesh": {"refPath": mesh}, "OverrideMaterials": [{"refPath": material}]},
            {"StaticMesh": mesh, "overrideMaterials": [{"refPath": material}]},
        )
        last = ""
        mesh_short = mesh.split(".")[0].rsplit("/", 1)[-1]
        material_short = material.split(".")[0].rsplit("/", 1)[-1]
        for values in variants:
            try:
                ok = self.M.set_props(self.m, ref, values)
            except Exception as exc:
                last = str(exc)[:180]
                continue
            got = self.get_values(ref, ["StaticMesh", "OverrideMaterials"])
            mesh_ok = mesh_short in dump(_prop(got, "StaticMesh"))
            material_ok = material_short in dump(_prop(got, "OverrideMaterials"))
            if ok and mesh_ok and material_ok:
                print("%s mesh/material OK mesh=%s material=%s" % (label, mesh_short, material_short), flush=True)
                return True
            last = "set=%s readback=%s" % (ok, dump(got)[:240])
        self.failures.append("%s 网格/材质设置失败: %s" % (label, last))
        return False

    def set_body_no_collision(self, ref, label: str) -> bool:
        candidate = {"collisionEnabled": "NoCollision", "collisionProfileName": "NoCollision"}
        last = ""
        for name in ("BodyInstance", "bodyInstance"):
            try:
                ok = self.M.set_props(self.m, ref, {name: candidate})
            except Exception as exc:
                last = str(exc)[:180]
                continue
            for read_name in ("BodyInstance", "bodyInstance"):
                got = self.get_values(ref, [read_name])
                body = _prop(got, read_name)
                if isinstance(body, dict) and _collision_ok(body):
                    print("%s %s OK NoCollision" % (label, name), flush=True)
                    return True
                last = "set=%s readback=%s" % (ok, dump(got)[:220])
        self.failures.append("%s BodyInstance NoCollision 设置/读回失败: %s" % (label, last))
        return False

    def configure_component(self, ref, label: str, mesh: str, material: str, location: dict, scale: dict, visible: bool, movable: bool) -> bool:
        ok = self.set_mesh(ref, mesh, material, label)
        ok = self.require_prop(ref, "RelativeLocation", [location], lambda v: _vec_eq(v, location), label) and ok
        ok = self.require_prop(ref, "RelativeRotation", [{"pitch": 0.0, "yaw": 0.0, "roll": 0.0}, {"x": 0.0, "y": 0.0, "z": 0.0}], _rot_zero, label) and ok
        ok = self.require_prop(ref, "RelativeScale3D", [scale], lambda v: _vec_eq(v, scale), label) and ok
        ok = self.require_prop(ref, "CastShadow", [False], _is_false, label) and ok
        ok = self.require_prop(ref, "bGenerateOverlapEvents", [False], _is_false, label) and ok
        ok = self.require_prop(ref, "bVisible", [bool(visible)], _is_true if visible else _is_false, label) and ok
        ok = self.set_body_no_collision(ref, label) and ok
        if movable:
            ok = self.require_prop(ref, "Mobility", ["Movable", 2], _is_movable, label) and ok
        return ok

    def ensure_component(self, blueprint: str, name: str, label: str):
        cdo = self.cdo_ref(blueprint)
        comp = self.component(cdo, name) if cdo else None
        if comp:
            return comp
        try:
            created = self.call(self.M.TS_ACTOR, "add_component", {"owner": {"refPath": blueprint}, "component_type": {"refPath": "/Script/Engine.StaticMeshComponent"}, "name": name})
            print("%s add_component %s -> %s" % (label, name, dump(created)[:240]), flush=True)
        except Exception as exc:
            self.failures.append("%s add_component %s 失败: %s" % (label, name, str(exc)[:200]))
            return None
        self.compile_bp(blueprint)
        cdo = self.cdo_ref(blueprint)
        comp = self.component(cdo, name) if cdo else None
        if not comp:
            self.failures.append("%s 找不到组件 %s" % (label, name))
        return comp

    def stage_config(self) -> None:
        wanted = numeric_specs()
        names = self.list_variables(CFG_BP)
        if not names:
            self.failures.append("BP_GameConfig list_variables 为空，蓝图路径或 MCP 可能不对")
            return
        before_values = self.get_values(CFG_CDO, names)
        added = []
        for spec in wanted:
            if spec["name"] in names:
                continue
            self.bp("add_variable", {"blueprint": {"refPath": CFG_BP}, "name": spec["name"], "type_name": spec["type_name"]})
            added.append(spec["name"])
        print("CONFIG added", len(added), " ".join(added), flush=True)
        after_add = self.list_variables(CFG_BP)
        lack = [spec["name"] for spec in wanted if spec["name"] not in after_add]
        if lack:
            self.failures.append("BP_GameConfig 加字段后仍缺: %s" % " ".join(lack))
            return
        self.compile_bp(CFG_BP)
        values = {spec["name"]: spec["value"] for spec in wanted}
        ok = self.M.set_props(self.m, {"refPath": CFG_CDO}, values)
        print("CONFIG set_props", ok, flush=True)
        got = self.get_values(CFG_CDO, list(values.keys()))
        bad = []
        for name, want in values.items():
            if not _num_eq(_prop(got, name), want):
                bad.append("%s want=%s got=%s" % (name, want, _prop(got, name)))
        if bad or not ok:
            self.failures.extend("CONFIG 回读不符: " + item for item in bad)
            if not ok and not bad:
                self.failures.append("CONFIG set_properties 返回 False")
            return
        unrelated = [name for name in names if name not in values]
        after_unrelated = self.get_values(CFG_CDO, unrelated)
        changed = [name for name in unrelated if name in before_values and (name not in after_unrelated or not _values_equal(after_unrelated[name], before_values[name]))]
        if changed:
            self.failures.append("CONFIG 无关字段被改: %s" % " ".join(changed))
            return
        self.compile_bp(CFG_BP)
        got2 = self.get_values(CFG_CDO, list(values.keys()))
        bad2 = [name for name, want in values.items() if not _num_eq(_prop(got2, name), want)]
        if bad2:
            self.failures.append("CONFIG compile 后读回不符: %s" % " ".join(bad2))
            return
        if not self.save_only([CFG_ASSET], "CONFIG"):
            return
        if not self.ensure_clean(CFG_ASSET, "CONFIG"):
            return
        after = self.list_variables(CFG_BP)
        missing = [spec["name"] for spec in wanted if spec["name"] not in after]
        if missing:
            self.failures.append("BP_GameConfig 新增后仍缺字段: %s" % " ".join(missing))
        print("CONFIG OK fields=%d unrelated_unchanged=%d saved=%s" % (len(wanted), len(unrelated), CFG_ASSET), flush=True)

    def stage_meshes(self) -> None:
        meshes = GM.build_meshes()
        for name in GM.MESH_NAMES:
            asset = MESH_FOLDER + "/" + name
            obj_ref = asset + "." + name
            source = GM.mesh_path(name)
            facts = GM.mesh_facts(meshes[name])
            print("[meshes] %s <- %s" % (obj_ref, source), flush=True)
            if not source.is_file():
                self.failures.append("预警网格源文件不存在: %s" % source)
                continue
            if not self.asset_exists(asset):
                try:
                    created = self.call(self.M.TS_STATICMESH, "import_file", {
                        "folder_path": MESH_FOLDER, "asset_name": name, "source_file": str(source),
                        "import_materials": False, "import_textures": False, "combine_meshes": True,
                    }, 300)
                    print("MESH import", name, dump(created)[:200], flush=True)
                except Exception as exc:
                    self.failures.append("MESH import %s 失败: %s" % (name, str(exc)[:240]))
                    continue
            if not self.asset_exists(asset):
                self.failures.append("MESH import 后不存在: %s" % asset)
                continue
            if self.M.is_dirty(self.m, asset):
                self.save_only([asset], "MESH " + name)
            try:
                triangles = int(self.call(self.M.TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": obj_ref}}, 60))
            except Exception as exc:
                triangles = -1
                self.notes.append("MESH %s 三角面读取失败: %s" % (name, str(exc)[:160]))
            bounds = self.call(self.M.TS_STATICMESH, "get_bounds", {"mesh": {"refPath": obj_ref}}, 60) or {}
            if triangles != facts["triangles"]:
                self.failures.append("MESH %s 三角面=%s，应为 %d" % (name, triangles, facts["triangles"]))
            if not _bounds_ok(bounds, facts["bounds"]):
                self.failures.append("MESH %s 包围盒读回不符: %s" % (name, dump(bounds)[:220]))
            print("MESH %s triangles=%s bounds=%s" % (name, triangles, dump(bounds)[:220]), flush=True)
            self.ensure_clean(asset, "MESH " + name)

    def stage_projectile(self) -> None:
        if not self.ensure_blueprint(PROJECTILE_ASSET, PROJECTILE_BP, PROJECTILE_NAME, PROJECTILE_FOLDER, NATIVE_PROJECTILE, "BigFishEnemyProjectile"):
            return
        self.compile_bp(PROJECTILE_BP)
        comp = self.ensure_component(PROJECTILE_BP, PROJECTILE_MESH_COMPONENT, "PROJECTILE")
        if not comp:
            return
        print("PROJECTILE component", self.M.ref_path(comp), flush=True)
        self.configure_component(comp, "PROJECTILE", SM_WHALE_PROJECTILE, M_WHALE_PROJECTILE, {"x": 0.0, "y": 0.0, "z": 0.0}, {"x": 2.0, "y": 2.0, "z": 2.0}, True, False)
        self.compile_bp(PROJECTILE_BP)
        cdo = self.cdo_ref(PROJECTILE_BP)
        comp2 = self.component(cdo, PROJECTILE_MESH_COMPONENT) if cdo else None
        if not comp2:
            self.failures.append("BP_EnemyProjectile compile 后找不到 %s" % PROJECTILE_MESH_COMPONENT)
            return
        got = self.get_values(comp2, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "RelativeRotation", "CastShadow", "bVisible"])
        if "SM_WhaleProjectile" not in dump(_prop(got, "StaticMesh")) or "M_WhaleProjectile" not in dump(_prop(got, "OverrideMaterials")):
            self.failures.append("BP_EnemyProjectile 最终网格/材质读回不符: %s" % dump(got)[:260])
        if not _vec_eq(_prop(got, "RelativeScale3D"), {"x": 2.0, "y": 2.0, "z": 2.0}):
            self.failures.append("BP_EnemyProjectile 最终 RelativeScale3D 不是 (2,2,2): %s" % dump(_prop(got, "RelativeScale3D")))
        if not _is_false(_prop(got, "CastShadow")):
            self.failures.append("BP_EnemyProjectile 最终 CastShadow 不是 false")
        self.save_only([PROJECTILE_ASSET], "PROJECTILE")
        self.ensure_clean(PROJECTILE_ASSET, "PROJECTILE")
        self.notes.append("BP_EnemyProjectile 用鲸鱼弹新网格与材质，2 倍尺寸、不投影不变")

    def stage_warning(self) -> None:
        if not self.ensure_blueprint(WARNING_ASSET, WARNING_BP, WARNING_NAME, WARNING_FOLDER, NATIVE_WARNING, "BigFishGptSkillWarning"):
            return
        self.compile_bp(WARNING_BP)
        warning_components = (
            ("FanMesh", FAN_MESH_ASSET + ".SM_GptSkillFan"),
            ("ChargeMesh", LANE_MESH_ASSET + ".SM_GptSkillLane"),
            ("SummonMesh", SM_DUST_RING),
        )
        for comp_name, mesh_ref in warning_components:
            comp = self.ensure_component(WARNING_BP, comp_name, "WARNING")
            if not comp:
                continue
            print("WARNING component", comp_name, self.M.ref_path(comp), flush=True)
            self.configure_component(comp, "WARNING." + comp_name, mesh_ref, M_DUST_RING, {"x": 0.0, "y": 0.0, "z": 2.0}, {"x": 1.0, "y": 1.0, "z": 1.0}, False, True)
        self.compile_bp(WARNING_BP)
        cdo = self.cdo_ref(WARNING_BP)
        for comp_name in WARNING_COMPONENTS:
            comp = self.component(cdo, comp_name) if cdo else None
            if not comp:
                self.failures.append("BP_GptSkillWarning compile 后找不到组件 %s" % comp_name)
                continue
            got = self.get_values(comp, ["bVisible", "Mobility", "RelativeLocation"])
            if not _is_false(_prop(got, "bVisible")):
                self.failures.append("BP_GptSkillWarning.%s 最终 bVisible 不是 false" % comp_name)
            if not _is_movable(_prop(got, "Mobility")):
                self.failures.append("BP_GptSkillWarning.%s 最终 Mobility 不是 Movable: %s" % (comp_name, dump(_prop(got, "Mobility"))))
        self.save_only([WARNING_ASSET], "WARNING")
        self.ensure_clean(WARNING_ASSET, "WARNING")
        self.pending.append(WARNING_EVENT_GRAPH_PENDING)
        print("PENDING_SCHEMA warning:", WARNING_EVENT_GRAPH_PENDING, flush=True)

    def stage_class_refs(self) -> None:
        specs = class_specs()
        target_names = {spec["name"] for spec in specs}
        for spec in specs:
            if not self.asset_exists(spec["target"]["asset"]):
                self.failures.append("class_refs 依赖资产不存在: %s（先执行 projectile/warning）" % spec["target"]["asset"])
        if self.failures:
            return
        names = self.list_variables(CFG_BP)
        if not names:
            self.failures.append("BP_GameConfig list_variables 为空，蓝图路径或 MCP 可能不对")
            return
        before_values = self.get_values(CFG_CDO, names)
        self._schema = None
        wrong = [spec["name"] for spec in specs if spec["name"] in names and self.var_title(spec["name"]) != UOBJECT_CLASS]
        if wrong:
            for name in wrong:
                self.bp("remove_variable", {"blueprint": {"refPath": CFG_BP}, "name": name}, 120)
                print("CLASS_REFS replace", name, "old_title=" + self.var_title(name), flush=True)
            self.compile_bp(CFG_BP)
            self._schema = None
        names = self.list_variables(CFG_BP)
        missing = [spec["name"] for spec in specs if spec["name"] not in names]
        for name in missing:
            self.bp("add_object_variable", {"blueprint": {"refPath": CFG_BP}, "name": name, "object_class": {"refPath": UOBJECT_CLASS}}, 120)
            print("CLASS_REFS add_object_variable", name, UOBJECT_CLASS, flush=True)
        if missing:
            self.compile_bp(CFG_BP)
            self._schema = None
        after = self.list_variables(CFG_BP)
        absent = [spec["name"] for spec in specs if spec["name"] not in after]
        if absent:
            self.failures.append("CLASS_REFS 添加后仍缺字段: %s" % " ".join(absent))
            return
        bad_titles = [(spec["name"], self.var_title(spec["name"])) for spec in specs if self.var_title(spec["name"]) != UOBJECT_CLASS]
        if bad_titles:
            self.failures.append("CLASS_REFS 字段不是 UObject 对象引用: %s" % bad_titles)
            return
        for spec in specs:
            target = spec["target"]
            keyword = target["keyword"]
            candidates = [{"refPath": target["value"]}, target["value"]]
            good = False
            last = ""
            for candidate in candidates:
                try:
                    ok = self.M.set_props(self.m, {"refPath": CFG_CDO}, {spec["name"]: candidate})
                except Exception as exc:
                    last = str(exc)[:180]
                    continue
                got = self.get_values(CFG_CDO, [spec["name"]])
                value = _prop(got, spec["name"])
                if ok and keyword in dump(value):
                    print("CLASS_REFS set %s -> %s" % (spec["name"], keyword), flush=True)
                    good = True
                    break
                last = "set=%s readback=%s" % (ok, dump(value)[:220])
            if not good:
                self.failures.append("CLASS_REFS %s 默认对象写入/读回失败: %s" % (spec["name"], last))
                return
        unrelated = [name for name in names if name not in target_names]
        after_values = self.get_values(CFG_CDO, unrelated)
        changed = [name for name in unrelated if name in before_values and (name not in after_values or not _values_equal(after_values[name], before_values[name]))]
        if changed:
            self.failures.append("CLASS_REFS 改了无关字段: %s" % " ".join(changed))
            return
        self.compile_bp(CFG_BP)
        got_classes = self.get_values(CFG_CDO, [spec["name"] for spec in specs])
        bad_after = [spec["name"] for spec in specs if spec["target"]["keyword"] not in dump(_prop(got_classes, spec["name"]))]
        if bad_after:
            self.failures.append("CLASS_REFS compile 后默认对象读回不符: %s" % " ".join(bad_after))
            return
        if not self.save_only([CFG_ASSET], "CLASS_REFS"):
            return
        if not self.ensure_clean(CFG_ASSET, "CLASS_REFS"):
            return
        print("CLASS_REFS OK fields=3 unrelated_unchanged=%d saved=%s" % (len(unrelated), CFG_ASSET), flush=True)

    def stage_verify(self) -> None:
        names = self.list_variables(CFG_BP)
        wanted_numeric = [spec["name"] for spec in numeric_specs()]
        wanted_class = [spec["name"] for spec in class_specs()]
        missing_numeric = [name for name in wanted_numeric if name not in names]
        missing_class = [name for name in wanted_class if name not in names]
        print("VERIFY vars total=%d missing_numeric=%s missing_class=%s" % (len(names), missing_numeric, missing_class), flush=True)
        if missing_numeric:
            self.failures.append("verify: 缺数值字段 %s" % " ".join(missing_numeric))
        if missing_class:
            self.failures.append("verify: 缺对象引用字段 %s" % " ".join(missing_class))
        if not missing_numeric:
            got = self.get_values(CFG_CDO, wanted_numeric)
            bad = [spec["name"] for spec in numeric_specs() if not _num_eq(_prop(got, spec["name"]), spec["value"])]
            print("VERIFY numeric readback bad=%s" % bad, flush=True)
            if bad:
                self.failures.append("verify: 数值与初值不一致 %s" % " ".join(bad))
        if not missing_class:
            got = self.get_values(CFG_CDO, wanted_class)
            bad = [spec["name"] for spec in class_specs() if spec["target"]["keyword"] not in dump(_prop(got, spec["name"]))]
            print("VERIFY class readback bad=%s" % bad, flush=True)
            if bad:
                self.failures.append("verify: 对象引用默认对象不一致 %s" % " ".join(bad))
        for asset_path, bp_ref, parent_keyword, label in (
            (PROJECTILE_ASSET, PROJECTILE_BP, "BigFishEnemyProjectile", "projectile"),
            (WARNING_ASSET, WARNING_BP, "BigFishGptSkillWarning", "warning"),
            (SUMMON_ASSET, SUMMON_BP, "BP_EnemyBase", "summon"),
        ):
            exists = self.asset_exists(asset_path)
            parent = self.safe_parent(bp_ref) if exists else "ERR"
            print("VERIFY asset", label, "exists", exists, "parent", parent[:200], flush=True)
            if not exists:
                self.failures.append("verify: 资产不存在 %s" % asset_path)
            elif parent_keyword not in parent:
                self.failures.append("verify: %s 父类不含 %s" % (bp_ref, parent_keyword))
        for name in GM.MESH_NAMES:
            asset = MESH_FOLDER + "/" + name
            if not self.asset_exists(asset):
                self.failures.append("verify: 预警网格资产不存在 %s" % asset)
        for asset_path in (CFG_ASSET, PROJECTILE_ASSET, WARNING_ASSET, FAN_MESH_ASSET, LANE_MESH_ASSET):
            if self.M.is_dirty(self.m, asset_path):
                self.failures.append("verify: %s 仍 dirty" % asset_path)
        print("VERIFY dirty CFG=%s PROJECTILE=%s WARNING=%s FAN=%s LANE=%s" % (
            self.M.is_dirty(self.m, CFG_ASSET), self.M.is_dirty(self.m, PROJECTILE_ASSET), self.M.is_dirty(self.m, WARNING_ASSET),
            self.M.is_dirty(self.m, FAN_MESH_ASSET), self.M.is_dirty(self.m, LANE_MESH_ASSET)), flush=True)
        self.pending.append(WARNING_EVENT_GRAPH_PENDING)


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
        elif stage == "meshes":
            live.stage_meshes()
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
    for item in dict.fromkeys(live.pending):
        print("PENDING", item)
    for item in live.failures:
        print("FAIL", item)
    if live.failures:
        print("SETUP_123 RESULT FAIL failures=%d pending=%d" % (len(live.failures), len(set(live.pending))))
        return 1
    print_host_steps()
    if live.pending:
        print("SETUP_123 RESULT PENDING failures=0 pending=%d" % len(set(live.pending)))
        return 4
    print("SETUP_123 RESULT OK")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="#123 GPT 技能编辑器接线脚本（默认 dry-run）")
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
