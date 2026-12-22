import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "设计" / "美术" / "武器候选" / "R6_136_鲸尾武器"
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import whale_weapon_candidate_check as checker

SEED = 13620
TEX_SIZE = 1024
REFERENCE_DIR = Path("C:/Users/baiiii/Desktop/ai娘/ai-chan-sheets/设定图/03_DeepSeek娘_鲸鱼娘")

BLADE_XT = -79.5
BLADE_XF = 88.0
BLADE_Y = 46.07
BLADE_Z = 7.39
BLADE_CENTER = np.array([25.0, 0.0])
BLADE_OBJ = "SM_WhaleTailBlade_Candidate"
BLADE_MAT = "M_WhaleTailBlade"
PROJ_OBJ = "SM_WhaleProjectile_Candidate"
PROJ_MAT = "M_WhaleProjectile"
PROJ_XN = 32.0
PROJ_XT = -24.0
PROJ_W = 5.0
PROJ_H = 7.8
PROJ_Y = 7.42
FLUKE_CENTER = np.array([-20.5, 0.0])
FLIPPER_ANGLE_DEG = 162.0
FLIPPER_ORIGIN_Y = 5.3
FLIPPER_ORIGIN_Z = -1.0
FLIPPER_DROOP = -0.11


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def normalize(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def cubic_bezier(p0, p1, p2, p3, n):
    t = np.linspace(0.0, 1.0, n + 1)[:, None]
    p0, p1, p2, p3 = (np.asarray(p, dtype=float) for p in (p0, p1, p2, p3))
    return (1.0 - t) ** 3 * p0 + 3.0 * (1.0 - t) ** 2 * t * p1 + 3.0 * (1.0 - t) * t ** 2 * p2 + t ** 3 * p3


def radial_boundary(poly, center, angles):
    poly = np.asarray(poly, dtype=float)
    c = np.asarray(center, dtype=float)
    a = poly
    e = np.roll(poly, -1, axis=0) - poly
    out = np.zeros(len(angles), dtype=float)
    for k, ang in enumerate(angles):
        d = np.array([math.cos(ang), math.sin(ang)])
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        ac = a - c
        safe = np.where(np.abs(den) > 1e-12, den, 1.0)
        t = (ac[:, 0] * e[:, 1] - ac[:, 1] * e[:, 0]) / safe
        u = (ac[:, 0] * d[1] - ac[:, 1] * d[0]) / safe
        mask = (np.abs(den) > 1e-12) & (t > 0.0) & (u >= -1e-7) & (u <= 1.0 + 1e-7)
        if not mask.any():
            raise ValueError("radial boundary missed at angle %.4f" % ang)
        out[k] = float(t[mask].max())
    return out


def make_angles(poly, center, step_deg, extra_points=()):
    base = np.arange(0.0, 360.0, step_deg, dtype=float)
    verts = np.asarray(poly, dtype=float)
    keys = [np.asarray(p, dtype=float) for p in extra_points]
    keys += [verts[int(np.argmin(verts[:, 0]))], verts[int(np.argmax(verts[:, 0]))], verts[int(np.argmin(verts[:, 1]))], verts[int(np.argmax(verts[:, 1]))]]
    extra = np.array([math.degrees(math.atan2(p[1] - center[1], p[0] - center[0])) % 360.0 for p in keys])
    deg = np.unique(np.round((np.concatenate([base, extra]) % 360.0), 6))
    return np.radians(np.sort(deg))


def theta_radius(angles_rad, radii, cx, cy, X, Y):
    th = np.mod(np.arctan2(Y - cy, X - cx), 2.0 * np.pi)
    aa = np.concatenate([angles_rad, angles_rad[:1] + 2.0 * np.pi])
    rr = np.concatenate([radii, radii[:1]])
    return th, np.hypot(X - cx, Y - cy), np.interp(th, aa, rr)


def blade_outline():
    notch = np.array([60.0, 0.0])
    tip = np.array([BLADE_XF, BLADE_Y])
    rear = np.array([-14.0, 0.0])
    inner = cubic_bezier(notch, (68.0, 5.5), (80.0, 18.0), tip, 48)
    outer_rev = cubic_bezier(rear, (48.0, 30.0), (74.0, 35.83), tip, 240)
    idx = int(round(0.08 * 240))
    junction = outer_rev[idx]
    tangent = outer_rev[idx + 1] - outer_rev[idx - 1]
    tangent = tangent / np.linalg.norm(tangent)
    cap_a = np.array([-76.5, 1.85])
    stock = cubic_bezier(cap_a, (-52.0, 4.0), junction - tangent * 10.0, junction, 64)
    cap = cubic_bezier((-79.5, 0.0), (-79.35, 0.85), (-78.2, 1.6), cap_a, 20)
    upper = np.vstack([cap, stock[1:], outer_rev[idx + 1:], inner[::-1][1:]])
    lower = upper[-2:0:-1] * np.array([1.0, -1.0])
    return np.vstack([upper, lower])


def fluke_outline():
    root = np.array([-14.0, 0.0])
    tip = np.array([-30.0, 7.42])
    notch = np.array([-22.3, 0.0])
    outer = cubic_bezier(root, (-19.0, 1.2), (-26.0, 5.5), tip, 48)
    inner = cubic_bezier(tip, (-26.5, 4.6), (-23.8, 1.8), notch, 48)
    upper = np.vstack([outer, inner[1:]])
    lower = upper[-2:0:-1] * np.array([1.0, -1.0])
    return np.vstack([upper, lower])


def flipper_outline():
    a = 5.2
    b = 1.5
    s = np.linspace(0.0, 2.0 * np.pi, 181)[:-1]
    u = a * np.cos(s)
    v = b * np.sin(s) * np.abs(np.sin(s)) ** 0.45 * (1.0 + 0.10 * np.cos(s))
    return np.stack([u, v], axis=1)


def world_transform(origin, eu, ev, ew, local):
    origin = np.asarray(origin, dtype=float)
    eu, ev, ew = (np.asarray(v, dtype=float) for v in (eu, ev, ew))
    return origin + local[..., 0:1] * eu + local[..., 1:2] * ev + local[..., 2:3] * ew


def grid_normals(P, ts, hint):
    dtheta = (np.roll(P, -1, axis=0) - P) + (P - np.roll(P, 1, axis=0))
    dt = np.gradient(P, ts, axis=1)
    N = np.cross(dtheta, dt)
    N = normalize(N)
    hint = np.asarray(hint, dtype=float)
    if float(np.sum(N * hint[None, None, :])) < 0.0:
        N = -N
    return N


def lens_shape(poly, center, angles, ts_interior, hmax, p, q, origin=(0.0, 0.0, 0.0), eu=(1.0, 0.0, 0.0), ev=(0.0, 1.0, 0.0), ew=(0.0, 0.0, 1.0), p_func=None):
    center = np.asarray(center, dtype=float)
    R = radial_boundary(poly, center, angles)
    ts = np.array(list(ts_interior) + [1.0], dtype=float)
    na, nt = len(angles), len(ts)
    tt = ts[None, :]
    rr = R[:, None]
    px = center[0] + rr * tt * np.cos(angles)[:, None]
    py = center[1] + rr * tt * np.sin(angles)[:, None]
    if p_func is None:
        parr = np.full((na, 1), float(p))
    else:
        parr = np.asarray(p_func(angles), dtype=float)[:, None]
    h = hmax * np.power(np.maximum(1.0 - np.power(tt, parr), 0.0), q)
    local_top = np.stack([px, py, h], axis=-1)
    local_bottom = np.stack([px, py, -h], axis=-1)
    wt = world_transform(origin, eu, ev, ew, local_top)
    wb = world_transform(origin, eu, ev, ew, local_bottom)
    ew = np.asarray(ew, dtype=float)
    nt_n = grid_normals(wt, ts, ew)
    nb_n = grid_normals(wb, ts, -ew)
    pole_top = world_transform(origin, eu, ev, ew, np.array([center[0], center[1], hmax]))
    pole_bottom = world_transform(origin, eu, ev, ew, np.array([center[0], center[1], -hmax]))
    return {
        "angles": angles, "R": R, "ts": ts, "center": center, "hmax": hmax, "p": p, "q": q,
        "Wt": wt, "Wb": wb, "Nt": nt_n, "Nb": nb_n, "pole_top": pole_top, "pole_bottom": pole_bottom,
        "normal_top": ew, "normal_bottom": -ew, "origin": np.asarray(origin, dtype=float),
        "eu": np.asarray(eu, dtype=float), "ev": np.asarray(ev, dtype=float), "ew": ew,
    }


def blade_p(angles):
    a = np.abs(np.mod(angles + np.pi, 2.0 * np.pi) - np.pi)
    return 1.32 + 0.95 * smoothstep(0.70 * np.pi, 0.985 * np.pi, a)


def build_blade_shape():
    poly = blade_outline()
    extra = [(BLADE_XF, BLADE_Y), (60.0, 0.0), (BLADE_XT, 0.0), (25.0, BLADE_Y)]
    base_deg = np.degrees(make_angles(poly, BLADE_CENTER, 2.5, extra)).tolist()
    near = [0.5, 1.0, 1.5, 2.0, 3.0]
    extras = []
    for deg in near:
        extras += [deg, 360.0 - deg]
    for deg in (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0):
        extras += [180.0 - deg, 180.0 + deg]
    tip_deg = math.degrees(math.atan2(BLADE_Y, BLADE_XF - BLADE_CENTER[0]))
    all_deg = np.sort(np.unique(np.round(np.mod(np.array(base_deg + extras + [0.0, 180.0, tip_deg, 360.0 - tip_deg]), 360.0), 6)))
    merged = np.radians(all_deg)
    shape = lens_shape(poly, BLADE_CENTER, merged, [0.22, 0.43, 0.62, 0.79, 0.92], BLADE_Z, None, 0.92, p_func=blade_p)
    shape["poly"] = poly
    return shape


def build_projectile_shapes():
    fluke_poly = fluke_outline()
    fluke_angles = make_angles(fluke_poly, FLUKE_CENTER, 4.0, [(-14.0, 0.0), (-22.3, 0.0)])
    fluke = lens_shape(fluke_poly, FLUKE_CENTER, fluke_angles, [0.32, 0.62, 0.86], 1.35, 1.15, 0.9)
    fluke["poly"] = fluke_poly
    fp_poly = flipper_outline()
    fp_angles = make_angles(fp_poly, (0.0, 0.0), 9.0)
    a = math.radians(FLIPPER_ANGLE_DEG)
    eu_r = np.array([math.cos(a), math.sin(a), FLIPPER_DROOP])
    ev_r = np.array([-math.sin(a), math.cos(a), 0.0])
    eu_l = np.array([math.cos(a), -math.sin(a), FLIPPER_DROOP])
    ev_l = np.array([math.sin(a), math.cos(a), 0.0])
    fp_r = lens_shape(fp_poly, (0.0, 0.0), fp_angles, [0.38, 0.74], 0.95, 1.1, 0.9, origin=(8.8, FLIPPER_ORIGIN_Y, FLIPPER_ORIGIN_Z), eu=eu_r, ev=ev_r, ew=(0.0, 0.0, 1.0))
    fp_l = lens_shape(fp_poly, (0.0, 0.0), fp_angles, [0.38, 0.74], 0.95, 1.1, 0.9, origin=(8.8, -FLIPPER_ORIGIN_Y, FLIPPER_ORIGIN_Z), eu=eu_l, ev=ev_l, ew=(0.0, 0.0, 1.0))
    fp_r["poly"] = fp_poly
    fp_l["poly"] = fp_poly
    return {"fluke": fluke, "flipper_right": fp_r, "flipper_left": fp_l}


class MeshBuilder:
    def __init__(self):
        self.positions = []
        self.uvs = []
        self.normals = []
        self.faces = []

    def emit(self, p, n, uv):
        n = normalize(np.asarray(n, dtype=float))
        self.positions.append((float(p[0]), float(p[1]), float(p[2])))
        self.uvs.append((float(uv[0]), float(uv[1])))
        self.normals.append((float(n[0]), float(n[1]), float(n[2])))
        return len(self.positions)

    def tri(self, pts, ns, uvs):
        idx = [self.emit(pts[k], ns[k], uvs[k]) for k in range(3)]
        self.faces.append((idx[0], idx[1], idx[2]))

    def write_obj(self, path, obj_name, material):
        lines = ["o " + obj_name, "usemtl " + material]
        for p in self.positions:
            lines.append("v %.4f %.4f %.4f" % p)
        for uv in self.uvs:
            lines.append("vt %.5f %.5f" % uv)
        for n in self.normals:
            lines.append("vn %.5f %.5f %.5f" % n)
        for a, b, c in self.faces:
            lines.append("f %d/%d/%d %d/%d/%d %d/%d/%d" % (a, a, a, b, b, b, c, c, c))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def blade_uv(p, top):
    center = 0.25 if top else 0.75
    return (center + 0.47 * (float(p[1]) / 92.14), 0.02 + 0.96 * ((float(p[0]) + 79.5) / 167.5))


def projectile_uv(p, top):
    center = 0.25 if top else 0.75
    return (center + 0.47 * ((float(p[0]) - 1.0) / 62.0), 0.02 + 0.96 * ((float(p[1]) + 7.42) / 14.84))


def emit_lens(mb, shape, uv_fn):
    wt, wb = shape["Wt"], shape["Wb"]
    nt, nb = shape["Nt"], shape["Nb"]
    na, ncols = wt.shape[0], wt.shape[1]
    pt, pb = shape["pole_top"], shape["pole_bottom"]
    hn_t, hn_b = shape["normal_top"], shape["normal_bottom"]
    for i in range(na):
        i2 = (i + 1) % na
        mb.tri([pt, wt[i, 0], wt[i2, 0]], [hn_t, nt[i, 0], nt[i2, 0]], [uv_fn(pt, True), uv_fn(wt[i, 0], True), uv_fn(wt[i2, 0], True)])
    for i in range(na):
        i2 = (i + 1) % na
        for j in range(ncols - 1):
            A, B, C, D = wt[i, j], wt[i2, j], wt[i2, j + 1], wt[i, j + 1]
            nA, nB, nC, nD = nt[i, j], nt[i2, j], nt[i2, j + 1], nt[i, j + 1]
            mb.tri([A, C, B], [nA, nC, nB], [uv_fn(A, True), uv_fn(C, True), uv_fn(B, True)])
            mb.tri([A, D, C], [nA, nD, nC], [uv_fn(A, True), uv_fn(D, True), uv_fn(C, True)])
    for i in range(na):
        i2 = (i + 1) % na
        mb.tri([pb, wb[i2, 0], wb[i, 0]], [hn_b, nb[i2, 0], nb[i, 0]], [uv_fn(pb, False), uv_fn(wb[i2, 0], False), uv_fn(wb[i, 0], False)])
    for i in range(na):
        i2 = (i + 1) % na
        for j in range(ncols - 1):
            A, B, C, D = wb[i, j], wb[i2, j], wb[i2, j + 1], wb[i, j + 1]
            nA, nB, nC, nD = nb[i, j], nb[i2, j], nb[i2, j + 1], nb[i, j + 1]
            mb.tri([A, B, C], [nA, nB, nC], [uv_fn(A, False), uv_fn(B, False), uv_fn(C, False)])
            mb.tri([A, C, D], [nA, nC, nD], [uv_fn(A, False), uv_fn(C, False), uv_fn(D, False)])


def body_profile(s):
    s = np.asarray(s, dtype=float)
    core = np.maximum(np.sin(np.pi * np.power(np.clip(s, 0.0, 1.0), 0.72)), 0.0)
    return PROJ_XN - 56.0 * s, PROJ_W * np.power(core, 0.85), PROJ_H * np.power(core, 0.70)


def emit_body(mb):
    nseg = 36
    nst = 24
    s = np.array([0.5 - 0.5 * math.cos(math.pi * i / (nst + 1)) for i in range(1, nst + 1)])
    s = np.unique(np.concatenate([s, [0.3818]]))
    nst = len(s)
    phi = np.linspace(0.0, 2.0 * math.pi, nseg, endpoint=False)
    x, w, h = body_profile(s)
    ds = 1e-5
    _, w1, h1 = body_profile(s + ds)
    _, w0, h0 = body_profile(s - ds)
    dw = (w1 - w0) / (2.0 * ds)
    dh = (h1 - h0) / (2.0 * ds)
    cp, sp = np.cos(phi)[None, :], np.sin(phi)[None, :]
    ring = np.stack([np.broadcast_to(x[:, None], (nst, nseg)), w[:, None] * cp, h[:, None] * sp], axis=-1)
    Ns = np.stack([np.full((nst, nseg), -56.0), dw[:, None] * cp, dh[:, None] * sp], axis=-1)
    Np = np.stack([np.zeros((nst, nseg)), -w[:, None] * sp, h[:, None] * cp], axis=-1)
    nrm = normalize(np.cross(Ns, Np))
    nose = np.array([PROJ_XN, 0.0, 0.0])
    tail = np.array([PROJ_XT, 0.0, 0.0])
    nose_n = np.array([1.0, 0.0, 0.0])
    tail_n = np.array([-1.0, 0.0, 0.0])

    def uv_side(p, top):
        return projectile_uv(p, top)

    def emit_face(pts, ns):
        cz = sum(float(p[2]) for p in pts) / 3.0
        top = cz >= 0.0
        mb.tri(pts, ns, [uv_side(pts[k], top) for k in range(3)])

    for j in range(nseg):
        j2 = (j + 1) % nseg
        emit_face([nose, ring[0, j], ring[0, j2]], [nose_n, nrm[0, j], nrm[0, j2]])
    for k in range(nst - 1):
        for j in range(nseg):
            j2 = (j + 1) % nseg
            A, B, C, D = ring[k, j], ring[k, j2], ring[k + 1, j2], ring[k + 1, j]
            nA, nB, nC, nD = nrm[k, j], nrm[k, j2], nrm[k + 1, j2], nrm[k + 1, j]
            emit_face([A, D, C], [nA, nD, nC])
            emit_face([A, C, B], [nA, nC, nB])
    for j in range(nseg):
        j2 = (j + 1) % nseg
        emit_face([tail, ring[nst - 1, j2], ring[nst - 1, j]], [tail_n, nrm[nst - 1, j2], nrm[nst - 1, j]])


def build_blade_obj(shape):
    mb = MeshBuilder()
    emit_lens(mb, shape, blade_uv)
    return mb


def build_projectile_obj(shapes):
    mb = MeshBuilder()
    emit_body(mb)
    for key in ("fluke", "flipper_right", "flipper_left"):
        emit_lens(mb, shapes[key], projectile_uv)
    return mb

def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=float) / 255.0


def mix(a, b, w):
    w = np.asarray(w, dtype=float)
    if w.ndim == a.ndim - 1:
        w = w[..., None]
    color = hex_rgb(b) if isinstance(b, str) else np.asarray(b, dtype=float)
    return a * (1.0 - w) + color * w


def ramp(t, stops):
    t = np.asarray(t, dtype=float)
    out = np.zeros(t.shape + (3,), dtype=float) + hex_rgb(stops[0][1])
    for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
        w = np.clip((t - p0) / (p1 - p0), 0.0, 1.0)[..., None]
        seg = hex_rgb(c0) * (1.0 - w) + hex_rgb(c1) * w
        out = np.where((t >= p0)[..., None], seg, out)
    return out


def organic_noise(X, Y, seed, freq=1.0):
    rng = np.random.default_rng(seed)
    v = np.zeros_like(X, dtype=float)
    total = 0.0
    for k in range(4):
        fx = rng.uniform(0.25, 0.9) * freq * (0.55 + 0.27 * k)
        fy = rng.uniform(0.25, 0.9) * freq * (0.55 + 0.27 * k)
        ph = rng.uniform(0.0, 2.0 * math.pi)
        amp = 1.0 / (k + 1.0)
        v += amp * np.sin(X * fx + Y * fy + ph)
        total += amp
    return v / total


def ellipse_mask(X, Y, cx, cy, rx, ry, feather=0.07):
    v = np.sqrt(((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2)
    return 1.0 - smoothstep(1.0 - feather, 1.0 + feather, v)


def circle_mask(X, Y, cx, cy, r, feather=0.12):
    d = np.hypot(X - cx, Y - cy)
    return 1.0 - smoothstep(r * (1.0 - feather), r * (1.0 + feather), d)


def quad_points(p0, p1, p2, n):
    t = np.linspace(0.0, 1.0, n + 1)[:, None]
    p0, p1, p2 = (np.asarray(p, dtype=float) for p in (p0, p1, p2))
    return (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t ** 2 * p2


def stroke_mask(X, Y, pts, sigma):
    m = np.zeros_like(X, dtype=float)
    for a, b in zip(pts[:-1], pts[1:]):
        abx = b[0] - a[0]
        aby = b[1] - a[1]
        l2 = abx * abx + aby * aby
        if l2 <= 1e-12:
            continue
        tt = np.clip(((X - a[0]) * abx + (Y - a[1]) * aby) / l2, 0.0, 1.0)
        d2 = (X - (a[0] + tt * abx)) ** 2 + (Y - (a[1] + tt * aby)) ** 2
        m = np.maximum(m, np.exp(-0.5 * d2 / (sigma * sigma)))
    return m


def dot_mask(X, Y, dots):
    m = np.zeros_like(X, dtype=float)
    for x, y, s, a in dots:
        m = np.maximum(m, a * np.exp(-0.5 * ((X - x) ** 2 + (Y - y) ** 2) / (s * s)))
    return m


def star_mask(X, Y, cx, cy, s, a):
    dx = np.abs(X - cx)
    dy = np.abs(Y - cy)
    core = np.exp(-0.5 * (dx * dx + dy * dy) / ((s * 0.42) ** 2))
    arms = np.exp(-0.5 * (dx / (s * 1.45)) ** 2) * np.exp(-0.5 * (dy / (s * 0.26)) ** 2) + np.exp(-0.5 * (dx / (s * 0.26)) ** 2) * np.exp(-0.5 * (dy / (s * 1.45)) ** 2)
    return a * np.clip(core + 0.85 * arms, 0.0, 1.0)


def blade_dots(shape, seed, count, rmin, rmax):
    rng = np.random.default_rng(seed)
    ang, R = shape["angles"], shape["R"]
    aa = np.concatenate([ang, ang[:1] + 2.0 * np.pi])
    rr = np.concatenate([R, R[:1]])
    dots = []
    while len(dots) < count:
        x = rng.uniform(-77.0, 86.0)
        y = rng.uniform(-44.0, 44.0)
        th = math.atan2(y, x - 25.0) % (2.0 * math.pi)
        rad = math.hypot(y, x - 25.0)
        Rb = float(np.interp(th, aa, rr))
        if rmin * Rb < rad < rmax * Rb:
            dots.append((x, y, rng.uniform(0.07, 0.38), rng.uniform(0.25, 1.0)))
    return dots


def blade_textures(shape):
    n = TEX_SIZE
    us = (np.arange(n) + 0.5) / n
    vs = 1.0 - (np.arange(n) + 0.5) / n
    U, V = np.meshgrid(us, vs)
    X = -79.5 + ((V - 0.02) / 0.96) * 167.5
    ang, R = shape["angles"], shape["R"]
    dots_top = blade_dots(shape, SEED + 31, 74, 0.18, 0.91)
    dots_bot = blade_dots(shape, SEED + 32, 40, 0.25, 0.9)

    def evaluate(Y, top):
        th, r, Rv = theta_radius(ang, R, 25.0, 0.0, X, Y)
        t = np.clip(r / np.maximum(Rv, 1e-9), 0.0, 1.0)
        edge = Rv - r
        a_pi = np.abs(np.mod(th + np.pi, 2.0 * np.pi) - np.pi)
        rays = 0.5 + 0.5 * np.cos(a_pi * 54.0 + 1.6 * np.sin(a_pi * 5.0 + 0.6) + 0.8 * np.sin(a_pi * 11.0))
        nz = organic_noise(X, Y, SEED + (11 if top else 17), 0.26)
        ridge = np.exp(-0.5 * (Y / 1.5) ** 2) * (1.0 - smoothstep(55.0, 85.0, np.abs(X - 25.0)))
        groove = np.exp(-0.5 * (Y / 0.38) ** 2)
        rim = np.clip(1.0 - smoothstep(0.0, 2.6, edge), 0.0, 1.0)
        hot = np.clip(1.0 - smoothstep(0.0, 0.75, edge), 0.0, 1.0)
        if top:
            col = ramp(t, [(0.0, "#0a1740"), (0.35, "#10295f"), (0.65, "#17418a"), (0.86, "#2d70c0"), (0.96, "#63b8ec")])
            col = mix(col, "#9ce7ff", 0.22 * rays * smoothstep(0.10, 0.90, t))
            col = mix(col, "#07122c", 0.12 * (1.0 - rays) * smoothstep(0.20, 0.90, t))
            col = mix(col, "#3b86cd", 0.12 * ridge)
            col = mix(col, "#08142e", 0.22 * groove * smoothstep(2.0, 12.0, t))
            col = col * (1.0 + 0.06 * nz[..., None])
            sp = np.clip(dot_mask(X, Y, dots_top) * 0.85, 0.0, 1.0)
            col = mix(col, "#c8f4ff", sp)
            col = mix(col, "#7fd8ff", 0.62 * rim)
            col = mix(col, "#e2fcff", 0.92 * hot)
            col = np.clip(col, 0.0, 1.0)
            em = np.zeros_like(col)
            em += (rim ** 1.5)[..., None] * np.array([0.30, 0.72, 1.0])
            em += hot[..., None] * np.array([0.82, 0.96, 1.0]) * 0.95
            em += (0.26 * rays * smoothstep(0.55, 0.95, t))[..., None] * np.array([0.25, 0.62, 1.0])
            em += sp[..., None] * np.array([0.55, 0.90, 1.0]) * 0.85
            em += (0.16 * ridge * smoothstep(0.1, 0.9, t))[..., None] * np.array([0.25, 0.65, 1.0])
            em += (0.10 * groove * smoothstep(0.1, 0.9, t))[..., None] * np.array([0.15, 0.45, 0.95])
            em = np.clip(em, 0.0, 1.0)
        else:
            col = ramp(t, [(0.0, "#123363"), (0.35, "#20518f"), (0.65, "#3a7dbd"), (0.86, "#6cb8e4"), (0.96, "#a7e1f8")])
            col = mix(col, "#d9f4ff", 0.18 * rays * smoothstep(0.10, 0.90, t))
            col = mix(col, "#0f2f5c", 0.10 * (1.0 - rays) * smoothstep(0.20, 0.90, t))
            col = mix(col, "#bfeaff", 0.14 * ridge)
            col = mix(col, "#0d2d5c", 0.16 * groove * smoothstep(2.0, 12.0, t))
            col = col * (1.0 + 0.05 * nz[..., None])
            sp = np.clip(dot_mask(X, Y, dots_bot) * 0.65, 0.0, 1.0)
            col = mix(col, "#e0f6ff", sp)
            col = mix(col, "#aee9ff", 0.55 * rim)
            col = mix(col, "#effdff", 0.90 * hot)
            col = np.clip(col, 0.0, 1.0)
            em = np.zeros_like(col)
            em += (rim ** 1.5)[..., None] * np.array([0.24, 0.58, 0.92]) * 0.8
            em += hot[..., None] * np.array([0.75, 0.92, 1.0]) * 0.8
            em += (0.16 * rays * smoothstep(0.55, 0.95, t))[..., None] * np.array([0.25, 0.62, 1.0])
            em += sp[..., None] * np.array([0.50, 0.85, 1.0]) * 0.5
            em = np.clip(em, 0.0, 1.0)
        return col, em, (r <= Rv + 2.2)

    Y_top = ((U - 0.25) / 0.47) * 92.14
    Y_bot = ((U - 0.75) / 0.47) * 92.14
    col_t, em_t, pad_t = evaluate(Y_top, True)
    col_b, em_b, pad_b = evaluate(Y_bot, False)
    sel = (U < 0.5)[..., None]
    filler = hex_rgb("#081226")
    base_t = np.where(pad_t[..., None], col_t, filler)
    base_b = np.where(pad_b[..., None], col_b, filler)
    base = np.where(sel, base_t, base_b)
    emis = np.where(sel, em_t * pad_t[..., None], em_b * pad_b[..., None])
    return base, emis


def body_width(X):
    s = (PROJ_XN - X) / 56.0
    sclip = np.clip(s, 0.0, 1.0)
    w = PROJ_W * np.power(np.maximum(np.sin(np.pi * np.power(sclip, 0.72)), 0.0), 0.85)
    inside = (X >= PROJ_XT - 1e-9) & (X <= PROJ_XN + 1e-9)
    return np.where(inside, w, 0.0)


def local_uv(shape, X, Y):
    dx = X - shape["origin"][0]
    dy = Y - shape["origin"][1]
    u = dx * shape["eu"][0] + dy * shape["eu"][1]
    v = dx * shape["ev"][0] + dy * shape["ev"][1]
    return u, v


def projectile_dots(X, Y):
    rng = np.random.default_rng(SEED + 53)
    dots = []
    while len(dots) < 24:
        x = rng.uniform(-10.0, 20.5)
        bw = float(body_width(np.array([x]))[0])
        y = rng.uniform(-bw * 0.86, bw * 0.86)
        if 2.2 < x < 8.6 and abs(y) < 4.4:
            continue
        if 17.0 < x < 20.5 and 2.0 < abs(y) < 4.2:
            continue
        dots.append((x, y, rng.uniform(0.07, 0.20), rng.uniform(0.35, 1.0)))
    return dots


def star_positions():
    return [(-4.0, 1.1, 0.34, 0.95), (1.5, -2.4, 0.26, 0.8), (11.5, 2.9, 0.22, 0.85), (13.8, -1.3, 0.20, 0.75), (-1.0, -1.6, 0.20, 0.7)]


def spout_masks(X, Y):
    stem = quad_points((5.5, -0.25), (5.62, 0.55), (5.5, 1.25), 12)
    left = quad_points((5.5, 1.2), (4.72, 2.25), (3.85, 3.05), 12)
    right = left * np.array([1.0, -1.0]) + np.array([11.0, 0.0])
    pts = [stem, left, right]
    m = np.zeros_like(X, dtype=float)
    halo = np.zeros_like(X, dtype=float)
    for p in pts:
        m = np.maximum(m, stroke_mask(X, Y, p, 0.125))
        halo = np.maximum(halo, stroke_mask(X, Y, p, 0.26))
    for cx, cy, r in ((3.50, 3.45, 0.27), (7.50, 3.45, 0.27), (5.50, 3.78, 0.21), (4.55, 3.95, 0.12), (6.45, 3.95, 0.12)):
        m = np.maximum(m, circle_mask(X, Y, cx, cy, r, 0.3))
        halo = np.maximum(halo, circle_mask(X, Y, cx, cy, r * 1.65, 0.3))
    return np.clip(m, 0.0, 1.0), np.clip(halo, 0.0, 1.0)


def projectile_textures(shapes):
    n = TEX_SIZE
    us = (np.arange(n) + 0.5) / n
    vs = 1.0 - (np.arange(n) + 0.5) / n
    U, V = np.meshgrid(us, vs)
    Xt = 1.0 + ((U - 0.25) / 0.47) * 62.0
    Xb = 1.0 + ((U - 0.75) / 0.47) * 62.0
    Y = ((V - 0.5) / 0.96) * 14.84
    fl = shapes["fluke"]
    fpr = shapes["flipper_right"]
    fpl = shapes["flipper_left"]
    dots = projectile_dots(Xt, Y)
    stars = star_positions()

    def evaluate_top(X):
        bw = body_width(X)
        inside_b = (bw > 0.0) & (np.abs(Y) <= bw + 0.0001)
        rel = np.clip(np.abs(Y) / np.maximum(bw, 0.25), 0.0, 1.25)
        col = ramp(rel, [(0.0, "#112b66"), (0.55, "#0f2452"), (0.84, "#173e7b"), (1.0, "#2a66b2")])
        crown = np.exp(-0.5 * (Y / 2.8) ** 2)
        col = mix(col, "#1e4f9d", 0.22 * crown)
        head_hl = np.exp(-0.5 * (((X - 18.0) / 7.0) ** 2 + (Y / 2.2) ** 2))
        col = mix(col, "#4b94d5", 0.16 * head_hl)
        nz = organic_noise(X, Y, SEED + 41, 0.7)
        col = col * (1.0 + 0.055 * nz[..., None])
        sp = np.clip(dot_mask(X, Y, dots) * 0.9, 0.0, 1.0)
        for cx, cy, s, a in stars:
            sp = np.maximum(sp, star_mask(X, Y, cx, cy, s, a))
        col = mix(col, "#c9f4ff", sp * 0.9)
        th_f, r_f, R_f = theta_radius(fl["angles"], fl["R"], FLUKE_CENTER[0], FLUKE_CENTER[1], X, Y)
        in_fl = (r_f <= R_f) & (bw >= 0.0)
        fl_w = in_fl.astype(float) * (1.0 - smoothstep(-16.5, -13.0, X))
        fq = np.clip(r_f / np.maximum(R_f, 1e-9), 0.0, 1.0)
        frays = 0.5 + 0.5 * np.cos(th_f * 16.0 + 0.5 * np.sin(th_f * 3.0))
        fin = ramp(fq, [(0.0, "#1a4c98"), (0.5, "#2267b8"), (0.9, "#4a9be0"), (1.0, "#8fdcff")])
        fin = mix(fin, "#b9efff", 0.20 * frays * smoothstep(0.15, 0.95, fq))
        fin = mix(fin, "#0c2b60", 0.12 * (1.0 - frays) * smoothstep(0.2, 0.9, fq))
        rim_fl = in_fl.astype(float) * (1.0 - smoothstep(0.0, 0.55, R_f - r_f))
        hot_fl = in_fl.astype(float) * (1.0 - smoothstep(0.0, 0.20, R_f - r_f))
        fin = mix(fin, "#8fe2ff", 0.55 * rim_fl)
        fin = mix(fin, "#e2fcff", 0.85 * hot_fl)
        col = mix(col, fin, fl_w)
        fp_masks = []
        for fp in (fpr, fpl):
            u, v = local_uv(fp, X, Y)
            th_p, r_p, R_p = theta_radius(fp["angles"], fp["R"], 0.0, 0.0, u, v)
            in_fp = r_p <= R_p
            fq_p = np.clip(r_p / np.maximum(R_p, 1e-9), 0.0, 1.0)
            rayp = 0.5 + 0.5 * np.cos(th_p * 7.0 + 0.4)
            finp = ramp(fq_p, [(0.0, "#1a4c98"), (0.5, "#2470c2"), (0.9, "#57a9e6"), (1.0, "#9ee2ff")])
            finp = mix(finp, "#c2f1ff", 0.18 * rayp * smoothstep(0.15, 0.95, fq_p))
            rim_p = in_fp.astype(float) * (1.0 - smoothstep(0.0, 0.42, R_p - r_p))
            hot_p = in_fp.astype(float) * (1.0 - smoothstep(0.0, 0.16, R_p - r_p))
            finp = mix(finp, "#8fe2ff", 0.55 * rim_p)
            finp = mix(finp, "#e2fcff", 0.85 * hot_p)
            col = mix(col, finp, in_fp.astype(float))
            fp_masks.append((in_fp, rim_p, hot_p, rayp, fq_p))
        spout, spout_halo = spout_masks(X, Y)
        col = mix(col, "#0d2b5c", 0.35 * spout_halo * (1.0 - spout))
        col = mix(col, "#c9f5ff", np.clip(spout * 1.1, 0.0, 1.0))
        eb = bw - np.abs(Y)
        near_b = (bw > 0.0) & (np.abs(Y) <= bw + 0.4)
        rim_b = near_b.astype(float) * (1.0 - smoothstep(0.0, 0.62, eb))
        hot_b = near_b.astype(float) * (1.0 - smoothstep(0.0, 0.22, eb))
        col = mix(col, "#7fdcff", 0.58 * rim_b)
        col = mix(col, "#e6fdff", 0.90 * hot_b)
        for sgn in (1.0, -1.0):
            col = mix(col, "#f29ab8", 0.32 * ellipse_mask(X, Y, 18.2, 3.0 * sgn, 0.82, 0.42, 0.2))
        em = np.zeros_like(col)
        em += (rim_b ** 1.5)[..., None] * np.array([0.30, 0.70, 1.0])
        em += hot_b[..., None] * np.array([0.82, 0.96, 1.0]) * 0.9
        em += (rim_fl ** 1.5)[..., None] * np.array([0.30, 0.72, 1.0])
        em += hot_fl[..., None] * np.array([0.82, 0.96, 1.0]) * 0.9
        em += (0.22 * frays * smoothstep(0.5, 0.95, fq) * fl_w)[..., None] * np.array([0.25, 0.62, 1.0])
        for in_fp, rim_p, hot_p, rayp, fq_p in fp_masks:
            em += (rim_p ** 1.5)[..., None] * np.array([0.30, 0.72, 1.0])
            em += hot_p[..., None] * np.array([0.82, 0.96, 1.0]) * 0.9
            em += (0.18 * rayp * smoothstep(0.5, 0.95, fq_p) * in_fp.astype(float))[..., None] * np.array([0.25, 0.62, 1.0])
        em += sp[..., None] * np.array([0.55, 0.89, 1.0]) * 0.8
        em += spout[..., None] * np.array([0.58, 0.88, 1.0]) * 0.95
        em += spout_halo[..., None] * np.array([0.18, 0.45, 0.85]) * 0.35
        em = np.clip(em, 0.0, 1.0)
        for sgn in (1.0, -1.0):
            cx, cy = 22.6, 2.30 * sgn
            col = mix(col, "#071630", ellipse_mask(X, Y, cx, cy, 1.25, 1.34))
            col = mix(col, "#f4fcff", ellipse_mask(X, Y, cx, cy, 1.16, 1.25))
            ny = (Y - cy) / 1.07
            iris_col = ramp((ny + 1.0) * 0.5, [(0.0, "#77dcff"), (0.42, "#2c86d9"), (1.0, "#102a61")])
            iris_m = ellipse_mask(X, Y, cx, cy, 0.97, 1.07)
            col = mix(col, iris_col, iris_m)
            col = mix(col, "#06122d", ellipse_mask(X, Y, cx, cy, 0.48, 0.62))
            col = mix(col, "#ffffff", circle_mask(X, Y, cx - 0.28, cy - 0.40 * sgn, 0.27, 0.2))
            col = mix(col, "#ffffff", circle_mask(X, Y, cx + 0.33, cy + 0.36 * sgn, 0.12, 0.2))
        left = quad_points((26.2, -0.05), (26.95, -0.72), (27.7, -0.05), 14)
        right = left * np.array([1.0, -1.0])
        mouth = np.maximum(stroke_mask(X, Y, left, 0.085), stroke_mask(X, Y, right, 0.085))
        col = mix(col, "#081733", np.clip(mouth * 1.15, 0.0, 1.0))
        return np.clip(col, 0.0, 1.0), em

    def evaluate_bottom(X):
        bw = body_width(X)
        inside_b = (bw > 0.0) & (np.abs(Y) <= bw + 0.0001)
        rel = np.clip(np.abs(Y) / np.maximum(bw, 0.25), 0.0, 1.25)
        col = ramp(rel, [(0.0, "#eefaff"), (0.4, "#cdeeff"), (0.75, "#9dd5f3"), (1.0, "#6bb3e2")])
        win = smoothstep(-10.0, -3.0, X) * (1.0 - smoothstep(23.0, 29.5, X))
        groove = np.zeros_like(X, dtype=float)
        for k in (0.9, 1.8, 2.7, 3.6):
            groove = np.maximum(groove, np.exp(-0.5 * ((np.abs(Y) - k) / 0.11) ** 2))
        col = mix(col, "#5c9fd4", 0.50 * np.clip(groove * win * inside_b.astype(float), 0.0, 1.0))
        nz = organic_noise(X, Y, SEED + 47, 0.7)
        col = col * (1.0 + 0.04 * nz[..., None])
        th_f, r_f, R_f = theta_radius(fl["angles"], fl["R"], FLUKE_CENTER[0], FLUKE_CENTER[1], X, Y)
        in_fl = (r_f <= R_f) & (bw >= 0.0)
        fl_w = in_fl.astype(float) * (1.0 - smoothstep(-16.5, -13.0, X))
        fq = np.clip(r_f / np.maximum(R_f, 1e-9), 0.0, 1.0)
        frays = 0.5 + 0.5 * np.cos(th_f * 16.0 + 0.5 * np.sin(th_f * 3.0))
        fin = ramp(fq, [(0.0, "#285f9f"), (0.5, "#4689c3"), (0.9, "#85c5ea"), (1.0, "#c0ebff")])
        fin = mix(fin, "#e6f8ff", 0.18 * frays * smoothstep(0.15, 0.95, fq))
        fin = mix(fin, "#16457c", 0.12 * (1.0 - frays) * smoothstep(0.2, 0.9, fq))
        rim_fl = in_fl.astype(float) * (1.0 - smoothstep(0.0, 0.55, R_f - r_f))
        fin = mix(fin, "#c8f2ff", 0.55 * rim_fl)
        col = mix(col, fin, fl_w)
        fp_masks = []
        for fp in (fpr, fpl):
            u, v = local_uv(fp, X, Y)
            th_p, r_p, R_p = theta_radius(fp["angles"], fp["R"], 0.0, 0.0, u, v)
            in_fp = r_p <= R_p
            fq_p = np.clip(r_p / np.maximum(R_p, 1e-9), 0.0, 1.0)
            rayp = 0.5 + 0.5 * np.cos(th_p * 7.0 + 0.4)
            finp = ramp(fq_p, [(0.0, "#2e68a8"), (0.55, "#6baad8"), (0.9, "#a8daf4"), (1.0, "#d6f4ff")])
            finp = mix(finp, "#eefaff", 0.15 * rayp * smoothstep(0.15, 0.95, fq_p))
            rim_p = in_fp.astype(float) * (1.0 - smoothstep(0.0, 0.42, R_p - r_p))
            finp = mix(finp, "#c8f2ff", 0.55 * rim_p)
            col = mix(col, finp, in_fp.astype(float))
            fp_masks.append((in_fp, rim_p, rayp, fq_p))
        eb = bw - np.abs(Y)
        near_b = (bw > 0.0) & (np.abs(Y) <= bw + 0.4)
        rim_b = near_b.astype(float) * (1.0 - smoothstep(0.0, 0.62, eb))
        hot_b = near_b.astype(float) * (1.0 - smoothstep(0.0, 0.22, eb))
        col = mix(col, "#b6edff", 0.55 * rim_b)
        col = mix(col, "#f2feff", 0.90 * hot_b)
        dots_b = [(dx, dy + (0.0 if i % 2 else 0.0), s, a * 0.7) for i, (dx, dy, s, a) in enumerate(dots[:12])]
        sp = np.clip(dot_mask(X, Y, dots_b), 0.0, 1.0)
        col = mix(col, "#f2fdff", 0.55 * sp)
        em = np.zeros_like(col)
        em += (rim_b ** 1.5)[..., None] * np.array([0.24, 0.58, 0.92]) * 0.8
        em += hot_b[..., None] * np.array([0.75, 0.92, 1.0]) * 0.8
        em += (rim_fl ** 1.5)[..., None] * np.array([0.24, 0.58, 0.92]) * 0.7
        em += (0.13 * frays * smoothstep(0.5, 0.95, fq) * fl_w)[..., None] * np.array([0.25, 0.62, 1.0])
        for in_fp, rim_p, rayp, fq_p in fp_masks:
            em += (rim_p ** 1.5)[..., None] * np.array([0.24, 0.58, 0.92]) * 0.7
            em += (0.12 * rayp * smoothstep(0.5, 0.95, fq_p) * in_fp.astype(float))[..., None] * np.array([0.25, 0.62, 1.0])
        em += sp[..., None] * np.array([0.50, 0.85, 1.0]) * 0.4
        em = np.clip(em, 0.0, 1.0)
        return np.clip(col, 0.0, 1.0), em

    col_t, em_t = evaluate_top(Xt)
    col_b, em_b = evaluate_bottom(Xb)
    sel = (U < 0.5)[..., None]
    base = np.where(sel, col_t, col_b)
    emis = np.where(sel, em_t, em_b)
    return base, emis

PREVIEW_ROLES = (
    ("预览/00_overview.png", "总览：鲸尾刃与鲸鱼弹近景"),
    ("预览/01_whale_tail_hero_closeup.png", "鲸尾刃单刃 3/4 近景"),
    ("预览/02_whale_tail_topdown_closeup.png", "鲸尾刃俯视正投影近景"),
    ("预览/03_whale_tail_topdown_before_after.png", "俯视前后对照：现役有柄 SM_Scythe 与候选鲸尾刃"),
    ("预览/04_whale_tail_formation_2_3_4_topdown.png", "2/3/4 刃等角排布俯视"),
    ("预览/05_whale_projectile_hero_closeup.png", "小鲸鱼弹 3/4 近景"),
    ("预览/06_whale_projectile_topdown_size_compare.png", "鲸鱼弹俯视大小对照：现役 SM_Bullet 与候选鲸鱼弹"),
    ("预览/07_whale_projectile_flight.png", "鲸鱼弹朝 +X 飞行示意"),
    ("预览/08_game_camera_overview.png", "游戏镜头近似总览：4 刃环绕与发射鲸鱼弹"),
    ("预览/09_texture_overview.png", "四张纹理与结构速览"),
)


def save_png(arr, path):
    arr = np.asarray(arr, dtype=float)
    Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(path, optimize=True)


def to_jsonable(v):
    if isinstance(v, dict):
        return {str(k): to_jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_jsonable(x) for x in v]
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.ndarray):
        return to_jsonable(v.tolist())
    return v


def sha256(path):
    return checker.sha256(path)


def texture_asset(path, name):
    st = checker.texture_stats(path)
    return {
        "path": name, "sha256": sha256(path), "bytes": path.stat().st_size,
        "width": st["width"], "height": st["height"], "format": "RGB",
        "stats": {"mean_lum": round(st["mean_lum"], 3), "std_lum": round(st["std_lum"], 3), "unique_colors": st["unique_colors"], "bright_fraction_160": round(st["bright_fraction_160"], 4), "max_lum": round(st["max_lum"], 3), "rgb_mean": [round(v, 2) for v in st["rgb_mean"]]},
    }


def obj_asset(path, name, mb):
    return {
        "path": name, "sha256": sha256(path), "bytes": path.stat().st_size,
        "triangles": len(mb.faces), "positions": len(mb.positions), "uvs": len(mb.uvs), "normals": len(mb.normals), "material_slots": 1,
    }


def reference_prompts():
    known = (
        ("D02_道具_鲸鱼尾", "D02_道具_鲸鱼尾.json", "1e3db03fecf82e03c757c6eec6ebe91f1b4a2a414ae7fd5371881c4ca01319eb"),
        ("D05_道具_围裙鲸鱼刺绣", "D05_道具_围裙鲸鱼刺绣.json", "2f22b3a8842713162132396f9fb582ec89a4c1ab99b3f292de7c1259d1c13370"),
    )
    prompts = []
    for pid, name, digest in known:
        path = REFERENCE_DIR / "提示词" / name
        actual = sha256(path) if path.is_file() else digest
        prompts.append({"id": pid, "file": name, "sha256": actual})
    return prompts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models-only", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    blade_shape = build_blade_shape()
    proj_shapes = build_projectile_shapes()
    mb_blade = build_blade_obj(blade_shape)
    mb_proj = build_projectile_obj(proj_shapes)
    blade_path = OUT / "SM_WhaleTailBlade_Candidate.obj"
    proj_path = OUT / "SM_WhaleProjectile_Candidate.obj"
    mb_blade.write_obj(blade_path, BLADE_OBJ, BLADE_MAT)
    mb_proj.write_obj(proj_path, PROJ_OBJ, PROJ_MAT)
    print("models triangle counts: blade=%d projectile=%d" % (len(mb_blade.faces), len(mb_proj.faces)), flush=True)
    mesh_blade = checker.load_obj(blade_path)
    mesh_proj = checker.load_obj(proj_path)
    topo_blade = checker.topology_report(mesh_blade)
    topo_proj = checker.topology_report(mesh_proj)
    shape_blade = checker.blade_shape_checks(mesh_blade)
    shape_proj = checker.projectile_shape_checks(mesh_proj)
    lo_b, hi_b = checker.mesh_bounds(mesh_blade)
    lo_p, hi_p = checker.mesh_bounds(mesh_proj)
    print("blade bounds", np.round(lo_b, 3).tolist(), np.round(hi_b, 3).tolist(), "topo", {k: topo_blade[k] for k in ("components", "boundary_edges", "non_manifold_edges", "inconsistent_edges", "euler", "degenerate_faces", "signed_volume")}, flush=True)
    print("projectile bounds", np.round(lo_p, 3).tolist(), np.round(hi_p, 3).tolist(), "topo", {k: topo_proj[k] for k in ("components", "boundary_edges", "non_manifold_edges", "inconsistent_edges", "euler", "degenerate_faces", "signed_volume")}, flush=True)
    for key, (ok, detail) in shape_blade["checks"].items():
        print("blade shape", "PASS" if ok else "FAIL", key, detail, flush=True)
    for key, (ok, detail) in shape_proj["checks"].items():
        print("projectile shape", "PASS" if ok else "FAIL", key, detail, flush=True)
    blade_paths = {
        "base": OUT / "T_WhaleTailBlade_Candidate_BaseColor.png",
        "emis": OUT / "T_WhaleTailBlade_Candidate_Emissive.png",
        "base_name": "T_WhaleTailBlade_Candidate_BaseColor.png",
        "emis_name": "T_WhaleTailBlade_Candidate_Emissive.png",
    }
    proj_paths = {
        "base": OUT / "T_WhaleProjectile_Candidate_BaseColor.png",
        "emis": OUT / "T_WhaleProjectile_Candidate_Emissive.png",
        "base_name": "T_WhaleProjectile_Candidate_BaseColor.png",
        "emis_name": "T_WhaleProjectile_Candidate_Emissive.png",
    }
    if not args.models_only:
        bc, ec = blade_textures(blade_shape)
        save_png(bc, blade_paths["base"])
        save_png(ec, blade_paths["emis"])
        bc, ec = projectile_textures(proj_shapes)
        save_png(bc, proj_paths["base"])
        save_png(ec, proj_paths["emis"])
        print("textures written", flush=True)
    if not blade_paths["base"].is_file() or not proj_paths["base"].is_file():
        print("textures missing; rerun without --models-only", flush=True)
        return 1
    assets = {
        "blade_obj": obj_asset(blade_path, blade_path.name, mb_blade),
        "blade_basecolor": texture_asset(blade_paths["base"], blade_paths["base_name"]),
        "blade_emissive": texture_asset(blade_paths["emis"], blade_paths["emis_name"]),
        "projectile_obj": obj_asset(proj_path, proj_path.name, mb_proj),
        "projectile_basecolor": texture_asset(proj_paths["base"], proj_paths["base_name"]),
        "projectile_emissive": texture_asset(proj_paths["emis"], proj_paths["emis_name"]),
    }
    uv_blade = checker.uv_report(mesh_blade)
    uv_proj = checker.uv_report(mesh_proj)
    mapped_b = checker.mapped_color_report(mesh_blade, blade_paths["base"])
    mapped_p = checker.mapped_color_report(mesh_proj, proj_paths["base"])
    active = {
        "scythe": {
            "mesh": "/Game/Game/Weapons/SM_Scythe.SM_Scythe", "material": "/Game/Game/Weapons/M_Scythe.M_Scythe",
            "source_obj": "设计/美术/武器源/SM_Scythe.obj", "source_obj_sha256": checker.ACTIVE_HASHES["设计/美术/武器源/SM_Scythe.obj"],
            "source_texture": "设计/美术/武器源/T_Scythe_BaseColor.png", "source_texture_sha256": checker.ACTIVE_HASHES["设计/美术/武器源/T_Scythe_BaseColor.png"],
            "engine_mesh_uasset": "Content/Game/Weapons/SM_Scythe.uasset", "engine_mesh_uasset_sha256": checker.ACTIVE_HASHES["Content/Game/Weapons/SM_Scythe.uasset"],
            "bounds_min_cm": [float(v) for v in checker.BLADE_EXPECTED_MIN], "bounds_max_cm": [float(v) for v in checker.BLADE_EXPECTED_MAX],
        },
        "bullet": {
            "mesh": "/Game/Game/Weapons/SM_Bullet.SM_Bullet", "material": "/Game/Game/Weapons/M_Bullet.M_Bullet",
            "source_obj": "设计/美术/武器源/SM_Bullet.obj", "source_obj_sha256": checker.ACTIVE_HASHES["设计/美术/武器源/SM_Bullet.obj"],
            "source_texture": "设计/美术/武器源/T_Bullet_BaseColor.png", "source_texture_sha256": checker.ACTIVE_HASHES["设计/美术/武器源/T_Bullet_BaseColor.png"],
            "engine_mesh_uasset": "Content/Game/Weapons/SM_Bullet.uasset", "engine_mesh_uasset_sha256": checker.ACTIVE_HASHES["Content/Game/Weapons/SM_Bullet.uasset"],
            "bounds_min_cm": [float(v) for v in checker.PROJECTILE_EXPECTED_MIN], "bounds_max_cm": [float(v) for v in checker.PROJECTILE_EXPECTED_MAX],
        },
        "note": "现役网格和源文件只读；uasset 仅记录哈希，未导入、未替换、未删除。",
    }
    manifest = {
        "schema": "bigfish-r6-136-whale-candidate-v1",
        "ticket": "136",
        "revision": "whale-tail orbiting blade and whale-shaped projectile",
        "branch": "r6/136-whale-weapon",
        "base_commit": "16b87ba",
        "status": "candidate_pending_user_visual_review",
        "created": "2026-12-21",
        "license": "CC0-1.0",
        "origin": "procedural, project original; numpy + Pillow; no external download, no online generative model",
        "generator": "python Tools/gen_whale_weapon_candidates.py",
        "renderer": "python Tools/render_whale_weapon_previews.py",
        "checker": "python Tools/whale_weapon_candidate_check.py",
        "generator_seed": SEED,
        "not_imported": True,
        "units": "cm",
        "axes": "UE coordinates: +X forward (whale-tail fluke lobe tips and whale nose), +Y right, +Z up; pivot and AABB match active SM_Scythe and SM_Bullet",
        "supersedes": "R6_136 no-handle crescent candidate rejected by the user on 2026-12-21; this revision shows whale designs only and copies no crescent asset or preview",
        "visual_review": {"required": True, "gate": "candidate_pending_user_visual_review", "note": "离线渲染只证明文件存在且可读，造型与配色是否通过由用户目视决定"},
        "reference": {
            "directory": str(REFERENCE_DIR),
            "prompts": reference_prompts(),
            "images_directly_viewed": False,
            "note": "本候选会话的模型不支持图像输入，未直接目视设定图 JPG；按用户允许的方式读取 D02、D05 提示词文本作为造型与配色依据。是否贴近参考图仍待用户目视确认。",
        },
        "active_reference": active,
        "materials": {
            "blade": {"name": BLADE_MAT, "basecolor": "T_WhaleTailBlade_Candidate_BaseColor", "emissive": "T_WhaleTailBlade_Candidate_Emissive", "metallic": 0.10, "roughness": 0.34, "emissive_strength": 1.5, "shading_model": "DefaultLit", "blend_mode": "Opaque", "intent_only": True, "note": "候选材质意图，未在引擎创建或导入"},
            "projectile": {"name": PROJ_MAT, "basecolor": "T_WhaleProjectile_Candidate_BaseColor", "emissive": "T_WhaleProjectile_Candidate_Emissive", "metallic": 0.05, "roughness": 0.30, "emissive_strength": 1.3, "shading_model": "DefaultLit", "blend_mode": "Opaque", "intent_only": True, "note": "候选材质意图，未在引擎创建或导入"},
        },
        "design": {
            "whale_tail_blade": {
                "form": "single organic whale-tail fluke with a tapered peduncle; no handle, grip, guard, pommel, leather wrap or detached crescent",
                "lobes": "two horizontal fluke lobes with a deep central notch opening toward +X",
                "local_axes": "+X toward fluke lobe tips, +Y right, +Z up; pivot keeps active SM_Scythe placement",
                "silhouette": shape_blade["metrics"],
            },
            "whale_projectile": {
                "form": "chibi blue whale: rounded head toward +X, oval body, side flippers, tapered peduncle, two horizontal rear fluke lobes",
                "face": "painted large eyes, cheek blush, small w mouth and a three-jet water spout on the back; no text or logos",
                "belly": "pale blue underside with longitudinal ventral pleats",
                "local_axes": "+X toward nose, +Y right, +Z up; pivot keeps active SM_Bullet placement",
                "silhouette": shape_proj["metrics"],
            },
        },
        "assets": assets,
        "meshes": {
            "whale_tail_blade": {
                "obj": blade_path.name, "triangles": len(mb_blade.faces), "positions": len(mb_blade.positions),
                "bounds_min_cm": [round(float(v), 4) for v in lo_b], "bounds_max_cm": [round(float(v), 4) for v in hi_b],
                "size_cm": [round(float(v), 4) for v in (hi_b - lo_b)],
                "solid": {"components": topo_blade["components"], "boundary_edges": topo_blade["boundary_edges"], "non_manifold_edges": topo_blade["non_manifold_edges"], "inconsistent_edges": topo_blade["inconsistent_edges"], "euler_characteristic": topo_blade["euler"], "degenerate_faces": topo_blade["degenerate_faces"], "welded_vertices": topo_blade["vertices"], "volume_cm3": round(topo_blade["signed_volume"], 2), "projected_area_cm2": round(shape_blade["metrics"]["projected_area_cm2"], 2)},
                "shape": shape_blade["metrics"], "shape_checks": {k: bool(v[0]) for k, v in shape_blade["checks"].items()},
                "uv": uv_blade, "mapped_basecolor": mapped_b,
            },
            "whale_projectile": {
                "obj": proj_path.name, "triangles": len(mb_proj.faces), "positions": len(mb_proj.positions),
                "bounds_min_cm": [round(float(v), 4) for v in lo_p], "bounds_max_cm": [round(float(v), 4) for v in hi_p],
                "size_cm": [round(float(v), 4) for v in (hi_p - lo_p)],
                "solid": {"components": topo_proj["components"], "boundary_edges": topo_proj["boundary_edges"], "non_manifold_edges": topo_proj["non_manifold_edges"], "inconsistent_edges": topo_proj["inconsistent_edges"], "euler_characteristic": topo_proj["euler"], "degenerate_faces": topo_proj["degenerate_faces"], "welded_vertices": topo_proj["vertices"], "volume_cm3": round(topo_proj["signed_volume"], 2), "projected_area_cm2": round(shape_proj["metrics"]["projected_area_cm2"], 2)},
                "shells": ["body loft", "horizontal fluke", "right flipper", "left flipper"],
                "shape": shape_proj["metrics"], "shape_checks": {k: bool(v[0]) for k, v in shape_proj["checks"].items()},
                "uv": uv_proj, "mapped_basecolor": mapped_p,
            },
        },
        "textures": {
            "blade_basecolor": assets["blade_basecolor"]["stats"], "blade_emissive": assets["blade_emissive"]["stats"],
            "projectile_basecolor": assets["projectile_basecolor"]["stats"], "projectile_emissive": assets["projectile_emissive"]["stats"],
            "note": "1024x1024 RGB：左半为背侧平面投影，右半为腹侧平面投影；基色 + 自发光候选，未在引擎创建材质",
        },
        "uv_layout": {
            "atlas": "u 0..0.5 背侧，u 0.5..1 腹侧；v 沿局部 +X；平面投影按世界厘米坐标程序化上色",
            "blade": "背侧深蓝尾鳍、浅蓝鳍条细纹与冰蓝边缘；腹侧较浅并保留鳍条",
            "projectile": "背侧深蓝小鲸鱼、眼睛、腮红、小嘴、背部喷水纹；腹侧浅蓝白并带纵向腹褶纹",
        },
        "orbit_preview_contract": {
            "radius_cm": 140.0, "angular_speed_deg_s": 180.0, "counts": [2, 3, 4],
            "slot_rule": "SlotAngle = 360 / Total * Index", "index_base": 0,
            "yaw_rule_at_orbit_angle_0": "TangentYaw = SlotAngle + 90 (positive angular speed)",
            "source": "Tools/formal_defaults.py OrbitBladeRadius=140.0 / OrbitBladeAngularSpeed=180.0；BigFishWeaponBase.cpp Tick 的 TangentYaw；BigFishWeaponLibrary.cpp 的 SlotAngle=360/Total*Index；仅用于预览，未改动游戏逻辑",
        },
        "previews": [{"path": rel, "role": role} for rel, role in PREVIEW_ROLES],
        "source_record": "SOURCE_RECORD.md",
        "not_done": ["未导入 UE", "未修改 Content/Config/Source", "未替换或删除现役 SM_Scythe 或 SM_Bullet", "未跑引擎门禁或 PIE", "未合并、未 push、未改 GitHub issue"],
        "pending": ["用户目视确认鲸尾刃俯视轮廓：弯分叉尾叶加收窄尾柄，且不像有柄镰刀或普通月牙", "用户目视确认鲸尾刃近景配色、鳍面细纹与边缘高光", "用户目视确认 2/3/4 刃等角排布与俯视可读性", "用户目视确认小鲸鱼弹近景、俯视大小关系与 +X 飞行方向", "通过后才导入、接线、做实机截图并清理旧资产"],
    }
    manifest = to_jsonable(manifest)
    (OUT / "candidate_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("manifest written: %s" % (OUT / "candidate_manifest.json"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
