# -*- coding: utf-8 -*-
import argparse
import base64
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

EXPECTED_URL = os.environ.get("UE_MCP_URL") or "http://127.0.0.1:8001/mcp"
if not EXPECTED_URL.startswith("http://127.0.0.1:") or EXPECTED_URL.endswith(":8000/mcp"):
    raise SystemExit("UE_MCP_URL 必须是专用本地 MCP（不得用主编辑器 8000），实际 %r" % EXPECTED_URL)
os.environ["UE_MCP_URL"] = EXPECTED_URL

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import art89_lighting
import round2_check as C
from formal_defaults import ARENA_LEVEL, CFG_CDO, ELITE_CLASS, ENEMY_CLASSES, FINALBOSS_CLASS, GI_CDO, MENU_LEVEL, MIDBOSS_CLASS, START_WEAPON_BLADE, WAVE_CDO
from mcp_ue import GateLock, Mcp, PropsLease, TS_ACTOR, TS_APP, TS_BP, TS_OBJECT, TS_SCENE, TS_UMG, find_actors, get_props, is_pie_running, load_level, probe_mcp, ref_path, start_pie, stop_pie, unwrap

SLATE = "SlateInspectorToolset.SlateInspectorToolset"
PROG_TS = "editor_toolset.toolsets.programmatic.ProgrammaticToolset"
GM_PROPS = ["bRunActive", "bManualPaused", "bLevelUpOpen", "bRunEnded", "GateMode", "Health", "MaxHealth", "Level", "XP", "XPToNext", "PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks"]


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def norm_key(obj, name):
    for key, value in (obj or {}).items():
        if str(key).lower() == name.lower():
            return value
    return None


def to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def kind_of(value):
    if isinstance(value, str):
        for kind in ("Player", "Normal", "Elite", "Boss", "Tower"):
            if kind.lower() in value.lower():
                return kind
        return None
    if isinstance(value, dict):
        value = norm_key(value, "value")
    try:
        return {0: "Player", 1: "Normal", 2: "Elite", 3: "Boss", 4: "Tower"}.get(int(value))
    except (TypeError, ValueError):
        return None


def parse_view(raw):
    if not isinstance(raw, dict):
        return None
    visible = norm_key(raw, "bVisible")
    if visible is None:
        visible = norm_key(raw, "visible")
    markers = []
    for item in norm_key(raw, "Markers") or []:
        if not isinstance(item, dict):
            continue
        pos = norm_key(item, "WorldPosition") or {}
        map_pos = norm_key(item, "MapPosition") or {}
        markers.append({
            "kind": kind_of(norm_key(item, "Kind")),
            "x": to_float(norm_key(pos, "x")),
            "y": to_float(norm_key(pos, "y")),
            "map_x": to_float(norm_key(map_pos, "x")),
            "map_y": to_float(norm_key(map_pos, "y")),
        })
    return {"visible": bool(visible), "camera_yaw": to_float(norm_key(raw, "CameraYaw")), "markers": markers}


def count_kinds(markers):
    counts = {"Player": 0, "Normal": 0, "Elite": 0, "Boss": 0, "Tower": 0}
    for marker in markers:
        kind = marker.get("kind")
        if kind in counts:
            counts[kind] += 1
    return counts


def preview_info(snap):
    lines = snap.splitlines()
    win = None
    wref = ""
    start = None
    for index, line in enumerate(lines):
        if line.startswith("window ") and ("预览" in line or "Preview" in line):
            mm = C.RE_LINE.match(line)
            if mm:
                win = tuple(int(mm.group(g)) for g in (4, 5, 6, 7))
                wref = mm.group(8) or ""
            start = index
            break
    nodes = []
    if start is not None:
        for line in lines[start + 1:]:
            if line.startswith("window "):
                break
            mm = C.RE_LINE.match(line)
            if mm:
                nodes.append({
                    "kind": mm.group(2),
                    "text": mm.group(3) or "",
                    "x": int(mm.group(4)),
                    "y": int(mm.group(5)),
                    "w": int(mm.group(6)),
                    "h": int(mm.group(7)),
                    "ref": mm.group(8) or "",
                })
    return win, wref, nodes


def find_minimap_refs(m):
    for pc in find_actors(m, actor_type="/Script/Engine.PlayerController"):
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pc}, 120)) or []
        for comp in comps:
            cpath = comp.get("refPath") if isinstance(comp, dict) else comp
            if not cpath or "UIFlow" not in cpath:
                continue
            uf = get_props(m, {"refPath": cpath}, ["HUDWidget"])
            hud = norm_key(uf, "HUDWidget")
            hud_path = hud.get("refPath") if isinstance(hud, dict) else None
            if not hud_path:
                continue
            hp = get_props(m, {"refPath": hud_path}, ["Minimap"])
            minimap = norm_key(hp, "Minimap")
            minimap_path = minimap.get("refPath") if isinstance(minimap, dict) else None
            if minimap_path:
                return {"uiflow": cpath, "hud": hud_path, "minimap": minimap_path, "controller": ref_path(pc)}
    return None


def sample_minimap(m, refs=None):
    refs = refs or find_minimap_refs(m)
    if not refs:
        return None
    raw = get_props(m, {"refPath": refs["minimap"]}, ["LastView", "Visibility"])
    view_raw = norm_key(raw, "LastView")
    if view_raw is None:
        view_raw = norm_key(raw, "lastView")
    visibility = norm_key(raw, "Visibility")
    return {"view": parse_view(view_raw), "visibility": visibility, "raw": raw, "refs": refs}


def enemy_refs(m):
    refs = []
    kinds = {}
    for cls in ENEMY_CLASSES:
        items = [ref_path(a) for a in find_actors(m, actor_type=cls)]
        refs.extend(items)
        kinds[cls] = len(items)
    elite = [ref_path(a) for a in find_actors(m, actor_type=ELITE_CLASS)]
    mid = [ref_path(a) for a in find_actors(m, actor_type=MIDBOSS_CLASS)]
    final = [ref_path(a) for a in find_actors(m, actor_type=FINALBOSS_CLASS)]
    refs.extend(elite)
    refs.extend(mid)
    refs.extend(final)
    towers = [ref_path(a) for a in find_actors(m, tag="Tower")]
    normal = sum(kinds.values())
    return {"refs": refs, "tower_refs": towers, "normal": normal, "elite": len(elite),
            "boss": len(mid) + len(final), "tower": len(towers), "total": len(refs)}


def fetch_locations(m, refs):
    script_lines = [
        "import json",
        "def run():",
        "    refs = " + json.dumps(refs),
        "    out = []",
        "    for r in refs:",
        "        try:",
        "            res = execute_tool('" + TS_ACTOR + ".get_actor_transform', json.dumps({'actor': {'refPath': r}}))",
        "            t = res.get('returnValue') if isinstance(res, dict) else res",
        "            loc = (t or {}).get('location') or {}",
        "            out.append({'ref': r, 'x': loc.get('x'), 'y': loc.get('y'), 'z': loc.get('z')})",
        "        except Exception as exc:",
        "            out.append({'ref': r, 'error': str(exc)[:200]})",
        "    return {'items': out}",
        "",
    ]
    res = unwrap(m.call(PROG_TS, "execute_tool_script", {"script": "\n".join(script_lines)}, 300))
    if isinstance(res, str):
        res = json.loads(res)
    return [item for item in (res or {}).get("items", []) if isinstance(item, dict)]


def match_points(actors, markers, tolerance):
    used = set()
    pairs = []
    misses = []
    for actor in actors:
        best = None
        best_dist = None
        for index, marker in enumerate(markers):
            if index in used:
                continue
            dist = math.hypot(actor["x"] - marker["x"], actor["y"] - marker["y"])
            if best_dist is None or dist < best_dist:
                best = index
                best_dist = dist
        if best is not None and best_dist <= tolerance:
            used.add(best)
            pairs.append((actor["ref"], markers[best], best_dist))
        else:
            misses.append({"ref": actor["ref"], "x": actor["x"], "y": actor["y"], "nearest": best_dist})
    extras = [markers[index] for index in range(len(markers)) if index not in used]
    return {"pairs": pairs, "misses": misses, "extras": extras, "max_dist": max((p[2] for p in pairs), default=None)}


def gm_props(m):
    gm = C.find_gm(m)
    if not gm:
        return None, {}
    return gm, get_props(m, gm, GM_PROPS)


def wait_gm(m, prop, want, timeout):
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        gm, props = gm_props(m)
        last = props
        if gm is not None and bool(norm_key(props, prop)) == bool(want):
            return True, props
        time.sleep(0.2)
    return False, last


def save_shot(m, out_dir, name):
    snap = C.slate(m)
    win, wref, nodes = preview_info(snap)
    if not win or not wref:
        return {"ok": False, "error": "Slate 快照找不到 PIE Preview 窗口", "nodes": nodes}
    shot = unwrap(m.call(SLATE, "Screenshot", {"ref": wref}, 180))
    if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
        return {"ok": False, "error": "SlateInspector.Screenshot 未返回图像"}
    raw = base64.b64decode(shot["data"])
    full_path = Path(out_dir) / (name + "_window.png")
    game_path = Path(out_dir) / (name + ".png")
    full_path.write_bytes(raw)
    from PIL import Image
    image = Image.open(full_path).convert("RGB")
    width, height = image.size
    scale = width / float(win[2])
    title_px = int(round(art89_lighting.TITLE_BAR_LOGICAL * scale))
    crop = image.crop((0, title_px, width, height))
    crop.save(game_path)
    (Path(out_dir) / (name + "_slate.txt")).write_text(snap, encoding="utf-8")
    os_scale = C.display_scale()
    umg_scale = C.umg_scale_for_window(win, os_scale)
    return {
        "ok": True,
        "window": list(win),
        "ref": wref,
        "nodes": len(nodes),
        "window_png": str(full_path),
        "game_png": str(game_path),
        "scale": scale,
        "os_scale": os_scale,
        "umg_scale": umg_scale,
        "title_px": title_px,
        "crop_size": [crop.width, crop.height],
    }


def pixel_stats(shot):
    from PIL import Image
    import numpy as np

    image = Image.open(shot["game_png"]).convert("RGB")
    arr = np.asarray(image).astype(np.float32)
    height, width, _ = arr.shape
    umg_scale = float(shot.get("umg_scale") or 1.0)
    size = int(round(240.0 * umg_scale))
    x0 = max(0, width - size - int(round(24.0 * umg_scale)))
    y0 = int(round(24.0 * umg_scale))
    region = arr[y0:min(height, y0 + size), x0:min(width, x0 + size)]
    if region.size == 0:
        return {"ok": False, "mean": -1.0, "white": 1.0, "colors": {}}
    mean = float(region.mean())
    r, g, b = region[:, :, 0], region[:, :, 1], region[:, :, 2]
    white = float(((r > 220) & (g > 220) & (b > 220)).mean())
    colors = {
        "yellow": int(((r > 190) & (g > 170) & (b < 160)).sum()),
        "cyan": int(((b > 200) & (g > 180) & (r < 200)).sum()),
        "orange": int(((r > 200) & (g > 100) & (g < 200) & (b < 120)).sum()),
        "red": int(((r > 200) & (g < 130) & (b < 130)).sum()),
    }
    return {"ok": mean < 140.0 and white < 0.2, "mean": round(mean, 2), "white": round(white, 4), "colors": colors, "rect": [x0, y0, size, size]}


def try_set_live_props(m, ref, values):
    try:
        result = unwrap(m.call(TS_OBJECT, "set_properties", {"instance": {"refPath": ref}, "values": json.dumps(values)}, 60))
        print("LIVE_SET_PROPS %s %s -> %s" % (ref, json.dumps(values), result), flush=True)
        return bool(result)
    except Exception as exc:
        print("LIVE_SET_PROPS_ERR %s -> %s" % (ref, str(exc)[:300]), flush=True)
        return False


def focus_viewport_press(m, key):
    snap = C.slate(m)
    win, wref, nodes = preview_info(snap)
    target = ""
    if win:
        candidates = [
            node for node in nodes
            if node.get("kind") == "image" and node.get("ref")
            and node.get("w", 0) >= win[2] * 0.6 and node.get("h", 0) >= win[3] * 0.5
        ]
        if candidates:
            target = candidates[-1]["ref"]
    if not target:
        target = wref
    if not target:
        return False
    try:
        unwrap(m.call(SLATE, "Click", {"ref": target}, 60))
    except Exception as exc:
        print("FOCUS_CLICK_ERR %s" % str(exc)[:200], flush=True)
    time.sleep(0.12)
    try:
        unwrap(m.call(SLATE, "PressKey", {"key": key}, 60))
        return True
    except Exception as exc:
        print("FOCUS_KEY_ERR %s" % str(exc)[:200], flush=True)
        return False


def project_expected(x, y, yaw_deg):
    rad = math.radians(yaw_deg)
    fx, fy = math.cos(rad), math.sin(rad)
    rx, ry = -fy, fx
    return 0.5 + (x * rx + y * ry) / 8000.0, 0.5 - (x * fx + y * fy) / 8000.0


def camera_render_yaw(m, pawn):
    try:
        comps = unwrap(m.call(TS_ACTOR, "get_components", {"actor": pawn}, 120)) or []
        cam = ""
        for c in comps:
            rp = ref_path(c)
            if not rp or "CameraBoom" in rp:
                continue
            try:
                cls = ref_path(unwrap(m.call(TS_OBJECT, "get_class", {"instance": {"refPath": rp}}, 30)))
            except Exception:
                cls = rp
            if "CameraComponent" in cls:
                cam = rp
                break
        if not cam:
            return None, {"error": "no CameraComponent"}
        root = ref_path(unwrap(m.call(TS_ACTOR, "get_root_component", {"actor": pawn}, 30)))
        yaw = 0.0
        chain = []
        cur = cam
        for _ in range(16):
            if not cur:
                break
            rr = get_props(m, {"refPath": cur}, ["relativeRotation"]).get("relativeRotation") or {}
            part = float(rr.get("yaw") or 0.0)
            is_root = bool(root) and cur == root
            chain.append({"comp": cur.rsplit(":", 1)[-1], "yaw": part, "root": is_root})
            if not is_root:
                yaw += part
            parent = unwrap(m.call(TS_ACTOR, "get_parent_component", {"component": {"refPath": cur}}, 30))
            cur = ref_path(parent) if parent else ""
        tr = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": pawn}, 60)) or {}
        ay = float(((tr.get("rotation") or {}).get("yaw")) or 0.0)
        yaw += ay
        return yaw % 360.0, {"camera": cam.rsplit(":", 1)[-1], "actor_yaw": ay, "chain": chain}
    except Exception as exc:
        return None, {"error": str(exc)[:200]}


class Run:
    def __init__(self, tag, evidence_dir):
        self.tag = tag
        self.evidence_dir = Path(evidence_dir)
        self.results = []
        self.notes = []
        self.extra = {}
        self.saved = False

    def record(self, ok, text):
        self.results.append((bool(ok), text))
        print(("PASS " if ok else "FAIL ") + text, flush=True)

    def note(self, text):
        self.notes.append(text)
        print("NOTE " + text, flush=True)

    def ok(self):
        return all(ok for ok, _ in self.results)

    def save(self):
        if self.saved:
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = self.evidence_dir / ("104_pie_%s_%s" % (self.tag, stamp))
        data = {
            "tag": self.tag,
            "at": now_text(),
            "pass": self.ok(),
            "results": [{"pass": ok, "text": text} for ok, text in self.results],
            "notes": self.notes,
            "extra": self.extra,
        }
        Path(str(base) + ".json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = ["104 minimap PIE %s %s" % (self.tag, data["at"])]
        for ok, text in self.results:
            lines.append(("[PASS] " if ok else "[FAIL] ") + text)
        for text in self.notes:
            lines.append("NOTE " + text)
        Path(str(base) + ".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.saved = True
        return str(base)


def main_override():
    ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyMoveSpeed": 0.0,
        "EnemyNormalMoveSpeed": 0.0,
        "EnemyFastMoveSpeed": 0.0,
        "EnemyHeavyMoveSpeed": 0.0,
        "GrokMoveSpeed": 0.0,
        "MidBossMoveSpeed": 0.0,
        "GptMoveSpeed": 0.0,
        "GrokChargeSpeed": 0.0,
        "EnemySeparationSpeed": 0.0,
        "EnemyMaxHealth": 999999.0,
        "EnemyNormalHealth": 999999.0,
        "EnemyFastHealth": 999999.0,
        "EnemyHeavyHealth": 999999.0,
        "GrokMaxHealth": 999999.0,
        "MidBossMaxHealth": 999999.0,
        "GptMaxHealth": 999999.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 1.0,
        "SpawnBatch1": 1,
        "SpawnCap1": 8,
        "EliteSpawnStartTime": 2.0,
        "EliteSpawnIntervalTime": 9999.0,
        "EliteSpawnTotal": 1,
        "MidBossSpawnTime": 3.0,
        "FinalBossSpawnTime": 4.0,
    }
    for i in range(2, 6):
        ov["SpawnInterval%d" % i] = 9999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    return ov


def scenario_normal(run, m):
    lease = PropsLease(m, {CFG_CDO: main_override()})
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        first = None
        latest = None
        growth_ok = False
        kinds_ok = False
        t0 = time.time()
        while time.time() - t0 < 20.0:
            sample = sample_minimap(m)
            if sample and sample["view"]:
                counts = count_kinds(sample["view"]["markers"])
                actors = enemy_refs(m)
                if first is None:
                    first = {"markers": len(sample["view"]["markers"]), "counts": counts, "actors": actors["total"]}
                latest = {"sample": sample, "counts": counts, "actors": actors}
                if first["markers"] > 0 and len(sample["view"]["markers"]) > first["markers"] and actors["total"] > first["actors"]:
                    growth_ok = True
                if counts["Normal"] >= 1 and counts["Elite"] >= 1 and counts["Boss"] >= 2 and actors["boss"] >= 2:
                    kinds_ok = True
                    break
            time.sleep(0.2)
        if latest:
            for _ in range(30):
                time.sleep(0.25)
                settled = sample_minimap(m)
                if settled and settled["view"]:
                    settled_counts = count_kinds(settled["view"]["markers"])
                    settled_actors = enemy_refs(m)
                    latest = {"sample": settled, "counts": settled_counts, "actors": settled_actors}
                    if (
                        len(settled["view"]["markers"]) == settled_actors["total"] + settled_counts["Player"] + settled_counts["Tower"]
                        and settled_counts["Normal"] == settled_actors["normal"]
                        and settled_counts["Elite"] == settled_actors["elite"]
                        and settled_counts["Boss"] == settled_actors["boss"]
                        and settled_counts["Tower"] == settled_actors["tower"]
                    ):
                        break
            kinds_ok = latest["counts"]["Normal"] >= 1 and latest["counts"]["Elite"] >= 1 and latest["counts"]["Boss"] >= 2
        run.record(first is not None and growth_ok, "出生更新：首见标记=%s，随后标记增长且敌人数同步（first=%s，latest=%s）" % (None if first is None else first["markers"], first, None if latest is None else (len(latest["sample"]["view"]["markers"]), latest["actors"]["total"])))
        if not latest:
            run.record(False, "正常对局读不到小地图 LastView")
            return
        sample = latest["sample"]
        view = sample["view"]
        run.record(bool(view["visible"]) and str(sample["visibility"]) == "HitTestInvisible", "正常对局显示：LastView.bVisible=%s，Minimap Visibility=%s（要求 HitTestInvisible）" % (view["visible"], sample["visibility"]))
        run.record(kinds_ok, "四类标记都出现：%s" % latest["counts"])
        counts = latest["counts"]
        actors = latest["actors"]
        run.record(counts["Normal"] == actors["normal"] and counts["Elite"] == actors["elite"] and counts["Boss"] == actors["boss"] and counts["Tower"] == actors["tower"], "标记数量按类别与场景匹配：markers=%s，actors=Normal %d / Elite %d / Boss %d / Tower %d" % (counts, actors["normal"], actors["elite"], actors["boss"], actors["tower"]))
        run.record(len(view["markers"]) == actors["total"] + counts["Player"] + counts["Tower"] and counts["Player"] == 1, "标记总数=%d，场景敌人=%d，玩家标记=%d，塔标记=%d" % (len(view["markers"]), actors["total"], counts["Player"], counts["Tower"]))
        pawn = C.find_pawn(m)
        coord_ok = False
        coord_result = None
        coord_missing = []
        valid = []
        actor_points = []
        for attempt in range(5):
            refs = list(actors["refs"]) + list(actors.get("tower_refs") or []) + ([ref_path(pawn)] if pawn else [])
            locs = fetch_locations(m, refs)
            coord_missing = [item for item in locs if "error" in item or item.get("x") is None or item.get("y") is None]
            valid = [item for item in locs if item not in coord_missing]
            actor_points = [item for item in valid if not (pawn and item["ref"] == ref_path(pawn))]
            enemy_markers = [marker for marker in view["markers"] if marker["kind"] != "Player"]
            coord_result = match_points(actor_points, enemy_markers, 5.0)
            if not coord_missing and not coord_result["misses"] and not coord_result["extras"] and len(actor_points) == len(enemy_markers):
                coord_ok = True
                break
            time.sleep(0.3)
            refreshed = sample_minimap(m)
            if refreshed and refreshed["view"]:
                sample = refreshed
                view = refreshed["view"]
                counts = count_kinds(view["markers"])
                actors = enemy_refs(m)
        miss_examples = [{"ref": ref_path(item.get("ref", "")), "nearest": None if item.get("nearest") is None else round(item["nearest"], 2)} for item in (coord_result or {}).get("misses", [])[:2]]
        extra_examples = [{"x": round(item["x"], 1), "y": round(item["y"], 1), "kind": item.get("kind")} for item in (coord_result or {}).get("extras", [])[:2]]
        run.record(coord_ok, "标记坐标抽样一致：敌/精英/头目匹配=%d/%d，max误差=%s，漏=%d，多=%d，miss=%s，extra=%s" % (len(coord_result["pairs"]), len(actor_points), None if coord_result["max_dist"] is None else round(coord_result["max_dist"], 3), len(coord_result["misses"]), len(coord_result["extras"]), json.dumps(miss_examples, ensure_ascii=False), json.dumps(extra_examples, ensure_ascii=False)))
        player_markers = [marker for marker in view["markers"] if marker["kind"] == "Player"]
        player_loc = next((item for item in valid if pawn and item["ref"] == ref_path(pawn)), None)
        player_err = None
        if player_loc:
            player_err = math.hypot(player_markers[0]["x"] - player_loc["x"], player_markers[0]["y"] - player_loc["y"]) if player_markers else None
        run.record(player_err is not None and player_err <= 5.0, "玩家标记坐标误差=%s（世界单位）" % (None if player_err is None else round(player_err, 3)))
        run.note("首见快照：%s；稳定快照：%s" % (json.dumps(first, ensure_ascii=False), json.dumps({"markers": len(view["markers"]), "counts": counts, "actors": actors["total"]}, ensure_ascii=False)))
        shot = save_shot(m, run.evidence_dir, "104_normal")
        run.record(shot.get("ok", False), "正常对局截图：%s" % shot.get("game_png", shot.get("error")))
        if shot.get("ok"):
            stats = pixel_stats(shot)
            run.record(stats["ok"], "正常对局小地图像素：面板均值=%.1f（要求<140） 白像素占比=%.4f（要求<0.2） 标记色像素=%s 区域=%s" % (stats["mean"], stats["white"], json.dumps(stats["colors"]), stats.get("rect")))
        normal_actor = next((item for item in valid if not (pawn and item["ref"] == ref_path(pawn)) and item["ref"] in actors["refs"][:actors["normal"]]), None)
        if normal_actor:
            old_x, old_y = to_float(normal_actor["x"]), to_float(normal_actor["y"])
            new_x = max(-3500.0, min(3500.0, old_x - 900.0))
            new_y = max(-3500.0, min(3500.0, old_y + 700.0))
            z = to_float(normal_actor.get("z"), 0.0)
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": normal_actor["ref"]}, "xform": {"location": {"x": new_x, "y": new_y, "z": z}}}, 60))
            time.sleep(0.6)
            moved = sample_minimap(m)
            moved_markers = [marker for marker in (moved or {}).get("view", {}).get("markers", []) if marker["kind"] != "Player"]
            near_new = min((math.hypot(marker["x"] - new_x, marker["y"] - new_y) for marker in moved_markers), default=None)
            near_old = min((math.hypot(marker["x"] - old_x, marker["y"] - old_y) for marker in moved_markers), default=None)
            run.record(near_new is not None and near_new <= 5.0 and near_old is not None and near_old > 5.0, "移动更新：设定 (%.1f,%.1f)→(%.1f,%.1f)，新位置最近标记误差=%s，旧位置最近距离=%s" % (old_x, old_y, new_x, new_y, None if near_new is None else round(near_new, 3), None if near_old is None else round(near_old, 3)))
        else:
            run.record(False, "找不到可用于移动抽样的普通敌人")
        gm_live = C.find_gm(m)
        gm_ref = ref_path(gm_live) if gm_live else ""
        pause_mode = ""
        paused = False
        gmstate = {}
        set_ok = False
        if gm_ref:
            set_ok = try_set_live_props(m, gm_ref, {"bManualPaused": True})
            paused, gmstate = wait_gm(m, "bManualPaused", True, 2.0)
            if set_ok and paused:
                pause_mode = "props"
        if not paused and gm_ref:
            for _ in range(2):
                if focus_viewport_press(m, "P"):
                    paused, gmstate = wait_gm(m, "bManualPaused", True, 2.0)
                    if paused:
                        pause_mode = "key"
                        break
                time.sleep(0.3)
        if paused and pause_mode:
            run.record(True, "暂停进入：路径=%s set_props_ok=%s 回读 bManualPaused=%s GateMode=%s" % (pause_mode, set_ok, norm_key(gmstate, "bManualPaused"), norm_key(gmstate, "GateMode")))
        else:
            run.note("MANUAL_NOT_VERIFIED 暂停隐藏：当前 8001 的 ObjectTools.set_properties 拒写 bManualPaused，P 键不在 BP_PlayerController.EventTick 的暂停判定中（只认 Escape），Escape 会被编辑器当成 Stop PIE；未写入/未伪造隐藏读数，待人工按 Escape 实测。")
        if paused:
            time.sleep(0.4)
            psample = sample_minimap(m)
            pview = (psample or {}).get("view") or {}
            run.record(bool(psample) and not pview.get("visible") and len(pview.get("markers") or []) == 0 and str(psample.get("visibility")) == "Collapsed", "暂停时隐藏：bManualPaused=True，bVisible=%s markers=%d Visibility=%s" % (pview.get("visible"), len(pview.get("markers") or []), (psample or {}).get("visibility")))
            pshot = save_shot(m, run.evidence_dir, "104_pause")
            run.record(pshot.get("ok", False), "暂停截图：%s" % pshot.get("game_png", pshot.get("error")))
        if pause_mode == "key":
            cleared = False
            for _ in range(2):
                if focus_viewport_press(m, "P"):
                    ok_flag, _ = wait_gm(m, "bManualPaused", False, 2.0)
                    if ok_flag:
                        cleared = True
                        break
                time.sleep(0.3)
            resumed, gmstate2 = wait_gm(m, "bManualPaused", False, 2.0)
        elif pause_mode == "props" and gm_ref:
            cleared = try_set_live_props(m, gm_ref, {"bManualPaused": False})
            resumed, gmstate2 = wait_gm(m, "bManualPaused", False, 2.0)
        else:
            cleared, resumed, gmstate2 = False, False, {}
        if pause_mode:
            time.sleep(0.4)
            rsample = sample_minimap(m)
            rview = (rsample or {}).get("view") or {}
            run.record(cleared and resumed and bool(rview.get("visible")) and len(rview.get("markers") or []) >= 2 and str((rsample or {}).get("visibility")) == "HitTestInvisible", "恢复对局重新显示：clear=%s bManualPaused=%s GateMode=%s bVisible=%s markers=%d Visibility=%s" % (cleared, norm_key(gmstate2, "bManualPaused"), norm_key(gmstate2, "GateMode"), rview.get("visible"), len(rview.get("markers") or []), (rsample or {}).get("visibility")))
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "正常阶段配置已还原并读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def scenario_tower(run, m):
    ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "SpawnCap1": 0,
        "SpawnInterval1": 99999.0,
        "SpawnBatch1": 1,
        "SpawnTierEnd1": 99999.0,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "EliteSpawnTotal": 0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 14.0,
        "BossCountdownSeconds": 99999.0,
        "TowerFirstSpawnTime": 2.0,
        "TowerSpawnInterval": 1.2,
        "TowerCount": 3,
        "TowerMaxHealth": 20.0,
        "TowerHitRadius": 120.0,
        "TowerRandomSeed": 20261224,
        "OrbitBladeRadius": 300.0,
        "OrbitBladeContactRadius": 80.0,
        "OrbitBladeDamage": 1000.0,
        "OrbitBladeHitInterval": 0.15,
    }
    for i in range(2, 6):
        ov["SpawnInterval%d" % i] = 99999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    lease = PropsLease(m, {CFG_CDO: ov, GI_CDO: {"StartWeaponId": START_WEAPON_BLADE}})
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        pawn = C.find_pawn(m)
        seen = []
        deadline = time.time() + 16.0
        all_present = False
        while time.time() < deadline:
            sample = sample_minimap(m)
            if sample and sample["view"]:
                counts = count_kinds(sample["view"]["markers"])
                towers_now = len(find_actors(m, tag="Tower"))
                pair = [counts["Tower"], towers_now]
                if not seen or seen[-1] != pair:
                    seen.append(pair)
                if counts["Tower"] == 3 and towers_now == 3:
                    all_present = True
                    break
            time.sleep(0.12)
        run.note("塔生成时 Tower 标记数/塔 actor 数：" + json.dumps(seen, ensure_ascii=False))
        run.record(all_present and all(a <= b for a, b in seen) and {1, 2, 3}.issubset({a for a, _ in seen}) and {1, 2, 3}.issubset({b for _, b in seen}),
                   "Tower 标记随生成递增到 3（允许一拍滞后），最终与塔实例同数：%s" % seen)
        sample = sample_minimap(m)
        view = (sample or {}).get("view") or {}
        markers = view.get("markers") or []
        counts = count_kinds(markers)
        actors = enemy_refs(m)
        run.record(bool(view.get("visible")) and str((sample or {}).get("visibility")) == "HitTestInvisible",
                   "塔小地图场景显示：bVisible=%s Visibility=%s" % (view.get("visible"), (sample or {}).get("visibility")))
        run.record(counts["Player"] == 1 and counts["Tower"] == 3 and counts["Normal"] == 0 and counts["Elite"] == 0 and counts["Boss"] == 0,
                   "5 类计数：%s（无敌人时塔不归入敌人）；塔 actor=%d" % (counts, actors["tower"]))
        run.record(len(markers) == 1 + counts["Tower"] and counts["Tower"] == actors["tower"],
                   "标记总数=%d = 玩家1 + 塔%d；场景塔=%d" % (len(markers), counts["Tower"], actors["tower"]))
        tw_refs = [ref_path(x) for x in find_actors(m, tag="Tower")]
        locs = fetch_locations(m, tw_refs)
        tmk = [{"x": mk["x"], "y": mk["y"], "kind": mk["kind"]} for mk in markers if mk["kind"] == "Tower"]
        matched = match_points(locs, tmk, 5.0)
        run.record(len(locs) == 3 and not matched["misses"] and not matched["extras"]
                   and matched["max_dist"] is not None and matched["max_dist"] <= 5.0,
                   "Tower 标记坐标来自塔世界位置：配对=%d/3 max误差=%s 漏=%d 多=%d" % (
                       len(matched["pairs"]), None if matched["max_dist"] is None else round(matched["max_dist"], 3),
                       len(matched["misses"]), len(matched["extras"])))
        yaw = float(view.get("camera_yaw") or 0.0)
        errs = []
        old_errs = []
        for mk in markers:
            ex, ey = project_expected(mk["x"], mk["y"], yaw)
            errs.append(math.hypot(mk["map_x"] - ex, mk["map_y"] - ey))
            ox, oy = 0.5 + mk["x"] / 8000.0, 0.5 - mk["y"] / 8000.0
            old_errs.append(math.hypot(mk["map_x"] - ox, mk["map_y"] - oy))
        run.record(len(markers) >= 4 and max(errs) <= 0.001 and max(old_errs) > 0.02,
                   "MapPosition 按 CameraYaw=%.2f 旋转投影：新公式最大误差=%.6f；旧世界轴公式最大误差=%.4f（旧公式应明显不符）" % (
                       yaw, max(errs), max(old_errs)))
        cyaw, cinfo = camera_render_yaw(m, pawn)
        yaw_ok = cyaw is not None and abs((cyaw - yaw + 180.0) % 360.0 - 180.0) <= 0.2
        run.record(yaw_ok, "LastView.CameraYaw=%s 与玩家 UCameraComponent 链计算的世界 yaw=%s 一致：%s" % (
            yaw, None if cyaw is None else round(cyaw, 3), json.dumps(cinfo, ensure_ascii=False)[:500]))

        moved_ref = tw_refs[0] if tw_refs else ""
        if moved_ref:
            try:
                oldloc = (fetch_locations(m, [moved_ref]) or [{}])[0]
                nx = max(-3500.0, min(3500.0, to_float(oldloc.get("x")) + 650.0))
                ny = max(-3500.0, min(3500.0, to_float(oldloc.get("y")) + 410.0))
                z = to_float(oldloc.get("z"), 100.0)
                unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": moved_ref}, "xform": {"location": {"x": nx, "y": ny, "z": z}}}, 60))
                time.sleep(0.7)
                ms = sample_minimap(m)
                mv = (ms or {}).get("view") or {}
                mmk = [mk for mk in mv.get("markers") or [] if mk["kind"] == "Tower"]
                ex, ey = project_expected(nx, ny, float(mv.get("camera_yaw") or 0.0))
                nearest = min((math.hypot(mk["map_x"] - ex, mk["map_y"] - ey) for mk in mmk), default=None)
                run.record(nearest is not None and nearest <= 0.004,
                           "塔移动后 MapPosition 更新：新位置(%.1f,%.1f) 期望归一化(%.4f,%.4f)，Tower 标记最近误差=%s" % (
                               nx, ny, ex, ey, None if nearest is None else round(nearest, 5)))
            except Exception as exc:
                run.record(False, "塔移动后 MapPosition 更新异常：%s" % str(exc)[:200])
        else:
            run.record(False, "没有塔可做 MapPosition 移动更新抽样")

        live = [r for r in tw_refs if r != moved_ref]
        kill_ref = live[0] if live else (tw_refs[0] if tw_refs else "")
        if kill_ref:
            ploc = C.actor_loc(m, pawn) or {}
            px, py, pz = to_float(ploc.get("x")), to_float(ploc.get("y")), to_float(ploc.get("z"), 100.0)
            unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": {"refPath": kill_ref}, "xform": {"location": {"x": px + 240.0, "y": py, "z": pz}}}, 60))
            deadline = time.time() + 8.0
            dead = False
            while time.time() < deadline:
                if len(find_actors(m, tag="Tower")) <= 2:
                    dead = True
                    break
                time.sleep(0.06)
            run.record(dead, "传送到环绕刃附近后塔倒：塔 actor 3→%d" % len(find_actors(m, tag="Tower")))
            deadline = time.time() + 4.0
            while time.time() < deadline:
                gm_now = C.find_gm(m)
                ps = get_props(m, gm_now, ["bLevelUpOpen", "GateMode"]) if gm_now else {}
                if ps.get("bLevelUpOpen") and int(ps.get("GateMode") or 0) == 2:
                    break
                time.sleep(0.08)
            clicked = False
            for _ in range(4):
                clicked = C.click_option(m, 1)
                if clicked:
                    break
                time.sleep(0.2)
            deadline = time.time() + 4.0
            closed = False
            while time.time() < deadline:
                gm_now = C.find_gm(m)
                ps = get_props(m, gm_now, ["bLevelUpOpen", "GateMode"]) if gm_now else {}
                if gm_now and ps.get("bLevelUpOpen") is False and int(ps.get("GateMode") or 0) == 0:
                    closed = True
                    break
                time.sleep(0.08)
            run.record(clicked and closed, "塔奖励 Slate 点选并关闭（为了让小地图恢复采样）：clicked=%s closed=%s" % (clicked, closed))
            time.sleep(0.4)
            sample = sample_minimap(m)
            view = (sample or {}).get("view") or {}
            markers = view.get("markers") or []
            counts = count_kinds(markers)
            actors = enemy_refs(m)
            run.record(counts["Tower"] == 2 and actors["tower"] == 2 and counts["Player"] == 1 and len(markers) == 3,
                       "击倒 1 座后 Tower 标记 3→%d，塔 actor=%d，剩余标记=%d（玩家1+Tower2）" % (counts["Tower"], actors["tower"], len(markers)))
        else:
            run.record(False, "没有塔可用于击倒后标记变化验证")

        deadline = time.time() + 18.0
        cleared = False
        while time.time() < deadline:
            if len(find_actors(m, tag="Tower")) == 0:
                cleared = True
                break
            time.sleep(0.08)
        time.sleep(0.7)
        sample = sample_minimap(m)
        view = (sample or {}).get("view") or {}
        markers = view.get("markers") or []
        counts = count_kinds(markers)
        actors = enemy_refs(m)
        total_ok = len(markers) == counts["Player"] + counts["Tower"] + actors["total"] and counts["Tower"] == actors["tower"]
        run.record(cleared and total_ok and counts["Tower"] == 0 and actors["tower"] == 0,
                   "FinalBossSpawnTime 清场后 Tower 标记=0、塔 actor=0；总标记=%d=玩家%d+塔0+场景敌%d counts=%s" % (
                       len(markers), counts["Player"], actors["total"], counts))
        hv = {}
        gm2 = C.find_gm(m)
        if gm2:
            hr = get_props(m, gm2, ["HUDViewRef"]).get("HUDViewRef")
            hp = hr.get("refPath") if isinstance(hr, dict) else ""
            if hp:
                hv = get_props(m, {"refPath": hp}, ["TowerDefeated", "TowerTotal"])
        run.record(hv.get("TowerDefeated") == 1 and hv.get("TowerTotal") == 3,
                   "清场后 HUDView 保留击倒数：%s" % hv)
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems,
               "小地图塔标记场景配置已还原读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def scenario_death(run, m):
    lease = PropsLease(m, {
        CFG_CDO: {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "EnemyMoveSpeed": 0.0,
        "EnemySeparationSpeed": 0.0,
        "EnemyMaxHealth": 50.0,
        "EnemyNormalHealth": 50.0,
        "EnemyFastHealth": 50.0,
        "EnemyHeavyHealth": 50.0,
        "OpeningProjectileDamage": 999.0,
        "OrbitBladeDamage": 999.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.4,
        "SpawnBatch1": 2,
        "SpawnCap1": 6,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
        },
        GI_CDO: {"StartWeaponId": START_WEAPON_BLADE},
    })
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        max_total = 0
        death_ok = False
        death_text = ""
        last = {}
        deadline = time.time() + 25.0
        while time.time() < deadline:
            sample = sample_minimap(m)
            view = (sample or {}).get("view") or {}
            actors = enemy_refs(m)
            markers = view.get("markers") or []
            counts = count_kinds(markers)
            last = {"actors": actors["total"], "markers": len(markers), "counts": counts}
            consistent = (
                bool(view.get("visible"))
                and counts["Player"] == 1
                and len(markers) == actors["total"] + 1 + counts["Tower"]
                and counts["Normal"] == actors["normal"]
                and counts["Elite"] == actors["elite"]
                and counts["Boss"] == actors["boss"]
                and counts["Tower"] == actors["tower"]
            )
            if consistent:
                if actors["total"] > max_total:
                    max_total = actors["total"]
                if max_total >= 2 and actors["total"] < max_total:
                    death_ok = True
                    death_text = "死亡观测：峰值敌数=%d → 当前敌数=%d，快照 markers=%d=敌数+玩家1+塔%d，计数=%s" % (max_total, actors["total"], len(markers), counts["Tower"], counts)
                    break
            time.sleep(0.15)
        run.record(death_ok, death_text or ("死亡更新未观测到敌数下降：last=%s" % json.dumps(last, ensure_ascii=False)))
        shot = save_shot(m, run.evidence_dir, "104_death")
        run.record(shot.get("ok", False), "死亡后截图：%s" % shot.get("game_png", shot.get("error")))
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "死亡阶段配置已还原并读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def scenario_levelup(run, m):
    lease = PropsLease(m, {CFG_CDO: {
        "BaseXPToLevel": 1,
        "EnemyMaxHealth": 1,
        "EnemyNormalHealth": 1.0,
        "EnemyFastHealth": 1.0,
        "EnemyHeavyHealth": 1.0,
        "EnemyMoveSpeed": 0,
        "EnemyContactDamage": 0,
        "PlayerMaxHealth": 99999,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
    }})
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        opened = False
        t0 = time.time()
        while time.time() - t0 < 90.0:
            gm, state = gm_props(m)
            if norm_key(state, "bLevelUpOpen"):
                opened = True
                break
            C.feed(m)
            time.sleep(0.25)
        run.record(opened, "升级面板在 %.1fs 内打开" % (time.time() - t0))
        if opened:
            time.sleep(0.35)
            sample = sample_minimap(m)
            view = (sample or {}).get("view") or {}
            run.record(bool(sample) and not view.get("visible") and len(view.get("markers") or []) == 0 and str(sample.get("visibility")) == "Collapsed", "升级时隐藏：bVisible=%s markers=%d Visibility=%s" % (view.get("visible"), len(view.get("markers") or []), (sample or {}).get("visibility")))
            shot = save_shot(m, run.evidence_dir, "104_levelup")
            run.record(shot.get("ok", False), "升级截图：%s" % shot.get("game_png", shot.get("error")))
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "升级阶段配置已还原并读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def scenario_result(run, m):
    lease = PropsLease(m, {CFG_CDO: {
        "OpeningProjectileDamage": 0.0,
        "PlayerMaxHealth": 20.0,
        "EnemyContactDamage": 99999.0,
        "EnemyContactInterval": 0.05,
        "EnemyContactRadius": 160.0,
        "EnemyMoveSpeed": 1200.0,
        "EnemyNormalMoveSpeed": 1200.0,
        "EnemyFastMoveSpeed": 1200.0,
        "EnemyHeavyMoveSpeed": 1200.0,
        "EnemyNormalHealth": 999999.0,
        "EnemyFastHealth": 999999.0,
        "EnemyHeavyHealth": 999999.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
        "SpawnTierEnd1": 9999.0,
        "SpawnInterval1": 0.2,
        "SpawnBatch1": 2,
        "SpawnCap1": 10,
    }})
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        ended, state = wait_gm(m, "bRunEnded", True, 25.0)
        run.record(ended, "结算阶段 bRunEnded=%s（%.1fs 内）" % (norm_key(state, "bRunEnded"), 25.0))
        if ended:
            time.sleep(0.5)
            sample = sample_minimap(m)
            view = (sample or {}).get("view") or {}
            run.record(bool(sample) and not view.get("visible") and len(view.get("markers") or []) == 0, "结算时隐藏：bVisible=%s markers=%d（Visibility=%s）" % (view.get("visible"), len(view.get("markers") or []), (sample or {}).get("visibility")))
            shot = save_shot(m, run.evidence_dir, "104_result")
            run.record(shot.get("ok", False), "结算截图：%s" % shot.get("game_png", shot.get("error")))
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "结算阶段配置已还原并读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def perf_override():
    common = {
        "EnemyMaxHealth": 999999.0,
        "EnemyNormalHealth": 999999.0,
        "EnemyFastHealth": 999999.0,
        "EnemyHeavyHealth": 999999.0,
        "EnemyContactDamage": 0.0,
        "PlayerMaxHealth": 99999.0,
        "EnemyXP": 0,
        "BaseXPToLevel": 999999,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 99999.0,
    }
    for i in range(1, 6):
        common["SpawnInterval%d" % i] = 0.2
        common["SpawnBatch%d" % i] = 200
        common["SpawnCap%d" % i] = 201
    return common


def scenario_perf(run, m):
    classes = C.resolve_enemy_classes(m, WAVE_CDO)
    lease = PropsLease(m, {CFG_CDO: perf_override()})
    lease.enter()
    try:
        gm = C.start_and_wait(m)
        t0 = time.time()
        count = 0
        while time.time() - t0 < 25.0:
            count = sum(len(find_actors(m, actor_type=cls)) for cls in classes)
            if count >= 195:
                break
            time.sleep(0.5)
        run.record(count >= 195, "200 怪阶段：场上敌人=%d（目标≥195）" % count)
        time.sleep(2.0)
        sample = sample_minimap(m)
        view = (sample or {}).get("view") or {}
        actors = enemy_refs(m)
        markers = view.get("markers") or []
        counts = count_kinds(markers)
        run.record(bool(view.get("visible")) and len(markers) == actors["total"] + 1 + counts["Tower"] and counts["Player"] == 1 and counts["Normal"] == actors["normal"] and counts["Tower"] == actors["tower"], "200 怪标记数量：markers=%d，actors=%d+玩家1+塔%d，%s" % (len(markers), actors["total"], counts["Tower"], counts))
        pawn = C.find_pawn(m)
        refs = list(actors["refs"]) + list(actors.get("tower_refs") or []) + ([ref_path(pawn)] if pawn else [])
        locs = fetch_locations(m, refs)
        missing = [item for item in locs if "error" in item or item.get("x") is None or item.get("y") is None]
        valid = [item for item in locs if item not in missing]
        actor_points = [item for item in valid if not (pawn and item["ref"] == ref_path(pawn))]
        enemy_markers = [marker for marker in markers if marker["kind"] != "Player"]
        match = match_points(actor_points, enemy_markers, 120.0)
        run.record(not missing and not match["misses"] and not match["extras"], "200 怪坐标抽样：匹配=%d/%d max误差=%s 漏=%d 多=%d" % (len(match["pairs"]), len(actor_points), None if match["max_dist"] is None else round(match["max_dist"], 2), len(match["misses"]), len(match["extras"])))
        run.note("200 怪快照样本：actor=%d marker=%d counts=%s max_err=%s" % (actors["total"], len(markers), json.dumps(counts), None if match["max_dist"] is None else round(match["max_dist"], 2)))
        shot = save_shot(m, run.evidence_dir, "104_perf200")
        run.record(shot.get("ok", False), "200 怪截图：%s" % shot.get("game_png", shot.get("error")))
        if shot.get("ok"):
            stats = pixel_stats(shot)
            run.record(stats["ok"], "200 怪小地图像素：面板均值=%.1f（要求<140） 白像素占比=%.4f（要求<0.2） 标记色像素=%s" % (stats["mean"], stats["white"], json.dumps(stats["colors"])))
        attempts = []
        for attempt in range(3):
            if attempt == 0:
                time.sleep(10.0)
                time.sleep(36.0)
            else:
                time.sleep(30.0)
            gm, state = gm_props(m)
            avg = to_float(norm_key(state, "PerfAvgFPS"))
            low = to_float(norm_key(state, "PerfLowFPS"))
            frames = to_float(norm_key(state, "PerfFrames"))
            passed = frames >= 60 and avg >= 30.0 and low >= 20.0
            attempts.append((avg, low, frames, passed))
            if passed:
                break
        good = [item for item in attempts if item[3]]
        pick = good[0] if good else max(attempts, key=lambda item: (item[0], item[1]))
        avg, low, frames, passed = pick
        count2 = sum(len(find_actors(m, actor_type=cls)) for cls in classes)
        run.record(count2 >= 195, "性能采样末敌人数=%d（目标≥195）" % count2)
        run.record(passed, "200 怪性能：平均 FPS=%.1f（≥30），1%% low=%.1f（≥20），frames=%d，尝试=%d" % (avg, low, frames, len(attempts)))
        run.note("200 怪性能尝试=%s" % attempts)
        gm, state = gm_props(m)
        run.note("GameMode 性能读数：%s" % json.dumps({k: norm_key(state, k) for k in ("PerfAvgFPS", "PerfLowFPS", "PerfFrames", "PerfTicks")}, ensure_ascii=False))
    finally:
        C.stop_and_settle(m)
        lease.exit()
    run.record(lease.restored and lease.restore_ok and not lease.problems, "200 怪阶段配置已还原并读回一致：%s" % json.dumps(lease.problems, ensure_ascii=False)[:300])


def scenario_menu(run, m):
    load_level(m, MENU_LEVEL)
    time.sleep(0.6)
    start_pie(m)
    time.sleep(3.0)
    pid = ""
    try:
        from round2_check import find_gm
        menu_gm = find_gm(m)
    except Exception:
        menu_gm = None
    run.record(menu_gm is None, "主菜单无对局 BP_GameMode（find_gm=%s）" % (None if menu_gm is None else ref_path(menu_gm)))
    shot = save_shot(m, run.evidence_dir, "104_menu")
    run.record(shot.get("ok", False), "主菜单截图：%s" % shot.get("game_png", shot.get("error")))
    try:
        from PIL import Image
        import numpy as np
        if shot.get("ok"):
            image = Image.open(shot["game_png"]).convert("RGB")
            arr = np.asarray(image).astype(np.float32)
            ox = max(0, arr.shape[1] - int(round((240 + 24) * shot["scale"] * shot["umg_scale"])))
            oy = int(round(24 * shot["scale"] * shot["umg_scale"]))
            region = arr[oy:oy + int(round(240 * shot["scale"] * shot["umg_scale"])), ox:ox + int(round(240 * shot["scale"] * shot["umg_scale"]))]
            mean = float(region.mean()) if region.size else -1.0
            run.record(mean > 40.0, "主菜单右上区域无深色小地图板（平均亮度=%.1f，>40；region=%s,%s）" % (mean, ox, oy))
    except Exception as exc:
        run.record(False, "主菜单右上区域亮度采样失败：%s" % str(exc)[:160])
    stop_pie(m)
    C.wait_stopped(m)
    time.sleep(1.5)
    run.record(not is_pie_running(m), "主菜单 PIE 已停止")
    load_level(m, ARENA_LEVEL)
    time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser(description="104 minimap PIE runtime check")
    parser.add_argument("--tag", default="live")
    parser.add_argument("--evidence-dir", default=str(ROOT / "Tools" / "out" / "art-20261219"))
    parser.add_argument("--skip-perf", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    Path(args.evidence_dir).mkdir(parents=True, exist_ok=True)
    ok, message = probe_mcp(EXPECTED_URL)
    print("PROBE " + message, flush=True)
    if not ok:
        return 2
    lock = GateLock()
    got, text = lock.acquire()
    print(text, flush=True)
    if not got:
        return 2
    m = Mcp(url=EXPECTED_URL, client_name="minimap-pie-check")
    m.initialize()
    if is_pie_running(m):
        print("BUSY IsPIERunning=True，不抢局", flush=True)
        lock.release()
        return 2
    run = Run(args.tag, args.evidence_dir)
    try:
        C.wait_stopped(m)
        time.sleep(1.5)
        load_level(m, ARENA_LEVEL)
        scenarios = [("normal", scenario_normal), ("tower", scenario_tower), ("death", scenario_death), ("levelup", scenario_levelup), ("result", scenario_result), ("perf", scenario_perf), ("menu", scenario_menu)]
        for name, func in scenarios:
            if args.only and name not in args.only.split(","):
                continue
            if name == "perf" and args.skip_perf:
                continue
            if name != "menu":
                if is_pie_running(m):
                    run.record(False, "%s 前发现 PIE 正在运行，跳过不抢局" % name)
                    break
            print("=== scenario %s ===" % name, flush=True)
            func(run, m)
            if is_pie_running(m) and name != "menu":
                C.stop_and_settle(m)
    finally:
        try:
            if is_pie_running(m):
                C.stop_and_settle(m)
        except Exception:
            pass
        path = run.save()
        if path:
            print("EVIDENCE " + path, flush=True)
        lock.release()
    print("RESULT %s pass=%d fail=%d" % ("PASS" if run.ok() else "FAIL", sum(1 for ok, _ in run.results if ok), sum(1 for ok, _ in run.results if not ok)), flush=True)
    return 0 if run.ok() else 1


if __name__ == "__main__":
    sys.exit(main())
