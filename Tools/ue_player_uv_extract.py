import unreal
import json
import os
import random
import hashlib
import time

DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(globals().get('__file__') or '.')), 'out', 'r6_model_uv', 'ue_uv_sample.json')
SAMPLE_OUT = globals().get('SAMPLE_OUT') or DEFAULT_OUT
SAMPLE_ASSET_PATH = globals().get('SAMPLE_ASSET_PATH') or '/Game/Game/Player/Dafeiyu_Q_R6/SM_Player_Dafeiyu_Q_R6'
SAMPLE_SEED = int(globals().get('SAMPLE_SEED') or 135)
SAMPLE_TRIANGLES = int(globals().get('SAMPLE_TRIANGLES') or 2000)


def _mkid(cls, n):
    try:
        return cls(id_value=n)
    except Exception:
        pass
    try:
        return cls(n)
    except Exception:
        pass
    o = cls()
    for name in ('id_value', 'IDValue', 'id'):
        try:
            o.set_editor_property(name, n)
            return o
        except Exception:
            pass
    try:
        o.id_value = n
        return o
    except Exception:
        pass
    raise RuntimeError('cannot construct ' + str(cls))


def _asset_file(asset_path):
    content = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
    rel = asset_path[len('/Game/'):] if asset_path.startswith('/Game/') else asset_path
    rel = rel.split('.', 1)[0]
    return os.path.join(content, *rel.split('/')) + '.uasset'


def _bounds(mesh):
    try:
        box = mesh.get_bounding_box()
        return [float(box.min.x), float(box.min.y), float(box.min.z)], [float(box.max.x), float(box.max.y), float(box.max.z)]
    except Exception:
        pass
    b = mesh.get_bounds()
    o = b.origin
    e = b.box_extent
    return [float(o.x - e.x), float(o.y - e.y), float(o.z - e.z)], [float(o.x + e.x), float(o.y + e.y), float(o.z + e.z)]


def _run():
    mesh = unreal.load_asset(SAMPLE_ASSET_PATH)
    if mesh is None:
        raise RuntimeError('load_asset failed: ' + str(SAMPLE_ASSET_PATH))
    desc = mesh.get_static_mesh_description(0)
    nt = int(desc.get_triangle_count())
    nvi = int(desc.get_vertex_instance_count())
    nv = int(desc.get_vertex_count())
    try:
        sections = int(mesh.get_num_sections(0))
    except Exception:
        sections = -1
    bmin, bmax = _bounds(mesh)
    rng = random.Random(SAMPLE_SEED)
    tri_ids = list(range(nt)) if nt <= SAMPLE_TRIANGLES else rng.sample(range(nt), SAMPLE_TRIANGLES)
    samples = []
    for t in tri_ids:
        tid = _mkid(unreal.TriangleID, t)
        for k in range(3):
            vi = desc.get_triangle_vertex_instance(tid, k)
            uv = desc.get_vertex_instance_uv(vi, 0)
            v = desc.get_vertex_instance_vertex(vi)
            p = desc.get_vertex_position(v)
            samples.append([int(t), int(k), float(p.x), float(p.y), float(p.z), float(uv.x), float(uv.y)])
    asset_file = _asset_file(SAMPLE_ASSET_PATH)
    asset_sha = ''
    if os.path.isfile(asset_file):
        with open(asset_file, 'rb') as fh:
            asset_sha = hashlib.sha256(fh.read()).hexdigest()
    data = {
        'mesh': SAMPLE_ASSET_PATH,
        'lod': 0,
        'vertex_count': nv,
        'vertex_instance_count': nvi,
        'triangle_count': nt,
        'section_count': sections,
        'bounds': {'min': bmin, 'max': bmax},
        'asset_file': asset_file,
        'asset_sha256': asset_sha,
        'extracted_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'extractor': 'Tools/ue_player_uv_extract.py',
        'samples': samples,
    }
    parent = os.path.dirname(SAMPLE_OUT)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    tmp = SAMPLE_OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh)
    os.replace(tmp, SAMPLE_OUT)
    return 'PLAYER_UV_SAMPLED samples=%d tris=%d verts=%d instance_vertices=%d out=%s' % (len(samples), nt, nv, nvi, SAMPLE_OUT)


print(_run())
