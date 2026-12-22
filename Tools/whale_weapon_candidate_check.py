import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_DIR = ROOT / "设计" / "美术" / "武器候选" / "R6_136_鲸尾武器"
ACTIVE_DIR = ROOT / "设计" / "美术" / "武器源"
ACTIVE_OBJ = ACTIVE_DIR / "SM_Scythe.obj"
ACTIVE_TEXTURE = ACTIVE_DIR / "T_Scythe_BaseColor.png"
ACTIVE_BULLET_OBJ = ACTIVE_DIR / "SM_Bullet.obj"
ACTIVE_BULLET_TEXTURE = ACTIVE_DIR / "T_Bullet_BaseColor.png"
ACTIVE_ENGINE_MESH = ROOT / "Content" / "Game" / "Weapons" / "SM_Scythe.uasset"
ACTIVE_ENGINE_BULLET = ROOT / "Content" / "Game" / "Weapons" / "SM_Bullet.uasset"
ACTIVE_HASHES = {
    "设计/美术/武器源/SM_Scythe.obj": "cc15edd2eacc32c648558a473cff9c9f5259debfd94aaffdc4a23cc588fd9316",
    "设计/美术/武器源/T_Scythe_BaseColor.png": "9c9dedac0017845439107c115e5912fddaa94c36262140ca2782057a2819a222",
    "Content/Game/Weapons/SM_Scythe.uasset": "1b2cc9e03403578f1cf006de7a395d9596c71d2976ca4cd5f9dc63580cc132d8",
    "设计/美术/武器源/SM_Bullet.obj": "014fe21b5532940a9950e04efe090e9837234be2f6e1961b0698e099f852cbba",
    "设计/美术/武器源/T_Bullet_BaseColor.png": "5d9caec6e97bd7bd7a07efc2cfd182c09515ca14a9f18a2835c3f69e450b2abb",
    "Content/Game/Weapons/SM_Bullet.uasset": "6556474a806b8ea2544624f3d50d1969fff7bb5f2d760bc6da2e06737b6bbfd6",
}
BLADE_EXPECTED_MIN = np.array([-79.5, -46.07, -7.39])
BLADE_EXPECTED_MAX = np.array([88.0, 46.07, 7.39])
PROJECTILE_EXPECTED_MIN = np.array([-30.0, -7.42, -7.8])
PROJECTILE_EXPECTED_MAX = np.array([32.0, 7.42, 7.8])
BOUNDS_TOLERANCE_CM = 0.11
MAT_BLADE = "M_WhaleTailBlade"
MAT_PROJECTILE = "M_WhaleProjectile"
OBJ_BLADE = "SM_WhaleTailBlade_Candidate"
OBJ_PROJECTILE = "SM_WhaleProjectile_Candidate"
BLADE_MAX_TRIANGLES = 6000
PROJECTILE_MAX_TRIANGLES = 6000
REQUIRED_PREVIEWS = (
    "预览/00_overview.png",
    "预览/01_whale_tail_hero_closeup.png",
    "预览/02_whale_tail_topdown_closeup.png",
    "预览/03_whale_tail_topdown_before_after.png",
    "预览/04_whale_tail_formation_2_3_4_topdown.png",
    "预览/05_whale_projectile_hero_closeup.png",
    "预览/06_whale_projectile_topdown_size_compare.png",
    "预览/07_whale_projectile_flight.png",
    "预览/08_game_camera_overview.png",
    "预览/09_texture_overview.png",
)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_obj(path):
    vertices = []
    uvs = []
    normals = []
    raw_faces = []
    materials = []
    objects = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.strip().split()
        if not parts:
            continue
        tag = parts[0]
        if tag == "v":
            vertices.append([float(x) for x in parts[1:4]])
        elif tag == "vt":
            uvs.append([float(x) for x in parts[1:3]])
        elif tag == "vn":
            normals.append([float(x) for x in parts[1:4]])
        elif tag == "f":
            corner = []
            for token in parts[1:]:
                fields = token.split("/")
                vi = int(fields[0])
                ti = int(fields[1]) if len(fields) > 1 and fields[1] else 0
                ni = int(fields[2]) if len(fields) > 2 and fields[2] else 0
                corner.append((vi, ti, ni))
            raw_faces.append(corner)
        elif tag == "usemtl":
            materials.append(" ".join(parts[1:]))
        elif tag == "o":
            objects.append(" ".join(parts[1:]))
    return {
        "vertices": np.array(vertices, dtype=float).reshape(-1, 3),
        "uvs": np.array(uvs, dtype=float).reshape(-1, 2),
        "normals": np.array(normals, dtype=float).reshape(-1, 3),
        "raw_faces": raw_faces,
        "materials": materials,
        "objects": objects,
    }


def resolve_faces(mesh):
    nv = len(mesh["vertices"])
    nt = len(mesh["uvs"])
    nn = len(mesh["normals"])
    faces = []
    problems = []
    for index, corner in enumerate(mesh["raw_faces"]):
        if len(corner) != 3:
            problems.append("face %d is not a triangle" % (index + 1))
            continue
        tri = []
        for vi, ti, ni in corner:
            if not (1 <= vi <= nv and 1 <= ti <= nt and 1 <= ni <= nn):
                problems.append("face %d references an out-of-range index" % (index + 1))
                tri = None
                break
            tri.append((vi - 1, ti - 1, ni - 1))
        if tri:
            faces.append(tri)
    mesh["faces"] = faces
    mesh["face_problems"] = problems
    if faces:
        idx = np.array(faces, dtype=int)
        mesh["vi"] = idx[:, :, 0]
        mesh["ti"] = idx[:, :, 1]
        mesh["ni"] = idx[:, :, 2]
    return mesh


def load_obj(path):
    return resolve_faces(parse_obj(path))


def mesh_bounds(mesh):
    return mesh["vertices"].min(axis=0), mesh["vertices"].max(axis=0)


def weld_mesh(mesh):
    vertices = mesh["vertices"]
    keys = np.round(vertices, 3)
    unique, inverse = np.unique(keys, axis=0, return_inverse=True)
    mesh["weld"] = inverse
    mesh["welded_vertices"] = unique
    return inverse


def topology_report(mesh):
    inverse = weld_mesh(mesh)
    faces = mesh["vi"]
    welded_faces = inverse[faces]
    edges = {}
    for a, b, c in welded_faces:
        for u, v in ((a, b), (b, c), (c, a)):
            key = (min(int(u), int(v)), max(int(u), int(v)))
            if key[0] == key[1]:
                continue
            entry = edges.setdefault(key, [0, 0])
            entry[0 if u < v else 1] += 1
    boundary = [key for key, counts in edges.items() if counts[0] + counts[1] == 1]
    non_manifold = [key for key, counts in edges.items() if counts[0] + counts[1] > 2]
    inconsistent = [key for key, counts in edges.items() if counts[0] != counts[1]]
    welded_count = int(inverse.max()) + 1
    parent = list(range(welded_count))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for triangle in welded_faces:
        ra = find(int(triangle[0]))
        for vertex in triangle[1:]:
            rb = find(int(vertex))
            if ra != rb:
                parent[rb] = ra
    components = len({find(i) for i in range(welded_count)})
    v_count = welded_count
    e_count = len(edges)
    f_count = len(welded_faces)
    tri = mesh["vertices"][faces]
    areas = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    signed_volume = float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6.0)
    return {
        "vertices": v_count,
        "edges": e_count,
        "faces": f_count,
        "components": components,
        "boundary_edges": len(boundary),
        "non_manifold_edges": len(non_manifold),
        "inconsistent_edges": len(inconsistent),
        "euler": v_count - e_count + f_count,
        "degenerate_faces": int((areas < 1e-6).sum()),
        "min_face_area": float(areas.min()),
        "signed_volume": signed_volume,
    }


def x_slice_intervals(mesh, x):
    vertices = mesh["vertices"]
    intervals = []
    for tri in mesh["vi"]:
        ys = []
        for u, v in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            d0 = float(vertices[u, 0] - x)
            d1 = float(vertices[v, 0] - x)
            if abs(d0) <= 1e-9:
                ys.append(float(vertices[u, 1]))
            elif d0 * d1 < 0:
                t = d0 / (d0 - d1)
                ys.append(float(vertices[u, 1] + (vertices[v, 1] - vertices[u, 1]) * t))
        if len(ys) < 2:
            continue
        lo = min(ys)
        hi = max(ys)
        if hi - lo > 1e-5:
            intervals.append((lo, hi))
    intervals.sort()
    merged = []
    for lo, hi in intervals:
        if merged and lo <= merged[-1][1] + 0.06:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return [(round(float(a), 3), round(float(b), 3)) for a, b in merged]


def corridor_probe(mesh, x_min=-78.0, x_max=40.0, half_width=18.0, min_overlap=0.2):
    xs = np.linspace(x_min, x_max, 54)
    worst = None
    hits = 0
    for x in xs:
        for lo, hi in x_slice_intervals(mesh, float(x)):
            overlap = min(hi, half_width) - max(lo, -half_width)
            if overlap > min_overlap:
                hits += 1
            distance = max(lo, 0.0) if lo > 0 else (abs(hi) if hi < 0 else 0.0)
            if worst is None or distance < worst[0]:
                worst = (distance, float(x))
    return {"samples": len(xs), "hits": hits, "min_distance_to_centerline": worst[0] if worst else None, "at_x": worst[1] if worst else None}


def silhouette_stats(mesh):
    tri = mesh["vertices"][mesh["vi"]]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    upward = cross[:, 2] > 0
    area = float((cross[:, 2] * 0.5)[upward].sum())
    centroids = tri[upward].mean(axis=1)
    centroid = (centroids * cross[upward, 2:3] * 0.5).sum(axis=0) / area
    return {"projected_area_cm2": area, "projected_centroid_xy": [float(centroid[0]), float(centroid[1])]}


def silhouette_raster(mesh, width=900, pad_cm=4.0):
    lo, hi = mesh_bounds(mesh)
    span_x = float(hi[0] - lo[0]) + 2.0 * pad_cm
    span_y = float(hi[1] - lo[1]) + 2.0 * pad_cm
    scale = width / span_x
    height = int(math.ceil(span_y * scale))
    image = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(image)
    tri = mesh["vertices"][mesh["vi"]]
    xs = (tri[:, :, 0] - (lo[0] - pad_cm)) * scale
    ys = (tri[:, :, 1] - (lo[1] - pad_cm)) * scale
    for i in range(len(tri)):
        draw.polygon([(float(xs[i, 0]), float(ys[i, 0])), (float(xs[i, 1]), float(ys[i, 1])), (float(xs[i, 2]), float(ys[i, 2]))], fill=255)
    mask = np.asarray(image, dtype=np.uint8) > 127
    yy, xx = np.nonzero(mask)
    pixel_area = 1.0 / (scale * scale)
    area = float(mask.sum()) * pixel_area
    cx = float((xx.mean() + 0.5) / scale + (lo[0] - pad_cm)) if len(xx) else 0.0
    cy = float((yy.mean() + 0.5) / scale + (lo[1] - pad_cm)) if len(yy) else 0.0
    return {
        "projected_area_cm2": area,
        "projected_centroid_xy": [cx, cy],
        "fill_ratio": area / float((hi[0] - lo[0]) * (hi[1] - lo[1])),
        "mask": mask,
    }


def texture_stats(path):
    with Image.open(path) as image:
        image.load()
        arr = np.asarray(image.convert("RGB"), dtype=np.float32)
        alpha_min = 255
        alpha_mean = 255.0
        if "A" in image.getbands():
            alpha = np.asarray(image.getchannel("A"), dtype=np.float32)
            alpha_min = int(alpha.min())
            alpha_mean = float(alpha.mean())
        width, height = image.size
        mode = image.mode
    lum = arr @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    packed = (arr.astype(np.uint32)[..., 0] << 16) | (arr.astype(np.uint32)[..., 1] << 8) | arr.astype(np.uint32)[..., 2]
    unique = int(np.unique(packed).size)
    bright = float((lum >= 160).mean())
    return {
        "width": width, "height": height, "mode": mode, "alpha_min": alpha_min, "alpha_mean": alpha_mean,
        "mean_lum": float(lum.mean()), "std_lum": float(lum.std()), "unique_colors": unique,
        "bright_fraction_160": bright, "max_lum": float(lum.max()), "rgb_mean": [float(v) for v in arr.mean(axis=(0, 1))],
    }


def uv_report(mesh):
    ti = mesh["ti"]
    uv = mesh["uvs"]
    tri_uv = uv[ti]
    area = 0.5 * np.abs((tri_uv[:, 1, 0] - tri_uv[:, 0, 0]) * (tri_uv[:, 2, 1] - tri_uv[:, 0, 1]) - (tri_uv[:, 2, 0] - tri_uv[:, 0, 0]) * (tri_uv[:, 1, 1] - tri_uv[:, 0, 1]))
    size = 384
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    for triangle in tri_uv:
        points = [(float(u) * (size - 1), (1.0 - float(v)) * (size - 1)) for u, v in triangle]
        draw.polygon(points, fill=255)
    coverage = float((np.asarray(mask) > 0).mean())
    return {
        "min_u": float(uv[:, 0].min()), "max_u": float(uv[:, 0].max()),
        "min_v": float(uv[:, 1].min()), "max_v": float(uv[:, 1].max()),
        "zero_area_faces": int((area < 1e-9).sum()), "coverage_384": coverage,
    }


def mapped_color_report(mesh, image_path):
    with Image.open(image_path) as image:
        arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    tri_uv = mesh["uvs"][mesh["ti"]]
    centroids = tri_uv.mean(axis=1)
    xs = np.clip((centroids[:, 0] * (w - 1)).round().astype(int), 0, w - 1)
    ys = np.clip(((1.0 - centroids[:, 1]) * (h - 1)).round().astype(int), 0, h - 1)
    colors = arr[ys, xs]
    lum = colors @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    return {"samples": int(len(lum)), "mean_lum": float(lum.mean()), "std_lum": float(lum.std()), "min_lum": float(lum.min()), "max_lum": float(lum.max())}


def _width(iv):
    return float(iv[1] - iv[0])


def _is_symmetric(slices, tol=0.8):
    for intervals in slices.values():
        for lo, hi in intervals:
            if not any(abs(lo + other_hi) <= tol and abs(hi + other_lo) <= tol for other_lo, other_hi in intervals):
                return False
    return True


def blade_shape_checks(mesh):
    lo, hi = mesh_bounds(mesh)
    slices = {}
    for x in (-76.0, -70.0, -50.0, -35.0, -20.0, 0.0, 20.0, 40.0, 55.0, 62.0, 65.0, 72.0, 80.0, 86.0):
        slices[str(x)] = x_slice_intervals(mesh, x)
    checks = {}

    def add(key, ok, detail):
        checks[key] = (bool(ok), str(detail))

    body_keys = ("-70.0", "-50.0", "-35.0", "-20.0", "0.0", "20.0", "40.0", "55.0")
    lobe_keys = ("65.0", "72.0", "80.0", "86.0")
    body_single = all(len(slices[k]) == 1 for k in body_keys)
    lobes_split = all(len(slices[k]) == 2 for k in lobe_keys)
    add("blade has two separated forward fluke lobes", body_single and lobes_split, str({k: len(v) for k, v in slices.items()}))
    gap_at_65 = min(abs(slices["65.0"][0][1]), abs(slices["65.0"][1][0])) if lobes_split else 0.0
    add("blade fork gap is open between lobes", gap_at_65 >= 2.0, "gap at x=65: %.2f cm" % gap_at_65)
    notch_x = None
    for x in np.arange(40.0, 87.51, 0.25):
        if len(x_slice_intervals(mesh, float(x))) >= 2:
            notch_x = float(x)
            break
    fork_depth = float(hi[0] - notch_x) if notch_x is not None else -1.0
    add("blade fork notch is deep and opens toward +X", notch_x is not None and 50.0 <= notch_x <= 68.0 and fork_depth >= 16.0, "notch_x=%s depth=%.2f" % (notch_x, fork_depth))
    stock_widths = {k: (_width(slices[k][0]) if len(slices[k]) == 1 else -1.0) for k in ("-70.0", "-50.0", "-35.0", "-20.0")}
    centred_stock = all(len(slices[k]) == 1 and abs(slices[k][0][0] + slices[k][0][1]) <= 0.8 for k in ("-70.0", "-50.0", "-35.0", "-20.0"))
    tapered = centred_stock and stock_widths["-70.0"] <= 0.75 * stock_widths["-35.0"] and stock_widths["-70.0"] <= 5.5 and stock_widths["-20.0"] <= 8.5
    add("blade stock is a single tapered whale peduncle", tapered, str({k: round(v, 2) for k, v in stock_widths.items()}))
    add("blade silhouette symmetric about local X axis", _is_symmetric(slices), str(slices))
    top_y = float(np.abs(mesh["vertices"][:, 1]).max())
    max_y_x = float(mesh["vertices"][int(np.argmax(np.abs(mesh["vertices"][:, 1]))), 0])
    add("blade widest span sits at forward lobe tips", max_y_x >= 80.0 and abs(top_y - 46.07) <= 0.11, "max|y|=%.2f at x=%.2f" % (top_y, max_y_x))
    silhouette = silhouette_raster(mesh)
    area = silhouette["projected_area_cm2"]
    add("blade projected area is fluke-like, not a thin stick", 3400.0 <= area <= 4900.0 and silhouette["fill_ratio"] >= 0.22, "area=%.0f cm2 fill=%.3f" % (area, silhouette["fill_ratio"]))
    add("blade projected centroid on X axis", abs(silhouette["projected_centroid_xy"][1]) <= 0.1, "centroid=(%.2f, %.2f)" % tuple(silhouette["projected_centroid_xy"]))
    metrics = {
        "slices": slices,
        "notch_x_cm": notch_x,
        "fork_depth_cm": fork_depth,
        "gap_at_65_cm": gap_at_65,
        "stock_widths_cm": {k: round(v, 3) for k, v in stock_widths.items()},
        "projected_area_cm2": area,
        "fill_ratio": silhouette["fill_ratio"],
        "projected_centroid_xy": silhouette["projected_centroid_xy"],
        "max_abs_y_cm": top_y,
        "max_abs_y_at_x_cm": max_y_x,
    }
    return {"ok": all(ok for ok, _ in checks.values()), "checks": checks, "metrics": metrics}


def projectile_shape_checks(mesh):
    lo, hi = mesh_bounds(mesh)
    xs = (30.0, 28.0, 24.0, 20.0, 15.0, 10.0, 8.0, 0.0, -8.0, -15.0, -20.0, -24.0, -26.0, -28.0)
    slices = {str(x): x_slice_intervals(mesh, x) for x in xs}
    checks = {}

    def add(key, ok, detail):
        checks[key] = (bool(ok), str(detail))

    def w(key):
        iv = slices[key]
        return _width(iv[0]) if len(iv) == 1 else -1.0

    head_single = all(len(slices[k]) == 1 for k in ("28.0", "24.0", "20.0"))
    nose_vertices = mesh["vertices"][mesh["vertices"][:, 0] > hi[0] - 0.05]
    nose_on_axis = len(nose_vertices) > 0 and float(np.abs(nose_vertices[:, 1]).max()) <= 0.2 and float(np.abs(nose_vertices[:, 2]).max()) <= 0.2
    head_ok = head_single and nose_on_axis and 0.0 < w("28.0") < 0.8 * w("15.0")
    add("whale projectile rounded head points to +X", head_ok, "width@28=%.2f @15=%.2f nose_on_axis=%s" % (w("28.0"), w("15.0"), nose_on_axis))
    flippers_ok = w("8.0") >= 1.3 * w("0.0") and w("8.0") >= 1.2 * w("-8.0") and len(slices["8.0"]) == 1
    add("whale projectile has flipper bulge at midbody", flippers_ok, "width@8=%.2f @0=%.2f @-8=%.2f" % (w("8.0"), w("0.0"), w("-8.0")))
    peduncle_ok = len(slices["-15.0"]) == 1 and 0.0 < w("-15.0") <= 0.65 * w("0.0")
    add("whale projectile narrows to a peduncle", peduncle_ok, "width@-15=%.2f @0=%.2f" % (w("-15.0"), w("0.0")))
    rear_split = all(len(slices[k]) == 2 for k in ("-24.0", "-26.0", "-28.0"))
    notch_x = None
    for x in np.arange(-24.25, lo[0] + 0.3, -0.25):
        if len(x_slice_intervals(mesh, float(x))) >= 2:
            notch_x = float(x)
            break
    fork_depth = float(notch_x - lo[0]) if notch_x is not None else -1.0
    gap_at_26 = min(abs(slices["-26.0"][0][1]), abs(slices["-26.0"][1][0])) if len(slices["-26.0"]) == 2 else 0.0
    fork_ok = rear_split and gap_at_26 >= 1.0 and notch_x is not None and -25.0 <= notch_x <= -19.0 and fork_depth >= 4.5
    add("whale projectile has two separated rear fluke lobes", fork_ok, "widths=%s gap@-26=%.2f notch_x=%s depth=%.2f" % ({k: len(slices[k]) for k in ("-24.0", "-26.0", "-28.0")}, gap_at_26, notch_x, fork_depth))
    add("whale projectile silhouette symmetric about local X axis", _is_symmetric(slices), str(slices))
    silhouette = silhouette_raster(mesh)
    area = silhouette["projected_area_cm2"]
    add("whale projectile silhouette area is chibi-whale-like", 340.0 <= area <= 560.0 and silhouette["fill_ratio"] >= 0.38, "area=%.0f cm2 fill=%.3f" % (area, silhouette["fill_ratio"]))
    add("whale projectile projected centroid on X axis", abs(silhouette["projected_centroid_xy"][1]) <= 0.1, "centroid=(%.2f, %.2f)" % tuple(silhouette["projected_centroid_xy"]))
    metrics = {
        "slices": slices,
        "notch_x_cm": notch_x,
        "fork_depth_cm": fork_depth,
        "gap_at_-26_cm": gap_at_26,
        "width_at_8_cm": w("8.0"),
        "width_at_0_cm": w("0.0"),
        "width_at_-15_cm": w("-15.0"),
        "width_at_28_cm": w("28.0"),
        "width_at_15_cm": w("15.0"),
        "projected_area_cm2": area,
        "fill_ratio": silhouette["fill_ratio"],
        "projected_centroid_xy": silhouette["projected_centroid_xy"],
    }
    return {"ok": all(ok for ok, _ in checks.values()), "checks": checks, "metrics": metrics}


class Report:
    def __init__(self):
        self.items = []

    def add(self, group, name, ok, detail=""):
        ok = bool(ok)
        self.items.append({"group": group, "name": name, "ok": ok, "detail": str(detail)})
        return ok

    @property
    def failures(self):
        return [item for item in self.items if not item["ok"]]

    def text(self):
        lines = []
        for item in self.items:
            status = "PASS" if item["ok"] else "FAIL"
            detail = ("  " + item["detail"]) if item["detail"] else ""
            lines.append("%s [%s] %s%s" % (status, item["group"], item["name"], detail))
        lines.append("SUMMARY pass=%d fail=%d total=%d" % (len(self.items) - len(self.failures), len(self.failures), len(self.items)))
        return "\n".join(lines)


ASSET_KEYS = ("blade_obj", "blade_basecolor", "blade_emissive", "projectile_obj", "projectile_basecolor", "projectile_emissive")


def manifest_hash_checks(report, target, manifest):
    assets = manifest.get("assets") or {}
    for key in ASSET_KEYS:
        entry = assets.get(key) or {}
        rel = entry.get("path")
        if not rel:
            report.add("manifest", "asset path " + key, False, "missing")
            continue
        path = target / rel
        exists = path.is_file()
        report.add("manifest", "asset exists " + key, exists, rel)
        if exists:
            report.add("manifest", "asset sha256 " + key, sha256(path) == entry.get("sha256"), "%s vs manifest %s" % (sha256(path)[:16], str(entry.get("sha256"))[:16]))
            report.add("manifest", "asset bytes " + key, path.stat().st_size == entry.get("bytes"), "%d bytes" % path.stat().st_size)


def _mesh_section(report, target, label, asset_key, obj_name, mat_name, expected_min, expected_max, tolerance, tolerance_text, shape_fn, max_tris, expected_components, coverage_min, base_key, emis_key, manifest):
    assets = manifest.get("assets") or {}
    entry = assets.get(asset_key) or {}
    rel = entry.get("path") or (obj_name + ".obj")
    obj_path = target / rel
    mesh = None
    if not obj_path.is_file():
        return None
    try:
        mesh = load_obj(obj_path)
        report.add("mesh", label + " OBJ parses", len(mesh["vertices"]) > 0 and len(mesh["faces"]) > 0, "vertices=%d faces=%d" % (len(mesh["vertices"]), len(mesh["faces"])))
        report.add("mesh", label + " all faces are indexed triangles", not mesh["face_problems"], "; ".join(mesh["face_problems"][:3]))
        report.add("mesh", label + " vertex/uv/normal data finite", bool(np.isfinite(mesh["vertices"]).all() and np.isfinite(mesh["uvs"]).all() and np.isfinite(mesh["normals"]).all()))
        report.add("mesh", label + " normals are unit length", bool(np.allclose(np.linalg.norm(mesh["normals"], axis=1), 1.0, atol=0.02)), "min=%.4f max=%.4f" % (float(np.linalg.norm(mesh["normals"], axis=1).min()), float(np.linalg.norm(mesh["normals"], axis=1).max())))
        report.add("mesh", label + " single material slot " + mat_name, sorted(set(mesh["materials"])) == [mat_name], str(sorted(set(mesh["materials"]))))
        report.add("mesh", label + " single object name " + obj_name, mesh["objects"] == [obj_name], str(mesh["objects"]))
        tris = len(mesh["faces"])
        expected_tris = entry.get("triangles")
        report.add("mesh", label + " triangle count matches manifest", tris == expected_tris, "%d vs %s" % (tris, expected_tris))
        report.add("mesh", label + " triangle budget <= %d" % max_tris, 100 <= tris <= max_tris, str(tris))
        lo, hi = mesh_bounds(mesh)
        report.add("footprint", label + " min matches active " + tolerance_text[0], bool(np.allclose(lo, expected_min, atol=tolerance)), "measured %s" % np.round(lo, 3).tolist())
        report.add("footprint", label + " max matches active " + tolerance_text[0], bool(np.allclose(hi, expected_max, atol=tolerance)), "measured %s" % np.round(hi, 3).tolist())
        dims = hi - lo
        report.add("footprint", label + " dimensions match active %s" % tolerance_text[1], bool(np.allclose(dims, expected_max - expected_min, atol=2 * tolerance)), "%.2f x %.2f x %.2f" % tuple(dims))
        report.add("footprint", label + " tips point to local +X", hi[0] > abs(lo[0]), "max.x=%.2f |min.x|=%.2f" % (hi[0], abs(lo[0])))
        topo = topology_report(mesh)
        report.add("topology", label + " connected shell count matches manifest", topo["components"] == expected_components, "components=%d expected=%d" % (topo["components"], expected_components))
        report.add("topology", label + " all shells are closed manifold", topo["boundary_edges"] == 0 and topo["non_manifold_edges"] == 0, "boundary=%d non_manifold=%d" % (topo["boundary_edges"], topo["non_manifold_edges"]))
        report.add("topology", label + " consistent outward winding", topo["inconsistent_edges"] == 0 and topo["signed_volume"] > 0, "inconsistent=%d volume=%.1f" % (topo["inconsistent_edges"], topo["signed_volume"]))
        report.add("topology", label + " genus 0 shells (Euler = 2 x components)", topo["euler"] == 2 * topo["components"], "V=%d E=%d F=%d euler=%d" % (topo["vertices"], topo["edges"], topo["faces"], topo["euler"]))
        report.add("topology", label + " no degenerate faces", topo["degenerate_faces"] == 0, "min_area=%.5f" % topo["min_face_area"])
        mesh_block = ((manifest.get("meshes") or {}).get(label)) or {}
        solid = mesh_block.get("solid") or {}
        report.add("topology", label + " volume matches manifest", abs(topo["signed_volume"] - float(solid.get("volume_cm3") or -1)) <= max(1.0, abs(topo["signed_volume"]) * 0.01), "measured %.1f manifest %s" % (topo["signed_volume"], solid.get("volume_cm3")))
        shape = shape_fn(mesh)
        for key, (ok, detail) in shape["checks"].items():
            group = "blade-shape" if label == "whale_tail_blade" else "projectile-shape"
            report.add(group, key, ok, detail)
        uv = uv_report(mesh)
        report.add("uv", label + " UVs inside [0,1]", uv["min_u"] >= -1e-6 and uv["max_u"] <= 1.0 + 1e-6 and uv["min_v"] >= -1e-6 and uv["max_v"] <= 1.0 + 1e-6, "u %.4f..%.4f v %.4f..%.4f" % (uv["min_u"], uv["max_u"], uv["min_v"], uv["max_v"]))
        report.add("uv", label + " no zero-area UV triangles", uv["zero_area_faces"] == 0, str(uv["zero_area_faces"]))
        report.add("uv", label + " UV islands cover usable atlas area", uv["coverage_384"] >= coverage_min, "coverage=%.3f" % uv["coverage_384"])
        base_entry = assets.get(base_key) or {}
        base_path = target / (base_entry.get("path") or "")
        if base_path.is_file():
            mapped = mapped_color_report(mesh, base_path)
            report.add("texture", label + " mapped texels vary across the surface", mapped["std_lum"] >= 14.0, "std=%.1f mean=%.1f range=%.0f..%.0f" % (mapped["std_lum"], mapped["mean_lum"], mapped["min_lum"], mapped["max_lum"]))
    except Exception as exc:
        report.add("mesh", label + " OBJ analysis completes", False, repr(exc))
        mesh = None
    return mesh


def validate(target_dir, require_sums=True):
    target = Path(target_dir)
    report = Report()
    manifest_path = target / "candidate_manifest.json"
    readme_path = target / "README.md"
    source_record_path = target / "SOURCE_RECORD.md"
    manifest = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            report.add("manifest", "candidate_manifest.json parses", True)
        except Exception as exc:
            report.add("manifest", "candidate_manifest.json parses", False, repr(exc))
    else:
        report.add("manifest", "candidate_manifest.json exists", False, str(manifest_path))
    assets = manifest.get("assets") or {}

    for key in ASSET_KEYS:
        entry = assets.get(key) or {}
        rel = entry.get("path")
        if rel:
            report.add("files", "candidate %s exists" % key, (target / rel).is_file(), rel)
    for label, path in (("README.md", readme_path), ("SOURCE_RECORD.md", source_record_path), ("预览/README.md", target / "预览" / "README.md")):
        report.add("files", label + " exists", path.is_file())

    for rel in REQUIRED_PREVIEWS:
        path = target / rel
        exists = path.is_file()
        report.add("previews", "exists " + rel, exists)
        if exists:
            try:
                with Image.open(path) as image:
                    image.load()
                    width, height = image.size
                    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
                lum = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
                report.add("previews", "readable " + rel, True, "%dx%d" % (width, height))
                report.add("previews", "size " + rel, width >= 1200 and height >= 700, "%dx%d" % (width, height))
                packed_rgb = (rgb[..., 0].astype(np.uint32) << 16) | (rgb[..., 1].astype(np.uint32) << 8) | rgb[..., 2].astype(np.uint32)
                unique_colors = int(np.unique(packed_rgb).size)
                report.add("previews", "non-blank " + rel, float(lum.std()) >= 8.0 and unique_colors >= 500, "std=%.1f unique=%d" % (float(lum.std()), unique_colors))
            except Exception as exc:
                report.add("previews", "readable " + rel, False, repr(exc))

    blade_mesh = _mesh_section(report, target, "whale_tail_blade", "blade_obj", OBJ_BLADE, MAT_BLADE, BLADE_EXPECTED_MIN, BLADE_EXPECTED_MAX, BOUNDS_TOLERANCE_CM, ("SM_Scythe", "167.5 x 92.14 x 14.78 cm"), blade_shape_checks, BLADE_MAX_TRIANGLES, 1, 0.20, "blade_basecolor", "blade_emissive", manifest)
    projectile_mesh = _mesh_section(report, target, "whale_projectile", "projectile_obj", OBJ_PROJECTILE, MAT_PROJECTILE, PROJECTILE_EXPECTED_MIN, PROJECTILE_EXPECTED_MAX, BOUNDS_TOLERANCE_CM, ("SM_Bullet", "62.0 x 14.84 x 15.6 cm"), projectile_shape_checks, PROJECTILE_MAX_TRIANGLES, 4, 0.36, "projectile_basecolor", "projectile_emissive", manifest)

    for prefix, mesh in (("blade", blade_mesh), ("projectile", projectile_mesh)):
        base_entry = assets.get(prefix + "_basecolor") or {}
        emis_entry = assets.get(prefix + "_emissive") or {}
        base_path = target / (base_entry.get("path") or "")
        emis_path = target / (emis_entry.get("path") or "")
        if base_path.is_file():
            try:
                stats = texture_stats(base_path)
                report.add("texture", prefix + " basecolor readable 1024x1024", stats["width"] == 1024 and stats["height"] == 1024, "%dx%d %s" % (stats["width"], stats["height"], stats["mode"]))
                report.add("texture", prefix + " basecolor non-empty and colour rich", stats["std_lum"] >= 20.0 and stats["unique_colors"] >= 2000, "std=%.1f unique=%d mean=%.1f" % (stats["std_lum"], stats["unique_colors"], stats["mean_lum"]))
                report.add("texture", prefix + " basecolor opaque", stats["alpha_min"] == 255, "alpha_min=%d" % stats["alpha_min"])
                report.add("texture", prefix + " basecolor palette is cool whale blue", stats["rgb_mean"][2] > stats["rgb_mean"][0] and stats["rgb_mean"][2] >= stats["rgb_mean"][1], "rgb mean=%s" % [round(v, 1) for v in stats["rgb_mean"]])
                report.add("texture", prefix + " basecolor described in manifest", base_entry.get("width") == 1024 and base_entry.get("height") == 1024 and base_entry.get("format") == "RGB", str({k: base_entry.get(k) for k in ("width", "height", "format")}))
            except Exception as exc:
                report.add("texture", prefix + " basecolor analysis completes", False, repr(exc))
        if emis_path.is_file():
            try:
                stats = texture_stats(emis_path)
                report.add("texture", prefix + " emissive readable 1024x1024", stats["width"] == 1024 and stats["height"] == 1024, "%dx%d %s" % (stats["width"], stats["height"], stats["mode"]))
                report.add("texture", prefix + " emissive is a mask, not a second basecolor", stats["mean_lum"] <= 70.0 and 0.002 <= stats["bright_fraction_160"] <= 0.35 and stats["max_lum"] >= 170.0, "mean=%.1f bright=%.3f max=%.0f" % (stats["mean_lum"], stats["bright_fraction_160"], stats["max_lum"]))
                report.add("texture", prefix + " emissive described in manifest", emis_entry.get("width") == 1024 and emis_entry.get("height") == 1024 and emis_entry.get("format") == "RGB", str({k: emis_entry.get(k) for k in ("width", "height", "format")}))
            except Exception as exc:
                report.add("texture", prefix + " emissive analysis completes", False, repr(exc))

    if manifest:
        manifest_hash_checks(report, target, manifest)
        report.add("manifest", "status is candidate only", manifest.get("status") == "candidate_pending_user_visual_review", str(manifest.get("status")))
        report.add("manifest", "ticket is 136", str(manifest.get("ticket")) == "136", str(manifest.get("ticket")))
        report.add("manifest", "branch is r6/136-whale-weapon", manifest.get("branch") == "r6/136-whale-weapon", str(manifest.get("branch")))
        report.add("manifest", "license CC0-1.0", manifest.get("license") == "CC0-1.0", str(manifest.get("license")))
        report.add("manifest", "origin is procedural, project original", "procedural" in str(manifest.get("origin", "")).lower() and "no external" in str(manifest.get("origin", "")).lower(), str(manifest.get("origin")))
        report.add("manifest", "generator is Tools/gen_whale_weapon_candidates.py", manifest.get("generator") == "python Tools/gen_whale_weapon_candidates.py", str(manifest.get("generator")))
        report.add("manifest", "renderer is Tools/render_whale_weapon_previews.py", manifest.get("renderer") == "python Tools/render_whale_weapon_previews.py", str(manifest.get("renderer")))
        report.add("manifest", "checker is Tools/whale_weapon_candidate_check.py", manifest.get("checker") == "python Tools/whale_weapon_candidate_check.py", str(manifest.get("checker")))
        report.add("manifest", "units are cm with +X UE axes", "cm" in str(manifest.get("units", "")) and "+X" in str(manifest.get("axes", "")), str(manifest.get("axes")))
        report.add("manifest", "not_imported flag is true", manifest.get("not_imported") is True)
        report.add("manifest", "marks the rejected crescent candidate as superseded", "crescent" in str(manifest.get("supersedes", "")).lower() and "reject" in str(manifest.get("supersedes", "")).lower(), str(manifest.get("supersedes"))[:120])
        mats = manifest.get("materials") or {}
        mb = mats.get("blade") or {}
        mp = mats.get("projectile") or {}
        mats_ok = (mb.get("name") == MAT_BLADE and mp.get("name") == MAT_PROJECTILE and mb.get("basecolor") == "T_WhaleTailBlade_Candidate_BaseColor" and mb.get("emissive") == "T_WhaleTailBlade_Candidate_Emissive" and mp.get("basecolor") == "T_WhaleProjectile_Candidate_BaseColor" and mp.get("emissive") == "T_WhaleProjectile_Candidate_Emissive" and all(isinstance(m.get(k), (int, float)) for m in (mb, mp) for k in ("metallic", "roughness", "emissive_strength")))
        report.add("manifest", "material blocks name both textures and constants", mats_ok, json.dumps(mats, ensure_ascii=False)[:180])
        for rel, expected in ACTIVE_HASHES.items():
            path = ROOT / rel
            actual = sha256(path) if path.is_file() else "missing"
            report.add("active-reference", "unchanged " + rel, actual == expected, actual[:16])
        reference = manifest.get("active_reference") or {}
        scythe_ref = reference.get("scythe") or {}
        bullet_ref = reference.get("bullet") or {}
        ref_ok = (scythe_ref.get("source_obj_sha256") == ACTIVE_HASHES["设计/美术/武器源/SM_Scythe.obj"] and scythe_ref.get("source_texture_sha256") == ACTIVE_HASHES["设计/美术/武器源/T_Scythe_BaseColor.png"] and scythe_ref.get("engine_mesh_uasset_sha256") == ACTIVE_HASHES["Content/Game/Weapons/SM_Scythe.uasset"] and bullet_ref.get("source_obj_sha256") == ACTIVE_HASHES["设计/美术/武器源/SM_Bullet.obj"] and bullet_ref.get("source_texture_sha256") == ACTIVE_HASHES["设计/美术/武器源/T_Bullet_BaseColor.png"] and bullet_ref.get("engine_mesh_uasset_sha256") == ACTIVE_HASHES["Content/Game/Weapons/SM_Bullet.uasset"])
        report.add("manifest", "active reference hashes recorded for scythe and bullet", ref_ok)
        ref_info = manifest.get("reference") or {}
        prompts = ref_info.get("prompts") or []
        ref_dir = Path(str(ref_info.get("directory", "")))
        report.add("manifest", "reference prompts recorded", len(prompts) >= 2 and all(p.get("sha256") for p in prompts), str([p.get("file") for p in prompts]))
        if ref_dir.is_dir():
            prompt_ok = True
            detail = []
            for item in prompts:
                path = ref_dir / "提示词" / str(item.get("file"))
                actual = sha256(path) if path.is_file() else "missing"
                if actual != item.get("sha256"):
                    prompt_ok = False
                detail.append(str(item.get("file")) + ":" + actual[:10])
            report.add("reference", "reference prompt files still match recorded hashes", prompt_ok, "; ".join(detail))
        report.add("manifest", "preview list covers every required preview", all(any((p.get("path") if isinstance(p, dict) else p) == rel for p in (manifest.get("previews") or [])) for rel in REQUIRED_PREVIEWS))
        report.add("manifest", "source record path recorded", manifest.get("source_record") == "SOURCE_RECORD.md", str(manifest.get("source_record")))
        report.add("manifest", "pending visual review listed", any("目视" in str(item) or "visual" in str(item).lower() for item in (manifest.get("pending") or [])))
        report.add("manifest", "states assets were not imported into UE", manifest.get("not_imported") is True and any("未导入" in str(item) for item in (manifest.get("not_done") or [])))
        for label, key in (("whale_tail_blade", "blade_obj"), ("whale_projectile", "projectile_obj")):
            block = ((manifest.get("meshes") or {}).get(label) or {})
            entry = assets.get(key) or {}
            report.add("manifest", label + " records bounds and triangle count", block.get("triangles") == entry.get("triangles") and isinstance(block.get("bounds_min_cm"), list) and isinstance(block.get("bounds_max_cm"), list), "triangles=%s" % entry.get("triangles"))

    for path in target.rglob("*"):
        if path.is_file() and any(token in path.name.lower() for token in ("crescent", "月牙")):
            report.add("naming", "no rejected crescent filenames in candidate directory", False, str(path.relative_to(target)))
            break
    else:
        report.add("naming", "no rejected crescent filenames in candidate directory", True)

    if readme_path.is_file():
        text = readme_path.read_text(encoding="utf-8", errors="replace")
        for token in ("CC0", "程序化", "未导入", "SM_Scythe", "SM_Bullet", "视觉", "鲸尾", "鲸鱼", "gen_whale_weapon_candidates.py", "whale_weapon_candidate_check.py", "-79.5", "88.0", "46.07", "7.39", "32.0", "7.42", "7.8"):
            report.add("readme", "mentions " + token, token in text)
    if source_record_path.is_file():
        text = source_record_path.read_text(encoding="utf-8", errors="replace")
        for token in ("CC0", "程序化", "D02", "D05", "numpy", "Pillow", "2026-12-21", "鲸尾", "鲸鱼"):
            report.add("source-record", "mentions " + token, token in text)

    if require_sums:
        sums_path = target / "SHA256SUMS.txt"
        if not sums_path.is_file():
            report.add("hashes", "SHA256SUMS.txt exists", False)
        else:
            entries = {}
            for line in sums_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                digest, rel = line.split("  ", 1)
                entries[rel] = digest
            actual_files = sorted(str(p.relative_to(target)).replace("\\", "/") for p in target.rglob("*") if p.is_file() and p.name not in ("SHA256SUMS.txt", "validation_report.txt"))
            mismatched = [rel for rel, digest in entries.items() if not (target / rel).is_file() or sha256(target / rel) != digest]
            missing = sorted(set(actual_files) - set(entries))
            extra = sorted(set(entries) - set(actual_files))
            report.add("hashes", "SHA256SUMS.txt covers and matches every candidate file", not mismatched and not missing and not extra, "entries=%d mismatched=%s missing=%s extra=%s" % (len(entries), mismatched[:3], missing[:3], extra[:3]))
    return report


def write_sums(target_dir):
    target = Path(target_dir)
    lines = []
    for path in sorted(p for p in target.rglob("*") if p.is_file() and p.name not in ("SHA256SUMS.txt", "validation_report.txt")):
        rel = str(path.relative_to(target)).replace("\\", "/")
        lines.append("%s  %s" % (sha256(path), rel))
    (target / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default=str(CANDIDATE_DIR))
    parser.add_argument("--write-sums", action="store_true")
    parser.add_argument("--no-sums", action="store_true")
    parser.add_argument("--report", default="")
    args = parser.parse_args()
    if args.write_sums:
        count = write_sums(args.target)
        print("wrote SHA256SUMS.txt with %d entries" % count)
    report = validate(args.target, require_sums=not args.no_sums)
    text = report.text()
    print(text)
    if args.report:
        Path(args.report).write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0 if not report.failures else 1


if __name__ == "__main__":
    sys.exit(main())
