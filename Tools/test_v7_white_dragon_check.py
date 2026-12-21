import contextlib
import copy
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import v7_white_dragon_check as check

TS_ACTOR = 'editor_toolset.toolsets.actor.ActorTools'
TS_ASSET = 'editor_toolset.toolsets.asset.AssetTools'
TS_BP = 'editor_toolset.toolsets.blueprint.BlueprintTools'
TS_OBJECT = 'editor_toolset.toolsets.object.ObjectTools'
TS_STATICMESH = 'editor_toolset.toolsets.static_mesh.StaticMeshTools'

BASE_BODY = '/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase_C:Body_GEN_VARIABLE'
GRAPH = '/Game/Game/Enemies/BP_EnemyBase.BP_EnemyBase:InitAnimParams'


def make_state():
    nodes = {
        'SetBodyMesh': '|SetBodyMesh',
        'Scale': 'Transformation|SetRelativeScale3D',
        'Make': 'Math|Vector|MakeVector',
        'Getter': 'Variables|Default|GetBodyScale',
    }
    refs = {key: GRAPH + '.K2Node_' + key for key in nodes}
    infos = [
        {
            'node': {'refPath': refs['SetBodyMesh']},
            'type_id': nodes['SetBodyMesh'],
            'input_pins': [],
            'output_pins': [{'name': 'then', 'connected_pins': [{'node': {'refPath': refs['Scale']}}]}],
        },
        {
            'node': {'refPath': refs['Scale']},
            'type_id': nodes['Scale'],
            'input_pins': [
                {'name': 'execute', 'connected_pins': [{'node': {'refPath': refs['SetBodyMesh']}}]},
                {'name': 'self', 'connected_pins': [{'node': {'refPath': refs['SetBodyMesh']}}]},
                {'name': 'NewScale3D', 'connected_pins': [{'node': {'refPath': refs['Make']}}]},
            ],
            'output_pins': [],
        },
        {
            'node': {'refPath': refs['Make']},
            'type_id': nodes['Make'],
            'input_pins': [
                {'name': axis, 'connected_pins': [{'node': {'refPath': refs['Getter']}}]} for axis in ('X', 'Y', 'Z')
            ],
            'output_pins': [],
        },
        {'node': {'refPath': refs['Getter']}, 'type_id': nodes['Getter'], 'input_pins': [], 'output_pins': []},
    ]
    return {
        'old_existing': set(),
        'slots': [check.V7_SLOT],
        'material_for_slot': check.V7_MATERIAL_PACKAGE + '.bailong_v7_textured_material_0',
        'tris': check.V7_TRIANGLES,
        'lods': check.V7_LOD_COUNT,
        'bounds_min_z': check.V7_Z_MIN,
        'bounds_max_z': check.V7_Z_MAX,
        'extra_refs': set(),
        'missing_refs': [],
        'own_components': {},
        'body_props': {
            'StaticMesh': {'refPath': check.V7_MESH_OBJECT},
            'OverrideMaterials': [{'refPath': check.V7_MATERIAL_PACKAGE + '.bailong_v7_textured_material_0'}],
            'RelativeScale3D': {'x': 1.6125131016689511, 'y': 1.6125131016689511, 'z': 1.6125131016689511},
            'CastShadow': False,
            'bHiddenInGame': False,
            'bGenerateOverlapEvents': True,
        },
        'scales': {'Base': 1.6125131016689511, 'Normal': 1.6125131016689511, 'Fast': 1.6125131016689511, 'Heavy': 1.6125131016689511, 'GPT': 2.0156413770861888},
        'graph_infos': infos,
        'refs': {
            check.V7_MESH_PACKAGE: ['/Game/Game/Enemies/BP_EnemyBase', '/Game/Game/Enemies/BP_Enemy_Boss'],
            check.V7_MATERIAL_PACKAGE: ['/Game/Game/Enemies/BP_EnemyBase', '/Game/Game/Enemies/BP_Enemy_Boss', check.V7_MESH_PACKAGE],
        },
    }


def _bp_name(blueprint):
    asset = str(blueprint).split('.')[0]
    return asset, asset.rsplit('/', 1)[-1]


class FakeMcp:
    def __init__(self, state):
        self.state = state

    def call(self, toolset, tool, args, timeout):
        st = self.state
        if tool == 'exists':
            path = args['path']
            if path in st['old_existing']:
                return True
            if 'Characters/GPT_Q_Bailong' in path and 'GPT_Q_Bailong_V7' not in path:
                return path in st['old_existing']
            return True
        if tool == 'get_default_object':
            asset, name = _bp_name(args['blueprint']['refPath'])
            return {'refPath': asset + '.Default__' + name + '_C'}
        if tool == 'get_components':
            actor = args['actor']['refPath']
            asset = actor.split('.')[0]
            role = asset.rsplit('_', 1)[-1]
            if asset.endswith('BP_EnemyBase'):
                return [{'refPath': BASE_BODY}]
            refs = [{'refPath': BASE_BODY}]
            own = st['own_components'].get(asset, [])
            for item in own:
                refs.append({'refPath': item})
            return refs
        if tool == 'get_properties':
            instance = args['instance']['refPath']
            props = args['properties']
            if instance == BASE_BODY:
                return {name: copy.deepcopy(st['body_props'][name]) for name in props if name in st['body_props']}
            if instance.startswith('/Game/Game/Enemies/BP_Enemy') and '.Default__' in instance:
                role = instance.split('.Default__', 1)[0].rsplit('/', 1)[-1].replace('BP_Enemy_', '').replace('BP_EnemyBase', 'Base')
                value = st['scales'].get(role)
                out = {}
                for name in props:
                    if value is not None and name == check.BODY_SCALE_VAR:
                        out[name] = value
                return out
            return {}
        if tool == 'get_material_slots':
            return copy.deepcopy(st['slots'])
        if tool == 'get_material':
            return {'refPath': st['material_for_slot']}
        if tool == 'get_triangle_count':
            return st['tris']
        if tool == 'get_lod_count':
            return st['lods']
        if tool == 'get_bounds':
            return {'min': {'z': st['bounds_min_z']}, 'max': {'z': st['bounds_max_z']}, 'isValid': True}
        if tool == 'get_referencers':
            path = args['asset_path']
            refs = list(st['refs'].get(path, []))
            if path == check.V7_MESH_PACKAGE:
                refs += sorted(st['extra_refs'])
            elif path == check.V7_MATERIAL_PACKAGE:
                refs += sorted(st['extra_refs'])
            refs = [item for item in refs if item not in st['missing_refs']]
            return refs
        if tool == 'find_nodes':
            return [{'refPath': info['node']['refPath']} for info in st['graph_infos']]
        if tool == 'get_node_infos':
            wanted = {item['refPath'] for item in args['nodes']}
            return [copy.deepcopy(info) for info in st['graph_infos'] if info['node']['refPath'] in wanted]
        raise AssertionError('unexpected call %s %s %s' % (toolset, tool, args))


def online(state):
    return check.online_problems(FakeMcp(state))


def make_offline_root(tmp):
    root = Path(tmp)
    for rel in (
        'Content/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7.uasset',
        'Content/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/Materials/bailong_v7_textured_material_0.uasset',
        'Content/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/Textures/bailong_v7_textured_texture_0.uasset',
        'Content/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/Textures/bailong_v7_textured_texture_1.uasset',
        'Content/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured/Textures/bailong_v7_textured_texture_2.uasset',
        'Content/Game/Characters/GPT_Q_Bailong_V7/README.md',
        'Content/Game/Enemies/BP_EnemyBase.uasset',
        check.V7_SOURCE,
        '设计/美术/Q版AI娘/3D/bailong_prompts_extract.txt',
        '设计/美术/Q版AI娘/生成记录/jimeng_gen_bailong_v7.json',
        'Tools/verify_gate.py',
        'Tools/check_asset_hash.py',
    ) + check.REQUIRED_TEXT_ARCHIVES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        text = 'v7_white_dragon_check\n' if rel == 'Tools/verify_gate.py' else 'evidence\n'
        path.write_text(text, encoding='utf-8')
    return root


def main():
    failures = 0

    def expect(name, condition):
        nonlocal failures
        if not condition:
            print('FAIL', name)
            failures += 1

    with tempfile.TemporaryDirectory() as tmp:
        root = make_offline_root(tmp)
        expect('clean offline root passes', check.offline_problems(root) == [])
        (root / 'Content/Game/Characters/GPT_Q_Bailong_R5').mkdir(parents=True)
        expect('old R5 asset dir rejected', any('旧白龙资产目录' in p for p in check.offline_problems(root)))
        import shutil
        shutil.rmtree(root / 'Content/Game/Characters/GPT_Q_Bailong_R5')
        (root / 'Content/Game/Enemies/BP_Enemy_GPT.uasset').write_bytes(b'GPT_Q_Bailong_R5')
        expect('asset with stale R5 reference rejected', any('仍含淘汰白龙引用' in p for p in check.offline_problems(root)))
        (root / 'Content/Game/Enemies/BP_Enemy_GPT.uasset').write_bytes(b'clean')
        (root / '设计/美术/Q版AI娘/3D/hunyuan_gpt_q_bailong_r5.glb').write_bytes(b'x')
        expect('old R5 source model rejected', any('旧白龙二进制素材仍在' in p for p in check.offline_problems(root)))
        (root / '设计/美术/Q版AI娘/3D/hunyuan_gpt_q_bailong_r5.glb').unlink()
        (root / '设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5').mkdir()
        expect('old R5 source dir rejected', any('R5 源文件目录仍在' in p for p in check.offline_problems(root)))
        (root / '设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5').rmdir()
        (root / check.REQUIRED_TEXT_ARCHIVES[0]).unlink()
        expect('missing license record rejected', any('来源/许可文字档案缺失' in p for p in check.offline_problems(root)))
        (root / check.REQUIRED_TEXT_ARCHIVES[0]).write_text('evidence\n', encoding='utf-8')
        (root / 'Tools/gpt_r5_model_check.py').write_text('old', encoding='utf-8')
        expect('R5-only script rejected', any('R5 专用脚本仍在' in p for p in check.offline_problems(root)))
        (root / 'Tools/gpt_r5_model_check.py').unlink()
        gate = root / 'Tools/verify_gate.py'
        gate.write_text('--gpt-r5\n', encoding='utf-8')
        expect('stale gate flag rejected', any('仍挂 R5 旧检查' in p for p in check.offline_problems(root)))
        gate.write_text('v7_white_dragon_check\n', encoding='utf-8')
        (root / '设计/美术/Q版AI娘/样张').mkdir(parents=True)
        (root / '设计/美术/Q版AI娘/样张/gpt_q_bailong_dafeiyu_match_v7.png').write_bytes(b'x')
        expect('old white dragon draft image rejected', any('旧白龙二进制素材仍在' in p for p in check.offline_problems(root)))
        (root / '设计/美术/Q版AI娘/样张/gpt_q_bailong_dafeiyu_match_v7.png').unlink()
        hashes = root / 'Tools/check_asset_hash.py'
        hashes.write_text('GPT_Q_Bailong_R5', encoding='utf-8')
        expect('R5 asset-hash entry rejected', any('check_asset_hash 仍列 R5' in p for p in check.offline_problems(root)))

    state = make_state()
    expect('clean online state passes', online(state) == [])
    cases = []

    def case(name, mutate, fragment):
        s = make_state()
        mutate(s)
        cases.append((name, s, fragment))

    case('old package exists', lambda s: s['old_existing'].add(check.OLD_PACKAGES[0]), '淘汰白龙资产仍存在')
    case('GPT keeps own hidden body', lambda s: s['own_components'].update({'/Game/Game/Enemies/BP_Enemy_GPT': ['/Game/Game/Enemies/BP_Enemy_GPT.BP_Enemy_GPT_C:Body_0_GEN_VARIABLE']}), 'GPT 仍保留独立 Body 组件')
    case('Normal keeps own body', lambda s: s['own_components'].update({'/Game/Game/Enemies/BP_Enemy_Normal': ['/Game/Game/Enemies/BP_Enemy_Normal.BP_Enemy_Normal_C:Body_0_GEN_VARIABLE']}), 'Normal 仍保留独立 Body 组件')
    case('body still on R5 mesh', lambda s: s['body_props'].update({'StaticMesh': {'refPath': '/Game/Game/Characters/GPT_Q_Bailong_R5/SM_GPT_Q_Bailong_R5.SM_GPT_Q_Bailong_R5'}}), 'Body 网格是')
    case('body uses old material', lambda s: s['body_props'].update({'OverrideMaterials': [{'refPath': '/Game/Game/Characters/M_Q_Char.M_Q_Char'}]}), '材质不是唯一 V7 材质')
    case('body casts shadow', lambda s: s['body_props'].update({'CastShadow': True}), 'CastShadow')
    case('body hidden', lambda s: s['body_props'].update({'bHiddenInGame': True}), 'Body 被隐藏')
    case('body no overlap events', lambda s: s['body_props'].update({'bGenerateOverlapEvents': False}), '关闭了重叠事件')
    case('body non-uniform scale', lambda s: s['body_props'].update({'RelativeScale3D': {'x': 1.6125, 'y': 1.5, 'z': 1.6125}}), '缩放不是正三轴相等')
    case('body wrong height', lambda s: s['body_props'].update({'RelativeScale3D': {'x': 1.0, 'y': 1.0, 'z': 1.0}}), '世界高度')
    case('GPT not enlarged', lambda s: s['scales'].update({'GPT': 1.6125131016689511}), '没有放大')
    case('GPT wrong enlargement', lambda s: s['scales'].update({'GPT': 2.5}), '应约')
    case('base scale differs from template', lambda s: s['scales'].update({'Base': 1.1}), '与共用 Body 模板缩放')
    case('GPT multiplier missing', lambda s: s['scales'].update({'GPT': None}), 'CDO 缺 BodyScale')
    case('subclass still references V7 mesh', lambda s: s['extra_refs'].add('/Game/Game/Enemies/BP_Enemy_GPT'), '还直接引用')
    case('mesh wrong slot', lambda s: s.update({'slots': ['other_slot']}), '材质槽')
    case('material slot points elsewhere', lambda s: s.update({'material_for_slot': '/Game/Game/Characters/M_Q_Char.M_Q_Char'}), '材质槽')
    case('mesh triangles changed', lambda s: s.update({'tris': 149866}), 'LOD0 面数')
    case('mesh lods changed', lambda s: s.update({'lods': 2}), 'LOD 级数')
    case('mesh foot below zero', lambda s: s.update({'bounds_min_z': 1.0}), '脚底')
    case('mesh z top changed', lambda s: s.update({'bounds_max_z': 120.0}), '包围盒 Z 顶')
    case('graph missing scale node', lambda s: s.update({'graph_infos': [i for i in s['graph_infos'] if not str(i['type_id']).endswith('|SetRelativeScale3D')]}), 'SetRelativeScale3D 节点=0')
    case('graph scale not on exec', lambda s: s['graph_infos'][1]['input_pins'][0].update({'connected_pins': []}), 'execute 来源不是 SetBodyMesh')
    case('graph vector not from BodyScale', lambda s: s['graph_infos'][2]['input_pins'][0].update({'connected_pins': []}), 'MakeVector.X 没接 GetBodyScale')

    for name, st, fragment in cases:
        problems = online(st)
        if not any(fragment in text for text in problems):
            print('FAIL', name, 'fragment=%r problems=%r' % (fragment, problems))
            failures += 1

    print('V7_WHITE_DRAGON_CHECK_TEST failures=%d' % failures)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
