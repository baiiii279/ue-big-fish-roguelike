# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PLAYER_GLB = ROOT / '设计' / '美术' / 'Q版AI娘' / '3D' / 'R6_Dafeiyu_Q_Candidate' / 'candidate' / 'dafeiyu_q_r6_candidate_180cm.glb'
DAFEIYU_OBJ = ROOT / 'Tools' / 'out' / 'art-20261221' / '135_dafeiyu' / 'dafeiyu_q_r6_grounded.obj'

_COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def _read_glb(path):
    blob = Path(path).read_bytes()
    if len(blob) < 20:
        raise ValueError('GLB 文件过短')
    magic, version, total = struct.unpack_from('<III', blob, 0)
    if magic != 0x46546C67 or version != 2:
        raise ValueError('不是 glTF 2.0 二进制 GLB')
    if total != len(blob):
        raise ValueError('GLB 头长度与文件长度不符')
    offset = 12
    gltf = None
    binary = None
    while offset + 8 <= total:
        size, kind = struct.unpack_from('<II', blob, offset)
        data = blob[offset + 8: offset + 8 + size]
        if kind == 0x4E4F534A:
            gltf = json.loads(data.decode('utf-8'))
        elif kind == 0x004E4942:
            binary = data
        offset += 8 + size
    if gltf is None or binary is None:
        raise ValueError('GLB 缺少 JSON 或 BIN chunk')
    return gltf, binary


def _read_accessor(gltf, binary, index):
    acc = gltf['accessors'][index]
    view = gltf['bufferViews'][acc['bufferView']]
    comp = _COMPONENT.get(acc['componentType'])
    if comp is None:
        raise ValueError('不支持的 accessor componentType %s' % acc['componentType'])
    dtype = np.dtype('<' + np.dtype(comp).str[1:])
    width = _WIDTH[acc['type']]
    count = int(acc['count'])
    start = int(view.get('byteOffset', 0)) + int(acc.get('byteOffset', 0))
    stride = int(view.get('byteStride') or dtype.itemsize * width)
    if stride == dtype.itemsize * width:
        arr = np.frombuffer(binary, dtype=dtype, count=count * width, offset=start).reshape(count, width)
    else:
        arr = np.ndarray((count, width), dtype=dtype, buffer=binary, offset=start, strides=(stride, dtype.itemsize))
    arr = arr.astype(np.float64)
    if acc.get('normalized'):
        arr /= float(np.iinfo(comp).max)
    return arr


def _trs_matrix(node):
    if 'matrix' in node:
        return np.asarray(node['matrix'], dtype=float).reshape((4, 4), order='F')
    t = np.asarray(node.get('translation', [0.0, 0.0, 0.0]), dtype=float)
    q = np.asarray(node.get('rotation', [0.0, 0.0, 0.0, 1.0]), dtype=float)
    s = np.asarray(node.get('scale', [1.0, 1.0, 1.0]), dtype=float)
    x, y, z, w = q / max(float(np.linalg.norm(q)), 1e-12)
    rot = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    m = np.eye(4)
    m[:3, :3] = rot * s[None, :]
    m[:3, 3] = t
    return m


def _collect_primitives(gltf):
    result = []
    scenes = gltf.get('scenes') or []
    if not scenes:
        raise ValueError('GLB 没有 scene')
    scene = scenes[gltf.get('scene', 0)]

    def walk(node_index, parent):
        node = gltf['nodes'][node_index]
        world = parent @ _trs_matrix(node)
        if 'mesh' in node:
            for prim in gltf['meshes'][node['mesh']]['primitives']:
                result.append((prim, world))
        for child in node.get('children', []):
            walk(child, world)

    for ni in scene.get('nodes', []):
        walk(ni, np.eye(4))
    if not result:
        raise ValueError('GLB 没有可用图元')
    return result


def load_glb_mesh(path):
    gltf, binary = _read_glb(path)
    positions = []
    uvs = []
    triangles = 0
    for prim, world in _collect_primitives(gltf):
        attrs = prim.get('attributes') or {}
        if 'POSITION' not in attrs or 'TEXCOORD_0' not in attrs:
            raise ValueError('GLB 图元缺 POSITION 或 TEXCOORD_0')
        pos = _read_accessor(gltf, binary, attrs['POSITION'])
        uv = _read_accessor(gltf, binary, attrs['TEXCOORD_0'])
        if 'indices' in prim:
            triangles += int(len(_read_accessor(gltf, binary, prim['indices']))) // 3
        else:
            triangles += int(len(pos)) // 3
        positions.append(pos @ world[:3, :3].T + world[:3, 3])
        uvs.append(uv[:, :2])
    return {'positions': np.concatenate(positions, axis=0), 'uvs': np.concatenate(uvs, axis=0), 'triangles': triangles}


def load_obj_mesh(path):
    positions = []
    vts = []
    vn_count = 0
    faces = 0
    corners = 0
    mismatch_corners = 0
    vertex_uv = {}
    multi_uv = set()
    with Path(path).open('r', encoding='ascii', errors='ignore') as fh:
        for line in fh:
            key = line.split(' ', 1)[0].strip()
            if key == 'v':
                p = line.split()
                positions.append((float(p[1]), float(p[2]), float(p[3])))
            elif key == 'vt':
                p = line.split()
                vts.append((float(p[1]), float(p[2])))
            elif key == 'vn':
                vn_count += 1
            elif key == 'f':
                faces += 1
                for token in line.split()[1:]:
                    parts = token.split('/')
                    if len(parts) < 2 or not parts[0] or not parts[1]:
                        raise ValueError('面 %d 的角 %r 缺少 v/vt 索引' % (faces, token))
                    a = int(parts[0]) - 1
                    b = int(parts[1]) - 1
                    if a < 0 or a >= len(positions) or b < 0 or b >= len(vts):
                        raise ValueError('面 %d 的角 %r 索引越界' % (faces, token))
                    corners += 1
                    if a != b:
                        mismatch_corners += 1
                    old = vertex_uv.get(a)
                    if old is None:
                        vertex_uv[a] = b
                    elif old != b:
                        multi_uv.add(a)
    v_count = len(positions)
    vt_count = len(vts)
    problems = []
    if vt_count != v_count:
        problems.append('vt 数 %d != v 数 %d（每个顶点一条 UV，v/vt 用同一索引）' % (vt_count, v_count))
    if mismatch_corners:
        problems.append('面角 v/vt 索引不一致 %d/%d 个（应为 f v/vt/vn 且 v 与 vt 索引相同）' % (mismatch_corners, corners))
    missing = v_count - len(vertex_uv)
    if missing:
        problems.append('有 %d 个顶点没有 UV' % missing)
    if multi_uv:
        problems.append('%d 个顶点绑了多个 UV 索引' % len(multi_uv))
    per_vertex = None
    if not multi_uv and missing == 0:
        per_vertex = np.empty((v_count, 2), dtype=np.float64)
        for a in range(v_count):
            per_vertex[a] = vts[vertex_uv[a]]
    return {
        'positions': np.asarray(positions, dtype=np.float64).reshape(-1, 3),
        'vts': np.asarray(vts, dtype=np.float64).reshape(-1, 2),
        'vertex_uv': per_vertex,
        'problems': problems,
        'metrics': {
            'v': v_count, 'vt': vt_count, 'vn': vn_count, 'faces': faces, 'corners': corners,
            'mismatch_corners': mismatch_corners, 'vertices_without_uv': missing,
            'vertices_with_multiple_uv': len(multi_uv),
        },
    }


def _normalized(points):
    mn = points.min(axis=0)
    mx = points.max(axis=0)
    span = mx - mn
    span = np.where(span <= 1e-12, 1.0, span)
    return (points - mn) / span


def uv_match_stats(source_points, source_uvs, query_points, query_uvs, uv_tol=0.002, pos_tol=0.02):
    src_n = np.asarray(source_points, dtype=np.float64)
    suv = np.asarray(source_uvs, dtype=np.float64)
    q_n = np.asarray(query_points, dtype=np.float64)
    quv = np.asarray(query_uvs, dtype=np.float64)
    count = len(q_n)
    cell = float(pos_tol)
    cells = np.floor(src_n / cell).astype(np.int64)
    k = int(np.ceil(1.0 / cell)) + 4
    keys = ((cells[:, 0] + 1) * k + (cells[:, 1] + 1)) * k + (cells[:, 2] + 1)
    order = np.argsort(keys)
    sorted_keys = keys[order]
    uniq, starts, counts = np.unique(sorted_keys, return_index=True, return_counts=True)
    raw_matches = flipped_matches = both_matches = raw_only = flipped_only = unmatched = 0
    raw_min = flip_min = None
    for qi in range(count):
        point = q_n[qi]
        uv = quv[qi]
        qc = np.floor(point / cell).astype(np.int64)
        parts = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    key = ((qc[0] + dx + 1) * k + (qc[1] + dy + 1)) * k + (qc[2] + dz + 1)
                    at = int(np.searchsorted(uniq, key))
                    if at < len(uniq) and uniq[at] == key:
                        s0 = int(starts[at])
                        parts.append(order[s0:s0 + int(counts[at])])
        if not parts:
            unmatched += 1
            continue
        cand = np.concatenate(parts)
        near = cand[np.sum((src_n[cand] - point) ** 2, axis=1) <= pos_tol * pos_tol]
        if len(near) == 0:
            unmatched += 1
            continue
        cuv = suv[near]
        raw_err = float(np.abs(cuv - uv).max(axis=1).min())
        flip_err = float(np.abs(cuv - np.array([uv[0], 1.0 - uv[1]])).max(axis=1).min())
        raw_min = raw_err if raw_min is None else min(raw_min, raw_err)
        flip_min = flip_err if flip_min is None else min(flip_min, flip_err)
        raw_hit = raw_err <= uv_tol
        flip_hit = flip_err <= uv_tol
        if raw_hit:
            raw_matches += 1
        if flip_hit:
            flipped_matches += 1
        if raw_hit and flip_hit:
            both_matches += 1
        elif raw_hit:
            raw_only += 1
        elif flip_hit:
            flipped_only += 1
        else:
            unmatched += 1
    return {
        'sampled': count, 'raw_matches': raw_matches, 'flipped_matches': flipped_matches,
        'both_matches': both_matches, 'raw_only': raw_only, 'flipped_only': flipped_only,
        'unmatched': unmatched, 'raw_min_error': raw_min, 'flipped_min_error': flip_min,
        'uv_tolerance': uv_tol, 'position_tolerance': pos_tol,
    }


def compare_uvs(source_positions, source_uvs, obj_positions, obj_uvs, sample=1000, seed=135, uv_tol=0.002, pos_tol=0.02):
    src = np.stack([source_positions[:, 0], -source_positions[:, 2], source_positions[:, 1]], axis=1)
    src_n = _normalized(src)
    obj_n = _normalized(obj_positions)
    count = len(obj_positions)
    take = min(int(sample), count)
    idx = np.random.default_rng(seed).choice(count, size=take, replace=False)
    return uv_match_stats(src_n, source_uvs, obj_n[idx], obj_uvs[idx], uv_tol=uv_tol, pos_tol=pos_tol)

def check_glb_obj(glb_path, obj_path, sample=1000, seed=135):
    problems = []
    glb = load_glb_mesh(glb_path)
    obj = load_obj_mesh(obj_path)
    problems.extend(obj['problems'])
    metrics = dict(obj['metrics'])
    metrics['source_vertices'] = int(len(glb['positions']))
    metrics['source_triangles'] = int(glb['triangles'])
    if obj['vertex_uv'] is None:
        problems.append('OBJ 的 UV 不是每顶点唯一索引，无法逐顶点比较源 GLB UV')
    else:
        stats = compare_uvs(glb['positions'], glb['uvs'], obj['positions'], obj['vertex_uv'], sample=sample, seed=seed)
        metrics.update(stats)
        sampled = stats['sampled']
        if sampled <= 0:
            problems.append('没有可比较的 OBJ 顶点')
        else:
            raw_ratio = stats['raw_matches'] / float(sampled)
            flipped_ratio = stats['flipped_matches'] / float(sampled)
            if raw_ratio > flipped_ratio and raw_ratio >= 0.5:
                problems.append(
                    'OBJ 的 V 没有为 UE 预翻转：%d/%d 个采样与源 GLB 的 (u,v) 一致、只有 %d/%d 与 (u,1-v) 一致；UE OBJ 导入器还会再翻一次 V，请先写 vt.y=1-v'
                    % (stats['raw_matches'], sampled, stats['flipped_matches'], sampled)
                )
            elif flipped_ratio < 0.99:
                problems.append(
                    'OBJ 的 UV 与源 GLB 的 (u,1-v) 只有 %d/%d 个采样匹配（%.1f%% < 99%%，容差 %.4f）'
                    % (stats['flipped_matches'], sampled, flipped_ratio * 100.0, stats['uv_tolerance'])
                )
    metrics['aligned'] = not obj['problems']
    return {'ok': not problems, 'problems': problems, 'metrics': metrics}


def print_result(result):
    m = result['metrics']
    for problem in result['problems']:
        print('FAIL', problem)
    print(
        'MODEL_UV %s v=%s vt=%s samples=%s raw=%s flipped=%s both=%s unmatched=%s aligned=%s problems=%d'
        % (
            'PASS' if result['ok'] else 'FAIL', m.get('v', 0), m.get('vt', 0), m.get('sampled', 0),
            m.get('raw_matches', 0), m.get('flipped_matches', 0), m.get('both_matches', 0),
            m.get('unmatched', 0), m.get('aligned', False), len(result['problems']),
        )
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description='核对 glTF/GLB 源 UV 与 UE 用 OBJ 的预翻转 V 和 v/vt 索引')
    ap.add_argument('--glb', default='')
    ap.add_argument('--obj', default='')
    ap.add_argument('--sample', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=135)
    ap.add_argument('--dafeiyu', action='store_true')
    args = ap.parse_args(argv)
    glb = Path(args.glb) if args.glb else PLAYER_GLB
    obj = Path(args.obj) if args.obj else DAFEIYU_OBJ
    if args.dafeiyu and not obj.is_file():
        print('SKIP Dafeiyu OBJ 未准备：%s（先运行 python Tools/import_135_dafeiyu_r6.py --prepare）' % obj)
        return 0
    if not glb.is_file():
        print('FAIL 缺源 GLB', glb)
        return 1
    if not obj.is_file():
        print('FAIL 缺 OBJ', obj)
        return 1
    result = check_glb_obj(glb, obj, sample=args.sample, seed=args.seed)
    print_result(result)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
