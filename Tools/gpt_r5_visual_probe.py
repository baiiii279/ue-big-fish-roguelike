from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

ROLE_CLASSES = {
    "Grok": "/Game/Game/Enemies/BP_Enemy_Grok.BP_Enemy_Grok_C",
    "GLM": "/Game/Game/Enemies/BP_Enemy_GLM.BP_Enemy_GLM_C",
    "GPT": "/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C",
}
BODY_PROPS = ["StaticMesh", "OverrideMaterials", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "CastShadow"]
SAMPLE_PROPS = ["BodyMesh", "Health"]


def _get(data, name):
    if not isinstance(data, dict):
        return None
    wanted = str(name).lower()
    for key, value in data.items():
        if str(key).lower() == wanted:
            return value
    return None


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _vec(value, keys=("x", "y", "z")):
    low = {str(k).lower(): v for k, v in value.items()} if isinstance(value, dict) else {}
    return {key: _num(low.get(key)) for key in keys}


def body_snapshot(m, actor_ref, role):
    from mcp_ue import TS_ACTOR, get_props, ref_path, unwrap

    actor = {"refPath": ref_path(actor_ref)}
    props = get_props(m, actor, SAMPLE_PROPS)
    body_ref = ref_path(_get(props, "BodyMesh"))
    row = {
        "role": role,
        "actor": ref_path(actor_ref),
        "health": _get(props, "Health"),
        "body": body_ref,
        "mesh": "",
        "materials": [],
        "flash": False,
        "loc": {"x": 0.0, "y": 0.0, "z": 0.0},
        "rot": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
        "scale": {"x": 0.0, "y": 0.0, "z": 0.0},
        "cast_shadow": None,
        "root": None,
    }
    try:
        transform = unwrap(m.call(TS_ACTOR, "get_actor_transform", {"actor": actor}, 60))
        row["root"] = _vec(transform.get("location") if isinstance(transform, dict) else None)
    except Exception:
        row["root"] = None
    if not body_ref:
        return row
    body = get_props(m, {"refPath": body_ref}, BODY_PROPS)
    row["mesh"] = ref_path(_get(body, "StaticMesh")).split(".")[0]
    mats = _get(body, "OverrideMaterials")
    row["materials"] = [ref_path(item).split(".")[0] for item in mats] if isinstance(mats, list) else []
    row["flash"] = any("M_HitFlash" in item for item in row["materials"])
    row["loc"] = _vec(_get(body, "RelativeLocation"))
    row["rot"] = _vec(_get(body, "RelativeRotation"), ("pitch", "yaw", "roll"))
    row["scale"] = _vec(_get(body, "RelativeScale3D"))
    row["cast_shadow"] = _get(body, "CastShadow")
    return row


def summarize(rows):
    out = {}
    for role in sorted({row["role"] for row in rows}):
        rs = [row for row in rows if row["role"] == role]
        with_body = [row for row in rs if row.get("body")]
        item = {
            "samples": len(rs),
            "body_samples": len(with_body),
            "actors": sorted({row["actor"] for row in rs}),
            "flash_samples": sum(1 for row in with_body if row["flash"]),
            "materials": sorted({json.dumps(row["materials"], ensure_ascii=False) for row in with_body}),
            "cast_shadow": sorted({json.dumps(row["cast_shadow"]) for row in with_body}),
        }
        if with_body:
            pitches = [row["rot"]["pitch"] for row in with_body]
            rolls = [row["rot"]["roll"] for row in with_body]
            zs = [row["loc"]["z"] for row in with_body]
            item.update({
                "pitch_min": min(pitches),
                "pitch_max": max(pitches),
                "roll_min": min(rolls),
                "roll_max": max(rolls),
                "rel_z_min": min(zs),
                "rel_z_max": max(zs),
            })
        out[role] = item
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="#128 PIE Body 姿态只读采样草稿")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--mcp-url", default="")
    ap.add_argument("--roles", default="Grok,GLM,GPT")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--interval-ms", type=int, default=50)
    ap.add_argument("--tag", default="r5_128")
    ap.add_argument("--evidence-dir", default="")
    ap.add_argument("--self-check", action="store_true")
    args = ap.parse_args()
    roles = [role.strip() for role in args.roles.split(",") if role.strip()]
    bad = [role for role in roles if role not in ROLE_CLASSES]
    if bad or not roles:
        ap.error("unknown roles: %s" % ", ".join(bad))
    if args.self_check:
        print("GPT_R5_VISUAL_PROBE_SELF_CHECK roles=%d classes=%d" % (len(roles), len(ROLE_CLASSES)), flush=True)
        return 0
    if not args.execute:
        print("GPT_R5_VISUAL_PROBE mode=dry-run; no editor connection roles=%s seconds=%.1f interval_ms=%d" % (",".join(roles), args.seconds, args.interval_ms), flush=True)
        return 0
    if not args.mcp_url:
        ap.error("--execute requires an explicit --mcp-url for the dedicated editor")
    from mcp_ue import Mcp, find_actors, is_pie_running, probe_mcp, ref_path

    ok, text = probe_mcp(args.mcp_url)
    print("PROBE", args.mcp_url, text, flush=True)
    if not ok:
        return 2
    m = Mcp(url=args.mcp_url, client_name="r5-128-visual-probe")
    m.initialize()
    if not is_pie_running(m):
        print("NOT_RUNNING PIE is not running; start the dedicated editor PIE scene first", flush=True)
        return 3
    targets = {}
    for role in roles:
        targets[role] = [ref_path(actor) for actor in find_actors(m, actor_type=ROLE_CLASSES[role])]
        print("TARGETS", role, len(targets[role]), targets[role][:4], flush=True)
    if not any(targets.values()):
        print("GPT_R5_VISUAL_PROBE no live targets; nothing sampled", flush=True)
        return 1
    out_dir = Path(args.evidence_dir) if args.evidence_dir else ROOT / "Tools" / "out" / "r5-128-visual"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "gpt_r5_probe_%s_%s" % (args.tag, datetime.now().strftime("%Y%m%d-%H%M%S"))
    rows = []
    t0 = time.time()
    deadline = t0 + max(0.0, args.seconds)
    while time.time() < deadline:
        now = time.time()
        for role in roles:
            for actor in targets[role]:
                row = body_snapshot(m, actor, role)
                row["t"] = round(now - t0, 4)
                rows.append(row)
        time.sleep(max(0.001, args.interval_ms / 1000.0))
    jsonl = out_dir / (stem + ".jsonl")
    with jsonl.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary_path = out_dir / (stem + "_summary.json")
    summary_path.write_text(json.dumps(summarize(rows), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("GPT_R5_VISUAL_PROBE samples=%d summary=%s" % (len(rows), summary_path), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
