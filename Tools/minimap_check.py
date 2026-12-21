# -*- coding: utf-8 -*-
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

MCP_URL = "http://127.0.0.1:8001/mcp"
GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
UIFLOW_BP = "/Game/Game/UI/AC_UIFlow.AC_UIFlow"
HUD_WIDGET = "/Game/Game/UI/WBP_HUD.WBP_HUD"
MINIMAP_CLASS_HINT = "MinimapWidget"
MAP_SIZE = 240.0
MAP_MARGIN = 24.0


def norm_key(props, name):
    for key, value in (props or {}).items():
        if str(key).lower() == name.lower():
            return value
    return None


def source_problems(header, cpp, header_exists=True, cpp_exists=True):
    problems = []
    if not header_exists:
        problems.append("缺 BigFishMinimap.h")
    if not cpp_exists:
        problems.append("缺 BigFishMinimap.cpp")
    for token in ("FMinimapView", "FMinimapMarker", "EMinimapMarkerKind", "ApplyMinimapView", "NativePaint", "LastView", "BlueprintReadOnly", "MapPosition", "CameraYaw"):
        if token not in header:
            problems.append("BigFishMinimap.h 缺 %s" % token)
    enum_match = re.search(r"enum class EMinimapMarkerKind\s*:\s*uint8\s*\{(.*?)\};", header, re.S)
    if not enum_match:
        problems.append("BigFishMinimap.h 缺 EMinimapMarkerKind 枚举")
    else:
        for kind in ("Player", "Normal", "Boss", "Tower"):
            if not re.search(r"\b%s\b" % kind, enum_match.group(1)):
                problems.append("EMinimapMarkerKind 缺 %s" % kind)
        if re.search(r"\bElite\b", enum_match.group(1)):
            problems.append("EMinimapMarkerKind 还留着退役的 Elite 分类")
    if not re.search(r"UPROPERTY\s*\([^)]*BlueprintReadOnly[^)]*\)\s*FMinimapView\s+LastView", header):
        problems.append("LastView 不是可只读抽样的 BlueprintReadOnly UPROPERTY")
    if "ApplyMinimapView" not in cpp:
        problems.append("BigFishMinimap.cpp 缺 ApplyMinimapView 实现")
    if "NativePaint" not in cpp:
        problems.append("BigFishMinimap.cpp 缺 NativePaint 自绘")
    if not re.search(r"MinimapHalfExtent\s*=\s*4000(?:\.0)?\s*;", cpp):
        problems.append("小地图范围常量不是 4000")
    if "BigFishMinimapProjection::ProjectWorldToMap" not in cpp or "ProjectWorldToMap" not in header:
        problems.append("快照没有复用 BigFishMinimapProjection 纯投影")
    if "GetComponentRotation().Yaw" not in cpp or "CameraYaw" not in cpp:
        problems.append("快照没有从相机组件读取世界 yaw")
    paint_start = cpp.find("int32 UMinimapWidget::NativePaint")
    snapshot_start = cpp.find("FMinimapView UBigFishMinimapLibrary::BuildMinimapSnapshot")
    paint = cpp[paint_start:snapshot_start] if paint_start >= 0 and snapshot_start > paint_start else ""
    if not paint:
        problems.append("NativePaint 与 BuildMinimapSnapshot 边界读不到")
    else:
        if "Marker.MapPosition" not in paint:
            problems.append("NativePaint 没有使用快照归一化 MapPosition")
        if "WorldPosition" in paint:
            problems.append("NativePaint 仍读 WorldPosition 自己投影")
        if re.search(r'TEXT\s*\(\s*"N"\s*\)', paint):
            problems.append("小地图仍画固定 N 标签")
        if "EMinimapMarkerKind::Tower" not in paint:
            problems.append("NativePaint 没有画独立 Tower 标记")
    if re.search(r"WorldPosition\.X\s*\+\s*MinimapHalfExtent", cpp) or re.search(r"MinimapHalfExtent\s*-\s*WorldPosition\.Y", cpp):
        problems.append("小地图仍是 World.X 当屏幕右、World.Y 当屏幕上的旧公式")
    if "HitTestInvisible" not in cpp:
        problems.append("控件未使用 HitTestInvisible，可能拦截点击")
    if not re.search(r"ESlateVisibility::Collapsed", cpp):
        problems.append("控件隐藏状态未使用 Collapsed")
    if re.search(r"ESlateVisibility::Visible(?:\b|_)", cpp):
        problems.append("控件出现可命中/可点击的 Visible 可见性")
    for kind in ("Player", "Normal", "Boss", "Tower"):
        if "EMinimapMarkerKind::%s" % kind not in cpp:
            problems.append("绘制/分类缺 %s 标记" % kind)
    if "EMinimapMarkerKind::Elite" in cpp or "EliteColor" in cpp:
        problems.append("小地图还留着退役的精英标记绘制")
    if "ActorHasTag(TowerTag)" not in cpp or "EMinimapMarkerKind::Tower" not in cpp:
        problems.append("快照没有把 Tower 标签作为独立标记采集")
    for token in ("TEXT(\"Enemy\")", "ActorHasTag", "bFinalBoss"):
        if token not in cpp:
            problems.append("快照没有从权威敌人状态读取 %s" % token)
    for bad in ("bMidBoss", "EnemyKind == 4", "EnemyKind >= 5"):
        if bad in cpp:
            problems.append("小地图还留着退役的精英/中途头目分类：%s" % bad)
    if "bFinalBoss" not in cpp or "EMinimapMarkerKind::Boss" not in cpp or "EMinimapMarkerKind::Normal" not in cpp:
        problems.append("小地图没有按 bFinalBoss 区分普通怪与 GPT")
    if "BuildMinimapSnapshot" not in cpp or "View.bVisible = bVisible" not in cpp:
        problems.append("BuildMinimapSnapshot 不存在或没有携带可见性")
    if "if (!bVisible)" not in cpp:
        problems.append("隐藏时不生成/不清空快照（缺 if (!bVisible)）")
    for bad in ("GetGameMode", "GetGameInstance", "UIFlow", "PlayerController"):
        if re.search(r"\b%s\b" % bad, cpp):
            problems.append("控件/快照代码疑似直读 GI/GameMode 或 UI 流程：出现 %s" % bad)
    if "LastView.Markers" not in cpp or "ToMap" not in cpp:
        problems.append("Apply 数据没有真正进入绘制（缺 LastView.Markers/ToMap）")
    return problems


def gate_dsl_problems(dsl):
    problems = []
    if "IsCombatBlocked" in dsl:
        if "BigFish|Run|IsCombatBlocked" not in dsl:
            problems.append("BP_GameMode.BuildMinimapView 没调用公共 IsCombatBlocked")
        if not re.search(r"\(\s*not\s+", dsl):
            problems.append("BP_GameMode.BuildMinimapView 未对 IsCombatBlocked 取反（门控方向反了）")
    else:
        for token, label in (
            ("GetbRunActive", "bRunActive"),
            ("GetbManualPaused", "bManualPaused"),
            ("GetbLevelUpOpen", "bLevelUpOpen"),
            ("GetbRunEnded", "bRunEnded"),
            ("GetGateMode", "GateMode"),
        ):
            if token not in dsl:
                problems.append("BP_GameMode.BuildMinimapView 没读 %s" % label)
        for token, label in (
            ("GetbManualPaused", "bManualPaused"),
            ("GetbLevelUpOpen", "bLevelUpOpen"),
            ("GetbRunEnded", "bRunEnded"),
        ):
            if not re.search(r"\(\s*not\s*\(\s*\|%s\s*\)\s*\)" % token, dsl):
                problems.append("BP_GameMode.BuildMinimapView 未对 %s 取反" % label)
        if not re.search(r"\(\s*and\s+\(\s*\|GetbRunActive\s*\)", dsl):
            problems.append("BP_GameMode.BuildMinimapView 没有把 bRunActive 作为必要条件")
        if not re.search(r"\(\s*==\s+\(\s*\|GetGateMode\s*\)\s+0\s*\)", dsl):
            problems.append("BP_GameMode.BuildMinimapView 没有把 GateMode==0 作为必要条件")
    if "BuildMinimapSnapshot" not in dsl:
        problems.append("BP_GameMode.BuildMinimapView 没调用 BuildMinimapSnapshot")
    if "(return" not in dsl:
        problems.append("BP_GameMode.BuildMinimapView 没返回视图")
    return problems


def flow_dsl_problems(dsl):
    problems = []
    if "BuildMinimapView" not in dsl:
        problems.append("AC_UIFlow.PullHUD 没调用 BuildMinimapView")
    if "ApplyMinimapView" not in dsl:
        problems.append("AC_UIFlow.PullHUD 没调用 ApplyMinimapView")
    if "GetMinimap" not in dsl:
        problems.append("AC_UIFlow.PullHUD 没从 HUDWidget 取 Minimap 子控件")
    if "BuildHUDView" not in dsl or "ApplyHUDView" not in dsl:
        problems.append("AC_UIFlow.PullHUD 原有 HUD 拉取链被破坏")
    if "BuildMinimapSnapshot" in dsl:
        problems.append("AC_UIFlow 直接调用快照助手，绕过 BP_GameMode 快照")
    if "GetGameInstance" in dsl:
        problems.append("AC_UIFlow 小地图流程直读 GI")
    if "(not (|GetbSetupRunDone))" in dsl or "SetupRunDone" not in dsl:
        problems.append("AC_UIFlow.PullHUD 丢失 SetupRun 就绪门")
    return problems


def slot_problems(layout):
    problems = []
    anchors = (layout or {}).get("anchors") or {}
    mn = anchors.get("minimum") or {}
    mx = anchors.get("maximum") or {}
    alignment = (layout or {}).get("alignment") or {}
    offsets = (layout or {}).get("offsets") or {}

    def num(obj, key):
        try:
            return float(obj.get(key))
        except (TypeError, ValueError):
            return None

    for label, point, want_x, want_y in (
        ("anchors.minimum", mn, 1.0, 0.0),
        ("anchors.maximum", mx, 1.0, 0.0),
        ("alignment", alignment, 1.0, 0.0),
    ):
        x, y = num(point, "x"), num(point, "y")
        if x is None or y is None or abs(x - want_x) > 0.001 or abs(y - want_y) > 0.001:
            problems.append("Minimap 的 %s 不是右上角 %s：%s" % (label, (want_x, want_y), point))
    left, top = num(offsets, "left"), num(offsets, "top")
    width, height = num(offsets, "right"), num(offsets, "bottom")
    if width is None or height is None or width < 180.0 or width > 320.0 or height < 180.0 or height > 320.0 or abs(width - height) > 1.0:
        problems.append("Minimap 尺寸应在 180-320 且为正方形：w=%s h=%s" % (width, height))
    if left is None or left >= -8.0 or left < -96.0:
        problems.append("Minimap 左边偏移不在右上负边距范围：left=%s" % left)
    if top is None or top < 8.0 or top > 64.0:
        problems.append("Minimap 顶部偏移不在 8-64：top=%s" % top)
    if left is not None and abs(-left - MAP_MARGIN) > 2.0:
        problems.append("Minimap 右边距 %.1f 不是约定 %.0f" % (-left, MAP_MARGIN))
    if top is not None and abs(top - MAP_MARGIN) > 2.0:
        problems.append("Minimap 顶边距 %.1f 不是约定 %.0f" % (top, MAP_MARGIN))
    return problems


def widget_problems(widgets, visibility):
    problems = []
    entries = (widgets or {}).get("widgets") or []
    minimap = next((w for w in entries if str(w.get("widgetName") or "") == "Minimap"), None)
    if minimap is None:
        return ["WBP_HUD 没有 Minimap 子控件"]
    cls = str((minimap.get("widgetClassPath") or {}).get("refPath") or "")
    if MINIMAP_CLASS_HINT not in cls:
        problems.append("Minimap 控件类不是 C++ UMinimapWidget：%s" % cls)
    if not minimap.get("bIsVariable"):
        problems.append("Minimap 未暴露为 WBP_HUD 变量，UIFlow 取不到")
    parent = str((minimap.get("parent") or {}).get("refPath") or "")
    if not parent.endswith(":WidgetTree.RootCanvas"):
        problems.append("Minimap 不是 RootCanvas 的直接子控件：%s" % parent)
    if not minimap.get("slot"):
        problems.append("Minimap 没有 CanvasPanelSlot")
    vis = str(visibility or "")
    if vis not in ("HitTestInvisible", "SelfHitTestInvisible"):
        problems.append("Minimap 设计期可见性不是 HitTestInvisible/SelfHitTestInvisible：%r" % vis)
    return problems


def red_cases():
    cases = []

    def record(name, problems):
        cases.append({"name": name, "red": bool(problems), "problems": problems[:4]})

    def record_green(name, problems):
        cases.append({"name": name, "red": not problems, "expected_red": False, "problems": problems[:4]})

    record("missing_new_files", source_problems("", "", False, False))
    base_header_path = ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishMinimap.h"
    base_cpp_path = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishMinimap.cpp"
    header = base_header_path.read_text(encoding="utf-8-sig") if base_header_path.exists() else ""
    cpp = base_cpp_path.read_text(encoding="utf-8-sig") if base_cpp_path.exists() else ""
    record("missing_apply", source_problems(header.replace("ApplyMinimapView", "ApplySomething"), cpp))
    record("hittest_visible", source_problems(header, cpp.replace("ESlateVisibility::HitTestInvisible", "ESlateVisibility::Visible")))
    record("wrong_extent", source_problems(header, cpp.replace("MinimapHalfExtent = 4000.0", "MinimapHalfExtent = 2000.0")))
    record("missing_boss_rule", source_problems(header, cpp.replace("bFinalBoss", "bNotBoss")))
    record("retired_elite_kind", source_problems(header.replace("\tNormal,\n\tBoss,", "\tNormal,\n\tElite,\n\tBoss,"), cpp))
    record("missing_player_kind", source_problems(header, cpp.replace("EMinimapMarkerKind::Player", "EMinimapMarkerKind::Normal")))
    record("missing_tower_kind", source_problems(header.replace("Tower", "Normal"), cpp))
    record("paint_reads_world_position", source_problems(header, cpp.replace("Marker.MapPosition", "Marker.WorldPosition")))
    record("fixed_north_label", source_problems(header, cpp.replace("const FLinearColor NormalColor", 'const FString NorthLabel = FString(TEXT("N")); const FLinearColor NormalColor')))
    legacy_call = "const BigFishMinimapProjection::FPoint MapPosition = BigFishMinimapProjection::ProjectWorldToMap(Location.X, Location.Y, View.CameraYaw, MinimapHalfExtent);"
    legacy_formula = "const BigFishMinimapProjection::FPoint MapPosition = { (WorldPosition.X + MinimapHalfExtent) / (MinimapHalfExtent * 2.0), (MinimapHalfExtent - WorldPosition.Y) / (MinimapHalfExtent * 2.0) };"
    record("old_world_axis_map", source_problems(header, cpp.replace(legacy_call, legacy_formula)))
    record("read_gamemode_in_widget", source_problems(header, cpp + "\nvoid Bad() { UGameplayStatics::GetGameMode(nullptr); }\n"))
    gate_dsl = """(fn BuildMinimapView ()
  (bind _blocked (BigFish|Run|IsCombatBlocked))
  (bind _visible (not _blocked))
  (bind _view (BigFish|Minimap|BuildMinimapSnapshot _visible (Variables|Default|GetPlayerCharacterRef)))
  (return _view))"""
    record_green("gate_baseline", gate_dsl_problems(gate_dsl))
    record("gate_missing_blocked", gate_dsl_problems(gate_dsl.replace("BigFish|Run|IsCombatBlocked", "BigFish|Run|PercentOf")))
    record("gate_missing_negation", gate_dsl_problems(gate_dsl.replace("(not _blocked)", "_blocked")))
    record("gate_missing_snapshot", gate_dsl_problems(gate_dsl.replace("BuildMinimapSnapshot", "BuildHUDView")))
    explicit_gate = """(fn BuildMinimapView ()
  (bind _visible (and (|GetbRunActive) (and (not (|GetbManualPaused)) (and (not (|GetbLevelUpOpen)) (and (not (|GetbRunEnded)) (== (|GetGateMode) 0))))))
  (bind _view (BigFish|Minimap|BuildMinimapSnapshot _visible (Variables|Default|GetPlayerCharacterRef)))
  (return _view))"""
    record_green("gate_explicit_baseline", gate_dsl_problems(explicit_gate))
    record("gate_explicit_missing_pause", gate_dsl_problems(explicit_gate.replace("(not (|GetbManualPaused))", "true")))
    record("gate_explicit_missing_gatemode", gate_dsl_problems(explicit_gate.replace("(== (|GetGateMode) 0)", "true")))
    flow_dsl = """(fn PullHUD ()
  (bind _hudwidget (Variables|Default|GetHUDWidget))
  (if (|GetbSetupRunDone)
    (Utilities|IsValid _hudwidget
      (:"Is Valid"
        (bind _asbp_game_mode (Utilities|Casting|CastToBP_GameMode (Game|GetGameMode)))
        (bind _view (Class|BPGameMode|BuildHUDView _asbp_game_mode))
        (Class|WBPHUD|ApplyHUDView _hudwidget _view)
        (bind _minimapview (Class|BPGameMode|BuildMinimapView _asbp_game_mode))
        (bind _minimap (Class|WBPHUD|GetMinimap _hudwidget))
        (Utilities|IsValid _minimap
          (:"Is Valid"
            (BigFish|Minimap|ApplyMinimapView _minimap _minimapview)))))))"""
    record_green("flow_baseline", flow_dsl_problems(flow_dsl))
    record("flow_missing_build", flow_dsl_problems(flow_dsl.replace("BuildMinimapView", "BuildHUDView")))
    record("flow_missing_apply", flow_dsl_problems(flow_dsl.replace("ApplyMinimapView", "ApplyHUDView")))
    record("flow_bypass_snapshot", flow_dsl_problems(flow_dsl.replace("Class|BPGameMode|BuildMinimapView _asbp_game_mode", "BigFish|Minimap|BuildMinimapSnapshot true")))
    old_pull = """(fn PullHUD ()
  (bind _hudwidget (Variables|Default|GetHUDWidget))
  (if (|GetbSetupRunDone)
    (Utilities|IsValid _hudwidget
      (:"Is Valid"
        (bind _asbp_game_mode (Utilities|Casting|CastToBP_GameMode (Game|GetGameMode)))
        (bind _view (Class|BPGameMode|BuildHUDView _asbp_game_mode))
        (Class|WBPHUD|ApplyHUDView _hudwidget _view)))))"""
    record("old_hud_flow_without_minimap", flow_dsl_problems(old_pull))
    good_slot = {"anchors": {"minimum": {"x": 1, "y": 0}, "maximum": {"x": 1, "y": 0}}, "alignment": {"x": 1, "y": 0}, "offsets": {"left": -24, "top": 24, "right": 240, "bottom": 240}}
    record_green("slot_baseline", slot_problems(good_slot))
    bad_slot = json.loads(json.dumps(good_slot))
    bad_slot["anchors"]["minimum"] = {"x": 0, "y": 0}
    bad_slot["anchors"]["maximum"] = {"x": 0, "y": 0}
    bad_slot["alignment"] = {"x": 0, "y": 0}
    bad_slot["offsets"] = {"left": 24, "top": 24, "right": 240, "bottom": 240}
    record("slot_left_anchored", slot_problems(bad_slot))
    good_widgets = {"widgets": [{"widgetName": "Minimap", "widgetClassPath": {"refPath": "/Script/BigFishRoguelike.MinimapWidget"}, "bIsVariable": True, "parent": {"refPath": HUD_WIDGET + ":WidgetTree.RootCanvas"}, "slot": {"refPath": "slot"}}]}
    record_green("widget_baseline", widget_problems(good_widgets, "HitTestInvisible"))
    record("widget_visible", widget_problems(good_widgets, "Visible"))
    record("widget_not_variable", widget_problems({"widgets": [dict(good_widgets["widgets"][0], bIsVariable=False)]}, "HitTestInvisible"))
    record("widget_missing", widget_problems({"widgets": []}, "HitTestInvisible"))
    return cases


def live_problems(m):
    from mcp_ue import TS_BP, TS_UMG, TS_OBJECT, unwrap

    problems = []
    gm_dsl = unwrap(m.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": GM_BP + ":BuildMinimapView"}}, 300))
    if not isinstance(gm_dsl, str) or not gm_dsl.strip():
        problems.append("读不到 BP_GameMode:BuildMinimapView")
    else:
        print("GM_DSL " + " ".join(gm_dsl.split())[:500])
        problems.extend(gate_dsl_problems(gm_dsl))
    pull_dsl = unwrap(m.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": UIFLOW_BP + ":PullHUD"}}, 300))
    if not isinstance(pull_dsl, str) or not pull_dsl.strip():
        problems.append("读不到 AC_UIFlow:PullHUD")
    else:
        print("PULL_DSL " + " ".join(pull_dsl.split())[:500])
        problems.extend(flow_dsl_problems(pull_dsl))
    setup_menu = unwrap(m.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": UIFLOW_BP + ":SetupMenu"}}, 300))
    if not isinstance(setup_menu, str) or not setup_menu.strip():
        problems.append("读不到 AC_UIFlow:SetupMenu")
    elif "WBP_HUD" in setup_menu or "Minimap" in setup_menu:
        problems.append("主菜单 SetupMenu 流程出现 WBP_HUD/Minimap")
    widgets = unwrap(m.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD_WIDGET}}, 120)) or {}
    entries = widgets.get("widgets") or []
    minimap = next((w for w in entries if str(w.get("widgetName") or "") == "Minimap"), None)
    visibility = None
    if minimap:
        wref = minimap.get("widget")
        got = unwrap(m.call(TS_OBJECT, "get_properties", {"instance": wref, "properties": ["visibility"]}, 60)) or {}
        visibility = norm_key(got, "visibility")
        slot_ref = minimap.get("slot")
        if slot_ref:
            slot = unwrap(m.call(TS_OBJECT, "get_properties", {"instance": slot_ref, "properties": ["layoutData"]}, 60)) or {}
            layout = norm_key(slot, "layoutData")
            print("MINIMAP_SLOT " + json.dumps(layout, ensure_ascii=False))
            if isinstance(layout, dict):
                problems.extend(slot_problems(layout))
            else:
                problems.append("读不到 Minimap 的 CanvasPanelSlot.layoutData")
        else:
            problems.append("Minimap 没有 slot")
    problems.extend(widget_problems(widgets, visibility))
    print("MINIMAP_WIDGET " + json.dumps({"visibility": visibility, "info": minimap}, ensure_ascii=False)[:700])
    return problems


def main():
    parser = argparse.ArgumentParser(description="104 minimap static/live checks")
    parser.add_argument("--static-only", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--red-cases", action="store_true")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--evidence-dir", default="")
    parser.add_argument("--tag", default="check")
    args = parser.parse_args()

    root = Path(args.root)
    header_path = root / "Source" / "BigFishRoguelike" / "Public" / "BigFishMinimap.h"
    cpp_path = root / "Source" / "BigFishRoguelike" / "Private" / "BigFishMinimap.cpp"
    header = header_path.read_text(encoding="utf-8-sig") if header_path.exists() else ""
    cpp = cpp_path.read_text(encoding="utf-8-sig") if cpp_path.exists() else ""
    result = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai", "root": str(root)}
    problems = []
    if args.red_cases:
        cases = red_cases()
        failed = [c for c in cases if not c["red"] or (c.get("expected_red", True) is False and c["problems"])]
        result["red_cases"] = cases
        result["red_failed"] = failed
        for case in cases:
            label = "RED_OK" if case["red"] and case.get("expected_red", True) else ("GREEN_OK" if case["red"] and not case.get("expected_red", True) and not case["problems"] else "RED_MISS")
            print("%s %s problems=%d" % (label, case["name"], len(case["problems"])))
        if failed:
            problems.append("造红失败：%s" % ",".join(c["name"] for c in failed))
    else:
        static = source_problems(header, cpp, header_path.exists(), cpp_path.exists())
        problems.extend(static)
        print("STATIC_SOURCE problems=%d" % len(static))
        for item in static:
            print("  STATIC " + item)
        if args.live and not args.static_only:
            from mcp_ue import Mcp, probe_mcp, is_pie_running
            ok, message = probe_mcp(MCP_URL)
            print("MCP_PROBE " + message)
            if not ok:
                problems.append("live 检查连不上 8001 MCP")
            else:
                m = Mcp(url=MCP_URL, client_name="minimap-check")
                m.initialize()
                print("PIE_RUNNING %s" % is_pie_running(m))
                try:
                    live = live_problems(m)
                except Exception as exc:
                    live = ["live 检查异常：%s" % str(exc)[:240]]
                problems.extend(live)
                print("LIVE_BLUEPRINT problems=%d" % len(live))
                for item in live:
                    print("  LIVE " + item)
    result["problems"] = problems
    result["pass"] = not problems
    if args.evidence_dir:
        out = Path(args.evidence_dir)
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = out / ("104_%s_%s.json" % (args.tag, stamp))
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("EVIDENCE " + str(path))
    print("RESULT %s problems=%d" % ("PASS" if not problems else "FAIL", len(problems)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
