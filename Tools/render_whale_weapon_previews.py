import argparse


import hashlib


import json


import math


import sys


import time


from pathlib import Path


import numpy as np


from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]


CAND = ROOT / "设计" / "美术" / "武器候选" / "R6_136_鲸尾武器"


PREVIEW = CAND / "预览"


ACTIVE_OBJ = ROOT / "设计" / "美术" / "武器源" / "SM_Scythe.obj"


ACTIVE_TEX = ROOT / "设计" / "美术" / "武器源" / "T_Scythe_BaseColor.png"


ACTIVE_BULLET_OBJ = ROOT / "设计" / "美术" / "武器源" / "SM_Bullet.obj"


ACTIVE_BULLET_TEX = ROOT / "设计" / "美术" / "武器源" / "T_Bullet_BaseColor.png"


BLADE_OBJ = CAND / "SM_WhaleTailBlade_Candidate.obj"


BLADE_BASE = CAND / "T_WhaleTailBlade_Candidate_BaseColor.png"


BLADE_EMIS = CAND / "T_WhaleTailBlade_Candidate_Emissive.png"


PROJ_OBJ = CAND / "SM_WhaleProjectile_Candidate.obj"


PROJ_BASE = CAND / "T_WhaleProjectile_Candidate_BaseColor.png"


PROJ_EMIS = CAND / "T_WhaleProjectile_Candidate_Emissive.png"


CAND_MANIFEST = CAND / "candidate_manifest.json"


BLADE_MAT = {"metallic": 0.18, "roughness": 0.34, "emissive_strength": 1.35, "env_gain": 1.05, "gain": 1.12}


PROJ_MAT = {"metallic": 0.10, "roughness": 0.30, "emissive_strength": 1.20, "env_gain": 1.05, "gain": 1.15}


OLD_MAT = {"metallic": 0.15, "roughness": 0.45, "emissive_strength": 0.0, "env_gain": 0.80, "gain": 1.20}


OLD_BULLET_MAT = {"metallic": 0.45, "roughness": 0.35, "emissive_strength": 0.0, "env_gain": 0.90, "gain": 1.25}


BG = (10, 15, 22)


PANEL = (17, 24, 35)


TEXT = (233, 241, 250)


MUTED = (143, 163, 184)


ACCENT = (111, 224, 255)


GOLD = (242, 198, 112)


DIM = (88, 105, 124)


FONT_PATHS = {
    "regular": ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/Deng.ttf", "C:/Windows/Fonts/simhei.ttf"],
    "bold": ["C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/Dengb.ttf", "C:/Windows/Fonts/simhei.ttf"],
    "latin": ["C:/Windows/Fonts/bahnschrift.ttf", "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/segoeui.ttf"],
}


_FONT_CACHE = {}


def get_font(kind, size):
    key = (kind, size)
    if key not in _FONT_CACHE:
        chosen = None
        for path in FONT_PATHS[kind]:
            if Path(path).is_file():
                chosen = ImageFont.truetype(path, size)
                break
        if chosen is None:
            chosen = ImageFont.load_default()
        _FONT_CACHE[key] = chosen
    return _FONT_CACHE[key]


def text_on(img, xy, s, size, fill=TEXT, kind="regular", anchor="lt"):
    draw = ImageDraw.Draw(img)
    font = get_font(kind, size)
    box = draw.textbbox(xy, s, font=font, anchor=anchor)
    assert box[0] >= -2 and box[1] >= -2 and box[2] <= img.size[0] + 2 and box[3] <= img.size[1] + 2, (s, box, img.size)
    draw.text(xy, s, font=font, fill=fill, anchor=anchor)
    return box


def chip(img, xy, s, size=22, fg=TEXT, bg=(24, 34, 48), kind="regular", pad_x=18, pad_y=10, outline=(46, 62, 82)):
    draw = ImageDraw.Draw(img)
    font = get_font(kind, size)
    box = draw.textbbox((0, 0), s, font=font, anchor="lt")
    width = box[2] - box[0] + 2 * pad_x
    height = box[3] - box[1] + 2 * pad_y
    x, y = xy
    draw.rounded_rectangle((x, y, x + width, y + height), radius=height // 2, fill=bg, outline=outline, width=1)
    draw.text((x + pad_x, y + pad_y - box[1]), s, font=font, fill=fg, anchor="lt")
    return x + width, y + height


def draw_dashed_segment(draw, p0, p1, fill, width=2, dash=12, gap=9):
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length <= 1e-6:
        return
    dx = (x1 - x0) / length
    dy = (y1 - y0) / length
    pos = 0.0
    while pos < length:
        end = min(pos + dash, length)
        draw.line((x0 + dx * pos, y0 + dy * pos, x0 + dx * end, y0 + dy * end), fill=fill, width=width)
        pos = end + gap


def draw_dashed_circle(draw, center, radius, fill, width=2, dash=16, gap=10, segments=120):
    cx, cy = center
    for i in range(segments):
        a0 = 2.0 * math.pi * i / segments
        a1 = 2.0 * math.pi * (i + 1) / segments
        p0 = (cx + radius * math.cos(a0), cy + radius * math.sin(a0))
        p1 = (cx + radius * math.cos(a1), cy + radius * math.sin(a1))
        if i % 2 == 0:
            draw.line((p0[0], p0[1], p1[0], p1[1]), fill=fill, width=width)


def srgb_to_linear(arr):
    arr = np.asarray(arr, dtype=np.float32)
    return np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4).astype(np.float32)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def normalize(v):
    v = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def load_texture(path):
    with Image.open(path) as image:
        arr = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    return srgb_to_linear(arr)


def load_model(path):
    vertices = []
    uvs = []
    normals = []
    faces = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split()
        if not parts:
            continue
        if parts[0] == "v":
            vertices.append([float(x) for x in parts[1:4]])
        elif parts[0] == "vt":
            uvs.append([float(x) for x in parts[1:3]])
        elif parts[0] == "vn":
            normals.append([float(x) for x in parts[1:4]])
        elif parts[0] == "f":
            corner = []
            for token in parts[1:]:
                fields = token.split("/")
                vi = int(fields[0]) - 1
                ti = int(fields[1]) - 1 if len(fields) > 1 and fields[1] else vi
                ni = int(fields[2]) - 1 if len(fields) > 2 and fields[2] else vi
                corner.append((vi, ti, ni))
            if len(corner) >= 3:
                for k in range(1, len(corner) - 1):
                    faces.append((corner[0], corner[k], corner[k + 1]))
    v = np.array(vertices, dtype=np.float64)
    t = np.array(uvs, dtype=np.float64)
    n = np.array(normals, dtype=np.float64)
    idx = np.array(faces, dtype=np.int64)
    pos = v[idx[:, :, 0]]
    nrm = n[idx[:, :, 2]]
    uv = t[idx[:, :, 1]]
    return {"pos": pos, "nrm": nrm, "uv": uv}


def rot_z(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def transform_model(model, yaw_deg=0.0, translate=(0.0, 0.0, 0.0), scale=1.0):
    r = rot_z(yaw_deg)
    pos = np.einsum("ij,fkj->fki", r, model["pos"]) * scale + np.asarray(translate, dtype=np.float64)[None, None, :]
    nrm = np.einsum("ij,fkj->fki", r, model["nrm"])
    return {"pos": pos, "nrm": nrm, "uv": model["uv"]}


def perspective_camera(eye, target, fov_y, width, height, up=(0.0, 0.0, 1.0)):
    eye = np.asarray(eye, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    forward = normalize(target - eye)
    right = normalize(np.cross(forward, np.asarray(up, dtype=np.float64)))
    cam_up = np.cross(right, forward)
    focal = (height / 2.0) / math.tan(math.radians(fov_y) / 2.0)
    return {"mode": "persp", "eye": eye, "forward": forward, "right": right, "up": cam_up, "focal": focal, "width": int(width), "height": int(height), "fov": fov_y}


def ortho_camera(center, forward, ortho_height, width, height, up=(0.0, 0.0, 1.0), back=6000.0):
    forward = normalize(np.asarray(forward, dtype=np.float64))
    right = normalize(np.cross(forward, np.asarray(up, dtype=np.float64)))
    cam_up = np.cross(right, forward)
    center = np.asarray(center, dtype=np.float64)
    eye = center - forward * back
    return {"mode": "ortho", "eye": eye, "forward": forward, "right": right, "up": cam_up, "scale": height / ortho_height, "width": int(width), "height": int(height), "ortho_height": ortho_height}


def scale_camera(cam, factor):
    out = dict(cam)
    out["width"] = int(cam["width"] * factor)
    out["height"] = int(cam["height"] * factor)
    if cam["mode"] == "persp":
        out["focal"] = cam["focal"] * factor
    else:
        out["scale"] = cam["scale"] * factor
    return out


def project(cam, pts):
    pts = np.asarray(pts, dtype=np.float64)
    rel = pts - cam["eye"]
    xc = rel @ cam["right"]
    yc = rel @ cam["up"]
    zc = rel @ cam["forward"]
    if cam["mode"] == "persp":
        inv = 1.0 / np.maximum(zc, 1e-6)
        sx = cam["width"] / 2.0 + cam["focal"] * xc * inv
        sy = cam["height"] / 2.0 - cam["focal"] * yc * inv
    else:
        sx = cam["width"] / 2.0 + cam["scale"] * xc
        sy = cam["height"] / 2.0 - cam["scale"] * yc
    return sx, sy, zc


def fit_perspective(points, direction, fov_y, width, height, box):
    pts = np.asarray(points, dtype=np.float64)
    center = (pts.min(axis=0) + pts.max(axis=0)) / 2.0
    direction = normalize(np.asarray(direction, dtype=np.float64))
    x0, y0, x1, y1 = box
    dist = max(float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))), 10.0) * 1.6
    for _ in range(10):
        eye = center + direction * dist
        cam = perspective_camera(eye, center, fov_y, width, height)
        sx, sy, _ = project(cam, pts)
        bw = float(sx.max() - sx.min())
        bh = float(sy.max() - sy.min())
        bcx = (sx.max() + sx.min()) / 2.0
        bcy = (sy.max() + sy.min()) / 2.0
        desired_x = (x0 + x1) / 2.0
        desired_y = (y0 + y1) / 2.0
        wp = dist / cam["focal"]
        center = center - cam["right"] * ((desired_x - bcx) * wp) + cam["up"] * ((desired_y - bcy) * wp)
        fit = max(bw / (x1 - x0), bh / (y1 - y0))
        dist *= max(fit, 0.05) * 1.005
    eye = center + direction * dist
    return perspective_camera(eye, center, fov_y, width, height)


def fit_ortho(points, forward, width, height, box, up=(0.0, 1.0, 0.0)):
    pts = np.asarray(points, dtype=np.float64)
    forward = normalize(np.asarray(forward, dtype=np.float64))
    right = normalize(np.cross(forward, np.asarray(up, dtype=np.float64)))
    cam_up = np.cross(right, forward)
    xs = pts @ right
    ys = pts @ cam_up
    ex = float(xs.max() - xs.min())
    ey = float(ys.max() - ys.min())
    x0, y0, x1, y1 = box
    scale = min((x1 - x0) / ex, (y1 - y0) / ey)
    ortho_height = height / scale
    bcx = (xs.max() + xs.min()) / 2.0
    bcy = (ys.max() + ys.min()) / 2.0
    center = right * bcx + cam_up * bcy + forward * float((pts @ forward).mean())
    cam = ortho_camera(center, forward, ortho_height, width, height, up=up)
    sx, sy, _ = project(cam, pts)
    bcx_px = (sx.max() + sx.min()) / 2.0
    bcy_px = (sy.max() + sy.min()) / 2.0
    center = center + cam["right"] * ((bcx_px - (x0 + x1) / 2.0) / cam["scale"]) + cam["up"] * (((y0 + y1) / 2.0 - bcy_px) / cam["scale"])
    return ortho_camera(center, forward, ortho_height, width, height, up=up)


def gauss_blur_small(field, sigma):
    if sigma <= 0:
        return field
    if field.ndim == 3:
        return np.stack([gauss_blur_small(field[..., c], sigma) for c in range(field.shape[2])], axis=-1)
    pad = int(math.ceil(3.0 * sigma)) + 1
    padded = np.pad(field, ((pad, pad), (pad, pad)), mode="reflect")
    fy = np.fft.fftfreq(padded.shape[0])[:, None]
    fx = np.fft.rfftfreq(padded.shape[1])[None, :]
    kernel = np.exp(-2.0 * np.pi ** 2 * (sigma * sigma) * (fy * fy + fx * fx))
    out = np.fft.irfft2(np.fft.rfft2(padded) * kernel, s=padded.shape)
    return out[pad:pad + field.shape[0], pad:pad + field.shape[1]]


def resize_float(field, width, height):
    out = np.empty((height, width, field.shape[2]), dtype=np.float32)
    for channel in range(field.shape[2]):
        img = Image.fromarray(field[..., channel].astype(np.float32), mode="F")
        out[..., channel] = np.asarray(img.resize((width, height), Image.Resampling.BILINEAR), dtype=np.float32)
    return out


def raster_depth(cam, positions):
    width, height = cam["width"], cam["height"]
    zbuf = np.full((height, width), np.inf, dtype=np.float32)
    pos = np.asarray(positions, dtype=np.float64).reshape(-1, 3)
    sx, sy, zc = project(cam, pos)
    sx = sx.reshape(-1, 3)
    sy = sy.reshape(-1, 3)
    zc = zc.reshape(-1, 3)
    for f in range(sx.shape[0]):
        x0, x1, x2 = sx[f]
        y0, y1, y2 = sy[f]
        if min(x0, x1, x2) > width or max(x0, x1, x2) < 0 or min(y0, y1, y2) > height or max(y0, y1, y2) < 0:
            continue
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-9:
            continue
        xmin = max(int(math.floor(min(x0, x1, x2))), 0)
        xmax = min(int(math.ceil(max(x0, x1, x2))), width - 1)
        ymin = max(int(math.floor(min(y0, y1, y2))), 0)
        ymax = min(int(math.ceil(max(y0, y1, y2))), height - 1)
        if xmin > xmax or ymin > ymax:
            continue
        px = np.arange(xmin, xmax + 1, dtype=np.float64)[None, :] + 0.5
        py = np.arange(ymin, ymax + 1, dtype=np.float64)[:, None] + 0.5
        l0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / denom
        l1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / denom
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
        if not inside.any():
            continue
        depth = (l0 * zc[f, 0] + l1 * zc[f, 1] + l2 * zc[f, 2]).astype(np.float32)
        region = zbuf[ymin:ymax + 1, xmin:xmax + 1]
        update = inside & (depth < region)
        region[update] = depth[update]
    return zbuf


LIGHT_KEY = normalize([-0.42, -0.55, 0.72])


LIGHT_FILL = normalize([0.62, 0.28, 0.58])


LIGHT_RIM = normalize([0.10, 0.86, 0.50])


def env_color(R):
    z = R[:, 2]
    t = smoothstep(-0.35, 0.92, z)[:, None]
    low = np.array([0.016, 0.022, 0.036], dtype=np.float32)
    high = np.array([0.50, 0.63, 0.82], dtype=np.float32)
    col = low[None, :] * (1.0 - t) + high[None, :] * t
    k = np.clip(R @ LIGHT_KEY, 0.0, 1.0)
    col = col + (k ** 18)[:, None] * np.array([1.0, 0.92, 0.80], dtype=np.float32)[None, :] * 2.4
    f = np.clip(R @ LIGHT_FILL, 0.0, 1.0)
    col = col + (f ** 7)[:, None] * np.array([0.42, 0.62, 1.0], dtype=np.float32)[None, :] * 0.75
    r = np.clip(R @ LIGHT_RIM, 0.0, 1.0)
    col = col + (r ** 10)[:, None] * np.array([0.55, 0.85, 1.0], dtype=np.float32)[None, :] * 0.6
    return col.astype(np.float32)


def sample_texture(tex, uv):
    h, w = tex.shape[:2]
    u = np.clip(uv[:, 0], 0.0, 1.0) * (w - 1)
    v = np.clip(uv[:, 1], 0.0, 1.0) * (h - 1)
    x = u
    y = (h - 1) - v
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    x0 = np.clip(x0, 0, w - 2)
    y0 = np.clip(y0, 0, h - 2)
    fx = (x - x0).astype(np.float32)[:, None]
    fy = (y - y0).astype(np.float32)[:, None]
    c00 = tex[y0, x0]
    c10 = tex[y0, x0 + 1]
    c01 = tex[y0 + 1, x0]
    c11 = tex[y0 + 1, x0 + 1]
    return (c00 * (1 - fx) + c10 * fx) * (1 - fy) + (c01 * (1 - fx) + c11 * fx) * fy


def shade_pixels(P, N, UV, eye_pos, is_persp, forward, base_tex, emis_tex, material):
    N = normalize(N).astype(np.float32)
    if is_persp:
        V = normalize(eye_pos[None, :] - P).astype(np.float32)
    else:
        V = np.broadcast_to((-forward).astype(np.float32)[None, :], P.shape).copy()
    albedo = sample_texture(base_tex, UV)
    ndv = np.clip(np.einsum("ij,ij->i", N, V), 0.0, 1.0)
    R = normalize(2.0 * ndv[:, None] * N - V).astype(np.float32)
    env = env_color(R)
    metallic = float(material.get("metallic", 0.0))
    roughness = float(material.get("roughness", 0.5))
    f0 = (0.04 * (1.0 - metallic) + albedo * metallic).astype(np.float32)
    fres = f0 + (1.0 - f0) * ((1.0 - ndv) ** 5)[:, None]
    ndl1 = np.clip(N @ LIGHT_KEY.astype(np.float32), 0.0, 1.0)
    ndl2 = np.clip(N @ LIGHT_FILL.astype(np.float32), 0.0, 1.0)
    ndl3 = np.clip(N @ LIGHT_RIM.astype(np.float32), 0.0, 1.0)
    hemi = np.clip(0.46 + 0.20 * N[:, 2], 0.15, 1.0)
    diffuse_terms = hemi * 0.62 + ndl1 * 1.02 + ndl2 * 0.30 + ndl3 * 0.16
    diffuse = (1.0 - metallic) * albedo * diffuse_terms[:, None]
    env_gain = float(material.get("env_gain", 1.05))
    specular = fres * env * env_gain
    H1 = normalize(LIGHT_KEY[None, :] + V).astype(np.float32)
    H2 = normalize(LIGHT_FILL[None, :] + V).astype(np.float32)
    H3 = normalize(LIGHT_RIM[None, :] + V).astype(np.float32)
    nh1 = np.clip(np.einsum("ij,ij->i", N, H1), 0.0, 1.0)
    nh2 = np.clip(np.einsum("ij,ij->i", N, H2), 0.0, 1.0)
    nh3 = np.clip(np.einsum("ij,ij->i", N, H3), 0.0, 1.0)
    tight = int(np.clip(round(2.0 / max(roughness, 0.05) ** 4 - 2.0), 4, 400))
    spec_direct = f0 * (
        ((nh1 ** tight) * 1.15 * ndl1 + (nh1 ** 22) * 0.22 * ndl1)[:, None] * np.array([1.0, 0.96, 0.88], dtype=np.float32)[None, :]
        + ((nh2 ** 28) * 0.55 * ndl2)[:, None] * np.array([0.50, 0.70, 1.0], dtype=np.float32)[None, :]
        + ((nh3 ** 30) * 0.65 * ndl3)[:, None] * np.array([0.60, 0.88, 1.0], dtype=np.float32)[None, :]
    )
    color = ((diffuse + specular + spec_direct) * float(material.get("gain", 1.0))).astype(np.float32)
    emissive = sample_texture(emis_tex, UV) * float(material.get("emissive_strength", 1.0)) if emis_tex is not None else np.zeros_like(albedo)
    return np.clip(color, 0.0, 8.0), emissive.astype(np.float32)


def shadow_lookup(P, light_cam, depth_map, bias=1.4, pcf=2):
    sx, sy, z = project(light_cam, P)
    h, w = depth_map.shape
    ix = np.floor(sx).astype(np.int64)
    iy = np.floor(sy).astype(np.int64)
    acc = np.zeros(len(P), dtype=np.float32)
    count = 0
    for dy in range(-pcf, pcf + 1):
        for dx in range(-pcf, pcf + 1):
            xx = np.clip(ix + dx, 0, w - 1)
            yy = np.clip(iy + dy, 0, h - 1)
            sample = depth_map[yy, xx]
            acc += (z - bias <= sample).astype(np.float32)
            count += 1
    return acc / float(count)


def ground_background(cam, style, ground_z, origin_xy, light_cam, depth_map, shadow_strength):
    width, height = cam["width"], cam["height"]
    xs = np.arange(width, dtype=np.float32)[None, :] + 0.5
    ys = np.arange(height, dtype=np.float32)[:, None] + 0.5
    if cam["mode"] == "persp":
        rel_x = xs - width / 2.0
        rel_y = height / 2.0 - ys
        dx = cam["forward"][0] * cam["focal"] + cam["right"][0] * rel_x + cam["up"][0] * rel_y
        dy = cam["forward"][1] * cam["focal"] + cam["right"][1] * rel_x + cam["up"][1] * rel_y
        dz = cam["forward"][2] * cam["focal"] + cam["right"][2] * rel_x + cam["up"][2] * rel_y
        safe_dz = np.where(dz < -1e-3, dz, -1e-3)
        t = (ground_z - cam["eye"][2]) / safe_dz
        px = cam["eye"][0] + dx * t
        py = cam["eye"][1] + dy * t
        valid = dz < -1e-3
    else:
        scale = cam["scale"]
        rel_x = (xs - width / 2.0) / scale
        rel_y = -(ys - height / 2.0) / scale
        ox = cam["eye"][0] + cam["right"][0] * rel_x + cam["up"][0] * rel_y
        oy = cam["eye"][1] + cam["right"][1] * rel_x + cam["up"][1] * rel_y
        oz = cam["eye"][2] + cam["right"][2] * rel_x + cam["up"][2] * rel_y
        t = (ground_z - oz) / cam["forward"][2]
        px = ox + cam["forward"][0] * t
        py = oy + cam["forward"][1] * t
        valid = np.ones((height, width), dtype=bool)
    px = np.asarray(px, dtype=np.float32)
    py = np.asarray(py, dtype=np.float32)
    if px.ndim == 1:
        px = np.broadcast_to(px[None, :], (height, width)).copy()
        py = np.broadcast_to(py, (height, width)).copy()
    px = px - origin_xy[0]
    py = py - origin_xy[1]
    r2 = px * px + py * py
    if style == "studio":
        deep = np.array([0.012, 0.017, 0.027], dtype=np.float32)
        pool = np.array([0.050, 0.070, 0.100], dtype=np.float32)
        poolw = np.exp(-r2 / (250.0 ** 2))
        wave = 0.5 + 0.5 * np.sin(px * 0.035 + np.sin(py * 0.021) * 1.6)
        base = deep[None, None, :] * (1.0 - poolw[..., None] * 0.9) + pool[None, None, :] * (poolw * 0.9)[..., None]
        base = base * (0.92 + 0.10 * wave[..., None])
    elif style == "slate":
        deep = np.array([0.014, 0.019, 0.029], dtype=np.float32)
        pool = np.array([0.042, 0.056, 0.078], dtype=np.float32)
        poolw = np.exp(-r2 / (270.0 ** 2))
        base = deep[None, None, :] * (1.0 - poolw[..., None] * 0.95) + pool[None, None, :] * (poolw * 0.95)[..., None]
        ticks = (np.abs(np.sin(px * math.pi / 8.0)) < 0.03) | (np.abs(np.sin(py * math.pi / 8.0)) < 0.03)
        base = base + ticks[..., None].astype(np.float32) * np.array([0.006, 0.008, 0.012], dtype=np.float32)[None, None, :]
    else:
        base_color = np.array([0.052, 0.112, 0.066], dtype=np.float32)
        n1 = np.sin(px * 0.085 + np.sin(py * 0.061) * 2.1) + np.sin(py * 0.111 - px * 0.032)
        n2 = np.sin(px * 0.31 + py * 0.23) * np.sin(py * 0.27 - px * 0.19)
        mott = 0.86 + 0.10 * n1 + 0.045 * n2
        poolw = 0.62 + 0.38 * np.exp(-r2 / (520.0 ** 2))
        base = base_color[None, None, :] * (mott * poolw)[..., None]
        blade_grain = np.abs(np.sin((px * 0.7 + py * 0.4) * math.pi / 9.0)) < 0.06
        base = base * (1.0 - 0.10 * blade_grain[..., None])
    P3 = np.stack([px, py, np.full_like(px, ground_z)], axis=-1).reshape(-1, 3)
    shadow = shadow_lookup(P3, light_cam, depth_map).reshape(height, width) if depth_map is not None else np.zeros((height, width), dtype=np.float32)
    base = base * (1.0 - shadow_strength * (1.0 - shadow))[..., None]
    relx = (xs - width / 2.0) / (width / 2.0)
    rely = (ys - height / 2.0) / (height / 2.0)
    vignette = np.clip(1.0 - 0.30 * (relx * relx + rely * rely), 0.55, 1.0)
    base = base * vignette[..., None]
    fallback = np.array([0.010, 0.014, 0.022], dtype=np.float32)
    base = np.where(valid[..., None], base, fallback[None, None, :])
    return np.clip(base, 0.0, 6.0).astype(np.float32)


def tonemap_linear(linear, gamma=2.2):
    x = np.clip(linear, 0.0, 60.0)
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    mapped = np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0)
    return np.power(mapped, 1.0 / gamma)


def render_scene(camera, models, ground_style="studio", ground_z=-18.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1024, shadow_strength=0.7, bloom=True, bloom_radius=16, exposure=1.05, shadow_bias=1.4, pcf=2):
    cam = scale_camera(camera, ss)
    all_pos = np.concatenate([m["pos"].reshape(-1, 3) for m, _, _, _ in models], axis=0)
    center = (all_pos.min(axis=0) + all_pos.max(axis=0)) / 2.0
    radius = float(np.linalg.norm(all_pos - center, axis=1).max()) * 1.12
    light_cam = ortho_camera(center, -LIGHT_KEY, 2.0 * radius, shadow_res, shadow_res, up=(0.0, 1.0, 0.0))
    depth_map = raster_depth(light_cam, all_pos)
    color_buf = np.zeros((cam["height"], cam["width"], 3), dtype=np.float32)
    emis_buf = np.zeros((cam["height"], cam["width"], 3), dtype=np.float32)
    mask = np.zeros((cam["height"], cam["width"]), dtype=bool)
    zbuf = np.full((cam["height"], cam["width"]), np.inf, dtype=np.float32)
    width, height = cam["width"], cam["height"]
    for model, base_tex, emis_tex, material in models:
        pos = np.asarray(model["pos"], dtype=np.float64)
        nrm = np.asarray(model["nrm"], dtype=np.float64)
        uv = np.asarray(model["uv"], dtype=np.float64)
        sx, sy, zc = project(cam, pos.reshape(-1, 3))
        sx = sx.reshape(-1, 3)
        sy = sy.reshape(-1, 3)
        zc = zc.reshape(-1, 3)
        for f in range(sx.shape[0]):
            a, b, c = pos[f]
            n_geo = np.cross(b - a, c - a)
            if cam["mode"] == "persp":
                view_v = cam["eye"] - (a + b + c) / 3.0
            else:
                view_v = -cam["forward"]
            if float(np.dot(n_geo, view_v)) <= 0.0:
                continue
            if min(zc[f]) <= 1e-3:
                continue
            x0, x1, x2 = sx[f]
            y0, y1, y2 = sy[f]
            if max(x0, x1, x2) < 0 or min(x0, x1, x2) > width or max(y0, y1, y2) < 0 or min(y0, y1, y2) > height:
                continue
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-10:
                continue
            xmin = max(int(math.floor(min(x0, x1, x2))), 0)
            xmax = min(int(math.ceil(max(x0, x1, x2))), width - 1)
            ymin = max(int(math.floor(min(y0, y1, y2))), 0)
            ymax = min(int(math.ceil(max(y0, y1, y2))), height - 1)
            if xmin > xmax or ymin > ymax:
                continue
            px = np.arange(xmin, xmax + 1, dtype=np.float64)[None, :] + 0.5
            py = np.arange(ymin, ymax + 1, dtype=np.float64)[:, None] + 0.5
            l0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / denom
            l1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / denom
            l2 = 1.0 - l0 - l1
            inside = (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
            if not inside.any():
                continue
            if cam["mode"] == "persp":
                w0, w1, w2 = 1.0 / zc[f, 0], 1.0 / zc[f, 1], 1.0 / zc[f, 2]
                wsum = l0 * w0 + l1 * w1 + l2 * w2
                depth = 1.0 / wsum
            else:
                depth = l0 * zc[f, 0] + l1 * zc[f, 1] + l2 * zc[f, 2]
            region = zbuf[ymin:ymax + 1, xmin:xmax + 1]
            win = inside & (depth < region - 1e-7)
            if not win.any():
                continue
            ys, xs = np.nonzero(win)
            L0 = l0[win][:, None]
            L1 = l1[win][:, None]
            L2 = l2[win][:, None]
            if cam["mode"] == "persp":
                ws = wsum[win][:, None]
                P = (L0 * w0 * a + L1 * w1 * b + L2 * w2 * c) / ws
                Nn = (L0 * w0 * nrm[f, 0] + L1 * w1 * nrm[f, 1] + L2 * w2 * nrm[f, 2]) / ws
                UV = (L0 * w0 * uv[f, 0] + L1 * w1 * uv[f, 1] + L2 * w2 * uv[f, 2]) / ws
                eye = np.broadcast_to(cam["eye"], P.shape)
                cols, emc = shade_pixels(P, Nn, UV, cam["eye"], True, cam["forward"], base_tex, emis_tex, material)
            else:
                P = L0 * a + L1 * b + L2 * c
                Nn = L0 * nrm[f, 0] + L1 * nrm[f, 1] + L2 * nrm[f, 2]
                UV = L0 * uv[f, 0] + L1 * uv[f, 1] + L2 * uv[f, 2]
                cols, emc = shade_pixels(P, Nn, UV, cam["eye"], False, cam["forward"], base_tex, emis_tex, material)
            region[win] = depth[win]
            gy = ymin + ys
            gx = xmin + xs
            color_buf[gy, gx] = cols
            emis_buf[gy, gx] = emc
            mask[gy, gx] = True
    bg = ground_background(cam, ground_style, ground_z, origin_xy, light_cam, depth_map, shadow_strength)
    img = bg * (~mask)[..., None] + color_buf * mask[..., None]
    if bloom:
        small_w, small_h = max(1, width // 4), max(1, height // 4)
        small = emis_buf.reshape(small_h, 4, small_w, 4, 3).mean(axis=(1, 3)) if (height % 4 == 0 and width % 4 == 0) else resize_float(emis_buf, small_w, small_h)
        blurred = gauss_blur_small(small, max(1.0, bloom_radius * ss / 4.0)) * 0.85 + gauss_blur_small(small, max(1.0, bloom_radius * ss / 1.2)) * 0.55
        glow = resize_float(blurred.astype(np.float32), width, height)
        img = img + glow * 0.55
    mapped = tonemap_linear(img * exposure)
    if ss > 1:
        mapped = mapped.reshape(height // ss, ss, width // ss, ss, 3).mean(axis=(1, 3))
    return Image.fromarray((np.clip(mapped, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB")


def save_preview(img, name):
    PREVIEW.mkdir(parents=True, exist_ok=True)
    path = PREVIEW / name
    img.save(path, optimize=True)
    lum = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    print("saved %s %dx%d mean=%.3f std=%.3f" % (path.name, img.size[0], img.size[1], float(lum.mean()), float(lum.std())), flush=True)
    return path


def chip_right(img, right_x, y, s, size=22, fg=TEXT, bg=(24, 34, 48), kind="regular", pad_x=18, pad_y=10, outline=(46, 62, 82)):
    draw = ImageDraw.Draw(img)
    font = get_font(kind, size)
    box = draw.textbbox((0, 0), s, font=font, anchor="lt")
    width = box[2] - box[0] + 2 * pad_x
    return chip(img, (right_x - width, y), s, size=size, fg=fg, bg=bg, kind=kind, pad_x=pad_x, pad_y=pad_y, outline=outline)


def scrim(img, box, alpha=130, color=(6, 10, 16), radius=16):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=color + (alpha,))
    merged = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    img.paste(merged)


def assert_text_width(s, size, kind, max_width):
    font = get_font(kind, size)
    width = ImageDraw.Draw(Image.new("RGB", (8, 8))).textlength(s, font=font)
    assert width <= max_width, (s, width, max_width)


def world_polyline(cam, pts, offset=(0, 0)):
    sx, sy, _ = project(cam, np.asarray(pts, dtype=np.float64))
    return [(float(sx[i]) + offset[0], float(sy[i]) + offset[1]) for i in range(len(sx))]


def draw_world_circle(img, cam, center_x, center_y, radius, color, width=2, offset=(0, 0), dashes=True, segments=180, closed=True, fill=None, z=0.0):
    angles = np.linspace(0.0, 2.0 * math.pi, segments + 1)
    pts3 = np.stack([center_x + radius * np.cos(angles), center_y + radius * np.sin(angles), np.full_like(angles, z)], axis=-1)
    pts2 = world_polyline(cam, pts3, offset)
    draw = ImageDraw.Draw(img)
    if fill is not None:
        draw.polygon(pts2, fill=fill)
    for i in range(segments):
        if dashes and i % 2 == 1:
            continue
        draw.line((pts2[i][0], pts2[i][1], pts2[i + 1][0], pts2[i + 1][1]), fill=color, width=width)
    return pts2


def load_candidate_manifest():
    return json.loads(CAND_MANIFEST.read_text(encoding="utf-8"))


def draw_arrow(img, p0, p1, color, width=4, head=15):
    draw = ImageDraw.Draw(img)
    draw.line((p0[0], p0[1], p1[0], p1[1]), fill=color, width=width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for s in (-1, 1):
        q = (p1[0] - head * math.cos(ang + s * 0.52), p1[1] - head * math.sin(ang + s * 0.52))
        draw.line((p1[0], p1[1], q[0], q[1]), fill=color, width=width)


def panel_border(img, box, color=(42, 58, 78)):
    ImageDraw.Draw(img).rounded_rectangle(box, radius=10, outline=color, width=1)


def overlay_crop(img, box, size):
    crop = img.crop(box)
    return ImageOps.fit(crop, size, method=Image.Resampling.LANCZOS)


def add_panel_bounds(img, cam, x0, y0, lo, hi, color=(72, 132, 156)):
    pts = [(lo[0], lo[1], 0.0), (hi[0], lo[1], 0.0), (hi[0], hi[1], 0.0), (lo[0], hi[1], 0.0)]
    pts2 = world_polyline(cam, pts, (x0, y0))
    draw = ImageDraw.Draw(img)
    for i in range(4):
        draw_dashed_segment(draw, pts2[i], pts2[(i + 1) % 4], color, width=2, dash=14, gap=9)


def formation_instances(base_model, count, orbit_angle=0.0, radius=140.0):
    instances = []
    for index in range(count):
        slot = 360.0 / count * index
        angle = math.radians(slot + orbit_angle)
        yaw = slot + orbit_angle + 90.0
        instances.append(transform_model(base_model, yaw_deg=yaw, translate=(radius * math.cos(angle), radius * math.sin(angle), 0.0)))
    return instances


def make_tail_hero():
    width, height = 1600, 1200
    model = load_model(BLADE_OBJ)
    tex = load_texture(BLADE_BASE)
    emis = load_texture(BLADE_EMIS)
    pts = model["pos"].reshape(-1, 3)
    cam = fit_perspective(pts, (-0.44, -0.70, 0.59), 25.0, width, height, (170, 250, 1440, 1110))
    img = render_scene(cam, [(model, tex, emis, BLADE_MAT)], "studio", ground_z=-24.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1400, shadow_strength=0.72, bloom=True, bloom_radius=20, exposure=1.06)
    chip(img, (56, 44), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    chip_right(img, width - 56, 44, "程序化原创 · CC0-1.0", 22, fg=MUTED, bg=(18, 24, 35), outline=(40, 52, 68))
    text_on(img, (54, 96), "大肥鱼 · 鲸尾环绕刃", 62, TEXT, "bold")
    text_on(img, (58, 188), "单刃近景 · 只有弯分叉的鲸尾鳍：两片水平尾叶朝 +X，尾柄向 -X 收窄；无刀柄、握把或柄头", 22, MUTED)
    text_on(img, (56, height - 62), "仅候选：尚未导入 UE，未替换现役 SM_Scythe，也未改动 Content/Config/Source", 21, MUTED)
    chip_right(img, width - 56, height - 78, "3828 三角面 · 1024² 基色 + 自发光", 22, fg=GOLD, bg=(26, 24, 22), outline=(74, 60, 38))
    return save_preview(img, "01_whale_tail_hero_closeup.png")


def make_tail_topdown():
    width, height = 1600, 1080
    manifest = load_candidate_manifest()
    shape = manifest["meshes"]["whale_tail_blade"]["shape"]
    notch_x = float(shape["notch_x_cm"])
    model = load_model(BLADE_OBJ)
    tex = load_texture(BLADE_BASE)
    emis = load_texture(BLADE_EMIS)
    pts = model["pos"].reshape(-1, 3)
    cam = fit_ortho(pts, (0.0, 0.0, -1.0), width, height, (150, 160, 1450, 880), up=(0.0, 1.0, 0.0))
    img = render_scene(cam, [(model, tex, emis, BLADE_MAT)], "slate", ground_z=-24.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1400, shadow_strength=0.60, bloom=True, bloom_radius=16, exposure=1.06)
    add_panel_bounds(img, cam, 0, 0, (-79.5, -46.07), (88.0, 46.07))
    line = world_polyline(cam, np.array([[notch_x, -45.5, 0.0], [notch_x, 45.5, 0.0]]), (0, 0))
    draw = ImageDraw.Draw(img)
    draw_dashed_segment(draw, line[0], line[1], GOLD, width=2, dash=10, gap=8)
    chip(img, (46, 24), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (44, 60), "鲸尾环绕刃 · 俯视近景", 44, TEXT, "bold")
    text_on(img, (width - 46, 84), "俯视正投影 · 167.5 × 92.14 cm · +X 向右", 22, MUTED, anchor="rt")
    text_on(img, (44, 900), "轮廓判读：两片水平尾叶在 +X 分叉，中央 V 形缺口深约 27.8 cm；尾柄向 -X 收窄成单根。", 22, MUTED)
    text_on(img, (44, 938), "全部是几何体本身，没有刀柄、握把、柄头、皮带缠绕或文字标识。", 22, MUTED)
    text_on(img, (44, 978), "淡青虚线：标称包围盒；金色虚线：缺口起点 x≈%.1f cm。" % notch_x, 20, GOLD)
    draw_arrow(img, (1400, 990), (1515, 990), ACCENT, width=4, head=14)
    text_on(img, (1528, 990), "+X", 24, ACCENT, "bold", anchor="lm")
    text_on(img, (44, height - 34), "离线渲染源 OBJ，不是实机截图；仅候选，未导入 UE、未替换现役 SM_Scythe。", 20, DIM)
    return save_preview(img, "02_whale_tail_topdown_closeup.png")


def make_tail_before_after():
    width, height = 1840, 1120
    pw, ph = 880, 720
    py = 224
    xs = (36, 924)
    old = load_model(ACTIVE_OBJ)
    old_tex = load_texture(ACTIVE_TEX)
    cand = load_model(BLADE_OBJ)
    cand_tex = load_texture(BLADE_BASE)
    cand_emis = load_texture(BLADE_EMIS)
    scale = min((pw - 64) / 167.5, (ph - 64) / 92.14)
    cam = ortho_camera((4.25, 0.0, 0.0), (0.0, 0.0, -1.0), ph / scale, pw, ph, up=(0.0, 1.0, 0.0))
    old_img = render_scene(cam, [(old, old_tex, None, OLD_MAT)], "slate", ground_z=-26.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1200, shadow_strength=0.58, bloom=True, bloom_radius=14, exposure=1.10)
    cand_img = render_scene(cam, [(cand, cand_tex, cand_emis, BLADE_MAT)], "slate", ground_z=-26.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1200, shadow_strength=0.60, bloom=True, bloom_radius=14, exposure=1.06)
    img = Image.new("RGB", (width, height), BG)
    for panel_img, x0 in ((old_img, xs[0]), (cand_img, xs[1])):
        img.paste(panel_img, (x0, py))
        panel_border(img, (x0, py, x0 + pw - 1, py + ph - 1), (40, 55, 72))
        add_panel_bounds(img, cam, x0, py, (-79.5, -46.07), (88.0, 46.07))
    chip(img, (44, 24), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (42, 62), "俯视对照 · 同一标称包围盒", 44, TEXT, "bold")
    text_on(img, (width - 44, 86), "正投影 · 同一中心与比例 · 标称包围盒 167.5 × 92.14 cm", 23, MUTED, anchor="rt")
    text_on(img, (xs[0] + 4, 162), "改版前 · SM_Scythe", 28, TEXT, "bold")
    text_on(img, (xs[0] + 4 + 312, 168), "现役 · 有柄镰刀", 22, GOLD)
    text_on(img, (xs[1] + 4, 162), "候选 · 鲸尾环绕刃", 28, TEXT, "bold")
    text_on(img, (xs[1] + 4 + 310, 168), "仅候选 · 未接入", 22, ACCENT)
    text_on(img, (xs[0] + 4, py + ph + 16), "木柄、握把与柄头占据后中线；刀身只是前端的弯刃。", 22, MUTED)
    text_on(img, (xs[1] + 4, py + ph + 16), "弯分叉鲸尾鳍：两片水平尾叶朝 +X，尾柄向 -X 收窄，单连通实体。", 22, MUTED)
    text_on(img, (44, height - 54), "虚线为两者共用的标称平面包围盒；离线渲染源模型，不是实机截图，未导入 UE、未替换现役资产。", 21, DIM)
    return save_preview(img, "03_whale_tail_topdown_before_after.png")


def make_formation():
    width, height = 1960, 984
    pw, ph = 604, 650
    py = 210
    xs = (38, 678, 1318)
    base = load_model(BLADE_OBJ)
    tex = load_texture(BLADE_BASE)
    emis = load_texture(BLADE_EMIS)
    groups = []
    all_fit = []
    for count in (2, 3, 4):
        instances = formation_instances(base, count, 0.0, 140.0)
        groups.append((count, instances))
        for inst in instances:
            all_fit.append(inst["pos"].reshape(-1, 3))
    angles = np.linspace(0.0, 2.0 * math.pi, 180)
    ring = np.stack([140.0 * np.cos(angles), 140.0 * np.sin(angles), np.zeros_like(angles)], axis=-1)
    all_fit.append(ring)
    fit_points = np.concatenate(all_fit, axis=0)
    cam = fit_ortho(fit_points, (0.0, 0.0, -1.0), pw, ph, (24, 34, pw - 24, ph - 30), up=(0.0, 1.0, 0.0))
    img = Image.new("RGB", (width, height), BG)
    for (count, instances), x0 in zip(groups, xs):
        panel = render_scene(cam, [(inst, tex, emis, BLADE_MAT) for inst in instances], "arena", ground_z=-24.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1200, shadow_strength=0.62, bloom=True, bloom_radius=14, exposure=1.05)
        img.paste(panel, (x0, py))
        draw_world_circle(img, cam, 0.0, 0.0, 140.0, (118, 172, 156), width=2, offset=(x0, py), dashes=True, segments=144)
        draw_world_circle(img, cam, 0.0, 0.0, 31.0, (240, 250, 255), width=3, offset=(x0, py), dashes=False, segments=72, fill=(206, 226, 236))
        draw_world_circle(img, cam, 0.0, 0.0, 10.0, (32, 52, 60), width=1, offset=(x0, py), dashes=False, segments=24, fill=(32, 52, 60))
        sx, sy, _ = project(cam, np.array([[39.0, 0.0, 0.0]]))
        text_on(img, (int(x0 + sx[0]), int(py + sy[0])), "玩家", 18, (228, 242, 236), anchor="lm")
        panel_border(img, (x0, py, x0 + pw - 1, py + ph - 1), (42, 62, 56))
        text_on(img, (x0 + 4, 160), "%d 刃 · 间隔 %d°" % (count, 360 // count), 30, TEXT, "bold")
        slots = " / ".join("%d°" % (360 // count * i) for i in range(count))
        text_on(img, (x0 + pw - 4, 168), "SlotAngle " + slots, 19, MUTED, anchor="rt")
    chip(img, (38, 22), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (36, 60), "等角排布 · 2 / 3 / 4 刃俯视示意", 42, TEXT, "bold")
    text_on(img, (width - 38, 84), "环绕半径 140 cm · OrbitAngle = 0° · 切线朝向（SlotAngle + 90°）", 22, MUTED, anchor="rt")
    text_on(img, (38, height - 52), "按预览约定绘制的俯视正投影示意，玩家为圆形占位；绿色地面仅作示意。仅候选外观，未接入游戏。", 21, DIM)
    return save_preview(img, "04_whale_tail_formation_2_3_4_topdown.png")


def make_whale_hero():
    width, height = 1600, 1200
    model = load_model(PROJ_OBJ)
    tex = load_texture(PROJ_BASE)
    emis = load_texture(PROJ_EMIS)
    pts = model["pos"].reshape(-1, 3)
    cam = fit_perspective(pts, (0.62, -0.60, 0.50), 25.0, width, height, (180, 270, 1420, 1090))
    img = render_scene(cam, [(model, tex, emis, PROJ_MAT)], "studio", ground_z=-16.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1400, shadow_strength=0.70, bloom=True, bloom_radius=18, exposure=1.08)
    chip(img, (56, 44), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    chip_right(img, width - 56, 44, "程序化原创 · CC0-1.0", 22, fg=MUTED, bg=(18, 24, 35), outline=(40, 52, 68))
    text_on(img, (54, 96), "小鲸鱼弹 · 单弹 3/4 近景", 62, TEXT, "bold")
    text_on(img, (58, 188), "蓝色 Q 版小鲸鱼：圆钝头朝 +X，带侧鳍、收窄尾柄和两片水平尾叶；大眼与背部喷水纹", 22, MUTED)
    text_on(img, (56, height - 62), "仅候选：尚未导入 UE，未替换现役 SM_Bullet，也未改动 Content/Config/Source", 21, MUTED)
    chip_right(img, width - 56, height - 78, "3928 三角面 · 1024² 基色 + 自发光", 22, fg=GOLD, bg=(26, 24, 22), outline=(74, 60, 38))
    return save_preview(img, "05_whale_projectile_hero_closeup.png")


def make_whale_size_compare():
    width, height = 1840, 1080
    pw, ph = 880, 380
    py = 236
    xs = (36, 924)
    old = load_model(ACTIVE_BULLET_OBJ)
    old_tex = load_texture(ACTIVE_BULLET_TEX)
    cand = load_model(PROJ_OBJ)
    cand_tex = load_texture(PROJ_BASE)
    cand_emis = load_texture(PROJ_EMIS)
    scale = min((pw - 70) / 62.0, (ph - 46) / 14.84)
    cam = ortho_camera((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), ph / scale, pw, ph, up=(0.0, 1.0, 0.0))
    old_img = render_scene(cam, [(old, old_tex, None, OLD_BULLET_MAT)], "slate", ground_z=-16.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1100, shadow_strength=0.58, bloom=True, bloom_radius=14, exposure=1.12)
    cand_img = render_scene(cam, [(cand, cand_tex, cand_emis, PROJ_MAT)], "slate", ground_z=-16.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1100, shadow_strength=0.58, bloom=True, bloom_radius=14, exposure=1.08)
    img = Image.new("RGB", (width, height), BG)
    for panel_img, x0 in ((old_img, xs[0]), (cand_img, xs[1])):
        img.paste(panel_img, (x0, py))
        panel_border(img, (x0, py, x0 + pw - 1, py + ph - 1), (40, 55, 72))
        add_panel_bounds(img, cam, x0, py, (-30.0, -7.42), (32.0, 7.42))
        draw_arrow(img, (x0 + pw - 128, py + 34), (x0 + pw - 46, py + 34), ACCENT, width=3, head=12)
        text_on(img, (x0 + pw - 40, py + 34), "+X", 21, ACCENT, "bold", anchor="lm")
    chip(img, (44, 24), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (42, 60), "鲸鱼弹俯视对照 · 同一大小与枢轴", 44, TEXT, "bold")
    text_on(img, (width - 44, 84), "正投影 · 同一相机与比例 · 标称包围盒 62 × 14.84 cm", 23, MUTED, anchor="rt")
    text_on(img, (xs[0] + 4, 166), "改版前 · SM_Bullet", 28, TEXT, "bold")
    text_on(img, (xs[0] + 4 + 302, 172), "现役 · 黄铜尖弹", 22, GOLD)
    text_on(img, (xs[1] + 4, 166), "候选 · 小鲸鱼弹", 28, TEXT, "bold")
    text_on(img, (xs[1] + 4 + 262, 172), "仅候选 · 未接入", 22, ACCENT)
    text_on(img, (xs[0] + 4, py + ph + 16), "现役子弹：黄铜与紫铜渐变，细长尖弹。", 22, MUTED)
    text_on(img, (xs[1] + 4, py + ph + 16), "小鲸鱼：圆钝头、侧鳍、收窄尾柄、水平尾叶；大眼与背部喷水纹。", 22, MUTED)
    text_on(img, (44, 692), "本地包围盒与朝向一致", 30, TEXT, "bold")
    x = 44
    for label in ("长度 62.0 cm", "宽 14.84 cm", "高 15.6 cm", "弹头 / 鼻尖 +X", "枢轴与缩放沿用现役网格"):
        nx, _ = chip(img, (x, 744), label, 22, fg=ACCENT, bg=(18, 28, 42), outline=(44, 74, 96))
        x = nx + 18
    text_on(img, (44, 818), "黄色虚线是标称平面包围盒。鱼尾水平展开，鱼头朝右（+X）；大小、枢轴与朝向都对齐现役 SM_Bullet。", 22, MUTED)
    text_on(img, (44, 862), "鲸鱼弹近景、俯视大小对照与 +X 飞行示意分放在 05 / 06 / 07 三张预览中。", 22, MUTED)
    text_on(img, (44, height - 54), "离线渲染源 OBJ，俯视正投影，不是实机截图；未导入 UE、未替换现役资产。", 21, DIM)
    return save_preview(img, "06_whale_projectile_topdown_size_compare.png")


def make_whale_flight():
    width, height = 1840, 1080
    base = load_model(PROJ_OBJ)
    tex = load_texture(PROJ_BASE)
    emis = load_texture(PROJ_EMIS)
    x_positions = (-120.0, 0.0, 120.0)
    instances = [transform_model(base, yaw_deg=0.0, translate=(x, 0.0, 0.0)) for x in x_positions]
    scale = (width - 140.0) / 302.0
    cam = ortho_camera((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), height / scale, width, height, up=(0.0, 1.0, 0.0))
    img = render_scene(cam, [(inst, tex, emis, PROJ_MAT) for inst in instances], "slate", ground_z=-14.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1300, shadow_strength=0.55, bloom=True, bloom_radius=14, exposure=1.08)
    draw = ImageDraw.Draw(img)
    for x in x_positions:
        trail = world_polyline(cam, np.array([[x - 64.0, 0.0, 0.0], [x - 24.0, 0.0, 0.0]]), (0, 0))
        draw_dashed_segment(draw, trail[0], trail[1], (104, 196, 224), width=3, dash=12, gap=8)
    p0 = project(cam, np.array([[-46.0, 62.0, 0.0]]))
    p1 = project(cam, np.array([[46.0, 62.0, 0.0]]))
    draw_arrow(img, (int(p0[0][0]), int(p0[1][0])), (int(p1[0][0]), int(p1[1][0])), ACCENT, width=4, head=16)
    text_on(img, (int(p1[0][0]) + 16, int(p1[1][0])), "+X 飞行方向", 24, ACCENT, "bold", anchor="lm")
    chip(img, (40, 24), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (38, 58), "鲸鱼弹飞行示意 · 俯视 +X", 44, TEXT, "bold")
    text_on(img, (width - 44, 86), "朝 +X 直飞 · 同比例 · 间距仅作示意", 22, MUTED, anchor="rt")
    text_on(img, (44, height - 94), "俯视正投影：三枚鲸鱼弹都保持本地 +X 朝右，不改朝向；蓝色虚线为运动方向提示。", 21, MUTED)
    text_on(img, (44, height - 58), "仅候选外观示意，不代表射速、伤害或分裂；未接入游戏，未导入 UE。", 21, DIM)
    return save_preview(img, "07_whale_projectile_flight.png")


def make_game_camera():
    width, height = 1840, 1100
    base = load_model(BLADE_OBJ)
    tex = load_texture(BLADE_BASE)
    emis = load_texture(BLADE_EMIS)
    instances = formation_instances(base, 4, 45.0, 140.0)
    proj = load_model(PROJ_OBJ)
    ptex = load_texture(PROJ_BASE)
    pemis = load_texture(PROJ_EMIS)
    bullets = [transform_model(proj, yaw_deg=0.0, translate=(x, -24.0, 0.0)) for x in (70.0, 185.0, 300.0)]
    pitch = math.radians(75.0)
    eye = (-math.cos(pitch) * 800.0, 0.0, math.sin(pitch) * 800.0)
    cam = perspective_camera(eye, (0.0, 0.0, -6.0), 90.0, width, height, up=(0.0, 0.0, 1.0))
    models = [(inst, tex, emis, BLADE_MAT) for inst in instances] + [(inst, ptex, pemis, PROJ_MAT) for inst in bullets]
    img = render_scene(cam, models, "arena", ground_z=-22.0, origin_xy=(0.0, 0.0), ss=2, shadow_res=1400, shadow_strength=0.62, bloom=True, bloom_radius=15, exposure=1.06)
    draw_world_circle(img, cam, 0.0, 0.0, 33.0, (242, 250, 255), width=3, offset=(0, 0), dashes=False, segments=72, fill=(207, 227, 237))
    draw_world_circle(img, cam, 0.0, 0.0, 11.0, (32, 52, 60), width=1, offset=(0, 0), dashes=False, segments=24, fill=(32, 52, 60))
    sx, sy, _ = project(cam, np.array([[0.0, -46.0, 0.0]]))
    text_on(img, (int(sx[0]), int(sy[0])), "玩家占位", 20, (228, 242, 236), anchor="mt")
    scrim(img, (26, 22, 1280, 192), alpha=150, radius=18)
    chip(img, (44, 36), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (42, 82), "游戏镜头近似 · 4 刃环绕 + 发射鲸鱼弹", 44, TEXT, "bold")
    text_on(img, (44, 146), "pitch -75° · 臂长 800 cm · FOV 90°（假定）· OrbitAngle 45° · 三枚鲸鱼弹沿 +X 示意", 22, MUTED)
    bs = project(cam, np.array([[185.0, -24.0, 14.0]]))
    bx, by = int(bs[0][0]), int(bs[1][0])
    scrim(img, (bx + 12, by - 26, bx + 236, by + 24), alpha=150, radius=10)
    text_on(img, (bx + 24, by - 1), "鲸鱼弹 ×3 沿 +X", 20, ACCENT, "bold", anchor="lm")
    scrim(img, (26, height - 148, width - 26, height - 24), alpha=150, radius=16)
    text_on(img, (46, height - 118), "离线示意：绿色地面与圆形玩家标记为占位，不是实机截图；最终光照以接入后为准。", 22, MUTED)
    text_on(img, (width - 46, height - 74), "鲸尾刃 167.5 cm · 鲸鱼弹 62 cm · 4 刃等角排布", 21, GOLD, anchor="rb")
    return save_preview(img, "08_game_camera_overview.png")


def make_texture_overview():
    width, height = 1900, 1180
    manifest = load_candidate_manifest()
    b = manifest["meshes"]["whale_tail_blade"]
    p = manifest["meshes"]["whale_projectile"]
    bs = b["shape"]
    ps = p["shape"]
    img = Image.new("RGB", (width, height), BG)
    chip(img, (44, 24), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    text_on(img, (42, 60), "贴图与结构速览", 44, TEXT, "bold")
    text_on(img, (width - 44, 86), "1024² RGB × 4 · 左半背侧 / 右半腹侧 · 程序化原创", 22, MUTED, anchor="rt")
    size = 390
    cols = (40, 470)
    rows = (160, 690)
    entries = (
        (BLADE_BASE, "鲸尾刃 · 基色（左半背侧，右半腹侧）"),
        (BLADE_EMIS, "鲸尾刃 · 自发光"),
        (PROJ_BASE, "鲸鱼弹 · 基色（左半背侧，右半腹侧）"),
        (PROJ_EMIS, "鲸鱼弹 · 自发光"),
    )
    for idx, (path, caption) in enumerate(entries):
        x0 = cols[idx % 2]
        y0 = rows[idx // 2]
        with Image.open(path) as im:
            tile = im.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
        img.paste(tile, (x0, y0))
        ImageDraw.Draw(img).rectangle((x0 - 1, y0 - 1, x0 + size, y0 + size), outline=(48, 64, 84), width=1)
        text_on(img, (x0, y0 + size + 10), caption, 20, MUTED)
    x = 900
    y = 152
    text_on(img, (x, y), "鲸尾环绕刃", 26, TEXT, "bold")
    y += 38
    lines = (
        ("%d 三角面 · 单连通闭合流形 · 欧拉数 2 · 体积 %.0f cm³" % (b["triangles"], b["solid"]["volume_cm3"]), 20),
        ("包围盒 167.5 × 92.14 × 14.78 cm；枢轴与朝向沿用现役 SM_Scythe", 20),
        ("投影面积 %.0f cm² · 包围盒填充 %.1f%% · 分叉缺口深 %.2f cm" % (bs["projected_area_cm2"], bs["fill_ratio"] * 100.0, bs["fork_depth_cm"]), 20),
        ("尾柄宽 %.2f / %.2f / %.2f cm @ x=-70 / -35 / -20；无握柄、无柄头" % (bs["stock_widths_cm"]["-70.0"], bs["stock_widths_cm"]["-35.0"], bs["stock_widths_cm"]["-20.0"]), 20),
    )
    for line, fs in lines:
        assert_text_width(line, fs, "regular", 960)
        text_on(img, (x, y), line, fs, MUTED)
        y += 31
    y += 18
    text_on(img, (x, y), "小鲸鱼弹", 26, TEXT, "bold")
    y += 38
    lines = (
        ("%d 三角面 · 4 个闭合壳：身体、尾鳍、左右鳍 · 欧拉数 8" % p["triangles"], 20),
        ("包围盒 62 × 14.84 × 15.6 cm；枢轴与朝向沿用现役 SM_Bullet", 20),
        ("投影面积 %.0f cm² · 包围盒填充 %.1f%% · 后部分叉缺口深 %.2f cm" % (ps["projected_area_cm2"], ps["fill_ratio"] * 100.0, ps["fork_depth_cm"]), 20),
        ("背侧深蓝、冰蓝边缘高光；大眼、腮红、小嘴与背部喷水纹", 20),
        ("腹侧浅蓝白，带纵向腹褶；水平尾叶与侧鳍有鳍条细纹", 20),
    )
    for line, fs in lines:
        assert_text_width(line, fs, "regular", 960)
        text_on(img, (x, y), line, fs, MUTED)
        y += 31
    y += 18
    text_on(img, (x, y), "贴图与程序", 26, TEXT, "bold")
    y += 38
    lines = (
        ("四张 1024² RGB：基色 + 自发光；左半背侧，右半腹侧", 20),
        ("程序化原创，numpy + Pillow；seed 13620；无外部素材、无在线生成", 20),
        ("基色与自发光均为候选意图，未在引擎创建或导入材质", 20),
        ("贴图未使用区域：基色填深海军蓝，自发光为黑", 20),
    )
    for line, fs in lines:
        assert_text_width(line, fs, "regular", 960)
        text_on(img, (x, y), line, fs, MUTED)
        y += 31
    assert y <= height - 60, y
    text_on(img, (44, height - 40), "数值来自 candidate_manifest.json 与离线校验；未经用户目视确认前，不导入、不替换。", 19, DIM)
    return save_preview(img, "09_texture_overview.png")


def make_overview():
    width, height = 2000, 1310
    manifest = load_candidate_manifest()
    bs = manifest["meshes"]["whale_tail_blade"]["shape"]
    bt = manifest["meshes"]["whale_tail_blade"]["triangles"]
    pt = manifest["meshes"]["whale_projectile"]["triangles"]
    img = Image.new("RGB", (width, height), BG)
    chip(img, (44, 22), "R6 · #136 改版视觉候选", 22, fg=ACCENT, bg=(18, 28, 42), outline=(40, 70, 92))
    chip_right(img, width - 44, 22, "程序化原创 · CC0-1.0 · 仅候选", 22, fg=MUTED, bg=(18, 24, 35), outline=(40, 52, 68))
    text_on(img, (42, 56), "大肥鱼 · 鲸尾环绕刃 + 小鲸鱼弹", 54, TEXT, "bold")
    text_on(img, (width - 44, 92), "只看外观 · 未导入 UE · 未改动 Content/Config/Source", 22, MUTED, anchor="rt")
    with Image.open(PREVIEW / "01_whale_tail_hero_closeup.png") as src:
        tail_hero = ImageOps.fit(src.convert("RGB").crop((150, 246, 1460, 1110)), (930, 650), method=Image.Resampling.LANCZOS)
    with Image.open(PREVIEW / "05_whale_projectile_hero_closeup.png") as src:
        whale_hero = ImageOps.fit(src.convert("RGB").crop((160, 260, 1440, 1100)), (930, 650), method=Image.Resampling.LANCZOS)
    img.paste(tail_hero, (36, 150))
    img.paste(whale_hero, (1034, 150))
    panel_border(img, (36, 150, 36 + 930 - 1, 150 + 650 - 1), (44, 62, 84))
    panel_border(img, (1034, 150, 1034 + 930 - 1, 150 + 650 - 1), (44, 62, 84))
    chip(img, (52, 164), "鲸尾环绕刃 · 3/4 近景", 20, fg=TEXT, bg=(16, 26, 40), outline=(46, 68, 92))
    chip(img, (1050, 164), "小鲸鱼弹 · 3/4 近景", 20, fg=TEXT, bg=(16, 26, 40), outline=(46, 68, 92))
    text_on(img, (42, 812), "鲸尾环绕刃 · 弯分叉尾叶朝 +X，尾柄向 -X 收窄，无刀柄、握把或柄头", 22, MUTED)
    text_on(img, (1040, 812), "小鲸鱼弹 · 圆钝头朝 +X，带侧鳍、收窄尾柄与水平尾叶；大眼与背部喷水纹", 22, MUTED)
    with Image.open(PREVIEW / "02_whale_tail_topdown_closeup.png") as src:
        tail_top = ImageOps.fit(src.convert("RGB").crop((150, 160, 1450, 880)), (600, 332), method=Image.Resampling.LANCZOS)
    with Image.open(PREVIEW / "06_whale_projectile_topdown_size_compare.png") as src:
        whale_top = ImageOps.fit(src.convert("RGB").crop((934, 240, 1794, 612)), (600, 260), method=Image.Resampling.LANCZOS)
    img.paste(tail_top, (40, 886))
    img.paste(whale_top, (670, 922))
    panel_border(img, (40, 886, 40 + 600 - 1, 886 + 332 - 1), (46, 64, 84))
    panel_border(img, (670, 922, 670 + 600 - 1, 922 + 260 - 1), (46, 64, 84))
    chip(img, (54, 898), "鲸尾刃 · 俯视", 19, fg=TEXT, bg=(16, 26, 40), outline=(46, 68, 92))
    chip(img, (684, 934), "鲸鱼弹 · 俯视对照", 19, fg=TEXT, bg=(16, 26, 40), outline=(46, 68, 92))
    text_on(img, (1300, 886), "轮廓与文件", 26, TEXT, "bold")
    y = 930
    lines = (
        "鲸尾刃：两片水平尾叶朝 +X 分叉，缺口深 %.2f cm；" % bs["fork_depth_cm"],
        "尾柄向 -X 收窄，x=-70 处宽 %.2f cm；无握柄、无柄头。" % bs["stock_widths_cm"]["-70.0"],
        "小鲸鱼弹：圆钝头朝 +X，带侧鳍、收窄尾柄与水平尾叶。",
        "鲸尾刃 %d 三角面；小鲸鱼弹 %d 三角面。" % (bt, pt),
        "各 1024² 基色 + 自发光；程序化原创，CC0-1.0。",
        "仍待用户目视确认；通过后才导入 UE，不改数值与逻辑。",
        "未导入、未改 Content/Config/Source、未合并、未 push。",
    )
    for line in lines:
        assert_text_width(line, 20, "regular", 660)
        text_on(img, (1300, y), line, 20, MUTED)
        y += 34
    text_on(img, (44, 1234), "俯视小图来自 02 与 06 预览的渲染区域；这是离线渲染的候选总览，不是实机截图。", 20, DIM)
    text_on(img, (44, height - 36), "仅候选外观：未导入 UE、未替换现役 SM_Scythe / SM_Bullet、未修改 Content/Config/Source；视觉是否通过由用户确认。", 19, DIM)
    return save_preview(img, "00_overview.png")


def update_manifest_previews():
    manifest = load_candidate_manifest()
    entries = manifest.get("previews") or []
    for entry in entries:
        path = CAND / str(entry.get("path", ""))
        if not path.is_file():
            continue
        with Image.open(path) as im:
            entry["width"], entry["height"] = im.size
        entry["bytes"] = path.stat().st_size
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest["previews"] = entries
    CAND_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("manifest preview metadata updated", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    jobs = (
        ("tail_hero", make_tail_hero),
        ("tail_top", make_tail_topdown),
        ("tail_before_after", make_tail_before_after),
        ("formation", make_formation),
        ("whale_hero", make_whale_hero),
        ("whale_size", make_whale_size_compare),
        ("flight", make_whale_flight),
        ("gamecam", make_game_camera),
        ("textures", make_texture_overview),
    )
    only = set(filter(None, args.only.split(",")))
    for name, fn in jobs:
        if only and name not in only:
            continue
        started = time.time()
        fn()
        print("done %s in %.1fs" % (name, time.time() - started), flush=True)
    if (not only) or ("overview" in only):
        started = time.time()
        make_overview()
        print("done overview in %.1fs" % (time.time() - started), flush=True)
    update_manifest_previews()
    return 0


if __name__ == "__main__":
    sys.exit(main())
