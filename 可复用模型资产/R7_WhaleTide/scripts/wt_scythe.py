from mathutils import Vector
from math import pi, sin, cos, radians
import wt_lib as L

TAU = 2.0 * pi


def build_scythe(coll, root, M):
    H = Vector((0.10, 0.0, 1.96))
    D = Vector((0.27, 0.0, 0.963)).normalized()
    length = 1.78
    B = H - D * length
    U = Vector((-D.z, 0.0, D.x)).normalized()
    Vv = Vector((0.0, 1.0, 0.0))
    rkeys = [(0.0, 0.86), (0.15, 1.0), (0.48, 0.93), (0.82, 1.04), (1.0, 0.94)]
    shaft_r = 0.052

    def h(x, z, y=0.0):
        return Vector((H.x + x, y, H.z + z))

    def hp(x, z, y=0.0):
        return (H.x + x, y, H.z + z)

    def shaft_radius(d):
        return shaft_r * L.profile(max(0.0, min(1.0, d / length)), rkeys)

    def axis_point(d):
        return B + D * d

    def hub_ribbon(name, anchors_xz, wkeys, thickness, y, mat, hi_mat=None, hi_ratio=0.26, hi_shift=0.0, samples=10, sides=10):
        ctr = [h(p[0], p[1], y) for p in anchors_xz]
        centers = L.catmull(ctr, samples=samples)
        widths = L.make_widths(len(centers), wkeys)
        norm = Vector((0.0, -1.0, 0.20))
        ob, frames = L.ribbon_sweep(name, centers, widths, thickness, norm, mat, coll, root, sides=sides)
        if hi_mat is not None:
            L.add_ribbon_highlight(name + '_Rim', centers, widths, thickness, norm, hi_mat, coll, root,
                                   shift=hi_shift, width_ratio=hi_ratio, thick=0.011, lift=0.0035,
                                   t_range=(0.05, 0.95), sides=sides)
        return centers, widths

    outer = L.bezier_chain([
        (Vector((-.04, .20)), Vector((-.10, .41)), Vector((-.25, .49)), Vector((-.43, .45))),
        (Vector((-.43, .45)), Vector((-.62, .42)), Vector((-.80, .28)), Vector((-.87, .03))),
        (Vector((-.87, .03)), Vector((-.89, -.15)), Vector((-.89, -.31)), Vector((-.89, -.45))),
    ], n=28)
    inner = L.bezier_chain([
        (Vector((-.04, .20)), Vector((-.10, .10)), Vector((-.18, .09)), Vector((-.30, .09))),
        (Vector((-.30, .09)), Vector((-.43, .09)), Vector((-.54, .07)), Vector((-.63, .01))),
        (Vector((-.63, .01)), Vector((-.75, -.08)), Vector((-.83, -.24)), Vector((-.89, -.45))),
    ], n=28)
    silhouette = list(outer) + list(reversed(inner[1:-1]))
    blade_origin = (H.x, 0.0, H.z)
    blade = L.extrude_xz('WT_Scythe_Blade_Core', [(p.x, p.y) for p in silhouette], 0.130, M['Abyss'], coll, root,
                         origin=blade_origin, y=0.0, bevel=0.024, segments=3, angle=32.0)
    blade['part'] = 'main_blade'

    n_in = len(inner)
    centroid = Vector((-.45, .10))
    dirs = []
    chord = []
    for i, p in enumerate(inner):
        vec = outer[i] - p
        ln = vec.length
        if ln < 1e-8:
            vec = Vector((0.0, 1.0))
        dirs.append(vec.normalized())
        chord.append(ln)
    c1 = [0.0005 + 0.16 * chord[i] for i in range(n_in)]
    c2 = [0.0010 + 0.39 * chord[i] for i in range(n_in)]
    c3 = [0.0015 + 0.53 * chord[i] for i in range(n_in)]

    def offset_path(widths):
        return [inner[i] + dirs[i] * widths[i] for i in range(n_in)]

    def band(pa, pb):
        pts = [(p.x, p.y) for p in pa] + [(p.x, p.y) for p in reversed(pb[1:-1])]
        return pts

    o1 = offset_path(c1)
    o2 = offset_path(c2)
    o3 = offset_path(c3)
    e0 = [0.0055 * (max(0.0, sin(pi * i / (n_in - 1))) ** 0.35) for i in range(n_in)]
    o0 = [inner[i] - dirs[i] * e0[i] for i in range(n_in)]
    L.band_solid_xz('WT_Scythe_Blade_FrostEdge', o0, o1, 0.144, M['Ice'], coll, root, origin=blade_origin, y=0.0)
    L.band_solid_xz('WT_Scythe_Blade_Glacier', o1, o2, 0.150, M['AquaBlue'], coll, root, origin=blade_origin, y=0.0)
    L.band_solid_xz('WT_Scythe_Blade_Current', o2, o3, 0.156, M['CobaltLight'], coll, root, origin=blade_origin, y=0.0)

    L.make_star_xz('WT_Scythe_Star_A_Gold', hp(-.30, .30), 0.076, radians(12), 0.164, M['Gold'], coll, root, inner=0.20, bevel=0.003)
    L.make_star_xz('WT_Scythe_Star_A_Pearl', hp(-.30, .30), 0.047, radians(12), 0.171, M['Pearl'], coll, root, inner=0.18, bevel=0.002)
    L.make_star_xz('WT_Scythe_Star_B_Gold', hp(-.585, .245), 0.052, radians(28), 0.164, M['Gold'], coll, root, inner=0.20, bevel=0.003)
    L.make_star_xz('WT_Scythe_Star_B_Ice', hp(-.585, .245), 0.032, radians(28), 0.171, M['Ice'], coll, root, inner=0.20, bevel=0.002)
    L.make_star_xz('WT_Scythe_Star_C', hp(-.69, .005), 0.028, radians(-12), 0.164, M['Pearl'], coll, root, inner=0.20, bevel=0.002)

    crest_anchors = [h(-.04, .215), h(-.115, .315), h(-.225, .405), h(-.35, .458), h(-.455, .435), h(-.525, .355), h(-.545, .285)]
    crest_centers = L.catmull(crest_anchors, samples=9)
    crest_w = L.make_widths(len(crest_centers), [(0.0, .006), (0.18, .040), (0.4, .062), (0.64, .052), (0.86, .026), (1.0, .004)])
    crest_n = Vector((0.0, -1.0, 0.15))
    crest, _ = L.ribbon_sweep('WT_Scythe_Blade_FoamCrest', crest_centers, crest_w, 0.164, crest_n, M['Pearl'], coll, root, sides=10)
    L.add_ribbon_highlight('WT_Scythe_Blade_FoamCrest_Glint', crest_centers, crest_w, 0.164, crest_n, M['IceBlue'], coll, root,
                           shift=0.18, width_ratio=0.27, thick=0.01, lift=0.004, t_range=(0.08, 0.92))
    for i, (x, z, rr) in enumerate([(-.105, .30, .025), (-.18, .39, .019), (-.265, .475, .015), (-.435, .45, .013)]):
        L.make_ico('WT_Scythe_FoamPearl_%02d' % i, h(x, z), (rr, .061, rr), M['Pearl'], coll, root, subdiv=2, flat=False)

    fin_main = L.make_leaf_xz('WT_Scythe_CrownFin_Main', (H.x - .01, H.z + .075), (H.x + .275, H.z + .585), .26, .17, .072, M['Abyss'], coll, root,
                              origin=blade_origin, y=.055, bevel=.021, samples=24)
    fin_second = L.make_leaf_xz('WT_Scythe_CrownFin_Lobe', (H.x - .015, H.z + .08), (H.x - .15, H.z + .38), .14, -.27, .064, M['Abyss'], coll, root,
                                origin=blade_origin, y=.048, bevel=.018, samples=22)
    L.make_leaf_xz('WT_Scythe_CrownFin_MainInlay', (H.x + .01, H.z + .11), (H.x + .242, H.z + .535), .074, .15, .02, M['CobaltLight'], coll, root,
                   origin=blade_origin, y=.006, bevel=.006, samples=20)
    L.make_leaf_xz('WT_Scythe_CrownFin_LobeInlay', (H.x - .018, H.z + .12), (H.x - .126, H.z + .345), .043, -.23, .02, M['Azure'], coll, root,
                   origin=blade_origin, y=.006, bevel=.005, samples=18)
    L.make_leaf_xz('WT_Scythe_CrownFin_MainGlint', (H.x + .075, H.z + .24), (H.x + .23, H.z + .495), .015, .14, .026, M['Pearl'], coll, root,
                   origin=blade_origin, y=.006, bevel=.003, samples=18)
    fin_main['part'] = 'crown_fin'

    hub_ribbon('WT_Scythe_Bow_Left', [(-.018, .018), (-.10, .085), (-.25, .155), (-.43, .185), (-.495, .15), (-.44, .06), (-.28, -.01), (-.11, -.032), (-.02, .0)],
               [(0.0, .03), (.15, .09), (.45, .137), (.72, .112), (1.0, .025)], .062, 0.0, M['Abyss'], M['CobaltLight'], hi_ratio=.25, hi_shift=.0, samples=10, sides=10)
    hub_ribbon('WT_Scythe_Bow_Left_Trim', [(-.018, .03), (-.11, .105), (-.26, .18), (-.43, .205), (-.495, .17), (-.455, .085), (-.31, .005), (-.14, -.02)],
               [(0.0, .008), (.25, .016), (.7, .012), (1.0, .002)], .066, 0.0, M['Gold'], None, samples=10, sides=8)
    hub_ribbon('WT_Scythe_Bow_Right', [(.015, .018), (.10, .105), (.23, .215), (.38, .305), (.485, .33), (.49, .235), (.37, .105), (.19, -.005), (.025, -.01)],
               [(0.0, .03), (.2, .105), (.5, .153), (.8, .097), (1.0, .022)], .058, 0.0, M['Abyss'], M['CobaltLight'], hi_ratio=.25, hi_shift=.0, samples=10, sides=10)
    hub_ribbon('WT_Scythe_Bow_Right_Trim', [(.015, .03), (.10, .12), (.225, .233), (.38, .325), (.495, .35), (.51, .25), (.39, .12), (.205, .005), (.035, 0.0)],
               [(0.0, .008), (.25, .017), (.55, .016), (.8, .012), (1.0, .002)], .062, 0.0, M['Gold'], None, samples=10, sides=8)

    hub_ribbon('WT_Scythe_Ruffle_Left', [(-.005, -.012), (-.105, -.055), (-.225, -.135), (-.30, -.215), (-.265, -.285), (-.16, -.26), (-.06, -.16), (-.012, -.06)],
               [(0.0, .026), (.25, .08), (.5, .12), (.78, .08), (1.0, .02)], .036, -.048, M['Pearl'], M['IceBlue'], hi_ratio=.26, hi_shift=.12, samples=10, sides=10)
    hub_ribbon('WT_Scythe_Ruffle_Right', [(0.005, -.012), (.10, -.055), (.20, -.135), (.268, -.225), (.252, -.30), (.16, -.31), (.075, -.25), (.012, -.10)],
               [(0.0, .026), (.25, .08), (.5, .12), (.78, .08), (1.0, .02)], .036, -.048, M['Pearl'], M['IceBlue'], hi_ratio=.26, hi_shift=.12, samples=10, sides=10)
    hub_ribbon('WT_Scythe_Ruffle_UnderLeft', [(-.01, -.035), (-.12, -.09), (-.25, -.185), (-.33, -.27), (-.30, -.335), (-.21, -.31), (-.10, -.22), (-.02, -.11)],
               [(0.0, .02), (.3, .06), (.6, .085), (.82, .055), (1.0, .012)], .028, -.018, M['PearlBlue'], None, samples=10, sides=8)
    hub_ribbon('WT_Scythe_Ruffle_UnderRight', [(0.01, -.035), (.12, -.085), (.22, -.17), (.29, -.255), (.29, -.325), (.20, -.33), (.095, -.255), (.02, -.13)],
               [(0.0, .02), (.3, .06), (.6, .085), (.82, .055), (1.0, .012)], .028, -.018, M['PearlBlue'], None, samples=10, sides=8)

    tail_n = Vector((0.0, -1.0, 0.08))
    left_tail_ctr = L.catmull([h(-.045, -.055, -.045), h(-.085, -.18, -.06), h(-.128, -.33, -.052), h(-.148, -.46, -.04), h(-.16, -.585, -.055)], samples=10)
    left_tail_w = L.make_widths(len(left_tail_ctr), [(0.0, .055), (.2, .095), (.48, .108), (.78, .072), (1.0, .012)])
    L.ribbon_sweep('WT_Scythe_Tail_Left', left_tail_ctr, left_tail_w, .03, tail_n, M['Pearl'], coll, root, sides=10)
    L.add_ribbon_highlight('WT_Scythe_Tail_Left_Glint', left_tail_ctr, left_tail_w, .03, tail_n, M['IceBlue'], coll, root, shift=.16, width_ratio=.27, thick=.009, lift=.0035, t_range=(.07, .93))
    right_tail_ctr = L.catmull([h(.04, -.05, -.045), h(.068, -.17, -.062), h(.108, -.31, -.048), h(.162, -.47, -.035), h(.20, -.61, -.056)], samples=10)
    right_tail_w = L.make_widths(len(right_tail_ctr), [(0.0, .055), (.2, .095), (.48, .10), (.78, .066), (1.0, .012)])
    L.ribbon_sweep('WT_Scythe_Tail_Right', right_tail_ctr, right_tail_w, .03, tail_n, M['Pearl'], coll, root, sides=10)
    L.add_ribbon_highlight('WT_Scythe_Tail_Right_Glint', right_tail_ctr, right_tail_w, .03, tail_n, M['IceBlue'], coll, root, shift=-.16, width_ratio=.27, thick=.009, lift=.0035, t_range=(.07, .93))
    L.make_star_xz('WT_Scythe_TailStar_Right_Gold', hp(.19, -.55), .049, radians(20), .035, M['Gold'], coll, root, inner=.23, bevel=.003, y=-.072)
    L.make_star_xz('WT_Scythe_TailStar_Right_Pearl', hp(.19, -.55), .030, radians(20), .042, M['Pearl'], coll, root, inner=.22, bevel=.002, y=-.072)
    L.make_star_xz('WT_Scythe_TailStar_Left_Gold', hp(-.151, -.555), .03, radians(-14), .033, M['Gold'], coll, root, inner=.23, bevel=.002, y=-.067)
    L.make_star_xz('WT_Scythe_TailStar_Left_Crystal', hp(-.151, -.555), .018, radians(-14), .039, M['Ice'], coll, root, inner=.22, bevel=.0015, y=-.067)

    L.make_ico('WT_Scythe_Bow_Knot', h(0.0, -.005, -.012), (.066, .074, .06), M['Abyss'], coll, root, subdiv=2, flat=False)

    for side, yy in [('Front', -.068), ('Back', .068)]:
        L.make_torus('WT_Scythe_GemBezel_' + side, h(0, 0, 0), (0, 1, 0), .14, .018, M['Gold'], coll, root, segments=48, sides=10)
        L.make_torus('WT_Scythe_GemInner_' + side, h(0, 0, yy), (0, 1, 0), .121, .015, M['Pearl'], coll, root, segments=40, sides=10)
    L.make_ico('WT_Scythe_Gem_Core', h(0, 0, 0), (.108, .09, .108), M['Gem'], coll, root, subdiv=2, flat=True)
    for side, yy in [('Front', -.086), ('Back', .086)]:
        for i in range(8):
            a = radians(22.5 + i * 45.0)
            c = h(cos(a) * .141, sin(a) * .141, yy)
            L.make_ico('WT_Scythe_GemStud_%s_%02d' % (side, i), c, (.009, .0075, .009), M['Gold'], coll, root, subdiv=1, flat=True)
    L.make_star_xz('WT_Scythe_GemGlint_Front', hp(-.032, .034), .030, radians(10), .010, M['Foam'], coll, root, inner=.12, bevel=.001, y=-.089)
    L.make_star_xz('WT_Scythe_GemGlint_Back', hp(-.032, .034), .030, radians(10), .010, M['Foam'], coll, root, inner=.12, bevel=.001, y=.089)

    shaft_pts = [axis_point(length * i / 44.0) for i in range(45)]
    shaft_radii = [L.profile(i / 44.0, rkeys) for i in range(45)]
    L.sweep_tube('WT_Scythe_Shaft', shaft_pts, shaft_r, M['Abyss'], coll, root, radii=shaft_radii, sides=18)
    spin_pts = []
    for i in range(160):
        t = i / 159.0
        dd = .46 + (length - .50) * t
        th = .6 + TAU * 6.2 * t
        radial = U * cos(th) + Vv * sin(th)
        spin_pts.append(axis_point(dd) + radial * (shaft_radius(dd) + .004))
    L.sweep_tube('WT_Scythe_Shaft_AquaFilament', spin_pts, .0062, M['CobaltLight'], coll, root, sides=6)
    for nm, dd, rr, tt in [('Top', length - .12, .063, .016), ('UnderBow', length - .265, .064, .014), ('LowTop', .43, .06, .012), ('LowBottom', .205, .065, .014)]:
        L.make_torus('WT_Scythe_ShaftRing_' + nm, axis_point(dd), D, rr, tt, M['Gold'], coll, root, segments=36, sides=10)

    def helix_wrap(name, d0, span, turns, phase, width, mat, glint):
        n = 110
        centers = []
        normals = []
        for i in range(n):
            t = i / (n - 1)
            dd = d0 + span * t
            th = phase + TAU * turns * t
            radial = U * cos(th) + Vv * sin(th)
            centers.append(axis_point(dd) + radial * (shaft_radius(dd) + .010))
            normals.append(radial)
        widths = [width * (0.92 + 0.08 * sin(pi * i / (n - 1))) for i in range(n)]
        th = .018
        L.ribbon_sweep(name, centers, widths, th, normals, mat, coll, root, sides=8)
        L.add_ribbon_highlight(name + '_Glint', centers, widths, th, normals, glint, coll, root, shift=0.0, width_ratio=.09, thick=.008, lift=.003, t_range=(.04, .96), sides=8)
        return centers

    helix_wrap('WT_Scythe_RibbonWrap_Top', length - .335, .19, 2.15, .4, .086, M['Pearl'], M['IceBlue'])
    helix_wrap('WT_Scythe_RibbonWrap_Mid', .80, .20, 2.25, 1.3, .084, M['Pearl'], M['IceBlue'])
    helix_wrap('WT_Scythe_RibbonWrap_Low', .215, .205, 2.25, 2.0, .092, M['Pearl'], M['IceBlue'])

    def tied_bow(name, dd, scale, yoff=-.072, t=0.0):
        P = axis_point(dd)
        base = Vector((P.x, 0.0, P.z))
        left = [(-.01, .0), (-.075, .032), (-.175, .07), (-.215, .038), (-.155, -.025), (-.04, -.018)]
        right = [(.01, .0), (.075, .035), (.155, .08), (.208, .06), (.175, .0), (.06, -.015)]
        wk = [(0.0, .012 * scale), (.25, .052 * scale), (.55, .076 * scale), (.82, .052 * scale), (1.0, .012 * scale)]
        for side, anchors in [('L', left), ('R', right)]:
            cs = L.catmull([Vector((base.x + x * scale, yoff, base.z + z * scale)) for x, z in anchors], samples=9)
            ws = L.make_widths(len(cs), wk)
            th = max(.014, .026 * scale)
            L.ribbon_sweep(name + '_' + side, cs, ws, th, Vector((0, -1, .08)), M['Pearl'], coll, root, sides=8)
            L.add_ribbon_highlight(name + '_' + side + '_Glint', cs, ws, th, Vector((0, -1, .08)), M['IceBlue'], coll, root,
                                   shift=.14, width_ratio=.28, thick=.008, lift=.003, t_range=(.08, .92), sides=8)
        L.make_ico(name + '_Knot', (base.x, yoff - .018, base.z), (.032 * scale, .024 * scale, .033 * scale), M['Pearl'], coll, root, subdiv=2)
        L.make_ico(name + '_Pearl', (base.x, yoff - .045, base.z), (.017 * scale, .012 * scale, .017 * scale), M['IceBlue'], coll, root, subdiv=2)
        L.make_torus(name + '_KnotRing', (base.x, yoff - .038, base.z), (0, 1, 0), .024 * scale, .007 * scale, M['Gold'], coll, root, segments=24, sides=8)

    tied_bow('WT_Scythe_ShaftBow_Top', length - .235, .66, yoff=-.068, t=0.0)
    tied_bow('WT_Scythe_ShaftBow_Mid', .895, .52, yoff=-.064, t=0.0)
    tied_bow('WT_Scythe_ShaftBow_Low', .312, 1.23, yoff=-.078, t=0.0)

    chain = L.catmull([h(.285, -.065, -.035), h(.28, -.15, -.052), h(.265, -.26, -.058), h(.25, -.36, -.062), h(.245, -.405, -.066)], samples=9)
    L.sweep_tube('WT_Scythe_Charm_Chain', chain, .0048, M['Gold'], coll, root, sides=6)
    for i, t in enumerate([0.08, 0.22, 0.36, 0.5, 0.64, 0.78]):
        idx = int(t * (len(chain) - 1))
        rr = .009 if i % 2 == 0 else .0065
        L.make_ico('WT_Scythe_Charm_Bead_%02d' % i, chain[idx], (rr, rr, rr), M['Gold'] if i % 2 else M['Pearl'], coll, root, subdiv=1)
    L.make_ico('WT_Scythe_Charm_GemCap', h(.243, -.395, -.066), (.027, .021, .026), M['Gold'], coll, root, subdiv=2)
    L.make_teardrop('WT_Scythe_Charm_Gem', h(.243, -.404, -.066), (0.0, 0.0, -1.0), .078, .034, M['Gem'], coll, root, rings=9, sides=14)
    L.make_ico('WT_Scythe_Charm_TailCap', h(.243, -.444, -.066), (.019, .016, .016), M['Pearl'], coll, root, subdiv=2)
    L.make_leaf_xz('WT_Scythe_Charm_Fluke_L', (H.x + .243, H.z - .452), (H.x + .168, H.z - .565), .072, -.22, .03, M['Abyss'], coll, root,
                   origin=blade_origin, y=-.06, bevel=.008, samples=16)
    L.make_leaf_xz('WT_Scythe_Charm_Fluke_R', (H.x + .243, H.z - .452), (H.x + .32, H.z - .55), .065, .22, .03, M['Abyss'], coll, root,
                   origin=blade_origin, y=-.06, bevel=.008, samples=16)
    L.make_leaf_xz('WT_Scythe_Charm_FlukeInlay', (H.x + .243, H.z - .468), (H.x + .182, H.z - .542), .022, -.18, .035, M['CobaltLight'], coll, root,
                   origin=blade_origin, y=-.06, bevel=.004, samples=14)

    Q = B - D * .022
    for nm, dd, rr, tt in [('AtBase', .045, .059, .014), ('AtFinial', -.012, .067, .016)]:
        L.make_torus('WT_Scythe_FinialRing_' + nm, axis_point(dd), D, rr, tt, M['Gold'], coll, root, segments=36, sides=10)
    L.make_ico('WT_Scythe_FinialGemBezel', (B.x, -.05, B.z + .055), (.050, .022, .060), M['Gold'], coll, root, subdiv=2, flat=True)
    L.make_ico('WT_Scythe_FinialGem', (B.x, -.062, B.z + .055), (.037, .022, .046), M['Gem'], coll, root, subdiv=2, flat=True)
    L.make_star_xz('WT_Scythe_FinialGemGlint', (B.x - .009, B.z + .07), .018, radians(10), .008, M['Foam'], coll, root, inner=.15, bevel=.001, y=-.084)
    root_xz = (B.x, B.z)
    for side, tx, tz, width, bend in [('L', -.245, -.238, .205, .22), ('R', .195, -.205, .176, -.22)]:
        L.make_leaf_xz('WT_Scythe_Fluke_' + side, root_xz, (B.x + tx, B.z + tz), width, bend, .084, M['Abyss'], coll, root,
                       origin=(0.0, 0.0, 0.0), y=0.0, bevel=.021, samples=26)
        rl = Vector(root_xz).lerp(Vector((B.x + tx, B.z + tz)), 0.22)
        tl = Vector(root_xz).lerp(Vector((B.x + tx, B.z + tz)), 0.83)
        L.make_leaf_xz('WT_Scythe_FlukeInlay_' + side, (rl.x, rl.y), (tl.x, tl.y), width * .37, bend * .82, .093, M['CobaltLight'], coll, root,
                       origin=(0.0, 0.0, 0.0), y=0.0, bevel=.008, samples=22)
        rl2 = Vector(root_xz).lerp(Vector((B.x + tx, B.z + tz)), 0.35)
        tl2 = Vector(root_xz).lerp(Vector((B.x + tx, B.z + tz)), 0.75)
        L.make_leaf_xz('WT_Scythe_FlukeGlint_' + side, (rl2.x, rl2.y), (tl2.x, tl2.y), width * .055, bend * .82, .099, M['Ice'], coll, root,
                       origin=(0.0, 0.0, 0.0), y=0.0, bevel=.003, samples=18)

    return {'hub': H, 'base': B, 'direction': D, 'shaft_length': length}
