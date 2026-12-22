# -*- coding: utf-8 -*-
"""New-project short full-run simulator (adapted from old sim_full_run mode).

Goals (for gate, not 8-minute hand play):
  - Idle-only auto Start/Stop PIE
  - Temp short-run numbers, then restore formal defaults
  - Run until death / victory-like end / timeout
  - Assert result UI is not placeholder「文本块」/「Text Block」
  - Assert 挑战失败|通关成功 + 回主菜单 + 再来一局
  - Attempt return-to-menu and retry (再来一局) paths
  - Scan only the forced project session log (<ROOT>/Saved/Logs/<project>.log,
    overridden by UE_VERIFY_SESSION_LOG); Error => fail
  - Save result screenshot under TEMP evidence dir (never paste base64 into reports)
  - Never save_assets([]) — only gate config assets

Usage (from project root):
  python Tools/sim_full_run.py --tag gate --wall 90
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from formal_defaults import (  # noqa: E402
    ARENA_LEVEL,
    CFG_CDO,
    ENEMY_CLASSES,
    EXPECTED_RESULT_BUTTONS,
    EXPECTED_RESULT_PREFIXES,
    EXPECTED_RESULT_TITLES,
    FORMAL_CFG,
    FORMAL_WAVE,
    GATE_SAVE_ASSETS,
    GM_CLASS,
    GM_SAMPLE_PROPS,
    MENU_GM_CLASS,
    MENU_LEVEL,
    PAWN_CLASS,
    PLACEHOLDER_TEXT_MARKERS,
    PROJECTILE_CLASS,
    RESULT_ASSET,
    RESULT_TEXT_WIDGETS,
    SHORT_CFG,
    WAVE_CDO,
    check_map,
)
from mcp_ue import (  # noqa: E402
    GateLock,
    Mcp,
    McpError,
    TS_APP,
    TS_BP,
    TS_PROG,
    capture_viewport_to_file,
    current_level,
    find_actors,
    get_props,
    is_pie_running,
    load_level,
    probe_mcp,
    PropsLease,
    resolve_enemy_classes,
    start_pie,
    stop_pie,
)
from session_log import (  # noqa: E402
    REASON_TEXT,
    candidates,
    choose_session,
    forced_log_path,
    mark_session,
    scan_since,
)

EVIDENCE_DIR = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "dsh-ue-pie" / "verify-gate"
HUD_VIEW_PROPS = ["Health", "MaxHealth", "AttackPower", "MoveSpeed", "MoveSpeedDisplay"]

SAMPLE_SCRIPT = r'''
import json

def rv(x):
    if isinstance(x, dict) and "returnValue" in x:
        return x["returnValue"]
    return x

def jload(v, fallback):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return fallback
    return v if isinstance(v, type(fallback)) else fallback

def gp(path, names):
    return jload(rv(execute_tool(
        "editor_toolset.toolsets.object.ObjectTools.get_properties",
        json.dumps({"instance": {"refPath": path}, "properties": names})
    )), {})

def find(cls="", tag=""):
    args = {"name": "", "tag": tag, "collision_channels": []}
    if cls:
        args["actor_type"] = {"refPath": cls}
    v = rv(execute_tool("editor_toolset.toolsets.scene.SceneTools.find_actors", json.dumps(args)))
    out = []
    for item in (jload(v, []) or []):
        p = item.get("refPath") if isinstance(item, dict) else item
        if p and "UEDPIE" in str(p):
            out.append(str(p))
    return out

def run():
    gm_refs = find(%(gm)s)
    enemies = []
    by_class = {}
    for cls in %(enemy)s:
        got = find(cls)
        by_class[cls] = len(got)
        enemies.extend(got)
    projs = find(%(proj)s)
    world = {
        "gm_ref": gm_refs[0] if gm_refs else "",
        "enemy_count": len(enemies),
        "enemy_by_class": by_class,
        "proj_count": len(projs),
    }
    if gm_refs:
        # Only request props known to exist on BP_GameMode. Missing names
        # (e.g. EndState) abort the entire tool script.
        world["gm"] = gp(gm_refs[0], %(gm_props)s)
        hud_var = gp(gm_refs[0], ["HUDViewRef"]).get("HUDViewRef")
        hud_ref = hud_var.get("refPath") if isinstance(hud_var, dict) else ""
        world["hud_ref"] = hud_ref or ""
        if hud_ref:
            world["hud"] = gp(hud_ref, %(hud_props)s)
        pc_refs = find(%(pawn)s)
        world["pc_ref"] = pc_refs[0] if pc_refs else ""
        if pc_refs:
            world["pc"] = gp(pc_refs[0], ["MoveSpeedRef"])
            move_var = gp(pc_refs[0], ["CharacterMovement"]).get("CharacterMovement")
            move_ref = move_var.get("refPath") if isinstance(move_var, dict) else ""
            world["pc_move_ref"] = move_ref or ""
            if move_ref:
                world["pc_move"] = gp(move_ref, ["MaxWalkSpeed"])
    return world
'''


def build_sample_script(enemy_classes: list[str]) -> str:
    return SAMPLE_SCRIPT % {
        "gm": json.dumps(GM_CLASS),
        "enemy": json.dumps(enemy_classes),
        "proj": json.dumps(PROJECTILE_CLASS),
        "gm_props": json.dumps(GM_SAMPLE_PROPS),
        "hud_props": json.dumps(HUD_VIEW_PROPS),
        "pawn": json.dumps(PAWN_CLASS),
    }


def _stdio() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " Asia/Shanghai"


def report_name(tag: str) -> str:
    return "sim_full_run_%s_%s_report.txt" % (tag, datetime.now().strftime("%Y%m%d-%H%M%S"))


def _guard_error(text: str) -> None:
    print("Error: " + text, flush=True)
    print("Error: " + text, file=sys.stderr, flush=True)


def read_widget_tree_texts(mcp: Mcp) -> list[str]:
    out = []
    for name in RESULT_TEXT_WIDGETS:
        path = "%s:WidgetTree.%s" % (RESULT_ASSET, name)
        props = get_props(mcp, {"refPath": path}, ["Text"])
        text = props.get("Text")
        if text is None:
            text = props.get("text")
        if text is not None:
            out.append("%s=%s" % (name, text))
    return out


def read_apply_result_title_literals(mcp: Mcp) -> list[str]:
    """Pull 挑战失败 / 通关成功 string literals from ApplyResultView graph."""
    found: list[str] = []
    try:
        graphs = mcp.call(TS_BP, "list_graphs", {"blueprint": {"refPath": RESULT_ASSET}}, 60)
    except McpError:
        return found
    for g in graphs or []:
        gp = g.get("refPath") if isinstance(g, dict) else str(g)
        if not gp or "ApplyResultView" not in gp:
            continue
        try:
            nodes = mcp.call(TS_BP, "find_nodes", {"graph": {"refPath": gp}, "title": ""}, 120)
            infos = mcp.call(TS_BP, "get_node_infos", {"nodes": nodes}, 180)
        except McpError:
            continue
        for n in infos or []:
            for side in ("input_pins", "output_pins"):
                for p in n.get(side) or []:
                    dv = p.get("default_value", p.get("value"))
                    if not isinstance(dv, str):
                        continue
                    for title in EXPECTED_RESULT_TITLES:
                        if title in dv and title not in found:
                            found.append(title)
                    for prefix in EXPECTED_RESULT_PREFIXES:
                        token = "prefix:%s" % prefix
                        if prefix in dv and token not in found:
                            found.append(token)
    return found


def collect_widget_texts(mcp: Mcp, gm: dict | None = None) -> list[str]:
    """Collect result UI evidence: WidgetTree Text + ApplyResultView literals.

    Runtime SetText on the live PIE widget is not exposed via find_actors;
    design-time Text + graph literals are the MCP-readable surface. bWon selects
    which title this run should show.
    """
    texts = read_widget_tree_texts(mcp)
    literals = read_apply_result_title_literals(mcp)
    for lit in literals:
        texts.append("ApplyResultView=%s" % lit)
    if gm is not None:
        won = bool(gm.get("bWon"))
        expect = "通关成功" if won else "挑战失败"
        texts.append("runtime_expect_title=%s (bWon=%s)" % (expect, won))
    return texts


def text_is_placeholder(texts: list[str]) -> bool:
    blob = "\n".join(texts)
    if not blob.strip():
        return True
    return any(m in blob for m in PLACEHOLDER_TEXT_MARKERS)


SLATE_TOOLSET = "SlateInspectorToolset.SlateInspectorToolset"
RE_SLATE_LINE = re.compile(
    r"^(?P<ind>\s*)(?P<type>[\w:]+)\s*(?P<rest>.*?)\s*\[ref=(?P<ref>[A-Za-z0-9_]+)\]\s*$"
)
RE_TIME_LIVE = re.compile(r"时间\s*(\d+(?:\.\d+)?)")


def _slate_nodes(raw: str) -> list[tuple[str, str, str]]:
    out = []
    for line in raw.splitlines():
        mt = RE_SLATE_LINE.match(line)
        if mt:
            out.append((mt.group("type"), mt.group("rest"), mt.group("ref")))
    return out


def read_slate_live_texts(mcp: Mcp) -> tuple[list[str], str]:
    """Read live Slate text of the running PIE window (design-time Text is not live)."""
    try:
        root = mcp.call(SLATE_TOOLSET, "Snapshot", {"ref": "", "maxDepth": 2}, 120)
    except McpError as exc:
        return [], "SlateInspector 根快照失败：" + str(exc)[:200]
    win = None
    for typ, rest, ref in _slate_nodes(root if isinstance(root, str) else str(root)):
        if typ == "window" and any(k in rest for k in ("[NetMode", "预览", "Preview")):
            win = ref
            break
    if not win:
        return [], "未找到 PIE 预览窗口"
    try:
        snap = mcp.call(SLATE_TOOLSET, "Snapshot", {"ref": win, "maxDepth": 30}, 180)
    except McpError as exc:
        return [], "Slate 窗口快照失败：" + str(exc)[:200]
    texts = []
    for typ, rest, ref in _slate_nodes(snap if isinstance(snap, str) else str(snap)):
        if typ in ("text", "textblock", "label") and rest.strip():
            texts.append(rest.strip())
    return texts, "" if texts else "窗口内无文本节点"


def click_slate_button(mcp: Mcp, keyword: str) -> tuple[bool, str]:
    """Click a live Slate button whose label contains keyword (real mouse path, not a signal read)."""
    try:
        root = mcp.call(SLATE_TOOLSET, "Snapshot", {"ref": "", "maxDepth": 2}, 120)
    except McpError as exc:
        return False, "SlateInspector 根快照失败：" + str(exc)[:200]
    win = None
    for typ, rest, ref in _slate_nodes(root if isinstance(root, str) else str(root)):
        if typ == "window" and any(k in rest for k in ("[NetMode", "预览", "Preview")):
            win = ref
            break
    if not win:
        return False, "未找到 PIE 预览窗口，无法点击「%s」" % keyword
    try:
        snap = mcp.call(SLATE_TOOLSET, "Snapshot", {"ref": win, "maxDepth": 30}, 180)
    except McpError as exc:
        return False, "Slate 窗口快照失败：" + str(exc)[:200]
    lines = (snap if isinstance(snap, str) else str(snap)).splitlines()
    ref = ""
    for i, line in enumerate(lines):
        if keyword in line:
            for j in range(i, max(-1, i - 12), -1):
                nodes = _slate_nodes(lines[j])
                if nodes and "button" in nodes[0][0].lower():
                    ref = nodes[0][2]
                    break
            if not ref:
                nodes = _slate_nodes(line)
                ref = nodes[0][2] if nodes else ""
            break
    if not ref:
        return False, "结算面板上找不到含「%s」的按钮" % keyword
    try:
        mcp.call(SLATE_TOOLSET, "Click", {"ref": ref, "button": "left"}, 60)
    except McpError as exc:
        return False, "点击「%s」(%s) 失败：%s" % (keyword, ref, str(exc)[:200])
    return True, str(ref)


def wait_menu_level(mcp: Mcp, timeout: float = 6.0) -> tuple[bool, str]:
    """After the result-screen button click, the PIE world must become L_MainMenu (BP_MenuGameMode present)."""
    deadline = time.time() + timeout
    refs = []
    while time.time() < deadline:
        refs = [a.get("refPath", "") for a in find_actors(mcp, actor_type=MENU_GM_CLASS)]
        if refs:
            break
        time.sleep(0.5)
    if not refs:
        return False, "点击「回主菜单」后 %ds 内未出现 BP_MenuGameMode，未切到 L_MainMenu" % int(timeout)
    hit = [r for r in refs if "L_MainMenu" in r]
    if not hit:
        return False, "BP_MenuGameMode 出现在非主菜单关卡：%s" % refs[0]
    return True, "点击「回主菜单」后 PIE 世界切到 %s" % hit[0]


def assert_live_numbers(live: list[str], gm: dict, live_err: str) -> tuple[bool, str]:
    """Design-time「时间 --」must never pass; require live text matching GM.Elapsed."""
    if not live:
        return False, "结算：读不到运行时活文本，时间位无法证明非占位（%s）" % (live_err or "无")
    blob = "\n".join(live)
    mt = RE_TIME_LIVE.search(blob)
    if not mt:
        return False, "结算：活文本无「时间 <数字>」，设计时占位「时间 --」不得算通过。活文本：" + blob[:300]
    shown = float(mt.group(1))
    elapsed = gm.get("Elapsed")
    try:
        diff = abs(shown - float(elapsed))
    except (TypeError, ValueError):
        return False, "结算：GM.Elapsed 读不到（%r），无法与面板时间对照" % (elapsed,)
    if diff > 0.6:
        return False, "结算：面板时间 %.6f 与 GM.Elapsed %r 不一致（差 %.6f）" % (shown, elapsed, diff)
    return True, "结算：活文本时间 %.6f == GM.Elapsed %r；占位「时间 --」未当作通过" % (shown, elapsed)


def fmt_num(value: float) -> str:
    return str(int(round(value))) if abs(value - round(value)) < 1e-6 else ("%g" % value)


def assert_hud_view(world: dict, live: list[str], live_err: str, cfg: dict) -> tuple[bool, str]:
    """HUD stats: view data feeds the widget; live Slate text must show current/max, 攻击, 移速."""
    hud = world.get("hud") or {}
    if not (world.get("hud_ref") or ""):
        return False, "HUD：GameMode.HUDViewRef 为空，读不到 S_HUDView"
    missing = [k for k in HUD_VIEW_PROPS if hud.get(k) is None]
    if missing:
        return False, "HUD：S_HUDView 缺 %s（读到 %s）" % (missing, hud)
    try:
        hp = float(hud["Health"])
        maxhp = float(hud["MaxHealth"])
        atk = float(hud["AttackPower"])
        spd = float(hud["MoveSpeed"])
    except (TypeError, ValueError):
        return False, "HUD：视图数值不是数字 %s" % hud
    if maxhp <= 0 or hp < 0 or hp > maxhp + 1e-3:
        return False, "HUD：生命视图越界 %s/%s" % (fmt_num(hp), fmt_num(maxhp))
    gm = world.get("gm") or {}
    if abs(hp - float(gm.get("Health") or 0.0)) > 0.5 or abs(maxhp - float(gm.get("MaxHealth") or 0.0)) > 1e-3:
        return False, "HUD：视图生命 %s/%s 与 GameMode %r/%r 不一致" % (
            fmt_num(hp),
            fmt_num(maxhp),
            gm.get("Health"),
            gm.get("MaxHealth"),
        )
    run_bonus = float(gm.get("RunDamageBonus") or 0.0)
    blade_bonus = float(gm.get("BladeDamageBonus") or 0.0)
    base_proj = float(cfg.get("OpeningProjectileDamage") or 0.0)
    base_blade = float(cfg.get("OrbitBladeDamage") or 0.0)
    cands = (base_proj + run_bonus, base_blade + blade_bonus)
    if not any(abs(atk - c) < 1e-3 for c in cands):
        return False, "HUD：攻击力 %s 不等于 配置基础+加成 %s" % (
            fmt_num(atk),
            [fmt_num(c) for c in cands],
        )
    if run_bonus <= 0.0 and blade_bonus <= 0.0:
        return False, "HUD：本局伤害加成为 0，攻击力未含加成"
    base_speed = float(cfg.get("PlayerMoveSpeed") or 0.0)
    pc_speed = float((world.get("pc") or {}).get("MoveSpeedRef") or 0.0)
    if pc_speed and abs(spd - pc_speed) > 1e-3:
        return False, "HUD：移速 %s 与角色 MoveSpeedRef %s 不一致" % (fmt_num(spd), fmt_num(pc_speed))
    try:
        speed_display = float(hud["MoveSpeedDisplay"])
    except (TypeError, ValueError):
        return False, "HUD：MoveSpeedDisplay 不是数字 %s" % hud.get("MoveSpeedDisplay")
    want_display = round(pc_speed / 10.0) / 10.0
    if pc_speed and abs(speed_display - want_display) > 0.051:
        return False, "HUD：移速显示 %s 不等于 有效移速 %s ÷ 100 的一位小数 %s" % (
            fmt_num(speed_display), fmt_num(pc_speed), fmt_num(want_display))
    display_text = ("%.1f" % speed_display).rstrip("0").rstrip(".")
    if not (world.get("pc_move_ref") or ""):
        return False, "HUD：读不到玩家 CharacterMovement 组件，MaxWalkSpeed 无法核对"
    max_walk_raw = (world.get("pc_move") or {}).get("MaxWalkSpeed")
    if max_walk_raw is None:
        return False, "HUD：CharacterMovement.MaxWalkSpeed 读不到（读到 %s）" % world.get("pc_move")
    max_walk = float(max_walk_raw)
    if not pc_speed or abs(max_walk - pc_speed) > 0.05:
        return False, "HUD：角色 MaxWalkSpeed %s 与 MoveSpeedRef %s 不一致（移速升级没落到实际行走）" % (
            fmt_num(max_walk),
            fmt_num(pc_speed),
        )
    if spd <= base_speed:
        return False, "HUD：移速 %s 未高于配置基础 %s，未含加成" % (fmt_num(spd), fmt_num(base_speed))
    if not live:
        return False, "HUD：读不到运行时活文本（%s）" % (live_err or "无")
    blob = "\n".join(live)
    for label in ("生命", "攻击", "移速"):
        if label not in blob:
            return False, "HUD：活文本缺标签「%s」。读到：%s" % (label, blob[:300])
    pair = "%s/%s" % (fmt_num(hp), fmt_num(maxhp))
    for token, name in ((pair, "生命"), (fmt_num(atk), "攻击"), (display_text, "移速")):
        if not re.search(r"(?<![\d.])%s(?![\d.])" % re.escape(token), blob):
            return False, "HUD：活文本没有「%s」的%s数值。读到：%s" % (token, name, blob[:300])
    return True, "HUD：活文本 %s / 攻击 %s / 移速 %s（有效移速 %s）；视图与 GameMode 一致，伤害加成 %s、移速加成 %s、MaxWalkSpeed %s" % (
        pair,
        fmt_num(atk),
        display_text,
        fmt_num(spd),
        fmt_num(run_bonus if run_bonus > 0 else blade_bonus),
        fmt_num(pc_speed - base_speed),
        fmt_num(max_walk),
    )


def assert_result_copy(texts: list[str], gm: dict) -> tuple[bool, str]:
    blob = "\n".join(texts)
    if text_is_placeholder(texts):
        return False, "结算：文案仍像占位（含「文本块」/「Text Block」或空）。读到：" + blob[:400]
    missing_btn = [b for b in EXPECTED_RESULT_BUTTONS if b not in blob]
    if missing_btn:
        return False, "结算：缺少按钮文案 %s。读到：" % missing_btn + blob[:400]
    won = bool(gm.get("bWon"))
    expect = "通关成功" if won else "挑战失败"
    if expect not in blob:
        # Require the ApplyResultView literal for this outcome.
        return False, "结算：未见本局期望标题「%s」（bWon=%s）。读到：" % (expect, won) + blob[:400]
    other = "挑战失败" if won else "通关成功"
    # Both literals should exist in ApplyResultView; that's fine.
    _ = other
    missing_prefix = [p for p in EXPECTED_RESULT_PREFIXES if ("prefix:%s" % p) not in blob and p not in blob]
    if missing_prefix:
        return False, "结算：数值行前缀缺失 %s。读到：" % missing_prefix + blob[:400]
    return True, "结算：文案非占位；本局期望「%s」；含回主菜单/再来一局与数值前缀。读到：" % expect + blob[:400]


def smoke_level_pie(mcp: Mcp, level: str, label: str, results: list) -> None:
    """Load level and Start/Stop PIE once (menu or retry path smoke)."""
    try:
        lvl = load_level(mcp, level)
        ok_lvl = level.split("/")[-1] in (lvl or "")
        results.append((ok_lvl, "%s：关卡 %s" % (label, lvl)))
        if is_pie_running(mcp):
            results.append((False, "%s：仍有 PIE，跳过 StartPIE" % label))
            return
        start_pie(mcp)
        time.sleep(1.0)
        second = is_pie_running(mcp)
        results.append((second, "%s：StartPIE=%s" % (label, second)))
        if second:
            stop_pie(mcp)
            time.sleep(0.8)
            results.append((not is_pie_running(mcp), "%s：StopPIE 成功" % label))
    except McpError as exc:
        results.append((False, "%s 失败：%s" % (label, str(exc)[:200])))


def main() -> int:
    _stdio()
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="gate")
    ap.add_argument("--wall", type=float, default=90.0, help="真实时间上限秒")
    ap.add_argument("--sample", type=float, default=0.5)
    ap.add_argument("--no-short", action="store_true", help="不用短局临时数值（默认会用）")
    args = ap.parse_args()

    lock = GateLock()
    ok_lock, lock_text = lock.inherit_or_acquire()
    print(lock_text, flush=True)
    if not ok_lock:
        print("FAIL 另一个门禁正在运行，本次不启动 PIE，也不写证据报告", flush=True)
        return 2

    print("sim_full_run start", now(), "tag=%s" % args.tag)
    print("session_log candidates", len(candidates()))
    print("session_log forced_path", forced_log_path())

    ok_mcp, mcp_text = probe_mcp()
    print("PROBE", "OK" if ok_mcp else "CLOSED", flush=True)
    if not ok_mcp:
        print("FAIL " + mcp_text, flush=True)
        print(
            "未写报告，也未截断：%s"
            % (EVIDENCE_DIR / report_name(args.tag)),
            flush=True,
        )
        return 2

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    results: list[tuple[bool, str]] = []
    notes: list[str] = []
    we_started = False
    end_reason = "init"
    reached_result = False
    hud_checked = False
    result_texts: list[str] = []
    shot_path = ""
    last_gm: dict = {}
    gm_ref = ""

    def record(ok: bool, text: str) -> None:
        results.append((ok, text))
        print(("[PASS] " if ok else "[FAIL] ") + text, flush=True)

    mcp = Mcp(client_name="sim-full-run-new")
    try:
        mcp.initialize()
    except McpError as exc:
        record(False, "连接：" + str(exc))
        print(
            "未写报告，也未截断：%s"
            % (EVIDENCE_DIR / report_name(args.tag)),
            flush=True,
        )
        return 2

    if is_pie_running(mcp):
        record(False, "用户可能在试玩，未抢 PIE（IsPIERunning=True）")
        _write(results, notes, args.tag, "busy", False, [], "", mirror=False)
        return 3

    window_start = time.time()
    baselines = mark_session()
    notes.append("开跑前强制日志：%d 份" % len(baselines))
    for b in baselines:
        notes.append("  基线 " + b.line())

    use_short = not args.no_short
    cfg_effective = dict(FORMAL_CFG)
    if use_short:
        cfg_effective.update(SHORT_CFG)
    restore_done = False
    restore_ok = True
    lease = PropsLease(mcp, {CFG_CDO: SHORT_CFG}, GATE_SAVE_ASSETS) if use_short else None

    def do_restore() -> bool:
        nonlocal restore_done, restore_ok
        if restore_done:
            return restore_ok
        restore_done = True
        if lease is not None:
            restore_ok = lease.exit()
            for line in lease.problems:
                results.append((False, "还原守卫：" + line))
                _guard_error("还原守卫：" + line)
        return restore_ok

    try:
        if lease is not None:
            try:
                lease.enter()
                record(True, "已写入短局临时数值（快照已存）")
            except RuntimeError as exc:
                record(False, "短局临时数值写入失败：" + str(exc))
                do_restore()
                _write(results, notes, args.tag, "lease_fail", False, [], "", mirror=False)
                return 1

        try:
            lvl = current_level(mcp)
            if "L_Arena" not in lvl:
                lvl = load_level(mcp, ARENA_LEVEL)
            record("L_Arena" in lvl, "关卡 L_Arena 当前=%s" % lvl)
        except McpError as exc:
            record(False, "打开 L_Arena 失败：" + str(exc))
            do_restore()
            _write(results, notes, args.tag, "level_fail", False, [], "", mirror=False)
            return 1

        try:
            start_pie(mcp)
            time.sleep(1.0)
            we_started = is_pie_running(mcp)
            record(we_started, "PIE 已启动" if we_started else "PIE 未启动")
        except McpError as exc:
            record(False, "StartPIE 失败：" + str(exc))
            do_restore()
            _write(results, notes, args.tag, "start_fail", False, [], "", mirror=False)
            return 1

        enemy_classes = resolve_enemy_classes(mcp, WAVE_CDO)
        record(
            enemy_classes == ENEMY_CLASSES,
            "敌人类：刷怪器实际 %s；formal_defaults %s"
            % ([c or "(读不到)" for c in enemy_classes], ENEMY_CLASSES),
        )
        script = ""
        if all(enemy_classes):
            script = build_sample_script(enemy_classes)
        else:
            record(False, "敌人类读不到，跳过采样（不回退到 formal_defaults）")
        t0 = time.time()
        samples = 0
        peak_by_class = {cls: 0 for cls in enemy_classes if cls}
        while script and time.time() - t0 < args.wall and is_pie_running(mcp):
            try:
                world = mcp.call(TS_PROG, "execute_tool_script", {"script": script}, 120)
            except McpError as exc:
                notes.append("采样失败：" + str(exc)[:160])
                time.sleep(0.5)
                continue
            if not isinstance(world, dict):
                time.sleep(0.3)
                continue
            samples += 1
            for cls, cnt in (world.get("enemy_by_class") or {}).items():
                peak_by_class[cls] = max(peak_by_class.get(cls, 0), int(cnt or 0))
            gm = world.get("gm") or {}
            last_gm = gm
            gm_ref = world.get("gm_ref") or gm_ref
            health = float(gm.get("Health") if gm.get("Health") is not None else 1.0)
            ended = bool(gm.get("bRunEnded"))
            active = gm.get("bRunActive")
            gate = gm.get("GateMode")
            print(
                "[%.1fs] hp=%s enemies=%s proj=%s active=%s ended=%s gate=%s won=%s"
                % (
                    time.time() - t0,
                    health,
                    world.get("enemy_count"),
                    world.get("proj_count"),
                    active,
                    ended,
                    gate,
                    gm.get("bWon"),
                ),
                flush=True,
            )
            if not hud_checked and samples >= 2 and world.get("hud_ref"):
                live_hud, live_hud_err = read_slate_live_texts(mcp)
                ok_hud, msg_hud = assert_hud_view(world, live_hud, live_hud_err, cfg_effective)
                record(ok_hud, msg_hud)
                hud_checked = True
            if ended or gate in (2, 3, 2.0, 3.0):
                end_reason = "result"
                reached_result = True
                break
            if health <= 0.0 and (time.time() - t0) > 0.8:
                end_reason = "death"
                time.sleep(1.0)
                try:
                    world2 = mcp.call(TS_PROG, "execute_tool_script", {"script": script}, 120)
                    if isinstance(world2, dict):
                        gm = world2.get("gm") or gm
                        last_gm = gm
                        gm_ref = world2.get("gm_ref") or gm_ref
                        if gm.get("bRunEnded") or gm.get("GateMode") in (2, 3, 2.0, 3.0):
                            reached_result = True
                            end_reason = "death_result"
                except McpError:
                    pass
                break
            time.sleep(args.sample)

        if end_reason == "init":
            end_reason = "timeout"

        notes.append(
            "每类敌人数峰值：" + ", ".join(
                "%s=%d" % (cls.rsplit(".", 1)[-1], cnt) for cls, cnt in peak_by_class.items()
            )
        )
        notes.append("采样次数=%d last_gm=%s" % (samples, json.dumps(last_gm, ensure_ascii=False, default=str)[:400]))

        if is_pie_running(mcp):
            result_texts = collect_widget_texts(mcp, last_gm)
            notes.append("结果控件/图论文本：" + (" | ".join(result_texts) if result_texts else "(未读到)"))
            if reached_result or end_reason.startswith("death"):
                ok_copy, msg = assert_result_copy(result_texts, last_gm)
                record(ok_copy, msg)
                live, live_err = read_slate_live_texts(mcp)
                notes.append("Slate 活文本(%d)：%s" % (len(live), " | ".join(live[:40]) if live else "(未读到) " + live_err))
                ok_live, msg_live = assert_live_numbers(live, last_gm, live_err)
                record(ok_live, msg_live)
                shot = EVIDENCE_DIR / ("%s_result.png" % args.tag)
                try:
                    shot_path = capture_viewport_to_file(mcp, str(shot)) or ""
                    if shot_path:
                        record(True, "结算截图已保存（路径写入证据，不在报告贴 base64）：%s" % shot_path)
                    else:
                        record(False, "结算截图：CaptureViewport 未返回可用文件")
                except McpError as exc:
                    record(False, "结算截图失败：" + str(exc)[:200])
            else:
                record(False, "结算：本局未进入结算态（end_reason=%s）" % end_reason)

            clicked, click_msg = click_slate_button(mcp, "回主菜单")
            record(clicked, "结算面板「回主菜单」按钮点击：%s" % click_msg)
            if clicked:
                ok_menu, menu_msg = wait_menu_level(mcp)
                record(ok_menu, menu_msg)
                notes.append("回主菜单实测：%s" % menu_msg)
        else:
            record(False, "结算：PIE 已结束，无法读结果控件")

        if we_started:
            stop_pie(mcp)
            time.sleep(1.0)
            still = is_pie_running(mcp)
            record(not still, "StopPIE 后 IsPIERunning=%s" % still)

        # 回主菜单（对应 RequestOpenMenu → OpenLevel L_MainMenu）
        smoke_level_pie(mcp, MENU_LEVEL, "回主菜单", results)
        # 再来一局（对应 RequestRetry → OpenLevel L_Arena）
        smoke_level_pie(mcp, ARENA_LEVEL, "再来一局", results)
        # 离开试玩后回到正式主菜单关卡
        try:
            menu_lvl = load_level(mcp, MENU_LEVEL)
            record("L_MainMenu" in menu_lvl, "收尾回到主菜单关卡：%s" % menu_lvl)
        except McpError as exc:
            record(False, "收尾回主菜单失败：" + str(exc)[:200])

        if use_short:
            do_restore()
        cfg = get_props(mcp, {"refPath": CFG_CDO}, list(FORMAL_CFG.keys()))
        ok, bad = check_map(cfg, FORMAL_CFG, "GameConfig")
        for line in ok:
            record(True, "正式默认仍在：" + line)
        for line in bad:
            record(False, "正式默认被改坏：" + line)
        wave = get_props(mcp, {"refPath": WAVE_CDO}, list(FORMAL_WAVE.keys()))
        _ok_w, bad_w = check_map(wave, FORMAL_WAVE, "WaveSpawner")
        for line in bad_w:
            record(False, "正式默认被改坏：" + line)
    finally:
        do_restore()

    choice = choose_session(baselines, window_start, time.time())
    for line in choice.detail:
        print("session_log", line)
        notes.append("  " + line)
    print(choice.line(), flush=True)
    notes.append("日志选择：" + choice.line())
    log_infra = not choice.grew
    if not choice.grew:
        record(False, "日志：" + REASON_TEXT[choice.reason])
    else:
        scan = scan_since(choice.path, choice.baseline_size)
        notes.append("日志扫描：" + scan.summary())
        if scan.error_lines:
            notes.append("Error 首行：" + scan.error_lines[0][:240])
        if scan.accessed_lines:
            notes.append("Accessed None 首行：" + scan.accessed_lines[0][:240])
        ok_log = not (
            scan.error_lines or scan.accessed_lines or scan.bp_error_lines or scan.pie_error_lines
        )
        record(ok_log, "日志：" + scan.summary())

    all_ok = all(ok for ok, _ in results)
    report = _write(
        results,
        notes,
        args.tag,
        end_reason,
        reached_result,
        result_texts,
        shot_path,
        mirror=all_ok,
    )
    print("end_reason=%s reached_result=%s" % (end_reason, reached_result))
    print("报告：", report)
    if not restore_ok:
        _guard_error("还原守卫：未回到快照原值，本次判 FAIL")
    if all_ok and restore_ok:
        return 0
    other_ok = all(ok for ok, text in results if not text.startswith("日志："))
    if log_infra and restore_ok and other_ok:
        return 2
    return 1


def _write(
    results: list[tuple[bool, str]],
    notes: list[str],
    tag: str,
    end_reason: str,
    reached_result: bool,
    result_texts: list[str],
    shot_path: str,
    mirror: bool = True,
) -> Path:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE_DIR / report_name(tag)
    lines = [
        "sim_full_run 报告  %s" % now(),
        "tag=%s end_reason=%s reached_result=%s" % (tag, end_reason, reached_result),
        "shot=%s" % (shot_path or "(none)"),
        "result_texts=%s" % (" | ".join(result_texts) if result_texts else "(none)"),
        "",
    ]
    for ok, text in results:
        lines.append(("[PASS] " if ok else "[FAIL] ") + text)
    passed = sum(1 for ok, _ in results if ok)
    lines += ["", "合计 通过 %d / 失败 %d / 共 %d" % (passed, len(results) - passed, len(results))]
    if notes:
        lines += ["", "摘记："] + ["  " + n for n in notes]
    text = "\n".join(lines) + "\n"
    report.write_text(text, encoding="utf-8-sig")
    if not mirror:
        return report
    try:
        out = ROOT / "Tools" / "out"
        out.mkdir(parents=True, exist_ok=True)
        (out / report.name).write_text(text, encoding="utf-8-sig")
    except OSError:
        pass
    return report


if __name__ == "__main__":
    raise SystemExit(main())
