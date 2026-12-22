# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import model_uv_check

PLAYER_MESH = '/Game/Game/Player/Dafeiyu_Q_R6/SM_Player_Dafeiyu_Q_R6'
PLAYER_UASSET = ROOT / 'Content' / 'Game' / 'Player' / 'Dafeiyu_Q_R6' / 'SM_Player_Dafeiyu_Q_R6.uasset'
PLAYER_GLB = model_uv_check.PLAYER_GLB
SAMPLE_PATH = ROOT / 'Tools' / 'out' / 'r6_model_uv' / 'ue_uv_sample.json'
EXTRACTOR = TOOLS / 'ue_player_uv_extract.py'
MIN_SAMPLES = 3000
MIN_UV_RATIO = 0.99
UV_TOL = 0.002
POS_TOL = 0.02
MIN_TRIANGLES = 100000


def current_asset_sha256(path=PLAYER_UASSET):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _normalized(points):
    mn = points.min(axis=0)
    mx = points.max(axis=0)
    span = mx - mn
    span = np.where(span <= 1e-12, 1.0, span)
    return (points - mn) / span


def check_sample(sample, glb_path=None, asset_sha256=None, min_samples=MIN_SAMPLES, min_triangles=MIN_TRIANGLES, uv_tol=UV_TOL, pos_tol=POS_TOL):
    problems = []
    glb_path = Path(glb_path) if glb_path else PLAYER_GLB
    if sample.get('mesh') != PLAYER_MESH:
        problems.append('UE UV 采样的网格是 %s，应为 %s' % (sample.get('mesh'), PLAYER_MESH))
    if int(sample.get('lod', -1)) != 0:
        problems.append('UE UV 采样不是 LOD0（lod=%s）' % sample.get('lod'))
    tris = int(sample.get('triangle_count') or 0)
    if tris < int(min_triangles):
        problems.append('UE 玩家网格三角面数 %d 少于 %d，不能代表正式网格' % (tris, int(min_triangles)))
    if asset_sha256 is not None and sample.get('asset_sha256') != asset_sha256:
        problems.append('UE UV 采样不是当前磁盘网格：asset_sha256=%s 应为 %s（重新采样）' % (str(sample.get('asset_sha256'))[:12], str(asset_sha256)[:12]))
    rows = sample.get('samples') or []
    if len(rows) < int(min_samples):
        problems.append('UE UV 采样数 %d < %d（不够样本）' % (len(rows), int(min_samples)))
    bounds = sample.get('bounds') or {}
    if bounds.get('min') is None or bounds.get('max') is None:
        problems.append('UE UV 采样缺 bounds.min/bounds.max，无法按网格包围盒对齐位置')
        return {'ok': False, 'problems': problems, 'metrics': {}}
    ue_min = np.asarray(bounds.get('min'), dtype=np.float64).reshape(-1)
    ue_max = np.asarray(bounds.get('max'), dtype=np.float64).reshape(-1)
    if ue_min.shape != (3,) or ue_max.shape != (3,):
        problems.append('UE UV 采样的 bounds 不是三元组')
        return {'ok': False, 'problems': problems, 'metrics': {}}
    arr = np.asarray(rows, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] < 7 or len(arr) == 0:
        problems.append('UE UV 采样格式不对：需要 [tri,k,x,y,z,u,v] 行')
        return {'ok': False, 'problems': problems, 'metrics': {}}
    if not np.isfinite(arr).all():
        problems.append('UE UV 采样含非有限数')
        return {'ok': False, 'problems': problems, 'metrics': {}}
    span = ue_max - ue_min
    span = np.where(span <= 1e-12, 1.0, span)
    ue_n = (arr[:, 2:5] - ue_min) / span
    glb = model_uv_check.load_glb_mesh(glb_path)
    sp = np.stack([glb['positions'][:, 0], glb['positions'][:, 2], glb['positions'][:, 1]], axis=1)
    src_n = _normalized(sp)
    stats = model_uv_check.uv_match_stats(src_n, glb['uvs'], ue_n, arr[:, 5:7], uv_tol=uv_tol, pos_tol=pos_tol)
    metrics = dict(stats)
    metrics['vertex_count'] = int(sample.get('vertex_count') or 0)
    metrics['triangle_count'] = tris
    metrics['mesh'] = str(sample.get('mesh'))
    sampled = stats['sampled']
    if sampled <= 0:
        problems.append('没有可比较的 UE UV 采样')
    else:
        raw_ratio = stats['raw_matches'] / float(sampled)
        flip_ratio = stats['flipped_matches'] / float(sampled)
        if flip_ratio > raw_ratio and flip_ratio >= 0.5:
            problems.append('UE 玩家网格 UV 是源 GLB 的 V 翻转（旧 #135 上色错误回归）：%d/%d 个采样匹配 (u,1-v)，只有 %d/%d 匹配 (u,v)' % (stats['flipped_matches'], sampled, stats['raw_matches'], sampled))
        elif raw_ratio < MIN_UV_RATIO:
            problems.append('UE 玩家网格 UV 与源 GLB 的 (u,v) 只有 %d/%d 个采样匹配（%.1f%% < %.0f%%）' % (stats['raw_matches'], sampled, raw_ratio * 100.0, MIN_UV_RATIO * 100.0))
    return {'ok': not problems, 'problems': problems, 'metrics': metrics}


def validate_sample_file(sample_path=None, glb_path=None, require_asset_sha=True):
    sample_path = Path(sample_path) if sample_path else SAMPLE_PATH
    sample = json.loads(Path(sample_path).read_text(encoding='utf-8'))
    sha = current_asset_sha256() if require_asset_sha else None
    return check_sample(sample, glb_path=glb_path, asset_sha256=sha)


def _engine_python_dir():
    roots = [os.environ.get('UE_ENGINE_ROOT', ''), 'D:/UE_5.8/Engine']
    for root in roots:
        if not root:
            continue
        path = Path(root) / 'Plugins' / 'Experimental' / 'PythonScriptPlugin' / 'Content' / 'Python'
        if (path / 'remote_execution.py').is_file():
            return path
    raise RuntimeError('找不到 UE PythonScriptPlugin 的 remote_execution.py；用 UE_ENGINE_ROOT 指向 Engine 目录')


def _free_port():
    sock = socket.socket()
    try:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _same_project(project_root, root=ROOT):
    try:
        return os.path.normcase(str(Path(project_root).resolve())) == os.path.normcase(str(Path(root).resolve()))
    except Exception:
        return False


def remote_sample(sample_path=None, timeout=300.0):
    sample_path = Path(sample_path) if sample_path else SAMPLE_PATH
    engine = _engine_python_dir()
    if str(engine) not in sys.path:
        sys.path.insert(0, str(engine))
    import remote_execution
    config = remote_execution.RemoteExecutionConfig()
    config.command_endpoint = ('127.0.0.1', _free_port())
    remote = remote_execution.RemoteExecution(config)
    remote.start()
    try:
        node = None
        deadline = time.time() + 8.0
        while time.time() < deadline and node is None:
            for item in remote.remote_nodes:
                if _same_project(item.get('project_root', '')):
                    node = item
                    break
            if node is None:
                time.sleep(0.2)
        if node is None:
            raise RuntimeError('没有发现本工作树 %s 的 UnrealEditor Python 节点（编辑器要打开，PythonScriptPlugin remote execution 要开）' % ROOT)
        remote.open_command_connection(node['node_id'])
        if sample_path.exists():
            sample_path.unlink()
        sample_path.parent.mkdir(parents=True, exist_ok=True)
        script = '\n'.join([
            'SAMPLE_OUT = %r' % sample_path.as_posix(),
            'SAMPLE_ASSET_PATH = %r' % PLAYER_MESH,
            'SAMPLE_SEED = 135',
            'SAMPLE_TRIANGLES = 2000',
            EXTRACTOR.read_text(encoding='utf-8'),
        ])
        result = remote.run_command(script, unattended=True, exec_mode=remote_execution.MODE_EXEC_FILE)
        if not isinstance(result, dict) or not result.get('success'):
            detail = result.get('result') if isinstance(result, dict) else result
            raise RuntimeError('UE 远程 Python 采样失败：%s' % str(detail)[:500])
        deadline = time.time() + 5.0
        while time.time() < deadline and not sample_path.is_file():
            time.sleep(0.1)
        if not sample_path.is_file():
            raise RuntimeError('UE 远程 Python 已返回，但没有写出 %s' % sample_path)
        return sample_path
    finally:
        try:
            remote.stop()
        except Exception:
            pass


def gate_check(sample_path=None, glb_path=None):
    sample_path = Path(sample_path) if sample_path else SAMPLE_PATH
    glb_path = Path(glb_path) if glb_path else PLAYER_GLB
    problems = []
    metrics = {}
    remote_error = ''
    try:
        remote_sample(sample_path)
    except Exception as exc:
        remote_error = ' '.join(str(exc).split())[:300]
    if not sample_path.is_file():
        problems.append('缺 UE 玩家网格 UV 采样 %s；在线采样错误：%s' % (sample_path, remote_error or '无'))
    else:
        try:
            result = validate_sample_file(sample_path, glb_path=glb_path, require_asset_sha=True)
            problems.extend(result['problems'])
            metrics = result['metrics']
        except Exception as exc:
            problems.append('UE 玩家网格 UV 核对异常：%s' % str(exc)[:200])
    print(
        'PLAYER_UV %s samples=%s raw=%s flipped=%s unmatched=%s problems=%d remote=%s'
        % (
            'PASS' if not problems else 'FAIL', metrics.get('sampled', 0), metrics.get('raw_matches', 0),
            metrics.get('flipped_matches', 0), metrics.get('unmatched', 0), len(problems),
            'ok' if not remote_error else 'unavailable',
        ),
        flush=True,
    )
    if remote_error and not problems:
        print('PLAYER_UV_NOTE 在线采样不可用，使用 asset_sha256 与当前网格一致的既有采样：' + remote_error, flush=True)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description='读回 UE 玩家 StaticMeshDescription 的 UV，核对是否与源 GLB 一致')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--sample', default='')
    ap.add_argument('--no-asset-sha', action='store_true')
    ap.add_argument('--remote-only', action='store_true')
    args = ap.parse_args(argv)
    if args.remote_only:
        print(remote_sample())
        return 0
    if args.sample:
        result = validate_sample_file(args.sample, require_asset_sha=not args.no_asset_sha)
        for problem in result['problems']:
            print('FAIL', problem)
        m = result['metrics']
        print('PLAYER_UV_SAMPLE %s samples=%s raw=%s flipped=%s unmatched=%s problems=%d' % ('PASS' if result['ok'] else 'FAIL', m.get('sampled', 0), m.get('raw_matches', 0), m.get('flipped_matches', 0), m.get('unmatched', 0), len(result['problems'])))
        return 0 if result['ok'] else 1
    problems = gate_check()
    for problem in problems:
        print('FAIL', problem)
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
