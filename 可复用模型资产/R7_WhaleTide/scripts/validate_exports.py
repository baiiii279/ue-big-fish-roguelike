import bpy
import os
import json
import sys
from mathutils import Vector

DIR = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(DIR)
sys.path.insert(0, DIR)


def mesh_stats(objs, evaluated=False):
    deps = bpy.context.evaluated_depsgraph_get()
    nverts = 0
    ntris = 0
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for ob in objs:
        if ob.type != 'MESH':
            continue
        if evaluated:
            ev = ob.evaluated_get(deps)
            me = ev.to_mesh()
            mw = ev.matrix_world
        else:
            me = ob.data
            mw = ob.matrix_world
        nverts += len(me.vertices)
        ntris += sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        for v in me.vertices:
            w = mw @ v.co
            for k in range(3):
                lo[k] = min(lo[k], w[k])
                hi[k] = max(hi[k], w[k])
        if evaluated:
            ev.to_mesh_clear()
    return {'verts': nverts, 'tris': ntris, 'min': [round(x, 4) for x in lo], 'max': [round(x, 4) for x in hi]}


def validate_glb(name, expected):
    path = os.path.join(BASE, 'exports', name + '.glb')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    bpy.context.view_layer.update()
    objs = list(bpy.context.scene.objects)
    ms = [o for o in objs if o.type == 'MESH']
    st = mesh_stats(ms)
    res = {'file': name + '.glb', 'bytes': os.path.getsize(path), 'imported_meshes': len(ms), 'imported_object_nodes': len(objs) - len(ms), **st}
    res['mesh_count_ok'] = len(ms) == expected['mesh_objects']
    res['tri_count_ok'] = st['tris'] == expected['evaluated_triangles']
    res['bounds_ok'] = all(abs(st['min'][k] - expected['bounds_min'][k]) <= 0.008 and abs(st['max'][k] - expected['bounds_max'][k]) <= 0.008 for k in range(3))
    res['materials_found'] = sorted(set(s.material.name for o in ms for s in o.material_slots if s.material))
    water = [m for m in bpy.data.materials if 'Water_Glass' in m.name]
    if water:
        res['water_material_method'] = getattr(water[0], 'surface_render_method', 'n/a')
    res['status'] = 'PASS' if res['mesh_count_ok'] and res['tri_count_ok'] and res['bounds_ok'] else 'FAIL'
    return res


def validate_fbx(name):
    path = os.path.join(BASE, 'exports', name + '.fbx')
    if not os.path.exists(path):
        return {'file': name + '.fbx', 'status': 'MISSING'}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.fbx(filepath=path, use_custom_normals=True)
        bpy.context.view_layer.update()
        ms = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        st = mesh_stats(ms)
        return {'file': name + '.fbx', 'bytes': os.path.getsize(path), 'imported_meshes': len(ms), **st, 'status': 'IMPORT_OK'}
    except Exception as e:
        return {'file': name + '.fbx', 'bytes': os.path.getsize(path), 'status': 'IMPORT_FAIL', 'error': repr(e)}


def main():
    with open(os.path.join(BASE, 'asset_manifest.json'), 'r', encoding='utf-8') as f:
        manifest = json.load(f)
    report = {'glb': [], 'fbx': [], 'blend': {}}
    for key, name in [('scythe', 'SM_WhaleTideScythe'), ('bullet', 'SM_WhaleTideBullet')]:
        report['glb'].append(validate_glb(name, manifest['assets'][key]))
        report['fbx'].append(validate_fbx(name))
    bpy.ops.wm.open_mainfile(filepath=os.path.join(BASE, 'WhaleTide_Weapons.blend'))
    scene = bpy.context.scene
    scy = bpy.data.collections.get('ASSET_WhaleTideScythe')
    bul = bpy.data.collections.get('ASSET_WhaleTideBullet')
    root_s = bpy.data.objects.get('WhaleTideScythe_ROOT')
    root_b = bpy.data.objects.get('WhaleTideBullet_ROOT')
    report['blend'] = {
        'file': 'WhaleTide_Weapons.blend',
        'bytes': os.path.getsize(os.path.join(BASE, 'WhaleTide_Weapons.blend')),
        'scene': scene.name,
        'scythe_objects': len(scy.objects) if scy else 0,
        'bullet_objects': len(bul.objects) if bul else 0,
        'scythe_root_present': root_s is not None,
        'bullet_root_present': root_b is not None,
        'scythe_meshes': sum(1 for o in scy.objects if o.type == 'MESH') if scy else 0,
        'bullet_meshes': sum(1 for o in bul.objects if o.type == 'MESH') if bul else 0,
        'camera': scene.camera.name if scene.camera else None,
        'render_engine': scene.render.engine,
        'studio_collection_present': bpy.data.collections.get('STUDIO_WhaleTide') is not None,
        'status': 'PASS' if scy and bul and root_s and root_b and scene.camera and len(scy.objects) > 100 and len(bul.objects) > 90 else 'FAIL',
    }
    report['all_glb_pass'] = all(x['status'] == 'PASS' for x in report['glb'])
    with open(os.path.join(BASE, 'asset_validation.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
