# -*- coding: utf-8 -*-
from __future__ import annotations


def parse_layout_report(text: str) -> list[dict]:
    rows = []
    for line in str(text or "").splitlines():
        fields = {}
        for part in line.split("|"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            fields[key.strip()] = value.strip()
        if "kind" not in fields:
            continue
        try:
            rows.append({
                "card": int(fields.get("card", "-1")),
                "kind": fields["kind"],
                "text": fields.get("text", ""),
                "ax": float(fields.get("ax", 0.0)),
                "ay": float(fields.get("ay", 0.0)),
                "aw": float(fields.get("aw", 0.0)),
                "ah": float(fields.get("ah", 0.0)),
                "dw": float(fields.get("dw", 0.0)),
                "dh": float(fields.get("dh", 0.0)),
            })
        except ValueError:
            continue
    return rows


def _rows(rows, card, kind):
    return [r for r in rows if r["card"] == card and r["kind"] == kind]


def _overlap(a, b):
    ox = min(a["ax"] + a["aw"], b["ax"] + b["bw"]) - max(a["ax"], b["ax"])
    oy = min(a["ay"] + a["ah"], b["ay"] + b["bh"]) - max(a["ay"], b["ay"])
    return max(0.0, ox), max(0.0, oy)


def _box(row):
    return {**row, "bw": row["aw"], "bh": row["ah"]}


def layout_problems(rows: list[dict], max_lines_expect: int | None = None) -> list[str]:
    problems = []
    first_cards = _rows(rows, 0, "Card")
    scale = first_cards[0]["aw"] / 380.0 if first_cards and first_cards[0]["aw"] > 1.0 else 1.0
    if abs(scale - 1.0) > 0.001:
        rows = [{**r, **{k: r[k] / scale for k in ("ax", "ay", "aw", "ah")}} for r in rows]
    viewport = next((r for r in rows if r["kind"] == "Viewport"), None)
    if viewport is None or viewport["aw"] <= 0 or viewport["ah"] <= 0:
        problems.append("缺 Viewport 尺寸")
    title_kinds = ("Title", "Desc", "Lv", "Pick")
    card_heights = []
    for card in range(3):
        card_row = _rows(rows, card, "Card")
        box_row = _rows(rows, card, "CardBox")
        button_row = _rows(rows, card, "Button")
        if not card_row or not box_row or not button_row:
            problems.append("%d 卡缺几何：Card=%d CardBox=%d Button=%d" % (
                card + 1, len(card_row), len(box_row), len(button_row)))
            continue
        card_box, content_box, button = card_row[0], box_row[0], button_row[0]
        card_heights.append(card_box["ah"])
        if abs(card_box["aw"] - 380.0) > 2.0:
            problems.append("%d 卡宽 %.1f 应为 380" % (card + 1, card_box["aw"]))
        if card_box["ah"] < 180.0:
            problems.append("%d 卡高 %.1f 小于 180" % (card + 1, card_box["ah"]))
        if viewport:
            if card_box["ax"] < -0.5 or card_box["ax"] + card_box["aw"] > viewport["aw"] + 0.5:
                problems.append("%d 卡横向越出视口" % (card + 1))
            if card_box["ay"] < -0.5 or card_box["ay"] + card_box["ah"] > viewport["ah"] + 0.5:
                problems.append("%d 卡纵向越出视口" % (card + 1))
        left_limit = content_box["ax"] + 19.0
        right_limit = content_box["ax"] + content_box["aw"] - 19.0
        top_limit = content_box["ay"] + 1.0
        bottom_limit = content_box["ay"] + content_box["ah"] - 1.0
        texts = []
        for kind in title_kinds:
            items = _rows(rows, card, kind)
            if not items:
                problems.append("%d 卡缺 %s 文本块" % (card + 1, kind))
                continue
            item = items[0]
            if not item["text"].strip():
                problems.append("%d 卡 %s 文本为空" % (card + 1, kind))
            if item["dw"] > item["aw"] + 0.5:
                problems.append("%d 卡 %s 文字渲染宽 %.1f 超出文本框宽 %.1f（裁切/溢出）" % (
                    card + 1, kind, item["dw"], item["aw"]))
            if item["dh"] > item["ah"] + 0.5:
                problems.append("%d 卡 %s 文字渲染高 %.1f 超出文本框高 %.1f（裁切/溢出）" % (
                    card + 1, kind, item["dh"], item["ah"]))
            if item["ax"] < left_limit - 0.5 or item["ax"] + item["aw"] > right_limit + 0.5:
                problems.append("%d 卡 %s 文本框越出卡内边界 %.1f..%.1f（文本 %.1f..%.1f）" % (
                    card + 1, kind, left_limit, right_limit, item["ax"], item["ax"] + item["aw"]))
            if item["ay"] < top_limit - 0.5 or item["ay"] + item["ah"] > bottom_limit + 0.5:
                problems.append("%d 卡 %s 文本框越出卡的上下边界 %.1f..%.1f" % (
                    card + 1, kind, top_limit, bottom_limit))
            texts.append((kind, item))
        if title_kinds[0] and texts:
            ordered = [i for _k, i in texts]
            for i in range(len(ordered)):
                for j in range(i + 1, len(ordered)):
                    ox, oy = _overlap(_box(ordered[i]), _box(ordered[j]))
                    if ox > 1.0 and oy > 1.0:
                        problems.append("%d 卡文本块重叠：%s/%s" % (
                            card + 1, texts[i][0], texts[j][0]))
            for kind, item in texts:
                if kind == "Pick":
                    if (item["ax"] < button["ax"] - 0.5 or item["ax"] + item["aw"] > button["ax"] + button["aw"] + 0.5
                            or item["ay"] < button["ay"] - 0.5 or item["ay"] + item["ah"] > button["ay"] + button["ah"] + 0.5):
                        problems.append("%d 卡按钮文字越出按钮" % (card + 1))
                    continue
                ox, oy = _overlap(_box(item), _box(button))
                if ox > 1.0 and oy > 1.0:
                    problems.append("%d 卡 %s 文本压到按钮（重叠 %.1f×%.1f）" % (
                        card + 1, kind, ox, oy))
        if button["ax"] < card_box["ax"] - 0.5 or button["ax"] + button["aw"] > card_box["ax"] + card_box["aw"] + 0.5:
            problems.append("%d 卡按钮越出卡片横向" % (card + 1))
        if button["ay"] < card_box["ay"] - 0.5 or button["ay"] + button["ah"] > card_box["ay"] + card_box["ah"] + 0.5:
            problems.append("%d 卡按钮越出卡片纵向" % (card + 1))
    if len(card_heights) == 3 and max(card_heights) - min(card_heights) > 1.0:
        problems.append("三张卡不等高：%s" % [round(value, 1) for value in card_heights])
    return problems


def parse_hud_report(text: str) -> list[dict]:
    rows = []
    for line in str(text or "").splitlines():
        fields = {}
        for part in line.split("|"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            fields[key.strip()] = value.strip()
        if "kind" not in fields:
            continue
        try:
            rows.append({
                "kind": fields["kind"],
                "text": fields.get("text", ""),
                "vis": fields.get("vis", ""),
                "ax": float(fields.get("ax", 0.0)),
                "ay": float(fields.get("ay", 0.0)),
                "aw": float(fields.get("aw", 0.0)),
                "ah": float(fields.get("ah", 0.0)),
                "dw": float(fields.get("dw", 0.0)),
                "dh": float(fields.get("dh", 0.0)),
            })
        except ValueError:
            continue
    return rows


def _hud_dpi_scale(width: float, height: float) -> float:
    short = min(width, height)
    keys = ((480.0, 0.444), (720.0, 0.666), (1080.0, 1.0), (8640.0, 8.0))
    if short <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if short <= t1:
            return v0 + (short - t0) * (v1 - v0) / (t1 - t0)
    return keys[-1][1]


def toast_layout_problems(rows: list[dict]) -> list[str]:
    problems = []
    viewport = next((r for r in rows if r["kind"] == "Viewport"), None)
    root = next((r for r in rows if r["kind"] == "RootCanvas"), None)
    box = next((r for r in rows if r["kind"] == "TowerToastBox"), None)
    text = next((r for r in rows if r["kind"] == "TxtTowerToast"), None)
    if viewport is None or viewport["aw"] <= 0 or viewport["ah"] <= 0:
        return ["缺 Viewport 尺寸"]
    if box is None:
        return ["UMG 没有 TowerToastBox 几何"]
    dpi = _hud_dpi_scale(viewport["aw"], viewport["ah"])
    frame = root if root is not None else {"ax": 0.0, "ay": 0.0, "aw": viewport["aw"], "ah": viewport["ah"]}
    if root is None:
        problems.append("报告缺 RootCanvas 几何（位置无法归一）")
    design_w = box["aw"] / dpi
    design_h = box["ah"] / dpi
    if design_w < 200.0:
        problems.append("提示方框设计宽 %.1f 太小" % design_w)
    if design_h < 56.0:
        problems.append("提示方框设计高 %.1f 太小（字号/行高不够）" % design_h)
    if abs(box["dw"] - design_w) > 2.0 or abs(box["dh"] - design_h) > 2.0:
        problems.append("方框未按内容自动撑开：desired %.1fx%.1f vs allotted 设计 %.1fx%.1f" % (box["dw"], box["dh"], design_w, design_h))
    center_x = box["ax"] + box["aw"] / 2.0
    frame_center = frame["ax"] + frame["aw"] / 2.0
    if abs(center_x - frame_center) > 4.0:
        problems.append("提示方框未水平居中：%.1f vs %.1f" % (center_x, frame_center))
    rel_top = box["ay"] - frame["ay"]
    if rel_top < -0.5 or rel_top > 96.0:
        problems.append("提示方框距 HUD 顶 %.1f 不在 0..96（设计单位）" % rel_top)
    if box["ax"] < frame["ax"] - 0.5 or box["ax"] + box["aw"] > frame["ax"] + frame["aw"] + 0.5:
        problems.append("提示方框横向越出 HUD")
    if box["vis"] not in ("HitTestInvisible", "SelfHitTestInvisible"):
        problems.append("提示方框 vis=%s 会拦截鼠标" % box["vis"])
    if text is None:
        problems.append("UMG 没有 TxtTowerToast 几何")
    else:
        if text["dw"] > text["aw"] / dpi + 0.5:
            problems.append("提示文字渲染宽 %.1f 超出文本框宽 %.1f（设计单位）" % (text["dw"], text["aw"] / dpi))
        if text["dh"] > text["ah"] / dpi + 0.5:
            problems.append("提示文字渲染高 %.1f 超出文本框高 %.1f（设计单位）" % (text["dh"], text["ah"] / dpi))
        if text["ah"] / dpi < 28.0:
            problems.append("提示文字框设计高 %.1f 太小（字号/行高不够）" % (text["ah"] / dpi))
        if (text["ax"] < box["ax"] - 0.5 or text["ax"] + text["aw"] > box["ax"] + box["aw"] + 0.5
                or text["ay"] < box["ay"] - 0.5 or text["ay"] + text["ah"] > box["ay"] + box["ah"] + 0.5):
            problems.append("提示文字越出方框")
        if text["vis"] not in ("HitTestInvisible", "SelfHitTestInvisible"):
            problems.append("提示文字 vis=%s 会拦截鼠标" % text["vis"])
    return problems
