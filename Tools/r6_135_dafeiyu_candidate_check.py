from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_DIR = ROOT / '设计' / '美术' / 'Q版AI娘' / '3D' / 'R6_Dafeiyu_Q_Candidate'
DEFAULT_MODEL = CANDIDATE_DIR / 'candidate' / 'dafeiyu_q_r6_candidate_180cm.glb'
APPROVED_COMMIT = 'e5009883f078c3b56762e50cc22fb586d01348dd'
APPROVED_STATUS = 'approved_for_import'
APPROVED_ON = '2026-12-21'
OLD_DAFEIYU_SHA256 = '8066041a86cc1c901c0a027a026d110e06db2a113e28232a07a6f034f1ae8412'
V7_SHA256 = '73965806fb7db00a9041f168e92a9e49f11ab3767049378bdc4c66674a4739a3'
TARGET_HEIGHT_M = 1.8
HEIGHT_TOLERANCE_M = 0.02
MIN_WIDTH_HEIGHT = 0.75
MAX_WIDTH_HEIGHT = 1.05
MIN_DEPTH_HEIGHT = 0.45
MAX_DEPTH_HEIGHT = 0.65
MIN_PAINTED_FRACTION = 0.25
MIN_TEXTURE_LUMA_STD = 0.06
MIN_UV_SPAN = 0.5

_COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def _read_glb(path):
    blob = Path(path).read_bytes()
    if len(blob) < 20:
        raise ValueError('文件过短')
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
    dtype = np.dtype('<' + np.dtype(_COMPONENT[acc['componentType']]).str[1:])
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
        arr /= float(np.iinfo(_COMPONENT[acc['componentType']]).max)
    return arr


def _trs_matrix(node):
    if 'matrix' in node:
        return np.asarray(node['matrix'], dtype=float).reshape((4, 4), order='F')
    t = np.asarray(node.get('translation', [0.0, 0.0, 0.0]), dtype=float)
    q = np.asarray(node.get('rotation', [0.0, 0.0, 0.0, 1.0]), dtype=float)
    s = np.asarray(node.get('scale', [1.0, 1.0, 1.0]), dtype=float)
    x, y, z, w = q / max(float(np.linalg.norm(q)), 1e-12)
    rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = rot * s[None, :]
    m[:3, 3] = t
    return m


def _collect_primitives(gltf):
    result = []
    scene = gltf['scenes'][gltf.get('scene', 0)]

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
    return result


def _image_bytes(gltf, binary, texture_index):
    texture = gltf['textures'][texture_index]
    if 'source' not in texture:
        raise ValueError('贴图没有图片来源')
    image = gltf['images'][texture['source']]
    if 'bufferView' not in image:
        raise ValueError('贴图未内嵌在 GLB 中')
    view = gltf['bufferViews'][image['bufferView']]
    start = int(view.get('byteOffset', 0))
    return binary[start:start + int(view['byteLength'])]


def _display_path(path):
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _base_report(path):
    return {'model': _display_path(path), 'checks': [], 'problems': [], 'metrics': {}}


def check_candidate(path, target_height=TARGET_HEIGHT_M, height_tolerance=HEIGHT_TOLERANCE_M):
    report = _base_report(path)
    try:
        blob = Path(path).read_bytes()
        report['bytes'] = len(blob)
        report['sha256'] = hashlib.sha256(blob).hexdigest()
        gltf, binary = _read_glb(path)
        prims = _collect_primitives(gltf)
        if not prims:
            raise ValueError('场景中没有网格图元')
        if report['sha256'] in {OLD_DAFEIYU_SHA256, V7_SHA256}:
            report['problems'].append('哈希命中旧版大肥鱼或 V7 源模型，不得当作新候选。')

        all_world = []
        all_uv = []
        triangles = 0
        vertices = 0
        for prim, world in prims:
            attrs = prim.get('attributes', {})
            if 'POSITION' not in attrs or 'TEXCOORD_0' not in attrs:
                raise ValueError('图元缺少 POSITION 或 TEXCOORD_0')
            pos = _read_accessor(gltf, binary, attrs['POSITION'])
            uv = _read_accessor(gltf, binary, attrs['TEXCOORD_0'])
            if not np.isfinite(pos).all() or not np.isfinite(uv).all():
                raise ValueError('顶点或 UV 含非有限值')
            world_pos = pos @ world[:3, :3].T + world[:3, 3]
            all_world.append(world_pos)
            all_uv.append(uv)
            vertices += len(pos)
            if 'indices' not in prim:
                raise ValueError('图元没有索引')
            idx = _read_accessor(gltf, binary, prim['indices']).reshape(-1)
            if len(idx) % 3 or len(idx) == 0:
                raise ValueError('索引数量不是正的 3 的倍数')
            if int(idx.min()) < 0 or int(idx.max()) >= len(pos):
                raise ValueError('索引越界')
            triangles += len(idx) // 3
        wp = np.concatenate(all_world, axis=0)
        uv_all = np.concatenate(all_uv, axis=0)
        lo = wp.min(axis=0)
        hi = wp.max(axis=0)
        size = hi - lo
        height = float(size[1])
        width_height = float(size[0] / height) if height else 0.0
        depth_height = float(size[2] / height) if height else 0.0
        uv_span = float(np.ptp(uv_all, axis=0).max())
        report['metrics'].update({'vertices': int(vertices), 'triangles': int(triangles), 'bounds_min': lo.tolist(), 'bounds_max': hi.tolist(), 'height': height, 'width_height': width_height, 'depth_height': depth_height, 'uv_span': uv_span})
        report['checks'].append({'name': '模型可读', 'ok': True, 'detail': 'GLB 2.0，%d 顶点，%d 三角面' % (vertices, triangles)})

        mats = gltf.get('materials') or []
        if not mats:
            raise ValueError('材质缺失')
        pbr = mats[0].get('pbrMetallicRoughness') or {}
        if 'baseColorTexture' not in pbr:
            report['problems'].append('缺少 BaseColor 贴图，不能接受白模。')
            report['checks'].append({'name': '贴图材质', 'ok': False, 'detail': '无 baseColorTexture'})
            color_image = None
        else:
            ti = pbr['baseColorTexture']['index']
            image_data = _image_bytes(gltf, binary, ti)
            color_image = Image.open(io.BytesIO(image_data)).convert('RGB')
            tw, th = color_image.size
            if tw < 1024 or th < 1024:
                report['problems'].append('BaseColor 贴图分辨率 %dx%d，低于 1024x1024。' % (tw, th))
            report['metrics'].update({'texture_width': tw, 'texture_height': th, 'texture_bytes': len(image_data)})
            report['checks'].append({'name': '贴图材质', 'ok': True, 'detail': 'BaseColor %dx%d' % (tw, th)})

        if color_image is not None:
            arr = np.asarray(color_image, dtype=np.float64) / 255.0
            luma_std = float(arr.mean(axis=2).std())
            step = max(1, len(uv_all) // 200000)
            sample_uv = uv_all[::step]
            sx = np.clip(np.floor((sample_uv[:, 0] % 1.0) * color_image.width).astype(int), 0, color_image.width - 1)
            sy = np.clip(np.floor((sample_uv[:, 1] % 1.0) * color_image.height).astype(int), 0, color_image.height - 1)
            sample = arr[sy, sx]
            smax = sample.max(axis=1)
            smin = sample.min(axis=1)
            sat = (smax - smin) / np.maximum(smax, 1e-6)
            painted_fraction = float(((sat > 0.18) & (smax > 0.15)).mean())
            report['metrics'].update({'texture_luma_std': luma_std, 'painted_fraction': painted_fraction})
            if painted_fraction < MIN_PAINTED_FRACTION or luma_std < MIN_TEXTURE_LUMA_STD:
                report['problems'].append('贴图涂色不足：可见顶点着色占比 %.3f，亮度标准差 %.3f，近似白模或纯色。' % (painted_fraction, luma_std))
                report['checks'].append({'name': '涂色完整', 'ok': False, 'detail': 'painted %.3f, std %.3f' % (painted_fraction, luma_std)})
            else:
                report['checks'].append({'name': '涂色完整', 'ok': True, 'detail': 'painted %.3f, std %.3f' % (painted_fraction, luma_std)})
            if uv_span < MIN_UV_SPAN:
                report['problems'].append('UV 覆盖不足：UV 轴跨度 %.3f，无法确认整张贴图已用。' % uv_span)
                report['checks'].append({'name': 'UV 覆盖', 'ok': False, 'detail': 'span %.3f' % uv_span})
            else:
                report['checks'].append({'name': 'UV 覆盖', 'ok': True, 'detail': 'span %.3f' % uv_span})

        if abs(height - target_height) > height_tolerance:
            report['problems'].append('世界高度 %.4f m，不在 %.2f±%.2f m。' % (height, target_height, height_tolerance))
            report['checks'].append({'name': '世界高度', 'ok': False, 'detail': '%.4f m' % height})
        else:
            report['checks'].append({'name': '世界高度', 'ok': True, 'detail': '%.4f m' % height})
        if abs(float(lo[1])) > 0.01:
            report['problems'].append('脚底未落地：minY=%.4f m。' % float(lo[1]))
            report['checks'].append({'name': '脚底落地', 'ok': False, 'detail': 'minY %.4f m' % float(lo[1])})
        else:
            report['checks'].append({'name': '脚底落地', 'ok': True, 'detail': 'minY %.4f m' % float(lo[1])})
        ratio_ok = (MIN_WIDTH_HEIGHT <= width_height <= MAX_WIDTH_HEIGHT) and (MIN_DEPTH_HEIGHT <= depth_height <= MAX_DEPTH_HEIGHT)
        detail = '宽高比 %.3f，深高比 %.3f' % (width_height, depth_height)
        report['checks'].append({'name': '轮廓比例', 'ok': ratio_ok, 'detail': detail})
        if not ratio_ok:
            report['problems'].append('轮廓比例 %s 不在对齐范围（宽高比 %.2f–%.2f，深高比 %.2f–%.2f）；旧版成年比例模型会在此失败。' % (detail, MIN_WIDTH_HEIGHT, MAX_WIDTH_HEIGHT, MIN_DEPTH_HEIGHT, MAX_DEPTH_HEIGHT))
    except Exception as exc:
        report['problems'].append('模型读取失败：%s' % exc)
    report['ok'] = not report['problems']
    return report


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def records_problems(candidate_dir=CANDIDATE_DIR):
    candidate_dir = Path(candidate_dir)
    problems = []
    manifest_path = candidate_dir / 'manifest.json'
    sums_path = candidate_dir / 'SHA256SUMS.txt'
    sums = {}
    if not sums_path.is_file():
        problems.append('缺 SHA256SUMS.txt')
    else:
        for line in sums_path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            parts = line.split('  ', 1)
            if len(parts) != 2 or len(parts[0]) != 64:
                problems.append('SHA256SUMS 行格式不对：%s' % line[:80])
                continue
            digest, rel = parts
            target = (candidate_dir / rel).resolve()
            if candidate_dir.resolve() not in target.parents:
                problems.append('SHA256SUMS 路径越出候选目录：%s' % rel)
                continue
            sums[rel] = digest
            if not target.is_file():
                problems.append('SHA256SUMS 列出的文件缺失：%s' % rel)
            elif _sha256(target) != digest:
                problems.append('SHA256SUMS 哈希不符：%s' % rel)
    manifest = None
    if not manifest_path.is_file():
        problems.append('缺 manifest.json')
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except Exception as exc:
            problems.append('manifest.json 读不出：%s' % exc)
    if manifest is None:
        return problems
    if manifest.get('status') != APPROVED_STATUS:
        problems.append('manifest.status=%s，应为 %s（用户 2026-12-21 已通过候选）' % (manifest.get('status'), APPROVED_STATUS))
    approval = manifest.get('user_visual_approval')
    if not isinstance(approval, dict):
        problems.append('manifest 缺 user_visual_approval（用户 2026-12-21 通过候选 %s）' % APPROVED_COMMIT[:7])
    elif approval.get('candidate_commit') != APPROVED_COMMIT or approval.get('approved_on') != APPROVED_ON:
        problems.append('manifest.user_visual_approval 应记录 candidate_commit=%s approved_on=%s' % (APPROVED_COMMIT, APPROVED_ON))
    elif approval.get('old_asset_deletion_approved') is not True:
        problems.append('manifest.user_visual_approval.old_asset_deletion_approved 应为 true（用户 2026-12-22 已确认修后实机图并批准删除旧资产）')
    for section, base in (('files', candidate_dir), ('tooling', ROOT)):
        for item in manifest.get(section) or []:
            rel = str(item.get('path') or '')
            target = base / rel
            if not rel or not target.is_file():
                problems.append('manifest.%s 列出的文件缺失：%s' % (section, rel))
                continue
            if target.stat().st_size != item.get('bytes'):
                problems.append('manifest.%s 字节数不符：%s' % (section, rel))
            if _sha256(target) != item.get('sha256'):
                problems.append('manifest.%s 哈希不符：%s' % (section, rel))
            if section == 'files' and rel not in sums:
                problems.append('SHA256SUMS 漏列 %s' % rel)
    if 'manifest.json' not in sums:
        problems.append('SHA256SUMS 漏列 manifest.json')
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description='R6 #135 大肥鱼候选离线技术检查')
    ap.add_argument('model', nargs='?', default=str(DEFAULT_MODEL))
    ap.add_argument('--json', dest='json_path', default='')
    ap.add_argument('--records', action='store_true', help='核对候选记录、用户通过与 SHA256SUMS')
    ap.add_argument('--target-height', type=float, default=TARGET_HEIGHT_M)
    ap.add_argument('--height-tolerance', type=float, default=HEIGHT_TOLERANCE_M)
    args = ap.parse_args(argv)
    if args.records:
        problems = records_problems()
        print('R6 #135 候选记录检查：%s' % ('通过' if not problems else '未通过'))
        for item in problems:
            print('  问题：' + item)
        return 0 if not problems else 1
    report = check_candidate(args.model, args.target_height, args.height_tolerance)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_path:
        out = Path(args.json_path); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(text + '\n', encoding='utf-8')
    status = '通过' if report['ok'] else '未通过'
    print('R6 #135 候选离线检查：%s' % status)
    for item in report['checks']:
        print(('  [通过] ' if item['ok'] else '  [失败] ') + item['name'] + '：' + item['detail'])
    for item in report['problems']:
        print('  问题：' + item)
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
