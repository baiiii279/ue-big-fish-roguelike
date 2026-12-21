# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import v7_white_dragon_check as C

BASE_BP = C.ENEMY_BASE_ASSET + '.BP_EnemyBase'
BASE_CDO = C.ENEMY_BASE_ASSET + '.Default__BP_EnemyBase_C'
GPT_BP = C.GPT_ASSET + '.BP_Enemy_GPT'
GPT_CDO = C.GPT_ASSET + '.Default__BP_Enemy_GPT_C'
GRAPH = BASE_BP + ':InitAnimParams'
MAKE_VECTOR_TYPE = 'Math|Vector|MakeVector'
SCALE_TYPE = 'Transformation|SetRelativeScale3D'


def _expect(condition, message):
    if not condition:
        raise RuntimeError(message)


def _nodes(mcp, graph):
    from mcp_ue import TS_BP, ref_path, unwrap

    nodes = unwrap(mcp.call(TS_BP, 'find_nodes', {'graph': {'refPath': graph}, 'title': '', 'entry_points_only': False}, 120)) or []
    refs = [ref_path(node) for node in nodes if ref_path(node)]
    infos = unwrap(mcp.call(TS_BP, 'get_node_infos', {'nodes': [{'refPath': ref} for ref in refs]}, 300)) or []
    return infos


def _pin_desc(node_ref, direction, pin):
    pid = pin.get('pin_id') or {}
    return {
        'node': {'refPath': node_ref},
        'direction': pid.get('direction') or direction,
        'index_id': int(pid.get('index_id', pin.get('index_id'))),
    }


def _pin(info, direction, name):
    key = 'output_pins' if direction == 'output' else 'input_pins'
    for pin in (info.get(key) or []):
        if str(pin.get('name')) == name:
            return pin
    raise RuntimeError('缺少引脚 %s %s %s' % (info.get('node'), direction, name))


def _connect(mcp, src_ref, src_info, src_name, dst_ref, dst_info, dst_name):
    from mcp_ue import TS_BP

    mcp.call(TS_BP, 'connect_pins', {
        'output_pin': _pin_desc(src_ref, 'EGPD_Output', _pin(src_info, 'output', src_name)),
        'input_pin': _pin_desc(dst_ref, 'EGPD_Input', _pin(dst_info, 'input', dst_name)),
    }, 120)


def _compile(mcp, blueprint):
    from mcp_ue import TS_BP

    mcp.call(TS_BP, 'compile_blueprint', {'blueprint': {'refPath': blueprint}, 'warnings_as_errors': False}, 240)


def _ensure_variable(mcp, blueprint):
    from mcp_ue import TS_BP, unwrap

    names = unwrap(mcp.call(TS_BP, 'list_variables', {'blueprint': {'refPath': blueprint}}, 120)) or []
    names = [str(name) for name in names]
    if C.BODY_SCALE_VAR in names:
        return False
    print('add_variable %s %s' % (blueprint, C.BODY_SCALE_VAR), flush=True)
    mcp.call(TS_BP, 'add_variable', {'blueprint': {'refPath': blueprint}, 'name': C.BODY_SCALE_VAR, 'type_name': 'float'}, 120)
    return True


def _set_cdo(mcp, blueprint, cdo_ref, value):
    from mcp_ue import get_props, set_props

    ok = set_props(mcp, {'refPath': cdo_ref}, {C.BODY_SCALE_VAR: float(value)})
    _expect(ok, 'set_properties %s.%s 失败' % (cdo_ref, C.BODY_SCALE_VAR))
    _compile(mcp, blueprint)
    got = get_props(mcp, {'refPath': cdo_ref}, [C.BODY_SCALE_VAR])
    _expect(C._num(C._get(got, C.BODY_SCALE_VAR)) is not None and abs(float(C._get(got, C.BODY_SCALE_VAR)) - float(value)) <= 1e-4,
            '%s.%s 读回 %s，应为 %s' % (cdo_ref, C.BODY_SCALE_VAR, got.get(C.BODY_SCALE_VAR), value))
    print('SET %s.%s=%s' % (blueprint.rsplit('.', 1)[-1], C.BODY_SCALE_VAR, value), flush=True)


def _remove_duplicate_body_scale_vars(mcp):
    from mcp_ue import TS_BP, unwrap

    names = unwrap(mcp.call(TS_BP, 'list_variables', {'blueprint': {'refPath': GPT_BP}}, 120)) or []
    strays = [str(name) for name in names if str(name) == C.BODY_SCALE_VAR or str(name).startswith(C.BODY_SCALE_VAR + '_')]
    for name in strays:
        mcp.call(TS_BP, 'remove_variable', {'blueprint': {'refPath': GPT_BP}, 'name': name}, 120)
        print('REMOVE_VAR %s.%s' % (GPT_BP.rsplit('.', 1)[-1], name), flush=True)
    if strays:
        _compile(mcp, GPT_BP)


def _ensure_scale_graph(mcp):
    infos = _nodes(mcp, GRAPH)
    by_ref = {C._node_ref(info): info for info in infos if isinstance(info, dict)}

    def find(suffix):
        return [ref for ref, info in by_ref.items() if str(info.get('type_id') or '').endswith('|' + suffix)]

    scale_nodes = find('SetRelativeScale3D')
    if scale_nodes:
        print('scale graph already present', scale_nodes, flush=True)
        return
    set_body = find('SetBodyMesh')
    _expect(len(set_body) == 1, 'InitAnimParams 的 SetBodyMesh 节点应为 1，实际 %d' % len(set_body))
    from mcp_ue import TS_BP, ref_path, unwrap

    created = {}
    for key, type_id, x, y in (
        ('Getter', 'Variables|Default|Get' + C.BODY_SCALE_VAR, 900, 420),
        ('Make', MAKE_VECTOR_TYPE, 1160, 420),
        ('Scale', SCALE_TYPE, 1420, 420),
    ):
        got = unwrap(mcp.call(TS_BP, 'create_node', {'graph': {'refPath': GRAPH}, 'type_id': type_id, 'pos': {'x': x, 'y': y}}, 120))
        ref = ref_path(got)
        _expect(bool(ref), 'create_node %s 未返回节点' % type_id)
        created[key] = ref
        print('CREATED', key, ref.rsplit('.', 1)[-1], type_id, flush=True)
    infos = _nodes(mcp, GRAPH)
    by_ref = {C._node_ref(info): info for info in infos if isinstance(info, dict)}
    set_body_info = by_ref[set_body[0]]
    getter_info = by_ref[created['Getter']]
    make_info = by_ref[created['Make']]
    scale_info = by_ref[created['Scale']]
    getter_out = next(pin for pin in (getter_info.get('output_pins') or []) if str(pin.get('name')) != 'then')
    getter_pin = str(getter_out.get('name'))
    _connect(mcp, set_body[0], set_body_info, 'then', created['Scale'], scale_info, 'execute')
    _connect(mcp, set_body[0], set_body_info, 'Output_Get', created['Scale'], scale_info, 'self')
    for axis in ('X', 'Y', 'Z'):
        _connect(mcp, created['Getter'], getter_info, getter_pin, created['Make'], make_info, axis)
    make_out = next(pin for pin in (make_info.get('output_pins') or []) if str(pin.get('name')) != 'then')
    _connect(mcp, created['Make'], make_info, str(make_out.get('name')), created['Scale'], scale_info, 'NewScale3D')
    _compile(mcp, BASE_BP)
    problems = []
    C._check_base_wiring(mcp, problems)
    _expect(not problems, 'BodyScale 接线读回失败：%s' % '; '.join(problems))
    print('GRAPH BodyMesh -> MakeVector(BodyScale) -> SetRelativeScale3D', flush=True)


def _remove_own_bodies(mcp, problems):
    from mcp_ue import TS_ACTOR, unwrap

    changed = []
    for label, asset in list(C.MOB_ASSETS) + [('GPT', C.GPT_ASSET)]:
        bp = asset + '.' + asset.rsplit('/', 1)[-1]
        _cdo, comps = C._static_mesh_components(mcp, bp)
        own = [ref for ref in comps if ref.startswith(bp + '_C:')]
        for ref in own:
            result = unwrap(mcp.call(TS_ACTOR, 'remove_component', {'component': {'refPath': ref}}, 120))
            print('REMOVE', ref.rsplit('.', 1)[-1], '->', result, flush=True)
            _expect(result is True, 'remove_component %s 失败' % ref)
        if own:
            _compile(mcp, bp)
            changed.append(asset)
    return changed


def _save(mcp, assets):
    from mcp_ue import is_dirty, save_assets

    ok = save_assets(mcp, list(assets))
    _expect(ok, 'save_assets 失败：%s' % assets)
    for asset in assets:
        _expect(not is_dirty(mcp, asset), '%s 保存后仍 dirty' % asset)


def _refresh_config_class_refs(mcp, problems):
    from mcp_ue import TS_BP, get_props, is_dirty, ref_path, save_assets, set_props, unwrap

    bp = '/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal'
    cdo = ref_path(unwrap(mcp.call(TS_BP, 'get_default_object', {'blueprint': {'refPath': bp}}, 60)))
    cfg = '/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C'
    ok = set_props(mcp, {'refPath': cfg}, {'GptSummonEnemyClass': {'refPath': cdo}})
    mcp.call(TS_BP, 'compile_blueprint', {'blueprint': {'refPath': '/Game/Game/Data/BP_GameConfig.BP_GameConfig'}, 'warnings_as_errors': False}, 120)
    got = get_props(mcp, {'refPath': cfg}, ['GptSummonEnemyClass'])
    if not ok or 'Default__BP_Enemy_Normal_C' not in json.dumps(got, ensure_ascii=False):
        problems.append('BP_GameConfig.GptSummonEnemyClass 重新绑定失败: %s' % got)
        return
    if not save_assets(mcp, ['/Game/Game/Data/BP_GameConfig']):
        problems.append('BP_GameConfig 保存失败')
    if is_dirty(mcp, '/Game/Game/Data/BP_GameConfig'):
        problems.append('BP_GameConfig 重新绑定后仍 dirty')
    print('REFRESH GptSummonEnemyClass', cdo, flush=True)


def _delete_old_packages(mcp, problems):
    from mcp_ue import TS_ASSET, unwrap

    old_assets = {
        '/Game/Game/Characters/GPT_Q_Bailong_R5/SM_GPT_Q_Bailong_R5',
        '/Game/Game/Characters/GPT_Q_Bailong_R5/MIC_GPT_Q_Bailong_R5',
        '/Game/Game/Characters/GPT_Q_Bailong_R5/T_GPT_Q_Bailong_R5_BaseColor',
        '/Game/Game/Characters/GPT_Q_Bailong/SM_GPT_Q_Bailong_Hunyuan',
        '/Game/Game/Characters/GPT_Q_Bailong/M_GPT_Q_Bailong_Hunyuan',
        '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_BaseColor',
        '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_MR',
        '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_N',
    }
    for asset in sorted(old_assets):
        if not unwrap(mcp.call(TS_ASSET, 'exists', {'path': asset}, 60)):
            continue
        try:
            refs = [C._pkg(item) for item in (unwrap(mcp.call(TS_ASSET, 'get_referencers', {'asset_path': asset}, 120)) or [])]
        except Exception as exc:
            problems.append('旧资产引用者读不到 %s：%s' % (asset, str(exc)[:100]))
            continue
        external = [item for item in refs if item not in old_assets]
        if external:
            problems.append('旧资产仍有外部引用，拒绝删除 %s：%s' % (asset, [item.rsplit('/', 1)[-1] for item in external]))
        else:
            print('NO_EXTERNAL_REFS', asset.rsplit('/', 1)[-1], 'internal=%d' % len(refs), flush=True)
    if problems:
        return
    for folder in ('/Game/Game/Characters/GPT_Q_Bailong_R5', '/Game/Game/Characters/GPT_Q_Bailong'):
        fs_path = ROOT / 'Content' / folder.split('/Game/', 1)[1]
        if not unwrap(mcp.call(TS_ASSET, 'exists', {'path': folder}, 60)) and not fs_path.exists():
            print('ALREADY_GONE', folder, flush=True)
            continue
        try:
            ok = unwrap(mcp.call(TS_ASSET, 'delete', {'path': folder}, 180))
            print('DELETE', folder, '->', ok, flush=True)
        except Exception as exc:
            problems.append('删除旧资产目录失败 %s：%s' % (folder, str(exc)[:120]))
            continue
    for folder in ('Content/Game/Characters/GPT_Q_Bailong_R5', 'Content/Game/Characters/GPT_Q_Bailong'):
        path = ROOT / folder
        if path.exists():
            assets = [item for item in path.rglob('*.uasset') if item.is_file()]
            if assets:
                problems.append('%s 仍在盘：%s' % (folder, [item.name for item in assets]))
            else:
                shutil.rmtree(path)
                print('RMDIR', folder, flush=True)


def apply(mcp):
    from mcp_ue import get_props, is_dirty, is_pie_running

    _expect(not is_pie_running(mcp), 'IsPIERunning=True，拒绝写入')
    problems: list[str] = []
    _cdo, base_comps = C._static_mesh_components(mcp, BASE_BP)
    base_body = [ref for ref in base_comps if ref.endswith(C.BASE_BODY_SUFFIX)]
    _expect(len(base_body) == 1, 'BP_EnemyBase 共用 Body 模板不唯一：%s' % base_body)
    base_props = get_props(mcp, {'refPath': base_body[0]}, list(C.BODY_PROPS))
    base_scale = C._check_body(base_props, 'BP_EnemyBase', problems)
    _expect(base_scale is not None and not problems, '现有共用 Body 不是干净的 V7：%s' % '; '.join(problems))

    _ensure_variable(mcp, BASE_BP)
    _compile(mcp, BASE_BP)
    _remove_duplicate_body_scale_vars(mcp)
    _set_cdo(mcp, BASE_BP, BASE_CDO, base_scale)
    _set_cdo(mcp, GPT_BP, GPT_CDO, base_scale * C.BOSS_BODY_SCALE)
    for _label, asset in C.MOB_ASSETS:
        mob_bp = asset + '.' + asset.rsplit('/', 1)[-1]
        mob_cdo = asset + '.Default__' + asset.rsplit('/', 1)[-1] + '_C'
        _set_cdo(mcp, mob_bp, mob_cdo, base_scale)
    _ensure_scale_graph(mcp)
    changed = _remove_own_bodies(mcp, problems)
    _expect(not problems, '; '.join(problems))
    assets = [C.ENEMY_BASE_ASSET, C.GPT_ASSET] + [asset for _label, asset in C.MOB_ASSETS]
    _save(mcp, assets)
    _refresh_config_class_refs(mcp, problems)
    _delete_old_packages(mcp, problems)
    _expect(not problems, '; '.join(problems))
    left = C.online_problems(mcp) + C.offline_problems(ROOT)
    for text in left:
        print('FAIL', text, flush=True)
    print('APPLY_134', 'PASS' if not left else 'FAIL', 'problems=%d' % len(left), flush=True)
    return 0 if not left else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description='#134 把 GPT 与三小怪统一到 V7 并删除旧白龙（只对专用后台编辑器执行）')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--mcp-url', default='')
    args = ap.parse_args(argv)
    if not args.apply:
        print('APPLY_134 dry-run: 新增 BP_EnemyBase.BodyScale 变量、InitAnimParams 接 MakeVector(BodyScale)->SetRelativeScale3D、GPT 默认 1.25 倍、移除四个子类的隐藏 Body_0，再删 R5/Hunyuan 资产；需要 --apply --mcp-url')
        return 0
    if not args.mcp_url:
        ap.error('--apply requires an explicit --mcp-url for the dedicated editor')
    from mcp_ue import Mcp, probe_mcp

    ok, text = probe_mcp(args.mcp_url)
    print('PROBE', args.mcp_url, text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=args.mcp_url, client_name='apply-134-v7-white-dragon')
    mcp.initialize()
    return apply(mcp)


if __name__ == '__main__':
    raise SystemExit(main())
