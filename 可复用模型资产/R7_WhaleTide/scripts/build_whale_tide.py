import bpy
import sys
import os
import json
import hashlib
from mathutils import Vector
from math import radians

DIR = os.path.dirname(os.path.abspath(__file__))
if DIR not in sys.path:
    sys.path.insert(0, DIR)
import wt_lib as L
import wt_materials
import wt_scythe
import wt_bullet
import wt_stage

BASE = os.path.dirname(DIR)
EXPORT_DIR = os.path.join(BASE, 'exports')
PREVIEW_DIR = os.path.join(BASE, 'previews')
os.makedirs(EXPORT_DIR, exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
DRAFT = '--draft' in ARGS
ONLY = None
for i, a in enumerate(ARGS):
    if a == '--only' and i + 1 < len(ARGS):
        ONLY = ARGS[i + 1]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def select_hierarchy(root):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)

    def rec(o):
        o.select_set(True)
        for c in o.children:
            rec(c)
    rec(root)
    bpy.context.view_layer.objects.active = root


def compute_stats(coll, root):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_verts = 0
    total_tris = 0
    mesh_count = 0
    mats = set()
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for ob in coll.objects:
        if ob.type != 'MESH':
            continue
        ev = ob.evaluated_get(depsgraph)
        me = ev.to_mesh()
        mesh_count += 1
        total_verts += len(me.vertices)
        total_tris += sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        for slot in ob.material_slots:
            if slot.material:
                mats.add(slot.material.name)
        mw = ev.matrix_world
        for v in me.vertices:
            w = mw @ v.co
            lo.x = min(lo.x, w.x)
            lo.y = min(lo.y, w.y)
            lo.z = min(lo.z, w.z)
            hi.x = max(hi.x, w.x)
            hi.y = max(hi.y, w.y)
            hi.z = max(hi.z, w.z)
        ev.to_mesh_clear()
    return {
        'root': root.name,
        'mesh_objects': mesh_count,
        'evaluated_vertices': total_verts,
        'evaluated_triangles': total_tris,
        'materials': sorted(mats),
        'bounds_min': [round(v, 4) for v in lo],
        'bounds_max': [round(v, 4) for v in hi],
        'size_xyz': [round(hi.x - lo.x, 4), round(hi.y - lo.y, 4), round(hi.z - lo.z, 4)],
    }


def export_asset(root, base_name):
    select_hierarchy(root)
    glb = os.path.join(EXPORT_DIR, base_name + '.glb')
    fbx = os.path.join(EXPORT_DIR, base_name + '.fbx')
    bpy.ops.export_scene.gltf(
        filepath=glb, export_format='GLB', use_selection=True, export_apply=True,
        export_yup=True, export_materials='EXPORT', export_cameras=False,
        export_lights=False, export_extras=True, export_animations=False)
    try:
        bpy.ops.export_scene.fbx(
            filepath=fbx, use_selection=True, object_types={'MESH', 'EMPTY'},
            apply_unit_scale=True, use_mesh_modifiers=True, mesh_smooth_type='FACE',
            add_leaf_bones=False, path_mode='AUTO', axis_forward='-Y', axis_up='Z')
    except Exception as e:
        print('FBX_EXPORT_WARN', base_name, repr(e))
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    return glb, fbx if os.path.exists(fbx) else None


def render_to(scene, path, resx, resy, samples=64):
    if DRAFT:
        resx = int(resx * 0.66)
        resy = int(resy * 0.66)
        samples = min(samples, 36)
    scene.render.resolution_x = resx
    scene.render.resolution_y = resy
    scene.eevee.taa_render_samples = samples
    scene.render.filepath = path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print('RENDERED', path, resx, resy)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.name = 'WhaleTide_Showcase'
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    M = wt_materials.make_materials()

    scy_coll = L.get_collection('ASSET_WhaleTideScythe')
    bul_coll = L.get_collection('ASSET_WhaleTideBullet')
    scy_root = L.add_empty('WhaleTideScythe_ROOT', scy_coll, display_type='ARROWS', size=0.22)
    scy_root['asset'] = 'WhaleTide Scythe'
    scy_root['forward'] = '+X is blade sweep, +Z is up'
    bul_root = L.add_empty('WhaleTideBullet_ROOT', bul_coll, display_type='ARROWS', size=0.22)
    bul_root['asset'] = 'WhaleTide Magic Bullet'
    bul_root['forward'] = '+X is whale nose, +Z is up'

    wt_scythe.build_scythe(scy_coll, scy_root, M)
    wt_bullet.build_bullet(bul_coll, bul_root, M)
    bpy.context.view_layer.update()

    scy_stats = compute_stats(scy_coll, scy_root)
    bul_stats = compute_stats(bul_coll, bul_root)
    print('SCYTHE_STATS', json.dumps(scy_stats))
    print('BULLET_STATS', json.dumps(bul_stats))

    scy_files = export_asset(scy_root, 'SM_WhaleTideScythe')
    bul_files = export_asset(bul_root, 'SM_WhaleTideBullet')

    stage = wt_stage.create_stage()
    wt_stage.configure_render(scene, 64)

    def hero_camera():
        wt_stage.configure_camera(stage, scene, (0.80, -7.15, 1.92), (0.10, 0.0, 1.28), 55.0, 1920, 1200)

    def hero_light():
        wt_stage.configure_lights(stage, 'hero', (0.08, 0.0, 1.28))

    def pre():
        scy_coll.hide_render = False
        bul_coll.hide_render = False
        wt_stage.set_hero_layout(scy_root, bul_root)
        stage['shadow_scythe'].hide_render = False
        stage['shadow_bullet'].hide_render = False
        stage['shadow_scythe'].location = (-1.28, 0.03, 0.012)
        stage['shadow_scythe'].rotation_euler = (0.0, 0.0, 0.0)
        stage['shadow_scythe'].scale = (1.08, 0.45, 1.0)
        stage['shadow_bullet'].location = (1.155, 0.03, 0.012)
        stage['shadow_bullet'].rotation_euler = (0.0, 0.0, 0.0)
        stage['shadow_bullet'].scale = (1.44, 0.64, 1.0)
        hero_light()
        hero_camera()

    pre()
    if ONLY in (None, 'hero'):
        render_to(scene, os.path.join(PREVIEW_DIR, 'Preview_Hero.png'), 1920, 1200, 72)

    if ONLY in (None, 'scythe', 'detail'):
        scy_coll.hide_render = False
        bul_coll.hide_render = True
        wt_stage.set_scythe_isolated(scy_root)
        stage['shadow_scythe'].hide_render = False
        stage['shadow_scythe'].location = (-0.39, 0.0, 0.012)
        stage['shadow_scythe'].rotation_euler = (0.0, 0.0, 0.0)
        stage['shadow_scythe'].scale = (0.92, 0.40, 1.0)
        stage['shadow_bullet'].hide_render = True
        wt_stage.configure_lights(stage, 'scythe', (-0.06, 0.0, 1.30))
        wt_stage.configure_camera(stage, scene, (1.0, -4.85, 1.64), (-0.08, 0.0, 1.29), 59.0, 1200, 1600)
        if ONLY in (None, 'scythe'):
            render_to(scene, os.path.join(PREVIEW_DIR, 'Preview_Scythe.png'), 1200, 1600, 72)
        if ONLY in (None, 'detail'):
            wt_stage.configure_camera(stage, scene, (0.62, -2.72, 2.14), (0.0, 0.0, 2.09), 62.0, 1400, 1400)
            render_to(scene, os.path.join(PREVIEW_DIR, 'Preview_ScytheDetail.png'), 1400, 1400, 72)

    if ONLY in (None, 'bullet'):
        scy_coll.hide_render = True
        bul_coll.hide_render = False
        wt_stage.set_bullet_isolated(bul_root)
        stage['shadow_scythe'].hide_render = True
        stage['shadow_bullet'].hide_render = False
        stage['shadow_bullet'].location = (0.32, 0.0, 0.012)
        stage['shadow_bullet'].rotation_euler = (0.0, 0.0, 0.0)
        stage['shadow_bullet'].scale = (1.55, 0.56, 1.0)
        wt_stage.configure_lights(stage, 'bullet', (0.27, 0.0, 1.05))
        wt_stage.configure_camera(stage, scene, (0.50, -3.38, 1.45), (0.32, 0.0, 1.05), 62.0, 1600, 1000)
        render_to(scene, os.path.join(PREVIEW_DIR, 'Preview_Bullet.png'), 1600, 1000, 72)

    pre()
    scene.render.filepath = os.path.join(PREVIEW_DIR, 'Preview_Hero.png')
    scene.eevee.taa_render_samples = 72
    blend_path = os.path.join(BASE, 'WhaleTide_Weapons.blend')
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, relative_remap=False)

    manifest = {
        'name': 'R7 Whale Tide weapons',
        'blender': bpy.app.version_string,
        'reference_image': {'file': 'reference.png', 'sha256': sha256_file(os.path.join(BASE, 'reference.png'))},
        'assets': {'scythe': scy_stats, 'bullet': bul_stats},
        'exports': {},
        'previews': {},
    }
    for k, pair in [('scythe', scy_files), ('bullet', bul_files)]:
        glb, fbx = pair
        manifest['exports'][k] = {'glb': {'file': os.path.relpath(glb, BASE).replace('\\', '/'), 'bytes': os.path.getsize(glb), 'sha256': sha256_file(glb)}}
        if fbx:
            manifest['exports'][k]['fbx'] = {'file': os.path.relpath(fbx, BASE).replace('\\', '/'), 'bytes': os.path.getsize(fbx), 'sha256': sha256_file(fbx)}
    for nm in ['Preview_Hero.png', 'Preview_Scythe.png', 'Preview_ScytheDetail.png', 'Preview_Bullet.png']:
        p = os.path.join(PREVIEW_DIR, nm)
        if os.path.exists(p) and not DRAFT:
            manifest['previews'][nm] = {'bytes': os.path.getsize(p), 'sha256': sha256_file(p)}
    manifest['blend'] = {'file': 'WhaleTide_Weapons.blend', 'bytes': os.path.getsize(blend_path), 'sha256': sha256_file(blend_path)}
    with open(os.path.join(BASE, 'asset_manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print('MANIFEST_WRITTEN')


if __name__ == '__main__':
    main()
