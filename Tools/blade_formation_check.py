# -*- coding: utf-8 -*-
"""#105 R4-E static/runtime checks: polygon blade formation and WASD-only facing."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

EXPECTED_MCP = os.environ.get("UE_MCP_URL") or "http://127.0.0.1:8001/mcp"
if not EXPECTED_MCP.startswith("http://127.0.0.1:") or EXPECTED_MCP.endswith(":8000/mcp"):
    raise SystemExit("UE_MCP_URL must be a dedicated local MCP (never main editor 8000), got %r" % EXPECTED_MCP)
os.environ["UE_MCP_URL"] = EXPECTED_MCP

import mcp_ue
from mcp_ue import TS_BP, unwrap


def require_8001():
    if os.environ.get("UE_MCP_URL") != EXPECTED_MCP or mcp_ue.MCP_URL != EXPECTED_MCP:
        raise SystemExit("UE_MCP_URL must be %s (env=%r, mcp_ue=%r)" % (
            EXPECTED_MCP, os.environ.get("UE_MCP_URL"), mcp_ue.MCP_URL))

PLAYER_BP = "/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter"
WEAPON_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponLibrary.cpp"
WEAPON_BASE_CPP = ROOT / "Source" / "BigFishRoguelike" / "Private" / "BigFishWeaponBase.cpp"
WEAPON_HDR = ROOT / "Source" / "BigFishRoguelike" / "Public" / "BigFishWeaponLibrary.h"


class Report:
    def __init__(self, title="blade_formation_check"):
        self.title = title
        self.lines = []
        self.problems = []
        self.passes = 0

    def say(self, text):
        print(text, flush=True)
        self.lines.append(text)

    def ok(self, ok, text):
        if ok:
            self.passes += 1
            self.say("PASS " + text)
        else:
            self.problems.append(text)
            self.say("FAIL " + text)
        return bool(ok)

    def finish(self):
        self.say("SUMMARY %s pass=%d problems=%d" % (self.title, self.passes, len(self.problems)))
        return 0 if not self.problems else 1


def graph_infos(mcp, graph_path):
    nodes = unwrap(
        mcp.call(
            TS_BP,
            "find_nodes",
            {"graph": {"refPath": graph_path}, "title": "", "entry_points_only": False},
            300,
        )
    ) or []
    refs = [str(n.get("refPath", "")) for n in nodes if isinstance(n, dict) and n.get("refPath")]
    if not refs:
        return []
    infos = unwrap(mcp.call(TS_BP, "get_node_infos", {"nodes": [{"refPath": r} for r in refs]}, 900)) or []
    return [i for i in infos if isinstance(i, dict)]


def tail(tid):
    return str(tid or "").split("|")[-1]


def short_ref(ref):
    return str(ref or "").rsplit(".", 1)[-1]


def pin_name_by_index(info, direction, index_id):
    for p in (info or {}).get(direction) or []:
        pid = p.get("pin_id") or {}
        if pid.get("index_id") == index_id:
            return str(p.get("name") or "")
    return ""


def input_conn(by, info, pin_name):
    if not info:
        return "", None, None
    for p in info.get("input_pins") or []:
        if p.get("name") != pin_name:
            continue
        for c in p.get("connected_pins") or []:
            src = (c.get("node") or {}).get("refPath", "")
            if src:
                return str(src), c.get("index_id"), str(c.get("direction") or "")
    return "", None, None


def output_conns(by, info, pin_name):
    out = []
    if not info:
        return out
    for p in info.get("output_pins") or []:
        if p.get("name") != pin_name:
            continue
        for c in p.get("connected_pins") or []:
            dst = (c.get("node") or {}).get("refPath", "")
            if dst:
                out.append((str(dst), c.get("index_id")))
    return out


def exec_sources(by, ref):
    srcs = []
    info = by.get(ref) or {}
    for p in info.get("input_pins") or []:
        if str(p.get("type_id") or "") != "Exec":
            continue
        for c in p.get("connected_pins") or []:
            s = (c.get("node") or {}).get("refPath", "")
            if s:
                srcs.append((str(s), str(p.get("name") or "")))
    return srcs


def exec_chain_from_entry(by, entry_ref):
    seen = set()
    stack = [entry_ref]
    while stack:
        cur = stack.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        for p in (by.get(cur) or {}).get("output_pins") or []:
            if str(p.get("type_id") or "") != "Exec":
                continue
            for c in p.get("connected_pins") or []:
                nxt = (c.get("node") or {}).get("refPath", "")
                if nxt and nxt not in seen:
                    stack.append(str(nxt))
    return seen


def reaches_event_tick(by, start, limit=200):
    seen = set()
    queue = [start]
    while queue:
        cur = queue.pop()
        if not cur or cur in seen:
            continue
        seen.add(cur)
        tid = str((by.get(cur) or {}).get("type_id") or "")
        if "EventTick" in tid:
            return True
        if len(seen) > limit:
            continue
        for p in (by.get(cur) or {}).get("input_pins") or []:
            if str(p.get("type_id") or "") != "Exec":
                continue
            for c in p.get("connected_pins") or []:
                src = (c.get("node") or {}).get("refPath", "")
                if src:
                    queue.append(str(src))
    return False


def find_nodes_by_tail(infos, name):
    return [i for i in infos if tail(i.get("type_id")) == name]


def extract_function(text, needle):
    pos = text.find(needle)
    if pos < 0:
        return ""
    brace = text.find("{", pos)
    if brace < 0:
        return ""
    depth = 0
    for idx in range(brace, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[pos:idx + 1]
    return ""


def static_check(mcp, rep):
    graph_path = PLAYER_BP + ":UpdateRunAnim"
    infos = graph_infos(mcp, graph_path)
    by = {str(i.get("node", {}).get("refPath", "")): i for i in infos}
    if not rep.ok(bool(infos), "UpdateRunAnim graph readable (%d nodes)" % len(infos)):
        return

    facing = find_nodes_by_tail(infos, "GetWeaponFacingDirection")
    rep.ok(len(facing) == 1, "UpdateRunAnim has exactly one GetWeaponFacingDirection node (got %d)" % len(facing))
    if facing:
        f = facing[0]
        rep.ok(f.get("type_id") == "BigFish|Weapon|GetWeaponFacingDirection",
               "facing node type is BigFish|Weapon|GetWeaponFacingDirection")
        owner_src, _, _ = input_conn(by, f, "Owner")
        aim_src, _, _ = input_conn(by, f, "AimDirection")
        aimset_src, _, _ = input_conn(by, f, "bAimHasBeenSet")
        owner_tid = str((by.get(owner_src) or {}).get("type_id") or "")
        rep.ok(bool(owner_src) and ("self" in owner_tid.lower() or "self" in owner_src.lower()),
               "facing.Owner <- self reference (%s)" % (owner_tid or short_ref(owner_src) or "unconnected"))
        rep.ok(bool(aim_src) and tail((by.get(aim_src) or {}).get("type_id")) == "GetAimDirection",
               "facing.AimDirection <- GetAimDirection (%s)" % (tail((by.get(aim_src) or {}).get("type_id")) or "unconnected"))
        rep.ok(bool(aimset_src) and tail((by.get(aimset_src) or {}).get("type_id")) == "GetbAimHasBeenSet",
               "facing.bAimHasBeenSet <- GetbAimHasBeenSet (%s)" % (tail((by.get(aimset_src) or {}).get("type_id")) or "unconnected"))

        outs = output_conns(by, f, "ReturnValue")
        make_nodes = [(d, idx) for d, idx in outs if tail((by.get(d) or {}).get("type_id")) == "MakeRotFromX"]
        rep.ok(len(make_nodes) == 1, "facing.ReturnValue -> exactly one MakeRotFromX (got %d)" % len(make_nodes))
        if make_nodes:
            make_ref, make_idx = make_nodes[0]
            make_info = by.get(make_ref) or {}
            rep.ok(pin_name_by_index(make_info, "input_pins", make_idx) == "X",
                   "facing.ReturnValue -> MakeRotFromX.X (pin=%s)" % pin_name_by_index(make_info, "input_pins", make_idx))
            make_x_src, _, _ = input_conn(by, make_info, "X")
            rep.ok(make_x_src == str((f.get("node") or {}).get("refPath")),
                   "MakeRotFromX.X only source is facing.ReturnValue")
            r_targets = [(d, idx) for d, idx in output_conns(by, make_info, "ReturnValue")
                         if tail((by.get(d) or {}).get("type_id")) == "RInterpTo"]
            rep.ok(len(r_targets) == 1, "MakeRotFromX.ReturnValue -> exactly one RInterpTo (got %d)" % len(r_targets))
            for r_ref, r_idx in r_targets:
                r_info = by.get(r_ref) or {}
                rep.ok(pin_name_by_index(r_info, "input_pins", r_idx) == "Target",
                       "MakeRotFromX.ReturnValue -> RInterpTo.Target (pin=%s)" % pin_name_by_index(r_info, "input_pins", r_idx))
                cur_src, _, _ = input_conn(by, r_info, "Current")
                dt_src, dt_idx, _ = input_conn(by, r_info, "DeltaTime")
                spd_src, _, _ = input_conn(by, r_info, "InterpSpeed")
                rep.ok(tail((by.get(cur_src) or {}).get("type_id")) == "GetCurrentYawRot",
                       "RInterpTo.Current <- GetCurrentYawRot (%s)" % (tail((by.get(cur_src) or {}).get("type_id")) or "unconnected"))
                dt_name = pin_name_by_index(by.get(dt_src) or {}, "output_pins", dt_idx) if dt_src else ""
                rep.ok("FunctionEntry" in short_ref(dt_src) and dt_name == "DeltaSeconds",
                       "RInterpTo.DeltaTime <- UpdateRunAnim.DeltaSeconds (%s.%s)" % (short_ref(dt_src), dt_name))
                rep.ok(tail((by.get(spd_src) or {}).get("type_id")) == "GetYawInterpSpeed",
                       "RInterpTo.InterpSpeed <- GetYawInterpSpeed (%s)" % (tail((by.get(spd_src) or {}).get("type_id")) or "unconnected"))
                r_outs = output_conns(by, r_info, "ReturnValue")
                set_nodes = [(d, idx) for d, idx in r_outs if tail((by.get(d) or {}).get("type_id")) == "SetCurrentYawRot"]
                rep.ok(len(set_nodes) == 1, "RInterpTo.ReturnValue -> SetCurrentYawRot (got %d)" % len(set_nodes))
                for s_ref, s_idx in set_nodes:
                    rep.ok(pin_name_by_index(by.get(s_ref) or {}, "input_pins", s_idx) == "CurrentYawRot",
                           "RInterpTo.ReturnValue -> SetCurrentYawRot.CurrentYawRot")

    rep.ok(not find_nodes_by_tail(infos, "SelectRotator"), "UpdateRunAnim no longer contains SelectRotator")
    rep.ok(not find_nodes_by_tail(infos, "SelectVector"), "UpdateRunAnim no longer contains SelectVector")

    make_all = find_nodes_by_tail(infos, "MakeRotFromX")
    old_direct = 0
    for m in make_all:
        src, _, _ = input_conn(by, m, "X")
        if tail((by.get(src) or {}).get("type_id")) == "GetAimDirection":
            old_direct += 1
    rep.ok(old_direct == 0, "no MakeRotFromX directly fed by GetAimDirection (old aim-only path)")

    entry_nodes = [i for i in infos if "FunctionEntry" in str(i.get("node", {}).get("refPath", ""))]
    if rep.ok(len(entry_nodes) == 1, "UpdateRunAnim function entry present"):
        chain = exec_chain_from_entry(by, str(entry_nodes[0].get("node", {}).get("refPath", "")))
        sets = [i for i in infos if tail(i.get("type_id")) == "SetCurrentYawRot"]
        rep.ok(bool(sets) and all(str(i.get("node", {}).get("refPath", "")) in chain for i in sets),
               "SetCurrentYawRot is reachable from the UpdateRunAnim entry exec chain")

    rep.ok(bool(find_nodes_by_tail(infos, "VectorLengthXY")), "UpdateRunAnim keeps VectorLengthXY for walk blend")
    for call in ("SetRelativeLocation", "SetWorldRotation"):
        hits = [i for i in find_nodes_by_tail(infos, call)
                if tail((by.get(input_conn(by, i, "self")[0]) or {}).get("type_id")) == "GetBodyMesh"]
        rep.ok(bool(hits), "UpdateRunAnim keeps %s with Target <- GetBodyMesh" % call)

    idle_infos = graph_infos(mcp, PLAYER_BP + ":UpdateIdleAnim")
    idle_by = {str(i.get("node", {}).get("refPath", "")): i for i in idle_infos}
    idle_uses_yaw = any(
        tail(i.get("type_id")) == "GetCurrentYawRot"
        or any(tail((idle_by.get(input_conn(idle_by, i, pin)[0]) or {}).get("type_id")) == "GetCurrentYawRot"
               for pin in ("A", "B", "CurrentYawRot"))
        for i in idle_infos
    )
    rep.ok(idle_uses_yaw, "UpdateIdleAnim still consumes CurrentYawRot (shared facing cache)")

    ev_infos = graph_infos(mcp, PLAYER_BP + ":EventGraph")
    ev_by = {str(i.get("node", {}).get("refPath", "")): i for i in ev_infos}
    calls = find_nodes_by_tail(ev_infos, "UpdateRunAnim")
    rep.ok(bool(calls) and any(reaches_event_tick(ev_by, str(c.get("node", {}).get("refPath", ""))) for c in calls),
           "EventGraph UpdateRunAnim call is reachable from EventTick")
    calls_idle = find_nodes_by_tail(ev_infos, "UpdateIdleAnim")
    rep.ok(bool(calls_idle) and any(reaches_event_tick(ev_by, str(c.get("node", {}).get("refPath", ""))) for c in calls_idle),
           "EventGraph UpdateIdleAnim call is reachable from EventTick")

    try:
        import round2_gate
        aim_problems = round2_gate.aim_check(mcp) or []
    except Exception as exc:
        aim_problems = ["aim_check raised: %s" % exc]
    rep.ok(not aim_problems, "round2_gate.aim_check passes (FireOpeningShot aim logic intact)%s" % (
        "" if not aim_problems else ": " + "; ".join(aim_problems)[:300]))

    cpp = WEAPON_CPP.read_text(encoding="utf-8")
    hdr = WEAPON_HDR.read_text(encoding="utf-8")
    base = WEAPON_BASE_CPP.read_text(encoding="utf-8")
    rep.ok("GetWeaponFacingDirection(UObject* WorldContextObject, APawn* Owner, FVector AimDirection, bool bAimHasBeenSet)" in hdr,
           "BigFishWeaponLibrary.h declares GetWeaponFacingDirection(WorldContext, Owner, AimDirection, bAimHasBeenSet)")
    body = extract_function(cpp, "FVector UBigFishWeaponLibrary::GetWeaponFacingDirection")
    rep.ok(bool(body), "BigFishWeaponLibrary.cpp defines GetWeaponFacingDirection")
    if body:
        rep.ok("ReadWeaponChoice(" in body and "== 1" in body, "facing branches on weapon choice == 1 (blade)")
        rep.ok("Owner->GetVelocity()" in body and "Velocity.Z = 0.0" in body,
               "blade branch reads Owner velocity with Z zeroed")
        rep.ok("return Velocity / Speed;" in body and "return Forward;" in body,
               "blade branch returns normalized horizontal velocity, last facing when stopped")
        rep.ok("ReadCurrentFacing(Owner)" in body, "facing reads last facing via ReadCurrentFacing(Owner)")
        rep.ok("if (bAimHasBeenSet)" in body and "return Aim / AimLength;" in body,
               "missile branch keeps AimDirection when bAimHasBeenSet, normalized horizontal")
        aim_body = body[body.find("if (bAimHasBeenSet)"):] if "if (bAimHasBeenSet)" in body else ""
        rep.ok("return Forward;" in aim_body and "GetVelocity()" not in aim_body,
               "missile branch keeps current facing when Aim not set (no velocity fallback)")
        rep.ok("!Owner" in body and "FVector::ForwardVector" in body, "facing falls back to Forward for null Owner")
    last = extract_function(cpp, "FVector ReadCurrentFacing(")
    rep.ok(bool(last) and "CurrentYawRot" in last and "Owner->GetActorForwardVector()" in last,
           "ReadCurrentFacing reads pawn CurrentYawRot rotator and falls back to ActorForwardVector")
    arrange = extract_function(cpp, "void ArrangeBladeOrbits")
    rep.ok(bool(arrange) and "360.0f / static_cast<float>(Total) * Index" in arrange and "OrbitAngle = 0.0f" in arrange,
           "ArrangeBladeOrbits sets SlotAngle=360/Total*Index and resets OrbitAngle=0 for every blade")
    apply_orbit = extract_function(cpp, "void ApplyBladeOrbit(")
    rep.ok("ArrangeBladeOrbits(Blades)" in apply_orbit, "ApplyBladeOrbit calls ArrangeBladeOrbits after speed/radius change")
    rep.ok("WeaponDamage" not in apply_orbit and "HitInterval" not in apply_orbit,
           "ApplyBladeOrbit does not touch WeaponDamage/HitInterval (attack cadence unchanged)")
    add_blades = extract_function(cpp, "bool AddOrbitBlades(")
    rep.ok("ArrangeBladeOrbits(Blades)" in add_blades, "AddOrbitBlades calls ArrangeBladeOrbits after adding blades")
    rep.ok("Blade->WeaponDamage = Template->WeaponDamage" in add_blades
           and "Blade->HitInterval = Template->HitInterval" in add_blades,
           "AddOrbitBlades copies Template WeaponDamage/HitInterval to new blades")
    loadout = extract_function(cpp, "bool UBigFishWeaponLibrary::ApplyRunLoadout")
    rep.ok("360.0f / static_cast<float>(BladeCount) * Index" in loadout and "Blade->OrbitAngle = 0.0f" in loadout,
           "ApplyRunLoadout initial spawn uses SlotAngle=360/BladeCount*Index and OrbitAngle=0")
    rep.ok("ArrangeBladeOrbits(OwnedBlades)" in loadout,
           "ApplyRunLoadout existing-blade path calls ArrangeBladeOrbits")
    tick = extract_function(base, "void AWeaponBase::Tick")
    rep.ok("OrbitAngle += OrbitAngularSpeed * DeltaSeconds" in tick and "SlotAngle + OrbitAngle" in tick,
           "AWeaponBase::Tick advances OrbitAngle by OrbitAngularSpeed*DeltaSeconds and uses SlotAngle+OrbitAngle")
    contact = extract_function(base, "void AWeaponBase::ApplyContact")
    rep.ok("Now - LastContactTime < HitInterval" in contact and "LastContactTime = Now" in contact,
           "AWeaponBase::ApplyContact still gates each blade by HitInterval via LastContactTime")

    for n, want in ((2, 180.0), (3, 120.0), (4, 90.0)):
        slots = [360.0 / n * i for i in range(n)]
        gaps = [(slots[(i + 1) % n] - slots[i]) % 360.0 for i in range(n)]
        rep.ok(all(abs(g - want) <= 2.0 for g in gaps),
               "slot model n=%d adjacent polar gaps %s -> %.1f deg (want %.1f +-2)" % (
                   n, ["%.1f" % g for g in gaps], sum(gaps) / n, want))


def main():
    require_8001()
    ap = argparse.ArgumentParser()
    ap.add_argument("--pie", action="store_true", help="run the PIE runtime probe instead of static checks")
    ap.add_argument("--out", default="", help="write the report text to this file")
    args = ap.parse_args()
    if args.pie:
        import blade_formation_pie
        return blade_formation_pie.main(args.out)

    rep = Report("blade_formation_static")
    ok, text = mcp_ue.probe_mcp()
    rep.say("MCP %s (%s)" % (EXPECTED_MCP, text))
    if not ok:
        return 2
    mcp = mcp_ue.Mcp(client_name="blade-formation-static")
    mcp.initialize()
    static_check(mcp, rep)
    code = rep.finish()
    if args.out:
        Path(args.out).write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
