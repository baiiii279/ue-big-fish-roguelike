from mathutils import Vector, Quaternion
from math import pi, sin, cos, sqrt, asin, radians
import wt_lib as L

TAU = 2.0 * pi
XTAIL = -0.155
XLEN = 0.46
RZ = 0.152
RY = 0.137


def clamp(x, a, b):
    return max(a, min(b, x))


def whale_point(u, phi):
    u = clamp(u, 0.0006, 0.9994)
    env = max(0.0001, sin(pi * u)) ** 0.62
    zc = 0.014 * sin(pi * u) - 0.005
    rz = RZ * env
    ry = RY * env
    return Vector((XTAIL + XLEN * u, ry * cos(phi), zc + rz * sin(phi)))


def whale_frame(u, phi):
    u = clamp(u, 0.02, 0.98)
    p = whale_point(u, phi)
    d = 0.0015
    du = whale_point(u + d, phi) - whale_point(u - d, phi)
    dv = whale_point(u, phi + 0.008) - whale_point(u, phi - 0.008)
    n = du.cross(dv)
    if n.length < 1e-10:
        n = Vector((0, cos(phi), sin(phi)))
    n.normalize()
    zc = 0.014 * sin(pi * u) - 0.005
    if n.dot(p - Vector((p.x, 0.0, zc))) < 0.0:
        n = -n
    tx = du.normalized()
    ty = n.cross(tx).normalized()
    return p, tx, ty, n


def side_phi(delta, side):
    return pi - delta if side < 0 else delta


def body_surface_side(u, delta, side, off=0.0):
    p, tx, ty, n = whale_frame(u, side_phi(delta, side))
    return p + n * off


def body_material_index(u, sv):
    th = -0.24 + 0.075 * sin(2.0 * pi * u + 0.55)
    if sv < th:
        return 2
    if sv < th + 0.11:
        return 3
    top_bound = 0.60 - 0.08 * cos(3.0 * pi * u + 0.2)
    if sv > top_bound:
        return 1
    return 0


def shell_point(t, phi, off=0.0):
    t = clamp(t, 0.0005, 0.9995)
    env = max(0.0001, sin(pi * (0.15 + 0.85 * t))) ** 0.72
    R = 0.246 * env
    ry = R * 0.86
    rz = R
    x = -0.132 + 0.522 * t
    zc = 0.010 * sin(pi * t) - 0.003
    y = ry * cos(phi)
    z = zc + rz * sin(phi)
    n = Vector((0.0, cos(phi) / max(ry, 1e-4), sin(phi) / max(rz, 1e-4)))
    n.normalize()
    return Vector((x, y, z)) + n * off


def fin3d(name, root, tip, width, thickness, normal_hint, mat, coll, root_obj, arch,
          hi_mat=None, hi_shift=0.12, hi_ratio=0.25, samples=8):
    r = Vector(root)
    t = Vector(tip)
    ar = Vector(arch)
    anchors = [r, r.lerp(t, 0.28) + ar * 0.45, r.lerp(t, 0.56) + ar, r.lerp(t, 0.82) + ar * 0.68, t]
    centers = L.catmull(anchors, samples=samples)
    widths = L.make_widths(len(centers), [(0.0, width * 0.25), (0.2, width * 0.72), (0.5, width), (0.78, width * 0.62), (1.0, width * 0.02)])
    nh = Vector(normal_hint)
    ob, _ = L.ribbon_sweep(name, centers, widths, thickness, nh, mat, coll, root_obj, sides=10)
    if hi_mat is not None:
        L.add_ribbon_highlight(name + '_Glint', centers, widths, thickness, nh, hi_mat, coll, root_obj,
                               shift=hi_shift, width_ratio=hi_ratio, thick=0.009, lift=0.003,
                               t_range=(0.1, 0.9), sides=8)
    return centers, widths


def decal_star(name, u, delta, side, R, mat, coll, root, off=0.004, thick=0.006, rot=0.35, inner=0.22):
    p, tx, ty, n = whale_frame(u, side_phi(delta, side))
    pts = L.star_points(R, inner=inner, rot=rot)
    base = [p + tx * x + ty * z + n * off for x, z in pts]
    top = [p + tx * x + ty * z + n * (off + thick) for x, z in pts]
    m = len(pts)
    verts = base + top
    faces = [tuple(range(m, 2 * m)), tuple(range(m - 1, -1, -1))]
    for i in range(m):
        j = (i + 1) % m
        faces.append((i, j, m + j, m + i))
    return L.add_mesh(name, verts, faces, coll, mat=mat, parent=root, smooth=False, recalc=True)


def build_bullet(coll, root_obj, M):
    mats = [M['WhaleAzure'], M['WhaleDeep'], M['WhaleBelly'], M['WhaleBellyBlue']]
    N = 52
    S = 64
    verts = []
    ring_start = []
    for i in range(1, N):
        u = i / N
        ring_start.append(len(verts))
        for j in range(S):
            phi = TAU * j / S
            verts.append(whale_point(u, phi))
    tail_tip = len(verts)
    verts.append(whale_point(0.0, 0.0))
    nose_tip = len(verts)
    verts.append(whale_point(1.0, 0.0))
    faces = []
    fm = []

    def u_mid_ring(i):
        return (i + 0.5) / N

    for j in range(S):
        faces.append((tail_tip, ring_start[0] + j, ring_start[0] + (j + 1) % S))
        fm.append(body_material_index(0.01, sin(TAU * (j + 0.5) / S)))
    for i in range(N - 2):
        a0 = ring_start[i]
        a1 = ring_start[i + 1]
        u = (i + 1.5) / N
        for j in range(S):
            jn = (j + 1) % S
            faces.append((a0 + j, a0 + jn, a1 + jn, a1 + j))
            sv = sin(TAU * (j + 0.5) / S)
            fm.append(body_material_index(u, sv))
    last = ring_start[-1]
    for j in range(S):
        faces.append((last + j, last + (j + 1) % S, nose_tip))
        fm.append(body_material_index(0.99, sin(TAU * (j + 0.5) / S)))
    body = L.add_mesh('WT_Bullet_WhaleBody', verts, faces, coll, mats=mats, face_mats=fm, parent=root_obj, smooth=True, recalc=True)
    body['part'] = 'whale_body'

    for side, sn in [(-1, 'L'), (1, 'R')]:
        curve_u = [0.055 + 0.425 * i / 28.0 for i in range(29)]
        b_pts = []
        for u in curve_u:
            th = -0.24 + 0.075 * sin(2.0 * pi * u + 0.55)
            ph = pi - asin(th) if side < 0 else TAU + asin(th)
            p, tx, ty, n = whale_frame(u, ph)
            b_pts.append(p + n * 0.0035)
        rr = [0.3 + 0.7 * (max(0.0, sin(pi * i / (len(curve_u) - 1))) ** 0.35) for i in range(len(curve_u))]
        L.sweep_tube('WT_Bullet_BellyLine_' + sn, b_pts, 0.0044, M['Foam'], coll, root_obj, radii=rr, sides=8)

        sw_pts = []
        for i in range(39):
            t = i / 38.0
            u = 0.27 + 0.29 * t
            delta = 1.13 + 0.15 * sin(2.0 * pi * t + 0.3)
            p, tx, ty, n = whale_frame(u, side_phi(delta, side))
            sw_pts.append(p + n * 0.004)
        rr = [0.25 + 0.75 * (max(0.0, sin(pi * i / 38.0)) ** 0.4) for i in range(39)]
        L.sweep_tube('WT_Bullet_CurrentLine_' + sn, sw_pts, 0.0056, M['Ice'], coll, root_obj, radii=rr, sides=8)

        ep, etx, ety, en = whale_frame(0.775, side_phi(0.40, side))
        eq = Vector((0, 0, 1)).rotation_difference(en)
        L.make_ico('WT_Bullet_Eye_' + sn, ep + en * 0.003, (0.020, 0.022, 0.010), M['EyeDark'], coll, root_obj, subdiv=2, flat=False, quat=eq)
        L.make_ico('WT_Bullet_EyeRim_' + sn, ep + en * 0.0005, (0.0255, 0.0285, 0.006), M['IceBlue'], coll, root_obj, subdiv=2, flat=False, quat=eq)
        L.make_ico('WT_Bullet_EyeHighlight_' + sn, ep + en * 0.011 + Vector((0.0045, 0.0, 0.0065)), (0.0053, 0.0060, 0.0038), M['EyeGlow'], coll, root_obj, subdiv=1, flat=False, quat=eq)

        mouth_anchors = []
        for u, delta in [(0.972, -0.045), (0.928, -0.15), (0.872, -0.25), (0.826, -0.30), (0.80, -0.27)]:
            mouth_anchors.append(body_surface_side(u, delta, side, 0.0045))
        mouth_pts = L.catmull(mouth_anchors, samples=8)
        rr = [0.35 + 0.65 * (max(0.0, sin(pi * i / (len(mouth_pts) - 1))) ** 0.3) for i in range(len(mouth_pts))]
        L.sweep_tube('WT_Bullet_Smile_' + sn, mouth_pts, 0.0046, M['EyeDark'], coll, root_obj, radii=rr, sides=8)
        L.make_ico('WT_Bullet_Cheek_' + sn, body_surface_side(0.728, -0.24, side, 0.0045), (0.008, 0.008, 0.003), M['IceBlue'], coll, root_obj, subdiv=2, flat=False, quat=Vector((0, 0, 1)).rotation_difference(whale_frame(0.728, side_phi(-0.24, side))[3]))

        decal_star('WT_Bullet_Star_Body_A_' + sn, 0.46, 0.52, side, 0.036, M['Foam'], coll, root_obj, off=0.0035, thick=0.006, rot=0.40)
        decal_star('WT_Bullet_Star_Body_B_' + sn, 0.625, 0.98, side, 0.022, M['Ice'], coll, root_obj, off=0.0035, thick=0.006, rot=0.25)
        decal_star('WT_Bullet_Star_Body_C_' + sn, 0.31, 0.82, side, 0.017, M['IceBlue'], coll, root_obj, off=0.0035, thick=0.005, rot=0.10)

        rflip = body_surface_side(0.59, -0.39, side, -0.005)
        tflip = Vector((rflip.x - 0.125, side * 0.205, rflip.z - 0.058))
        arch = Vector((0.0, side * 0.012, -0.022))
        fin3d('WT_Bullet_Flipper_' + sn, rflip, tflip, 0.086, 0.031, Vector((0.0, -1.0, 0.16)), M['WhaleDeep'], coll, root_obj,
              arch, hi_mat=M['AquaBlue'], hi_shift=0.12, hi_ratio=0.27, samples=8)

    L.make_leaf_xz('WT_Bullet_DorsalFin', (0.018, 0.145), (-0.095, 0.250), 0.088, -0.22, 0.030, M['WhaleDeep'], coll, root_obj,
                   origin=(0.0, 0.0, 0.0), y=0.0, bevel=0.007, samples=20)
    L.make_leaf_xz('WT_Bullet_DorsalFinInlay', (-0.005, 0.155), (-0.085, 0.242), 0.029, -0.20, 0.034, M['AquaBlue'], coll, root_obj,
                   origin=(0.0, 0.0, 0.0), y=0.0, bevel=0.004, samples=18)

    tail_pts = L.catmull([Vector((-0.135, 0, 0.003)), Vector((-0.185, 0, 0.014)), Vector((-0.235, 0, 0.028))], samples=7)
    tail_radii = [0.80 + 0.20 * sin(pi * i / (len(tail_pts) - 1)) for i in range(len(tail_pts))]
    L.sweep_tube('WT_Bullet_TailStem', tail_pts, 0.060, M['WhaleAzure'], coll, root_obj, radii=tail_radii, sides=14)
    for side, sn in [(-1, 'L'), (1, 'R')]:
        tr = Vector((-0.228, 0.0, 0.025))
        tt = Vector((-0.388, side * 0.165, 0.100))
        arch = Vector((-0.028, side * 0.022, 0.052))
        fin3d('WT_Bullet_TailFluke_' + sn, tr, tt, 0.105, 0.034, Vector((0.0, 0.0, 1.0)), M['WhaleDeep'], coll, root_obj,
              arch, hi_mat=M['AquaBlue'], hi_shift=0.13, hi_ratio=0.25, samples=9)

    top_u = 0.76
    top_pt = whale_point(top_u, pi / 2.0)
    L.make_ico('WT_Bullet_Blowhole', top_pt + Vector((0, 0, 0.004)), (0.016, 0.011, 0.006), M['EyeDark'], coll, root_obj, subdiv=2, flat=False)
    cx = XTAIL + XLEN * top_u
    top_z = top_pt.z
    L.make_teardrop('WT_Bullet_Spout_Center', (cx, 0.0, top_z + 0.018), (0.05, 0.0, 1.0), 0.090, 0.021, M['Pearl'], coll, root_obj, rings=11, sides=14)
    L.make_teardrop('WT_Bullet_Spout_Left', (cx - 0.022, 0.008, top_z + 0.014), (-0.42, 0.10, 0.90), 0.060, 0.016, M['Ice'], coll, root_obj, rings=10, sides=14)
    L.make_teardrop('WT_Bullet_Spout_Right', (cx + 0.026, -0.006, top_z + 0.015), (0.46, -0.05, 0.89), 0.058, 0.014, M['IceBlue'], coll, root_obj, rings=10, sides=14)
    for k, anchors in enumerate([
        [(cx - 0.004, 0.0, top_z + 0.004), (cx - 0.018, 0.005, top_z + 0.045), (cx - 0.035, 0.008, top_z + 0.070)],
        [(cx + 0.004, 0.0, top_z + 0.004), (cx + 0.022, -0.004, top_z + 0.045), (cx + 0.040, -0.006, top_z + 0.070)],
    ]):
        pts = L.catmull([Vector(p) for p in anchors], samples=7)
        rr = [0.35 + 0.65 * (max(0.0, sin(pi * i / (len(pts) - 1))) ** 0.5) for i in range(len(pts))]
        L.sweep_tube('WT_Bullet_SpoutStream_%d' % k, pts, 0.0065, M['IceBlue'], coll, root_obj, radii=rr, sides=8)

    NT = 46
    NP = 64
    sv = []
    for i in range(NT):
        t = (i / NT) * 0.992
        for j in range(NP):
            sv.append(shell_point(t, TAU * j / NP))
    st = len(sv)
    sv.append(shell_point(1.0, 0.0))
    sf = []
    for i in range(NT - 1):
        for j in range(NP):
            jn = (j + 1) % NP
            sf.append((i * NP + j, i * NP + jn, (i + 1) * NP + jn, (i + 1) * NP + j))
    for j in range(NP):
        sf.append(((NT - 1) * NP + j, (NT - 1) * NP + (j + 1) % NP, st))
    shell = L.add_mesh('WT_Bullet_WaterShell', sv, sf, coll, mat=M['WaterGlass'], parent=root_obj, smooth=True, recalc=True)
    shell['part'] = 'water_shell'

    for k, (a0, a1, mx, mz, mat_rim, rad) in enumerate([
        (radians(52), radians(128), -0.035, 0.020, M['WaterRim'], 0.012),
        (radians(236), radians(308), -0.028, -0.024, M['WaterRim'], 0.0105),
    ]):
        pts = []
        rr = []
        for i in range(48):
            s = i / 47.0
            a = a0 + (a1 - a0) * s
            p = shell_point(0.0, a, 0.004)
            p = p + Vector((mx * sin(pi * s) + 0.012 * sin(3.0 * a + 0.4) * sin(pi * s),
                            0.0,
                            mz * sin(pi * s) + 0.006 * sin(2.0 * a + 0.2) * sin(pi * s)))
            pts.append(p)
            rr.append(0.20 + 0.80 * (max(0.0, sin(pi * s)) ** 0.35))
        L.sweep_tube('WT_Bullet_ShellRimArc_%d' % k, pts, rad, mat_rim, coll, root_obj, radii=rr, sides=10)
        hl = []
        for i in range(10, 36):
            s = i / 47.0
            a = a0 + (a1 - a0) * s
            p = shell_point(0.0, a, 0.014)
            p = p + Vector((mx * sin(pi * s) + 0.012 * sin(3.0 * a + 0.4) * sin(pi * s),
                            0.0,
                            mz * sin(pi * s) + 0.006 * sin(2.0 * a + 0.2) * sin(pi * s)))
            hl.append(p)
        rh = [0.25 + 0.75 * (max(0.0, sin(pi * i / (len(hl) - 1))) ** 0.35) for i in range(len(hl))]
        L.sweep_tube('WT_Bullet_ShellRimGlint_%d' % k, hl, 0.0046, M['Foam'], coll, root_obj, radii=rh, sides=8)

    for k, (t0, t1, phi0, wob, mat_tube, rad) in enumerate([
        (0.34, 0.945, pi / 2.0 + 0.045, 0.16, M['Foam'], 0.0088),
        (0.43, 0.905, -pi / 2.0 - 0.06, 0.14, M['IceBlue'], 0.0072),
    ]):
        pts = []
        for i in range(74):
            s = i / 73.0
            t = t0 + (t1 - t0) * s
            phi = phi0 + wob * sin(2.0 * pi * s + 0.35)
            pts.append(shell_point(t, phi, 0.0065))
        rr = L.make_widths(len(pts), [(0.0, .18), (.3, .92), (.7, 1.0), (1.0, .15)])
        L.sweep_tube('WT_Bullet_ShellCrest_%d' % k, pts, rad, mat_tube, coll, root_obj, radii=rr, sides=8)

    water_n = Vector((0.0, -1.0, 0.22))
    ribbons = [
        ('WT_Bullet_Wake_Core', [(-.085, 0.0, .018), (-.225, .02, .068), (-.40, -.012, .082), (-.575, .02, .038), (-.75, -.005, .050), (-.90, .015, .028), (-.985, .015, .062)],
         [(0, .085), (.16, .160), (.36, .168), (.58, .118), (.78, .070), (.93, .034), (1, .003)], .046, M['AquaBlue'], M['Foam'], .20, .22),
        ('WT_Bullet_Wake_UpperCrest', [(-.06, .012, .115), (-.15, .01, .205), (-.275, 0.0, .285), (-.405, .012, .302), (-.52, .02, .255), (-.60, .02, .195)],
         [(0, .040), (.2, .095), (.42, .118), (.66, .082), (.86, .036), (1, .003)], .040, M['Azure'], M['Foam'], -.20, .23),
        ('WT_Bullet_Wake_TopWhisker', [(-.035, .01, .145), (-.075, 0.0, .265), (-.165, -.01, .345), (-.285, -.01, .375), (-.385, 0.0, .335), (-.445, 0.0, .265)],
         [(0, .018), (.25, .045), (.52, .054), (.78, .035), (1, .0025)], .024, M['Ice'], M['Foam'], .10, .30),
        ('WT_Bullet_Wake_LowerSweep', [(-.08, .005, -.06), (-.22, 0.0, -.14), (-.385, .018, -.175), (-.54, 0.0, -.14), (-.675, 0.0, -.08), (-.78, 0.0, -.018)],
         [(0, .045), (.2, .105), (.45, .125), (.7, .085), (.88, .040), (1, .003)], .040, M['CobaltLight'], M['Pearl'], .20, .23),
        ('WT_Bullet_Wake_UnderWhisker', [(-.06, 0.0, -.035), (-.165, 0.0, -.19), (-.30, 0.0, -.275), (-.43, 0.0, -.275), (-.54, 0.0, -.22), (-.61, 0.0, -.15)],
         [(0, .022), (.25, .054), (.5, .068), (.78, .044), (1, .0025)], .028, M['AquaBlue'], M['Foam'], -.14, .24),
        ('WT_Bullet_Wake_BackWispA', [(-.28, .04, .07), (-.44, .06, .17), (-.61, .04, .175), (-.77, .02, .115), (-.89, .015, .13), (-.965, .01, .098)],
         [(0, .022), (.25, .052), (.55, .05), (.8, .028), (1, .002)], .022, M['WaterGlass'], M['Foam'], .12, .36),
        ('WT_Bullet_Wake_BackWispB', [(-.32, -.03, -.09), (-.48, -.05, -.10), (-.65, -.04, -.055), (-.80, -.02, -.02), (-.91, 0.0, -.045)],
         [(0, .020), (.25, .043), (.55, .042), (.8, .024), (1, .002)], .020, M['WaterGlass'], M['Foam'], -.12, .38),
        ('WT_Bullet_Wake_FoamFilament', [(-.18, 0.0, .098), (-.34, 0.0, .136), (-.51, 0.0, .102), (-.67, 0.0, .076), (-.81, 0.0, .070)],
         [(0, .008), (.25, .022), (.55, .023), (.82, .012), (1, .002)], .012, M['Foam'], None, 0.0, 0.3),
    ]
    for nm, anchors, wkeys, th, mat, hi_mat, shift, ratio in ribbons:
        cs = [Vector(p) for p in anchors]
        centers = L.catmull(cs, samples=11)
        widths = L.make_widths(len(centers), wkeys)
        L.ribbon_sweep(nm, centers, widths, th, water_n, mat, coll, root_obj, sides=10)
        if hi_mat is not None:
            L.add_ribbon_highlight(nm + '_Glint', centers, widths, th, water_n, hi_mat, coll, root_obj,
                                   shift=shift, width_ratio=ratio, thick=0.012, lift=0.004, t_range=(.04, .95), sides=8)

    drops = [
        ((-.425, -.06, .365), (-.55, .10, .82), .050, .018, 'Ice'),
        ((-.57, -.02, .295), (-.72, -.06, .55), .036, .012, 'AquaBlue'),
        ((-.84, .0, .205), (-.86, .0, .48), .034, .011, 'IceBlue'),
        ((-.665, -.05, -.195), (-.78, -.10, -.42), .042, .015, 'AquaBlue'),
        ((-.555, .055, -.265), (-.55, .18, -.68), .036, .012, 'Sparkle'),
        ((-.285, -.10, .405), (-.28, -.10, .9), .036, .012, 'Pearl'),
        ((-1.005, .0, .060), (-.90, .0, .25), .032, .010, 'Ice'),
        ((-.48, -.115, .040), (-.85, -.06, .02), .030, .010, 'Sparkle'),
        ((-.245, -.10, .268), (-.3, -.1, .82), .030, .010, 'Ice'),
        ((-.46, -.095, -.285), (-.5, -.08, -.7), .028, .010, 'IceBlue'),
        ((-.79, .055, .135), (-.83, .15, .35), .030, .010, 'Ice'),
        ((-.86, -.04, -.030), (-.93, -.08, -.22), .032, .011, 'AquaBlue'),
        ((-.35, .07, .075), (.05, .5, .78), .030, .010, 'Pearl'),
        ((-.94, -.03, .115), (-.92, -.02, .35), .026, .009, 'IceBlue'),
    ]
    for i, (pos, dr, ln, rad, mk) in enumerate(drops):
        L.make_teardrop('WT_Bullet_Drop_%02d' % i, pos, dr, ln, rad, M[mk], coll, root_obj, rings=9, sides=12)

    for i, (x, y, z, rr) in enumerate([(-.185, .04, .305, .019), (-.315, .065, -.275, .016), (-.555, .075, .225, .013), (-.235, .0, -.277, .014), (-.008, .0, .252, .012)]):
        L.make_ico('WT_Bullet_Bubble_%02d' % i, (x, y, z), (rr, rr, rr), M['WaterRim'] if i % 2 else M['Sparkle'], coll, root_obj, subdiv=2, flat=False)
        L.make_ico('WT_Bullet_BubbleGlint_%02d' % i, (x - rr * .3, y - rr * .78, z + rr * .32), (rr * .24, rr * .22, rr * .20), M['Foam'], coll, root_obj, subdiv=1, flat=False)

    sparkles = [
        ((-.565, 0.0, .275), .058, radians(14)),
        ((-.315, 0.0, .438), .035, radians(-8)),
        ((-.515, 0.0, -.292), .038, radians(24)),
        ((-.925, 0.0, .158), .028, radians(-10)),
        ((-.79, 0.0, -.132), .022, radians(10)),
        ((-.385, 0.0, .365), .024, radians(-16)),
    ]
    for i, (pos, R, rot) in enumerate(sparkles):
        L.make_star_xz('WT_Bullet_Sparkle_%02d_Outer' % i, pos, R, rot, .022, M['Sparkle'], coll, root_obj, inner=.20, bevel=.0025)
        L.make_star_xz('WT_Bullet_Sparkle_%02d_Core' % i, pos, R * .54, rot, .030, M['Foam'], coll, root_obj, inner=.16, bevel=.0015)

    return {'whale_x': (-.155, .305), 'shell_x': (-.132, .390), 'wake_end_x': -0.945}
