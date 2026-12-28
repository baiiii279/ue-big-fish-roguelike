import bpy
import bmesh
import math
from mathutils import Vector, Quaternion, Matrix
from math import pi, sin, cos, sqrt, radians

TAU = 2.0 * pi


def V(x):
    return Vector(x)


def s2l(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(h, alpha=1.0):
    h = h.lstrip('#')
    return (s2l(int(h[0:2], 16) / 255.0), s2l(int(h[2:4], 16) / 255.0), s2l(int(h[4:6], 16) / 255.0), alpha)


def make_material(name, color, metallic=0.0, roughness=0.35, coat=0.0, coat_roughness=0.08,
                  emission=None, emission_strength=0.0, alpha=1.0, transmission=0.0, ior=1.45,
                  sheen=0.0, specular=0.5, blend=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    rgba = hex_rgba(color, 1.0)
    ins = bsdf.inputs
    ins['Base Color'].default_value = rgba
    ins['Metallic'].default_value = metallic
    ins['Roughness'].default_value = roughness
    ins['IOR'].default_value = ior
    ins['Alpha'].default_value = alpha
    ins['Coat Weight'].default_value = coat
    ins['Coat Roughness'].default_value = coat_roughness
    ins['Transmission Weight'].default_value = transmission
    ins['Sheen Weight'].default_value = sheen
    ins['Specular IOR Level'].default_value = specular
    if emission:
        ins['Emission Color'].default_value = hex_rgba(emission, 1.0)
        ins['Emission Strength'].default_value = emission_strength
    if alpha < 1.0 or blend or transmission > 0.0:
        m.surface_render_method = 'BLENDED'
        try:
            m.blend_method = 'BLEND'
        except Exception:
            pass
        m.use_transparent_shadow = True
        m.show_transparent_back = True
    m.use_backface_culling = False
    m.diffuse_color = (rgba[0], rgba[1], rgba[2], alpha)
    return m


def get_collection(name, parent=None):
    c = bpy.data.collections.new(name)
    if parent:
        parent.children.link(c)
    else:
        bpy.context.scene.collection.children.link(c)
    return c


def add_empty(name, coll, parent=None, display_type='PLAIN_AXES', size=0.15):
    ob = bpy.data.objects.new(name, None)
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    ob.empty_display_type = display_type
    ob.empty_display_size = size
    return ob


def add_mesh(name, verts, faces, coll, mat=None, mats=None, face_mats=None, parent=None,
             smooth=False, recalc=True):
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    if mats:
        for m in mats:
            me.materials.append(m)
    elif mat is not None:
        me.materials.append(mat)
    if recalc:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    if face_mats and mats:
        for p, idx in zip(me.polygons, face_mats):
            p.material_index = idx
    me.update()
    return ob


def add_bevel(ob, width, segments=2, angle=35.0, weighted=True):
    if width <= 0.0:
        return ob
    for p in ob.data.polygons:
        p.use_smooth = True
    mod = ob.modifiers.new('SoftEdge_Bevel', 'BEVEL')
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = radians(angle)
    mod.use_clamp_overlap = True
    if weighted:
        wn = ob.modifiers.new('WeightedNormals', 'WEIGHTED_NORMAL')
        wn.keep_sharp = True
    return ob


def signed_area(points):
    a = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return 0.5 * a


def extrude_xz(name, points, thickness, mat, coll, parent, origin=(0.0, 0.0, 0.0), y=0.0,
               bevel=0.0, segments=2, angle=35.0, smooth=True):
    pts = [(float(p[0]), float(p[1])) for p in points]
    if signed_area(pts) < 0:
        pts.reverse()
    n = len(pts)
    ox, _, oz = origin
    h = thickness * 0.5
    verts = [(ox + x, y - h, oz + z) for x, z in pts] + [(ox + x, y + h, oz + z) for x, z in pts]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((j, i, n + i, n + j))
    ob = add_mesh(name, verts, faces, coll, mat=mat, parent=parent, smooth=smooth, recalc=True)
    if bevel > 0.0:
        add_bevel(ob, bevel, segments=segments, angle=angle)
    return ob


def band_solid_xz(name, pa, pb, thickness, mat, coll, parent, origin=(0.0, 0.0, 0.0), y=0.0,
                  weighted=True):
    n = len(pa)
    ox, _, oz = origin
    h = thickness * 0.5
    af = [(ox + p.x, y - h, oz + p.y) for p in pa]
    bf = [(ox + p.x, y - h, oz + p.y) for p in pb]
    ab = [(ox + p.x, y + h, oz + p.y) for p in pa]
    bb = [(ox + p.x, y + h, oz + p.y) for p in pb]
    verts = af + bf + ab + bb
    faces = []
    for i in range(n - 1):
        faces.append((i, i + 1, n + i + 1, n + i))
        faces.append((2 * n + i, 3 * n + i, 3 * n + i + 1, 2 * n + i + 1))
        faces.append((i, 2 * n + i, 2 * n + i + 1, i + 1))
        faces.append((n + i, n + i + 1, 3 * n + i + 1, 3 * n + i))
    faces.append((0, n, 3 * n, 2 * n))
    e = n - 1
    faces.append((e, 2 * n + e, 3 * n + e, n + e))
    ob = add_mesh(name, verts, faces, coll, mat=mat, parent=parent, smooth=True, recalc=True)
    if weighted:
        wn = ob.modifiers.new('WeightedNormals', 'WEIGHTED_NORMAL')
        wn.keep_sharp = True
    return ob


def catmull(points, samples=12, closed=False):
    pts = [Vector(p) for p in points]
    n = len(pts)
    if n < 2:
        return pts
    out = []
    if closed:
        for i in range(n):
            p0 = pts[(i - 1) % n]
            p1 = pts[i]
            p2 = pts[(i + 1) % n]
            p3 = pts[(i + 2) % n]
            for j in range(samples):
                t = j / samples
                out.append(0.5 * ((2.0 * p1) + (-p0 + p2) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t * t + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t * t * t))
        return out
    ext = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for j in range(samples):
            t = j / samples
            out.append(0.5 * ((2.0 * p1) + (-p0 + p2) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t * t + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t * t * t))
    out.append(pts[-1].copy())
    return out


def bezier4(p0, p1, p2, p3, n=24):
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        out.append(p0 * u ** 3 + p1 * 3.0 * u * u * t + p2 * 3.0 * u * t * t + p3 * t ** 3)
    return out


def bezier_chain(segments, n=24, drop_duplicate=True):
    out = []
    for seg in segments:
        part = bezier4(*seg, n=n)
        if out and drop_duplicate:
            part = part[1:]
        out.extend(part)
    return out


def profile(t, keys):
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        t0, v0 = keys[i]
        t1, v1 = keys[i + 1]
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            u = u * u * (3.0 - 2.0 * u)
            return v0 + (v1 - v0) * u
    return keys[-1][1]


def make_widths(n, keys):
    if n <= 1:
        return [keys[0][1]]
    return [profile(i / (n - 1), keys) for i in range(n)]


def vector_frames(centers, normals):
    cs = [Vector(c) for c in centers]
    n = len(cs)
    if not isinstance(normals, list):
        normals = [Vector(normals)] * n
    frames = []
    for i in range(n):
        if i == 0:
            t = cs[1] - cs[0]
        elif i == n - 1:
            t = cs[-1] - cs[-2]
        else:
            t = cs[i + 1] - cs[i - 1]
        if t.length < 1e-10:
            t = Vector((1, 0, 0))
        t.normalize()
        nm = Vector(normals[i])
        w = nm.cross(t)
        if w.length < 1e-6:
            alt = Vector((0, 0, 1)) if abs(t.z) < 0.8 else Vector((0, 1, 0))
            w = alt.cross(t)
        w.normalize()
        d = t.cross(w)
        d.normalize()
        frames.append((t, w, d))
    return frames


def ribbon_sweep(name, centers, widths, thickness, normals, mat, coll, parent, sides=8, smooth=True):
    cs = [Vector(c) for c in centers]
    n = len(cs)
    if isinstance(thickness, (int, float)):
        thickness = [float(thickness)] * n
    if not isinstance(widths, list):
        widths = [float(widths)] * n
    frames = vector_frames(cs, normals)
    verts = []
    for i in range(n):
        t, wdir, ddir = frames[i]
        wi = max(widths[i], 0.0005) * 0.5
        ti = max(thickness[i], 0.0005) * 0.5
        for j in range(sides):
            a = TAU * j / sides
            verts.append(cs[i] + wdir * (wi * cos(a)) + ddir * (ti * sin(a)))
    faces = []
    for i in range(n - 1):
        for j in range(sides):
            a = i * sides + j
            b = i * sides + (j + 1) % sides
            c = (i + 1) * sides + (j + 1) % sides
            d = (i + 1) * sides + j
            faces.append((a, b, c, d))
    c0 = len(verts)
    verts.append(cs[0].copy())
    c1 = len(verts)
    verts.append(cs[-1].copy())
    for j in range(sides):
        faces.append((c0, (j + 1) % sides, j))
        faces.append((c1, (n - 1) * sides + j, (n - 1) * sides + (j + 1) % sides))
    ob = add_mesh(name, verts, faces, coll, mat=mat, parent=parent, smooth=smooth, recalc=True)
    return ob, frames


def add_ribbon_highlight(name, centers, widths, thickness, normals, mat, coll, parent,
                         shift=0.0, width_ratio=0.28, thick=0.012, lift=0.003,
                         t_range=(0.05, 0.95), sides=8):
    cs = [Vector(c) for c in centers]
    n = len(cs)
    if isinstance(thickness, (int, float)):
        thickness = [float(thickness)] * n
    frames = vector_frames(cs, normals)
    i0 = max(0, int(round(t_range[0] * (n - 1))))
    i1 = min(n - 1, int(round(t_range[1] * (n - 1))))
    new_cs = []
    new_w = []
    for i in range(i0, i1 + 1):
        t, wd, dd = frames[i]
        w = widths[i]
        h = thickness[i]
        factor = sqrt(max(0.12, 1.0 - min(0.9, abs(shift)) ** 2))
        new_cs.append(cs[i] + dd * (h * 0.5 * factor + lift) + wd * (w * 0.5 * shift))
        new_w.append(max(0.0015, w * width_ratio))
    ns = [(normals[i] if isinstance(normals, list) else Vector(normals)) for i in range(i0, i1 + 1)]
    ob, _ = ribbon_sweep(name, new_cs, new_w, thick, ns, mat, coll, parent, sides=sides)
    return ob


def ribbon_from_anchors(name, anchors, width_keys, thickness, normal_hint, mat, coll, parent,
                        samples=10, sides=8, highlight=None):
    centers = catmull(anchors, samples=samples, closed=False)
    widths = make_widths(len(centers), width_keys)
    ns = normal_hint if isinstance(normal_hint, list) else Vector(normal_hint)
    ob, frames = ribbon_sweep(name, centers, widths, thickness, ns, mat, coll, parent, sides=sides)
    if highlight:
        add_ribbon_highlight(name + '_Highlight', centers, widths, thickness, ns,
                             highlight['mat'], coll, parent, shift=highlight.get('shift', 0.0),
                             width_ratio=highlight.get('width_ratio', 0.26), thick=highlight.get('thick', 0.012),
                             lift=highlight.get('lift', 0.004), t_range=highlight.get('t_range', (0.06, 0.94)),
                             sides=sides)
    return ob, centers, widths


def sweep_tube(name, points, radius, mat, coll, parent, radii=None, cyclic=False, sides=10, smooth=True, caps=True):
    pts = [Vector(p) for p in points]
    n = len(pts)
    if radii is None:
        radii = [1.0] * n
    tangents = []
    for i in range(n):
        if cyclic:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-10:
            t = Vector((1, 0, 0))
        tangents.append(t.normalized())
    aux = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.85 else Vector((0, 1, 0))
    nrm = tangents[0].cross(aux).normalized()
    frames = []
    for i in range(n):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tangents[i])
            nrm = q @ nrm
            nrm = (nrm - tangents[i] * nrm.dot(tangents[i])).normalized()
        b = tangents[i].cross(nrm).normalized()
        frames.append((nrm.copy(), b))
    verts = []
    for i in range(n):
        r = radius * radii[i]
        nv, bv = frames[i]
        for j in range(sides):
            a = TAU * j / sides
            verts.append(pts[i] + nv * (r * cos(a)) + bv * (r * sin(a)))
    faces = []
    seg_count = n if cyclic else n - 1
    for i in range(seg_count):
        ni = (i + 1) % n
        for j in range(sides):
            faces.append((i * sides + j, i * sides + (j + 1) % sides,
                          ni * sides + (j + 1) % sides, ni * sides + j))
    if not cyclic and caps:
        c0 = len(verts)
        verts.append(pts[0].copy())
        c1 = len(verts)
        verts.append(pts[-1].copy())
        for j in range(sides):
            faces.append((c0, (j + 1) % sides, j))
            faces.append((c1, (n - 1) * sides + j, (n - 1) * sides + (j + 1) % sides))
    return add_mesh(name, verts, faces, coll, mat=mat, parent=parent, smooth=smooth, recalc=True)


def axis_basis(axis):
    a = Vector(axis).normalized()
    ref = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((0, 1, 0))
    u = a.cross(ref).normalized()
    v = a.cross(u).normalized()
    return u, v


def make_torus(name, center, axis, major_radius, minor_radius, mat, coll, parent,
               segments=40, sides=10, profile_mod=None):
    c = Vector(center)
    u, v = axis_basis(axis)
    pts = []
    for i in range(segments):
        a = TAU * i / segments
        rr = major_radius * (profile_mod(a) if profile_mod else 1.0)
        pts.append(c + u * (rr * cos(a)) + v * (rr * sin(a)))
    return sweep_tube(name, pts, minor_radius, mat, coll, parent, cyclic=True, sides=sides)


def make_ico(name, center, scale, mat, coll, parent, subdiv=2, flat=False, quat=None):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    me = bpy.data.meshes.new(name + '_mesh')
    bm.to_mesh(me)
    bm.free()
    sx, sy, sz = scale
    mat4 = Matrix.Translation(Vector(center))
    if quat is not None:
        mat4 = mat4 @ quat.to_matrix().to_4x4()
    mat4 = mat4 @ Matrix.Diagonal((sx, sy, sz, 1.0))
    me.transform(mat4)
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = not flat
    return ob


def star_points(R, inner=0.24, rot=pi / 2.0, n=4):
    pts = []
    r = R * inner
    for i in range(n * 2):
        a = rot + i * pi / n
        rr = R if i % 2 == 0 else r
        pts.append((rr * cos(a), rr * sin(a)))
    return pts


def make_star_xz(name, center, R, rot, thickness, mat, coll, parent, inner=0.24, bevel=0.004, y=None):
    if len(center) == 2:
        cx, cz = center
        cy = 0.0 if y is None else y
    else:
        cx, cy, cz = center
        if y is not None:
            cy = y
    pts = star_points(R, inner=inner, rot=rot)
    return extrude_xz(name, pts, thickness, mat, coll, parent, origin=(cx, 0.0, cz), y=cy,
                      bevel=bevel, segments=2, angle=28.0)


def leaf_points_xz(root, tip, width, bend=0.0, power=0.62, samples=20):
    r = Vector(root)
    t = Vector(tip)
    d = t - r
    perp = Vector((-d.y, d.x))
    ctrl = r + d * 0.50 + perp * bend * d.length
    center = bezier4(r, r + (ctrl - r) * 0.66, t + (ctrl - t) * 0.66, t, n=samples)
    pts_up = []
    pts_dn = []
    for i, p in enumerate(center):
        u = i / samples
        if i == 0:
            tan = center[1] - center[0]
        elif i == samples:
            tan = center[-1] - center[-2]
        else:
            tan = center[i + 1] - center[i - 1]
        if tan.length < 1e-9:
            tan = Vector((1, 0))
        tan.normalize()
        nv = Vector((-tan.y, tan.x))
        w = 0.5 * width * (max(0.0, sin(pi * u)) ** power)
        pts_up.append((p.x + nv.x * w, p.y + nv.y * w))
        pts_dn.append((p.x - nv.x * w, p.y - nv.y * w))
    return pts_up + list(reversed(pts_dn[1:-1]))


def make_leaf_xz(name, root, tip, width, bend, thickness, mat, coll, parent, origin=(0.0, 0.0, 0.0),
                 y=0.0, bevel=0.0, samples=20, power=0.62, extra=0.0):
    lt_r = (root[0] - origin[0], root[1] - origin[2])
    lt_t = (tip[0] - origin[0], tip[1] - origin[2])
    pts = leaf_points_xz(lt_r, lt_t, width, bend=bend, power=power, samples=samples)
    return extrude_xz(name, pts, thickness, mat, coll, parent, origin=origin, y=y, bevel=bevel, segments=2)


def make_teardrop(name, pos, direction, length, radius, mat, coll, parent, rings=12, sides=14):
    d = Vector(direction).normalized()
    q = Vector((0, 0, 1)).rotation_difference(d)
    p0 = Vector(pos)
    verts = []
    faces = []
    for i in range(1, rings + 1):
        s = i / (rings + 1)
        rr = radius * (max(0.0, sin(pi * s)) ** 0.72) * (1.0 - 0.34 * s)
        for j in range(sides):
            a = TAU * j / sides
            loc = Vector((rr * cos(a), rr * sin(a), s * length))
            verts.append(p0 + q @ loc)
    for i in range(rings - 1):
        for j in range(sides):
            faces.append((i * sides + j, i * sides + (j + 1) % sides,
                          (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j))
    c0 = len(verts)
    verts.append(p0)
    c1 = len(verts)
    verts.append(p0 + q @ Vector((0, 0, length)))
    for j in range(sides):
        faces.append((c0, (j + 1) % sides, j))
        faces.append((c1, (rings - 1) * sides + j, (rings - 1) * sides + (j + 1) % sides))
    return add_mesh(name, verts, faces, coll, mat=mat, parent=parent, smooth=True, recalc=True)


def hex_to_linear(c):
    return s2l(c)


def pivot_basis(axis_z, hint_x=(1, 0, 0)):
    z = Vector(axis_z).normalized()
    hx = Vector(hint_x)
    x = hx - z * hx.dot(z)
    if x.length < 1e-6:
        hx = Vector((0, 1, 0))
        x = hx - z * hx.dot(z)
    x.normalize()
    y = z.cross(x).normalized()
    return x, y, z
