import bpy
from mathutils import Vector
from math import radians
import wt_lib as L
import wt_stage


def _bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def _set(bsdf, name, value):
    sock = bsdf.inputs.get(name)
    if sock is None:
        return
    try:
        sock.default_value = value
    except Exception:
        pass


def _make_ramp(nt, colors, positions=None, interp='EASE', label=''):
    n = nt.nodes.new('ShaderNodeValToRGB')
    n.label = label
    r = n.color_ramp
    r.interpolation = interp
    if positions is None:
        positions = [i / (len(colors) - 1) for i in range(len(colors))]
    r.elements[0].position = positions[0]
    r.elements[0].color = L.hex_rgba(colors[0])
    r.elements[1].position = positions[-1]
    r.elements[1].color = L.hex_rgba(colors[-1])
    for pos, col in zip(positions[1:-1], colors[1:-1]):
        e = r.elements.new(pos)
        e.color = L.hex_rgba(col)
    return n


def _add_noise(nt, vector, scale, detail=4.0, roughness=0.55, distortion=0.2, label=''):
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.label = label
    n.noise_dimensions = '3D'
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail
    n.inputs['Roughness'].default_value = roughness
    n.inputs['Distortion'].default_value = distortion
    nt.links.new(vector, n.inputs['Vector'])
    return n


def _noise_factor(n):
    return n.outputs.get('Factor') or n.outputs[0]


def _make_layered_noise(nt, tc, colors, scale, detail=4.0, roughness=0.55, distortion=0.2, label='', positions=None):
    n = _add_noise(nt, tc.outputs['Object'], scale, detail, roughness, distortion, label)
    ramp = _make_ramp(nt, colors, positions=positions, label=label + '_ramp')
    nt.links.new(_noise_factor(n), ramp.inputs[0])
    return ramp


def _apply_roughness(nt, tc, bsdf, rmin, rmax, scale=28.0, detail=3.0, roughness=0.56, distortion=0.15):
    n = _add_noise(nt, tc.outputs['Object'], scale, detail, roughness, distortion, 'WT_PBR_RoughNoise')
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.label = 'WT_PBR_RoughnessRange'
    mr.clamp = True
    mr.inputs['From Min'].default_value = 0.24
    mr.inputs['From Max'].default_value = 0.76
    mr.inputs['To Min'].default_value = rmin
    mr.inputs['To Max'].default_value = rmax
    nt.links.new(_noise_factor(n), mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], bsdf.inputs['Roughness'])


def _apply_bump(nt, tc, bsdf, scale, strength, distance, detail=3.0, weave_scale=None, weave_strength=0.0):
    n = _add_noise(nt, tc.outputs['Object'], scale, detail, 0.62, 0.2, 'WT_PBR_MicroNoise')
    b = nt.nodes.new('ShaderNodeBump')
    b.label = 'WT_PBR_MicroBump'
    b.inputs['Strength'].default_value = strength
    b.inputs['Distance'].default_value = distance
    nt.links.new(_noise_factor(n), b.inputs['Height'])
    prev = b
    if weave_scale:
        w = nt.nodes.new('ShaderNodeTexWave')
        w.label = 'WT_PBR_Weave'
        w.wave_type = 'BANDS'
        w.bands_direction = 'X'
        w.wave_profile = 'SIN'
        w.inputs['Scale'].default_value = weave_scale
        w.inputs['Distortion'].default_value = 0.35
        w.inputs['Detail'].default_value = 2.0
        w.inputs['Detail Scale'].default_value = 1.0
        nt.links.new(tc.outputs['Object'], w.inputs['Vector'])
        wb = nt.nodes.new('ShaderNodeBump')
        wb.label = 'WT_PBR_WeaveBump'
        wb.inputs['Strength'].default_value = weave_strength
        wb.inputs['Distance'].default_value = 0.0018
        nt.links.new(w.outputs.get('Factor') or w.outputs[0], wb.inputs['Height'])
        nt.links.new(prev.outputs['Normal'], wb.inputs['Normal'])
        prev = wb
    nt.links.new(prev.outputs['Normal'], bsdf.inputs['Normal'])


def apply_spec(m, spec):
    nt = m.node_tree
    bsdf = _bsdf(m)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    tc.label = 'WT_PBR_Coordinates'
    _set(bsdf, 'Metallic', spec.get('metallic', bsdf.inputs['Metallic'].default_value))
    _set(bsdf, 'IOR', spec.get('ior', 1.5))
    _set(bsdf, 'Coat Weight', spec.get('coat', bsdf.inputs['Coat Weight'].default_value))
    _set(bsdf, 'Coat Roughness', spec.get('coat_roughness', 0.08))
    _set(bsdf, 'Transmission Weight', spec.get('transmission', bsdf.inputs['Transmission Weight'].default_value))
    _set(bsdf, 'Alpha', spec.get('alpha', spec.get('alpha_value', 1.0)))
    _set(bsdf, 'Sheen Weight', spec.get('sheen', 0.0))
    _set(bsdf, 'Sheen Roughness', spec.get('sheen_roughness', 0.3))
    _set(bsdf, 'Sheen Tint', L.hex_rgba(spec.get('sheen_tint', '#B8D7FF')))
    _set(bsdf, 'Specular IOR Level', spec.get('specular', 0.5))
    _set(bsdf, 'Emission Strength', spec.get('emission_strength', 0.0))
    if spec.get('emission_color'):
        _set(bsdf, 'Emission Color', L.hex_rgba(spec['emission_color']))
    if spec.get('thin_film'):
        _set(bsdf, 'Thin Film Thickness', spec['thin_film'])
        _set(bsdf, 'Thin Film IOR', spec.get('thin_film_ior', 1.38))
    if spec.get('thin_wall'):
        _set(bsdf, 'Thin Wall', True)

    colors = spec.get('colors')
    if spec.get('layer_colors'):
        lw = nt.nodes.new('ShaderNodeLayerWeight')
        lw.label = 'WT_PBR_Fresnel'
        lw.inputs['Blend'].default_value = spec.get('layer_blend', 0.34)
        ramp = _make_ramp(nt, spec['layer_colors'], spec.get('layer_positions'), label='WT_PBR_LayerRamp')
        nt.links.new(lw.outputs['Facing'], ramp.inputs[0])
        if spec.get('layer_target', 'Base Color') == 'Base Color':
            nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        elif spec.get('layer_target') == 'Emission Color':
            nt.links.new(ramp.outputs['Color'], bsdf.inputs['Emission Color'])
    if colors:
        ramp = _make_layered_noise(nt, tc, colors, spec.get('color_scale', 4.0), spec.get('color_detail', 4.0),
                                   spec.get('color_rough', 0.55), spec.get('color_distortion', 0.22), 'WT_PBR_Albedo')
        nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    if spec.get('rough') is not None:
        r0, r1 = spec['rough']
        _apply_roughness(nt, tc, bsdf, r0, r1, spec.get('rough_scale', 28.0), spec.get('rough_detail', 3.0),
                         spec.get('rough_noise_rough', 0.56), spec.get('rough_distortion', 0.15))
    if spec.get('bump_scale'):
        _apply_bump(nt, tc, bsdf, spec['bump_scale'], spec.get('bump_strength', 0.15), spec.get('bump_distance', 0.005),
                    spec.get('bump_detail', 3.0), spec.get('weave_scale'), spec.get('weave_strength', 0.0))
    m['wt_pbr'] = 'v2_procedural'
    return m


SPECS = {
    'WT_Abyss_Cobalt': dict(colors=('#030D25', '#091B4B', '#102C68'), metallic=0.88, ior=1.5, coat=0.36, coat_roughness=0.07,
                            color_scale=2.4, color_detail=4.0, color_distortion=0.25, rough=(0.19, 0.33), rough_scale=24.0,
                            bump_scale=58.0, bump_strength=0.26, bump_distance=0.006, bump_detail=3.5),
    'WT_Cobalt_Deep': dict(colors=('#06143F', '#0D2465', '#173B8C'), metallic=0.84, ior=1.5, coat=0.36, coat_roughness=0.08,
                           color_scale=2.8, rough=(0.20, 0.34), rough_scale=27.0, bump_scale=64.0, bump_strength=0.24, bump_distance=0.0055),
    'WT_Cobalt_Light': dict(colors=('#0F369E', '#1D59CC', '#3C84EB'), metallic=0.80, ior=1.5, coat=0.44, coat_roughness=0.07,
                            color_scale=3.2, rough=(0.17, 0.30), rough_scale=30.0, bump_scale=72.0, bump_strength=0.22, bump_distance=0.005),
    'WT_Azure': dict(colors=('#1253BC', '#2877DD', '#50ADF5'), metallic=0.70, ior=1.5, coat=0.48, coat_roughness=0.07,
                     color_scale=3.4, rough=(0.16, 0.28), rough_scale=32.0, bump_scale=76.0, bump_strength=0.21, bump_distance=0.0045),
    'WT_Aqua_Blue': dict(colors=('#2079D2', '#43A7EE', '#83D4FF'), metallic=0.54, ior=1.48, coat=0.56, coat_roughness=0.06,
                         color_scale=3.6, rough=(0.14, 0.25), rough_scale=35.0, bump_scale=85.0, bump_strength=0.18, bump_distance=0.004),
    'WT_Moon_Gold': dict(colors=('#B48244', '#E6BD78', '#FFE4AD'), metallic=1.0, ior=1.5, coat=0.28, coat_roughness=0.08,
                         color_scale=6.0, rough=(0.12, 0.25), rough_scale=44.0, bump_scale=120.0, bump_strength=0.20, bump_distance=0.003),
    'WT_Moon_Gold_Pale': dict(colors=('#C8A56A', '#F5D89A', '#FFF0CC'), metallic=0.95, ior=1.5, coat=0.25, coat_roughness=0.08,
                              color_scale=6.0, rough=(0.15, 0.28), rough_scale=40.0, bump_scale=115.0, bump_strength=0.16, bump_distance=0.003),
    'WT_Ice_Pearl': dict(colors=('#A8D4FF', '#DDEEFF', '#F9FDFF'), metallic=0.32, ior=1.5, coat=0.70, coat_roughness=0.05,
                         color_scale=4.0, rough=(0.11, 0.22), rough_scale=35.0, bump_scale=95.0, bump_strength=0.14, bump_distance=0.003,
                         thin_film=170.0, thin_film_ior=1.38),
    'WT_Ice_Blue': dict(colors=('#58B8FF', '#97DCFF', '#D9F4FF'), metallic=0.36, ior=1.48, coat=0.70, coat_roughness=0.05,
                        color_scale=4.4, rough=(0.10, 0.21), rough_scale=36.0, bump_scale=100.0, bump_strength=0.12, bump_distance=0.0028,
                        thin_film=200.0, thin_film_ior=1.38),
    'WT_Pearl_White': dict(colors=('#D4E5FF', '#F5FBFF', '#FFFFFF'), metallic=0.04, ior=1.46, coat=0.28, coat_roughness=0.12,
                           color_scale=3.8, color_detail=4.5, rough=(0.24, 0.38), rough_scale=16.0, bump_scale=170.0,
                           bump_strength=0.30, bump_distance=0.0045, bump_detail=2.5, weave_scale=135.0, weave_strength=0.10,
                           sheen=0.58, sheen_roughness=0.26, sheen_tint='#C6DEFF', thin_film=120.0, thin_film_ior=1.3),
    'WT_Pearl_Blue': dict(colors=('#B3D2F2', '#DAEAFF', '#F5FAFF'), metallic=0.05, ior=1.46, coat=0.28, coat_roughness=0.12,
                          color_scale=4.0, color_detail=4.5, rough=(0.25, 0.38), rough_scale=16.0, bump_scale=170.0,
                          bump_strength=0.28, bump_distance=0.0045, bump_detail=2.5, weave_scale=135.0, weave_strength=0.09,
                          sheen=0.55, sheen_roughness=0.28, sheen_tint='#C0DBFF', thin_film=120.0, thin_film_ior=1.3),
    'WT_Foam_White': dict(colors=('#D6F1FF', '#FBFEFF', '#FFFFFF'), metallic=0.02, ior=1.44, coat=0.35, coat_roughness=0.10,
                          color_scale=5.0, rough=(0.19, 0.32), rough_scale=20.0, bump_scale=185.0, bump_strength=0.24,
                          bump_distance=0.004, bump_detail=2.5, weave_scale=150.0, weave_strength=0.08, sheen=0.36,
                          sheen_roughness=0.28, sheen_tint='#BEE6FF', emission_color='#B9EAFF', emission_strength=0.035),
    'WT_Ocean_Gem': dict(colors=('#07278F', '#1456D8', '#5BB3FF'), metallic=0.0, ior=1.58, coat=1.0, coat_roughness=0.02,
                         color_scale=5.0, rough=(0.02, 0.065), rough_scale=24.0, bump_scale=46.0, bump_strength=0.08,
                         bump_distance=0.0015, transmission=0.26, layer_colors=('#00133D', '#0B3FC4', '#2F92FF', '#B5EEFF'),
                         layer_positions=[0.0, 0.32, 0.68, 1.0], layer_target='Emission Color', layer_blend=0.36,
                         emission_strength=0.30),
    'WT_Ocean_Gem_Light': dict(colors=('#145BD9', '#4CA7FA', '#B2F1FF'), metallic=0.0, ior=1.56, coat=0.95, coat_roughness=0.02,
                               color_scale=5.0, rough=(0.02, 0.07), rough_scale=22.0, bump_scale=46.0, bump_strength=0.07,
                               bump_distance=0.0015, transmission=0.32, layer_colors=('#001E55', '#1675DF', '#6DD0FF', '#E0FBFF'),
                               layer_positions=[0.0, 0.3, 0.66, 1.0], layer_target='Emission Color', layer_blend=0.36,
                               emission_strength=0.36),
    'WT_Sparkle_Ice': dict(colors=('#6AD7FF', '#ADE9FF', '#F2FCFF'), metallic=0.16, ior=1.48, coat=0.70, coat_roughness=0.04,
                           color_scale=6.0, color_detail=2.0, rough=(0.08, 0.16), rough_scale=30.0, bump_scale=120.0,
                           bump_strength=0.09, bump_distance=0.002, emission_color='#70DBFF', emission_strength=0.80),
    'WT_Eye_Navy': dict(colors=('#01091B', '#031432', '#0B2A55'), metallic=0.06, ior=1.48, coat=0.86, coat_roughness=0.04,
                        color_scale=7.0, rough=(0.05, 0.11), rough_scale=20.0, bump_scale=75.0, bump_strength=0.07, bump_distance=0.0012),
    'WT_Eye_Glow': dict(metadata_only=True, metallic=0.0, ior=1.45, rough=(0.06, 0.11), rough_scale=18.0, coat=0.75,
                        emission_color='#D9F9FF', emission_strength=1.55, bump_scale=60.0, bump_strength=0.03, bump_distance=0.001),
    'WT_Whale_Azure': dict(colors=('#1247B5', '#1F6BD5', '#3A87E8'), metallic=0.14, ior=1.46, coat=0.36, coat_roughness=0.09,
                           color_scale=2.1, color_detail=4.0, rough=(0.25, 0.38), rough_scale=19.0, bump_scale=82.0,
                           bump_strength=0.13, bump_distance=0.0042),
    'WT_Whale_Cobalt': dict(colors=('#08276D', '#0F3484', '#19479E'), metallic=0.18, ior=1.46, coat=0.38, coat_roughness=0.09,
                            color_scale=2.4, color_detail=4.0, rough=(0.24, 0.36), rough_scale=19.0, bump_scale=82.0,
                            bump_strength=0.13, bump_distance=0.0042),
    'WT_Whale_Belly': dict(colors=('#C6E2F8', '#E8F5FF', '#FDFEFF'), metallic=0.02, ior=1.44, coat=0.26, coat_roughness=0.12,
                           color_scale=2.2, color_detail=4.0, rough=(0.27, 0.40), rough_scale=17.0, bump_scale=90.0,
                           bump_strength=0.10, bump_distance=0.0038, sheen=0.18, sheen_roughness=0.3, sheen_tint='#D0EAFF'),
    'WT_Whale_Belly_Blue': dict(colors=('#77AFE6', '#97CDF5', '#C5E6FF'), metallic=0.04, ior=1.46, coat=0.32, coat_roughness=0.09,
                                color_scale=2.4, color_detail=4.0, rough=(0.24, 0.36), rough_scale=17.0, bump_scale=88.0,
                                bump_strength=0.11, bump_distance=0.0038),
    'WT_Water_Glass': dict(metadata_only=True, layer_colors=('#2E7FD0', '#66C4FF', '#BDEAFF', '#F5FCFF'),
                           layer_positions=[0.0, 0.34, 0.72, 1.0], layer_target='Base Color', layer_blend=0.38,
                           metallic=0.0, ior=1.333, coat=0.55, coat_roughness=0.03, transmission=0.92, alpha_value=0.26,
                           thin_wall=True, rough=(0.008, 0.038), rough_scale=12.0, bump_scale=28.0, bump_strength=0.09,
                           bump_distance=0.0025, emission_color='#3C9BEC', emission_strength=0.035),
    'WT_Water_Rim': dict(colors=('#61B8F8', '#9CDEFF', '#D8F6FF'), metallic=0.05, ior=1.333, coat=0.65, coat_roughness=0.05,
                         color_scale=5.0, rough=(0.05, 0.16), rough_scale=25.0, bump_scale=70.0, bump_strength=0.12,
                         bump_distance=0.0025, transmission=0.34, emission_color='#58B7F8', emission_strength=0.10),
    'WT_WaterFlow_Mid': dict(colors=('#0E4BB8', '#196ADB', '#3895F1'), metallic=0.14, ior=1.36, coat=0.76, coat_roughness=0.04,
                             color_scale=3.2, color_detail=4.0, rough=(0.05, 0.15), rough_scale=24.0, bump_scale=60.0,
                             bump_strength=0.16, bump_distance=0.004, transmission=0.16, sheen=0.12, sheen_tint='#A6DEFF'),
    'WT_WaterFlow_Light': dict(colors=('#257DD2', '#54B5F2', '#99E0FF'), metallic=0.10, ior=1.36, coat=0.78, coat_roughness=0.04,
                               color_scale=3.4, color_detail=4.0, rough=(0.04, 0.14), rough_scale=24.0, bump_scale=64.0,
                               bump_strength=0.14, bump_distance=0.0038, transmission=0.19, sheen=0.14, sheen_tint='#BCE9FF'),
    'WT_WaterFlow_Deep': dict(colors=('#0C38A1', '#155FCF', '#2C86E9'), metallic=0.18, ior=1.36, coat=0.76, coat_roughness=0.04,
                              color_scale=3.0, color_detail=4.0, rough=(0.06, 0.16), rough_scale=24.0, bump_scale=60.0,
                              bump_strength=0.16, bump_distance=0.004, transmission=0.12, sheen=0.10, sheen_tint='#9BD8FF'),
}

OVERRIDES = {
    'WT_Abyss_Cobalt': dict(colors=('#020A20', '#061535', '#0B2458'), metallic=0.76, coat=0.32,
                            rough=(0.22, 0.32), bump_scale=140.0, bump_strength=0.10, bump_distance=0.0022, bump_detail=2.5),
    'WT_Cobalt_Deep': dict(colors=('#041032', '#0A1D52', '#122F78'), metallic=0.74,
                           rough=(0.21, 0.32), bump_scale=135.0, bump_strength=0.11, bump_distance=0.0024),
    'WT_Cobalt_Light': dict(colors=('#0C2F94', '#174BB8', '#2A6BDE'), metallic=0.72,
                            rough=(0.17, 0.27), bump_scale=130.0, bump_strength=0.12, bump_distance=0.0025),
    'WT_Azure': dict(colors=('#114AB3', '#1F63CB', '#3680E3'), metallic=0.66,
                     rough=(0.16, 0.26), bump_scale=130.0, bump_strength=0.11, bump_distance=0.0022),
    'WT_Aqua_Blue': dict(colors=('#1D6CC9', '#3492E3', '#60BCF6'), metallic=0.52,
                         rough=(0.13, 0.23), bump_scale=125.0, bump_strength=0.10, bump_distance=0.0023),
    'WT_Moon_Gold': dict(colors=('#7E4313', '#C2842F', '#F0BE65'), metallic=0.92, coat=0.22,
                         rough=(0.14, 0.26), bump_scale=140.0, bump_strength=0.10, bump_distance=0.0020),
    'WT_Moon_Gold_Pale': dict(colors=('#9D6A2C', '#D7A552', '#F6D891'), metallic=0.90,
                              rough=(0.16, 0.27), bump_scale=135.0, bump_strength=0.09, bump_distance=0.0020),
    'WT_Ice_Pearl': dict(colors=('#8FC5FF', '#CDE8FF', '#F4FBFF'), metallic=0.25, coat=0.60,
                         rough=(0.13, 0.23), bump_scale=110.0, bump_strength=0.09, bump_distance=0.0025,
                         thin_film=150.0),
    'WT_Ice_Blue': dict(colors=('#42A3F0', '#82CEFF', '#C6ECFF'), metallic=0.30, coat=0.60,
                        rough=(0.12, 0.22), bump_scale=115.0, bump_strength=0.09, bump_distance=0.0023,
                        thin_film=170.0),
    'WT_Pearl_White': dict(colors=('#B7CCE8', '#E1ECFA', '#F8FBFF'), metallic=0.03, coat=0.18,
                           rough=(0.27, 0.40), bump_scale=190.0, bump_strength=0.22, bump_distance=0.0030,
                           weave_scale=150.0, weave_strength=0.05, sheen=0.45, thin_film=80.0),
    'WT_Pearl_Blue': dict(colors=('#97BEE6', '#C6DFFA', '#EAF5FF'), metallic=0.04, coat=0.18,
                          rough=(0.27, 0.39), bump_scale=190.0, bump_strength=0.22, bump_distance=0.0030,
                          weave_scale=150.0, weave_strength=0.05, sheen=0.42, thin_film=80.0),
    'WT_Foam_White': dict(colors=('#C6E8FF', '#EFFAFF', '#FFFFFF'), metallic=0.02, coat=0.25,
                          rough=(0.21, 0.32), bump_scale=195.0, bump_strength=0.18, bump_distance=0.0028,
                          weave_scale=160.0, weave_strength=0.04, sheen=0.30, emission_strength=0.02),
    'WT_Ocean_Gem': dict(colors=('#02103A', '#062576', '#0D43AE'), metallic=0.16, ior=1.55, coat=0.30, coat_roughness=0.03,
                         rough=(0.035, 0.085), bump_strength=0.05, bump_distance=0.0012, transmission=0.0,
                         layer_colors=('#00051C', '#031B65', '#083FB5', '#297FEF'),
                         layer_positions=[0.0, 0.40, 0.72, 1.0], layer_blend=0.42, emission_strength=0.12),
    'WT_Ocean_Gem_Light': dict(colors=('#0B3BAE', '#286ED9', '#65B9F6'), metallic=0.0, ior=1.54, coat=0.58, coat_roughness=0.03,
                               rough=(0.03, 0.08), bump_strength=0.045, bump_distance=0.0012, transmission=0.10,
                               layer_colors=('#001234', '#0A42B0', '#257BD8', '#8AD8FF'),
                               layer_positions=[0.0, 0.40, 0.72, 1.0], layer_blend=0.42, emission_strength=0.24),
    'WT_Sparkle_Ice': dict(colors=('#4AB9EF', '#8BD9FB', '#E3F7FF'), metallic=0.18, coat=0.60,
                           rough=(0.09, 0.17), emission_strength=0.65, bump_strength=0.06, bump_distance=0.0015),
    'WT_Whale_Azure': dict(bump_scale=120.0, bump_strength=0.085, bump_distance=0.0026),
    'WT_Whale_Cobalt': dict(bump_scale=120.0, bump_strength=0.085, bump_distance=0.0026),
    'WT_Whale_Belly': dict(bump_scale=120.0, bump_strength=0.07, bump_distance=0.0024, sheen=0.12),
    'WT_Whale_Belly_Blue': dict(bump_scale=120.0, bump_strength=0.075, bump_distance=0.0024),
    'WT_Water_Glass': dict(layer_colors=('#4FA8F0', '#83D1FF', '#C7EEFF', '#FFFFFF'),
                           layer_positions=[0.0, 0.30, 0.70, 1.0], layer_blend=0.25,
                           coat=0.35, transmission=0.50, alpha_value=0.22, rough=(0.012, 0.05),
                           bump_scale=34.0, bump_strength=0.06, bump_distance=0.0020, emission_strength=0.03),
    'WT_Water_Rim': dict(transmission=0.22, coat=0.55, rough=(0.06, 0.17), bump_strength=0.09, bump_distance=0.0022),
    'WT_WaterFlow_Mid': dict(colors=('#0D45AA', '#165DC8', '#2E84E3'), metallic=0.16,
                             rough=(0.07, 0.16), bump_scale=95.0, bump_strength=0.12, bump_distance=0.0028, transmission=0.12),
    'WT_WaterFlow_Light': dict(colors=('#1F6EC3', '#419DE4', '#7AC8F8'), metallic=0.12,
                               rough=(0.06, 0.15), bump_scale=95.0, bump_strength=0.11, bump_distance=0.0026, transmission=0.15),
    'WT_WaterFlow_Deep': dict(colors=('#0B3190', '#1250B8', '#2374D8'), metallic=0.18,
                              rough=(0.07, 0.17), bump_scale=95.0, bump_strength=0.12, bump_distance=0.0028, transmission=0.10),
}

for _k, _v in OVERRIDES.items():
    SPECS[_k].update(_v)


def upgrade_materials(scene):
    bullet = bpy.data.collections.get('ASSET_WhaleTideBullet')
    pairs = [('WT_Azure', 'WT_WaterFlow_Mid'), ('WT_Aqua_Blue', 'WT_WaterFlow_Light'), ('WT_Cobalt_Light', 'WT_WaterFlow_Deep')]
    if bullet:
        for old_name, new_name in pairs:
            old = bpy.data.materials.get(old_name)
            if old is None:
                continue
            new = bpy.data.materials.get(new_name)
            if new is None:
                new = old.copy()
                new.name = new_name
            for ob in bullet.objects:
                if ob.type != 'MESH':
                    continue
                for slot in ob.material_slots:
                    if slot.material == old:
                        slot.material = new
    for name, spec in SPECS.items():
        m = bpy.data.materials.get(name)
        if m is None:
            print('PBR_MISSING_MATERIAL', name)
            continue
        apply_spec(m, spec)
    return [n for n in SPECS if bpy.data.materials.get(n)]


def configure_world(scene, strength=0.30):
    world = scene.world
    world.use_nodes = True
    nt = world.node_tree
    nodes = nt.nodes
    links = nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new('ShaderNodeOutputWorld')
    bg = nodes.new('ShaderNodeBackground')
    tc = nodes.new('ShaderNodeTexCoord')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    mr = nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = -1.0
    mr.inputs['From Max'].default_value = 1.0
    mr.inputs['To Min'].default_value = 0.0
    mr.inputs['To Max'].default_value = 1.0
    mr.clamp = True
    ramp = _make_ramp(nt, ['#020711', '#05142C', '#0B274C', '#1E5A98', '#0D2B53', '#041023'],
                      positions=[0.0, 0.28, 0.47, 0.60, 0.72, 1.0], label='WT_PBR_WorldGradient')
    links.new(tc.outputs['Generated'], sep.inputs[0])
    links.new(sep.outputs['Z'], mr.inputs['Value'])
    links.new(mr.outputs['Result'], ramp.inputs[0])
    links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = strength
    links.new(bg.outputs[0], out.inputs['Surface'])
    world['wt_pbr_world'] = 'v2'


def _ensure_area(name, coll):
    ob = bpy.data.objects.get(name)
    if ob is None or ob.type != 'LIGHT':
        data = bpy.data.lights.new(name, 'AREA')
        ob = bpy.data.objects.new(name, data)
        coll.objects.link(ob)
    return ob


def _setup_light(ob, loc, target, energy, color, size, shape='DISK', size_y=None, spread=radians(160)):
    data = ob.data
    data.type = 'AREA'
    data.shape = shape
    data.energy = energy
    data.color = color
    data.size = size
    if shape == 'RECTANGLE' and size_y is not None:
        data.size_y = size_y
    try:
        data.spread = spread
    except Exception:
        pass
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    ob.hide_render = False


def configure_lights(scene, shot, target):
    studio = bpy.data.collections.get('STUDIO_WhaleTide')
    if studio is None:
        studio = scene.collection
    rigs = {
        'hero': [
            ('WT_Light_Key', (-3.7, -4.4, 4.7), 1120, (1.0, 0.91, 0.82), 3.9, 'DISK', None, None),
            ('WT_Light_Fill', (4.2, -3.5, 2.7), 470, (0.44, 0.67, 1.0), 3.5, 'DISK', None, None),
            ('WT_Light_RimR', (2.5, 2.9, 4.2), 1750, (0.22, 0.61, 1.0), 2.4, 'DISK', None, None),
            ('WT_Light_Top', (-0.45, 0.7, 6.0), 390, (0.61, 0.82, 1.0), 3.0, 'DISK', None, None),
            ('WT_Light_RimL', (-4.0, 2.6, 3.3), 1280, (0.22, 0.46, 1.0), 2.1, 'DISK', None, None),
            ('WT_Light_StripL', (-3.1, -2.3, 3.5), 430, (1.0, 0.94, 0.88), 0.42, 'RECTANGLE', 3.2, radians(100)),
            ('WT_Light_StripR', (3.25, -1.7, 3.1), 450, (0.74, 0.90, 1.0), 0.34, 'RECTANGLE', 3.4, radians(100)),
        ],
        'scythe': [
            ('WT_Light_Key', (-3.4, -4.5, 4.9), 1040, (1.0, 0.92, 0.83), 3.8, 'DISK', None, None),
            ('WT_Light_Fill', (4.0, -3.5, 2.8), 420, (0.44, 0.67, 1.0), 3.4, 'DISK', None, None),
            ('WT_Light_RimR', (2.2, 2.8, 4.1), 1700, (0.22, 0.61, 1.0), 2.3, 'DISK', None, None),
            ('WT_Light_Top', (-0.4, 0.5, 6.0), 350, (0.61, 0.82, 1.0), 2.8, 'DISK', None, None),
            ('WT_Light_RimL', (-3.9, 2.5, 3.1), 1180, (0.22, 0.46, 1.0), 2.0, 'DISK', None, None),
            ('WT_Light_StripL', (-2.5, -2.1, 3.3), 400, (1.0, 0.94, 0.88), 0.36, 'RECTANGLE', 2.8, radians(100)),
            ('WT_Light_StripR', (2.8, -1.5, 2.9), 420, (0.74, 0.90, 1.0), 0.28, 'RECTANGLE', 2.8, radians(100)),
        ],
        'bullet': [
            ('WT_Light_Key', (-2.8, -4.0, 4.2), 790, (1.0, 0.92, 0.82), 3.2, 'DISK', None, None),
            ('WT_Light_Fill', (3.0, -3.3, 2.4), 310, (0.46, 0.69, 1.0), 3.0, 'DISK', None, None),
            ('WT_Light_RimR', (1.5, 3.2, 3.7), 1050, (0.22, 0.61, 1.0), 2.3, 'DISK', None, None),
            ('WT_Light_Top', (-0.4, 0.5, 5.2), 280, (0.62, 0.82, 1.0), 2.6, 'DISK', None, None),
            ('WT_Light_RimL', (-3.4, -2.0, 2.8), 380, (0.22, 0.44, 1.0), 2.0, 'DISK', None, None),
            ('WT_Light_StripL', (-2.2, -2.3, 3.0), 230, (1.0, 0.94, 0.88), 0.26, 'RECTANGLE', 1.9, radians(95)),
            ('WT_Light_StripR', (2.4, -1.3, 2.6), 250, (0.74, 0.90, 1.0), 0.20, 'RECTANGLE', 1.8, radians(95)),
        ],
    }
    for nm, loc, energy, color, size, shape, sy, spread in rigs[shot]:
        ob = _ensure_area(nm, studio)
        _setup_light(ob, loc, target, energy, color, size, shape, sy, spread if spread else radians(160))
    for nm in ['WT_Light_StripL', 'WT_Light_StripR']:
        ob = bpy.data.objects.get(nm)
        if ob:
            ob['wt_pbr_strip'] = True


def configure_cycles(scene, samples=128, draft=False):
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.refresh_devices()
        found = False
        for d in prefs.devices:
            d.use = d.type == 'OPTIX'
            if d.use:
                found = True
        if not found:
            prefs.compute_device_type = 'CUDA'
            prefs.refresh_devices()
            for d in prefs.devices:
                d.use = d.type == 'CUDA'
        scene.cycles.device = 'GPU' if found else 'CPU'
    except Exception as e:
        print('CYCLES_GPU_WARN', repr(e))
        scene.cycles.device = 'CPU'
    scene.cycles.samples = 36 if draft else samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025 if draft else 0.012
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.volume_bounces = 2
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 6.0
    try:
        scene.cycles.use_light_tree = True
    except Exception:
        pass
    scene.render.use_persistent_data = True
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
    scene.render.image_settings.compression = 22
    scene.render.film_transparent = False
    scene.render.fps = 24
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0


def configure_compositor(scene, strength=0.10, threshold=1.55, size=0.28, exposure=0.0):
    g = bpy.data.node_groups.get('WT_PBR_Compositor')
    if g is None:
        g = bpy.data.node_groups.new('WT_PBR_Compositor', 'CompositorNodeTree')
    for n in list(g.nodes):
        g.nodes.remove(n)
    for item in list(g.interface.items_tree):
        if item.item_type == 'SOCKET':
            g.interface.remove(item)
    g.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    rl = g.nodes.new('CompositorNodeRLayers')
    rl.label = 'Scene Render'
    gl = g.nodes.new('CompositorNodeGlare')
    gl.label = 'Soft Bloom'
    gl.inputs['Type'].default_value = 'Bloom'
    gl.inputs['Quality'].default_value = 'High'
    gl.inputs['Threshold'].default_value = threshold
    gl.inputs['Smoothness'].default_value = 0.30
    gl.inputs['Strength'].default_value = strength
    gl.inputs['Saturation'].default_value = 0.92
    gl.inputs['Size'].default_value = size
    ex = g.nodes.new('CompositorNodeExposure')
    ex.inputs['Exposure'].default_value = exposure
    out = g.nodes.new('NodeGroupOutput')
    g.links.new(rl.outputs['Image'], gl.inputs['Image'])
    g.links.new(gl.outputs['Image'], ex.inputs['Image'])
    g.links.new(ex.outputs['Image'], out.inputs[0])
    scene.compositing_node_group = g
    return g


def configure_viewport_showcase(scene):
    try:
        scene.cycles.preview_samples = 24
        scene.cycles.use_preview_denoising = True
        scene.cycles.use_preview_adaptive_sampling = True
    except Exception:
        pass
    screen = bpy.data.screens.get('Layout')
    if screen is None:
        return
    for area in screen.areas:
        if area.type != 'VIEW_3D':
            continue
        sp = area.spaces.active
        sp.shading.type = 'RENDERED'
        sp.shading.use_scene_lights = True
        sp.shading.use_scene_world = True
        sp.overlay.show_overlays = False
        try:
            sp.shading.use_compositor = 'CAMERA'
        except Exception:
            pass
        r3d = getattr(sp, 'region_3d', None)
        if r3d is not None:
            r3d.view_perspective = 'CAMERA'
            r3d.view_camera_zoom = 0.0
