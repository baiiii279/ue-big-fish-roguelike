import bpy
import os
import sys
import json
import hashlib
from math import radians

DIR = os.path.dirname(os.path.abspath(__file__))
if DIR not in sys.path:
    sys.path.insert(0, DIR)
import wt_lib as L
import wt_stage
import wt_pbr

BASE = os.path.dirname(DIR)
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg_value(flag, default=None):
    if flag in ARGS:
        i = ARGS.index(flag)
        if i + 1 < len(ARGS):
            return ARGS[i + 1]
    return default


INPUT = arg_value('--input', os.path.join(BASE, 'WhaleTide_Weapons.blend'))
OUTPUT = arg_value('--output', os.path.join(BASE, 'WhaleTide_Weapons.blend'))
OUTDIR = arg_value('--outdir', os.path.join(BASE, 'previews'))
PREFIX = arg_value('--prefix', '')
DRAFT = '--draft' in ARGS
ONLY = arg_value('--only', None)
JUST_SAVE = '--no-render' in ARGS
WORLD_STRENGTH = float(arg_value('--world-strength', '0.13'))
LIGHT_SCALE = float(arg_value('--light-scale', '0.28'))
BLOOM_STRENGTH = float(arg_value('--bloom-strength', '0.06'))
BLOOM_THRESHOLD = float(arg_value('--bloom-threshold', '1.8'))
EXPOSURE = float(arg_value('--exposure', '-0.18'))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def refresh_manifest():
    mp = os.path.join(BASE, 'asset_manifest.json')
    if not os.path.exists(mp):
        return
    with open(mp, 'r', encoding='utf-8') as f:
        man = json.load(f)
    for nm in ['Preview_Hero.png', 'Preview_Scythe.png', 'Preview_ScytheDetail.png', 'Preview_Bullet.png', 'Preview_PBR_Compare.png']:
        p = os.path.join(OUTDIR, PREFIX + nm)
        if os.path.exists(p):
            man.setdefault('previews', {})[nm] = {'bytes': os.path.getsize(p), 'sha256': sha256_file(p)}
    man['blend'] = {'file': 'WhaleTide_Weapons.blend', 'bytes': os.path.getsize(OUTPUT), 'sha256': sha256_file(OUTPUT)}
    man['pbr_upgrade'] = {
        'version': 'v2_cycles_procedural',
        'engine': 'CYCLES / OPTIX',
        'samples': {'Hero': 128, 'Scythe': 128, 'ScytheDetail': 144, 'Bullet': 144},
        'procedural_materials': 23,
        'lighting': '7 area lights, gradient world, shadow decals, subtle bloom',
        'export_note': 'GLB and FBX keep the original factor-based PBR; procedural micro-surface nodes live in the .blend.',
    }
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=2)


def render_to(scene, name, resx, resy, samples):
    if DRAFT:
        resx = int(resx * 0.55)
        resy = int(resy * 0.55)
        samples = 28
    scene.render.resolution_x = resx
    scene.render.resolution_y = resy
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.filepath = os.path.join(OUTDIR, PREFIX + name + '.png')
    os.makedirs(OUTDIR, exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print('PBR_RENDERED', scene.render.filepath, resx, resy)


def main():
    bpy.ops.wm.open_mainfile(filepath=INPUT)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scy = bpy.data.collections['ASSET_WhaleTideScythe']
    bul = bpy.data.collections['ASSET_WhaleTideBullet']
    scy_root = bpy.data.objects['WhaleTideScythe_ROOT']
    bul_root = bpy.data.objects['WhaleTideBullet_ROOT']
    cam = bpy.data.objects['WT_Camera']
    stage = {'camera': cam}
    shadows = {'scy': bpy.data.objects['WT_Stage_ShadowScythe'], 'bul': bpy.data.objects['WT_Stage_ShadowBullet']}

    mats = wt_pbr.upgrade_materials(scene)
    wt_pbr.configure_world(scene, WORLD_STRENGTH)
    wt_pbr.configure_cycles(scene, samples=128, draft=DRAFT)
    wt_pbr.configure_compositor(scene, strength=BLOOM_STRENGTH, threshold=BLOOM_THRESHOLD)
    scene.view_settings.exposure = EXPOSURE
    scene['WT_PBR_Version'] = 'v2_cycles_procedural'
    print('PBR_MATERIALS', len(mats))

    def apply_lights(shot, target):
        wt_pbr.configure_lights(scene, shot, target)
        if LIGHT_SCALE != 1.0:
            for nm in ['WT_Light_Key', 'WT_Light_Fill', 'WT_Light_RimR', 'WT_Light_Top', 'WT_Light_RimL', 'WT_Light_StripL', 'WT_Light_StripR']:
                ob = bpy.data.objects.get(nm)
                if ob is not None:
                    ob.data.energy *= LIGHT_SCALE

    def hero_state():
        scy.hide_render = False
        bul.hide_render = False
        wt_stage.set_hero_layout(scy_root, bul_root)
        for o in (shadows['scy'], shadows['bul']):
            o.hide_render = False
            o.rotation_euler = (0.0, 0.0, 0.0)
        shadows['scy'].location = (-1.28, 0.03, 0.012)
        shadows['scy'].scale = (1.08, 0.45, 1.0)
        shadows['bul'].location = (1.155, 0.03, 0.012)
        shadows['bul'].scale = (1.44, 0.64, 1.0)
        apply_lights('hero', (0.08, 0.0, 1.28))
        wt_stage.configure_camera(stage, scene, (0.80, -7.15, 1.92), (0.10, 0.0, 1.28), 55.0, 1920, 1200)

    if not JUST_SAVE and ONLY in (None, 'hero'):
        hero_state()
        render_to(scene, 'Preview_Hero', 1920, 1200, 128)

    if not JUST_SAVE and ONLY in (None, 'scythe', 'detail'):
        scy.hide_render = False
        bul.hide_render = True
        wt_stage.set_scythe_isolated(scy_root)
        shadows['scy'].hide_render = False
        shadows['scy'].location = (-0.39, 0.0, 0.012)
        shadows['scy'].rotation_euler = (0.0, 0.0, 0.0)
        shadows['scy'].scale = (0.92, 0.40, 1.0)
        shadows['bul'].hide_render = True
        apply_lights('scythe', (-0.06, 0.0, 1.30))
        wt_stage.configure_camera(stage, scene, (1.0, -4.85, 1.64), (-0.08, 0.0, 1.29), 59.0, 1200, 1600)
        if ONLY in (None, 'scythe'):
            render_to(scene, 'Preview_Scythe', 1200, 1600, 128)
        if ONLY in (None, 'detail'):
            wt_stage.configure_camera(stage, scene, (0.62, -2.72, 2.14), (0.0, 0.0, 2.09), 62.0, 1400, 1400)
            render_to(scene, 'Preview_ScytheDetail', 1400, 1400, 144)

    if not JUST_SAVE and ONLY in (None, 'bullet'):
        scy.hide_render = True
        bul.hide_render = False
        wt_stage.set_bullet_isolated(bul_root)
        shadows['scy'].hide_render = True
        shadows['bul'].hide_render = False
        shadows['bul'].location = (0.32, 0.0, 0.012)
        shadows['bul'].rotation_euler = (0.0, 0.0, 0.0)
        shadows['bul'].scale = (1.55, 0.56, 1.0)
        apply_lights('bullet', (0.27, 0.0, 1.05))
        wt_stage.configure_camera(stage, scene, (0.50, -3.38, 1.45), (0.32, 0.0, 1.05), 62.0, 1600, 1000)
        render_to(scene, 'Preview_Bullet', 1600, 1000, 144)

    hero_state()
    wt_pbr.configure_viewport_showcase(scene)
    scene.render.filepath = os.path.join(BASE, 'previews', 'Preview_Hero.png')
    scene.cycles.samples = 128
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT, relative_remap=False)
    print('PBR_SAVED', OUTPUT)
    if os.path.abspath(OUTPUT) == os.path.abspath(os.path.join(BASE, 'WhaleTide_Weapons.blend')) and not DRAFT and PREFIX == '':
        refresh_manifest()
        print('MANIFEST_UPDATED')


if __name__ == '__main__':
    main()
