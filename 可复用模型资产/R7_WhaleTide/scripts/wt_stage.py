import bpy
from mathutils import Vector
from math import pi, sin, cos, radians
import wt_lib as L


def make_gradient_backdrop_material():
    m = bpy.data.materials.new('WT_Stage_OceanGradient')
    m.use_nodes = True
    nodes = m.node_tree.nodes
    links = m.node_tree.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new('ShaderNodeOutputMaterial')
    emit = nodes.new('ShaderNodeEmission')
    tc = nodes.new('ShaderNodeTexCoord')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'EASE'
    stops = [
        (0.0, '#08182E'),
        (0.22, '#102D55'),
        (0.43, '#18457E'),
        (0.515, '#246FB8'),
        (0.57, '#195694'),
        (0.65, '#14417A'),
        (0.78, '#10305D'),
        (1.0, '#0A1F3F'),
    ]
    els = ramp.color_ramp.elements
    els[0].position = stops[0][0]
    els[0].color = L.hex_rgba(stops[0][1])
    els[1].position = stops[-1][0]
    els[1].color = L.hex_rgba(stops[-1][1])
    for pos, col in stops[1:-1]:
        e = els.new(pos)
        e.color = L.hex_rgba(col)
    links.new(tc.outputs['UV'], sep.inputs[0])
    links.new(sep.outputs['Y'], ramp.inputs[0])
    links.new(ramp.outputs['Color'], emit.inputs['Color'])
    emit.inputs['Strength'].default_value = 1.0
    links.new(emit.outputs[0], out.inputs['Surface'])
    return m


def make_soft_shadow_material(name, max_alpha):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes = m.node_tree.nodes
    links = m.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = L.hex_rgba('#01040B')
    bsdf.inputs['Roughness'].default_value = 1.0
    bsdf.inputs['Specular IOR Level'].default_value = 0.0
    bsdf.inputs['Metallic'].default_value = 0.0
    tc = nodes.new('ShaderNodeTexCoord')
    sub = nodes.new('ShaderNodeVectorMath')
    sub.operation = 'SUBTRACT'
    sub.inputs[1].default_value = (0.5, 0.5, 0.0)
    ln = nodes.new('ShaderNodeVectorMath')
    ln.operation = 'LENGTH'
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'EASE'
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (max_alpha, max_alpha, max_alpha, 1.0)
    els[1].position = 0.68
    els[1].color = (0.0, 0.0, 0.0, 1.0)
    for pos, a in [(0.27, max_alpha * 0.86), (0.48, max_alpha * 0.38)]:
        e = els.new(pos)
        e.color = (a, a, a, 1.0)
    links.new(tc.outputs['UV'], sub.inputs[0])
    links.new(sub.outputs[0], ln.inputs[0])
    links.new(ln.outputs['Value'], ramp.inputs[0])
    links.new(ramp.outputs['Color'], bsdf.inputs['Alpha'])
    m.surface_render_method = 'BLENDED'
    try:
        m.blend_method = 'BLEND'
    except Exception:
        pass
    m.use_transparent_shadow = False
    m.show_transparent_back = True
    m.use_backface_culling = False
    return m


def make_shadow_plane(name, coll, mat):
    verts = [(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)]
    ob = L.add_mesh(name, verts, [(0, 1, 2, 3)], coll, mat=mat, smooth=False, recalc=False)
    uv = ob.data.uv_layers.new(name='ShadowUV')
    for li, loop in enumerate(ob.data.loops):
        idx = loop.vertex_index
        uv.data[li].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][idx]
    return ob


def make_cyclorama(coll):
    floor_back = 2.2
    radius = 2.2
    wall_y = floor_back + radius
    path = [(-10.0, 0.0), (-5.0, 0.0), (-1.0, 0.0), (floor_back, 0.0)]
    for i in range(1, 21):
        a = -pi / 2.0 + (pi / 2.0) * i / 20.0
        path.append((floor_back + radius * cos(a), radius + radius * sin(a)))
    path.append((wall_y, 4.6))
    path.append((wall_y, 10.0))
    lens = [0.0]
    for i in range(1, len(path)):
        dy = path[i][0] - path[i - 1][0]
        dz = path[i][1] - path[i - 1][1]
        lens.append(lens[-1] + (dy * dy + dz * dz) ** 0.5)
    vv = [s / lens[-1] for s in lens]
    width = 16.0
    verts = []
    for (y, z) in path:
        verts.append((-width, y, z))
        verts.append((width, y, z))
    faces = []
    for i in range(len(path) - 1):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2))
    ob = L.add_mesh('WT_Stage_Cyclorama', verts, faces, coll, mat=make_gradient_backdrop_material(), smooth=True, recalc=True)
    me = ob.data
    uv = me.uv_layers.new(name='StageUV')
    vidx_to_v = {}
    for i in range(len(path)):
        vidx_to_v[i * 2] = vv[i]
        vidx_to_v[i * 2 + 1] = vv[i]
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            u = 0.0 if vi % 2 == 0 else 1.0
            uv.data[li].uv = (u, vidx_to_v[vi])
    return ob


def make_light(name, coll):
    data = bpy.data.lights.new(name, 'AREA')
    data.shape = 'DISK'
    ob = bpy.data.objects.new(name, data)
    coll.objects.link(ob)
    return ob


def aim_object(ob, target):
    ob.rotation_euler = (Vector(target) - Vector(ob.location)).to_track_quat('-Z', 'Y').to_euler()


def create_stage():
    studio = L.get_collection('STUDIO_WhaleTide')
    world = bpy.data.worlds.new('WT_World_OceanNight')
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (0.018, 0.038, 0.082, 1.0)
    bg.inputs[1].default_value = 0.30
    bpy.context.scene.world = world
    backdrop = make_cyclorama(studio)
    shadow_scythe = make_shadow_plane('WT_Stage_ShadowScythe', studio, make_soft_shadow_material('WT_Stage_ShadowScytheMat', 0.62))
    shadow_bullet = make_shadow_plane('WT_Stage_ShadowBullet', studio, make_soft_shadow_material('WT_Stage_ShadowBulletMat', 0.18))
    lights = {}
    for nm in ['Key', 'Fill', 'RimR', 'Top', 'RimL']:
        lights[nm] = make_light('WT_Light_' + nm, studio)
    cam_data = bpy.data.cameras.new('WT_Camera')
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 80.0
    cam = bpy.data.objects.new('WT_Camera', cam_data)
    studio.objects.link(cam)
    return {'collection': studio, 'world': world, 'backdrop': backdrop, 'lights': lights, 'camera': cam,
            'shadow_scythe': shadow_scythe, 'shadow_bullet': shadow_bullet}


def configure_lights(stage, shot, target):
    rigs = {
        'hero': [
            ('Key', (-3.5, -4.8, 5.0), 900, (1.0, 0.91, 0.80), 4.4),
            ('Fill', (4.2, -3.6, 2.8), 390, (0.46, 0.68, 1.0), 3.4),
            ('RimR', (2.3, 3.1, 4.4), 1120, (0.30, 0.66, 1.0), 2.8),
            ('Top', (-0.5, 0.6, 6.0), 300, (0.62, 0.82, 1.0), 2.8),
            ('RimL', (-4.2, 2.0, 3.2), 520, (0.24, 0.45, 1.0), 2.5),
        ],
        'scythe': [
            ('Key', (-3.2, -4.8, 5.2), 820, (1.0, 0.92, 0.82), 4.2),
            ('Fill', (3.8, -3.8, 2.8), 380, (0.46, 0.68, 1.0), 3.4),
            ('RimR', (1.9, 3.0, 4.2), 1080, (0.30, 0.66, 1.0), 2.8),
            ('Top', (-0.5, 0.5, 6.0), 290, (0.64, 0.83, 1.0), 2.8),
            ('RimL', (-4.0, 2.0, 3.0), 460, (0.24, 0.45, 1.0), 2.4),
        ],
        'bullet': [
            ('Key', (-2.6, -4.2, 4.3), 720, (1.0, 0.92, 0.82), 3.6),
            ('Fill', (2.8, -3.5, 2.3), 330, (0.48, 0.70, 1.0), 3.0),
            ('RimR', (1.5, 3.2, 3.8), 900, (0.30, 0.66, 1.0), 2.6),
            ('Top', (-0.4, -0.5, 5.2), 280, (0.64, 0.83, 1.0), 2.6),
            ('RimL', (-3.4, -2.0, 2.8), 350, (0.22, 0.42, 1.0), 2.2),
        ],
    }
    for nm, loc, energy, color, size in rigs[shot]:
        ob = stage['lights'][nm]
        ob.location = loc
        ob.data.energy = energy
        ob.data.color = color
        ob.data.size = size
        aim_object(ob, target)


def configure_camera(stage, scene, loc, target, lens, resx, resy):
    cam = stage['camera']
    cam.location = loc
    aim_object(cam, target)
    cam.data.lens = lens
    scene.camera = cam
    scene.render.resolution_x = resx
    scene.render.resolution_y = resy
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    return cam


def configure_render(scene, samples=64):
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = samples
    try:
        scene.eevee.use_shadows = True
        scene.eevee.shadow_ray_count = 2
        scene.eevee.shadow_step_count = 6
    except Exception:
        pass
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 28
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    scene.render.fps = 24
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0


def set_hero_layout(scythe_root, bullet_root):
    scythe_root.location = (-0.92, 0.10, 0.02)
    scythe_root.rotation_euler = (0.0, 0.0, radians(-2.0))
    scythe_root.scale = (1.0, 1.0, 1.0)
    bullet_root.location = (0.82, 0.0, 1.55)
    bullet_root.rotation_euler = (radians(2.0), radians(-7.0), radians(180.0))
    bullet_root.scale = (1.05, 1.05, 1.05)


def set_scythe_isolated(scythe_root):
    scythe_root.location = (0.0, 0.0, 0.0)
    scythe_root.rotation_euler = (0.0, 0.0, 0.0)
    scythe_root.scale = (1.0, 1.0, 1.0)


def set_bullet_isolated(bullet_root):
    bullet_root.location = (0.0, 0.0, 1.04)
    bullet_root.rotation_euler = (0.0, radians(-6.0), radians(180.0))
    bullet_root.scale = (1.0, 1.0, 1.0)
