# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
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

BP_ASSET = '/Game/Game/Enemies/BP_GptSkillWarning'
BP_OBJECT = '/Game/Game/Enemies/BP_GptSkillWarning.BP_GptSkillWarning'
GRAPH = BP_OBJECT + ':EventGraph'
EVENT_NAME = 'OnGptWarningStarted'
MESH_BRANCHES = (
    ('Fan', 'GetFanMesh', 'FanMesh', 100.0),
    ('Charge', 'GetChargeMesh', 'ChargeMesh', 100.0),
    ('Summon', 'GetSummonMesh', 'SummonMesh', 50.0),
)
SWITCH_TYPE = 'Utilities|FlowControl|Switch|SwitchonEGptSkillWarningShape'
DIVIDE_TYPE = 'Utilities|Operators|Divide'
MAKE_VECTOR_TYPE = 'Math|Vector|MakeVector'
VISIBILITY_TYPE = 'Rendering|SetVisibility'
SCALE_TYPE = 'Transformation|SetRelativeScale3D'


def pin_index(pin: dict) -> int:
    return int((pin.get('pin_id') or {}).get('index_id'))


def pin_desc(node_ref: str, direction: str, pin: dict) -> dict:
    return {'node': {'refPath': node_ref}, 'direction': direction, 'index_id': pin_index(pin)}


def pin_named(info: dict, name: str, direction: str = 'input') -> dict:
    key = 'output_pins' if direction == 'output' else 'input_pins'
    for pin in info.get(key) or []:
        if str(pin.get('name')) == name:
            return pin
    raise RuntimeError('node %s has no %s pin %s: %s' % (info.get('node'), direction, name, [p.get('name') for p in info.get(key) or []]))


def connected_refs(info: dict, name: str, direction: str = 'input') -> list[str]:
    pin = pin_named(info, name, direction)
    out = []
    for conn in pin.get('connected_pins') or []:
        ref = str((conn.get('node') or {}).get('refPath') or conn.get('refPath') or '')
        if ref:
            out.append(ref)
    return out


def node_info_by_type(infos: dict, needle: str) -> list[str]:
    return [ref for ref, info in infos.items() if needle in str(info.get('type_id') or '')]


def graph_infos(m, M) -> dict:
    nodes = M.unwrap(m.call(M.TS_BP, 'find_nodes', {'graph': {'refPath': GRAPH}, 'title': '', 'entry_points_only': False}, 300)) or []
    refs = [M.ref_path(n) for n in nodes if M.ref_path(n)]
    if not refs:
        return {}
    infos = M.unwrap(m.call(M.TS_BP, 'get_node_infos', {'nodes': [{'refPath': ref} for ref in refs]}, 600)) or []
    return {M.ref_path(info.get('node')): info for info in infos if isinstance(info, dict)}


def create(m, M, type_id: str, x: int, y: int) -> str:
    got = M.unwrap(m.call(M.TS_BP, 'create_node', {'graph': {'refPath': GRAPH}, 'type_id': type_id, 'pos': {'x': x, 'y': y}}, 120))
    ref = M.ref_path(got)
    if not ref:
        raise RuntimeError('create_node returned no node: %s %r' % (type_id, got))
    return ref


def connect(m, M, src_ref: str, src_info: dict, src_name: str, dst_ref: str, dst_info: dict, dst_name: str) -> None:
    out_pin = pin_desc(src_ref, 'EGPD_Output', pin_named(src_info, src_name, 'output'))
    in_pin = pin_desc(dst_ref, 'EGPD_Input', pin_named(dst_info, dst_name, 'input'))
    m.call(M.TS_BP, 'connect_pins', {'output_pin': out_pin, 'input_pin': in_pin}, 120)


def set_pin(m, M, node_ref: str, info: dict, name: str, value: str) -> None:
    pin = pin_desc(node_ref, 'EGPD_Input', pin_named(info, name, 'input'))
    got = M.unwrap(m.call(M.TS_BP, 'set_pin_value', {'pin': pin, 'value': value}, 120))
    print('SET_PIN %s.%s = %s' % (node_ref.rsplit('.', 1)[-1], name, value), flush=True)


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def reset_graph(m, M) -> None:
    infos = graph_infos(m, M)
    removed = 0
    for ref, info in infos.items():
        if not str(info.get('type_id') or '').startswith('AddEvent|'):
            M.unwrap(m.call(M.TS_BP, 'delete_node', {'node': {'refPath': ref}}, 120))
            removed += 1
    print('RESET removed_nodes=%d' % removed, flush=True)


def build(m, M) -> dict:
    infos = graph_infos(m, M)
    event_refs = [ref for ref, info in infos.items() if 'GptWarningStarted' in str(info.get('type_id') or '')]
    require(len(event_refs) == 1, '需要恰好一个 OnGptWarningStarted 事件节点，实际 %d' % len(event_refs))
    event_ref = event_refs[0]
    leftovers = [ref for ref, info in infos.items() if not str(info.get('type_id') or '').startswith('AddEvent|')]
    require(not leftovers, 'EventGraph 已有非 AddEvent 节点，请加 --reset 后重建: %s' % [infos[r].get('type_id') for r in leftovers[:8]])
    switch_ref = create(m, M, SWITCH_TYPE, -520, -520)
    infos = graph_infos(m, M)
    event = infos[event_ref]
    switch = infos[switch_ref]
    connect(m, M, event_ref, event, 'then', switch_ref, switch, 'execute')
    connect(m, M, event_ref, event, 'InShape', switch_ref, switch, 'Selection')
    print('SWITCH connected selection and exec', flush=True)
    created = {}
    for index, (branch, getter_type, component_name, divisor) in enumerate(MESH_BRANCHES):
        base_y = -520 + index * 470
        getter_ref = create(m, M, 'Variables|Default|' + getter_type, 400, base_y - 90)
        divide_ref = create(m, M, DIVIDE_TYPE, 650, base_y - 90)
        make_ref = create(m, M, MAKE_VECTOR_TYPE, 900, base_y - 70)
        vis_ref = create(m, M, VISIBILITY_TYPE, 1200, base_y)
        scale_ref = create(m, M, SCALE_TYPE, 1500, base_y)
        created[branch] = (getter_ref, divide_ref, make_ref, vis_ref, scale_ref)
        infos = graph_infos(m, M)
        event = infos[event_ref]
        switch = infos[switch_ref]
        getter = infos[getter_ref]
        make = infos[make_ref]
        vis = infos[vis_ref]
        scale = infos[scale_ref]
        set_pin(m, M, vis_ref, vis, 'bNewVisibility', 'true')
        set_pin(m, M, make_ref, make, 'Z', '1.0')
        if branch == 'Charge':
            set_pin(m, M, make_ref, make, 'Y', '1.0')
        connect(m, M, switch_ref, switch, branch, vis_ref, vis, 'execute')
        connect(m, M, getter_ref, getter, component_name, vis_ref, vis, 'self')
        connect(m, M, getter_ref, getter, component_name, scale_ref, scale, 'self')
        connect(m, M, vis_ref, vis, 'then', scale_ref, scale, 'execute')
        connect(m, M, make_ref, make, 'ReturnValue', scale_ref, scale, 'NewScale3D')
        infos = graph_infos(m, M)
        event = infos[event_ref]
        divide = infos[divide_ref]
        connect(m, M, event_ref, event, 'InRange', divide_ref, divide, 'A')
        infos = graph_infos(m, M)
        divide = infos[divide_ref]
        set_pin(m, M, divide_ref, divide, 'B', ('%.1f' % divisor))
        infos = graph_infos(m, M)
        divide = infos[divide_ref]
        make = infos[make_ref]
        connect(m, M, divide_ref, divide, 'ReturnValue', make_ref, make, 'X')
        if branch != 'Charge':
            connect(m, M, divide_ref, divide, 'ReturnValue', make_ref, make, 'Y')
        print('BRANCH %s wired: visibility + scale /%.0f' % (branch, divisor), flush=True)
    infos = graph_infos(m, M)
    verify(infos, event_ref, switch_ref, created)
    print('GRAPH_BUILD_OK nodes=%d' % len(infos), flush=True)
    return {'event': event_ref, 'switch': switch_ref, 'branches': created}


def verify(infos: dict, event_ref: str, switch_ref: str, created: dict) -> None:
    event = infos[event_ref]
    switch = infos[switch_ref]
    problems = []
    if switch_ref not in connected_refs(event, 'then', 'output'):
        problems.append('event then 未接 Switch.execute')
    if event_ref not in connected_refs(switch, 'Selection', 'input'):
        problems.append('Switch.Selection 未接 InShape')
    for branch, getter_type, component_name, divisor in MESH_BRANCHES:
        getter_ref, divide_ref, make_ref, vis_ref, scale_ref = created[branch]
        getter = infos[getter_ref]
        divide = infos[divide_ref]
        make = infos[make_ref]
        vis = infos[vis_ref]
        scale = infos[scale_ref]
        if vis_ref not in connected_refs(switch, branch, 'output'):
            problems.append('%s Switch.%s 未接 SetVisibility.execute' % (branch, branch))
        if switch_ref not in connected_refs(vis, 'execute', 'input'):
            problems.append('%s SetVisibility.execute 来源不是 Switch' % branch)
        if str(pin_named(vis, 'bNewVisibility', 'input').get('value')).lower() != 'true':
            problems.append('%s bNewVisibility 不是 true: %r' % (branch, pin_named(vis, 'bNewVisibility', 'input').get('value')))
        if getter_ref not in connected_refs(vis, 'self', 'input'):
            problems.append('%s SetVisibility.self 未接 %s' % (branch, component_name))
        if getter_ref not in connected_refs(scale, 'self', 'input'):
            problems.append('%s SetRelativeScale3D.self 未接 %s' % (branch, component_name))
        if scale_ref not in connected_refs(vis, 'then', 'output'):
            problems.append('%s SetVisibility.then 未接 SetRelativeScale3D' % branch)
        if make_ref not in connected_refs(scale, 'NewScale3D', 'input'):
            problems.append('%s SetRelativeScale3D.NewScale3D 未接 MakeVector' % branch)
        if event_ref not in connected_refs(divide, 'A', 'input'):
            problems.append('%s Divide.A 未接 InRange' % branch)
        try:
            if abs(float(pin_named(divide, 'B', 'input').get('value')) - divisor) > 1e-6:
                problems.append('%s Divide.B 值不是 %s' % (branch, divisor))
        except Exception as exc:
            problems.append('%s Divide.B 值读不到: %s' % (branch, str(exc)[:100]))
        if divide_ref not in connected_refs(make, 'X', 'input'):
            problems.append('%s MakeVector.X 未接 Divide' % branch)
        try:
            if abs(float(pin_named(make, 'Z', 'input').get('value')) - 1.0) > 1e-6:
                problems.append('%s MakeVector.Z 不是 1' % branch)
        except Exception as exc:
            problems.append('%s MakeVector.Z 值读不到: %s' % (branch, str(exc)[:100]))
        if branch == 'Charge':
            try:
                y_conn = connected_refs(make, 'Y', 'input')
                y_val = pin_named(make, 'Y', 'input').get('value')
                if y_conn or abs(float(y_val) - 1.0) > 1e-6:
                    problems.append('Charge MakeVector.Y 应为 1 常量')
            except Exception as exc:
                problems.append('Charge MakeVector.Y 读不到: %s' % (str(exc)[:100]))
        else:
            if divide_ref not in connected_refs(make, 'Y', 'input'):
                problems.append('%s MakeVector.Y 未接 Divide' % branch)
    require(not problems, '接线读回校验失败: ' + '; '.join(problems))


def refresh_warning_class_reference(m, M) -> None:
    expected = F.FORMAL_CLASS_CFG['GptWarningActorClass']
    got = M.unwrap(m.call(M.TS_BP, 'get_default_object', {'blueprint': {'refPath': BP_OBJECT}}, 120))
    current = M.ref_path(got) if isinstance(got, dict) else str(got or '')
    require(current == expected, '警告类 CDO 路径 %r 与 FORMAL_CLASS_CFG %r 不一致' % (current, expected))
    ok = M.set_props(m, {'refPath': F.CFG_CDO}, {'GptWarningActorClass': {'refPath': current}})
    readback = M.get_props(m, {'refPath': F.CFG_CDO}, ['GptWarningActorClass'])
    print('REBIND GptWarningActorClass', ok, json.dumps(readback, ensure_ascii=False)[:300], flush=True)
    require(ok and 'Default__BP_GptSkillWarning_C' in json.dumps(readback, ensure_ascii=False), 'GptWarningActorClass 重新绑定失败')
    saved = M.save_assets(m, [F.CFG_ASSET])
    dirty = M.is_dirty(m, F.CFG_ASSET)
    print('CFG_SAVE', saved, 'dirty', dirty, flush=True)
    require(bool(saved) and not dirty, 'BP_GameConfig 保存未确认落盘')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--reset', action='store_true')
    parser.add_argument('--mcp-url', default=None)
    args = parser.parse_args(argv)
    if not args.execute:
        print('DRY_RUN editor_123_warning_graph: event OnGptWarningStarted -> Switch on EGptSkillWarningShape -> Fan/Charge/Summon SetVisibility(true) + SetRelativeScale3D(Range/100 or /50, 1)')
        return 0
    import mcp_ue as M
    url = args.mcp_url or os.environ.get('UE_MCP_URL') or M.MCP_URL
    if (urlsplit(url).port or 80) == 8000:
        print('REFUSE default port 8000'); return 2
    ok, text = M.probe_mcp(url, 1.5)
    print('PROBE', text, flush=True)
    if not ok:
        return 2
    m = M.Mcp(url=url, client_name='r5-123-warning-graph'); m.initialize(60)
    if M.is_pie_running(m):
        print('REFUSE PIE running'); return 3
    if args.reset:
        reset_graph(m, M)
    created = build(m, M)
    m.call(M.TS_BP, 'compile_blueprint', {'blueprint': {'refPath': BP_OBJECT}, 'warnings_as_errors': False}, 300)
    infos = graph_infos(m, M)
    require(created['event'] in infos and created['switch'] in infos, 'compile 后事件或 Switch 节点丢失')
    verify(infos, created['event'], created['switch'], created['branches'])
    saved = M.save_assets(m, [BP_ASSET])
    dirty = M.is_dirty(m, BP_ASSET)
    print('SAVE', saved, 'dirty', dirty, flush=True)
    if not saved or dirty:
        return 1
    refresh_warning_class_reference(m, M)
    print('GRAPH_OK %s %s' % (EVENT_NAME, BP_OBJECT), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
