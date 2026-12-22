# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import model_uv_check

POSITIONS = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float64)
UVS = np.array([[0.125, 0.25], [0.875, 0.25], [0.875, 0.75], [0.125, 0.75]], dtype=np.float64)
INDICES = np.array([0, 1, 2, 0, 2, 3], dtype=np.int64)


def write_glb(path):
    chunks = []
    views = []
    offset = 0

    def add(array, target, stride):
        nonlocal offset
        pad = (-offset) % 4
        if pad:
            chunks.append(b'\x00' * pad)
            offset += pad
        data = np.ascontiguousarray(array, dtype=target).tobytes()
        views.append({'buffer': 0, 'byteOffset': offset, 'byteLength': len(data)})
        chunks.append(data)
        offset += len(data)
        return len(views) - 1

    pv = add(POSITIONS.astype('<f4'), '<f4', 12)
    uv = add(UVS.astype('<f4'), '<f4', 8)
    iv = add(INDICES.astype('<u4'), '<u4', 4)
    pad = (-offset) % 4
    if pad:
        chunks.append(b'\x00' * pad)
        offset += pad
    binary = b''.join(chunks)
    gltf = {
        'asset': {'version': '2.0'},
        'scene': 0,
        'scenes': [{'nodes': [0]}],
        'nodes': [{'mesh': 0}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'TEXCOORD_0': 1}, 'indices': 2}]}],
        'accessors': [
            {'bufferView': pv, 'componentType': 5126, 'count': len(POSITIONS), 'type': 'VEC3', 'min': POSITIONS.min(0).tolist(), 'max': POSITIONS.max(0).tolist()},
            {'bufferView': uv, 'componentType': 5126, 'count': len(UVS), 'type': 'VEC2'},
            {'bufferView': iv, 'componentType': 5125, 'count': len(INDICES), 'type': 'SCALAR'},
        ],
        'bufferViews': views,
        'buffers': [{'byteLength': len(binary)}],
    }
    text = json.dumps(gltf).encode('utf-8')
    text += b' ' * ((-len(text)) % 4)
    total = 12 + 8 + len(text) + 8 + len(binary)
    blob = struct.pack('<III', 0x46546C67, 2, total)
    blob += struct.pack('<II', len(text), 0x4E4F534A) + text
    blob += struct.pack('<II', len(binary), 0x004E4942) + binary
    path.write_bytes(blob)


def write_obj(path, flip=True, align=True, extra_vt=0):
    ue = np.stack([POSITIONS[:, 0] * 100.0, -POSITIONS[:, 2] * 100.0, POSITIONS[:, 1] * 100.0], axis=1)
    uv = UVS.copy()
    if flip:
        uv[:, 1] = 1.0 - uv[:, 1]
    lines = ['mtllib quad.mtl', 'usemtl quad_mat', 's off']
    lines += ['v %.6f %.6f %.6f' % tuple(row) for row in ue]
    lines += ['vt %.6f %.6f' % tuple(row) for row in uv]
    lines += ['vt %.6f %.6f' % (0.5, 0.5) for _ in range(extra_vt)]
    lines += ['vn 0.000000 0.000000 1.000000' for _ in range(len(ue))]
    faces = [
        'f 1/1/1 2/2/2 3/3/3',
        'f 1/1/1 3/3/3 4/4/4',
    ]
    if not align:
        faces = [
            'f 1/2/1 2/3/2 3/4/3',
            'f 1/2/1 3/4/3 4/1/4',
        ]
    lines += faces
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


def run_case(flip=True, align=True, extra_vt=0, flag=None):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        glb = tmp / 'quad.glb'
        obj = tmp / 'quad.obj'
        write_glb(glb)
        write_obj(obj, flip=flip, align=align, extra_vt=extra_vt)
        if flag is not None:
            (tmp / 'prepare.json').write_text(json.dumps({'uv_vertex_aligned': True, 'uv_v_flipped_for_ue': flag}), encoding='utf-8')
        return model_uv_check.check_glb_obj(glb, obj, sample=4)


def main():
    failures = 0
    good = run_case(flip=True, align=True)
    if not good['ok']:
        print('FAIL flipped aligned quad should pass:', good['problems'])
        failures += 1
    else:
        print('PASS flipped aligned quad')
    bad = run_case(flip=False, align=True)
    if bad['ok'] or not any('预翻转' in p or 'V' in p for p in bad['problems']):
        print('FAIL unflipped quad should fail with V reason:', bad['problems'])
        failures += 1
    else:
        print('PASS unflipped quad rejected:', bad['problems'][0])
    if bad['metrics'].get('raw_matches') != 4 or bad['metrics'].get('flipped_matches') != 0:
        print('FAIL unflipped metrics:', bad['metrics'])
        failures += 1
    spoof = run_case(flip=False, align=True, flag=True)
    if spoof['ok']:
        print('FAIL prepare.json flag must not override the actual OBJ bytes')
        failures += 1
    else:
        print('PASS prepare.json self-declared flip ignored')
    misaligned = run_case(flip=True, align=False)
    if misaligned['ok'] or not any('索引' in p for p in misaligned['problems']):
        print('FAIL misaligned hidden-face quad should fail with index reason:', misaligned['problems'])
        failures += 1
    else:
        print('PASS misaligned v/vt rejected:', misaligned['problems'][0])
    extra = run_case(flip=True, align=True, extra_vt=1)
    if extra['ok'] or not any('vt 数' in p for p in extra['problems']):
        print('FAIL extra vt line should fail:', extra['problems'])
        failures += 1
    else:
        print('PASS vt/v count mismatch rejected:', extra['problems'][0])
    print('MODEL_UV_TEST failures=%d' % failures)
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
