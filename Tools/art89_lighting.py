# -*- coding: utf-8 -*-
import argparse
import base64
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_ue
from mcp_ue import PropsLease, TS_ACTOR, find_actors, get_props, is_pie_running, probe_mcp, ref_path, unwrap
from formal_defaults import CFG_CDO

SLATE = "SlateInspectorToolset.SlateInspectorToolset"
MEAN_MIN = 70.0
MEAN_MAX = 170.0
OVER_THRESHOLD = 250.0
OVER_MAX = 0.02
TITLE_BAR_LOGICAL = 35.0


def overrides():
    ov = {
        "PlayerMaxHealth": 99999.0,
        "EnemyContactDamage": 0.0,
        "BaseXPToLevel": 999999,
        "EnemyXP": 0,
        "EliteSpawnStartTime": 99999.0,
        "EliteSpawnIntervalTime": 99999.0,
        "MidBossSpawnTime": 99999.0,
        "FinalBossSpawnTime": 5.0,
        "GptMaxHealth": 999999.0,
    }
    for i in range(1, 6):
        ov["SpawnInterval%d" % i] = 9999.0
        ov["SpawnBatch%d" % i] = 0
        ov["SpawnCap%d" % i] = 0
    return ov


def _preview(snap):
    lines = snap.splitlines()
    win = None
    wref = ""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("window ") and ("预览" in line or "Preview" in line):
            mm = re.search(r"\[pos=(-?\d+),(-?\d+) size=(-?\d+),(-?\d+)\]", line)
            if mm:
                win = tuple(int(mm.group(k)) for k in range(1, 5))
            mr = re.search(r"\[ref=(\w+)\]", line)
            wref = mr.group(1) if mr else ""
            start = i
            break
    if start is None:
        return win, wref, []
    nodes = []
    for line in lines[start + 1:]:
        if line.startswith("window "):
            break
        mm = re.search(r'^\s*(text|button|progressbar|window|image|generic)\b(?: "([^"]*)")?.*?\[pos=(-?\d+),(-?\d+) size=', line)
        if mm:
            nodes.append({"kind": mm.group(1), "text": mm.group(2) or ""})
    return win, wref, nodes


def _component(actor, m):
    try:
        return unwrap(m.call(TS_ACTOR, "get_components", {"actor": actor}, 60)) or []
    except Exception:
        return []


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


def collect_runtime(m):
    out = {}
    dl = next(iter(find_actors(m, actor_type="/Script/Engine.DirectionalLight")), None)
    if dl:
        for c in _component(dl, m):
            p = get_props(m, c, ["Intensity", "CastShadows", "DynamicShadowDistanceMovableLight", "LightColor", "SpecularScale"])
            if "Intensity" in p:
                out["directional_light"] = p
                break
    sky = next(iter(find_actors(m, actor_type="/Script/Engine.SkyLight")), None)
    if sky:
        for c in _component(sky, m):
            p = get_props(m, c, ["Intensity"])
            if "Intensity" in p:
                out["sky_light"] = p
                break
    fog = next(iter(find_actors(m, actor_type="/Script/Engine.ExponentialHeightFog")), None)
    if fog:
        for c in _component(fog, m):
            p = get_props(m, c, ["FogDensity", "FogMaxOpacity", "StartDistance", "FogInscatteringLuminance", "bEnableVolumetricFog"])
            if "FogDensity" in p:
                out["fog"] = p
                break
    pps = []
    for a in find_actors(m, actor_type="/Script/Engine.PostProcessVolume"):
        p = get_props(m, a, ["bUnbound", "Settings"])
        s = p.get("Settings") or {}
        keep = {}
        for k in (
            "bOverride_AutoExposureMinBrightness", "AutoExposureMinBrightness",
            "bOverride_AutoExposureMaxBrightness", "AutoExposureMaxBrightness",
            "bOverride_AutoExposureBias", "AutoExposureBias",
            "bOverride_BloomIntensity", "BloomIntensity",
            "bOverride_ColorContrast", "ColorContrast",
            "bOverride_ColorSaturation", "ColorSaturation",
            "bOverride_VignetteIntensity", "VignetteIntensity",
        ):
            v = _setting(s, k)
            if v is not None:
                keep[k] = v
        pps.append({"actor": ref_path(a), "bUnbound": p.get("bUnbound"), "settings": keep})
    out["post_process"] = pps
    walls = []
    for a in find_actors(m, actor_type="/Script/Engine.StaticMeshActor"):
        try:
            lab = str(unwrap(m.call(TS_ACTOR, "get_label", {"actor": a}, 30)) or "").strip()
        except Exception:
            lab = ""
        if not lab.startswith("Wall_"):
            continue
        for c in _component(a, m):
            p = get_props(m, c, ["StaticMesh", "CastShadow", "bVisible"])
            if "StaticMesh" in p:
                walls.append({"label": lab, "cast_shadow": p.get("CastShadow"), "visible": p.get("bVisible")})
    out["walls"] = walls
    import round2_check as C
    pawn = C.find_pawn(m)
    if pawn:
        pl = C.actor_loc(m, pawn) or {}
        comps = _component(pawn, m)
        shadow = next((c for c in comps if "PlayerShadow" in ref_path(c)), None)
        out["player_shadow_components"] = [ref_path(c) for c in comps if "PlayerShadow" in ref_path(c)]
        shadow_materials = []
        for c in comps:
            cp = get_props(m, c, ["OverrideMaterials"])
            for mm in cp.get("OverrideMaterials") or []:
                rp = str(mm.get("refPath") if isinstance(mm, dict) else mm)
                if "M_PlayerShadow" in rp:
                    shadow_materials.append(rp)
        out["player_shadow_materials"] = shadow_materials
        if shadow:
            sp = get_props(m, shadow, ["CastShadow", "RelativeLocation", "RelativeScale3D", "OverrideMaterials", "Mobility"])
            rz = (sp.get("RelativeLocation") or {}).get("z")
            out["player_shadow"] = {
                "component": ref_path(shadow),
                "cast_shadow": sp.get("CastShadow"),
                "relative_z": rz,
                "scale": sp.get("RelativeScale3D"),
                "mobility": sp.get("Mobility"),
                "materials": sp.get("OverrideMaterials"),
                "world_z": (float(pl.get("z", 0.0)) + float(rz)) if rz is not None else None,
            }
        out["player_location"] = pl
    gpt_actors = [a for a in find_actors(m, actor_type="/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C") if "UEDPIE" in ref_path(a)]
    out["gpt_components"] = []
    if gpt_actors:
        for c in _component(gpt_actors[0], m):
            p = get_props(m, c, ["StaticMesh", "CastShadow"])
            if "StaticMesh" in p:
                out["gpt_components"].append({"component": ref_path(c), "cast_shadow": p.get("CastShadow")})
        out["gpt_location"] = C.actor_loc(m, gpt_actors[0]) or {}
    return out


def capture(m, tag, out_dir, prefix="art89"):
    import round2_check as C

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lease = PropsLease(m, {CFG_CDO: overrides()})
    lease.enter()
    data = {"tag": tag, "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"}
    try:
        gm = C.start_and_wait(m)
        gpt = None
        t0 = time.time()
        while time.time() - t0 < 45:
            arr = [a for a in find_actors(m, actor_type="/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C") if "UEDPIE" in ref_path(a)]
            if arr:
                gpt = arr[0]
                break
            time.sleep(0.25)
        if not gpt:
            raise RuntimeError("PIE 等待 GPT 超时（45s）")
        pawn = C.find_pawn(m)
        if not pawn:
            raise RuntimeError("PIE 找不到玩家 Pawn")
        pl = C.actor_loc(m, pawn) or {}
        target = {"x": float(pl.get("x", 0.0)) + 260.0, "y": float(pl.get("y", 0.0)), "z": float(pl.get("z", 100.0))}
        unwrap(m.call(TS_ACTOR, "set_actor_transform", {"actor": gpt, "xform": {"location": target}}, 60))
        time.sleep(0.7)
        snap = ""
        win = None
        wref = ""
        nodes = []
        deadline = time.time() + 8.0
        while time.time() < deadline:
            snap = C.slate(m)
            win, wref, nodes = _preview(snap)
            texts = {n["text"] for n in nodes}
            if win and wref and "GPT" in texts:
                break
            time.sleep(0.25)
        texts = [n["text"] for n in nodes if n["text"]]
        if not win or not wref:
            raise RuntimeError("Slate 快照找不到 PIE Preview 窗口")
        if "GPT" not in texts:
            raise RuntimeError("Slate 快照/HUD 没出现 GPT")
        shot = m.call(SLATE, "Screenshot", {"ref": wref}, 180)
        if not (isinstance(shot, dict) and str(shot.get("mimeType", "")).startswith("image/") and shot.get("data")):
            raise RuntimeError("SlateInspector.Screenshot 未返回图像")
        raw = base64.b64decode(shot["data"])
        data["gpt_actor"] = ref_path(gpt)
        data["gpt_hud"] = "GPT" in texts
        data["hud_texts"] = texts
        data["window"] = list(win)
        data["slate_ref"] = wref
        data["runtime"] = collect_runtime(m)
        data["gpt_location_at_capture"] = C.actor_loc(m, gpt) or {}
        data["player_location_at_capture"] = C.actor_loc(m, pawn) or {}
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = out_dir / ("%s_%s_%s" % (prefix, tag, stamp))
        full_path = Path(str(base) + "_window.png")
        game_path = Path(str(base) + ".png")
        full_path.write_bytes(raw)
        from PIL import Image
        import numpy as np
        im = Image.open(full_path).convert("RGB")
        iw, ih = im.size
        scale = iw / float(win[2])
        title_px = int(round(TITLE_BAR_LOGICAL * scale))
        crop = im.crop((0, title_px, iw, ih))
        crop.save(game_path)
        arr = np.asarray(crop).astype(np.float32)
        lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
        mean = float(lum.mean())
        over = float((lum >= OVER_THRESHOLD).mean())
        metrics = {
            "tag": tag,
            "captured_at": data["captured_at"],
            "image_size": [iw, ih],
            "crop_top_px": title_px,
            "crop_size": [crop.width, crop.height],
            "scale": scale,
            "mean_luminance": round(mean, 3),
            "overexposed_fraction": round(over, 6),
            "overexposed_pixels": int((lum >= OVER_THRESHOLD).sum()),
            "total_pixels": int(lum.size),
            "overexposed_threshold": OVER_THRESHOLD,
            "mean_target": [MEAN_MIN, MEAN_MAX],
            "overexposed_max": OVER_MAX,
            "mean_pass": MEAN_MIN <= mean <= MEAN_MAX,
            "overexposed_pass": over < OVER_MAX,
            "gpt_present": True,
            "gpt_hud": True,
            "window": list(win),
            "slate_ref": wref,
            "gpt_actor": data["gpt_actor"],
            "gpt_location": data["gpt_location_at_capture"],
            "player_location": data["player_location_at_capture"],
            "paths": {"window_png": str(full_path), "game_png": str(game_path), "slate": str(base) + "_slate.txt"},
        }
        data["image"] = metrics
        Path(str(base) + "_slate.txt").write_text(snap, encoding="utf-8")
        Path(str(base) + "_metrics.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            "%s 截图 %s tag=%s" % (prefix, data["captured_at"], tag),
            "窗口=%s 窗口截图=%dx%d 裁掉标题栏=%dpx 游戏内容=%dx%d" % (list(win), iw, ih, title_px, crop.width, crop.height),
            "平均亮度=%.3f（目标 70–170）%s" % (mean, "PASS" if metrics["mean_pass"] else "FAIL"),
            "≥250 过曝像素=%d/%d = %.4f%%（目标 <2%%）%s" % (metrics["overexposed_pixels"], metrics["total_pixels"], over * 100.0, "PASS" if metrics["overexposed_pass"] else "FAIL"),
            "GPT：actor=%s PIE 且 / GPT HUD=%s；位置=%s 玩家=%s" % (data["gpt_actor"], data["gpt_hud"], data["gpt_location_at_capture"], data["player_location_at_capture"]),
            "图=%s" % game_path,
            "整窗图=%s" % full_path,
            "Slate 快照=%s" % str(base) + "_slate.txt",
            "读数=%s" % str(base) + "_metrics.json",
        ]
        Path(str(base) + "_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        data["paths"] = {"game_png": str(game_path), "window_png": str(full_path), "slate": str(base) + "_slate.txt", "metrics": str(base) + "_metrics.json", "summary": str(base) + "_summary.txt"}
    finally:
        try:
            C.stop_and_settle(m)
        finally:
            lease.exit()
            data["lease_restored"] = bool(lease.restored and lease.restore_ok and not lease.problems)
            data["lease_problems"] = lease.problems
    if not data.get("lease_restored"):
        raise RuntimeError("PropsLease 还原失败：%s" % data.get("lease_problems"))
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="capture")
    ap.add_argument("--prefix", default="art89")
    ap.add_argument("--evidence-dir", default=str(ROOT / "Tools" / "out" / "art-20261219"))
    args = ap.parse_args()
    ok, text = probe_mcp()
    print("PROBE", text, flush=True)
    if not ok:
        return 2
    m = mcp_ue.Mcp(client_name="art89-lighting")
    m.initialize()
    if is_pie_running(m):
        print("BUSY IsPIERunning=True，不抢局", flush=True)
        return 3
    data = capture(m, args.tag, args.evidence_dir, args.prefix)
    print(json.dumps({"image": data["image"], "paths": data["paths"]}, ensure_ascii=False, indent=2), flush=True)
    raise SystemExit(0 if data["image"]["mean_pass"] and data["image"]["overexposed_pass"] else 1)


if __name__ == "__main__":
    raise SystemExit(main())
