# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

SRC = ROOT / '设计' / '美术' / 'Q版AI娘' / '3D' / 'R6_Dafeiyu_Q_Candidate'
GLB = SRC / 'candidate' / 'dafeiyu_q_r6_candidate_180cm.glb'
BASECOLOR = SRC / 'source' / 'dafeiyu_q_r6_basecolor.jpg'
NORMAL = SRC / 'source' / 'dafeiyu_q_r6_normal.jpg'
OUT = ROOT / 'Tools' / 'out' / 'art-20261221' / '135_dafeiyu'
RAW_OBJ = OUT / 'dafeiyu_q_r6_high.obj'
OBJ = OUT / 'dafeiyu_q_r6_grounded.obj'
MTL = OUT / 'dafeiyu_q_r6_grounded.mtl'
BASE_TEX = OUT / 'dafeiyu_q_r6_basecolor.jpg'
NORMAL_TEX = OUT / 'dafeiyu_q_r6_normal.jpg'
REPORT = OUT / 'prepare.json'
TARGET_FACES = 150000
GROUND_Z = -100.0
MATERIAL = 'dafeiyu_q_r6_mat'

FOLDER = '/Game/Game/Player/Dafeiyu_Q_R6'
TEX_ASSET = FOLDER + '/dafeiyu_q_r6_basecolor'
MIC_ASSET = FOLDER + '/dafeiyu_q_r6_mat'
MESH_ASSET = FOLDER + '/SM_Player_Dafeiyu_Q_R6'
BP_ASSET = '/Game/Game/Player/BP_PlayerCharacter.BP_PlayerCharacter'
PARENT_MATERIAL = '/Game/Game/Characters/M_Q_Char.M_Q_Char'
TS_TEX = 'editor_toolset.toolsets.texture.TextureTools'
TS_MI = 'editor_toolset.toolsets.material_instance.MaterialInstanceTools'
SCALE = 1.0


def _obj(asset):
    return asset + '.' + asset.rsplit('/', 1)[-1]


def _write_mtl(texture_name, normal_name):
    MTL.write_text(
        'newmtl %s\nKa 0.2 0.2 0.2\nKd 0.900 0.900 0.900\nKs 0.000 0.000 0.000\nd 1.0\nillum 1\n'
        'map_Kd %s\nmap_Bump -bm 1.000 %s\nnorm %s\n' % (MATERIAL, texture_name, normal_name, normal_name),
        encoding='ascii',
    )


def prepare():
    import r6_135_dafeiyu_candidate_check as C

    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASECOLOR, BASE_TEX)
    shutil.copyfile(NORMAL, NORMAL_TEX)
    _write_mtl(BASE_TEX.name, NORMAL_TEX.name)

    gltf, binary = C._read_glb(GLB)
    prims = C._collect_primitives(gltf)
    if len(prims) != 1:
        raise RuntimeError('候选应有 1 个图元，实际 %d' % len(prims))
    prim, world = prims[0]
    pos = C._read_accessor(gltf, binary, prim['attributes']['POSITION'])
    nrm = C._read_accessor(gltf, binary, prim['attributes']['NORMAL'])
    uv = C._read_accessor(gltf, binary, prim['attributes']['TEXCOORD_0'])
    idx = C._read_accessor(gltf, binary, prim['indices']).reshape(-1, 3).astype(np.int64)
    wp = pos @ world[:3, :3].T + world[:3, 3]
    wn = nrm @ world[:3, :3].T
    lengths = np.linalg.norm(wn, axis=1)
    zero = lengths <= 1e-8
    wn[zero] = (0.0, 0.0, 1.0)
    wn = wn / np.linalg.norm(wn, axis=1)[:, None]
    ue = np.empty_like(wp)
    ue[:, 0] = wp[:, 0] * 100.0
    ue[:, 1] = -wp[:, 2] * 100.0
    ue[:, 2] = wp[:, 1] * 100.0 + GROUND_Z
    ue_n = np.empty_like(wn)
    ue_n[:, 0] = wn[:, 0]
    ue_n[:, 1] = -wn[:, 2]
    ue_n[:, 2] = wn[:, 1]
    print('GLB primitives=%d vertices=%d triangles=%d zero_normals=%d' % (len(prims), len(ue), len(idx), int(zero.sum())), flush=True)
    print('UE raw bounds %s .. %s' % (ue.min(axis=0).round(3).tolist(), ue.max(axis=0).round(3).tolist()), flush=True)

    with RAW_OBJ.open('wb') as fh:
        fh.write(('mtllib %s\nusemtl %s\ns off\n' % (MTL.name, MATERIAL)).encode('ascii'))
        np.savetxt(fh, ue, fmt='v %.5f %.5f %.5f')
        np.savetxt(fh, uv, fmt='vt %.6f %.6f')
        np.savetxt(fh, ue_n, fmt='vn %.6f %.6f %.6f')
        faces = (idx[:, [0, 0, 0, 1, 1, 1, 2, 2, 2]] + 1).astype(np.int64)
        np.savetxt(fh, faces, fmt='f %d/%d/%d %d/%d/%d %d/%d/%d')

    import pymeshlab as ml

    ms = ml.MeshSet()
    ms.load_new_mesh(str(RAW_OBJ))
    raw_tris = int(ms.current_mesh().face_number())
    ms.meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=TARGET_FACES, planarquadric=True)
    ms.meshing_remove_unreferenced_vertices()
    ms.apply_normal_normalization_per_vertex()
    cur = ms.current_mesh()
    zmin = float(cur.vertex_matrix()[:, 2].min())
    shift = GROUND_Z - zmin
    ms.save_current_mesh(str(OBJ), save_textures=False, save_vertex_normal=True, save_wedge_texcoord=True)
    gen_mtl = OBJ.with_name(OBJ.name + '.mtl')
    if gen_mtl.exists():
        gen_mtl.unlink()
    lines = OBJ.read_text(encoding='ascii').splitlines()
    v_lines = []
    vt_values = []
    vn_lines = []
    face_corners = []
    for line in lines:
        key = line.split(' ', 1)[0]
        if key == 'v':
            v_lines.append(line)
        elif key == 'vt':
            p = line.split()
            vt_values.append((float(p[1]), float(p[2])))
        elif key == 'vn':
            vn_lines.append(line)
        elif key == 'f':
            corners = []
            for token in line.split()[1:]:
                a, b, c = (int(x) - 1 for x in token.split('/'))
                corners.append((a, b, c))
            face_corners.append(corners)
    uv_by_vertex = {}
    for corners in face_corners:
        for a, b, c in corners:
            if a != c:
                raise RuntimeError('OBJ 法线索引不与顶点索引对齐：%d != %d' % (a, c))
            old = uv_by_vertex.get(a)
            if old is not None and old != b:
                raise RuntimeError('OBJ 顶点 %d 绑了多个 UV 索引' % a)
            uv_by_vertex[a] = b
    if len(uv_by_vertex) != len(v_lines):
        raise RuntimeError('OBJ 有 %d 个顶点没有 UV' % (len(v_lines) - len(uv_by_vertex)))
    counts = {'v': len(v_lines), 'vt': len(v_lines), 'vn': len(vn_lines), 'f': len(face_corners)}
    z_lo = None
    z_hi = None
    out_lines = ['mtllib %s' % MTL.name, 'usemtl %s' % MATERIAL, 's off']
    for line in v_lines:
        p = line.split()
        z = float(p[3]) + shift
        p[3] = '%.6f' % z
        out_lines.append(' '.join(p))
        z_lo = z if z_lo is None or z < z_lo else z_lo
        z_hi = z if z_hi is None or z > z_hi else z_hi
    for i in range(len(v_lines)):
        u, v = vt_values[uv_by_vertex[i]]
        out_lines.append('vt %.6f %.6f' % (u, 1.0 - v))
    out_lines.extend(vn_lines)
    out_lines.append('usemtl ' + MATERIAL)
    for corners in face_corners:
        out_lines.append('f ' + ' '.join('%d/%d/%d' % (a + 1, a + 1, c + 1) for a, b, c in corners))
    OBJ.write_text('\n'.join(out_lines) + '\n', encoding='ascii')
    if RAW_OBJ.exists():
        RAW_OBJ.unlink()
    report = {
        'source': C._display_path(GLB),
        'source_sha256': C._sha256(GLB),
        'raw_vertices': int(len(ue)),
        'raw_triangles': raw_tris,
        'target_faces': TARGET_FACES,
        'vertices': counts['v'],
        'uvs': counts['vt'],
        'normals': counts['vn'],
        'faces': counts['f'],
        'z_min': z_lo,
        'z_max': z_hi,
        'height': (z_hi - z_lo) if z_lo is not None and z_hi is not None else None,
        'foot_shift': shift,
        'uv_vertex_aligned': True,
        'uv_v_flipped_for_ue': True,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PREPARED %s' % json.dumps(report, ensure_ascii=False), flush=True)
    return 0


def apply(mcp_url, replace=False):
    from mcp_ue import Mcp, TS_ACTOR, TS_ASSET, TS_BP, TS_STATICMESH, get_props, is_pie_running, probe_mcp, ref_path, save_assets, set_props, unwrap

    for path in (OBJ, MTL, BASE_TEX):
        if not path.is_file() or path.stat().st_size <= 0:
            raise RuntimeError('缺降面导入文件，先运行 --prepare：%s' % path)
    ok, text = probe_mcp(mcp_url)
    print('PROBE', text, flush=True)
    if not ok:
        return 2
    mcp = Mcp(url=mcp_url, client_name='r6-135-import')
    mcp.initialize()
    if is_pie_running(mcp):
        raise RuntimeError('IsPIERunning=True，拒绝导入')

    def call(toolset, tool, args, timeout=120):
        res = unwrap(mcp.call(toolset, tool, args, timeout))
        print(tool, json.dumps(res, ensure_ascii=False)[:500] if not isinstance(res, str) else res[:500], flush=True)
        return res

    existing = [p for p in (TEX_ASSET, MIC_ASSET, MESH_ASSET) if unwrap(mcp.call(TS_ASSET, 'exists', {'path': p}, 60))]
    if existing and not replace:
        raise RuntimeError('新目录资产已存在，未覆盖：%s；要重导请加 --replace' % existing)
    for asset in existing:
        print('DELETE', asset, call(TS_ASSET, 'delete', {'path': asset}, 120), flush=True)

    call(TS_TEX, 'import_file', {'folder_path': FOLDER, 'asset_name': 'dafeiyu_q_r6_basecolor', 'source_file': str(BASE_TEX)}, 180)
    call(TS_TEX, 'get_size', {'texture': {'refPath': _obj(TEX_ASSET)}}, 60)
    call(TS_MI, 'create', {'folder_path': FOLDER, 'asset_name': 'dafeiyu_q_r6_mat', 'parent': {'refPath': PARENT_MATERIAL}}, 120)
    call(TS_MI, 'set_texture_parameter', {'instance': {'refPath': _obj(MIC_ASSET)}, 'name': 'Param', 'value': {'refPath': _obj(TEX_ASSET)}}, 60)
    call(TS_MI, 'get_texture_parameter', {'instance': {'refPath': _obj(MIC_ASSET)}, 'name': 'Param'}, 60)
    call(TS_STATICMESH, 'import_file', {
        'folder_path': FOLDER, 'asset_name': 'SM_Player_Dafeiyu_Q_R6', 'source_file': str(OBJ),
        'import_materials': False, 'import_textures': False, 'combine_meshes': True,
    }, 300)
    time.sleep(2.0)
    slots = call(TS_STATICMESH, 'get_material_slots', {'mesh': {'refPath': _obj(MESH_ASSET)}}, 60)
    for slot in slots or []:
        call(TS_STATICMESH, 'set_material', {'mesh': {'refPath': _obj(MESH_ASSET)}, 'slot_name': slot, 'material': {'refPath': _obj(MIC_ASSET)}}, 60)
    time.sleep(0.5)
    call(TS_STATICMESH, 'generate_lods', {'mesh': {'refPath': _obj(MESH_ASSET)}, 'triangle_percents': [0.25, 0.08]}, 180)
    time.sleep(5.0)
    call(TS_STATICMESH, 'set_lod_thresholds', {'mesh': {'refPath': _obj(MESH_ASSET)}, 'thresholds': [1.0, 0.3, 0.1]}, 60)
    time.sleep(1.0)
    tris = call(TS_STATICMESH, 'get_triangle_count', {'mesh': {'refPath': _obj(MESH_ASSET)}}, 60)
    lods = call(TS_STATICMESH, 'get_lod_count', {'mesh': {'refPath': _obj(MESH_ASSET)}}, 60)
    bounds = call(TS_STATICMESH, 'get_bounds', {'mesh': {'refPath': _obj(MESH_ASSET)}}, 60) or {}

    cdo = unwrap(mcp.call(TS_BP, 'get_default_object', {'blueprint': {'refPath': BP_ASSET}}, 120))
    cdo_ref = ref_path(cdo)
    comps = unwrap(mcp.call(TS_ACTOR, 'get_components', {'actor': {'refPath': cdo_ref}}, 120)) or []
    template = next((ref_path(c) for c in comps if ref_path(c).endswith(':BodyMesh_GEN_VARIABLE')), '')
    if not template:
        raise RuntimeError('BP_PlayerCharacter 找不到 BodyMesh 组件模板')
    before = get_props(mcp, {'refPath': template}, ['StaticMesh', 'OverrideMaterials', 'RelativeScale3D', 'RelativeLocation'])
    print('BP_BEFORE', json.dumps(before, ensure_ascii=False)[:700], flush=True)
    values = {
        'StaticMesh': {'refPath': _obj(MESH_ASSET)},
        'OverrideMaterials': [{'refPath': _obj(MIC_ASSET)}],
        'RelativeScale3D': {'x': SCALE, 'y': SCALE, 'z': SCALE},
        'RelativeLocation': {'x': 0.0, 'y': 0.0, 'z': 0.0},
    }
    if not set_props(mcp, {'refPath': template}, values):
        raise RuntimeError('BP_PlayerCharacter.BodyMesh 写入失败')
    call(TS_BP, 'compile_blueprint', {'blueprint': {'refPath': BP_ASSET}, 'warnings_as_errors': False}, 180)
    after = get_props(mcp, {'refPath': template}, ['StaticMesh', 'OverrideMaterials', 'RelativeScale3D', 'RelativeLocation', 'bVisible'])
    print('BP_AFTER', json.dumps(after, ensure_ascii=False)[:900], flush=True)
    if MESH_ASSET not in json.dumps(after, ensure_ascii=False) or MIC_ASSET not in json.dumps(after, ensure_ascii=False):
        raise RuntimeError('BP_PlayerCharacter.BodyMesh 读回不是新网格/新材质')
    if not save_assets(mcp, [TEX_ASSET, MIC_ASSET, MESH_ASSET, BP_ASSET]):
        raise RuntimeError('保存失败')
    print('SAVED', flush=True)

    z_lo = float((bounds.get('min') or {}).get('z'))
    z_hi = float((bounds.get('max') or {}).get('z'))
    height = (z_hi - z_lo) * SCALE
    rel_z = float((after.get('RelativeLocation') or {}).get('z') or 0.0)
    foot = 100.0 + rel_z + z_lo * SCALE
    print('IMPORT_135 mesh=%s tris=%s lods=%s height=%.2f foot_z=%.2f' % (MESH_ASSET, tris, lods, height, foot), flush=True)
    ok_final = bool(tris and int(tris) <= 200000 and int(lods) >= 3 and abs(height - 180.0) <= 2.0 and abs(foot) <= 1.5)
    print('IMPORT_135', 'PASS' if ok_final else 'FAIL', flush=True)
    return 0 if ok_final else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description='#135 把用户通过的 R6 Q 版大肥鱼候选降面并导入玩家外观')
    ap.add_argument('--prepare', action='store_true', help='离线把候选 GLB 降面成带 UV/法线的落脚 OBJ')
    ap.add_argument('--apply', action='store_true', help='向专用隐藏编辑器导入新资产并改指 BP_PlayerCharacter')
    ap.add_argument('--replace', action='store_true', help='重导时先删新目录三件资产')
    ap.add_argument('--mcp-url', default='')
    args = ap.parse_args(argv)
    if args.prepare:
        return prepare()
    if args.apply:
        if not args.mcp_url:
            ap.error('--apply requires --mcp-url')
        return apply(args.mcp_url, args.replace)
    print('离线降面：python Tools/import_135_dafeiyu_r6.py --prepare')
    print('导入新资产：python Tools/import_135_dafeiyu_r6.py --apply --mcp-url http://127.0.0.1:8135/mcp')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
