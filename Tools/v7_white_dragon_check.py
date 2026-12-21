# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

V7_FOLDER = 'Content/Game/Characters/GPT_Q_Bailong_V7'
V7_ROOT = '/Game/Game/Characters/GPT_Q_Bailong_V7/bailong_v7_textured'
V7_MESH_PACKAGE = V7_ROOT + '/StaticMeshes/SM_GPT_Q_Bailong_V7'
V7_MATERIAL_PACKAGE = V7_ROOT + '/Materials/bailong_v7_textured_material_0'
V7_MESH_OBJECT = V7_MESH_PACKAGE + '.SM_GPT_Q_Bailong_V7'
V7_SLOT = 'bailong_v7_textured_material_0'
V7_TRIANGLES = 12868
V7_LOD_COUNT = 1
V7_Z_MIN = 0.0
V7_Z_MAX = 111.62736511230469
V7_SOURCE = '设计/美术/Q版AI娘/3D/bailong_v7_textured.glb'

ENEMY_BASE_ASSET = '/Game/Game/Enemies/BP_EnemyBase'
MOB_ASSETS = (
    ('Normal', '/Game/Game/Enemies/BP_Enemy_Normal'),
    ('Fast', '/Game/Game/Enemies/BP_Enemy_Fast'),
    ('Heavy', '/Game/Game/Enemies/BP_Enemy_Heavy'),
)
GPT_ASSET = '/Game/Game/Enemies/BP_Enemy_GPT'
BODY_SCALE_VAR = 'BodyScale'
BOSS_BODY_SCALE = 1.25
MOB_HEIGHT = 180.0
HEIGHT_TOLERANCE = 2.0
BASE_BODY_SUFFIX = ':Body_GEN_VARIABLE'
BODY_PROPS = (
    'StaticMesh', 'OverrideMaterials', 'RelativeScale3D', 'CastShadow',
    'bHiddenInGame', 'bGenerateOverlapEvents',
)

OLD_CHARACTER_DIRS = ('GPT_Q_Bailong', 'GPT_Q_Bailong_R5')
OLD_PACKAGES = (
    '/Game/Game/Characters/GPT_Q_Bailong_R5',
    '/Game/Game/Characters/GPT_Q_Bailong',
    '/Game/Game/Characters/GPT_Q_Bailong_R5/SM_GPT_Q_Bailong_R5',
    '/Game/Game/Characters/GPT_Q_Bailong_R5/MIC_GPT_Q_Bailong_R5',
    '/Game/Game/Characters/GPT_Q_Bailong_R5/T_GPT_Q_Bailong_R5_BaseColor',
    '/Game/Game/Characters/GPT_Q_Bailong/SM_GPT_Q_Bailong_Hunyuan',
    '/Game/Game/Characters/GPT_Q_Bailong/M_GPT_Q_Bailong_Hunyuan',
    '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_BaseColor',
    '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_MR',
    '/Game/Game/Characters/GPT_Q_Bailong/T_GPT_Q_Bailong_Hunyuan_N',
)
OLD_RAW_TOKENS = (
    b'GPT_Q_Bailong_R5', b'GPT_Q_Bailong_Hunyuan',
    b'/Game/Game/Characters/GPT_Q_Bailong/',
)
OLD_SOURCE_DIR = '设计/美术/Q版AI娘/3D/GPT_Q_Bailong_R5'
OLD_ART_NAMES = (
    'gpt_q_bailong_hunyuan.glb',
    'gpt_q_bailong_hunyuan_textured.glb',
    'gpt_q_bailong_hunyuan_textured_preview.png',
    'hunyuan_gpt_q_bailong_r5.glb',
    'hunyuan_gpt_q_bailong_r5_preview.png',
    'ref_gpt_q_bailong_front_r5.png',
)
OLD_REF_IMAGES = ('gpt_head_identity_v5.png', 'gpt_identity_ref_check.png')
TEXT_ARCHIVE_SUFFIXES = {'.md', '.txt', '.json'}
REQUIRED_TEXT_ARCHIVES = (
    '设计/美术/Q版AI娘/3D/R5_GPT白龙娘_生成记录.md',
    '设计/美术/Q版AI娘/3D/模型生成记录.md',
    'docs/r5-128-gpt-model-license-and-import.md',
    'docs/r5-128-pie-screenshot-perf-checklist.md',
)
REMOVED_TOOLS = (
    'Tools/gpt_r5_model_check.py',
    'Tools/test_gpt_r5_model_check.py',
    'Tools/import_128_gpt_model.py',
    'Tools/test_import_128_gpt_model.py',
    'Tools/gpt_r5_visual_probe.py',
)


def _get(data, name):
    if not isinstance(data, dict):
        return None
    wanted = str(name).lower()
    for key, value in data.items():
        if str(key).lower() == wanted:
            return value
    return None


def _pkg(value):
    from mcp_ue import ref_path

    return ref_path(value).split('.')[0]


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _vec(value):
    if not isinstance(value, dict):
        return None
    out = {}
    for axis in ('x', 'y', 'z'):
        item = None
        for key, raw in value.items():
            if str(key).lower() == axis:
                item = raw
                break
        parsed = _num(item)
        if parsed is None:
            return None
        out[axis] = parsed
    return out


def offline_problems(root=ROOT):
    root = Path(root)
    problems: list[str] = []
    chars = root / 'Content' / 'Game' / 'Characters'
    for name in OLD_CHARACTER_DIRS:
        if (chars / name).exists():
            problems.append('旧白龙资产目录仍在：Content/Game/Characters/%s' % name)
    if chars.is_dir():
        remain = sorted(p.name for p in chars.iterdir() if p.is_dir() and p.name.startswith('GPT_Q_Bailong'))
        if remain != ['GPT_Q_Bailong_V7']:
            problems.append('白龙资产目录应只剩 GPT_Q_Bailong_V7，实际 %s' % remain)
    v7_files = (
        V7_FOLDER + '/bailong_v7_textured/StaticMeshes/SM_GPT_Q_Bailong_V7.uasset',
        V7_FOLDER + '/bailong_v7_textured/Materials/bailong_v7_textured_material_0.uasset',
        V7_FOLDER + '/bailong_v7_textured/Textures/bailong_v7_textured_texture_0.uasset',
        V7_FOLDER + '/bailong_v7_textured/Textures/bailong_v7_textured_texture_1.uasset',
        V7_FOLDER + '/bailong_v7_textured/Textures/bailong_v7_textured_texture_2.uasset',
        V7_FOLDER + '/README.md',
        V7_SOURCE,
    )
    for rel in v7_files:
        if not (root / rel).is_file():
            problems.append('保留的 V7 文件缺失：%s' % rel)
    content = root / 'Content'
    if content.is_dir():
        for path in sorted(list(content.rglob('*.uasset')) + list(content.rglob('*.umap'))):
            rel = path.relative_to(root).as_posix()
            if 'Bailong' in path.name and not rel.startswith(V7_FOLDER + '/'):
                problems.append('Content 里还留有 V7 之外的白龙资产：%s' % rel)
            data = path.read_bytes()
            hits = [token.decode('ascii') for token in OLD_RAW_TOKENS if token in data]
            if hits:
                problems.append('资产仍含淘汰白龙引用：%s -> %s' % (rel, ', '.join(hits)))
    art = root / '设计' / '美术'
    keep_source = (root / V7_SOURCE).resolve()
    if art.is_dir():
        for path in sorted(art.rglob('*')):
            if not path.is_file():
                continue
            lowered = path.name.lower()
            if not ('bailong' in lowered or '白龙' in path.name or path.name in OLD_REF_IMAGES):
                continue
            if path.suffix.lower() in TEXT_ARCHIVE_SUFFIXES:
                continue
            if path.resolve() == keep_source:
                continue
            problems.append('旧白龙二进制素材仍在：%s' % path.relative_to(root).as_posix())
    if (root / OLD_SOURCE_DIR).exists():
        problems.append('R5 源文件目录仍在：%s' % OLD_SOURCE_DIR)
    for name in OLD_ART_NAMES:
        candidate = art / 'Q版AI娘' / '3D' / name
        if candidate.exists():
            problems.append('旧白龙源文件仍在：%s' % candidate.relative_to(root).as_posix())
    for rel in REQUIRED_TEXT_ARCHIVES:
        path = root / rel
        if not path.is_file() or path.stat().st_size == 0:
            problems.append('来源/许可文字档案缺失：%s' % rel)
    for rel in REMOVED_TOOLS:
        if (root / rel).exists():
            problems.append('R5 专用脚本仍在：%s' % rel)
    gate = root / 'Tools' / 'verify_gate.py'
    if gate.is_file():
        text = gate.read_text(encoding='utf-8')
        if '--gpt-r5' in text or 'gpt_r5_model_check' in text:
            problems.append('verify_gate 仍挂 R5 旧检查')
        if 'v7_white_dragon_check' not in text:
            problems.append('verify_gate 没有接入 v7_white_dragon_check')
    hashes = root / 'Tools' / 'check_asset_hash.py'
    if hashes.is_file() and 'GPT_Q_Bailong_R5' in hashes.read_text(encoding='utf-8'):
        problems.append('check_asset_hash 仍列 R5 资产')
    return problems


def _static_mesh_components(mcp, blueprint):
    from mcp_ue import TS_ACTOR, TS_BP, ref_path, unwrap

    cdo = unwrap(mcp.call(TS_BP, 'get_default_object', {'blueprint': {'refPath': blueprint}}, 60))
    cdo_ref = ref_path(cdo)
    comps = unwrap(mcp.call(TS_ACTOR, 'get_components', {
        'actor': {'refPath': cdo_ref},
        'component_type': {'refPath': '/Script/Engine.StaticMeshComponent'},
    }, 60)) or []
    return cdo_ref, [ref_path(item) for item in comps if isinstance(item, dict)]


def _node_ref(info):
    from mcp_ue import ref_path

    return ref_path(info.get('node') if isinstance(info, dict) else '')


def _pin(info, direction, name):
    key = 'output_pins' if direction == 'output' else 'input_pins'
    for pin in (info.get(key) or []):
        if str(pin.get('name')) == name:
            return pin
    return {}


def _pin_sources(info, direction, name):
    from mcp_ue import ref_path

    pin = _pin(info, direction, name)
    return [ref_path(conn.get('node') if isinstance(conn, dict) else '') for conn in (pin.get('connected_pins') or [])]


def _check_base_wiring(mcp, problems):
    from mcp_ue import TS_BP, ref_path, unwrap

    graph = ENEMY_BASE_ASSET + '.BP_EnemyBase:InitAnimParams'
    try:
        nodes = unwrap(mcp.call(TS_BP, 'find_nodes', {'graph': {'refPath': graph}, 'title': '', 'entry_points_only': False}, 120)) or []
        refs = [ref_path(node) for node in nodes if ref_path(node)]
        infos = unwrap(mcp.call(TS_BP, 'get_node_infos', {'nodes': [{'refPath': ref} for ref in refs]}, 240)) or []
    except Exception as exc:
        problems.append('BP_EnemyBase:InitAnimParams 读不到：%s' % str(exc)[:120])
        return
    by_ref = {_node_ref(info): info for info in infos if isinstance(info, dict)}

    def find(suffix):
        return [ref for ref, info in by_ref.items() if str(info.get('type_id') or '').endswith('|' + suffix)]

    set_body = find('SetBodyMesh')
    scale = find('SetRelativeScale3D')
    make = find('MakeVector')
    getter_name = 'Get' + BODY_SCALE_VAR
    getter = [ref for ref, info in by_ref.items() if str(info.get('type_id') or '').endswith('|' + getter_name)]
    if not set_body:
        problems.append('InitAnimParams 没有 SetBodyMesh')
    if len(scale) != 1:
        problems.append('InitAnimParams 的 SetRelativeScale3D 节点=%d，应为 1（GPT 放大没接线）' % len(scale))
    if len(make) != 1:
        problems.append('InitAnimParams 的 MakeVector 节点=%d，应为 1' % len(make))
    if not getter:
        problems.append('InitAnimParams 没有读 %s 的节点' % BODY_SCALE_VAR)
    if not set_body or len(scale) != 1 or len(make) != 1 or not getter:
        return
    body_ref, scale_ref, make_ref, getter_ref = set_body[0], scale[0], make[0], getter[0]
    body_info, scale_info, make_info = by_ref[body_ref], by_ref[scale_ref], by_ref[make_ref]
    if scale_ref not in _pin_sources(body_info, 'output', 'then'):
        problems.append('SetBodyMesh 的 then 没接 SetRelativeScale3D.execute')
    if body_ref not in _pin_sources(scale_info, 'input', 'execute'):
        problems.append('SetRelativeScale3D.execute 来源不是 SetBodyMesh')
    self_sources = _pin_sources(scale_info, 'input', 'self')
    if not any(ref == body_ref or ref.endswith('|GetBodyMesh') for ref in self_sources):
        problems.append('SetRelativeScale3D.self 没接 BodyMesh')
    if make_ref not in _pin_sources(scale_info, 'input', 'NewScale3D'):
        problems.append('SetRelativeScale3D.NewScale3D 没接 MakeVector')
    for axis in ('X', 'Y', 'Z'):
        if getter_ref not in _pin_sources(make_info, 'input', axis):
            problems.append('MakeVector.%s 没接 Get%s' % (axis, BODY_SCALE_VAR))


def _check_body(props, label, problems):
    from mcp_ue import ref_path

    if not props:
        problems.append('%s 的 Body 属性读不到' % label)
        return None
    mesh = _pkg(_get(props, 'StaticMesh'))
    if mesh != V7_MESH_PACKAGE:
        problems.append('%s 的 Body 网格是 %s，应为 SM_GPT_Q_Bailong_V7' % (label, mesh.rsplit('/', 1)[-1] or '空'))
    overrides = _get(props, 'OverrideMaterials')
    mats = [_pkg(item) for item in overrides] if isinstance(overrides, list) else []
    if mats != [V7_MATERIAL_PACKAGE]:
        problems.append('%s 的 Body 材质不是唯一 V7 材质：%s' % (label, [item.rsplit('/', 1)[-1] for item in mats]))
    if _get(props, 'CastShadow') is not False:
        problems.append('%s 的 Body CastShadow 应为 false' % label)
    if _get(props, 'bHiddenInGame') is not False:
        problems.append('%s 的 Body 被隐藏（bHiddenInGame 应为 false）' % label)
    if _get(props, 'bGenerateOverlapEvents') is not True:
        problems.append('%s 的 Body 关闭了重叠事件，受击/命中路径会回归' % label)
    scale = _vec(_get(props, 'RelativeScale3D'))
    if not scale or min(scale.values()) <= 0.0 or max(scale.values()) - min(scale.values()) > 1e-3:
        problems.append('%s 的 Body 缩放不是正三轴相等：%s' % (label, scale))
        return None
    return scale['x']


def online_problems(mcp):
    from mcp_ue import TS_ASSET, TS_STATICMESH, McpError, get_props, ref_path, unwrap

    problems: list[str] = []

    def call(toolset, tool, args, timeout=120):
        return unwrap(mcp.call(toolset, tool, args, timeout))

    def exists(path):
        try:
            return bool(call(TS_ASSET, 'exists', {'path': path}, 60))
        except McpError as exc:
            problems.append('资产存在性读不到 %s：%s' % (path.rsplit('/', 1)[-1], str(exc)[:100]))
            return False

    for path in OLD_PACKAGES:
        if exists(path):
            problems.append('淘汰白龙资产仍存在：%s' % path)
    if not exists(V7_MESH_PACKAGE):
        problems.append('V7 网格不存在')
        return problems
    if not exists(V7_MATERIAL_PACKAGE):
        problems.append('V7 材质不存在')

    mesh_ref = {'refPath': V7_MESH_OBJECT}
    try:
        slots = [str(item) for item in (call(TS_STATICMESH, 'get_material_slots', {'mesh': mesh_ref}, 60) or [])]
    except McpError as exc:
        slots = []
        problems.append('V7 网格材质槽读不到：%s' % str(exc)[:120])
    if slots != [V7_SLOT]:
        problems.append('V7 网格材质槽 %s，应为 [%s]' % (slots, V7_SLOT))
    for slot in slots:
        try:
            assigned = _pkg(call(TS_STATICMESH, 'get_material', {'mesh': mesh_ref, 'slot_name': slot}, 60))
        except McpError as exc:
            assigned = ''
            problems.append('V7 材质槽 %s 的材质读不到：%s' % (slot, str(exc)[:120]))
        if assigned != V7_MATERIAL_PACKAGE:
            problems.append('V7 材质槽 %s 的材质是 %s，应为 bailong_v7_textured_material_0' % (slot, assigned.rsplit('/', 1)[-1] or '空'))
    try:
        tris = int(call(TS_STATICMESH, 'get_triangle_count', {'mesh': mesh_ref}, 60))
    except (McpError, TypeError, ValueError) as exc:
        tris = None
        problems.append('V7 三角面数读不到：%s' % str(exc)[:120])
    if tris is not None and tris != V7_TRIANGLES:
        problems.append('V7 LOD0 面数 %d，应为 %d' % (tris, V7_TRIANGLES))
    try:
        lods = int(call(TS_STATICMESH, 'get_lod_count', {'mesh': mesh_ref}, 60))
    except (McpError, TypeError, ValueError) as exc:
        lods = None
        problems.append('V7 LOD 数读不到：%s' % str(exc)[:120])
    if lods is not None and lods != V7_LOD_COUNT:
        problems.append('V7 LOD 级数 %d，应为 %d' % (lods, V7_LOD_COUNT))
    try:
        bounds = call(TS_STATICMESH, 'get_bounds', {'mesh': mesh_ref}, 60) or {}
        z_lo = float((bounds.get('min') or {}).get('z'))
        z_hi = float((bounds.get('max') or {}).get('z'))
    except (McpError, TypeError, ValueError) as exc:
        z_lo, z_hi = 0.0, V7_Z_MAX
        problems.append('V7 包围盒读不到：%s' % str(exc)[:120])
    if abs(z_lo - V7_Z_MIN) > 0.5:
        problems.append('V7 脚底不在 Z=0（min.z=%.3f）' % z_lo)
    if abs(z_hi - V7_Z_MAX) > 0.5:
        problems.append('V7 包围盒 Z 顶 %.3f，与记录 %.3f 不符' % (z_hi, V7_Z_MAX))
    span = z_hi - z_lo

    base_cdo, base_comps = _static_mesh_components(mcp, ENEMY_BASE_ASSET + '.BP_EnemyBase')
    base_body = [ref for ref in base_comps if ref.endswith(BASE_BODY_SUFFIX)]
    if len(base_body) != 1:
        problems.append('BP_EnemyBase 的共用 Body 模板数=%d，应为 1' % len(base_body))
        return problems
    base_props = get_props(mcp, {'refPath': base_body[0]}, list(BODY_PROPS))
    base_scale = _check_body(base_props, 'BP_EnemyBase', problems)
    if base_scale is None:
        return problems
    base_height = span * base_scale
    if abs(base_height - MOB_HEIGHT) > HEIGHT_TOLERANCE:
        problems.append('共用 Body 世界高度 %.2f，应约 %.0f' % (base_height, MOB_HEIGHT))

    roles = list(MOB_ASSETS) + [('GPT', GPT_ASSET)]
    for label, asset in roles:
        bp_obj = asset + '.' + asset.rsplit('/', 1)[-1]
        _cdo, comps = _static_mesh_components(mcp, bp_obj)
        own = [ref for ref in comps if ref.startswith(bp_obj + '_C:')]
        if own:
            problems.append('%s 仍保留独立 Body 组件：%s' % (label, [ref.rsplit(':', 1)[-1] for ref in own]))
        shared = [ref for ref in comps if ref.startswith('/Game/Game/Enemies/BP_EnemyBase.') and ref.endswith(BASE_BODY_SUFFIX)]
        if len(shared) != 1:
            problems.append('%s 没有唯一的继承共用 Body（找到 %d 个）' % (label, len(shared)))
        props = get_props(mcp, {'refPath': shared[0]}, list(BODY_PROPS)) if shared else {}
        scale = _check_body(props, label, problems)
        for asset_path in (V7_MESH_PACKAGE, V7_MATERIAL_PACKAGE):
            try:
                refs = [_pkg(item) for item in (call(TS_ASSET, 'get_referencers', {'asset_path': asset_path}, 120) or [])]
            except McpError as exc:
                problems.append('%s 引用者读不到：%s' % (asset_path.rsplit('/', 1)[-1], str(exc)[:120]))
                continue
            if asset in refs:
                problems.append('%s 还直接引用 %s（应只继承 BP_EnemyBase 的共用 Body）' % (label, asset_path.rsplit('/', 1)[-1]))

    scales = {}
    for label, asset in [('Base', ENEMY_BASE_ASSET)] + roles:
        bp_obj = asset + '.' + asset.rsplit('/', 1)[-1]
        cdo = _static_mesh_components(mcp, bp_obj)[0]
        props = get_props(mcp, {'refPath': cdo}, [BODY_SCALE_VAR])
        value = _num(_get(props, BODY_SCALE_VAR))
        if value is None:
            problems.append('%s CDO 缺 %s（无法给 GPT 放大）' % (label, BODY_SCALE_VAR))
        scales[label] = value
    base_var = scales.get('Base')
    gpt_var = scales.get('GPT')
    if base_var is not None and abs(base_var - base_scale) > 1e-4:
        problems.append('BP_EnemyBase.%s=%s 与共用 Body 模板缩放 %.6f 不一致（小怪会变形）' % (BODY_SCALE_VAR, base_var, base_scale))
    if base_var and gpt_var is not None:
        ratio = gpt_var / base_var
        if abs(ratio - BOSS_BODY_SCALE) > 0.01:
            problems.append('BP_Enemy_GPT.%s=%s，应约 %.6f（小怪缩放 × %.2f）' % (BODY_SCALE_VAR, gpt_var, base_var * BOSS_BODY_SCALE, BOSS_BODY_SCALE))
        gpt_height = span * gpt_var
        if gpt_height <= base_height + 1.0:
            problems.append('GPT 的世界高度 %.2f 没有放大（小怪 %.2f）' % (gpt_height, base_height))
        elif abs(gpt_height - base_height * BOSS_BODY_SCALE) > 4.0:
            problems.append('GPT 的世界高度 %.2f，应约 %.2f' % (gpt_height, base_height * BOSS_BODY_SCALE))

    _check_base_wiring(mcp, problems)
    return problems


def summary_line(problems):
    return 'V7_WHITE_DRAGON mesh=SM_GPT_Q_Bailong_V7 tris=%d lods=%d body_scale=%.2f problems=%d' % (
        V7_TRIANGLES, V7_LOD_COUNT, BOSS_BODY_SCALE, len(problems))


def v7_white_dragon_check(mcp):
    problems = online_problems(mcp)
    for text in problems:
        print('FAIL', text, flush=True)
    print(summary_line(problems), flush=True)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description='#134 V7 白龙统一与旧白龙清理只读门禁')
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--mcp-url', default='')
    args = ap.parse_args(argv)
    if args.offline:
        problems = offline_problems(ROOT)
        for text in problems:
            print('FAIL', text)
        print('V7_WHITE_DRAGON_OFFLINE', 'PASS' if not problems else 'FAIL', 'problems=%d' % len(problems))
        return 0 if not problems else 1
    if not args.mcp_url:
        ap.error('online check requires an explicit --mcp-url for the dedicated editor')
    from mcp_ue import Mcp, probe_mcp

    ok, text = probe_mcp(args.mcp_url)
    print('PROBE', args.mcp_url, text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=args.mcp_url, client_name='v7-white-dragon-check')
    mcp.initialize()
    problems = online_problems(mcp) + offline_problems(ROOT)
    for line in problems:
        print('FAIL', line, flush=True)
    print(summary_line(problems))
    print('V7_WHITE_DRAGON', 'PASS' if not problems else 'FAIL', 'problems=%d' % len(problems))
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
