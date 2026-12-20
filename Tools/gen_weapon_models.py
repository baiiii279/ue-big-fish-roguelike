import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "设计" / "美术" / "武器源"


class Mesh:
    def __init__(self):
        self.verts = []
        self.uvs = []
        self.normals = []
        self.faces = []

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2):
        a = np.array(p1, dtype=float) - np.array(p0, dtype=float)
        b = np.array(p2, dtype=float) - np.array(p0, dtype=float)
        n = np.cross(a, b)
        length = float(np.linalg.norm(n))
        if length < 1e-9:
            return
        n = n / length
        base = len(self.verts)
        for p, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            self.verts.append((float(p[0]), float(p[1]), float(p[2])))
            self.uvs.append((float(uv[0]), float(uv[1])))
            self.normals.append((float(n[0]), float(n[1]), float(n[2])))
        self.faces.append((base + 1, base + 2, base + 3))

    def add_quad(self, p0, p1, p2, p3, uv0, uv1, uv2, uv3):
        self.add_tri(p0, p1, p2, uv0, uv1, uv2)
        self.add_tri(p0, p2, p3, uv0, uv2, uv3)


def add_mesh(dst, src):
    base = len(dst.verts)
    dst.verts += src.verts
    dst.uvs += src.uvs
    dst.normals += src.normals
    dst.faces += [(a + base, b + base, c + base) for a, b, c in src.faces]


def orient_part(mesh, center):
    out = Mesh()
    c0 = np.array(center, dtype=float)
    for f in mesh.faces:
        p = [np.array(mesh.verts[i - 1], dtype=float) for i in f]
        uv = [mesh.uvs[i - 1] for i in f]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        c = (p[0] + p[1] + p[2]) / 3.0
        if float(np.dot(n, c - c0)) < 0:
            out.add_tri(p[0], p[2], p[1], uv[0], uv[2], uv[1])
        else:
            out.add_tri(p[0], p[1], p[2], uv[0], uv[1], uv[2])
    return out


def revolve(rings, sides, band, phase=0.0):
    mesh = Mesh()
    u0, u1 = band
    for i in range(len(rings) - 1):
        x0, r0 = rings[i]
        x1, r1 = rings[i + 1]
        t0 = i / float(len(rings) - 1)
        t1 = (i + 1) / float(len(rings) - 1)
        for k in range(sides):
            a0 = 2.0 * math.pi * (k / float(sides)) + phase
            a1 = 2.0 * math.pi * ((k + 1) / float(sides)) + phase
            p0 = (x0, math.cos(a0) * r0, math.sin(a0) * r0)
            p1 = (x0, math.cos(a1) * r0, math.sin(a1) * r0)
            p2 = (x1, math.cos(a1) * r1, math.sin(a1) * r1)
            p3 = (x1, math.cos(a0) * r1, math.sin(a0) * r1)
            uv0 = (u0 + (u1 - u0) * k / float(sides), t0)
            uv1 = (u0 + (u1 - u0) * (k + 1) / float(sides), t0)
            uv2 = (u0 + (u1 - u0) * (k + 1) / float(sides), t1)
            uv3 = (u0 + (u1 - u0) * k / float(sides), t1)
            mesh.add_quad(p0, p1, p2, p3, uv0, uv1, uv2, uv3)
    for idx in (0, len(rings) - 1):
        x0, r0 = rings[idx]
        if r0 <= 1e-6:
            continue
        c = (x0, 0.0, 0.0)
        for k in range(sides):
            a0 = 2.0 * math.pi * (k / float(sides)) + phase
            a1 = 2.0 * math.pi * ((k + 1) / float(sides)) + phase
            p1 = (x0, math.cos(a0) * r0, math.sin(a0) * r0)
            p2 = (x0, math.cos(a1) * r0, math.sin(a1) * r0)
            mesh.add_tri(c, p1, p2, ((u0 + u1) * 0.5, 0.5), (u0 + 0.25 * (u1 - u0), 0.5), (u1 - 0.25 * (u1 - u0), 0.5))
    return mesh


def part(rings, sides, band, phase, center):
    return orient_part(revolve(rings, sides, band, phase), center)


def add_z_quad(mesh, p0, p1, p2, p3, uv0, uv1, uv2, uv3, want_z):
    n = np.cross(np.array(p1, dtype=float) - np.array(p0, dtype=float), np.array(p2, dtype=float) - np.array(p0, dtype=float))
    if n[2] * want_z < 0:
        mesh.add_quad(p0, p3, p2, p1, uv0, uv3, uv2, uv1)
    else:
        mesh.add_quad(p0, p1, p2, p3, uv0, uv1, uv2, uv3)


def build_scythe():
    m = Mesh()
    wood = (0.105, 0.445)
    leather = (0.008, 0.095)
    steel = (0.455, 0.795)
    iron = (0.805, 0.895)
    gold = (0.905, 0.995)
    add_mesh(m, part([(-72.0, 4.0), (-30.0, 4.8), (24.0, 4.4), (28.0, 4.0)], 8, wood, math.pi / 8.0, (-22.0, 0.0, 0.0)))
    add_mesh(m, part([(-79.5, 0.8), (-72.0, 4.2)], 8, iron, math.pi / 8.0, (-75.0, 0.0, 0.0)))
    add_mesh(m, part([(-22.0, 5.6), (12.0, 5.6)], 10, leather, math.pi / 10.0, (-5.0, 0.0, 0.0)))
    add_mesh(m, part([(-24.5, 6.3), (-22.0, 6.3)], 10, gold, math.pi / 10.0, (-23.25, 0.0, 0.0)))
    add_mesh(m, part([(12.0, 6.3), (14.5, 6.3)], 10, gold, math.pi / 10.0, (13.25, 0.0, 0.0)))
    add_mesh(m, part([(22.5, 6.0), (25.0, 8.0), (34.0, 8.0), (37.0, 6.0)], 8, iron, math.pi / 8.0, (30.0, 0.0, 0.0)))

    cx = 26.0
    r_out = 62.0
    theta_max = math.radians(48.0)
    segments = 12
    ridge_z = 3.2
    rim_frac = 0.62
    rows = []
    for i in range(segments + 1):
        th = -theta_max + 2.0 * theta_max * i / float(segments)
        taper = math.cos(th / theta_max * math.pi * 0.5)
        r_in = r_out - 12.0 * taper
        r_mid = r_in + (r_out - r_in) * rim_frac
        z = ridge_z * taper
        t = 0.02 + 0.96 * i / float(segments)
        rows.append({
            "in": (cx + math.cos(th) * r_in, math.sin(th) * r_in, 0.0),
            "mid_top": (cx + math.cos(th) * r_mid, math.sin(th) * r_mid, z),
            "mid_bot": (cx + math.cos(th) * r_mid, math.sin(th) * r_mid, -z),
            "out": (cx + math.cos(th) * r_out, math.sin(th) * r_out, 0.0),
            "u_in": (steel[0] + 0.008, t),
            "u_mid": (steel[0] + (steel[1] - steel[0]) * rim_frac, t),
            "u_out": (steel[1] - 0.004, t),
        })
    for i in range(segments):
        a = rows[i]
        b = rows[i + 1]
        for mid_key, want in (("mid_top", 1.0), ("mid_bot", -1.0)):
            add_z_quad(m, a["in"], a[mid_key], b[mid_key], b["in"], a["u_in"], a["u_mid"], b["u_mid"], b["u_in"], want)
            add_z_quad(m, a[mid_key], a["out"], b["out"], b[mid_key], a["u_mid"], a["u_out"], b["u_out"], b["u_mid"], want)
    return m


def build_bullet():
    m = Mesh()
    brass = (0.01, 0.41)
    copper = (0.425, 0.715)
    glow = (0.725, 0.875)
    dark = (0.885, 0.995)
    for rings, sides, band, phase, center in (
        ([(-30.0, 5.0), (-26.0, 5.0)], 10, dark, math.pi / 10.0, (-28.0, 0.0, 0.0)),
        ([(-26.0, 7.8), (-23.0, 6.8), (-21.0, 6.4)], 10, dark, math.pi / 10.0, (-23.0, 0.0, 0.0)),
        ([(-21.0, 6.4), (-8.0, 6.4), (5.0, 6.2)], 10, brass, math.pi / 10.0, (-8.0, 0.0, 0.0)),
        ([(5.0, 6.8), (7.0, 6.8)], 10, glow, math.pi / 10.0, (6.0, 0.0, 0.0)),
        ([(7.0, 6.2), (16.0, 6.2), (21.0, 5.4), (26.0, 3.6), (30.0, 1.4), (32.0, 0.05)], 10, copper, math.pi / 10.0, (17.0, 0.0, 0.0)),
    ):
        add_mesh(m, part(rings, sides, band, phase, center))
    return m


def write_obj(mesh, path, name, material):
    lines = ["o " + name, "usemtl " + material]
    for v in mesh.verts:
        lines.append("v %.4f %.4f %.4f" % v)
    for uv in mesh.uvs:
        lines.append("vt %.5f %.5f" % uv)
    for n in mesh.normals:
        lines.append("vn %.5f %.5f %.5f" % n)
    for a, b, c in mesh.faces:
        lines.append("f %d/%d/%d %d/%d/%d %d/%d/%d" % (a, a, a, b, b, b, c, c, c))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def make_scythe_texture():
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = (xx + 0.5) / size
    v = (yy + 0.5) / size
    rng = np.random.default_rng(12901)
    noise = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    img = np.zeros((size, size, 3), dtype=np.float32)
    leather = u < 0.10
    wrap = 0.86 + 0.14 * np.sin(2.0 * np.pi * (v * 9.0 + u * 2.2))
    stitch = np.exp(-((u - 0.05) / 0.006) ** 2)
    col = np.stack([0.26 * wrap + 0.16 * stitch, 0.165 * wrap + 0.11 * stitch, 0.10 * wrap + 0.06 * stitch], axis=-1)
    img[leather] = col[leather]
    wood = (u >= 0.10) & (u < 0.45)
    grain = 0.11 * np.sin(2.0 * np.pi * (u * 34.0 + 0.25 * np.sin(v * 9.0))) + 0.06 * np.sin(2.0 * np.pi * (u * 88.0 + v * 2.5))
    bands = 1.0 - 0.16 * np.exp(-((np.mod(v * 5.0, 1.0) - 0.5) / 0.10) ** 2)
    wb = bands * (1.0 + grain) + noise * 0.012
    wcol = np.stack([0.47 * wb, 0.285 * wb, 0.135 * wb], axis=-1)
    img[wood] = wcol[wood]
    steel = (u >= 0.45) & (u < 0.80)
    t = np.clip((u - 0.45) / 0.35, 0.0, 1.0)
    lum = 0.34 + 0.48 * t ** 0.85 + 0.10 * np.sin(2.0 * np.pi * (v * 3.0 + t * 1.4)) + 0.045 * np.sin(2.0 * np.pi * (v * 11.0 - t * 0.7))
    rim = smoothstep(0.90, 0.99, t)
    lum = lum * (1.0 - rim) + 0.97 * rim
    scol = np.stack([lum * 0.89, lum * 0.95, lum * 1.03], axis=-1)
    img[steel] = scol[steel]
    iron = (u >= 0.80) & (u < 0.90)
    ib = 0.24 + 0.05 * np.sin(2.0 * np.pi * v * 6.0) + noise * 0.02
    icol = np.stack([ib * 0.95, ib * 1.0, ib * 1.12], axis=-1)
    for rv in (0.22, 0.68):
        d = np.sqrt(((u - 0.852) / 0.011) ** 2 + ((v - rv) / 0.030) ** 2)
        rivet = np.exp(-d ** 2)
        icol += rivet[..., None] * np.array([0.30, 0.31, 0.34], dtype=np.float32)
    img[iron] = icol[iron]
    gold = u >= 0.90
    gb = 0.88 + 0.12 * np.sin(2.0 * np.pi * (v * 4.0 + u * 3.0))
    gcol = np.stack([0.83 * gb, 0.63 * gb, 0.24 * gb], axis=-1)
    img[gold] = gcol[gold]
    img = np.clip(img, 0.0, 1.0)
    return Image.fromarray((img * 255.0 + 0.5).astype(np.uint8), "RGB")


def make_bullet_texture():
    size = 256
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = (xx + 0.5) / size
    v = (yy + 0.5) / size
    rng = np.random.default_rng(12902)
    noise = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    img = np.zeros((size, size, 3), dtype=np.float32)
    brass = u < 0.42
    sh = 0.80 + 0.20 * np.sin(np.pi * np.clip(u / 0.42, 0.0, 1.0))
    ridges = 1.0 + 0.10 * np.sin(2.0 * np.pi * v * 11.0) - 0.18 * np.exp(-((np.mod(v * 4.0, 1.0) - 0.08) / 0.035) ** 2)
    b = sh * ridges + noise * 0.012
    col = np.stack([0.86 * b, 0.65 * b, 0.25 * b], axis=-1)
    img[brass] = col[brass]
    copper = (u >= 0.42) & (u < 0.72)
    sh = 0.80 + 0.20 * np.sin(np.pi * np.clip((u - 0.42) / 0.30, 0.0, 1.0))
    streak = 1.0 + 0.08 * np.sin(2.0 * np.pi * (v * 7.0 + u * 4.0))
    cb = sh * streak + noise * 0.012
    ccol = np.stack([0.88 * cb, 0.36 * cb, 0.17 * cb], axis=-1)
    img[copper] = ccol[copper]
    glow = (u >= 0.72) & (u < 0.88)
    bt = np.clip((u - 0.72) / 0.16, 0.0, 1.0)
    core = np.exp(-((bt - 0.5) / 0.24) ** 2)
    gcol = np.stack([0.08 + 0.70 * core, 0.60 + 0.36 * core, 0.88 + 0.12 * core], axis=-1)
    img[glow] = gcol[glow]
    dark = u >= 0.88
    db = 0.20 + 0.045 * np.sin(2.0 * np.pi * v * 8.0) + noise * 0.015
    dcol = np.stack([db * 0.92, db * 1.0, db * 1.16], axis=-1)
    img[dark] = dcol[dark]
    img = np.clip(img, 0.0, 1.0)
    return Image.fromarray((img * 255.0 + 0.5).astype(np.uint8), "RGB")


def bounds(mesh):
    arr = np.array(mesh.verts, dtype=float)
    return {"min": [round(float(x), 2) for x in arr.min(axis=0)], "max": [round(float(x), 2) for x in arr.max(axis=0)]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    scythe = build_scythe()
    bullet = build_bullet()
    write_obj(scythe, OUT / "SM_Scythe.obj", "SM_Scythe", "M_Scythe")
    write_obj(bullet, OUT / "SM_Bullet.obj", "SM_Bullet", "M_Bullet")
    make_scythe_texture().save(OUT / "T_Scythe_BaseColor.png")
    make_bullet_texture().save(OUT / "T_Bullet_BaseColor.png")
    manifest = {
        "origin": "procedural, project original",
        "license": "CC0-1.0",
        "generator": "python Tools/gen_weapon_models.py",
        "axes": "UE X forward (blade/needle tip +X), Y right, Z up; units cm",
        "meshes": {
            "SM_Scythe": {"file": "SM_Scythe.obj", "material": "M_Scythe", "texture": "T_Scythe_BaseColor.png", "triangles": len(scythe.faces), "bounds": bounds(scythe), "relative_scale": [1.0, 1.0, 1.0], "relative_rotation": [0.0, 0.0, 0.0]},
            "SM_Bullet": {"file": "SM_Bullet.obj", "material": "M_Bullet", "texture": "T_Bullet_BaseColor.png", "triangles": len(bullet.faces), "bounds": bounds(bullet), "relative_scale": [1.0, 1.0, 1.0], "relative_rotation": [0.0, 0.0, 0.0]},
        },
        "import": {
            "tool": "editor_toolset.toolsets.static_mesh.StaticMeshTools.import_file",
            "folder_path": "/Game/Game/Weapons",
            "source_scale": 1.0,
            "import_materials": False,
            "import_textures": False,
            "combine_meshes": True,
            "texture_tool": "editor_toolset.toolsets.texture.TextureTools.import_file",
            "material_slots": 1,
        },
        "uv_bands": {
            "T_Scythe_BaseColor": {"leather": [0.0, 0.10], "wood": [0.10, 0.45], "steel": [0.45, 0.80], "iron": [0.80, 0.90], "gold": [0.90, 1.0]},
            "T_Bullet_BaseColor": {"brass": [0.0, 0.42], "copper": [0.42, 0.72], "glow": [0.72, 0.88], "dark": [0.88, 1.0]},
        },
    }
    (OUT / "weapon_art_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["meshes"], ensure_ascii=False))


if __name__ == "__main__":
    main()
