# -*- coding: utf-8 -*-
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_ue import TS_ACTOR, TS_ASSET, TS_BP, TS_OBJECT, TS_STATICMESH, TS_UMG, McpError, current_level, find_actors, get_props, load_level, ref_path, set_props, unwrap

import gpt_skill_gate
import xp_orb_check

LEVELUP_WIDGET = "/Game/Game/UI/WBP_LevelUp.WBP_LevelUp"
HUD_WIDGET = "/Game/Game/UI/WBP_HUD.WBP_HUD"
ENEMY_BP = "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase"


def _infos(mcp, bp, graph):
    nodes = unwrap(mcp.call(TS_BP, "find_nodes", {"graph": {"refPath": bp + ":" + graph}, "title": "", "entry_points_only": False}, 300)) or []
    refs = [n.get("refPath") for n in nodes if isinstance(n, dict)]
    if not refs:
        return []
    infos = unwrap(mcp.call(TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900)) or []
    return [i for i in infos if isinstance(i, dict)]


def _by(infos):
    return {str(i.get("node", {}).get("refPath", "")): i for i in infos}


def _tail(tid):
    return str(tid or "").split("|")[-1]


def _vname(tid):
    tail = _tail(tid)
    for prefix in ("Get", "获取", "Set", "设置"):
        if tail.startswith(prefix):
            return tail[len(prefix):]
    return tail


def _pin_src(by, ref, pin_name):
    for p in (by.get(ref) or {}).get("input_pins") or []:
        if p.get("name") != pin_name:
            continue
        for c in p.get("connected_pins") or []:
            src = str((c.get("node") or {}).get("refPath", ""))
            if src:
                return src, str(c.get("index_id"))
    return "", ""


def _source_chain(by, ref, depth=0, seen=None):
    seen = seen if seen is not None else set()
    out = []
    if not ref or ref in seen or depth > 5:
        return out
    seen.add(ref)
    out.append(ref)
    for p in (by.get(ref) or {}).get("input_pins") or []:
        for c in p.get("connected_pins") or []:
            src = str((c.get("node") or {}).get("refPath", ""))
            if src:
                out.extend(_source_chain(by, src, depth + 1, seen))
    return out


def _input_value(info, pin_name):
    for p in (info or {}).get("input_pins") or []:
        if p.get("name") == pin_name:
            return str(p.get("value") or "")
    return ""


def levelup_text_check(mcp):
    problems = []
    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": LEVELUP_WIDGET}}, 120)) or {}
    names = {str(w.get("widgetName") or "") for w in widgets.get("widgets") or []}
    for i in range(3):
        for need in ("TxtOpt%dTitle" % i, "TxtOpt%dDesc" % i, "TxtOpt%dLv" % i, "TxtPick%d" % i):
            if need not in names:
                problems.append("WBP_LevelUp 缺控件 " + need)
        got = get_props(mcp, {"refPath": LEVELUP_WIDGET + ":WidgetTree.TxtPick%d" % i}, ["text"])
        if str(got.get("text") or "") != "按 %d 选择" % (i + 1):
            problems.append("WBP_LevelUp 按钮 TxtPick%d 文本=%r，应为「按 %d 选择」" % (i, got.get("text"), i + 1))

    by = _by(_infos(mcp, LEVELUP_WIDGET, "ApplyLevelUpView"))
    if not by:
        return problems + ["WBP_LevelUp:ApplyLevelUpView 读不到节点"]
    settext = {}
    for ref, info in by.items():
        if _tail(info.get("type_id")) != "SetText(Text)":
            continue
        self_src, _ = _pin_src(by, ref, "self")
        settext.setdefault(_vname((by.get(self_src) or {}).get("type_id")), []).append(ref)

    def option_chain_ok(getter_ref):
        chain = _source_chain(by, getter_ref)
        options_get = any(_vname((by.get(r) or {}).get("type_id")) == "Options" for r in chain)
        array_item = any(("复制" in _tail((by.get(r) or {}).get("type_id")) or "copy" in _tail((by.get(r) or {}).get("type_id")).lower()) for r in chain)
        return options_get and array_item

    counts = {"title": 0, "desc": 0, "lv": 0, "btn": 0}
    for i in range(3):
        for kind, widget, want_src in (("title", "TxtOpt%dTitle" % i, "GetTitle"), ("desc", "TxtOpt%dDesc" % i, "GetDescription")):
            refs = settext.get(widget) or []
            if not refs:
                problems.append("ApplyLevelUpView 第 %d 张卡 %s 没有 SetText" % (i + 1, widget))
                continue
            text_src, _ = _pin_src(by, refs[0], "InText")
            chain = _source_chain(by, text_src)
            tails = [_tail((by.get(r) or {}).get("type_id")) for r in chain]
            getter = next((r for r in chain if _tail((by.get(r) or {}).get("type_id")) in (want_src, "获取" + want_src[3:])), "")
            if not getter:
                problems.append("ApplyLevelUpView 第 %d 张卡 %s 不是从选项 %s 取值（链=%s）" % (i + 1, widget, want_src, ",".join(tails[:7])))
            elif not option_chain_ok(getter):
                problems.append("ApplyLevelUpView 第 %d 张卡 %s 的 %s 不是从 View.Options 数组项读的" % (i + 1, widget, want_src))
            else:
                counts[kind] += 1
        refs = settext.get("TxtOpt%dLv" % i) or []
        if not refs:
            problems.append("ApplyLevelUpView 第 %d 张卡等级没有 SetText" % (i + 1))
            continue
        fmt_src, _ = _pin_src(by, refs[0], "InText")
        fmt = by.get(fmt_src) or {}
        fmt_chain = _source_chain(by, fmt_src)
        fmt_tails = [_tail((by.get(r) or {}).get("type_id")) for r in fmt_chain]
        lv_param_ok = False
        for p in fmt.get("input_pins") or []:
            if p.get("name") == "Lv":
                src = ""
                for c in p.get("connected_pins") or []:
                    src = str((c.get("node") or {}).get("refPath", ""))
                if src and any(_tail((by.get(r) or {}).get("type_id")) in ("GetCurrentLv", "获取CurrentLv") for r in _source_chain(by, src)):
                    lv_param_ok = True
        if "已强化" not in _input_value(fmt, "Format") or not lv_param_ok:
            problems.append("ApplyLevelUpView 第 %d 张卡等级不是「已强化 {Lv} 次」或 Lv 未取 CurrentLv（链=%s）" % (i + 1, ",".join(fmt_tails[:5])))
        else:
            counts["lv"] += 1
        btn_refs = settext.get("TxtPick%d" % i) or []
        if not btn_refs:
            problems.append("ApplyLevelUpView 第 %d 张卡按钮 TxtPick%d 没有文本写入" % (i + 1, i))
            continue
        b_src, _ = _pin_src(by, btn_refs[0], "InText")
        b_chain = _source_chain(by, b_src)
        literal = ""
        for r in b_chain:
            info = by.get(r) or {}
            if _tail(info.get("type_id")) == "ToText(String)":
                literal = _input_value(info, "InString")
        if literal != "按 %d 选择" % (i + 1):
            problems.append("ApplyLevelUpView 第 %d 张卡按钮文本不是「按 %d 选择」（读到 %r）" % (i + 1, i + 1, literal))
        else:
            counts["btn"] += 1

    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    for tok in ("WriteOptionComponent", 'TEXT("optionId")', 'TEXT("currentLv")', 'TEXT("maxLv")', 'TEXT("title")', 'TEXT("description")', "WriteStringField"):
        if tok not in cpp:
            problems.append("BigFishWeaponLibrary.cpp 缺 %s（FillUpgradeOptions 没把卡面写入选项组件）" % tok)
    if "WriteOptionStruct" in cpp or 'FindFProperty<FStructProperty>(GameMode->GetClass(), Field)' in cpp:
        problems.append("FillUpgradeOptions 仍按结构体属性写卡面（选项是组件对象，写不进去）")
    print("LEVELUP_TEXT title=%d desc=%d lv=%d btn=%d 问题=%d" % (counts["title"], counts["desc"], counts["lv"], counts["btn"], len(problems)), flush=True)
    return problems


def hud_layout_check(mcp):
    problems = []
    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD_WIDGET}}, 120)) or {}
    names = {str(w.get("widgetName") or "") for w in widgets.get("widgets") or []}
    for need in ("BorderHealth", "BorderInfo", "VBoxHealth", "VBoxInfo"):
        if need not in names:
            problems.append("WBP_HUD 缺控件 " + need)
    base = HUD_WIDGET + ":WidgetTree.RootCanvas."
    slots = []
    for slot in ("CanvasPanelSlot_1", "CanvasPanelSlot_2"):
        got = get_props(mcp, {"refPath": base + slot}, ["layoutData"])
        ld = got.get("layoutData") or {}
        slots.append((ld.get("offsets") or {}, ld.get("anchors") or {}))
    (o1, a1), (o2, a2) = slots
    for idx, (o, a) in enumerate(slots, 1):
        mn = a.get("minimum") or {}
        mx = a.get("maximum") or {}
        if mn.get("x") != 0 or mn.get("y") != 0 or mx.get("x") != 0 or mx.get("y") != 0:
            problems.append("HUD 组%d 锚点不在左上角(0,0)：anchors=%s" % (idx, a))
        if o.get("left", 999) > 64:
            problems.append("HUD 组%d 距左边 %s 超过 64（没放在左上）" % (idx, o.get("left")))
    h1 = o1.get("bottom", 0) - o1.get("top", 0)
    h2 = o2.get("bottom", 0) - o2.get("top", 0)
    gap = o2.get("top", 0) - o1.get("bottom", 0)
    if h1 < 120:
        problems.append("BorderHealth 高 %s < 120（生命/血条/攻击/移速四项会溢出压到下一组）" % h1)
    if gap < 16:
        problems.append("HUD 两组间距 %s < 16px" % gap)
    if h2 < 200:
        problems.append("BorderInfo 高 %s < 200（时间/等级/击杀/金币/经验 装不下）" % h2)
    if o1.get("top", 999) > 64:
        problems.append("HUD 组1 距顶部 %s 超过 64（没放在左上）" % o1.get("top"))
    print("HUD_LAYOUT h1=%s h2=%s gap=%s anchors=%s 问题=%d" % (h1, h2, gap, a1.get("minimum"), len(problems)), flush=True)
    return problems


def levelup_layout_check(mcp):
    problems = []
    base = LEVELUP_WIDGET + ":WidgetTree."
    widths = []
    heights = []
    gaps = []
    pads = []
    for i in range(3):
        size = get_props(mcp, {"refPath": base + "Card%dSize" % i}, ["widthOverride", "heightOverride"])
        w = float(size.get("widthOverride") or 0.0)
        h = float(size.get("heightOverride") or 0.0)
        widths.append(w)
        heights.append(h)
        if abs(w - 380.0) > 2.0:
            problems.append("第 %d 张卡宽 %.0f 应为 380" % (i + 1, w))
        if 0.0 < h < 280.0:
            problems.append("第 %d 张卡高 %.0f 小于 280（装不下标题/描述/等级/按钮）" % (i + 1, h))
        pad = (get_props(mcp, {"refPath": base + "HBoxCards.HorizontalBoxSlot_%d" % i}, ["padding"]).get("padding") or {})
        left = float(pad.get("left") or 0.0)
        right = float(pad.get("right") or 0.0)
        pads.append((left, right))
        box = get_props(mcp, {"refPath": base + "Card%dBox" % i}, ["padding", "brushColor", "background"])
        bpad = box.get("padding") or {}
        pl = float(bpad.get("left") or 0.0)
        pr = float(bpad.get("right") or 0.0)
        if pl < 18.0 or pr < 18.0:
            problems.append("第 %d 张卡内边距左右 %.0f/%.0f 太小（文字会挤出卡外，要求约 20）" % (i + 1, pl, pr))
        bc = box.get("brushColor") or {}
        try:
            rgb = (float(bc.get("r")), float(bc.get("g")), float(bc.get("b")))
            alpha = float(bc.get("a"))
        except Exception:
            rgb, alpha = (0.0, 0.0, 0.0), 0.0
        if any(abs(a - b) > 0.02 for a, b in zip(rgb, (0.0392, 0.0588, 0.0902))) or not (0.80 <= alpha <= 0.90):
            problems.append("第 %d 张卡底色应为 #0A0F17 85%%（读到 %s alpha=%.2f）" % (i + 1, rgb, alpha))
        bg = box.get("background") or {}
        outline = bg.get("outlineSettings") or {}
        if bg.get("drawAs") != "RoundedBox" or float(outline.get("width") or 0.0) < 1.0:
            problems.append("第 %d 张卡缺圆角底板或细描边（drawAs=%s outline=%.1f）" % (i + 1, bg.get("drawAs"), float(outline.get("width") or 0.0)))
    if len(set(widths)) > 1:
        problems.append("三张卡不等宽：%s" % widths)
    if len(set(heights)) > 1:
        problems.append("三张卡不等高：%s" % heights)
    for i in range(3):
        for j in range(i + 1, 3):
            gap = pads[i][1] + pads[j][0]
            gaps.append(gap)
    for gap in gaps:
        if abs(gap - 24.0) > 1.0:
            problems.append("卡片间距 %.0f 应为 24（%s）" % (gap, gaps))
    hbox_slot = get_props(mcp, {"refPath": base + "VBoxRoot.VerticalBoxSlot_1"}, ["padding", "horizontalAlignment"]).get("padding") or {}
    hbox_align = get_props(mcp, {"refPath": base + "VBoxRoot.VerticalBoxSlot_1"}, ["horizontalAlignment"]).get("horizontalAlignment")
    if abs(float(hbox_slot.get("left") or 0.0) - float(hbox_slot.get("right") or 0.0)) > 0.5:
        problems.append("卡片组两侧留白不对称（left=%s right=%s），卡片组没居中" % (hbox_slot.get("left"), hbox_slot.get("right")))
    if hbox_align != "HAlign_Center":
        problems.append("卡片组在根竖排里不是居中（%s）" % hbox_align)
    root_slot = get_props(mcp, {"refPath": base + "RootCanvas.CanvasPanelSlot_2"}, ["layoutData"]).get("layoutData") or {}
    anchors = root_slot.get("anchors") or {}
    alignment = root_slot.get("alignment") or {}
    for name, pt in (("anchors.minimum", anchors.get("minimum") or {}), ("anchors.maximum", anchors.get("maximum") or {}), ("alignment", alignment)):
        if abs(float(pt.get("x", -1.0)) - 0.5) > 0.001 or abs(float(pt.get("y", -1.0)) - 0.5) > 0.001:
            problems.append("卡片根布局锚点/对齐不在视口中心（%s=%s）" % (name, pt))
    text_items = 0
    for i in range(3):
        for kind, widget, want_size, slot_idx in (
            ("Title", "TxtOpt%dTitle" % i, 28.0, 0),
            ("Desc", "TxtOpt%dDesc" % i, 18.0, 1),
            ("Lv", "TxtOpt%dLv" % i, 16.0, 2),
            ("Pick", "TxtPick%d" % i, 20.0, None),
        ):
            wref = base + widget
            got = get_props(mcp, {"refPath": wref}, ["font", "justification", "autoWrapText"])
            font = got.get("font") or {}
            fsize = float(font.get("size") or 0.0)
            if abs(fsize - want_size) > 0.01:
                problems.append("第 %d 张卡 %s 字号 %.0f 应为 %.0f" % (i + 1, kind, fsize, want_size))
            if got.get("justification") != "Center":
                problems.append("第 %d 张卡 %s 不是水平居中（%s）" % (i + 1, kind, got.get("justification")))
            if kind == "Pick":
                if got.get("autoWrapText") is not False:
                    problems.append("第 %d 张卡 %s 自动换行未关闭（%s）" % (i + 1, kind, got.get("autoWrapText")))
            elif got.get("autoWrapText") is not True:
                problems.append("第 %d 张卡 %s 未开启自动换行（%s）" % (i + 1, kind, got.get("autoWrapText")))
            slot_ref = base + ("Card%d.VerticalBoxSlot_%d" % (i, slot_idx) if slot_idx is not None else "BtnPick%d.ButtonSlot_0" % i)
            salign = get_props(mcp, {"refPath": slot_ref}, ["horizontalAlignment"]).get("horizontalAlignment")
            if slot_idx is not None and salign != "HAlign_Fill":
                problems.append("第 %d 张卡 %s 的槽位左对齐/右对齐（%s），文字不居中" % (i + 1, kind, salign))
            if kind == "Pick":
                color = (get_props(mcp, {"refPath": wref}, ["colorAndOpacity"]).get("colorAndOpacity") or {}).get("specifiedColor") or {}
                r, g, b = float(color.get("r", 0.0)), float(color.get("g", 0.0)), float(color.get("b", 0.0))
                if not (r >= 0.9 and 0.7 <= g <= 0.9 and 0.3 <= b <= 0.55 and r > g > b):
                    problems.append("第 %d 张卡按钮文本不是金色强调（%s）" % (i + 1, (r, g, b)))
            text_items += 1
    print("LEVELUP_LAYOUT card=%sx%s gap=%s content=%s items=%d 问题=%d" % (
        widths[0] if widths else 0, heights[0] if heights else 0,
        gaps[0] if gaps else "?", (widths[0] - 40.0) if widths else "?", text_items, len(problems)), flush=True)
    return problems


def xpbar_check(mcp):
    problems = []
    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD_WIDGET}}, 120)) or {}
    bar = next((w for w in widgets.get("widgets") or [] if w.get("widgetName") == "BarXP"), None)
    if not bar:
        problems.append("WBP_HUD 缺经验条控件 BarXP")
    else:
        cls = str((bar.get("widgetClassPath") or {}).get("refPath", ""))
        if "ProgressBar" not in cls:
            problems.append("BarXP 不是 ProgressBar（实际 %s）" % cls)
        if not bar.get("bIsVariable"):
            problems.append("BarXP 没暴露为变量，ApplyHUDView 读不到")
    by = _by(_infos(mcp, HUD_WIDGET, "ApplyHUDView"))
    if not by:
        return problems + ["WBP_HUD:ApplyHUDView 读不到节点"]
    ok = False
    for ref, info in by.items():
        if _tail(info.get("type_id")) != "SetPercent":
            continue
        self_src, _ = _pin_src(by, ref, "self")
        if _vname((by.get(self_src) or {}).get("type_id")) != "BarXP":
            continue
        pct_src, _ = _pin_src(by, ref, "InPercent")
        if _tail((by.get(pct_src) or {}).get("type_id")) != "PercentOf":
            problems.append("BarXP 的 InPercent 不是 PercentOf（公式没放在 C++ 帮助函数，可能进控件了）")
            continue

        def view_name(start):
            cur = start
            for _ in range(5):
                info = by.get(cur) or {}
                tid = str(info.get("type_id") or "")
                tail = _tail(tid)
                if tail.startswith("Get") and tail not in ("Get",):
                    vn = _vname(tid)
                    self_pin, _ = _pin_src(by, cur, "self")
                    if vn in ("XP", "XPToNext"):
                        return vn
                nxt = ""
                for p in info.get("input_pins") or []:
                    if p.get("connected_pins"):
                        nxt = str((p["connected_pins"][0].get("node") or {}).get("refPath", ""))
                        break
                if not nxt:
                    break
                cur = nxt
            return ""

        val_n = view_name(_pin_src(by, pct_src, "Value")[0])
        max_n = view_name(_pin_src(by, pct_src, "Max")[0])
        if val_n != "XP":
            problems.append("BarXP 的 PercentOf.Value 不是 View.XP（读到 %s）" % (val_n or "空"))
        if max_n != "XPToNext":
            problems.append("BarXP 的 PercentOf.Max 不是 View.XPToNext（读到 %s）" % (max_n or "空"))
        ok = True
    if not ok:
        problems.append("ApplyHUDView 没给 BarXP 写 Percent（经验条不随经验变化）")
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    if "PercentOf" not in cpp or "Value / Max" not in cpp:
        problems.append("BigFishRunLibrary.cpp 缺 PercentOf 的 Value/Max 钳位计算")
    print("XP_BAR BarXP=%s SetPercent=%s 问题=%d" % (bool(bar), ok, len(problems)), flush=True)
    return problems


def _exec_upstream(by, ref, limit=12):
    out = []
    cur = ref
    for _ in range(limit):
        info = by.get(cur) or {}
        nxt = ""
        for p in info.get("input_pins") or []:
            if str(p.get("type_id") or "") not in ("执行", "Exec"):
                continue
            for c in p.get("connected_pins") or []:
                src = str((c.get("node") or {}).get("refPath", ""))
                if src:
                    nxt = src
                    break
            if nxt:
                break
        if not nxt or nxt in out:
            break
        out.append(nxt)
        cur = nxt
    return out


def _exec_downstream(by, ref, pin_name, limit=30):
    out = []
    queue = []
    for p in (by.get(ref) or {}).get("output_pins") or []:
        if p.get("name") == pin_name:
            for c in p.get("connected_pins") or []:
                tgt = str((c.get("node") or {}).get("refPath", ""))
                if tgt:
                    queue.append(tgt)
    while queue and len(out) < limit:
        cur = queue.pop(0)
        if cur in out:
            continue
        out.append(cur)
        for p in (by.get(cur) or {}).get("output_pins") or []:
            if str(p.get("type_id") or "") in ("执行", "Exec"):
                for c in p.get("connected_pins") or []:
                    tgt = str((c.get("node") or {}).get("refPath", ""))
                    if tgt and tgt not in out:
                        queue.append(tgt)
    return out


def enemy_hpbar_check(mcp):
    problems = []
    by = _by(_infos(mcp, ENEMY_BP, "InitEnemyData"))
    if not by:
        return ["BP_EnemyBase:InitEnemyData 读不到节点"]
    spawns = [r for r, i in by.items() if "SpawnActorBPEnemyHPBar" in str(i.get("type_id") or "")]
    if not spawns:
        problems.append("InitEnemyData 找不到血条生成节点")
    else:
        src, _ = _pin_src(by, spawns[0], "execute")
        branch = by.get(src) or {}
        cond_src, _ = _pin_src(by, src, "Condition") if _tail(branch.get("type_id")) == "Branch" else ("", "")
        cinfo = by.get(cond_src) or {}
        a_src, _ = _pin_src(by, cond_src, "A") if ">=" in str(cinfo.get("type_id") or "") else ("", "")
        b_src, _ = _pin_src(by, cond_src, "B") if ">=" in str(cinfo.get("type_id") or "") else ("", "")
        a_name = _vname((by.get(a_src) or {}).get("type_id"))
        b_val = _input_value(by.get(b_src) or {}, "Value").strip().strip("'")
        if _tail(branch.get("type_id")) != "Branch" or ">=" not in str(cinfo.get("type_id") or "") or a_name != "EnemyKind" or b_val != "6":
            problems.append("InitEnemyData 血条生成没被 EnemyKind>=6（仅 GPT）门控（spawn上游=%s cond=%s A=%s B=%s）" % (_tail(branch.get("type_id")), _tail(cinfo.get("type_id")), a_name, b_val))
    show = _by(_infos(mcp, ENEMY_BP, "ShowEnemyHPBar"))
    if not show:
        problems.append("BP_EnemyBase:ShowEnemyHPBar 读不到节点")
    else:
        entry = next((r for r in show if _tail((show.get(r) or {}).get("type_id")) == "ShowEnemyHPBar"), "")
        reachable = _exec_downstream(show, entry, "then") if entry else []
        calls = [r for r in reachable if _tail((show.get(r) or {}).get("type_id")) == "ShowHPBar"]
        if not calls:
            problems.append("ShowEnemyHPBar 找不到可达的 ShowHPBar 调用")
        for ref in calls:
            up = _exec_upstream(show, ref)
            pre = next((r for r in up if _tail((show.get(r) or {}).get("type_id")) == "IsValid"), "")
            src, _ = _pin_src(show, pre, "InputObject") if pre else ("", "")
            if not pre or _vname((show.get(src) or {}).get("type_id")) != "HPBarActor":
                problems.append("ShowHPBar 前没有 IsValid(HPBarActor) 守卫（小怪无血条时会刷空引用）")
    print("ENEMY_HPBAR spawn=%d 问题=%d" % (len(spawns), len(problems)), flush=True)
    return problems


def hpbar_anchor_check(mcp):
    problems = []
    comp = {"refPath": "/Game/Game/UI/BP_EnemyHPBar.BP_EnemyHPBar_C:BarWidget_GEN_VARIABLE"}
    got = get_props(mcp, comp, ["space", "widgetClass"])
    if got.get("space") != "Screen":
        problems.append("血条 WidgetComponent 不是 Screen 空间（实际 %s）" % got.get("space"))
    if "WBP_EnemyHPBar" not in str((got.get("widgetClass") or {}).get("refPath", "")):
        problems.append("血条 WidgetComponent 控件类不是 WBP_EnemyHPBar")
    by = _by(_infos(mcp, "/Game/Game/UI/BP_EnemyHPBar.BP_EnemyHPBar", "EventGraph"))
    if not by:
        return problems + ["BP_EnemyHPBar:EventGraph 读不到节点"]
    ticks = [r for r, i in by.items() if "EventTick" in str(i.get("type_id") or "")]
    sets = [r for r, i in by.items() if _tail(i.get("type_id")) == "SetActorLocation"]
    if not ticks:
        problems.append("BP_EnemyHPBar:EventGraph 没有 EventTick")
    if not sets:
        problems.append("BP_EnemyHPBar:EventGraph 没有 SetActorLocation（血条不跟头顶）")
    else:
        up = _exec_upstream(by, sets[0])
        if not any("EventTick" in str((by.get(r) or {}).get("type_id") or "") for r in up):
            problems.append("SetActorLocation 不在 EventTick 链上（每帧不吸顶）")
        loc_src, _ = _pin_src(by, sets[0], "NewLocation")
        chain = _source_chain(by, loc_src)
        tails = [_tail((by.get(r) or {}).get("type_id")) for r in chain]
        if "GetOwner" not in tails or "GetActorLocation" not in tails:
            problems.append("血条目标位置不是 GetOwner→GetActorLocation（不跟敌人）")
        z_lit = ""
        for r in chain:
            info = by.get(r) or {}
            if _tail(info.get("type_id")) == "MakeLiteralFloat":
                z_lit = _input_value(info, "Value").strip().strip("'")
        if not z_lit or float(z_lit) < 150.0:
            problems.append("血条 Z 偏移不是头顶高度（读到 %r，应 200）" % z_lit)
    print("HPBAR_ANCHOR space=%s tick=%d setloc=%d 问题=%d" % (got.get("space"), len(ticks), len(sets), len(problems)), flush=True)
    return problems


def perf_wiring_check(mcp):
    problems = []
    GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    vars_ = [str(v) for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": GM_BP}}, 120)) or [])]
    for need in ("PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks"):
        if need not in vars_:
            problems.append("BP_GameMode 缺性能字段 " + need)
    by = _by(_infos(mcp, GM_BP, "EventGraph"))
    perf = [r for r, i in by.items() if _tail(i.get("type_id")) == "RecordPerfFrame"]
    if not perf:
        problems.append("BP_GameMode:EventGraph 没调 RecordPerfFrame")
    else:
        up = _exec_upstream(by, perf[0])
        if not any("EventTick" in str((by.get(r) or {}).get("type_id") or "") for r in up):
            problems.append("RecordPerfFrame 不在 EventTick 链上（不采样 FPS）")
    run_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    for tok in ("RecordPerfFrame", "RecordRunFrameCapture", "RT_PERF_BEGIN", "RT_PERF_CHUNK", "RT_PERF_END",
                "PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks", "TickEnemy", "ApplyEnemyBodyAnim"):
        if tok not in run_cpp:
            problems.append("BigFishRunLibrary.cpp 缺 " + tok)
    print("PERF_WIRING 变量=%s 节点=%d 问题=%d" % (all(n in vars_ for n in ("PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks")), len(perf), len(problems)), flush=True)
    return problems


def updateanim_body_check(mcp):
    problems = []
    init_by = _by(_infos(mcp, ENEMY_BP, "InitAnimParams"))
    comps = [r for r, i in init_by.items() if "GetComponentsByClass" in str(i.get("type_id") or "")]
    if not comps:
        problems.append("InitAnimParams 没有 GetComponentsByClass（BodyMesh 缓存没建）")
    if not any(_tail(i.get("type_id")) == "SetBodyMesh" for i in init_by.values()):
        problems.append("InitAnimParams 没有 SetBodyMesh")
    by = _by(_infos(mcp, ENEMY_BP, "UpdateAnim"))
    if not by:
        return problems + ["BP_EnemyBase:UpdateAnim 读不到节点"]
    if any("GetComponentsByClass" in str(i.get("type_id") or "") for i in by.values()):
        problems.append("UpdateAnim 仍每帧 GetComponentsByClass（应读缓存 BodyMesh）")
    calls = [r for r, i in by.items() if _tail(i.get("type_id")) == "ApplyEnemyBodyAnim"]
    if not calls:
        problems.append("UpdateAnim 没调 C++ ApplyEnemyBodyAnim")
    else:
        ups = _exec_upstream(by, calls[0])
        guard = next((r for r in ups if _tail((by.get(r) or {}).get("type_id")) == "IsValid"), "")
        if not guard:
            problems.append("ApplyEnemyBodyAnim 前没有 IsValid 守卫")
        else:
            src, _ = _pin_src(by, guard, "InputObject")
            if _vname((by.get(src) or {}).get("type_id")) != "BodyMesh":
                problems.append("IsValid 守卫的不是 BodyMesh")
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    a = cpp.find("void UBigFishRunLibrary::ApplyEnemyBodyAnim")
    body = cpp[a:a + 900] if a >= 0 else ""
    for needle in ("IsValid(Enemy)", "IsValid(Body)", "SetRelativeLocationAndRotation"):
        if needle not in body:
            problems.append("ApplyEnemyBodyAnim 缺 %s（失效 Body 仍会被访问）" % needle)
    print("UPDATEANIM_BODY cache=%d call=%d 问题=%d" % (len(comps), len(calls), len(problems)), flush=True)
    return problems


def enemy_cast_check(mcp):
    problems = []
    by = _by(_infos(mcp, ENEMY_BP, "EventGraph"))
    casts = [(r, i) for r, i in by.items() if str(i.get("type_id") or "").endswith("CastToBP_GameMode")]
    guarded = 0
    for ref, info in casts:
        then_tgts = []
        for p in info.get("output_pins") or []:
            if p.get("name") == "then":
                then_tgts = [str((c.get("node") or {}).get("refPath", "")) for c in p.get("connected_pins") or []]
        guard = ""
        for t in then_tgts:
            ginfo = by.get(t) or {}
            if _tail(ginfo.get("type_id")) == "IsValid":
                src, _ = _pin_src(by, t, "InputObject")
                if src == ref:
                    guard = t
        if not guard:
            problems.append("%s 的 then 输出没有先接 IsValid(Cast 结果)（Cast 失败仍会读属性）" % str(ref).rsplit(".", 1)[-1])
        else:
            guarded += 1
    if not casts:
        problems.append("BP_EnemyBase:EventGraph 找不到 CastToBP_GameMode 节点")
    print("ENEMY_CAST casts=%d guarded=%d 问题=%d" % (len(casts), guarded, len(problems)), flush=True)
    return problems


def level_uncap_check(mcp):
    problems = []
    GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    by = _by(_infos(mcp, GM_BP, "BeginLevelUp"))
    if not by:
        return ["BP_GameMode:BeginLevelUp 读不到节点"]
    for ref, info in by.items():
        tid = str(info.get("type_id") or "")
        if ">=" in _tail(tid):
            a, _ = _pin_src(by, ref, "A")
            if "Level" in _vname((by.get(a) or {}).get("type_id")):
                problems.append("BeginLevelUp 仍用 Level 与上限比较（对局等级被截断）")
    if not any(_tail(i.get("type_id")) == "FillUpgradeOptions" for i in by.values()):
        problems.append("BeginLevelUp 没调 FillUpgradeOptions")
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    a = cpp.find("bool UBigFishWeaponLibrary::CanStartLevelUp")
    b = cpp.find("bool UBigFishWeaponLibrary::FillUpgradeOptions", a)
    body = cpp[a:b] if a >= 0 and b > a else ""
    if not body:
        problems.append("BigFishWeaponLibrary.cpp 找不到 CanStartLevelUp")
    else:
        if "MaxUpgradeLevel" in body or "ReadUpgradeMaxLevel" in body:
            problems.append("CanStartLevelUp 仍读 MaxUpgradeLevel 限制对局等级")
        if "XPToNext" not in body or "XP >=" not in body:
            problems.append("CanStartLevelUp 没按 XP >= XPToNext 判断可升级")
    print("LEVEL_UNCAPPED BranchCap=%d CanStart=XP 问题=%d" % (0, len(problems)), flush=True)
    return problems


def xp_curve_check(mcp):
    problems = []
    GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    if "RefreshXPToNext" not in cpp or "BaseXP * (Level + 1)" not in cpp or 'TEXT("XPToNext")' not in cpp:
        problems.append("BigFishWeaponLibrary.cpp 缺 RefreshXPToNext 的 BaseXP*(Level+1) 计算或写回")
    pk = _by(_infos(mcp, GM_BP, "PickOption"))
    calls = [r for r, i in pk.items() if _tail(i.get("type_id")) == "RefreshXPToNext"]
    if not calls:
        problems.append("PickOption 没调 RefreshXPToNext（升级后 XPToNext 不刷新）")
    else:
        up = _exec_upstream(pk, calls[0])
        if not any(_tail((pk.get(r) or {}).get("type_id")) == "SetLevel" for r in up):
            problems.append("RefreshXPToNext 没接在 SetLevel 之后")
    start = _by(_infos(mcp, GM_BP, "TryStartRun"))
    sets = [r for r, i in start.items() if _tail(i.get("type_id")) == "SetXPToNext"]
    if not sets:
        problems.append("TryStartRun 没初始化 XPToNext")
    else:
        src, _ = _pin_src(start, sets[0], "XPToNext")
        info = start.get(src) or {}
        ok_default = "GetClassDefaults" in str(info.get("type_id") or "")
        out_name = ""
        for p in (start.get(sets[0]) or {}).get("input_pins") or []:
            if p.get("name") == "XPToNext":
                for c in p.get("connected_pins") or []:
                    for op in info.get("output_pins") or []:
                        if (op.get("pin_id") or {}).get("index_id") == c.get("index_id"):
                            out_name = str(op.get("name") or "")
        if not ok_default or out_name != "BaseXPToLevel":
            problems.append("TryStartRun 的初始 XPToNext 不是配置 BaseXPToLevel（读到 %s.%s）" % (_tail(info.get("type_id")), out_name))
    print("XP_CURVE Refresh=%d SetLevel前置=%s 初始=BaseXPToLevel 问题=%d" % (len(calls), bool(calls), len(problems)), flush=True)
    return problems


def unlimited_level_xp_check(mcp):
    problems = []
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    a = cpp.find("bool UBigFishWeaponLibrary::FillUpgradeOptions")
    b = cpp.find("bool UBigFishWeaponLibrary::ApplyUpgradeOption", a)
    body = cpp[a:b] if a >= 0 and b > a else ""
    if not body:
        problems.append("BigFishWeaponLibrary.cpp 找不到 FillUpgradeOptions")
    else:
        if "bool IsBaseAttributeCard(int32 CardId)" not in cpp:
            problems.append("BigFishWeaponLibrary.cpp 缺基础属性卡判定")
        cap = re.search(r"if\s*\(!IsBaseAttributeCard\(CardId\)\s*&&\s*ReadCardLevel\(World,\s*GameMode,\s*CardId\)\s*>=\s*MaxLevel\)", body)
        if not cap:
            problems.append("FillUpgradeOptions 没让基础属性卡绕过 MaxUpgradeLevel 上限")
        if "Pool.Num() < 3" not in body:
            problems.append("FillUpgradeOptions 没有要求候选池至少三个不同选项")
        if body.count("Remaining = Pool") != 1:
            problems.append("FillUpgradeOptions 抽卡循环会重置 Remaining，三张选项可能重复")
        if not re.search(r"if\s*\(Remaining\.Num\(\)\s*==\s*0\)\s*\{?\s*return false", body):
            problems.append("FillUpgradeOptions 抽卡循环没在剩余选项不足时停止")
        if "CardId <= 12" not in body:
            problems.append("FillUpgradeOptions 没把基础卡池遍历到 12 号")
        for token in ("CardId == 10", "CardId == 11", "CardId == 12"):
            if token not in cpp:
                problems.append("基础卡集合缺 %s" % token)
        if "GetCardLevel(CardId)" not in body and "GetCardLevel(CardId)" not in cpp:
            problems.append("基础卡等级没读本局显式计数")
        for token in ("UpgradeWeightFireRate", "UpgradeWeightProjectileSpeed", "UpgradeWeightLifesteal"):
            if token not in cpp:
                problems.append("卡池缺新基础卡权重字段 %s" % token)

    by = _by(_infos(mcp, HUD_WIDGET, "ApplyHUDView"))
    found = False
    for ref, info in by.items():
        if _tail(info.get("type_id")) != "SetText(Text)":
            continue
        self_src, _ = _pin_src(by, ref, "self")
        if _vname((by.get(self_src) or {}).get("type_id")) != "TxtXP":
            continue
        found = True
        text_src, _ = _pin_src(by, ref, "InText")
        text_info = by.get(text_src) or {}
        if _tail(text_info.get("type_id")) != "FormatText":
            problems.append("TxtXP 没按 FormatText 拼 当前/需求")
            continue
        if "{0}/{1}" not in _input_value(text_info, "Format"):
            problems.append("TxtXP 的格式不是 {0}/{1}")
        cur_src, _ = _pin_src(by, text_src, "0")
        next_src, _ = _pin_src(by, text_src, "1")
        if _tail((by.get(cur_src) or {}).get("type_id")) != "GetXP":
            problems.append("TxtXP 的当前值不是 View.XP")
        if _tail((by.get(next_src) or {}).get("type_id")) != "GetXPToNext":
            problems.append("TxtXP 的需求值不是 View.XPToNext")
    if not found:
        problems.append("ApplyHUDView 没给 TxtXP 写文本")

    print("UNLIMITED_XP base_uncapped=%s distinct3=%s hud_pair=%s 问题=%d" % (
        bool(body and "IsBaseAttributeCard" in body),
        bool(body and "Pool.Num() < 3" in body and body.count("Remaining = Pool") == 1),
        found,
        len(problems)), flush=True)
    return problems


def pool_empty_check(mcp):
    problems = []
    GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    i = cpp.find("if (Pool.Num() < 3)")
    block = cpp[i:i + 160] if i >= 0 else ""
    if i < 0 or "return false" not in block[:120] or "UE_LOG" in block[:120]:
        problems.append("FillUpgradeOptions 候选不足三个不同选项时不是静默 return false（或仍写 Error 日志）")
    by = _by(_infos(mcp, GM_BP, "BeginLevelUp"))
    fills = [r for r, i in by.items() if _tail(i.get("type_id")) == "FillUpgradeOptions"]
    if not fills:
        return problems + ["BeginLevelUp 没调 FillUpgradeOptions"]
    fill = by[fills[0]]
    ret_tgts = []
    for p in fill.get("output_pins") or []:
        if p.get("name") == "ReturnValue":
            ret_tgts = [str((c.get("node") or {}).get("refPath", "")) for c in p.get("connected_pins") or []]
    branch = next((t for t in ret_tgts if _tail((by.get(t) or {}).get("type_id")) == "Branch"), "")
    if not branch:
        problems.append("BeginLevelUp 没按 FillUpgradeOptions 返回值分支（卡池空仍弹窗）")
    else:
        then_tgts = [str((c.get("node") or {}).get("refPath", "")) for p in (by.get(branch) or {}).get("output_pins") or [] if p.get("name") == "then" for c in p.get("connected_pins") or []]
        if not any("ShowLevelUp" in _tail((by.get(r) or {}).get("type_id")) for r in _exec_downstream(by, branch, "then")):
            problems.append("Branch.then 走不到 ShowLevelUp")
        for state_tail in ("SetbLevelUpOpen", "SetGateMode", "SetbManualPaused"):
            nodes = [r for r, i in by.items() if _tail(i.get("type_id")) == state_tail]
            if not nodes:
                problems.append("BeginLevelUp 缺 %s" % state_tail)
                continue
            up = _exec_upstream(by, nodes[0])
            if branch not in up:
                problems.append("%s 不在 FillUpgradeOptions 成功分支之后（卡池空仍残留状态）" % state_tail)
    print("POOL_EMPTY quiet=%s branch=%s 问题=%d" % (i >= 0 and "UE_LOG" not in block[:120], bool(branch), len(problems)), flush=True)
    return problems


def aim_check(mcp):
    problems = []
    PB = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
    vars_ = [str(v) for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": PB}}, 120)) or [])]
    for gone in ("OpeningAimBestDist", "OpeningAimHasTarget", "OpeningAimLocation"):
        if gone in vars_:
            problems.append("BP_PlayerCharacter 还留着自动锁敌变量 " + gone)
    for need in ("AimDirection", "bAimHasBeenSet"):
        if need not in vars_:
            problems.append("BP_PlayerCharacter 缺玩家瞄准变量 " + need)
    infos = _infos(mcp, PB, "FireOpeningShot")
    by = _by(infos)
    if not by:
        return problems + ["BP_PlayerCharacter:FireOpeningShot 读不到节点"]
    if any("GetAllActorsWithTag" in str(i.get("type_id") or "") for i in infos):
        problems.append("FireOpeningShot 仍有 GetAllActorsWithTag 自动锁敌链")
    if any("OpeningAim" in json.dumps(i, ensure_ascii=False) for i in infos):
        problems.append("FireOpeningShot 仍引用 OpeningAim* 变量")
    facing = [r for r, i in by.items() if _tail(i.get("type_id")) == "GetWeaponFacingDirection"]
    aim_ok = len(facing) == 1
    if aim_ok:
        ref = facing[0]
        aim_src, _ = _pin_src(by, ref, "AimDirection")
        flag_src, _ = _pin_src(by, ref, "bAimHasBeenSet")
        owner_src, _ = _pin_src(by, ref, "Owner")
        aim_ok = (
            _vname((by.get(aim_src) or {}).get("type_id")) == "AimDirection"
            and _vname((by.get(flag_src) or {}).get("type_id")) == "bAimHasBeenSet"
            and bool(owner_src)
        )
    if not aim_ok:
        problems.append("FireOpeningShot 基准方向没有走 GetWeaponFacingDirection(AimDirection, bAimHasBeenSet, Owner)")
    if any(_tail(i.get("type_id")) == "SelectVector" for i in infos):
        problems.append("FireOpeningShot 仍有按速度回退的 SelectVector")
    print("AIM vars=%d 锁敌=%d 基准方向=%s 问题=%d" % (len(vars_), 0, aim_ok, len(problems)), flush=True)
    return problems


def camera_check(mcp):
    problems = []
    comp = {"refPath": "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter_C:CameraBoom_GEN_VARIABLE"}
    got = get_props(mcp, comp, ["relativeRotation", "targetArmLength"])
    rot = got.get("relativeRotation") or {}
    pitch = float(rot.get("pitch", 0.0))
    if not (-80.0 <= pitch <= -70.0):
        problems.append("相机俯角 pitch=%.1f 不在 70-80 度范围（俯视 75 度）" % pitch)
    print("CAMERA pitch=%.1f arm=%s 问题=%d" % (pitch, got.get("targetArmLength"), len(problems)), flush=True)
    return problems


GRASS_MAT = "/Game/Game/Art/Env/M_Grass_LowPoly.M_Grass_LowPoly"
GRASS_DIFF = "/Game/Game/Art/Env/T_Grass_Diff"
GRASS_NORMAL = "/Game/Game/Art/Env/T_Grass_Normal"


def _grass_class(ref):
    tail = str(ref or "").rsplit(":", 1)[-1]
    if "_" in tail:
        tail = tail.rsplit("_", 1)[0]
    return tail.replace("MaterialExpression", "", 1)


def _grass_ref(value):
    if isinstance(value, dict):
        text = str(value.get("refPath") or "")
    else:
        text = str(value or "")
    return text if text.startswith("/") else ""


def _grass_tex(value):
    return _grass_ref(value).split(".", 1)[0]


def _grass_near(a, b, tol):
    try:
        return abs(float(a) - float(b)) <= tol
    except Exception:
        return False


def grass_check(mcp):
    import time

    problems = []
    mats = []
    paths = []
    try:
        load_level(mcp, "/Game/Game/Maps/L_Arena")
    except Exception:
        pass
    time.sleep(0.8)
    floor = None
    for a in find_actors(mcp, actor_type="/Script/Engine.StaticMeshActor"):
        try:
            lab = str(unwrap(mcp.call(TS_ACTOR, "get_label", {"actor": a}, 30)) or "").strip()
        except Exception:
            lab = ""
        if lab.lower() == "floor":
            floor = a
            break
    if not floor:
        problems.append("L_Arena 找不到 Floor")
    else:
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": floor}, 60)) or []
        comp = next((c for c in comps if "StaticMeshComponent" in str(c.get("refPath"))), None)
        props = get_props(mcp, comp, ["overrideMaterials", "OverrideMaterials"]) if comp else {}
        mats = props.get("OverrideMaterials") or props.get("overrideMaterials") or []
        paths = [str(v.get("refPath") if isinstance(v, dict) else v) for v in mats]
        if not any(p.startswith("/Game/Game/Art/Env/M_Grass_LowPoly.") for p in paths):
            problems.append("L_Arena Floor 材质不是 M_Grass_LowPoly（现为 %s）" % paths)

    base_cls = ""
    alpha_value = None
    rough_value = None
    desat_values = []
    normal_type = ""
    try:
        TS_MAT = "editor_toolset.toolsets.material.MaterialTools"
        material = {"refPath": GRASS_MAT}
        exprs = unwrap(mcp.call(TS_MAT, "get_expressions", {"material_or_function": material}, 60)) or []
        classes = {}
        for e in exprs:
            r = _grass_ref(e)
            if r:
                classes[r] = _grass_class(r)
        inputs = {}
        props_by_ref = {}
        for r, cls in classes.items():
            rows = unwrap(mcp.call(TS_MAT, "get_expression_inputs", {"material_or_function": material, "expression": {"refPath": r}}, 60)) or []
            inputs[r] = {str(row.get("input_name")): _grass_ref(row.get("expression")) for row in rows if isinstance(row, dict)}
            if "TextureSample" in cls:
                keys = ["texture", "parameterName", "samplerType"]
            elif cls == "TextureCoordinate":
                keys = ["uTiling", "vTiling"]
            elif cls == "Constant":
                keys = ["r"]
            elif cls == "Constant3Vector":
                keys = ["constant"]
            else:
                keys = []
            props_by_ref[r] = get_props(mcp, {"refPath": r}, keys) if keys else {}

        def upstream(seed):
            seen = set()
            stack = [seed] if seed else []
            while stack:
                cur = stack.pop()
                if not cur or cur in seen:
                    continue
                seen.add(cur)
                stack.extend(v for v in inputs.get(cur, {}).values() if v)
            return seen

        def const_value(ref):
            if _grass_class(ref) != "Constant":
                return None
            try:
                return float(props_by_ref.get(ref, {}).get("r"))
            except Exception:
                return None

        samples = [r for r, cls in classes.items() if "TextureSample" in cls]
        tex_paths = {_grass_tex(props_by_ref.get(r, {}).get("texture")) for r in samples}
        diff_samples = [r for r in samples if _grass_tex(props_by_ref.get(r, {}).get("texture")) == GRASS_DIFF]
        normal_samples = [r for r in samples if _grass_tex(props_by_ref.get(r, {}).get("texture")) == GRASS_NORMAL]
        if len(samples) < 2 or GRASS_DIFF not in tex_paths or GRASS_NORMAL not in tex_paths:
            problems.append("材质图缺 T_Grass_Diff/T_Grass_Normal 两张贴图采样（samples=%d textures=%s）" % (len(samples), sorted(tex_paths)))

        def uv_of(sample):
            uv = inputs.get(sample, {}).get("UVs", "")
            if _grass_class(uv) != "TextureCoordinate":
                return None, uv
            got = props_by_ref.get(uv, {})
            u, v = got.get("uTiling"), got.get("vTiling")
            if _grass_near(u, v, 0.001):
                return float(u), uv
            return None, uv

        diff48 = [r for r in diff_samples if uv_of(r)[0] is not None and _grass_near(uv_of(r)[0], 48.0, 1.0)]
        diff4 = [r for r in diff_samples if uv_of(r)[0] is not None and _grass_near(uv_of(r)[0], 4.0, 0.25)]
        normal48 = [r for r in normal_samples if uv_of(r)[0] is not None and _grass_near(uv_of(r)[0], 48.0, 1.0)]
        if not diff48:
            problems.append("缺 tiling≈48 的 T_Grass_Diff 采样")
        if not diff4:
            problems.append("缺 tiling≈4 的低频 T_Grass_Diff 采样")
        if not normal48:
            problems.append("法线采样没有 tiling≈48 的 UV")

        def prop_source(prop):
            try:
                got = unwrap(mcp.call(TS_MAT, "get_property_input", {"material": material, "material_property": prop}, 60)) or {}
                return _grass_ref(got.get("expression"))
            except Exception:
                return ""

        normal_src = prop_source("MP_Normal")
        if normal_src not in normal_samples or normal_src not in normal48:
            problems.append("MP_Normal 没接到 T_Grass_Normal 且 tiling≈48 的采样（现为 %s）" % (normal_src or "未连接"))
        elif normal_samples:
            normal_type = str(props_by_ref.get(normal_src, {}).get("samplerType") or "")
            if normal_type.lower() != "samplertype_normal":
                problems.append("法线采样 samplerType=%s 应为 SAMPLERTYPE_Normal" % normal_type)

        rough_src = prop_source("MP_Roughness")
        rough_value = const_value(rough_src)
        if rough_value is None or abs(rough_value - 0.85) > 0.02:
            problems.append("MP_Roughness 应来自 Constant≈0.85（现为 %s）" % (rough_src or "未连接"))

        base_src = prop_source("MP_BaseColor")
        base_cls = _grass_class(base_src)
        up = upstream(base_src)
        if not base_src or base_cls in ("Constant", "Constant3Vector", "VectorParameter") or not any(r in up for r in diff_samples):
            problems.append("MP_BaseColor 是纯色或未经过 T_Grass_Diff 采样（现为 %s）" % (base_cls or "未连接"))
        if not (up & set(diff48)):
            problems.append("BaseColor 上游缺 tiling≈48 的 Diff 采样")
        if not (up & set(diff4)):
            problems.append("BaseColor 上游缺 tiling≈4 的低频 Diff 层")
        lerps = [r for r in up if _grass_class(r) == "LinearInterpolate"]
        mix_ok = False
        for lr in lerps:
            pins = inputs.get(lr, {})
            av = const_value(pins.get("Alpha", ""))
            if av is None or not (0.25 <= av <= 0.35):
                continue
            a_up = upstream(pins.get("A", ""))
            b_up = upstream(pins.get("B", ""))
            if (a_up & set(diff48)) and (b_up & set(diff4)):
                mix_ok = True
                alpha_value = av
                break
        if not lerps:
            problems.append("BaseColor 上游缺 LinearInterpolate 混色")
        elif not mix_ok and (up & set(diff48)) and (up & set(diff4)):
            problems.append("BaseColor 混色不是 Alpha≈0.25–0.35 的高频 48 + 低频 4 Lerp")
        desats = [r for r in up if _grass_class(r) == "Desaturation"]
        if not desats:
            problems.append("BaseColor 上游缺 Desaturation 低饱和节点")
        desat_values = [const_value(inputs.get(d, {}).get("Fraction", "")) for d in desats]
    except Exception as exc:
        problems.append("M_Grass_LowPoly 材质图读不到：%s" % str(exc)[:160])

    floor_out = paths[0] if paths else str(mats)
    tex_out = "diff+normal" if not any("缺 T_Grass_Diff/T_Grass_Normal" in p for p in problems) else "missing"
    desat_out = ",".join("%.2f" % v for v in desat_values if v is not None) or "-"
    print("GRASS material=%s floor=%s base=%s textures=%s tiling=48/4 mix_alpha=%s normal=%s roughness=%s desat=%s 问题=%d" % (
        GRASS_MAT, floor_out, base_cls or "-", tex_out, ("%.2f" % alpha_value) if alpha_value is not None else "-",
        normal_type or "-", ("%.2f" % rough_value) if rough_value is not None else "-", desat_out, len(problems)), flush=True)
    return problems


def _component_with(mcp, actor, keys):
    comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": actor}, 60)) or []
    for comp in comps:
        got = get_props(mcp, comp, keys)
        if all(k in got for k in keys):
            return comp, got
    return None, {}


def _color(d, names=("r", "g", "b")):
    d = d or {}
    try:
        return tuple(float(d.get(n)) for n in names)
    except Exception:
        return ()


def _close(a, b, tol=0.02):
    return abs(float(a) - float(b)) <= tol


def _setting(settings, name):
    if name in settings:
        return settings[name]
    low = name[:1].lower() + name[1:]
    if low in settings:
        return settings[low]
    for k, v in settings.items():
        if k.lower() == name.lower():
            return v
    return None


def lighting_check(mcp):
    import time

    problems = []
    DL_OLD = 6.0
    try:
        if not str(current_level(mcp) or "").endswith("/L_Arena"):
            load_level(mcp, "/Game/Game/Maps/L_Arena")
    except Exception as exc:
        problems.append("载入 L_Arena 失败（读不到不兜底）：%s" % str(exc)[:120])
    time.sleep(0.8)
    dl_actor = next(iter(find_actors(mcp, actor_type="/Script/Engine.DirectionalLight")), None)
    dl = {}
    if not dl_actor:
        problems.append("L_Arena 缺 DirectionalLight")
    else:
        _dlc, dl = _component_with(mcp, dl_actor, ["Intensity", "CastShadows", "DynamicShadowDistanceMovableLight", "LightColor", "SpecularScale"])
        if not dl:
            problems.append("DirectionalLight 组件属性读不到")
        else:
            if dl.get("CastShadows") is not False:
                problems.append("DirectionalLight CastShadows 应为 false（现为 %s）" % dl.get("CastShadows"))
            if not _close(dl.get("DynamicShadowDistanceMovableLight", -1), 0.0, 1e-6):
                problems.append("DirectionalLight DynamicShadowDistanceMovableLight 应为 0（现为 %s）" % dl.get("DynamicShadowDistanceMovableLight"))
            intensity = float(dl.get("Intensity", -1))
            if not (3.0 <= intensity <= 4.0):
                problems.append("DirectionalLight Intensity=%.2f 不在目标区间 3–4（现场旧值 %.1f）" % (intensity, DL_OLD))
            col = _color(dl.get("LightColor"))
            if len(col) != 3 or not all(_close(a, b, 0.02) for a, b in zip(col, (1.0, 0.96, 0.88))):
                problems.append("DirectionalLight LightColor=%s 应约为 (1.0, 0.96, 0.88)" % (col or dl.get("LightColor"),))
            if not _close(dl.get("SpecularScale", -1), 0.3, 0.02):
                problems.append("DirectionalLight SpecularScale=%.2f 应为 0.3" % float(dl.get("SpecularScale", -1)))

    sky_actor = next(iter(find_actors(mcp, actor_type="/Script/Engine.SkyLight")), None)
    sky = {}
    if not sky_actor:
        problems.append("L_Arena 缺 SkyLight")
    else:
        _sc, sky = _component_with(mcp, sky_actor, ["Intensity"])
        if not sky or not _close(sky.get("Intensity", -1), 0.8, 0.02):
            problems.append("SkyLight Intensity=%s 应为 0.8" % sky.get("Intensity"))

    fog_actor = next(iter(find_actors(mcp, actor_type="/Script/Engine.ExponentialHeightFog")), None)
    fog = {}
    if not fog_actor:
        problems.append("L_Arena 缺 ExponentialHeightFog")
    else:
        _fc, fog = _component_with(mcp, fog_actor, ["FogDensity", "FogMaxOpacity", "StartDistance", "FogInscatteringLuminance", "bEnableVolumetricFog"])
        if not fog:
            problems.append("ExponentialHeightFog 组件属性读不到")
        else:
            if not _close(fog.get("FogDensity", -1), 0.008, 0.0005):
                problems.append("FogDensity=%s 应为 0.008" % fog.get("FogDensity"))
            if not _close(fog.get("FogMaxOpacity", -1), 0.4, 0.02):
                problems.append("FogMaxOpacity=%s 应为 0.4" % fog.get("FogMaxOpacity"))
            if not _close(fog.get("StartDistance", -1), 2000.0, 1.0):
                problems.append("Fog StartDistance=%s 应为 2000" % fog.get("StartDistance"))
            if fog.get("bEnableVolumetricFog") is not False:
                problems.append("体积雾未关闭，FogMaxOpacity/StartDistance 不生效（bEnableVolumetricFog=%s）" % fog.get("bEnableVolumetricFog"))
            fog_col = _color(fog.get("FogInscatteringLuminance"))
            if len(fog_col) != 3 or not (fog_col[1] > fog_col[0] + 0.05 and fog_col[2] > fog_col[0] + 0.05 and fog_col[0] >= 0.2):
                problems.append("FogInscatteringLuminance=%s 不是淡青（需 g/b 明显高于 r）" % (fog_col or fog.get("FogInscatteringLuminance"),))

    pp_actor = None
    pp_settings = {}
    for actor in find_actors(mcp, actor_type="/Script/Engine.PostProcessVolume"):
        props = get_props(mcp, actor, ["bUnbound", "Settings"])
        if "Settings" in props:
            pp_actor = actor
            pp_settings = props.get("Settings") or {}
            if props.get("bUnbound") is not True:
                problems.append("PostProcessVolume bUnbound 应为 true（现为 %s）" % props.get("bUnbound"))
            break
    if not pp_actor:
        problems.append("L_Arena 缺 PostProcessVolume")
    else:
        s = pp_settings
        for flag, field, want in (
            ("bOverride_AutoExposureMinBrightness", "AutoExposureMinBrightness", 1.0),
            ("bOverride_AutoExposureMaxBrightness", "AutoExposureMaxBrightness", 1.0),
            ("bOverride_AutoExposureBias", "AutoExposureBias", -0.3),
            ("bOverride_BloomIntensity", "BloomIntensity", 0.2),
            ("bOverride_VignetteIntensity", "VignetteIntensity", 0.15),
        ):
            if _setting(s, flag) is not True:
                problems.append("PPV %s 未开启（现为 %s），%s 不生效" % (flag, _setting(s, flag), field))
            elif not _close(_setting(s, field) if _setting(s, field) is not None else -999, want, 0.03):
                problems.append("PPV %s=%s 应为 %s" % (field, _setting(s, field), want))
        for flag, field, want in (("bOverride_ColorContrast", "ColorContrast", 1.05), ("bOverride_ColorSaturation", "ColorSaturation", 1.05)):
            if _setting(s, flag) is not True:
                problems.append("PPV %s 未开启（现为 %s）" % (flag, _setting(s, flag)))
            vec_val = _setting(s, field)
            vec = _color(vec_val, ("x", "y", "z", "w")) or _color(vec_val, ("r", "g", "b", "a"))
            if len(vec) < 3 or not all(_close(v, want, 0.02) for v in vec[:3]):
                problems.append("PPV %s=%s 应约为 (%.2f, %.2f, %.2f)" % (field, vec_val, want, want, want))
        if _setting(s, "bOverride_AutoExposureMinBrightness") is True and _setting(s, "bOverride_AutoExposureMaxBrightness") is True:
            try:
                if float(_setting(s, "AutoExposureMinBrightness")) != float(_setting(s, "AutoExposureMaxBrightness")):
                    problems.append("PPV 曝光 Min/Max 未锁定相等（%s/%s）" % (_setting(s, "AutoExposureMinBrightness"), _setting(s, "AutoExposureMaxBrightness")))
            except Exception:
                pass

    player_cdo = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
    shadow_ref = ""
    try:
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": player_cdo}}, 60)) or []
        for comp in comps:
            comp_ref = str(comp.get("refPath") if isinstance(comp, dict) else comp)
            if "PlayerShadow" in comp_ref:
                shadow_ref = comp_ref
                problems.append("BP_PlayerCharacter 仍有 PlayerShadow 子组件：%s" % comp_ref.rsplit(":", 1)[-1])
            p = get_props(mcp, comp, ["OverrideMaterials", "StaticMesh"])
            mats = p.get("OverrideMaterials") or []
            mat_paths = [str(v.get("refPath") if isinstance(v, dict) else v) for v in mats]
            if any("M_PlayerShadow" in m for m in mat_paths):
                problems.append("BP_PlayerCharacter 组件 %s 仍引用 M_PlayerShadow" % comp_ref.rsplit(":", 1)[-1])
            mesh = p.get("StaticMesh") or {}
            mesh_path = str(mesh.get("refPath") if isinstance(mesh, dict) else mesh)
            if mesh_path.startswith("/Engine/BasicShapes/Plane.") and any("Shadow" in m for m in mat_paths):
                problems.append("BP_PlayerCharacter 仍保留脚下影子平面：%s" % comp_ref.rsplit(":", 1)[-1])
    except Exception as exc:
        problems.append("PlayerShadow 移除核对异常：%s" % str(exc)[:120])

    mat_file = ROOT / "Content" / "Game" / "Art" / "Env" / "M_PlayerShadow.uasset"
    if mat_file.exists():
        problems.append("M_PlayerShadow 资产仍在盘（应随 PlayerShadow 一起删除）")

    walls_ok = 0
    for actor in find_actors(mcp, actor_type="/Script/Engine.StaticMeshActor"):
        try:
            lab = str(unwrap(mcp.call(TS_ACTOR, "get_label", {"actor": actor}, 30)) or "").strip()
        except Exception:
            lab = ""
        if not lab.startswith("Wall_"):
            continue
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": actor}, 60)) or []
        for comp in comps:
            p = get_props(mcp, comp, ["StaticMesh", "CastShadow"])
            if "StaticMesh" in p:
                if p.get("CastShadow") is not False:
                    problems.append("%s CastShadow 应为 false（现为 %s）" % (lab, p.get("CastShadow")))
                else:
                    walls_ok += 1
    if walls_ok < 4:
        problems.append("四墙组件读取不全（CastShadow=false 的墙组件=%d，应 4）" % walls_ok)

    enemy_meshes = 0
    enemy_shadow_bad = []
    for ua in sorted((ROOT / "Content" / "Game" / "Enemies").glob("BP_*.uasset")):
        stem = ua.stem
        cdo = "/Game/Game/Enemies/%s.Default__%s_C" % (stem, stem)
        try:
            comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo}}, 60)) or []
        except Exception as exc:
            problems.append("%s 组件读不到：%s" % (stem, str(exc)[:100]))
            continue
        for comp in comps:
            p = get_props(mcp, comp, ["StaticMesh", "CastShadow"])
            if "StaticMesh" not in p:
                continue
            enemy_meshes += 1
            if p.get("CastShadow") is not False:
                enemy_shadow_bad.append("%s:%s" % (stem, str(comp.get("refPath") if isinstance(comp, dict) else comp).rsplit(":", 1)[-1]))
    if enemy_shadow_bad:
        problems.append("敌人组件仍开 CastShadow：%s" % enemy_shadow_bad[:10])
    if enemy_meshes < 8:
        problems.append("敌人网格模板读取不全（只读到 %d 个，至少 8 个）" % enemy_meshes)

    gem_meshes = 0
    try:
        gem_cdo = "/Game/Game/Pickups/BP_XPGem.Default__BP_XPGem_C"
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": gem_cdo}}, 60)) or []
        for comp in comps:
            p = get_props(mcp, comp, ["StaticMesh", "CastShadow"])
            if "StaticMesh" in p:
                gem_meshes += 1
                if p.get("CastShadow") is not False:
                    problems.append("BP_XPGem 网格组件仍开 CastShadow")
    except Exception as exc:
        problems.append("BP_XPGem 组件核对异常：%s" % str(exc)[:100])
    if gem_meshes < 1:
        problems.append("BP_XPGem 没有可见网格组件（gem_meshes=0）")

    print("LIGHTING DL_old=%.2f DL=%.2f ratio=%.1f%% shadows=%s spec=%.2f sky=%.2f fog=(%.3f,%.2f,%.0f) pp_ov=%s shadow=%s enemy_meshes=%d enemies_bad=%d walls_ok=%d gem_meshes=%d 问题=%d" % (
        DL_OLD, float(dl.get("Intensity", 0.0)), (float(dl.get("Intensity", 0.0)) / DL_OLD * 100.0) if DL_OLD else 0.0,
        dl.get("CastShadows"), float(dl.get("SpecularScale", 0.0)), float(sky.get("Intensity", 0.0)),
        float(fog.get("FogDensity", 0.0)), float(fog.get("FogMaxOpacity", 0.0)), float(fog.get("StartDistance", 0.0)),
        bool(pp_settings.get("bOverride_AutoExposureMinBrightness") and pp_settings.get("bOverride_AutoExposureMaxBrightness") and pp_settings.get("bOverride_AutoExposureBias")),
        "present" if shadow_ref else "absent", enemy_meshes, len(enemy_shadow_bad), walls_ok, gem_meshes, len(problems)), flush=True)
    return problems


FENCE_MESH_REF = "/Game/Game/Art/Env/SM_Fence_Simple.SM_Fence_Simple"


def _fence_plane(transform, name):
    p = (transform or {}).get(name) or {}
    return float(p.get("x", 0.0)), float(p.get("y", 0.0)), float(p.get("z", 0.0))


def fence_instance_bounds(row, bounds, offset=(0.0, 0.0)):
    transform = (row or {}).get("transform") or {}
    xa, ya, za, w = (_fence_plane(transform, n) for n in ("xPlane", "yPlane", "zPlane", "wPlane"))
    lo = bounds[:3]
    hi = bounds[3:]
    xs = []
    ys = []
    for lx in (lo[0], hi[0]):
        for ly in (lo[1], hi[1]):
            for lz in (lo[2], hi[2]):
                xs.append(w[0] + offset[0] + lx * xa[0] + ly * ya[0] + lz * za[0])
                ys.append(w[1] + offset[1] + lx * xa[1] + ly * ya[1] + lz * za[1])
    return min(xs), min(ys), max(xs), max(ys)


def fence_geometry_problems(rows, bounds, boundary=4000.0, tol=0.05, offset=(0.0, 0.0)):
    problems = []
    sides = {"north": [], "south": [], "east": [], "west": []}
    outside = []
    max_abs = 0.0
    for index, row in enumerate(rows):
        x0, y0, x1, y1 = fence_instance_bounds(row, bounds, offset)
        max_abs = max(max_abs, abs(x0), abs(x1), abs(y0), abs(y1))
        if x0 < -boundary - tol or x1 > boundary + tol or y0 < -boundary - tol or y1 > boundary + tol:
            outside.append((index, x0, y0, x1, y1))
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        if abs(cy) >= abs(cx):
            sides["north" if cy > 0 else "south"].append((x0, y0, x1, y1))
        else:
            sides["east" if cx > 0 else "west"].append((x0, y0, x1, y1))
    if outside:
        worst = max(outside, key=lambda b: max(abs(b[1]), abs(b[2]), abs(b[3]), abs(b[4])))
        problems.append("木栅几何越出边界 ±%.0f：%d/%d 段，最远 %.2f（x[%.2f,%.2f] y[%.2f,%.2f]）" % (
            boundary, len(outside), len(rows), max(abs(worst[1]), abs(worst[2]), abs(worst[3]), abs(worst[4])),
            worst[1], worst[3], worst[2], worst[4]))
    for side, boxes in sides.items():
        if len(boxes) != 40:
            problems.append("木栅 %s 段数=%d 应为 40" % (side, len(boxes)))
        if not boxes:
            continue
        if side == "north":
            outer = max(b[3] for b in boxes)
            along = sorted((b[0], b[2]) for b in boxes)
        elif side == "south":
            outer = -min(b[1] for b in boxes)
            along = sorted((b[0], b[2]) for b in boxes)
        elif side == "east":
            outer = max(b[2] for b in boxes)
            along = sorted((b[1], b[3]) for b in boxes)
        else:
            outer = -min(b[0] for b in boxes)
            along = sorted((b[1], b[3]) for b in boxes)
        if abs(outer - boundary) > 0.5:
            problems.append("木栅 %s 外沿=%.2f 未贴齐边界 ±%.0f" % (side, outer, boundary))
        if abs(along[0][0] + boundary) > 0.5 or abs(along[-1][1] - boundary) > 0.5:
            problems.append("木栅 %s 沿墙 %.2f..%.2f 未覆盖到边界 ±%.0f" % (side, along[0][0], along[-1][1], boundary))
        gaps = []
        centers = []
        for i, (lo, hi) in enumerate(along):
            centers.append((lo + hi) / 2.0)
            if i:
                gap = lo - along[i - 1][1]
                if abs(gap) > tol:
                    gaps.append(round(gap, 2))
        if gaps:
            problems.append("木栅 %s 段间有缝或重叠：%s" % (side, gaps[:6]))
        steps = [round(b - a, 2) for a, b in zip(centers, centers[1:]) if abs((b - a) - 200.0) > 0.5]
        if steps:
            problems.append("木栅 %s 间距不一致：%s" % (side, steps[:6]))
    metrics = {
        "count": len(rows),
        "sides": {k: len(v) for k, v in sides.items()},
        "max_abs": round(max_abs, 2),
        "outside": len(outside),
    }
    return problems, metrics


def _fence_geometry(mcp, props, skin_transform):
    rows = props.get("perInstanceSMData")
    if not isinstance(rows, list):
        rows = []
    skin_loc = (skin_transform or {}).get("location") or {}
    skin_rel = props.get("relativeLocation") or {}
    offset = (
        float(skin_loc.get("x", 0.0)) + float(skin_rel.get("x", 0.0)),
        float(skin_loc.get("y", 0.0)) + float(skin_rel.get("y", 0.0)),
    )
    try:
        raw = unwrap(mcp.call(TS_STATICMESH, "get_bounds", {"mesh": {"refPath": FENCE_MESH_REF}}, 60)) or {}
        lo = raw.get("min") or {}
        hi = raw.get("max") or {}
        bounds = tuple(float(v) for v in (lo["x"], lo["y"], lo["z"], hi["x"], hi["y"], hi["z"])) if raw.get("isValid") else None
    except Exception:
        bounds = None
    if bounds is None:
        return None, ["木栅网格 SM_Fence_Simple 包围盒读不到或无效"]
    return fence_geometry_problems(rows, bounds, offset=offset)


def walls_check(mcp):
    import time

    problems = []
    boundary = 4000.0
    try:
        load_level(mcp, "/Game/Game/Maps/L_Arena")
    except Exception:
        pass
    time.sleep(0.8)
    walls = {}
    wall_props = {}
    for a in find_actors(mcp, actor_type="/Script/Engine.StaticMeshActor"):
        try:
            lab = str(unwrap(mcp.call(TS_ACTOR, "get_label", {"actor": a}, 30)) or "").strip()
        except Exception:
            lab = ""
        if lab.startswith("Wall_"):
            t = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": a}, 30)) or {}
            walls[lab] = (t.get("location") or {}, t.get("scale") or {})
            for comp in unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": a}, 60)) or []:
                p = get_props(mcp, comp, ["StaticMesh", "bVisible", "CastShadow", "BodyInstance"])
                if "StaticMesh" in p:
                    wall_props[lab] = p
    specs = {"Wall_East": ("x", 4050.0, "y", -1.0), "Wall_West": ("x", -4050.0, "y", 1.0), "Wall_North": ("y", 4050.0, "x", -1.0), "Wall_South": ("y", -4050.0, "x", 1.0)}
    air_faces = {}
    visible_walls = []
    for name, (axis, expect, other, sign) in specs.items():
        if name not in walls:
            problems.append("L_Arena 缺空气墙代理 " + name)
            continue
        loc, sc = walls[name]
        if abs(float(loc.get(axis, 0.0)) - expect) > 1.0:
            problems.append("%s 位置 %s=%.1f 应为 %.0f" % (name, axis, float(loc.get(axis, 0.0)), expect))
        if abs(float(loc.get(other, 0.0))) > 1.0:
            problems.append("%s 偏离中线 %s=%.1f" % (name, other, float(loc.get(other, 0.0))))
        long_axis = "y" if axis == "x" else "x"
        if float(sc.get("z", 0.0)) < 2.0 or float(sc.get(long_axis, 0.0)) < 80.0:
            problems.append("%s 尺寸不够（scale=%s）" % (name, sc))
        air_faces[name] = round(float(loc.get(axis, 0.0)) + sign * 50.0 * float(sc.get(axis, 1.0)), 2)
        p = wall_props.get(name) or {}
        if p.get("bVisible") is not False:
            visible_walls.append(name)
            problems.append("%s 空气墙网格仍可见（bVisible=%s），应只保留碰撞" % (name, p.get("bVisible")))
        if p.get("CastShadow") is not False:
            problems.append("%s CastShadow 应为 false（现为 %s）" % (name, p.get("CastShadow")))
        if ((p.get("BodyInstance") or {}).get("collisionEnabled")) != "QueryAndPhysics":
            problems.append("%s 碰撞被关闭（collisionEnabled=%s）" % (name, (p.get("BodyInstance") or {}).get("collisionEnabled")))
    for name, face in air_faces.items():
        if abs(abs(face) - boundary) > 1.0:
            problems.append("空气墙 %s 内表面=%.1f 与木栅线 ±%.0f 不重合" % (name, face, boundary))
    fence_metrics = None
    skin = next((a for a in find_actors(mcp) if "BP_ArenaWallSkin" in _decor_ref(a)), None)
    if not skin:
        problems.append("L_Arena 缺 BP_ArenaWallSkin，空气墙没有木栅线可对")
    else:
        comp = next((c for c in (unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": skin}, 60)) or []) if _decor_ref(c).endswith(".WallFence")), None)
        if not comp:
            problems.append("BP_ArenaWallSkin 缺 WallFence HISM")
        else:
            props = _decor_hism_props(mcp, comp)
            instances = props.get("perInstanceSMData")
            if not isinstance(instances, list):
                instances = []
            skin_transform = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": skin}, 60)) or {}
            fence_problems, fence_metrics = _fence_geometry(mcp, props, skin_transform)
            problems.extend(fence_problems)
    WS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner"
    by = _by(_infos(mcp, WS, "EventGraph"))
    clamps = [r for r, i in by.items() if _tail(i.get("type_id")) == "Clamp(Float)"]
    wired = set()
    for c in clamps:
        chain_nodes = set(_source_chain(by, c, 0))
        chain_nodes.discard(c)
        vout = ""
        vsrc = ""
        for r in sorted(chain_nodes):
            info = by.get(r) or {}
            if _tail(info.get("type_id")) != "BreakVector":
                continue
            invec, _ = _pin_src(by, r, "InVec")
            if "vector+vector" not in _tail((by.get(invec) or {}).get("type_id")):
                continue
            axis = ""
            for p in info.get("output_pins") or []:
                for x in p.get("connected_pins") or []:
                    if str((x.get("node") or {}).get("refPath", "")) in (chain_nodes | {c}):
                        axis = str(p.get("name") or "")
                        break
                if axis:
                    break
            if axis in ("X", "Y"):
                vout = axis
                vsrc = r
                break
        if not vout:
            continue
        mn_src, _ = _pin_src(by, c, "Min")
        mx_src, _ = _pin_src(by, c, "Max")
        try:
            mn_v = float(_input_value(by.get(mn_src), "Value"))
            mx_v = float(_input_value(by.get(mx_src), "Value"))
        except Exception:
            problems.append("刷怪 Clamp 的 Min/Max 不是字面量")
            continue
        if abs(mn_v + 3850.0) > 0.01 or abs(mx_v - 3850.0) > 0.01:
            problems.append("刷怪 Clamp 范围 %.0f..%.0f 应为 -3850..3850" % (mn_v, mx_v))
            continue
        tgts = []
        for p in by.get(c, {}).get("output_pins") or []:
            if p.get("name") == "ReturnValue":
                tgts = [str((x.get("node") or {}).get("refPath", "")) for x in p.get("connected_pins") or []]
        mv = next((t for t in tgts if _tail((by.get(t) or {}).get("type_id")) == "MakeVector"), "")
        if not mv:
            problems.append("刷怪 Clamp 没接到 MakeVector")
            continue
        sx, _ = _pin_src(by, mv, "X")
        sy, _ = _pin_src(by, mv, "Y")
        sz, _ = _pin_src(by, mv, "Z")
        if _tail((by.get(sx) or {}).get("type_id")) != "Clamp(Float)" or _tail((by.get(sy) or {}).get("type_id")) != "Clamp(Float)" or _tail((by.get(sz) or {}).get("type_id")) != "BreakVector":
            problems.append("刷怪 MakeVector 的 X/Y 不是双轴 Clamp 或 Z 不是原向量")
            continue
        mt_tgts = [str((x.get("node") or {}).get("refPath", "")) for p in by.get(mv, {}).get("output_pins") or [] if p.get("name") == "ReturnValue" for x in p.get("connected_pins") or []]
        if not any(_tail((by.get(t) or {}).get("type_id")) == "MakeTransform" for t in mt_tgts):
            problems.append("钳制后的坐标没接回 MakeTransform")
            continue
        wired.add(vout)
    if wired != {"X", "Y"}:
        problems.append("刷怪位置夹紧未覆盖 X/Y 两轴（已接=%s）" % sorted(wired))
    fence_max = (fence_metrics or {}).get("max_abs", 0.0)
    print("WALLS walls=%d visible=%d air=%s fence=±%.0f fence_max=%.2f clamp_axes=%d 问题=%d" % (len(walls), len(visible_walls), json.dumps(air_faces, ensure_ascii=False), boundary, fence_max, len(wired), len(problems)), flush=True)
    return problems


def spawn_safety_check(mcp):
    problems = []
    WS = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner"
    by = _by(_infos(mcp, WS, "EventGraph"))
    player_gl = set()
    for r, i in by.items():
        if _tail(i.get("type_id")) != "GetActorLocation":
            continue
        src, _ = _pin_src(by, r, "self")
        if _tail((by.get(src) or {}).get("type_id")) == "GetPlayerPawn":
            player_gl.add(r)
    if not player_gl:
        problems.append("刷怪圆心没有用 GetPlayerPawn→GetActorLocation")
    center = set()
    for r, i in by.items():
        if _tail(i.get("type_id")) != "BreakVector":
            continue
        src, _ = _pin_src(by, r, "InVec")
        if src in player_gl:
            center.add(r)
    if len(center) < 2:
        problems.append("刷怪圆心 X/Y 没有都取玩家位置（找到 %d 个 BreakVector）" % len(center))
    else:
        for r in center:
            fed_mv = False
            for p in (by.get(r) or {}).get("output_pins") or []:
                for x in p.get("connected_pins") or []:
                    tgt = by.get(str((x.get("node") or {}).get("refPath", ""))) or {}
                    if _tail(tgt.get("type_id")) == "MakeVector":
                        fed_mv = True
            if not fed_mv:
                problems.append("%s 没有接到圆心 MakeVector" % r.rsplit(".", 1)[-1])
    sels = [r for r, i in by.items() if _tail(i.get("type_id")) == "SelectFloat"]
    lits = set()
    for r, i in by.items():
        if _tail(i.get("type_id")) == "MakeLiteralFloat":
            try:
                lits.add(round(float(_input_value(i, "Value")), 1))
            except Exception:
                pass
    if len(sels) < 4 or 7700.0 not in lits or -7700.0 not in lits:
        problems.append("围墙内反射逻辑不全（SelectFloat=%d，字面量含 7700/-7700=%s/%s）" % (len(sels), 7700.0 in lits, -7700.0 in lits))
    clamps = [r for r, i in by.items() if _tail(i.get("type_id")) == "Clamp(Float)"]
    if len(clamps) < 2:
        problems.append("围墙夹紧 Clamp 缺失")
    elif sum(1 for c in clamps if _tail((by.get(_pin_src(by, c, "Value")[0]) or {}).get("type_id")) == "SelectFloat") < 2:
        problems.append("围墙反射 SelectFloat 没有接到 Clamp.Value（坐标没先反射再夹紧）")
    print("SPAWN_SAFETY center=Player reflect=%s clamp=%s 问题=%d" % (len(sels) >= 4, len(clamps) >= 2, len(problems)), flush=True)
    return problems


def speed_check(mcp):
    problems = []
    from formal_defaults import FORMAL_CFG, CFG_CDO
    table = float(FORMAL_CFG.get("PlayerMoveSpeed", 0.0))
    upgrade = float(FORMAL_CFG.get("UpgradeMoveSpeedAdd", 0.0))
    got = get_props(mcp, {"refPath": CFG_CDO}, ["PlayerMoveSpeed", "UpgradeMoveSpeedAdd"])
    cdo = float(got.get("PlayerMoveSpeed", 0.0))
    up = float(got.get("UpgradeMoveSpeedAdd", 0.0))
    if abs(table - 500.0) > 0.01:
        problems.append("formal_defaults.PlayerMoveSpeed=%.1f 应为 500" % table)
    if abs(cdo - 500.0) > 0.01:
        problems.append("BP_GameConfig CDO PlayerMoveSpeed=%.1f 应为 500" % cdo)
    if abs(cdo - table) > 0.01:
        problems.append("配置 %.1f 与校验表 %.1f 不一致" % (cdo, table))
    if abs(upgrade - 20.0) > 0.01 or abs(up - 20.0) > 0.01:
        problems.append("升级移速增量应为 20（#112 模型；表=%.1f 配置=%.1f）" % (upgrade, up))
    print("SPEED 配置=%.0f 校验表=%.0f 升级增量=%.0f 问题=%d" % (cdo, table, up, len(problems)), flush=True)
    return problems


def _decor_ref(value):
    if isinstance(value, dict):
        return str(value.get("refPath") or "")
    return str(value or "")


def _decor_instance_pos(instance):
    w = ((instance or {}).get("transform") or {}).get("wPlane") or {}
    return float(w.get("x", 0.0)), float(w.get("y", 0.0)), float(w.get("z", 0.0))


def _decor_hism_props(mcp, comp):
    return get_props(mcp, comp, ["staticMesh", "castShadow", "perInstanceSMData", "bVisible", "bodyInstance", "componentTags", "relativeLocation"])


def _decor_lit_mesh(mcp, mesh_path, problems, label, prefix):
    slots = unwrap(mcp.call(TS_STATICMESH, "get_material_slots", {"mesh": {"refPath": mesh_path}}, 60)) or []
    if not slots:
        problems.append("%s 网格没有材质槽：%s" % (label, mesh_path))
        return []
    mats = []
    for slot in slots:
        material = unwrap(mcp.call(TS_STATICMESH, "get_material", {"mesh": {"refPath": mesh_path}, "slot_name": slot}, 60))
        mat_path = _decor_ref(material)
        mats.append(mat_path)
        if not mat_path.startswith(prefix):
            problems.append("%s 槽 %s 材质不是 %s*：%s" % (label, slot, prefix, mat_path or "空"))
            continue
        mp = get_props(mcp, {"refPath": mat_path}, ["blendMode", "shadingModel"])
        if mp.get("shadingModel") != "MSM_DefaultLit" or mp.get("blendMode") != "BLEND_Opaque":
            problems.append("%s 槽 %s 材质 %s 不是不透明受光材质：%s" % (label, slot, mat_path, mp))
    return mats


def decor_check(mcp):
    import time

    problems = []
    try:
        if not str(current_level(mcp) or "").endswith("/L_Arena"):
            load_level(mcp, "/Game/Game/Maps/L_Arena")
    except Exception as exc:
        problems.append("载入 L_Arena 失败（读不到不兜底）：%s" % str(exc)[:120])
    time.sleep(0.8)
    actors = find_actors(mcp)
    decor = next((a for a in actors if "BP_ArenaDecor" in _decor_ref(a)), None)
    skin = next((a for a in actors if "BP_ArenaWallSkin" in _decor_ref(a)), None)
    feedback = next((a for a in actors if "BP_ArenaFeedback" in _decor_ref(a)), None)
    expected = {
        "TreeDefault": ("SM_Tree_Default", 4),
        "TreePineTallB": ("SM_Tree_PineTallB", 4),
        "RockSmallA": ("SM_Rock_SmallA", 8),
        "RockSmallG": ("SM_Rock_SmallG", 8),
        "StumpRound": ("SM_Stump_Round", 12),
        "Grass": ("SM_Grass", 40),
        "FlowerRedA": ("SM_Flower_RedA", 15),
        "FlowerYellowA": ("SM_Flower_YellowA", 15),
    }
    counts = {}
    mesh_paths = []
    all_positions = []
    big_positions = []
    if not decor:
        problems.append("L_Arena 缺 BP_ArenaDecor")
    else:
        tags = unwrap(mcp.call(TS_ACTOR, "get_tags", {"actor": decor}, 60)) or []
        if any("enemy" in str(t).lower() for t in tags):
            problems.append("BP_ArenaDecor actor 带 Enemy 标签：%s" % tags)
        seed = get_props(mcp, decor, ["LayoutSeed"]).get("LayoutSeed")
        if seed != 91091:
            problems.append("BP_ArenaDecor LayoutSeed=%s 应为 91091" % seed)
        decor_transform = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": decor}, 60)) or {}
        decor_loc = decor_transform.get("location") or {}
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": decor}, 60)) or []
        for comp in comps:
            short = _decor_ref(comp).rsplit(".", 1)[-1]
            if short not in expected:
                extra = _decor_hism_props(mcp, comp)
                if isinstance(extra.get("perInstanceSMData"), list):
                    if extra.get("castShadow") is not False:
                        problems.append("BP_ArenaDecor.%s CastShadow 应为 false（现为 %s）" % (short, extra.get("castShadow")))
                    if ((extra.get("bodyInstance") or {}).get("collisionEnabled")) != "NoCollision":
                        problems.append("BP_ArenaDecor.%s CollisionEnabled 应为 NoCollision（现为 %s）" % (short, (extra.get("bodyInstance") or {}).get("collisionEnabled")))
                    if any("enemy" in str(t).lower() for t in (extra.get("componentTags") or [])):
                        problems.append("BP_ArenaDecor.%s 带 Enemy 标签" % short)
                continue
            mesh_name, want_count = expected[short]
            props = _decor_hism_props(mcp, comp)
            instances = props.get("perInstanceSMData")
            if not isinstance(instances, list):
                problems.append("BP_ArenaDecor.%s perInstanceSMData 读不到" % short)
                continue
            counts[short] = len(instances)
            if len(instances) != want_count:
                problems.append("BP_ArenaDecor.%s 实例=%d 应为 %d" % (short, len(instances), want_count))
            mesh_path = _decor_ref(props.get("staticMesh"))
            mesh_paths.append(mesh_path)
            if not mesh_path.endswith("/" + mesh_name + "." + mesh_name):
                problems.append("BP_ArenaDecor.%s StaticMesh=%s 应为 /Game/Game/Art/Env/%s" % (short, mesh_path, mesh_name))
            else:
                _decor_lit_mesh(mcp, mesh_path, problems, "BP_ArenaDecor." + short, "/Game/Game/Art/Env/M_Kenney_")
            if props.get("castShadow") is not False:
                problems.append("BP_ArenaDecor.%s CastShadow 应为 false（现为 %s）" % (short, props.get("castShadow")))
            if props.get("bVisible") is not True:
                problems.append("BP_ArenaDecor.%s 不可见（bVisible=%s）" % (short, props.get("bVisible")))
            collision = ((props.get("bodyInstance") or {}).get("collisionEnabled"))
            if collision != "NoCollision":
                problems.append("BP_ArenaDecor.%s CollisionEnabled=%s 应为 NoCollision" % (short, collision))
            ctags = props.get("componentTags") or []
            if any("enemy" in str(t).lower() for t in ctags):
                problems.append("BP_ArenaDecor.%s 带 Enemy 标签：%s" % (short, ctags))
            rel_loc = props.get("relativeLocation") or {}
            offset_x = float(decor_loc.get("x", 0.0)) + float(rel_loc.get("x", 0.0))
            offset_y = float(decor_loc.get("y", 0.0)) + float(rel_loc.get("y", 0.0))
            offset_z = float(decor_loc.get("z", 0.0)) + float(rel_loc.get("z", 0.0))
            positions = [(x + offset_x, y + offset_y, z + offset_z) for x, y, z in (_decor_instance_pos(row) for row in instances)]
            all_positions.extend(positions)
            if short in ("TreeDefault", "TreePineTallB", "RockSmallA", "RockSmallG", "StumpRound"):
                big_positions.extend(positions)
        missing = [name for name in expected if name not in counts]
        if missing:
            problems.append("BP_ArenaDecor 缺 HISM 组件：%s" % missing)
        if len(set(mesh_paths)) != 8:
            problems.append("BP_ArenaDecor 网格种类=%d 应为 8（%s）" % (len(set(mesh_paths)), sorted(set(mesh_paths))))
        if len(all_positions) != 106:
            problems.append("BP_ArenaDecor HISM 实例总数=%d 应为 106" % len(all_positions))
        min_radius = min((math.hypot(x, y) for x, y, _ in all_positions), default=-1.0)
        if all_positions and min_radius < 300.0:
            bad = [(round(x, 1), round(y, 1), round(math.hypot(x, y), 1)) for x, y, _ in all_positions if math.hypot(x, y) < 300.0]
            problems.append("装饰进入出生点 300 半径：%s" % bad[:6])
        max_xy = max((max(abs(x), abs(y)) for x, y, _ in all_positions), default=99999.0)
        if all_positions and max_xy > 4000.0:
            problems.append("装饰超出围墙 ±4000：max|xy|=%.1f" % max_xy)
    big_min = 999999.0
    big_nn_min = 999999.0
    big_nn_max = 0.0
    if len(big_positions) >= 2:
        nearest = []
        for i, p in enumerate(big_positions):
            distances = []
            for j, q in enumerate(big_positions):
                if i == j:
                    continue
                d = math.hypot(p[0] - q[0], p[1] - q[1])
                distances.append(d)
                if j > i:
                    big_min = min(big_min, d)
            nearest.append(min(distances))
        big_nn_min = min(nearest)
        big_nn_max = max(nearest)
        if big_min < 800.0:
            problems.append("大件两两最近距=%.1f < 800（最近邻区间 %.1f–%.1f）" % (big_min, big_nn_min, big_nn_max))
        if big_nn_max > 1500.0 or big_nn_min < 800.0:
            problems.append("大件最近邻距范围 %.1f–%.1f 不在 800–1500" % (big_nn_min, big_nn_max))
    else:
        problems.append("大件实例读取不足（%d）" % len(big_positions))

    wall_instances = 0
    wall_sides = {"north": 0, "south": 0, "east": 0, "west": 0}
    if not skin:
        problems.append("L_Arena 缺 BP_ArenaWallSkin")
    else:
        tags = unwrap(mcp.call(TS_ACTOR, "get_tags", {"actor": skin}, 60)) or []
        if any("enemy" in str(t).lower() for t in tags):
            problems.append("BP_ArenaWallSkin actor 带 Enemy 标签：%s" % tags)
        comp = next((c for c in (unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": skin}, 60)) or []) if _decor_ref(c).endswith(".WallFence")), None)
        if not comp:
            problems.append("BP_ArenaWallSkin 缺 WallFence HISM")
        else:
            props = _decor_hism_props(mcp, comp)
            skin_transform = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": skin}, 60)) or {}
            instances = props.get("perInstanceSMData")
            if not isinstance(instances, list):
                problems.append("BP_ArenaWallSkin.WallFence perInstanceSMData 读不到")
                instances = []
            wall_instances = len(instances)
            if wall_instances != 160:
                problems.append("BP_ArenaWallSkin 段数=%d 应为 160（四面各 40）" % wall_instances)
            mesh_path = _decor_ref(props.get("staticMesh"))
            if not mesh_path.endswith("/SM_Fence_Simple.SM_Fence_Simple"):
                problems.append("BP_ArenaWallSkin StaticMesh=%s 应为 SM_Fence_Simple" % mesh_path)
            else:
                _decor_lit_mesh(mcp, mesh_path, problems, "BP_ArenaWallSkin", "/Game/Game/Art/Env/M_Kenney_")
            if props.get("castShadow") is not False:
                problems.append("BP_ArenaWallSkin CastShadow 应为 false（现为 %s）" % props.get("castShadow"))
            if props.get("bVisible") is not True:
                problems.append("BP_ArenaWallSkin 不可见（bVisible=%s）" % props.get("bVisible"))
            collision = ((props.get("bodyInstance") or {}).get("collisionEnabled"))
            if collision != "NoCollision":
                problems.append("BP_ArenaWallSkin CollisionEnabled=%s 应为 NoCollision" % collision)
            if any("enemy" in str(t).lower() for t in (props.get("componentTags") or [])):
                problems.append("BP_ArenaWallSkin 带 Enemy 标签：%s" % (props.get("componentTags") or []))
            fence_problems, fence_metrics = _fence_geometry(mcp, props, skin_transform)
            if fence_metrics is None:
                problems.extend(fence_problems)
            else:
                wall_sides = dict(fence_metrics["sides"])
            if any(count != 40 for count in wall_sides.values()):
                problems.append("BP_ArenaWallSkin 四面段数不是各 40：%s" % wall_sides)
    wall_proxies = 0
    for actor in actors:
        try:
            lab = str(unwrap(mcp.call(TS_ACTOR, "get_label", {"actor": actor}, 30)) or "").strip()
        except Exception:
            lab = ""
        if lab.startswith("Wall_"):
            wall_proxies += 1
    if wall_proxies < 4:
        problems.append("四面碰撞代理 Wall_East/West/North/South 读取数=%d，应 4" % wall_proxies)

    cam = {"refPath": "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter_C:CameraBoom_GEN_VARIABLE"}
    cp = get_props(mcp, cam, ["relativeRotation", "targetArmLength", "bEnableCameraLag", "CameraLagSpeed", "CameraLagMaxDistance"])
    pitch = float((cp.get("relativeRotation") or {}).get("pitch", 0.0))
    if not (-76.0 <= pitch <= -74.0):
        problems.append("CameraBoom pitch=%.1f 不在 -75±1" % pitch)
    if abs(float(cp.get("targetArmLength", 0.0)) - 800.0) > 1.0:
        problems.append("CameraBoom targetArmLength=%s 应为 800" % cp.get("targetArmLength"))
    if cp.get("bEnableCameraLag") is not True:
        problems.append("CameraBoom bEnableCameraLag 应为 true（现为 %s）" % cp.get("bEnableCameraLag"))
    if not (7.5 <= float(cp.get("CameraLagSpeed", 0.0)) <= 8.5):
        problems.append("CameraBoom CameraLagSpeed=%s 应约 8" % cp.get("CameraLagSpeed"))
    if not (140.0 <= float(cp.get("CameraLagMaxDistance", 0.0)) <= 160.0):
        problems.append("CameraBoom CameraLagMaxDistance=%s 应约 150" % cp.get("CameraLagMaxDistance"))

    fp = {}
    if not feedback:
        problems.append("L_Arena 缺 BP_ArenaFeedback")
    else:
        fp = get_props(mcp, feedback, ["LookaheadMax", "LookaheadRampSpeed", "MaxLeanDegrees", "DustInterval", "DustLifetime", "MoveThreshold"])
        try:
            if abs(float(fp.get("LookaheadMax", 0.0)) - 100.0) > 0.1:
                problems.append("反馈 LookaheadMax=%s 应为 100" % fp.get("LookaheadMax"))
            if not (2.0 <= float(fp.get("MaxLeanDegrees", 0.0)) <= 4.0):
                problems.append("反馈 MaxLeanDegrees=%s 应在 2–4（给既有摆动留出余量，实测总前倾≤8）" % fp.get("MaxLeanDegrees"))
            if abs(float(fp.get("DustInterval", 0.0)) - 0.25) > 0.01:
                problems.append("反馈 DustInterval=%s 应为 0.25" % fp.get("DustInterval"))
            if abs(float(fp.get("DustLifetime", 0.0)) - 0.4) > 0.01:
                problems.append("反馈 DustLifetime=%s 应为 0.4" % fp.get("DustLifetime"))
            if float(fp.get("LookaheadRampSpeed", 0.0)) <= 0.0:
                problems.append("反馈 LookaheadRampSpeed 应为正")
        except Exception as exc:
            problems.append("反馈参数读取异常：%s" % str(exc)[:100])
        tags = unwrap(mcp.call(TS_ACTOR, "get_tags", {"actor": feedback}, 60)) or []
        if any("enemy" in str(t).lower() for t in tags):
            problems.append("BP_ArenaFeedback actor 带 Enemy 标签：%s" % tags)
        rings = [c for c in (unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": feedback}, 60)) or []) if ".DustRing" in _decor_ref(c)]
        if len(rings) != 4:
            problems.append("BP_ArenaFeedback 尘圈池组件=%d 应为 4" % len(rings))
        for ring in rings:
            rp = get_props(mcp, ring, ["castShadow", "bodyInstance", "componentTags"])
            short = _decor_ref(ring).rsplit(".", 1)[-1]
            if rp.get("castShadow") is not False:
                problems.append("%s CastShadow 应为 false" % short)
            if ((rp.get("bodyInstance") or {}).get("collisionEnabled")) != "NoCollision":
                problems.append("%s CollisionEnabled 应为 NoCollision" % short)
            if any("enemy" in str(t).lower() for t in (rp.get("componentTags") or [])):
                problems.append("%s 带 Enemy 标签" % short)

    dust_mat = "/Game/Game/Art/Env/M_DustRing.M_DustRing"
    dmp = get_props(mcp, {"refPath": dust_mat}, ["blendMode", "shadingModel", "twoSided", "materialDomain"])
    if dmp.get("blendMode") != "BLEND_Translucent" or dmp.get("shadingModel") != "MSM_Unlit":
        problems.append("M_DustRing 应为 Translucent/Unlit：%s" % dmp)
    if dmp.get("twoSided") is not True:
        problems.append("M_DustRing twoSided 应为 true")
    try:
        mts = "editor_toolset.toolsets.material.MaterialTools"
        for prop in ("MP_EmissiveColor", "MP_Opacity"):
            src = unwrap(mcp.call(mts, "get_property_input", {"material": {"refPath": dust_mat}, "material_property": prop}, 60)) or {}
            if not _decor_ref((src or {}).get("expression")):
                problems.append("M_DustRing %s 未连接" % prop)
        exprs = unwrap(mcp.call(mts, "get_expressions", {"material_or_function": {"refPath": dust_mat}}, 60)) or []
        opacity_param = None
        for expr in exprs:
            if "ScalarParameter" in _decor_ref(expr):
                ep = get_props(mcp, expr, ["parameterName", "defaultValue"])
                if ep.get("parameterName") == "Opacity":
                    opacity_param = ep
        if not opacity_param:
            problems.append("M_DustRing 缺名为 Opacity 的 ScalarParameter")
        elif not (0.2 <= float(opacity_param.get("defaultValue", 0.0)) <= 0.8):
            problems.append("M_DustRing Opacity 默认值=%s 不在 0.2–0.8" % opacity_param.get("defaultValue"))
    except Exception as exc:
        problems.append("M_DustRing 材质图读取异常：%s" % str(exc)[:120])
    try:
        tris = unwrap(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": "/Game/Game/Art/Env/SM_DustRing.SM_DustRing"}}, 60))
        if not isinstance(tris, (int, float)) or tris <= 0:
            problems.append("SM_DustRing 网格三角面读取异常：%s" % tris)
    except Exception as exc:
        problems.append("SM_DustRing 网格读取异常：%s" % str(exc)[:120])

    print("DECOR instances=%d meshes=%d counts=%s min_radius=%.1f big_min=%.1f big_nn=%.1f-%.1f wall_segments=%d wall_sides=%s wall_proxies=%d camera_pitch=%.1f arm=%.0f lag=%s speed=%s maxlag=%s lookahead=%s lean=%s dust=%s/%s 问题=%d" % (
        len(all_positions), len(set(mesh_paths)), json.dumps(counts, ensure_ascii=False), min((math.hypot(x, y) for x, y, _ in all_positions), default=-1.0),
        big_min, big_nn_min, big_nn_max, wall_instances, json.dumps(wall_sides, ensure_ascii=False), wall_proxies, pitch, float(cp.get("targetArmLength", 0.0)),
        cp.get("bEnableCameraLag"), cp.get("CameraLagSpeed"), cp.get("CameraLagMaxDistance"), fp.get("LookaheadMax"), fp.get("MaxLeanDegrees"),
        fp.get("DustInterval"), fp.get("DustLifetime"), len(problems)), flush=True)
    return problems


def combat_gate_check(mcp):
    problems = []
    run_h = (ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishRunLibrary.h").read_text(encoding="utf-8")
    run_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    weapon_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp").read_text(encoding="utf-8")
    library_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
    ENEMY_BP = "/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase"

    def block(text, marker):
        start = text.find(marker)
        if start < 0:
            return ""
        brace = text.find("{", start)
        if brace < 0:
            return ""
        depth = 0
        for idx in range(brace, len(text)):
            if text[idx] == "{":
                depth += 1
            elif text[idx] == "}":
                depth -= 1
                if depth == 0:
                    return text[brace:idx + 1]
        return ""

    def flat(text):
        return re.sub(r"\s+", " ", text).strip()

    header_flat = flat(run_h)
    if "UFUNCTION(BlueprintPure" not in run_h or "static bool IsCombatBlocked(UObject* WorldContextObject)" not in header_flat:
        problems.append("BigFishRunLibrary.h 缺 BlueprintPure 公共入口 IsCombatBlocked(WorldContextObject)")

    gate_body = block(run_cpp, "bool UBigFishRunLibrary::IsCombatBlocked(")
    gate_flat = flat(gate_body)
    if not gate_body:
        problems.append("BigFishRunLibrary.cpp 缺 IsCombatBlocked 实现")
    else:
        if "return !bRunActive || bManualPaused || bLevelUpOpen || bRunEnded || GateMode != 0;" not in gate_flat:
            problems.append("IsCombatBlocked 未同时用 bRunActive/bManualPaused/bLevelUpOpen/bRunEnded/GateMode 判定（统一状态源不完整）")
        for field in ("bRunActive", "bManualPaused", "bLevelUpOpen", "bRunEnded"):
            if 'ReadActorBool(GameMode, TEXT("%s"), %s)' % (field, field) not in gate_flat:
                problems.append("IsCombatBlocked 未从 GameMode 读取 %s" % field)
        if 'ReadActorInt(GameMode, TEXT("GateMode"), GateMode)' not in gate_flat:
            problems.append("IsCombatBlocked 未从 GameMode 读取 GateMode")
        if "if (!GameMode) { return true; }" not in gate_flat:
            problems.append("IsCombatBlocked 无 GameMode 时未返回 true")

    enemy_tick = block(run_cpp, "void UBigFishRunLibrary::TickEnemy(")
    if "if (IsCombatBlocked(Enemy)) { return; }" not in flat(enemy_tick):
        problems.append("TickEnemy 开头缺 IsCombatBlocked(Enemy) 早退")

    blade_tick = block(weapon_cpp, "void AWeaponBase::Tick(")
    contact = block(weapon_cpp, "void AWeaponBase::ApplyContact(")
    if "if (UBigFishRunLibrary::IsCombatBlocked(this)) { return; }" not in flat(blade_tick):
        problems.append("AWeaponBase::Tick 缺 IsCombatBlocked 早退（环刃仍会转/接触）")
    if "UBigFishRunLibrary::IsCombatBlocked(this)" not in contact or "return;" not in contact:
        problems.append("AWeaponBase::ApplyContact 缺 IsCombatBlocked 守卫")

    shockwave = block(library_cpp, "bool UBigFishWeaponLibrary::TryFireShockwave(")
    split = block(library_cpp, "int32 UBigFishWeaponLibrary::SpawnSplitMissiles(")
    if "IsCombatBlocked(Pawn)" not in shockwave or "return false;" not in shockwave:
        problems.append("TryFireShockwave 缺 IsCombatBlocked 守卫")
    if "IsCombatBlocked(Source)" not in split or "return 0;" not in split:
        problems.append("SpawnSplitMissiles 缺 IsCombatBlocked 守卫")

    def entry_guard(bp, graph):
        by = _by(_infos(mcp, bp, graph))
        if not by:
            return ["%s:%s 读不到节点" % (bp.rsplit(".", 1)[-1], graph)]
        entry = next((r for r, i in by.items() if _tail(i.get("type_id")) == graph), "")
        if not entry:
            return ["%s:%s 找不到函数入口" % (bp.rsplit(".", 1)[-1], graph)]
        exec_outputs = []
        for pin in (by.get(entry) or {}).get("output_pins") or []:
            if str(pin.get("type_id") or "") in ("执行", "Exec") and (pin.get("connected_pins") or []):
                exec_outputs.append(pin)
        then_pins = [p for p in exec_outputs if p.get("name") == "then"]
        then_refs = [str((c.get("node") or {}).get("refPath", "")) for p in then_pins for c in (p.get("connected_pins") or [])]
        if len(then_refs) != 1:
            return ["%s 入口没有唯一 then 后继（实际 %d 条）" % (graph, len(then_refs))]
        branch_ref = then_refs[0]
        branch = by.get(branch_ref) or {}
        if _tail(branch.get("type_id")) != "Branch":
            return ["%s 入口第一个执行节点不是 Branch（实际 %s）" % (graph, _tail(branch.get("type_id")))]
        cond_ref, _ = _pin_src(by, branch_ref, "Condition")
        cond_type = _tail((by.get(cond_ref) or {}).get("type_id"))
        if cond_type != "IsCombatBlocked":
            return ["%s 入口 Branch.Condition 不是 IsCombatBlocked（实际 %s）" % (graph, cond_type or "空")]
        then_children = [str((c.get("node") or {}).get("refPath", "")) for p in branch.get("output_pins") or [] if p.get("name") == "then" for c in (p.get("connected_pins") or [])]
        else_children = [str((c.get("node") or {}).get("refPath", "")) for p in branch.get("output_pins") or [] if p.get("name") == "else" for c in (p.get("connected_pins") or [])]
        if then_children:
            return ["%s 的 IsCombatBlocked 为真后仍有后继，未提前返回" % graph]
        if not else_children:
            return ["%s 的 IsCombatBlocked 为假后没有原执行链" % graph]
        other_exec = [p.get("name") for p in exec_outputs if p.get("name") != "then"]
        if other_exec:
            return ["%s 入口除 then 外还有执行输出 %s，可绕过门控" % (graph, other_exec)]
        return []

    for bp, graph, title in (
        (PLAYER_BP, "FireOpeningShot", "玩家开火"),
        (ENEMY_BP, "TakeHit", "敌人受击"),
    ):
        for issue in entry_guard(bp, graph):
            problems.append("%s 入口门控：%s" % (title, issue))

    print("COMBAT_GATE pure=%s state=%s enemy=%s blade=%s contact=%s shock=%s split=%s Player=%s Enemy=%s 问题=%d" % (
        "static bool IsCombatBlocked(UObject* WorldContextObject)" in header_flat,
        gate_body and "return !bRunActive || bManualPaused || bLevelUpOpen || bRunEnded || GateMode != 0;" in gate_flat,
        bool(enemy_tick) and "IsCombatBlocked(Enemy)" in enemy_tick,
        bool(blade_tick) and "IsCombatBlocked(this)" in blade_tick,
        bool(contact) and "IsCombatBlocked(this)" in contact,
        bool(shockwave) and "IsCombatBlocked(Pawn)" in shockwave,
        bool(split) and "IsCombatBlocked(Source)" in split,
        not entry_guard(PLAYER_BP, "FireOpeningShot"),
        not entry_guard(ENEMY_BP, "TakeHit"),
        len(problems),
    ), flush=True)
    return problems


R5C_BASE_FIELDS = (
    "PlayerMaxHealth",
    "EnemyContactDamage",
    "PlayerHurtInvuln",
    "PlayerFireInterval",
    "OpeningProjectileDamage",
    "OpeningProjectileSpeed",
    "OpeningProjectileRange",
    "EnemyNormalHealth",
    "EnemyNormalMoveSpeed",
    "EnemyFastHealth",
    "EnemyFastMoveSpeed",
    "EnemyHeavyHealth",
    "EnemyHeavyMoveSpeed",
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
)
R5C_PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
R5C_PROJECTILE_BP = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile"
R5W_ROOT = "/Game/Game/Weapons"
R5W_RETIRED_NAMES = ("SM_Scythe", "SM_Bullet", "M_Scythe", "M_Bullet", "T_Scythe_BaseColor", "T_Bullet_BaseColor")
R5W_RETIRED = tuple(R5W_ROOT + "/" + name for name in R5W_RETIRED_NAMES)
R5C_ENEMY_PROJECTILE_BP = "/Game/Game/Weapons/BP_EnemyProjectile.BP_EnemyProjectile"
R5W_SCYTHE_MESH = R5W_ROOT + "/SM_WhaleTailBlade.SM_WhaleTailBlade"
R5W_BULLET_MESH = R5W_ROOT + "/SM_WhaleProjectile.SM_WhaleProjectile"
R5W_SCYTHE_MAT = R5W_ROOT + "/M_WhaleTailBlade.M_WhaleTailBlade"
R5W_BULLET_MAT = R5W_ROOT + "/M_WhaleProjectile.M_WhaleProjectile"
R5W_SCYTHE_TEX = R5W_ROOT + "/T_WhaleTailBlade_BaseColor.T_WhaleTailBlade_BaseColor"
R5W_BULLET_TEX = R5W_ROOT + "/T_WhaleProjectile_BaseColor.T_WhaleProjectile_BaseColor"
R5W_SCYTHE_EMISSIVE = R5W_ROOT + "/T_WhaleTailBlade_Emissive.T_WhaleTailBlade_Emissive"
R5W_BULLET_EMISSIVE = R5W_ROOT + "/T_WhaleProjectile_Emissive.T_WhaleProjectile_Emissive"
R5W_MESH_SPECS = {
    R5W_SCYTHE_MESH: {"triangles": 3828, "min": (-79.5, -46.07, -7.39), "max": (88.0, 46.07, 7.39)},
    R5W_BULLET_MESH: {"triangles": 3928, "min": (-30.0, -7.42, -7.8), "max": (32.0, 7.42, 7.8)},
}
R5W_MAT_SPECS = {
    R5W_SCYTHE_MAT: {"base": R5W_SCYTHE_TEX, "emissive": R5W_SCYTHE_EMISSIVE, "roughness": 0.34, "metallic": 0.10, "emissive_strength": 1.5},
    R5W_BULLET_MAT: {"base": R5W_BULLET_TEX, "emissive": R5W_BULLET_EMISSIVE, "roughness": 0.30, "metallic": 0.05, "emissive_strength": 1.3},
}
TS_MATERIAL = "editor_toolset.toolsets.material.MaterialTools"
TS_TEXTURE = "editor_toolset.toolsets.texture.TextureTools"


def _r5w_package(ref):
    return str(ref).split(".", 1)[0]


def _r5w_material_check(mcp, mesh_ref, mat_ref, spec, problems, kind):
    pkg = _r5w_package(mesh_ref)
    if not truthy_asset(mcp, pkg):
        problems.append("%s 静态网格不存在：%s" % (kind, mesh_ref))
        return 0
    slots = unwrap(mcp.call(TS_STATICMESH, "get_material_slots", {"mesh": {"refPath": mesh_ref}}, 60)) or []
    slots = [str(s) for s in slots]
    if not slots:
        problems.append("%s 材料槽为空" % kind)
        return 0
    textures = []
    for slot in slots:
        got = unwrap(mcp.call(TS_STATICMESH, "get_material", {"mesh": {"refPath": mesh_ref}, "slot_name": slot}, 60)) or {}
        got_path = ref_path(got)
        if not got_path or got_path == "None":
            problems.append("%s 材料槽 %s 未分配材质" % (kind, slot))
            continue
        if got_path != mat_ref:
            problems.append("%s 材料槽 %s 指向 %s，应为 %s" % (kind, slot, got_path, mat_ref))
        if "WorldGridMaterial" in got_path or "/Engine/BasicShapes/" in got_path:
            problems.append("%s 材料槽 %s 仍是占位材质 %s" % (kind, slot, got_path))
        exprs = unwrap(mcp.call(TS_MATERIAL, "get_expressions", {"material_or_function": {"refPath": got_path}}, 60)) or []
        classes = {}
        tex_by_expr = {}
        r_by_expr = {}
        for e in exprs:
            ep = ref_path(e)
            try:
                raw_cls = unwrap(mcp.call(TS_OBJECT, "get_class", {"instance": {"refPath": ep}}, 60))
                cls = ref_path(raw_cls) if isinstance(raw_cls, dict) else str(raw_cls)
                cls = cls.rsplit("/", 1)[-1].rsplit(".", 1)[-1]
            except McpError:
                cls = ""
            if cls.startswith("MaterialExpression"):
                cls = cls[len("MaterialExpression"):]
            classes[ep] = cls
            if "TextureSample" in cls:
                tref = ref_path(get_props(mcp, {"refPath": ep}, ["texture"]).get("texture"))
                if tref and tref != "None":
                    tex_by_expr[ep] = _r5w_package(tref)
                    textures.append(tref)
            elif cls == "Constant":
                rv = get_props(mcp, {"refPath": ep}, ["r"]).get("r")
                if isinstance(rv, (int, float)):
                    r_by_expr[ep] = float(rv)
        base_input = unwrap(mcp.call(TS_MATERIAL, "get_property_input", {"material": {"refPath": got_path}, "material_property": "MP_BaseColor"}, 60)) or {}
        base_src = ref_path(base_input.get("expression"))
        if "TextureSample" not in classes.get(base_src, "") or tex_by_expr.get(base_src) != _r5w_package(spec["base"]):
            problems.append("%s 材质 %s 的 BaseColor 未直接接基色 TextureSample %s（读到 %s）" % (kind, got_path, spec["base"], base_src or "空"))
        em_input = unwrap(mcp.call(TS_MATERIAL, "get_property_input", {"material": {"refPath": got_path}, "material_property": "MP_EmissiveColor"}, 60)) or {}
        em_src = ref_path(em_input.get("expression"))
        upstream = set()
        todo = [em_src] if em_src else []
        while todo:
            cur = todo.pop()
            if not cur or cur in upstream:
                continue
            upstream.add(cur)
            rows = unwrap(mcp.call(TS_MATERIAL, "get_expression_inputs", {"material_or_function": {"refPath": got_path}, "expression": {"refPath": cur}}, 60)) or []
            for row in rows:
                if isinstance(row, dict):
                    nxt = ref_path(row.get("expression"))
                    if nxt and nxt != "None":
                        todo.append(nxt)
        if not any("TextureSample" in classes.get(r, "") and tex_by_expr.get(r) == _r5w_package(spec["emissive"]) for r in upstream):
            problems.append("%s 材质 %s 的 EmissiveColor 上游没有采样 %s（源=%s）" % (kind, got_path, spec["emissive"], em_src or "空"))
        consts = [r_by_expr[r] for r in upstream if r in r_by_expr]
        if not any(abs(v - spec["emissive_strength"]) <= 0.02 for v in consts):
            problems.append("%s 材质 %s 的自发光强度常量不是 %.2f（读到 %s）" % (kind, got_path, spec["emissive_strength"], consts))
        for prop, key in (("MP_Roughness", "roughness"), ("MP_Metallic", "metallic")):
            pin = unwrap(mcp.call(TS_MATERIAL, "get_property_input", {"material": {"refPath": got_path}, "material_property": prop}, 60)) or {}
            src = ref_path(pin.get("expression"))
            val = r_by_expr.get(src)
            if classes.get(src) != "Constant" or val is None or abs(val - spec[key]) > 0.02:
                problems.append("%s 材质 %s 的 %s 不是 Constant %.2f（读到 %s）" % (kind, got_path, prop, spec[key], val))
    for key in ("base", "emissive"):
        tex_ref = spec[key]
        tex_pkg = _r5w_package(tex_ref)
        if tex_pkg not in [_r5w_package(t) for t in textures]:
            problems.append("%s 材质没有采样贴图 %s（采样到 %s）" % (kind, tex_ref, textures))
        if not truthy_asset(mcp, tex_pkg):
            problems.append("%s 贴图不存在：%s" % (kind, tex_ref))
        else:
            cls = unwrap(mcp.call(TS_ASSET, "get_asset_class", {"asset_path": tex_ref}, 60))
            size = unwrap(mcp.call(TS_TEXTURE, "get_size", {"texture": {"refPath": tex_ref}}, 60)) or {}
            if str(cls) != "Texture2D":
                problems.append("%s 贴图 %s 类型是 %s" % (kind, tex_ref, cls))
            if int(size.get("x") or 0) != 1024 or int(size.get("y") or 0) != 1024:
                problems.append("%s 贴图 %s 尺寸不是 1024x1024：%s" % (kind, tex_ref, size))
    deps = unwrap(mcp.call(TS_ASSET, "get_dependencies", {"asset_path": pkg}, 60)) or []
    deps = [str(d) for d in deps]
    if any("/Engine/BasicShapes/" in d for d in deps):
        problems.append("%s 仍依赖 BasicShapes 占位：%s" % (kind, [d for d in deps if "/Engine/BasicShapes/" in d]))
    if any("WorldGridMaterial" in d for d in deps):
        problems.append("%s 仍依赖默认占位材质 WorldGridMaterial" % kind)
    if not any(d == _r5w_package(mat_ref) for d in deps):
        problems.append("%s 没有依赖正式材质 %s（依赖=%s）" % (kind, _r5w_package(mat_ref), deps))
    return sum(1 for key in ("base", "emissive") if _r5w_package(spec[key]) in [_r5w_package(t) for t in textures])


def truthy_asset(mcp, package_path):
    try:
        return bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": package_path}, 60)))
    except McpError:
        return False


def _r5w_mesh_bounds(mcp, mesh_ref):
    if not truthy_asset(mcp, _r5w_package(mesh_ref)):
        return None
    b = unwrap(mcp.call(TS_STATICMESH, "get_bounds", {"mesh": {"refPath": mesh_ref}}, 60)) or {}
    if not isinstance(b, dict) or not b.get("isValid"):
        return None
    return b


def weapon_models_check(mcp):
    problems = []
    textures = 0
    slots_ok = 0
    for kind, mesh_ref, mat_ref in (
        ("鲸尾刃", R5W_SCYTHE_MESH, R5W_SCYTHE_MAT),
        ("鲸鱼弹", R5W_BULLET_MESH, R5W_BULLET_MAT),
    ):
        spec = R5W_MESH_SPECS[mesh_ref]
        n = _r5w_material_check(mcp, mesh_ref, mat_ref, R5W_MAT_SPECS[mat_ref], problems, kind)
        textures += n
        if n == 2:
            slots_ok += 1
        if not truthy_asset(mcp, _r5w_package(mesh_ref)):
            continue
        tris = unwrap(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": {"refPath": mesh_ref}}, 60))
        if not isinstance(tris, (int, float)) or float(tris) <= 0:
            problems.append("%s 静态网格三角面数非正：%s" % (kind, tris))
        elif int(round(float(tris))) != int(spec["triangles"]):
            problems.append("%s 静态网格三角面 %s，应为候选 %d" % (kind, tris, spec["triangles"]))
        b = _r5w_mesh_bounds(mcp, mesh_ref)
        if b is None:
            problems.append("%s 静态网格包围盒无效" % kind)
            continue
        lo, hi = b.get("min") or {}, b.get("max") or {}
        dx = float(hi.get("x", 0.0)) - float(lo.get("x", 0.0))
        dy = float(hi.get("y", 0.0)) - float(lo.get("y", 0.0))
        dz = float(hi.get("z", 0.0)) - float(lo.get("z", 0.0))
        got_bounds = tuple(float(lo.get(k, 0.0)) for k in "xyz") + tuple(float(hi.get(k, 0.0)) for k in "xyz")
        want_bounds = tuple(spec["min"]) + tuple(spec["max"])
        if any(abs(a - b) > 0.25 for a, b in zip(got_bounds, want_bounds)):
            problems.append("%s 包围盒 %s 偏离候选 %s 超过 0.25cm" % (kind, got_bounds, want_bounds))
        if kind == "鲸尾刃":
            if not (110.0 <= dx <= 240.0 and 60.0 <= dy <= 140.0 and 0.0 < dz <= 32.0):
                problems.append("鲸尾刃包围盒 %.1f x %.1f x %.1f 不在预期（长 110–240、宽 60–140、厚 ≤32）" % (dx, dy, dz))
            if float(hi.get("x", 0.0)) <= abs(float(lo.get("x", 0.0))):
                problems.append("鲸尾刃朝向没有朝本地 +X（max.x=%.1f，|min.x|=%.1f）" % (float(hi.get("x", 0.0)), abs(float(lo.get("x", 0.0)))))
        else:
            if not (30.0 <= dx <= 90.0 and dy <= 28.0 and dz <= 28.0):
                problems.append("鲸鱼弹包围盒 %.1f x %.1f x %.1f 不在预期（长 30–90、宽高 ≤28）" % (dx, dy, dz))
            if float(hi.get("x", 0.0)) <= abs(float(lo.get("x", 0.0))):
                problems.append("鲸鱼弹头没有朝本地 +X（max.x=%.1f，|min.x|=%.1f）" % (float(hi.get("x", 0.0)), abs(float(lo.get("x", 0.0)))))
            if dx < dy * 1.8 or dx < dz * 1.8:
                problems.append("鲸鱼弹不是沿 +X 的细长弹体（长 %.1f，宽 %.1f，高 %.1f）" % (dx, dy, dz))

    def cdo_ref(bp):
        cdo = unwrap(mcp.call(TS_BP, "get_default_object", {"blueprint": {"refPath": bp}}, 120))
        return cdo.get("refPath") if isinstance(cdo, dict) else str(cdo or "")

    def comp_props(bp, comp):
        cdo = cdo_ref(bp)
        if not cdo:
            return {}
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo}}, 60)) or []
        target = next((c for c in comps if ref_path(c).endswith(":" + comp)), None)
        if target is None:
            return {}
        return get_props(mcp, target, ["StaticMesh", "RelativeScale3D", "RelativeRotation", "OverrideMaterials"])

    def uniform_scale(v):
        try:
            return float(v.get("x", 0.0)), float(v.get("y", 0.0)), float(v.get("z", 0.0))
        except Exception:
            return 0.0, 0.0, 0.0

    for bp, comp, mesh_ref, kind in (
        ("/Game/Game/Weapons/BP_WeaponBase.BP_WeaponBase", "BladeMesh", R5W_SCYTHE_MESH, "鲸尾刃"),
        ("/Game/Game/Weapons/BP_OrbitBlade.BP_OrbitBlade", "BladeMesh", R5W_SCYTHE_MESH, "鲸尾刃"),
        (R5C_PROJECTILE_BP, "Body_GEN_VARIABLE", R5W_BULLET_MESH, "鲸鱼弹"),
    ):
        p = comp_props(bp, comp)
        if not p:
            problems.append("%s 组件模板读不到：%s.%s" % (kind, bp.rsplit("/", 1)[-1], comp))
            continue
        got_mesh = ref_path(p.get("StaticMesh"))
        if got_mesh != mesh_ref:
            problems.append("%s 组件模板 %s.%s 的 StaticMesh=%s，应为 %s" % (kind, bp.rsplit("/", 1)[-1], comp, got_mesh or "空", mesh_ref))
        sc = p.get("RelativeScale3D") or {}
        sx, sy, sz = uniform_scale(sc)
        if not (sx > 0 and abs(sx - sy) <= 1e-3 and abs(sx - sz) <= 1e-3):
            problems.append("%s 组件模板 %s.%s 缩放不是统一正比例：%s" % (kind, bp.rsplit("/", 1)[-1], comp, sc))
        rot = p.get("RelativeRotation") or {}
        if any(abs(float(rot.get(k, 0.0))) > 0.01 for k in ("pitch", "yaw", "roll")):
            problems.append("%s 组件模板 %s.%s 仍带相对旋转 %s（网格必须按 +X 前向导入）" % (kind, bp.rsplit("/", 1)[-1], comp, rot))
        if p.get("OverrideMaterials"):
            problems.append("%s 组件模板 %s.%s 有材料覆盖：%s" % (kind, bp.rsplit("/", 1)[-1], comp, p.get("OverrideMaterials")))
        b = _r5w_mesh_bounds(mcp, mesh_ref)
        if b:
            dx = float((b.get("max") or {}).get("x", 0.0)) - float((b.get("min") or {}).get("x", 0.0))
            eff = dx * max(sx, 0.0)
            if kind == "鲸尾刃" and not (110.0 <= eff <= 250.0):
                problems.append("鲸尾刃组件模板有效长度 %.1fcm 超出 110–250" % eff)
            if kind == "鲸鱼弹" and not (30.0 <= eff <= 90.0):
                problems.append("鲸鱼弹组件模板有效长度 %.1fcm 超出 30–90" % eff)
        deps_bp = unwrap(mcp.call(TS_ASSET, "get_dependencies", {"asset_path": _r5w_package(bp)}, 60)) or []
        if any("/Engine/BasicShapes/" in str(d) for d in deps_bp):
            problems.append("%s 蓝图 %s 仍引用 BasicShapes 占位" % (kind, bp.rsplit("/", 1)[-1]))

    def component_by_hint(bp, needle):
        cdo = cdo_ref(bp)
        if not cdo:
            return ""
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo}}, 60)) or []
        for c in comps:
            rp = ref_path(c)
            if needle.lower() in rp.rsplit(":", 1)[-1].lower():
                return rp
        return ""

    enemy_template = component_by_hint(R5C_ENEMY_PROJECTILE_BP, "ProjectileMesh")
    if not enemy_template:
        problems.append("BP_EnemyProjectile 找不到 ProjectileMesh 组件模板")
    else:
        ep = get_props(mcp, {"refPath": enemy_template}, ["StaticMesh", "OverrideMaterials", "RelativeScale3D", "RelativeRotation", "CastShadow", "bVisible"])
        enemy_mesh = ref_path(ep.get("StaticMesh"))
        if enemy_mesh != R5W_BULLET_MESH:
            problems.append("BP_EnemyProjectile.ProjectileMesh 的 StaticMesh=%s，应为 %s" % (enemy_mesh or "空", R5W_BULLET_MESH))
        enemy_mats = [ref_path(m) for m in (ep.get("OverrideMaterials") or [])]
        if enemy_mats != [R5W_BULLET_MAT]:
            problems.append("BP_EnemyProjectile.ProjectileMesh 的 OverrideMaterials=%s，应为 [%s]" % (enemy_mats, R5W_BULLET_MAT))
        ex, ey, ez = uniform_scale(ep.get("RelativeScale3D") or {})
        if not (abs(ex - 2.0) <= 1e-3 and abs(ey - 2.0) <= 1e-3 and abs(ez - 2.0) <= 1e-3):
            problems.append("BP_EnemyProjectile.ProjectileMesh 缩放=%s，应保持 (2,2,2)" % ep.get("RelativeScale3D"))
        erot = ep.get("RelativeRotation") or {}
        if any(abs(float(erot.get(k, 0.0))) > 0.01 for k in ("pitch", "yaw", "roll")):
            problems.append("BP_EnemyProjectile.ProjectileMesh 相对旋转=%s，应保持 0" % erot)
        if ep.get("CastShadow") is not False:
            problems.append("BP_EnemyProjectile.ProjectileMesh CastShadow=%s，应保持 false" % ep.get("CastShadow"))
        if ep.get("bVisible") is not True:
            problems.append("BP_EnemyProjectile.ProjectileMesh bVisible=%s，应保持 true" % ep.get("bVisible"))
        enemy_deps = [str(d) for d in (unwrap(mcp.call(TS_ASSET, "get_dependencies", {"asset_path": _r5w_package(R5C_ENEMY_PROJECTILE_BP)}, 60)) or [])]
        stale_enemy = [d for d in enemy_deps if any(name in d for name in ("SM_Bullet", "M_Bullet", "M_Kenney_colorRed"))]
        if stale_enemy:
            problems.append("BP_EnemyProjectile 仍依赖旧子弹/旧红材质：%s" % stale_enemy)

    for retired in R5W_RETIRED:
        if truthy_asset(mcp, retired):
            problems.append("旧武器资产仍在：%s" % retired)
    base_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp").read_text(encoding="utf-8", errors="replace")
    if "SM_WhaleTailBlade" not in base_cpp:
        problems.append("AWeaponBase 构造函数没有默认指向 SM_WhaleTailBlade")
    if any(token in base_cpp for token in ("SM_Scythe", "SM_Bullet", "M_Scythe", "M_Bullet")):
        problems.append("AWeaponBase 仍引用旧武器资产")
    if "/Engine/BasicShapes/Cone" in base_cpp or "ConeMesh" in base_cpp:
        problems.append("AWeaponBase 仍写死圆锥占位")
    if "SetActorLocationAndRotation" not in base_cpp:
        problems.append("AWeaponBase::Tick 没有同步朝向（鲸尾刃尖不会朝运动切线）")
    if "OrbitAngularSpeed >= 0.0f" not in base_cpp or "90.0f" not in base_cpp:
        problems.append("AWeaponBase::Tick 的朝向没有按角速度符号取切线方向")
    src_dir = ROOT / "设计" / "美术" / "武器源"
    for name in ("SM_Scythe.obj", "SM_Bullet.obj", "T_Scythe_BaseColor.png", "T_Bullet_BaseColor.png", "weapon_art_manifest.json", "README.md"):
        if (src_dir / name).exists():
            problems.append("旧武器源/说明仍在：设计/美术/武器源/%s" % name)
    if src_dir.exists():
        problems.append("旧武器源目录仍在：设计/美术/武器源")
    if (ROOT / "Tools" / "gen_weapon_models.py").exists():
        problems.append("只生成旧武器的 Tools/gen_weapon_models.py 仍在")
    whale_dir = ROOT / "设计" / "美术" / "武器候选" / "R6_136_鲸尾武器"
    for name in ("SM_WhaleTailBlade_Candidate.obj", "SM_WhaleProjectile_Candidate.obj", "T_WhaleTailBlade_Candidate_BaseColor.png", "T_WhaleTailBlade_Candidate_Emissive.png", "T_WhaleProjectile_Candidate_BaseColor.png", "T_WhaleProjectile_Candidate_Emissive.png", "SHA256SUMS.txt", "SOURCE_RECORD.md", "README.md", "candidate_manifest.json"):
        if not (whale_dir / name).is_file():
            problems.append("缺鲸尾候选源/记录：%s" % name)
    import_script = ROOT / "Tools" / "import_136_whale_preview.py"
    if not import_script.is_file():
        problems.append("缺鲸尾预览导入脚本 Tools/import_136_whale_preview.py")
    else:
        itext = import_script.read_text(encoding="utf-8", errors="replace")
        for token in ("SM_WhaleTailBlade", "SM_WhaleProjectile", "M_WhaleTailBlade", "M_WhaleProjectile", "T_WhaleTailBlade_BaseColor", "T_WhaleTailBlade_Emissive", "T_WhaleProjectile_BaseColor", "T_WhaleProjectile_Emissive"):
            if token not in itext:
                problems.append("鲸尾预览导入脚本缺 %s" % token)
    weapons_readme = ROOT / "Content" / "Game" / "Weapons" / "README.md"
    wtext = weapons_readme.read_text(encoding="utf-8", errors="replace") if weapons_readme.is_file() else ""
    for token in ("SM_WhaleTailBlade", "SM_WhaleProjectile", "M_WhaleTailBlade", "M_WhaleProjectile", "T_WhaleTailBlade_BaseColor", "T_WhaleTailBlade_Emissive", "T_WhaleProjectile_BaseColor", "T_WhaleProjectile_Emissive"):
        if token not in wtext:
            problems.append("Content/Game/Weapons/README.md 缺模型/材质记录：%s" % token)

    print(
        "WEAPON_MODELS whale_tail=%d whale_projectile=%d textures=%d 问题=%d"
        % (1 if truthy_asset(mcp, _r5w_package(R5W_SCYTHE_MESH)) else 0, 1 if truthy_asset(mcp, _r5w_package(R5W_BULLET_MESH)) else 0, textures, len(problems)),
        flush=True,
    )
    return problems


def _r5_src(by, info, pin_name):
    for p in (info or {}).get("input_pins") or []:
        if p.get("name") != pin_name:
            continue
        for c in p.get("connected_pins") or []:
            src = by.get(str((c.get("node") or {}).get("refPath", "")))
            if src:
                return src, c.get("index_id")
    return None, None


def _r5_out_by_index(info, index):
    for p in (info or {}).get("output_pins") or []:
        if (p.get("pin_id") or {}).get("index_id") == index:
            return p
    return None


def base_combat_check(mcp):
    from balance_model import load_baseline
    from formal_defaults import CFG_CDO, FORMAL_CFG

    problems = []
    baseline = load_baseline()["config"]
    values = get_props(mcp, {"refPath": CFG_CDO}, list(R5C_BASE_FIELDS))
    for field in R5C_BASE_FIELDS:
        want = float(baseline[field])
        got = values.get(field)
        formal = FORMAL_CFG.get(field)
        if got is None:
            problems.append("BP_GameConfig 缺字段 %s" % field)
        elif abs(float(got) - want) > 1e-3:
            problems.append("BP_GameConfig.%s=%s，模型基线 %s" % (field, got, want))
        if formal is None:
            problems.append("FORMAL_CFG 缺字段 %s" % field)
        elif abs(float(formal) - want) > 1e-3:
            problems.append("FORMAL_CFG.%s=%s，模型基线 %s" % (field, formal, want))

    healths = [float(values.get("TowerMaxHealth%d" % (index + 1)) or 0.0) for index in range(8)]
    if not all(healths[index] < healths[index + 1] for index in range(7)):
        problems.append("BP_GameConfig 八塔血量未按座次严格递增：%s" % healths)

    spacing = FORMAL_CFG.get("TowerSpacingMin")
    if spacing is not None:
        spacing_got = get_props(mcp, {"refPath": CFG_CDO}, ["TowerSpacingMin"])
        if "TowerSpacingMin" not in spacing_got:
            problems.append("BP_GameConfig 缺字段 TowerSpacingMin（合并后 #122 塔时间线读取）")
        elif abs(float(spacing_got["TowerSpacingMin"]) - float(spacing)) > 1e-3:
            problems.append("BP_GameConfig.TowerSpacingMin=%s，FORMAL_CFG %s" % (spacing_got.get("TowerSpacingMin"), spacing))

    proj_cdo = unwrap(mcp.call(TS_BP, "get_default_object", {"blueprint": {"refPath": R5C_PROJECTILE_BP}}, 120))
    proj_cdo_ref = proj_cdo.get("refPath") if isinstance(proj_cdo, dict) else str(proj_cdo or "")
    timeout = get_props(mcp, {"refPath": proj_cdo_ref}, ["InitialLifeSpan"]) if proj_cdo_ref else {}
    if timeout.get("InitialLifeSpan") != 2:
        problems.append("BP_OpeningProjectile CDO InitialLifeSpan=%s，超时销毁仍应为 2 秒" % timeout.get("InitialLifeSpan"))

    player_infos = _infos(mcp, R5C_PLAYER_BP, "EventGraph")
    pby = _by(player_infos)
    timer = next((i for i in player_infos if _tail(i.get("type_id")) == "SetTimerbyFunctionName"), None)
    if timer is None:
        problems.append("BP_PlayerCharacter EventGraph 读不到 SetTimerbyFunctionName")
    else:
        src, out_idx = _r5_src(pby, timer, "Time")
        out_pin = _r5_out_by_index(src, out_idx)
        cls_pin = None
        for p in (src or {}).get("input_pins") or []:
            if p.get("name") == "Class":
                cls_pin = p
        src_tail = _tail(src.get("type_id")) if src is not None else ""
        if src_tail != "GetRunFireInterval":
            problems.append("BP_PlayerCharacter 射击间隔 Time 不改接 GetRunFireInterval，当前来源=%s" % src_tail)
        if not any(_tail(i.get("type_id")) == "SetTimerHandle" for i in player_infos):
            problems.append("BP_PlayerCharacter 开火 SetTimer 返回的 TimerHandle 没有存到成员变量")
        if not any(str(v) == "TimerHandle" for v in (unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": R5C_PLAYER_BP}}, 120)) or [])):
            problems.append("BP_PlayerCharacter 缺 TimerHandle 成员变量，C++ 刷新开火计时器读不到")

    proj_vars = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": R5C_PROJECTILE_BP}}, 120)) or []
    proj_vars = [n if isinstance(n, str) else str(n.get("name", "")) for n in proj_vars]
    for token in ("StartLocation", "MaxRange"):
        if token not in proj_vars:
            problems.append("BP_OpeningProjectile 缺变量 %s" % token)

    proj_infos = _infos(mcp, R5C_PROJECTILE_BP, "EventGraph")
    qby = _by(proj_infos)
    proj_types = [_tail(i.get("type_id")) for i in proj_infos]
    if "ApplyRunProjectileSpeed" not in proj_types:
        problems.append("BP_OpeningProjectile EventGraph 没调用 ApplyRunProjectileSpeed（弹速卡不生效）")
    if "DealPlayerDamage" not in proj_types:
        problems.append("BP_OpeningProjectile EventGraph 没调用 DealPlayerDamage（主弹不吸血）")
    if "TakeHit" in proj_types:
        problems.append("BP_OpeningProjectile EventGraph 仍保留 TakeHit（绕过统一伤害入口）")
    tick = next((i for i in proj_infos if _tail(i.get("type_id")) == "EventTick"), None)
    if tick is None:
        problems.append("BP_OpeningProjectile 没有 EventTick 射程检查")
    else:
        branch = None
        cursor = tick
        seen_exec = set()
        while cursor is not None:
            c_ref = str((cursor.get("node") or {}).get("refPath", ""))
            if c_ref in seen_exec:
                break
            seen_exec.add(c_ref)
            nxt_refs = [str((c.get("node") or {}).get("refPath", "")) for p in cursor.get("output_pins") or [] if p.get("name") == "then" for c in p.get("connected_pins") or []]
            if not nxt_refs:
                break
            nxt = qby.get(nxt_refs[0])
            if nxt is None:
                break
            if _tail(nxt.get("type_id")) == "Branch":
                cs, _ = _r5_src(qby, nxt, "Condition")
                if cs is not None and ">=" in _tail(cs.get("type_id")):
                    branch = nxt
                    break
            cursor = nxt
        if branch is None:
            problems.append("BP_OpeningProjectile EventTick 链上没有射程 Branch")
        else:
            branch_then = [str((c.get("node") or {}).get("refPath", "")) for p in branch.get("output_pins") or [] if p.get("name") == "then" for c in p.get("connected_pins") or []]
            if not any(_tail((qby.get(r) or {}).get("type_id")) == "DestroyActor" for r in branch_then):
                problems.append("BP_OpeningProjectile 射程 Branch.then 没接 DestroyActor")
            cmp_src, _cmp_idx = _r5_src(qby, branch, "Condition")
            if cmp_src is None or ">=" not in _tail(cmp_src.get("type_id")):
                problems.append("BP_OpeningProjectile 射程条件不是 距离>=MaxRange")
            else:
                a_src, _ = _r5_src(qby, cmp_src, "A")
                b_src, _ = _r5_src(qby, cmp_src, "B")
                if a_src is None or _tail(a_src.get("type_id")) != "VectorLength":
                    problems.append("BP_OpeningProjectile 射程比较左侧不是 VectorLength")
                else:
                    d_src, _ = _r5_src(qby, a_src, "A")
                    if d_src is None or _tail(d_src.get("type_id")) != "vector-vector":
                        problems.append("BP_OpeningProjectile 射程距离不是 当前位置-StartLocation")
                    else:
                        la, _ = _r5_src(qby, d_src, "A")
                        lb, _ = _r5_src(qby, d_src, "B")
                        if la is None or _tail(la.get("type_id")) != "GetActorLocation":
                            problems.append("BP_OpeningProjectile 射程距离左侧不是 GetActorLocation")
                        if lb is None or _tail(lb.get("type_id")) != "GetStartLocation":
                            problems.append("BP_OpeningProjectile 射程距离右侧不是 GetStartLocation")
                if b_src is None or _tail(b_src.get("type_id")) != "GetMaxRange":
                    problems.append("BP_OpeningProjectile 射程上限不是变量 MaxRange")
    set_max = next((i for i in proj_infos if _tail(i.get("type_id")) == "SetMaxRange"), None)
    if set_max is None:
        problems.append("BP_OpeningProjectile BeginPlay 没写 MaxRange")
    else:
        src, idx = _r5_src(qby, set_max, "MaxRange")
        out_pin = _r5_out_by_index(src, idx)
        if src is None or _tail(src.get("type_id")) != "GetClassDefaults" or not out_pin or out_pin.get("name") != "OpeningProjectileRange":
            problems.append("BP_OpeningProjectile MaxRange 不是读配置 OpeningProjectileRange")
    set_start = next((i for i in proj_infos if _tail(i.get("type_id")) == "SetStartLocation"), None)
    if set_start is None:
        problems.append("BP_OpeningProjectile BeginPlay 没写 StartLocation")
    else:
        src, _ = _r5_src(qby, set_start, "StartLocation")
        if src is None or _tail(src.get("type_id")) != "GetActorLocation":
            problems.append("BP_OpeningProjectile StartLocation 不是出生 GetActorLocation")

    print(
        "R5_BASE 字段=%d 问题=%d" % (len(R5C_BASE_FIELDS), len(problems)),
        flush=True,
    )
    return problems


def spawn_pacing_formal_check(_mcp):
    import spawn_pacing_check

    return list(spawn_pacing_check.check_formal().get("problems") or [])


def pause_menu_check(mcp):
    problems = []
    PW = "/Game/Game/UI/WBP_Pause.WBP_Pause"
    UI = "/Game/Game/UI/AC_UIFlow.AC_UIFlow"
    GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    PC = "/Game/Game/Core/BP_PlayerController.BP_PlayerController"
    PROJ = "/Game/Game/Weapons/BP_OpeningProjectile.BP_OpeningProjectile"
    PLAYER = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"

    def dsl(bp, graph):
        try:
            val = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": bp + ":" + graph}}, 180))
        except Exception as exc:
            problems.append("%s:%s 读不到：%s" % (bp.rsplit(".", 1)[-1], graph, str(exc)[:120]))
            return ""
        return val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)

    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": PW}}, 120)) or {}
    wmap = {w.get("widgetName"): w.get("widget") for w in (widgets.get("widgets") or [])}

    def wprop(name, prop):
        ref = wmap.get(name)
        if not ref:
            return None
        try:
            got = unwrap(mcp.call(TS_OBJECT, "get_properties", {"instance": ref, "properties": [prop]}, 30))
        except Exception:
            return None
        return got.get(prop) if isinstance(got, dict) else None

    want_texts = {"TxtPause": "游戏暂停", "TxtContinue": "继续游戏", "TxtMenu": "退出本局返回主菜单"}
    texts_ok = 0
    for name, want in want_texts.items():
        got = wprop(name, "text")
        if got == want:
            texts_ok += 1
        else:
            problems.append("WBP_Pause.%s 文本是 %r，应为 %r" % (name, got, want))

    color = wprop("BtnContinue", "colorAndOpacity")
    color_ok = False
    if isinstance(color, dict):
        nums = [color.get(k) for k in ("r", "g", "b", "a")]
        color_ok = all(isinstance(v, (int, float)) and math.isfinite(v) for v in nums) and min(nums) >= 0.99
    if not color_ok:
        problems.append("WBP_Pause.BtnContinue colorAndOpacity 不是不透明白色：%s" % json.dumps(color, ensure_ascii=False))

    for name in ("BtnContinue", "BtnMenu"):
        if wprop(name, "visibility") != "Visible":
            problems.append("WBP_Pause.%s 不可见" % name)

    pw_dsl = dsl(PW, "EventGraph")
    for token in ("OnClicked(BtnContinue)", "OnClicked(BtnMenu)", "Class|ACUIFlow|RequestTogglePause", "Class|ACUIFlow|RequestOpenMenu"):
        if token not in pw_dsl:
            problems.append("WBP_Pause 缺少 %s" % token)
    for bad in ("OpenLevel", "SetGamePaused", "RequestStartRun", "RequestRetry", "EndRun", "BankGold"):
        if bad in pw_dsl:
            problems.append("WBP_Pause 出现禁止的 %s" % bad)

    pc_dsl = dsl(PC, "EventGraph")
    for key in ("Escape", "P"):
        if not re.search(r'WasInputKeyJustPressed[^\n]*"%s"' % key, pc_dsl):
            problems.append("BP_PlayerController.EventTick 没有读取暂停键 %s" % key)
    if "Class|ACUIFlow|RequestTogglePause" not in pc_dsl:
        problems.append("BP_PlayerController.EventTick 没有调用 UIFlow.RequestTogglePause")

    show = dsl(UI, "ShowPause")
    if not re.search(r"ApplyInputMode\s+\S+\s+2\s+true", show):
        problems.append("UIFlow.ShowPause 没切到 UIOnly（2,true）")
    if "SetKeyboardFocus" not in show or "GetBtnContinue" not in show:
        problems.append("UIFlow.ShowPause 没把键盘焦点放到「继续游戏」按钮")

    hide = dsl(UI, "HidePause")
    if not re.search(r"ApplyInputMode\s+\S+\s+1(?:\s+false)?\s*\)", hide):
        problems.append("UIFlow.HidePause 没切回 GameOnly（1,false）")
    if not re.search(r'SetUserWidgetClassVisibility "/Game/Game/UI/WBP_HUD\.WBP_HUD_C"\s+true', hide):
        problems.append("UIFlow.HidePause 没把 HUD 重新设为可见")
    if "FlushPlayerInput" not in hide:
        problems.append("UIFlow.HidePause 没清掉暂停期间残留的按键状态")

    onkey = dsl(PW, "OnKeyDown")
    for token in ("GetKey", "IsPauseToggleKey", "RequestTogglePause", "EventReply|Handled"):
        if token not in onkey:
            problems.append("WBP_Pause.OnKeyDown 缺少 %s" % token)

    run_h = (ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishRunLibrary.h").read_text(encoding="utf-8")
    run_cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    if "static bool IsPauseToggleKey(const FKey& Key);" not in run_h:
        problems.append("BigFishRunLibrary.h 缺 BlueprintPure IsPauseToggleKey")
    if "bool UBigFishRunLibrary::IsPauseToggleKey(const FKey& Key)" not in run_cpp or "Key == EKeys::Escape || Key == EKeys::P" not in run_cpp:
        problems.append("BigFishRunLibrary.cpp 缺 IsPauseToggleKey Escape/P 判定")

    tog = dsl(GM, "ToggleManualPause")
    for token in ("GetbRunEnded", "GetbLevelUpOpen", "GetbRunActive", "SetbManualPaused true", "SetGateMode 1", "ShowPause",
                  "SetbManualPaused false", "SetGateMode 0", "HidePause"):
        if token not in tog:
            problems.append("BP_GameMode.ToggleManualPause 缺少 %s" % token)
    if "OpenLevel" in tog:
        problems.append("BP_GameMode.ToggleManualPause 直接调用了 OpenLevel")

    proj = dsl(PROJ, "EventGraph")
    if "EventTick" not in proj or "GetbManualPaused" not in proj:
        problems.append("BP_OpeningProjectile 没有按 GameMode.bManualPaused 冻结")
    if "SetComponentTickEnabled" not in proj or "GetProjectileMovement" not in proj:
        problems.append("BP_OpeningProjectile 没按 bManualPaused 关/恢复 ProjectileMovement 的 tick")

    player = dsl(PLAYER, "EventGraph")
    if "GetbManualPaused" not in player or "StopMovementImmediately" not in player:
        problems.append("BP_PlayerCharacter 暂停分支没有 StopMovementImmediately 清掉残余速度")

    open_menu = dsl(UI, "RequestOpenMenu")
    if 'OpenLevel(byName) "/Game/Game/Maps/L_MainMenu"' not in open_menu:
        problems.append("UIFlow.RequestOpenMenu 不是最后 OpenLevel L_MainMenu")
    if "Teardown" not in open_menu:
        problems.append("UIFlow.RequestOpenMenu 没有 Teardown")
    for bad in ("EndRun", "BankGold", "ShowResult", "AddGold", "RequestRetry"):
        if bad in open_menu:
            problems.append("UIFlow.RequestOpenMenu 出现 %s（退出不应结算/发奖励）" % bad)

    print("PAUSE_MENU texts=%d/3 btn=%s esc=%s resume=%s freeze=%s openmenu=%s 问题=%d" % (
        texts_ok, color_ok, "Escape" in pc_dsl and "RequestTogglePause" in pc_dsl,
        "ApplyInputMode" in hide and "WBP_HUD_C" in hide, "SetComponentTickEnabled" in proj and "StopMovementImmediately" in player,
        "L_MainMenu" in open_menu, len(problems)), flush=True)
    return problems


def timeline_countdown_check(mcp):
    from formal_defaults import CFG_CDO, FORMAL_CFG

    problems = []
    GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
    STRUCT = "/Game/Game/Data/S_HUDView.S_HUDView"
    WAVE = "/Game/Game/Waves/BP_WaveSpawner.BP_WaveSpawner"

    cache = {}

    def read_dsl(bp, graph):
        key = bp + ":" + graph
        if key in cache:
            return cache[key]
        try:
            value = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": bp + ":" + graph}}, 180))
        except Exception as exc:
            problems.append("%s:%s 读不到：%s" % (bp.rsplit(".", 1)[-1], graph, str(exc)[:120]))
            cache[key] = ""
            return cache[key]
        cache[key] = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        return cache[key]

    if FORMAL_CFG.get("FinalBossSpawnTime") != 720.0:
        problems.append("FORMAL_CFG.FinalBossSpawnTime=%s，应为 720" % FORMAL_CFG.get("FinalBossSpawnTime"))
    if FORMAL_CFG.get("BossCountdownSeconds") != 180.0:
        problems.append("FORMAL_CFG.BossCountdownSeconds=%s，应为 180" % FORMAL_CFG.get("BossCountdownSeconds"))
    cfg = get_props(mcp, {"refPath": CFG_CDO}, ["FinalBossSpawnTime", "BossCountdownSeconds"])
    if cfg.get("FinalBossSpawnTime") != 720.0 or cfg.get("BossCountdownSeconds") != 180.0:
        problems.append("BP_GameConfig 默认显示 FinalBossSpawnTime=%s BossCountdownSeconds=%s，应为 720/180" % (
            cfg.get("FinalBossSpawnTime"), cfg.get("BossCountdownSeconds")))

    struct_vars = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": STRUCT}}, 120)) or []
    if "BossCountdown" not in struct_vars:
        problems.append("S_HUDView 缺 BossCountdown 展示字段")
    gm_vars = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": GM}}, 120)) or []
    if "Elapsed" not in gm_vars:
        problems.append("BP_GameMode 缺 Elapsed 单一时间状态")
    for name in ("BossCountdown", "BossCountdownRemaining", "BossTimer", "bBossPhase"):
        if name in gm_vars:
            problems.append("BP_GameMode 另造了计时状态 %s，应只由 Elapsed 推导" % name)

    header = (ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishRunLibrary.h").read_text(encoding="utf-8")
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8")
    for token in ("GetBossCountdown(", "IsBossCountdownExpired(", "FormatRunTime(", "FormatBossCountdown(", "TickRunTimeline("):
        if token not in header or token not in cpp:
            problems.append("BigFishRunLibrary 缺 %s" % token)
    for token in ('TEXT("Elapsed")', 'TEXT("GateMode")', 'TEXT("bRunEnded")', "GateMode != 0",
                  'TEXT("FinalBossSpawnTime")', 'TEXT("BossCountdownSeconds")', "CallEndRun(GameMode, false)"):
        if token not in cpp:
            problems.append("TickRunTimeline 缺 %s（计时未复用 GameMode 单一门控或未判负）" % token)

    build = read_dsl(GM, "BuildHUDView")
    if build.count("BigFish|Run|GetBossCountdown") != 2:
        problems.append("BuildHUDView 的两条分支必须各调一次 GetBossCountdown")
    if build.count("SetBossCountdown") != 2:
        problems.append("BuildHUDView 的两条分支必须各写一次 BossCountdown")

    tick = read_dsl(GM, "EventGraph")
    for token in ("BigFish|Run|TickRunTimeline", "Variables|Default|SetElapsed"):
        if token not in tick:
            problems.append("BP_GameMode.EventTick 缺 %s" % token)

    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD}}, 120)) or {}
    names = {str(w.get("widgetName") or "") for w in widgets.get("widgets") or []}
    if "TxtBossTime" not in names:
        problems.append("WBP_HUD 缺 TxtBossTime 控件")
    apply_dsl = read_dsl(HUD, "ApplyHUDView")
    if "BigFish|Run|FormatRunTime" not in apply_dsl or "TxtTime" not in apply_dsl:
        problems.append("WBP_HUD.ApplyHUDView 没把 Elapsed 转成 mm:ss 写入 TxtTime")
    if "BigFish|Run|FormatBossCountdown" not in apply_dsl or "GetTxtBossTime" not in apply_dsl:
        problems.append("WBP_HUD.ApplyHUDView 没把 BossCountdown 转成 Boss mm:ss 写入 TxtBossTime")

    win_paths = []
    for name in ("NotifyGPTDefeated", "NotifyPlayerDead", "NotifyGPTSpawned", "EndRun", "EventGraph"):
        script = read_dsl(GM, name)
        if "CallFunction|EndRun true" in script or "SetbWon true" in script:
            win_paths.append(name)
    if win_paths != ["NotifyGPTDefeated"]:
        problems.append("BP_GameMode 唯一通关入口应是 NotifyGPTDefeated→EndRun(true)，实际 %s" % win_paths)

    wave_infos = _infos(mcp, WAVE, "EventGraph")
    by = _by(wave_infos)

    def member_of(node_ref, index_id):
        for pin in (by.get(node_ref) or {}).get("output_pins") or []:
            if (pin.get("pin_id") or {}).get("index_id") == index_id:
                return str(pin.get("name") or "")
        return ""

    def upstream(start_ref, start_index):
        tokens = set()
        members = set()
        seen = set()
        stack = [(start_ref, start_index, 0)]
        while stack:
            current, index, depth = stack.pop()
            if not current or (current, index) in seen or depth > 12:
                continue
            seen.add((current, index))
            info = by.get(current) or {}
            tokens.add(_tail(info.get("type_id")))
            if index is not None:
                members.add(member_of(current, index))
            for pin in info.get("input_pins") or []:
                for conn in pin.get("connected_pins") or []:
                    stack.append((str((conn.get("node") or {}).get("refPath", "")), conn.get("index_id"), depth + 1))
        return tokens, members

    stop_ok = {}
    for label in ("GPT",):
        found = next((r for r, i in by.items() if ("SpawnActorBPEnemy" + label) in str(i.get("type_id") or "")), "")
        if not found:
            problems.append("BP_WaveSpawner 找不到 %s 生成节点" % label)
            continue
        branch = _pin_src(by, found, "execute")[0]
        cond, cond_idx = "", None
        for pin in (by.get(branch) or {}).get("input_pins") or []:
            if pin.get("name") == "Condition":
                for conn in pin.get("connected_pins") or []:
                    cond = str((conn.get("node") or {}).get("refPath", ""))
                    cond_idx = conn.get("index_id")
                break
        tokens, members = upstream(cond, cond_idx)
        gate_ok = "GetbGptSpawned" in tokens and "NOTBoolean" in tokens and "FinalBossSpawnTime" in members
        stop_ok[label] = gate_ok
        if not gate_ok:
            problems.append("%s 出牌条件没有同时受 GPT 出场和 FinalBossSpawnTime 闸门保护" % label)
    stop_count = sum(1 for ok in stop_ok.values() if ok)

    print("TIMELINE_COUNTDOWN cfg=%s/%s state=%s hud=%s stop=%d win=%s 问题=%d" % (
        FORMAL_CFG.get("FinalBossSpawnTime"), FORMAL_CFG.get("BossCountdownSeconds"),
        "Elapsed" in gm_vars, "TxtBossTime" in names, stop_count, ",".join(win_paths) or "-",
        len(problems)), flush=True)
    return problems


def tower_hud_check(mcp):
    problems = []
    GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
    STRUCT = "/Game/Game/Data/S_HUDView.S_HUDView"

    vars_ = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": STRUCT}}, 120)) or []
    for name in ("TowerDefeated", "TowerTotal"):
        if name not in vars_:
            problems.append("S_HUDView 缺塔进度字段 %s" % name)
    defaults = get_props(mcp, {"refPath": "/Game/Game/Data/S_HUDView.Default__S_HUDView_C"}, ["TowerDefeated", "TowerTotal"])
    if "TowerDefeated" not in defaults or "TowerTotal" not in defaults:
        problems.append("S_HUDView 塔进度字段读不到默认值：%s" % defaults)

    try:
        build = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": GM + ":BuildHUDView"}}, 180)) or ""
    except Exception as exc:
        build = ""
        problems.append("BP_GameMode:BuildHUDView 读不到：%s" % str(exc)[:120])
    for token, want in (("BigFish|Tower|GetTowerDefeatedCount", 2), ("BigFish|Tower|GetTowerTotalCount", 2),
                        ("SetTowerDefeated", 2), ("SetTowerTotal", 2)):
        got = build.count(token)
        if got != want:
            problems.append("BuildHUDView 的 %s 出现=%d，应为 %d（复用/新建两条分支各一处）" % (token, got, want))

    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD}}, 120)) or {}
    entries = widgets.get("widgets") or []
    tower_entry = next((w for w in entries if w.get("widgetName") == "TxtTower"), None)
    txt_ok = False
    if tower_entry is None:
        problems.append("WBP_HUD 缺 TxtTower 控件")
    else:
        if not tower_entry.get("bIsVariable"):
            problems.append("TxtTower 没暴露为变量，ApplyHUDView 读不到")
        cls = str((tower_entry.get("widgetClassPath") or {}).get("refPath") or "")
        if cls != "/Script/UMG.TextBlock":
            problems.append("TxtTower 不是 TextBlock：%s" % cls)
        wpath = (tower_entry.get("widget") or {}).get("refPath") or (HUD + ":WidgetTree.TxtTower")
        slot = tower_entry.get("slot") or {}
        slot_path = slot.get("refPath") if isinstance(slot, dict) else None
        wprops = get_props(mcp, {"refPath": wpath}, ["text", "font", "colorAndOpacity", "visibility", "justification"])
        if wprops.get("text") != "塔 0/8":
            problems.append("TxtTower 初始文本=%r，应为 塔 0/8（未 Apply 时也要可见）" % wprops.get("text"))
        if str(wprops.get("visibility")) in ("Collapsed", "Hidden", ""):
            problems.append("TxtTower visibility=%s，应正常显示" % wprops.get("visibility"))
        if str(wprops.get("justification")) != "Right":
            problems.append("TxtTower justification=%s，应与地图右对齐（Right）" % wprops.get("justification"))
        font = wprops.get("font") or {}
        if int(font.get("size") or 0) < 16:
            problems.append("TxtTower 字号=%s 太小" % font.get("size"))
        mini_entry = next((w for w in entries if w.get("widgetName") == "Minimap"), None)
        if not slot_path or mini_entry is None:
            problems.append("TxtTower 或 Minimap 缺 slot，无法核对右对齐/地图下方布局")
        else:
            t_layout = (get_props(mcp, {"refPath": slot_path}, ["layoutData", "bAutoSize"]) or {}).get("layoutData") or {}
            m_slot = mini_entry.get("slot") or {}
            m_layout = (get_props(mcp, {"refPath": (m_slot or {}).get("refPath", "")}, ["layoutData"]) or {}).get("layoutData") or {}
            ta = t_layout.get("anchors") or {}
            tmin = ta.get("minimum") or {}
            tmax = ta.get("maximum") or {}
            tpos = t_layout.get("offsets") or {}
            malign = m_layout.get("alignment") or {}
            toff = t_layout.get("alignment") or {}
            mpos = m_layout.get("offsets") or {}
            manch = m_layout.get("anchors") or {}
            anchored_right = (abs(float(tmin.get("x") or 0.0) - 1.0) < 1e-4 and abs(float(tmax.get("x") or 0.0) - 1.0) < 1e-4
                             and abs(float(tmin.get("y") or 0.0)) < 1e-4 and abs(float(tmax.get("y") or 0.0)) < 1e-4
                             and abs(float(toff.get("x") or 0.0) - 1.0) < 1e-4 and abs(float(toff.get("y") or 0.0)) < 1e-4)
            same_column = abs(float(tpos.get("left") or 0.0) - float(mpos.get("left") or 0.0)) < 0.5 and \
                           abs(float(tpos.get("right") or 0.0) - float(mpos.get("right") or 0.0)) < 0.5
            map_bottom = float(mpos.get("top") or 0.0) + float(mpos.get("bottom") or 0.0)
            below = float(tpos.get("top") or 0.0) >= map_bottom and 16.0 <= float(tpos.get("bottom") or 0.0) <= 80.0
            if not (anchored_right and same_column and below):
                problems.append("TxtTower 未在右侧 Minimap 下方右对齐：anchors=%s/%s alignment=%s offsets=%s（Minimap 下沿=%s，要求 top>=该值且高度=%s 合理）；Minimap anchors=%s offsets=%s" % (
                    tmin, tmax, toff, tpos, map_bottom, tpos.get("bottom"), manch.get("minimum"), mpos))
            txt_ok = anchored_right and same_column and below

    apply_dsl = ""
    try:
        apply_dsl = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": HUD + ":ApplyHUDView"}}, 180)) or ""
    except Exception as exc:
        problems.append("WBP_HUD:ApplyHUDView 读不到：%s" % str(exc)[:120])
    apply_by = _by(_infos(mcp, HUD, "ApplyHUDView"))
    fmt_nodes = [r for r, i in apply_by.items() if _tail(i.get("type_id")) == "FormatTowerProgress"]
    if len(fmt_nodes) != 1:
        problems.append("ApplyHUDView 的 FormatTowerProgress 节点数=%d，应为 1" % len(fmt_nodes))
    elif "SetText(Text)" not in apply_dsl or "GetTxtTower" not in apply_dsl:
        problems.append("ApplyHUDView 未见 TxtTower 的 SetText 接线")
    else:
        fmt = fmt_nodes[0]
        fi = apply_by[fmt]
        def src_of(info, direction, pname):
            for p in info.get(direction + "_pins") or []:
                if p.get("name") == pname:
                    for c in p.get("connected_pins") or []:
                        return str((c.get("node") or {}).get("refPath") or ""), c.get("index_id")
            return "", None
        dsrc, didx = src_of(fi, "input", "Defeated")
        tsrc, tidx = src_of(fi, "input", "Total")
        di = apply_by.get(dsrc) or {}
        ti = apply_by.get(tsrc) or {}
        def field_of(info, index, want_name, want_self):
            if _tail(info.get("type_id")) != want_name:
                return False
            for p in info.get("output_pins") or []:
                if (p.get("pin_id") or {}).get("index_id") == index and p.get("name") == want_self:
                    break
            else:
                return False
            for p in info.get("input_pins") or []:
                if p.get("name") == "self":
                    return "S HUDView" in str(p.get("type_id") or "")
            return False
        if not field_of(di, didx, "GetTowerDefeated", "TowerDefeated"):
            problems.append("FormatTowerProgress.Defeated 没接 S_HUDView.TowerDefeated（来源=%s）" % str(di.get("type_id"))[:80])
        if not field_of(ti, tidx, "GetTowerTotal", "TowerTotal"):
            problems.append("FormatTowerProgress.Total 没接 S_HUDView.TowerTotal（来源=%s）" % str(ti.get("type_id"))[:80])
        out_ref = ""
        for p in fi.get("output_pins") or []:
            if p.get("name") == "ReturnValue":
                for c in p.get("connected_pins") or []:
                    out_ref = str((c.get("node") or {}).get("refPath") or "")
        oi = apply_by.get(out_ref) or {}
        if _tail(oi.get("type_id")) != "SetText(Text)":
            problems.append("FormatTowerProgress.ReturnValue 没直接接 SetText（接到 %s）" % _tail(oi.get("type_id")))
        else:
            ssrc, _si = src_of(oi, "input", "self")
            si = apply_by.get(ssrc) or {}
            if _tail(si.get("type_id")) != "GetTxtTower":
                problems.append("FormatTowerProgress 后的 SetText 目标不是 TxtTower（self 来源=%s）" % _tail(si.get("type_id")))
    if "FormatTowerProgress" in apply_dsl:
        line = next((l for l in apply_dsl.splitlines() if "FormatTowerProgress" in l), "")
        if "GetTxtTower" not in line or not line.strip().startswith("(Widget|SetText(Text) (Variables|WBP_HUD|GetTxtTower)"):
            problems.append("ApplyHUDView 的塔进度应只经 FormatTowerProgress 直接 SetText：%s" % line.strip()[:200])

    print("TOWER_HUD fields=%s defaults=%s build_def=%d build_total=%d txt=%s problems=%d" % (
        [v for v in vars_ if v in ("TowerDefeated", "TowerTotal")], defaults,
        build.count("GetTowerDefeatedCount"), build.count("GetTowerTotalCount"), txt_ok, len(problems)), flush=True)
    return problems


def minimap_wiring_check(mcp):
    import minimap_check

    root = ROOT
    header_path = root / "Source" / "BigFishRoguelike" / "Public" / "BigFishMinimap.h"
    cpp_path = root / "Source" / "BigFishRoguelike" / "Private" / "BigFishMinimap.cpp"
    header = header_path.read_text(encoding="utf-8-sig") if header_path.exists() else ""
    cpp = cpp_path.read_text(encoding="utf-8-sig") if cpp_path.exists() else ""
    problems = minimap_check.source_problems(header, cpp, header_path.exists(), cpp_path.exists())
    problems.extend(minimap_check.live_problems(mcp))
    return problems


def blade_formation_static_check(mcp):
    import blade_formation_check

    report = blade_formation_check.Report()
    blade_formation_check.static_check(mcp, report)
    return list(report.problems)


def _exec_reaches_entry(infos, target):
    by = _by(infos)
    seen = set()
    stack = [target]
    while stack:
        cur = stack.pop()
        info = by.get(cur)
        if not info:
            continue
        tid = str(info.get("type_id") or "")
        if "K2Node_FunctionEntry" in cur or "FunctionEntry" in tid or tid.startswith("AddEvent"):
            return True
        if cur in seen:
            continue
        seen.add(cur)
        for pin in info.get("input_pins") or []:
            if str(pin.get("type_id")) in ("Exec", "执行"):
                for conn in pin.get("connected_pins") or []:
                    stack.append(conn["node"]["refPath"])
    return False


def hit_feedback_check(mcp):
    problems = []
    run_path = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp"
    run = run_path.read_text(encoding="utf-8", errors="replace") if run_path.is_file() else ""
    weapon_path = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp"
    weapon = weapon_path.read_text(encoding="utf-8", errors="replace") if weapon_path.is_file() else ""
    library_path = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
    library = library_path.read_text(encoding="utf-8", errors="replace") if library_path.is_file() else ""
    feedback_path = ROOT / "Source" / "BigFishRoguelike" / "Private" / "PlayerFeedbackActor.cpp"
    feedback = feedback_path.read_text(encoding="utf-8", errors="replace") if feedback_path.is_file() else ""

    flash_by = _infos(mcp, ENEMY_BP, "FlashBody")
    flash_end_by = _infos(mcp, ENEMY_BP, "FlashBodyEnd")
    take_hit_by = _infos(mcp, ENEMY_BP, "TakeHit")

    def calls(infos, name):
        return [i for i in infos if _tail(i.get("type_id")) == name]

    flash_calls = calls(flash_by, "BeginEnemyHitFlash")
    if not flash_calls:
        problems.append("BP_EnemyBase.FlashBody 没调用 BeginEnemyHitFlash（闪白不由受击入口驱动）")
    elif not any(_exec_reaches_entry(flash_by, i["node"]["refPath"]) for i in flash_calls):
        problems.append("BP_EnemyBase.FlashBody 的 BeginEnemyHitFlash 没接在函数入口执行链上")
    end_calls = calls(flash_end_by, "EndEnemyHitFlash")
    if not end_calls:
        problems.append("BP_EnemyBase.FlashBodyEnd 没调用 EndEnemyHitFlash（计时结束不恢复材质）")
    elif not any(_exec_reaches_entry(flash_end_by, i["node"]["refPath"]) for i in end_calls):
        problems.append("BP_EnemyBase.FlashBodyEnd 的 EndEnemyHitFlash 没接在函数入口执行链上")
    sound_calls = calls(take_hit_by, "PlayEnemyHitSound")
    if not sound_calls:
        problems.append("BP_EnemyBase.TakeHit 没调用 PlayEnemyHitSound（命中音效没走轮换入口）")
    elif not any(_exec_reaches_entry(take_hit_by, i["node"]["refPath"]) for i in sound_calls):
        problems.append("BP_EnemyBase.TakeHit 的 PlayEnemyHitSound 没接在函数入口执行链上")

    checks = (
        ("闪白硬上限", "HitFlashHardCap" in run and "FMath::Clamp(FlashTime, 0.0, HitFlashHardCap)" in run, "C++ 闪白时长没钳到 HitFlashHardCap"),
        ("连续命中不续期", "State.bFlashing || Now < State.NextAllowedTime" in run and "State.NextAllowedTime = Now + HitFlashCooldown" in run, "C++ 闪白没挡住进行中/冷却中的重复触发"),
        ("原材质只存一次", "State.OriginalMaterial = Original" in run and "Body->SetMaterial(0, Flash)" in run, "C++ 没在换白前保存原材质"),
        ("计时结束恢复", "Body->SetMaterial(0, Original)" in run and "ClearTimer(State.Timer)" in run, "C++ 闪白计时结束没恢复原材质/清计时器"),
        ("死亡清理", "SweepDestroyedHitFlash" in run and "death cleanup active=1" in run and "It.RemoveCurrent()" in run and "SweepDestroyedHitFlash();" in run.split("UBigFishRunLibrary::TickEnemy", 1)[-1], "C++ 没在敌人死亡后清掉闪白状态并记录清理"),
        ("受击挤压", "HitReactDuration" in run and "SetRelativeScale3D_Direct" in run, "C++ 没做受击挤压/回弹"),
        ("命中火星", "HitSpark" in feedback and "NextEnemyHitSpark" in run, "命中火星池没接到受击事件"),
        ("轻震", "GetEnemyHitShake" in feedback and "SocketOffset.Z" in feedback and "HitShakeWindow" in run, "轻震脉冲没接到相机"),
        ("轻震按世界隔离", "WorldHitFxStates" in run and "GHitShakeTime" not in run and "FxState.LastShakeTime" in run and "FxState->LastShakeTime" in run, "轻震时间戳不是按 UWorld 保存（第二次 PIE 世界时间归零后可能失效）"),
        ("火星按世界隔离且同一时钟", "Record.World = World" in run and "Record.World.Get() == World" in run and "NextEnemyHitSpark(GetWorld()" in feedback and "GetWorld()->GetTimeSeconds()" in feedback, "火星事件没按世界隔离或与反馈时钟不一致"),
        ("轻震保留相机原值", "BaseSocketOffsetZ = Boom->SocketOffset.Z" in feedback and "BaseSocketOffsetZ + ShakeOffsetZ" in feedback and "bSocketOffsetCaptured" in feedback, "轻震写相机 SocketOffset.Z 前没保存原值/结束后没回填原值"),
        ("轻震可观测计数", "ShakeActivationCount" in feedback and "ShakePeakOffsetZ" in feedback and "bShakeActive" in feedback, "反馈演员没记录轻震激活次数/峰值"),
        ("普通命中三变体", "NextVariant % 3" in run and "S_SFX_HitB" in run and "S_SFX_HitC" in run, "C++ 普通命中没在三个音色间轮换"),
        ("Boss 命中有别", "EnemyKind" in run and "S_SFX_BossHit" in run, "C++ 没给精英/头目命中换专属音色"),
        ("镰刀命中音", "S_SFX_BladeHit" in weapon, "镰刀命中没播专属音色"),
        ("冲击波音", "S_SFX_Shockwave" in library, "冲击波释放没播专属音色"),
    )
    for label, ok, message in checks:
        if not ok:
            problems.append("%s：%s" % (label, message))

    sfx_names = ("S_SFX_Hit", "S_SFX_HitB", "S_SFX_HitC", "S_SFX_BladeHit", "S_SFX_BossHit", "S_SFX_Shockwave")
    for name in sfx_names:
        if not (ROOT / "Content" / "Game" / "Audio" / "SFX" / (name + ".uasset")).is_file():
            problems.append("缺命中音效资产 S_SFX 资产：%s.uasset" % name)
        if not (ROOT / "设计" / "美术" / "音频源" / (name + ".wav")).is_file():
            problems.append("缺命中音效源 WAV：%s.wav" % name)
    gen_path = ROOT / "Tools" / "gen_sfx.py"
    gen = gen_path.read_text(encoding="utf-8", errors="replace") if gen_path.is_file() else ""
    imp_path = ROOT / "Tools" / "import_audio.py"
    imp = imp_path.read_text(encoding="utf-8", errors="replace") if imp_path.is_file() else ""
    for name in ("S_SFX_HitB", "S_SFX_HitC", "S_SFX_BladeHit", "S_SFX_BossHit", "S_SFX_Shockwave"):
        if name not in gen:
            problems.append("gen_sfx.py 没合成 %s（来源不可追溯）" % name)
        if name not in imp:
            problems.append("import_audio.py 没列出 %s（资产导入不可重复）" % name)
    readme = ROOT / "Content" / "Game" / "Audio" / "SFX" / "README.md"
    readme_text = readme.read_text(encoding="utf-8", errors="replace") if readme.is_file() else ""
    if "gen_sfx.py" not in readme_text or "CC0" not in readme_text:
        problems.append("音效 README 没写明程序化合成来源与可自由使用许可")

    print(
        "HIT_FEEDBACK flash=%d end=%d sound=%d variants=3 问题=%d"
        % (len(flash_calls), len(end_calls), len(sound_calls), len(problems)),
        flush=True,
    )
    return problems


PLAYER_MODEL_FOLDER = "/Game/Game/Player/Dafeiyu_Q_R6"
PLAYER_MODEL_MESH = PLAYER_MODEL_FOLDER + "/SM_Player_Dafeiyu_Q_R6"
PLAYER_MODEL_MIC = PLAYER_MODEL_FOLDER + "/dafeiyu_q_r6_mat"
PLAYER_MODEL_TEXTURE = PLAYER_MODEL_FOLDER + "/dafeiyu_q_r6_basecolor"
PLAYER_MODEL_MATERIAL = PLAYER_MODEL_FOLDER + "/M_R6_Player_Color"
PLAYER_MODEL_BRIGHTNESS = 1.0
PLAYER_MODEL_EMISSIVE_BOOST = 2.3
PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
PLAYER_CDO = "/Game/Game/Player/BP_PlayerCharacter.Default__BP_PlayerCharacter_C"
PLAYER_REMOVED_OLD_FOLDER = "/Game/Game/Player/Dafeiyu_Q"
PLAYER_REMOVED_ROOT_NAMES = (
    "M_Player_Dafeiyu",
    "M_Player_Dafeiyu_3D",
    "M_Player_Dafeiyu_Hunyuan",
    "SM_Player_Dafeiyu",
    "SM_Player_Dafeiyu_Hunyuan",
    "T_Player_Dafeiyu",
    "T_Player_Dafeiyu_3D",
    "T_Player_Dafeiyu_Hunyuan_BaseColor",
    "T_Player_Dafeiyu_Hunyuan_MR",
    "T_Player_Dafeiyu_Hunyuan_N",
)
PLAYER_REMOVED_OLD_ASSETS = (
    PLAYER_REMOVED_OLD_FOLDER + "/SM_Player_Dafeiyu_Q",
    PLAYER_REMOVED_OLD_FOLDER + "/dafeiyu_q_basecolor",
    PLAYER_REMOVED_OLD_FOLDER + "/dafeiyu_q_mat",
) + tuple("/Game/Game/Player/" + name for name in PLAYER_REMOVED_ROOT_NAMES)
PLAYER_MODEL_SOURCE = ROOT / "设计" / "美术" / "Q版AI娘" / "3D" / "R6_Dafeiyu_Q_Candidate" / "candidate" / "dafeiyu_q_r6_candidate_180cm.glb"
PLAYER_MODEL_SOURCE_SHA256 = "2c6af891168a67237c5f8860fb83f4880e01eefbd4f5dae3742e8b4136b7955c"
PLAYER_MODEL_README = ROOT / "Content" / "Game" / "Player" / "Dafeiyu_Q_R6" / "README.md"
PLAYER_WORLD_HEIGHT = 180.0
PLAYER_HEIGHT_TOLERANCE = 2.0
PLAYER_STAND_Z = 100.0
PLAYER_FOOT_TOLERANCE = 1.5
PLAYER_MAX_LOD0_TRIS = 200000
PLAYER_MIN_LODS = 3
PLAYER_BODY_SCALE = 1.0


def _pm_obj(asset):
    return {"refPath": asset + "." + asset.rsplit("/", 1)[-1]}


def player_model_check(mcp):
    problems = []
    MI = "editor_toolset.toolsets.material_instance.MaterialInstanceTools"
    TI = "editor_toolset.toolsets.texture.TextureTools"

    def exists(path):
        try:
            return bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": path}, 120)))
        except McpError:
            return False

    if not PLAYER_MODEL_SOURCE.is_file() or PLAYER_MODEL_SOURCE.stat().st_size <= 0:
        problems.append("缺 #135 候选源模型 %s" % PLAYER_MODEL_SOURCE.name)
    elif hashlib.sha256(PLAYER_MODEL_SOURCE.read_bytes()).hexdigest() != PLAYER_MODEL_SOURCE_SHA256:
        problems.append("玩家源模型不是用户 2026-12-21 通过的候选（sha256 不符）")
    if not PLAYER_MODEL_README.is_file():
        problems.append("缺玩家模型目录 README.md（源模型/导入参数/许可来源未记录）")

    mesh_name = PLAYER_MODEL_MESH.rsplit("/", 1)[-1]
    slots = []
    tris = 0
    lods = 0
    z_lo = z_hi = 0.0
    bounds_ok = False
    if not exists(PLAYER_MODEL_MESH):
        problems.append("%s 不存在（新模型没导入或没保存）" % mesh_name)
    else:
        mesh_ref = _pm_obj(PLAYER_MODEL_MESH)
        try:
            slots = [str(item) for item in (mcp.call(TS_STATICMESH, "get_material_slots", {"mesh": mesh_ref}, 120) or [])]
        except McpError as exc:
            problems.append("%s 材质槽读不到：%s" % (mesh_name, str(exc)[:120]))
        if not slots:
            problems.append("%s 没有材质槽（白模上阵）" % mesh_name)
        for slot in slots:
            if not exists(PLAYER_MODEL_FOLDER + "/" + slot):
                problems.append("%s 的材质 %s 不在 %s" % (mesh_name, slot, PLAYER_MODEL_FOLDER.rsplit("/", 1)[-1]))
            try:
                assigned = ref_path(unwrap(mcp.call(TS_STATICMESH, "get_material", {"mesh": mesh_ref, "slot_name": slot}, 120))).split(".")[0]
            except McpError:
                assigned = ""
            if assigned != PLAYER_MODEL_MIC:
                problems.append("%s 槽 %s 的材质是 %s，应为 dafeiyu_q_r6_mat" % (mesh_name, slot, assigned.rsplit("/", 1)[-1] or "空"))
        try:
            tris = int(mcp.call(TS_STATICMESH, "get_triangle_count", {"mesh": mesh_ref}, 120))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s 三角面数读不到：%s" % (mesh_name, str(exc)[:120]))
        if tris <= 0:
            problems.append("%s 没有三角面（空网格）" % mesh_name)
        if tris > PLAYER_MAX_LOD0_TRIS:
            problems.append("%s LOD0 面数 %d，超过 %d（没降面）" % (mesh_name, tris, PLAYER_MAX_LOD0_TRIS))
        try:
            lods = int(mcp.call(TS_STATICMESH, "get_lod_count", {"mesh": mesh_ref}, 120))
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s LOD 数读不到：%s" % (mesh_name, str(exc)[:120]))
        if lods < PLAYER_MIN_LODS:
            problems.append("%s LOD 只有 %d 级，应至少 %d 级" % (mesh_name, lods, PLAYER_MIN_LODS))
        try:
            bounds = mcp.call(TS_STATICMESH, "get_bounds", {"mesh": mesh_ref}, 120) or {}
            z_lo = float((bounds.get("min") or {}).get("z"))
            z_hi = float((bounds.get("max") or {}).get("z"))
            bounds_ok = True
        except (McpError, TypeError, ValueError) as exc:
            problems.append("%s 包围盒读不到：%s" % (mesh_name, str(exc)[:120]))

    mi_name = PLAYER_MODEL_MIC.rsplit("/", 1)[-1]
    if not exists(PLAYER_MODEL_MIC):
        problems.append("%s 不存在（材质实例没导入或没保存）" % mi_name)
    else:
        try:
            cls = mcp.call(TS_ASSET, "get_asset_class", {"asset_path": PLAYER_MODEL_MIC}, 60)
        except McpError:
            cls = ""
        if cls != "MaterialInstanceConstant":
            problems.append("%s 不是 MaterialInstanceConstant（应为 R6 专用补亮材质实例）" % mi_name)
        parent = ref_path(get_props(mcp, _pm_obj(PLAYER_MODEL_MIC), ["Parent"]).get("Parent")).split(".")[0]
        if parent != PLAYER_MODEL_MATERIAL:
            problems.append("%s 的父材质是 %s，应为 Dafeiyu_Q_R6/M_R6_Player_Color（R6 专用补亮父材质，共享 M_Q_Char 不改）" % (mi_name, parent.rsplit("/", 1)[-1] or "空"))
        if not exists(PLAYER_MODEL_MATERIAL):
            problems.append("缺 R6 专用补亮父材质 M_R6_Player_Color")
        else:
            try:
                mcls = mcp.call(TS_ASSET, "get_asset_class", {"asset_path": PLAYER_MODEL_MATERIAL}, 60)
            except McpError:
                mcls = ""
            if mcls != "Material":
                problems.append("M_R6_Player_Color 不是 Material（实际 %s）" % (mcls or "空"))
        for pname, want in (("Brightness", PLAYER_MODEL_BRIGHTNESS), ("EmissiveBoost", PLAYER_MODEL_EMISSIVE_BOOST)):
            try:
                got = unwrap(mcp.call(MI, "get_scalar_parameter", {"instance": _pm_obj(PLAYER_MODEL_MIC), "name": pname}, 60))
            except McpError as exc:
                problems.append("%s 的 %s 标量参数读不到：%s" % (mi_name, pname, str(exc)[:80]))
                continue
            try:
                if abs(float(got) - want) > 0.02:
                    problems.append("%s 的 %s=%.2f，应为 %.2f（上色补偿固定档）" % (mi_name, pname, float(got), want))
            except (TypeError, ValueError):
                problems.append("%s 的 %s 返回值 %r 不是数字" % (mi_name, pname, got))
        try:
            tex = ref_path(unwrap(mcp.call(MI, "get_texture_parameter", {"instance": _pm_obj(PLAYER_MODEL_MIC), "name": "Param"}, 60))).split(".")[0]
        except McpError:
            tex = ""
        if tex != PLAYER_MODEL_TEXTURE:
            problems.append("%s 的 Param 贴图是 %s，应为 dafeiyu_q_r6_basecolor" % (mi_name, tex.rsplit("/", 1)[-1] or "空"))
        if not exists(PLAYER_MODEL_TEXTURE):
            problems.append("缺玩家基础贴图 dafeiyu_q_r6_basecolor")
        else:
            try:
                size = unwrap(mcp.call(TI, "get_size", {"texture": _pm_obj(PLAYER_MODEL_TEXTURE)}, 60)) or {}
                if int(size.get("x") or 0) != 4096 or int(size.get("y") or 0) != 4096:
                    problems.append("dafeiyu_q_r6_basecolor 尺寸 %sx%s，应为导入的 4096x4096" % (size.get("x"), size.get("y")))
            except McpError as exc:
                problems.append("dafeiyu_q_r6_basecolor 尺寸读不到：%s" % str(exc)[:120])

    try:
        params = mcp.call(MI, "list_parameters", {"material": _pm_obj("/Game/Game/Characters/M_Q_Char")}, 60) or []
        if not any(isinstance(item, dict) and item.get("name") == "Param" for item in params):
            problems.append("共享主材质 M_Q_Char 的 Param 贴图参数丢了")
    except McpError as exc:
        problems.append("共享主材质 M_Q_Char 参数读不到：%s" % str(exc)[:120])

    try:
        params = mcp.call(MI, "list_parameters", {"material": _pm_obj(PLAYER_MODEL_MATERIAL)}, 60) or []
        names = {item.get("name") for item in params if isinstance(item, dict)}
        for need in ("Param", "Brightness", "EmissiveBoost"):
            if need not in names:
                problems.append("R6 专用父材质 M_R6_Player_Color 缺参数 %s" % need)
    except McpError as exc:
        problems.append("R6 专用父材质 M_R6_Player_Color 参数读不到：%s" % str(exc)[:120])

    templates = []
    own = ""
    try:
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": PLAYER_CDO}}, 120)) or []
        templates = [ref_path(item) for item in comps if isinstance(item, dict)] if isinstance(comps, list) else []
        own = next((item for item in templates if item.endswith(":BodyMesh_GEN_VARIABLE")), "")
    except McpError as exc:
        problems.append("BP_PlayerCharacter 组件读不到：%s" % str(exc)[:120])
    if any("PlayerShadow" in item for item in templates):
        problems.append("BP_PlayerCharacter 又出现 PlayerShadow 组件（#115 去脚影回退）")
    if not own:
        problems.append("BP_PlayerCharacter 没有 BodyMesh 组件模板")
    else:
        props = get_props(mcp, {"refPath": own}, ["StaticMesh", "RelativeScale3D", "RelativeLocation", "overrideMaterials"])
        got_mesh = ref_path(props.get("StaticMesh")).split(".")[0]
        if got_mesh != PLAYER_MODEL_MESH:
            problems.append("BP_PlayerCharacter BodyMesh 外观模型是 %s，应为 %s" % (got_mesh.rsplit("/", 1)[-1] or "空", mesh_name))
        scale = props.get("RelativeScale3D") or {}
        try:
            sx = float(scale.get("x"))
            sy = float(scale.get("y"))
            sz = float(scale.get("z"))
        except (TypeError, ValueError):
            sx = sy = sz = 0.0
            problems.append("BP_PlayerCharacter BodyMesh 缩放读不到")
        if max(abs(sx - sy), abs(sy - sz), abs(sx - sz)) > 1e-3:
            problems.append("BP_PlayerCharacter BodyMesh 三轴缩放不等（%.4f/%.4f/%.4f）" % (sx, sy, sz))
        if sx <= 0.0:
            problems.append("BP_PlayerCharacter BodyMesh 缩放非正（模型看不到）")
        if abs(sx - PLAYER_BODY_SCALE) > 1e-3:
            problems.append("BP_PlayerCharacter BodyMesh 缩放 %.4f，应为 %.4f（R6 网格已按 %.0fcm 高归一，不再放大）" % (sx, PLAYER_BODY_SCALE, PLAYER_WORLD_HEIGHT))
        if bounds_ok and sx > 0.0:
            height = (z_hi - z_lo) * sx
            if abs(height - PLAYER_WORLD_HEIGHT) > PLAYER_HEIGHT_TOLERANCE:
                problems.append("BP_PlayerCharacter 世界高度 %.2f，应约 %.0f" % (height, PLAYER_WORLD_HEIGHT))
            rel_z = float((props.get("RelativeLocation") or {}).get("z") or 0.0)
            foot_z = PLAYER_STAND_Z + rel_z + z_lo * sx
            if abs(foot_z) > PLAYER_FOOT_TOLERANCE:
                problems.append("BP_PlayerCharacter 脚底静止世界 Z=%.2f，应≈0（站立高度 100 + 组件相对 Z %.2f + 网格 min.z×缩放）" % (foot_z, rel_z))
        overrides = props.get("overrideMaterials")
        if isinstance(overrides, list) and overrides:
            got_mat = ref_path(overrides[0]).split(".")[0]
            if got_mat != PLAYER_MODEL_MIC:
                problems.append("BP_PlayerCharacter BodyMesh overrideMaterials[0] 是 %s，应为 dafeiyu_q_r6_mat" % (got_mat.rsplit("/", 1)[-1] or "空"))
        elif slots and not problems:
            problems.append("BP_PlayerCharacter BodyMesh 没有指定新材质实例")

    for asset in PLAYER_REMOVED_OLD_ASSETS:
        if exists(asset):
            problems.append("旧玩家资产仍在：%s（用户 2026-12-22 已批准清理）" % asset)
    removed_set = set(PLAYER_REMOVED_OLD_ASSETS)
    try:
        deps = mcp.call(TS_ASSET, "get_dependencies", {"asset_path": PLAYER_BP}, 60) or []
        dep_pkgs = [ref_path(item).split(".")[0] for item in deps]
        old_deps = [dep for dep in dep_pkgs if dep in removed_set or dep.startswith(PLAYER_REMOVED_OLD_FOLDER + "/")]
    except McpError as exc:
        old_deps = [PLAYER_REMOVED_OLD_FOLDER + " 依赖读不到：" + str(exc)[:100]]
    if old_deps:
        problems.append("BP_PlayerCharacter 仍依赖旧玩家资产：%s" % old_deps)

    print(
        "PLAYER_MODEL mesh=%s slots=%s tris=%d lods=%d height=%.2f 问题=%d"
        % (mesh_name if exists(PLAYER_MODEL_MESH) else "missing", slots, tris, lods, (z_hi - z_lo) if bounds_ok else 0.0, len(problems)),
        flush=True,
    )
    return problems


def input_facing_static_check(mcp):
    import input_facing_check

    return input_facing_check.static_check(mcp)


def shockwave_fx_static_check(_mcp):
    import shockwave_fx_check

    return shockwave_fx_check.source_problems(ROOT)


def upgrade_audit_static_check(_mcp):
    import upgrade_audit_check

    return upgrade_audit_check.source_problems(ROOT)



def r6_137_ui_check(mcp):
    problems = []
    GM = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    HUD = "/Game/Game/UI/WBP_HUD.WBP_HUD"
    STRUCT = "/Game/Game/Data/S_HUDView.S_HUDView"
    vars_ = unwrap(mcp.call(TS_BP, "list_variables", {"blueprint": {"refPath": STRUCT}}, 120)) or []
    for name in ("MoveSpeedDisplay", "TimeRemaining", "TowerToastIndex"):
        if name not in vars_:
            problems.append("S_HUDView 缺展示字段 %s" % name)
    defaults = get_props(mcp, {"refPath": "/Game/Game/Data/S_HUDView.Default__S_HUDView_C"},
                         ["MoveSpeedDisplay", "TimeRemaining", "TowerToastIndex"])
    if len(defaults) != 3:
        problems.append("S_HUDView 新展示字段默认值读不到：%s" % defaults)
    build = ""
    try:
        build = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": GM + ":BuildHUDView"}}, 180)) or ""
    except Exception as exc:
        problems.append("BuildHUDView 读不到：%s" % str(exc)[:120])
    if build.count("BigFish|Run|FillHUDShowValues") != 2:
        problems.append("BuildHUDView 应在复用/新建两条分支各调 FillHUDShowValues，实际 %d" % build.count("BigFish|Run|FillHUDShowValues"))
    apply_dsl = ""
    try:
        apply_dsl = unwrap(mcp.call(TS_BP, "read_graph_dsl", {"graph": {"refPath": HUD + ":ApplyHUDView"}}, 180)) or ""
    except Exception as exc:
        problems.append("ApplyHUDView 读不到：%s" % str(exc)[:120])
    for token in ("GetMoveSpeedDisplay", "GetTimeRemaining", "GetTowerToastIndex", "FormatTowerToast", "GetTxtTowerToast"):
        if token not in apply_dsl:
            problems.append("WBP_HUD.ApplyHUDView 缺 %s（新展示字段/塔提示没上屏）" % token)
    widgets = unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": HUD}}, 120)) or {}
    entries = widgets.get("widgets") or []
    toast = next((w for w in entries if w.get("widgetName") == "TxtTowerToast"), None)
    box = next((w for w in entries if w.get("widgetName") == "TowerToastBox"), None)
    if toast is None:
        problems.append("WBP_HUD 缺 TxtTowerToast 控件")
    else:
        cls = str((toast.get("widgetClassPath") or {}).get("refPath") or "")
        if cls != "/Script/UMG.TextBlock":
            problems.append("TxtTowerToast 不是 TextBlock：%s" % cls)
        if not toast.get("bIsVariable"):
            problems.append("TxtTowerToast 未暴露为变量")
        wpath = (toast.get("widget") or {}).get("refPath") or (HUD + ":WidgetTree.TxtTowerToast")
        tvis = get_props(mcp, {"refPath": wpath}, ["visibility"]).get("visibility")
        if str(tvis) not in ("HitTestInvisible", "SelfHitTestInvisible"):
            problems.append("TxtTowerToast visibility=%s，应不拦截鼠标（HitTestInvisible）" % tvis)
        tjust = get_props(mcp, {"refPath": wpath}, ["justification"]).get("justification")
        if str(tjust) != "Center":
            problems.append("TxtTowerToast justification=%s，应居中" % tjust)
        tfont = (get_props(mcp, {"refPath": wpath}, ["font"]).get("font") or {})
        if int(tfont.get("size") or 0) < 30:
            problems.append("TxtTowerToast 字号=%s 太小（要求 ≥30，旧版 24）" % tfont.get("size"))
        tcolor = ((get_props(mcp, {"refPath": wpath}, ["colorAndOpacity"]).get("colorAndOpacity") or {}).get("specifiedColor") or {})
    if box is None:
        problems.append("WBP_HUD 缺 TowerToastBox（塔提示没有方框）")
    else:
        bcls = str((box.get("widgetClassPath") or {}).get("refPath") or "")
        if bcls != "/Script/UMG.Border":
            problems.append("TowerToastBox 不是 Border：%s" % bcls)
        bref = (box.get("widget") or {}).get("refPath") or (HUD + ":WidgetTree.TowerToastBox")
        bprops = get_props(mcp, {"refPath": bref}, ["visibility", "background", "brushColor", "padding"])
        if str(bprops.get("visibility")) not in ("HitTestInvisible", "SelfHitTestInvisible"):
            problems.append("TowerToastBox visibility=%s，应不拦截鼠标（HitTestInvisible）" % bprops.get("visibility"))
        bg = bprops.get("background") or {}
        if str(bg.get("drawAs")) != "RoundedBox":
            problems.append("TowerToastBox 背景不是 RoundedBox（复用选项卡圆角框）：%s" % bg.get("drawAs"))
        outline = bg.get("outlineSettings") or {}
        if float(outline.get("width") or 0.0) < 1.0:
            problems.append("TowerToastBox 没有描边（跟选项卡一样应有金边）")
        bc = bprops.get("brushColor") or {}
        try:
            bl = [float(bc.get(k) or 0.0) for k in ("r", "g", "b")]
            ba = float(bc.get("a") or 0.0)
        except Exception:
            bl = [0.0, 0.0, 0.0]; ba = 0.0
        if ba < 0.7 or max(bl) > 0.25:
            problems.append("TowerToastBox 底色不够深/不透：%s" % bc)
        padding = bprops.get("padding") or {}
        if not all(float(padding.get(k) or 0.0) >= 8.0 for k in ("left", "right", "top", "bottom")):
            problems.append("TowerToastBox 内边距太小：%s" % padding)
        if toast is not None:
            parent_ref = toast.get("parent") or {}
            parent_ref = parent_ref.get("refPath") if isinstance(parent_ref, dict) else parent_ref
            if str(parent_ref or "") != bref:
                problems.append("TxtTowerToast 不在 TowerToastBox 里（父控件=%s）" % parent_ref)
            def _lum(rgb):
                vals = []
                for c in rgb:
                    c = max(0.0, min(1.0, float(c)))
                    vals.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
                return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]
            try:
                text_l = _lum([tcolor.get("r") or 0.0, tcolor.get("g") or 0.0, tcolor.get("b") or 0.0])
                box_l = _lum(bl)
                ratio = (max(text_l, box_l) + 0.05) / (min(text_l, box_l) + 0.05)
            except Exception:
                ratio = 0.0
            if ratio < 4.5:
                problems.append("TowerToastBox 文字/底色对比度=%.2f <4.5（不够明显）" % ratio)
        slot = box.get("slot") or {}
        slot_path = slot.get("refPath") if isinstance(slot, dict) else None
        if not slot_path:
            problems.append("TowerToastBox 缺 slot")
        else:
            ld = (get_props(mcp, {"refPath": slot_path}, ["layoutData", "zOrder"]) or {})
            layout = ld.get("layoutData") or {}
            anchors = layout.get("anchors") or {}
            mn = anchors.get("minimum") or {}
            mx = anchors.get("maximum") or {}
            align = layout.get("alignment") or {}
            offsets = layout.get("offsets") or {}
            centered = (abs(float(mn.get("x") or 0.0) - 0.5) < 1e-4 and abs(float(mx.get("x") or 0.0) - 0.5) < 1e-4
                        and abs(float(mn.get("y") or 0.0)) < 1e-4 and abs(float(mx.get("y") or 0.0)) < 1e-4
                        and abs(float(align.get("x") or 0.0) - 0.5) < 1e-4 and abs(float(align.get("y") or 0.0)) < 1e-4
                        and 0.0 <= float(offsets.get("top") or 0.0) <= 48.0)
            if not centered:
                problems.append("TowerToastBox 未锚定顶部居中（anchors=%s alignment=%s offsets=%s）" % (mn, align, offsets))
            if int(ld.get("zOrder") or 0) < 1:
                problems.append("TowerToastBox zOrder=%s，应压在普通内容之上" % ld.get("zOrder"))
    src = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishRunLibrary.cpp").read_text(encoding="utf-8-sig")
    for token in ("GetMoveSpeedDisplay", "FMath::RoundToDouble(EffectiveSpeed / 10.0) / 10.0",
                  "FinalBossSpawnTime + FMath::Max(BossCountdownSeconds, 0.0) - Elapsed",
                  "Elapsed - LastSpawnTime >= TowerToastSeconds", "目标塔出现（%d/%d）"):
        if token not in src:
            problems.append("BigFishRunLibrary 缺 %s" % token)
    weapon_src = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8-sig")
    for token in ("吸血 +%.1f%%/级，单次上限 %.1f 点，每秒上限 %.1f 点", "吸血 +%.1f%%/层，加法叠加"):
        if token not in weapon_src:
            problems.append("BigFishWeaponLibrary 吸血文案格式缺 %s" % token)
    from formal_defaults import FORMAL_CFG
    if FORMAL_CFG.get("TowerToastSeconds") != 5.0:
        problems.append("FORMAL_CFG.TowerToastSeconds=%s，应为 5.0" % FORMAL_CFG.get("TowerToastSeconds"))
    cfg = get_props(mcp, {"refPath": "/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C"}, ["TowerToastSeconds"])
    if cfg.get("TowerToastSeconds") != 5.0:
        problems.append("BP_GameConfig.TowerToastSeconds=%s，应为 5.0" % cfg.get("TowerToastSeconds"))
    print("R6_137_UI vars=3 toast=%s build_fill=%d apply_tokens=%d 问题=%d" % (
        toast is not None, build.count("BigFish|Run|FillHUDShowValues"),
        sum(1 for t in ("GetMoveSpeedDisplay", "GetTimeRemaining", "GetTowerToastIndex", "FormatTowerToast", "GetTxtTowerToast") if t in apply_dsl),
        len(problems)), flush=True)
    return problems


def player_model_uv_check(mcp):
    import player_uv_check

    return player_uv_check.gate_check()


def body_facing_check(mcp):
    problems = []
    PLAYER = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
    for graph in ("UpdateRunAnim", "UpdateIdleAnim"):
        infos = _infos(mcp, PLAYER, graph)
        by = _by(infos)
        def _pin(info, name, direction):
            key = "output_pins" if direction == "output" else "input_pins"
            for p in (info or {}).get(key) or []:
                if str(p.get("name")) == name:
                    return p
            return None
        def _src(info, name):
            p = _pin(info, name, "input")
            cs = (p or {}).get("connected_pins") or []
            return str((cs[0].get("node") or {}).get("refPath") or "") if cs else ""
        def _has_yaw90(ref, depth=0):
            if depth > 4:
                return False
            info = by.get(ref)
            if not info:
                return False
            if _tail(info.get("type_id")) == "MakeRotator":
                p = _pin(info, "Yaw", "input")
                if p is None or (p.get("connected_pins") or []):
                    return False
                try:
                    return abs(float(p.get("value") or 0.0) - 90.0) <= 1e-3
                except Exception:
                    return False
            if _tail(info.get("type_id")) == "CombineRotators":
                return _has_yaw90(_src(info, "A"), depth + 1) or _has_yaw90(_src(info, "B"), depth + 1)
            return False
        sets = []
        for ref, info in by.items():
            if _tail(info.get("type_id")) != "SetWorldRotation":
                continue
            sp = _pin(info, "self", "input")
            cs = (sp or {}).get("connected_pins") or []
            if any(_tail((by.get(str((c.get("node") or {}).get("refPath") or "")) or {}).get("type_id")) == "GetBodyMesh" for c in cs):
                sets.append((ref, info))
        if not sets:
            problems.append("%s 没有对 BodyMesh 的 SetWorldRotation（朝向不会写到模型上）" % graph)
        for ref, info in sets:
            if not _has_yaw90(_src(info, "NewRotation")):
                problems.append("%s.%s 的 BodyMesh 世界旋转没有叠加 +90° Yaw（模型视觉正面=本地 -Y，actor 前向=+X）" % (graph, ref.rsplit(".", 1)[-1]))
    imp = (ROOT / "Tools" / "import_135_dafeiyu_r6.py").read_text(encoding="utf-8-sig")
    if "ue[:, 1] = -wp[:, 2] * 100.0" not in imp or "ue[:, 0] = wp[:, 0] * 100.0" not in imp:
        problems.append("import_135_dafeiyu_r6.py 的坐标映射变了：glTF +Z 正面不再映到 UE -Y（模型轴修正的 90° 依据失效）")
    print("BODY_FACING graphs=2 model_front=-Y offset_yaw=90 问题=%d" % len(problems), flush=True)
    return problems


def tower_healthbar_check(mcp):
    problems = []
    TB = "/Game/Game/UI/WBP_TowerHPBar.WBP_TowerHPBar"
    try:
        exists = bool(unwrap(mcp.call(TS_ASSET, "exists", {"path": "/Game/Game/UI/WBP_TowerHPBar"}, 60)))
    except Exception:
        exists = False
    if not exists:
        return ["缺 WBP_TowerHPBar 资产"]
    ws = (unwrap(mcp.call(TS_UMG, "GetWidgets", {"widgetBlueprint": {"refPath": TB}}, 120)) or {}).get("widgets") or []
    byname = {w.get("widgetName"): w for w in ws}
    bar = byname.get("BarHP")
    txt = byname.get("TxtHP")
    if bar is None:
        problems.append("WBP_TowerHPBar 缺血条 BarHP")
    elif str((bar.get("widgetClassPath") or {}).get("refPath") or "") != "/Script/UMG.ProgressBar":
        problems.append("WBP_TowerHPBar.BarHP 不是 ProgressBar")
    if txt is None:
        problems.append("WBP_TowerHPBar 缺数字 TxtHP")
    else:
        tp = get_props(mcp, txt.get("widget"), ["font", "text"])
        font = tp.get("font") or {}
        if int(font.get("size") or 0) < 16:
            problems.append("WBP_TowerHPBar.TxtHP 字号=%s 太小" % font.get("size"))
        if not tp.get("text"):
            problems.append("WBP_TowerHPBar.TxtHP 没有默认文本（数字显示不出来）")
    cdo = "/Game/Game/Towers/BP_TargetTower.Default__BP_TargetTower_C"
    cls = get_props(mcp, {"refPath": cdo}, ["TowerHealthBarClass"]).get("TowerHealthBarClass")
    cls_ref = cls.get("refPath") if isinstance(cls, dict) else ""
    if "WBP_TowerHPBar" not in str(cls_ref):
        problems.append("BP_TargetTower.TowerHealthBarClass=%s，未指向 WBP_TowerHPBar" % cls_ref)
    comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": {"refPath": cdo}}, 60)) or []
    hb = next((c for c in comps if "TowerHealthBar" in ref_path(c)), None)
    if hb is None:
        problems.append("BP_TargetTower 没有 TowerHealthBar 组件（C++ UWidgetComponent）")
    else:
        hp = get_props(mcp, hb, ["drawSize", "relativeLocation"])
        ds = hp.get("drawSize") or {}
        if float(ds.get("x") or 0.0) < 160.0 or float(ds.get("y") or 0.0) < 32.0:
            problems.append("塔血条 drawSize=%s 太小，读不清" % ds)
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishTargetTower.cpp").read_text(encoding="utf-8-sig")
    for token in ("CreateDefaultSubobject<UWidgetComponent>(TEXT(\"TowerHealthBar\"))", "SetWidgetSpace(EWidgetSpace::Screen)",
                  "TxtHP", "BarHP", "SetPercent", "%d/%d", "Health / MaxHealth", "TowerHealthBarWidget = Widget"):
        if token not in cpp:
            problems.append("BigFishTargetTower.cpp 缺 %s" % token)
    if cpp.count("RefreshTowerHealthBar();") < 3:
        problems.append("BigFishTargetTower.cpp 的 RefreshTowerHealthBar 没接在生成/初始化/受击上")
    print("TOWER_HEALTHBAR bar=1 txt=1 widget=1 问题=%d" % len(problems), flush=True)
    return problems

def round2_static_check(mcp):
    problems = []
    for name, fn in (("三选一卡面文本", levelup_text_check), ("三选一卡面布局", levelup_layout_check), ("HUD 布局", hud_layout_check), ("HUD 经验条", xpbar_check), ("敌人血条门控", enemy_hpbar_check), ("血条吸顶跟随", hpbar_anchor_check), ("性能采样接线", perf_wiring_check), ("UpdateAnim 失效Body守卫", updateanim_body_check), ("GameMode Cast 空值守卫", enemy_cast_check), ("对局等级不封顶", level_uncap_check), ("经验曲线 XPToNext", xp_curve_check), ("无限等级与经验文本", unlimited_level_xp_check), ("卡池抽空不弹窗不报错", pool_empty_check), ("仅玩家方向弹道", aim_check), ("战斗门控统一入口", combat_gate_check), ("相机俯角75度", camera_check), ("草地贴图地面", grass_check), ("低光照与玩家圆影", lighting_check), ("四周围墙与刷怪夹紧", walls_check), ("刷怪圆心与安全距离", spawn_safety_check), ("地标镜头与玩家反馈", decor_check), ("玩家基础移速500", speed_check), ("前期刷怪提速配置", spawn_pacing_formal_check), ("小地图接线与布局", minimap_wiring_check), ("镰刀排布与WASD朝向接线", blade_formation_static_check), ("暂停菜单与冻结接线", pause_menu_check), ("输入与朝向分离", input_facing_static_check), ("基础战斗数值与有限射程", base_combat_check), ("受击表现与命中音效", hit_feedback_check), ("武器正式模型与朝向", weapon_models_check), ("冲击波环形特效", shockwave_fx_static_check), ("逐卡审计与饱和门槛", upgrade_audit_static_check), ("15分钟时间线与Boss倒计时", timeline_countdown_check), ("八塔进度HUD", tower_hud_check), ("玩家新模型与落地", player_model_check), ("玩家模型UV与源GLB一致", player_model_uv_check), ("经验球外观与50cm入账", xp_orb_check.static_check), ("GPT 技能 25 字段", gpt_skill_gate.config_check), ("R6 UI 收口（移速显示/全局倒计时/塔提示/吸血文案）", r6_137_ui_check), ("玩家身体朝向与瞄准/速度一致（90°模型轴）", body_facing_check), ("塔血条与血量数字", tower_healthbar_check)):
        try:
            got = fn(mcp)
        except McpError as exc:
            got = ["%s 核对连不上 MCP，判 FAIL（读不到不兜底）：%s" % (name, str(exc)[:160])]
        except Exception as exc:
            got = ["%s 核对异常：%s" % (name, str(exc)[:160])]
        for text in got:
            problems.append("[%s] %s" % (name, text))
    return problems


if __name__ == "__main__":
    from mcp_ue import Mcp

    m = Mcp(client_name="round2-static")
    m.initialize()
    probs = round2_static_check(m)
    for p in probs:
        print("FAIL", p)
    print("ROUND2_STATIC", "PASS" if not probs else "FAIL", "problems=%d" % len(probs))
    raise SystemExit(0 if not probs else 1)
