# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_ue import TS_BP, TS_UMG, TS_ACTOR, McpError, find_actors, get_props, load_level, set_props, unwrap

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
        if not (280.0 <= h <= 320.0):
            problems.append("第 %d 张卡高 %.0f 应在 280-320" % (i + 1, h))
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
            if got.get("autoWrapText") is not False:
                problems.append("第 %d 张卡 %s 自动换行未关闭（%s）" % (i + 1, kind, got.get("autoWrapText")))
            slot_ref = base + ("Card%d.VerticalBoxSlot_%d" % (i, slot_idx) if slot_idx is not None else "BtnPick%d.ButtonSlot_0" % i)
            salign = get_props(mcp, {"refPath": slot_ref}, ["horizontalAlignment"]).get("horizontalAlignment")
            if slot_idx is not None and salign not in ("HAlign_Fill", "HAlign_Center"):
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
        if _tail(branch.get("type_id")) != "Branch" or ">=" not in str(cinfo.get("type_id") or "") or a_name != "EnemyKind" or b_val != "4":
            problems.append("InitEnemyData 血条生成没被 EnemyKind>=4 门控（spawn上游=%s cond=%s A=%s B=%s）" % (_tail(branch.get("type_id")), _tail(cinfo.get("type_id")), a_name, b_val))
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
    for tok in ("RecordPerfFrame", "PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks", "TickEnemy", "ApplyEnemyBodyAnim"):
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


def pool_empty_check(mcp):
    problems = []
    GM_BP = "/Game/Game/Core/BP_GameMode.BP_GameMode"
    cpp = (ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp").read_text(encoding="utf-8")
    i = cpp.find("if (Pool.Num() == 0)")
    block = cpp[i:i + 160] if i >= 0 else ""
    if i < 0 or "return false" not in block[:120] or "UE_LOG" in block[:120]:
        problems.append("FillUpgradeOptions 卡池抽空不是静默 return false（或仍写 Error 日志）")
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
    aim_ok = False
    for ref, info in by.items():
        if _tail(info.get("type_id")) != "SelectVector":
            continue
        a, _ = _pin_src(by, ref, "A")
        if _vname((by.get(a) or {}).get("type_id")) == "AimDirection":
            b, _ = _pin_src(by, ref, "B")
            picka, _ = _pin_src(by, ref, "bPickA")
            b_tail = _tail((by.get(b) or {}).get("type_id"))
            picka_name = _vname((by.get(picka) or {}).get("type_id"))
            if b_tail == "SelectVector" and picka_name == "bAimHasBeenSet":
                aim_ok = True
    if not aim_ok:
        problems.append("FireOpeningShot 基准方向不是 SelectVector(AimDirection, 最后朝向/速度方向, bAimHasBeenSet)")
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


def grass_check(mcp):
    import time

    problems = []
    mat_ref = "/Game/Game/Art/M_Grass_Green.M_Grass_Green"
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
    mats = []
    if not floor:
        problems.append("L_Arena 找不到 Floor")
    else:
        comps = unwrap(mcp.call(TS_ACTOR, "get_components", {"actor": floor}, 60)) or []
        comp = next((c for c in comps if "StaticMeshComponent" in str(c.get("refPath"))), None)
        props = get_props(mcp, comp, ["overrideMaterials", "OverrideMaterials"]) if comp else {}
        mats = props.get("OverrideMaterials") or props.get("overrideMaterials") or []
        paths = [str(v.get("refPath") if isinstance(v, dict) else v) for v in mats]
        if not any("M_Grass_Green" in p for p in paths):
            problems.append("L_Arena Floor 材质不是 M_Grass_Green（现为 %s）" % paths)
    color = None
    try:
        exprs = unwrap(mcp.call("editor_toolset.toolsets.material.MaterialTools", "get_expressions", {"material_or_function": {"refPath": mat_ref}}, 60)) or []
        expr = next(((e.get("refPath") if isinstance(e, dict) else e) for e in exprs if "Constant3Vector" in str(e.get("refPath") if isinstance(e, dict) else e)), None)
        if not expr:
            problems.append("M_Grass_Green 缺 BaseColor 颜色表达式")
        else:
            c = (get_props(mcp, {"refPath": expr}, ["constant", "Constant"]).get("constant") or get_props(mcp, {"refPath": expr}, ["Constant"]).get("Constant") or {})
            color = (round(float(c.get("r", 0)), 2), round(float(c.get("g", 0)), 2), round(float(c.get("b", 0)), 2))
            if not (color[1] > color[0] and color[1] > color[2]):
                problems.append("M_Grass_Green 基色不是绿色 %s" % (color,))
    except Exception as exc:
        problems.append("M_Grass_Green 读不到：%s" % str(exc)[:120])
    print("GRASS material=%s base=%s 问题=%d" % (str(mats[0].get("refPath") if mats and isinstance(mats[0], dict) else mats), color, len(problems)), flush=True)
    return problems


def walls_check(mcp):
    import time

    problems = []
    try:
        load_level(mcp, "/Game/Game/Maps/L_Arena")
    except Exception:
        pass
    time.sleep(0.8)
    walls = {}
    for a in find_actors(mcp, actor_type="/Script/Engine.StaticMeshActor"):
        try:
            lab = str(unwrap(mcp.call(TS_ACTOR, "get_label", {"actor": a}, 30)) or "").strip()
        except Exception:
            lab = ""
        if lab.startswith("Wall_"):
            t = unwrap(mcp.call(TS_ACTOR, "get_actor_transform", {"actor": a}, 30)) or {}
            walls[lab] = (t.get("location") or {}, t.get("scale") or {})
    specs = {"Wall_East": ("x", 4050.0, "y"), "Wall_West": ("x", -4050.0, "y"), "Wall_North": ("y", 4050.0, "x"), "Wall_South": ("y", -4050.0, "x")}
    for name, (axis, expect, other) in specs.items():
        if name not in walls:
            problems.append("L_Arena 缺墙 " + name)
            continue
        loc, sc = walls[name]
        if abs(float(loc.get(axis, 0.0)) - expect) > 1.0:
            problems.append("%s 位置 %s=%.1f 应为 %.0f" % (name, axis, float(loc.get(axis, 0.0)), expect))
        if abs(float(loc.get(other, 0.0))) > 1.0:
            problems.append("%s 偏离中线 %s=%.1f" % (name, other, float(loc.get(other, 0.0))))
        long_axis = "y" if axis == "x" else "x"
        if float(sc.get("z", 0.0)) < 2.0 or float(sc.get(long_axis, 0.0)) < 80.0:
            problems.append("%s 尺寸不够（scale=%s）" % (name, sc))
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
    print("WALLS walls=%d clamp_axes=%d 问题=%d" % (len(walls), len(wired), len(problems)), flush=True)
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


def round2_static_check(mcp):
    problems = []
    for name, fn in (("三选一卡面文本", levelup_text_check), ("三选一卡面布局", levelup_layout_check), ("HUD 布局", hud_layout_check), ("HUD 经验条", xpbar_check), ("敌人血条门控", enemy_hpbar_check), ("血条吸顶跟随", hpbar_anchor_check), ("性能采样接线", perf_wiring_check), ("UpdateAnim 失效Body守卫", updateanim_body_check), ("GameMode Cast 空值守卫", enemy_cast_check), ("对局等级不封顶", level_uncap_check), ("经验曲线 XPToNext", xp_curve_check), ("卡池抽空不弹窗不报错", pool_empty_check), ("仅玩家方向弹道", aim_check), ("相机俯角75度", camera_check), ("绿色草地地面", grass_check), ("四周围墙与刷怪夹紧", walls_check), ("刷怪圆心与安全距离", spawn_safety_check)):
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
