# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import player_uv_check
from test_model_uv_check import INDICES, POSITIONS, UVS, write_glb


def make_sample(flip=False, mesh=None, sha='a' * 64):
    ue = np.stack([POSITIONS[:, 0], POSITIONS[:, 2], POSITIONS[:, 1]], axis=1) * 100.0
    uv = UVS.copy()
    if flip:
        uv[:, 1] = 1.0 - uv[:, 1]
    loops = [(0, 0, 1, 2), (1, 0, 2, 3)]
    samples = []
    for ti, k0, k1, k2 in loops:
        for k, vi in enumerate((k0, k1, k2)):
            p = ue[vi]
            samples.append([ti, k, float(p[0]), float(p[1]), float(p[2]), float(uv[vi, 0]), float(uv[vi, 1])])
    return {
        'mesh': mesh or player_uv_check.PLAYER_MESH,
        'lod': 0,
        'vertex_count': 4,
        'vertex_instance_count': 6,
        'triangle_count': 2,
        'bounds': {'min': ue.min(0).tolist(), 'max': ue.max(0).tolist()},
        'asset_sha256': sha,
        'samples': samples,
    }


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / 'quad.glb'
        write_glb(glb)
        good = player_uv_check.check_sample(make_sample(), glb, asset_sha256='a' * 64, min_samples=6, min_triangles=2)
        if not good['ok']:
            print('FAIL UE UV matching source GLB should pass:', good['problems'])
            failures += 1
        else:
            print('PASS UE UV matches source GLB:', good['metrics'])
        flipped = player_uv_check.check_sample(make_sample(flip=True), glb, asset_sha256='a' * 64, min_samples=6, min_triangles=2)
        if flipped['ok'] or not any('V' in p and '翻转' in p for p in flipped['problems']):
            print('FAIL V-flipped UE sample should fail with V flip reason:', flipped['problems'])
            failures += 1
        else:
            print('PASS V-flipped UE sample rejected:', flipped['problems'][0])
        if flipped['metrics'].get('flipped_matches') != 6 or flipped['metrics'].get('raw_matches') != 0:
            print('FAIL V-flipped UE metrics:', flipped['metrics'])
            failures += 1
        short = player_uv_check.check_sample(make_sample(), glb, asset_sha256='a' * 64, min_samples=7, min_triangles=2)
        if short['ok'] or not any('采样' in p for p in short['problems']):
            print('FAIL too few samples should fail:', short['problems'])
            failures += 1
        else:
            print('PASS too few samples rejected')
        wrong = player_uv_check.check_sample(make_sample(mesh='/Game/Wrong/SM_Wrong'), glb, asset_sha256='a' * 64, min_samples=6, min_triangles=2)
        if wrong['ok']:
            print('FAIL wrong mesh path should fail')
            failures += 1
        stale = player_uv_check.check_sample(make_sample(sha='b' * 64), glb, asset_sha256='a' * 64, min_samples=6, min_triangles=2)
        if stale['ok'] or not any('asset_sha256' in p for p in stale['problems']):
            print('FAIL stale asset hash should fail:', stale['problems'])
            failures += 1
        else:
            print('PASS stale UE sample asset hash rejected')
    print('PLAYER_UV_TEST failures=%d' % failures)
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
