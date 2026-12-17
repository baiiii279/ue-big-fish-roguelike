import json
import struct
import sys
from pathlib import Path

import numpy as np

CT = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
SCALE = 100.0


def load(path):
    b = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", b, 0)
    if magic != 0x46546C67:
        raise ValueError("not a GLB file: %s" % path)
    off = 12
    js = None
    binbuf = None
    while off < length:
        clen, ctype = struct.unpack_from("<II", b, off)
        data = b[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(data.decode("utf-8"))
        else:
            binbuf = data
        off += 8 + clen
    if js is None or binbuf is None:
        raise ValueError("GLB missing JSON or BIN chunk: %s" % path)
    return js, binbuf


def read_accessor(js, binbuf, idx):
    acc = js["accessors"][idx]
    bv = js["bufferViews"][acc["bufferView"]]
    dtype = np.dtype("<" + CT[acc["componentType"]])
    n = NC[acc["type"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or dtype.itemsize * n
    raw = np.frombuffer(binbuf, dtype=dtype, count=acc["count"] * n, offset=start)
    if stride != dtype.itemsize * n:
        raise ValueError("interleaved accessor %d not supported" % idx)
    return raw.reshape(acc["count"], n)


def to_ue(arr):
    out = np.empty_like(arr, dtype=np.float64)
    out[:, 0] = arr[:, 0] * SCALE
    out[:, 1] = -arr[:, 2] * SCALE
    out[:, 2] = arr[:, 1] * SCALE
    return out


def image_bytes(js, binbuf, tex_index):
    tex = js["textures"][tex_index]
    img = js["images"][tex["source"]]
    if "bufferView" not in img:
        return None, None
    bv = js["bufferViews"][img["bufferView"]]
    start = bv.get("byteOffset", 0)
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(img.get("mimeType"), ".png")
    return binbuf[start:start + bv["byteLength"]], ext


def convert(glb, obj_out):
    js, binbuf = load(glb)
    prim = js["meshes"][0]["primitives"][0]
    pos = to_ue(read_accessor(js, binbuf, prim["attributes"]["POSITION"]))
    nrm = to_ue(read_accessor(js, binbuf, prim["attributes"]["NORMAL"]))
    uv = read_accessor(js, binbuf, prim["attributes"]["TEXCOORD_0"]).astype(np.float64)
    idx = read_accessor(js, binbuf, prim["indices"]).reshape(-1).astype(np.int64)
    if len(idx) % 3:
        raise ValueError("index count %d not multiple of 3" % len(idx))
    idx = idx.reshape(-1, 3)

    obj_out = Path(obj_out)
    outdir = obj_out.parent
    outdir.mkdir(parents=True, exist_ok=True)

    mat_name = obj_out.stem + "_mat"
    mtl_lines = []
    mats = js.get("materials") or []
    if mats:
        pbr = mats[0].get("pbrMetallicRoughness") or {}
        if "baseColorTexture" in pbr:
            data, ext = image_bytes(js, binbuf, pbr["baseColorTexture"]["index"])
            if data:
                tex_name = obj_out.stem + "_basecolor" + ext
                (outdir / tex_name).write_bytes(data)
                mtl_lines += ["newmtl {0}".format(mat_name), "Ka 1.000 1.000 1.000",
                              "Kd 1.000 1.000 1.000", "Ks 0.000 0.000 0.000", "d 1.0",
                              "illum 1", "map_Kd {0}".format(tex_name)]
        if "normalTexture" in mats[0]:
            data, ext = image_bytes(js, binbuf, mats[0]["normalTexture"]["index"])
            if data:
                nrm_name = obj_out.stem + "_normal" + ext
                (outdir / nrm_name).write_bytes(data)
                mtl_lines += ["map_Bump -bm 1.000 {0}".format(nrm_name), "norm {0}".format(nrm_name)]
    if not mtl_lines:
        mtl_lines = ["newmtl {0}".format(mat_name), "Ka 1.000 1.000 1.000",
                     "Kd 0.800 0.800 0.800", "Ks 0.000 0.000 0.000", "d 1.0", "illum 1"]
    (outdir / (obj_out.stem + ".mtl")).write_text("\n".join(mtl_lines) + "\n", encoding="ascii")

    head = ["mtllib {0}.mtl".format(obj_out.stem), "usemtl {0}".format(mat_name), "s off"]
    with obj_out.open("wb") as fh:
        fh.write(("\n".join(head) + "\n").encode("ascii"))
        np.savetxt(fh, pos, fmt="v %.6f %.6f %.6f")
        np.savetxt(fh, uv, fmt="vt %.6f %.6f")
        np.savetxt(fh, nrm, fmt="vn %.6f %.6f %.6f")
        faces = (idx[:, [0, 0, 0, 1, 1, 1, 2, 2, 2]] + 1).astype(np.int64)
        np.savetxt(fh, faces, fmt="f %d/%d/%d %d/%d/%d %d/%d/%d")

    zs = pos[:, 2]
    return len(pos), len(idx), float(zs.min()), float(zs.max())


def main(argv):
    if len(argv) < 2:
        print("usage: python Tools/glb_to_obj.py SRC.glb OUT_DIR [SRC.glb OUT_DIR ...]")
        return 2
    pairs = list(zip(argv[0::2], argv[1::2]))
    for src, outdir in pairs:
        src_path = Path(src)
        dst = Path(outdir) / (src_path.stem.replace("_textured", "").replace("_web", "") + ".obj")
        verts, tris, zmin, zmax = convert(src_path, dst)
        print("{0} verts={1} tris={2} zen={3:.4f} ztop={4:.4f} -> {5}".format(
            src_path.name, verts, tris, zmin, zmax, dst))
        print("模型高 {0:.4f}，世界高按 180 换算缩放 {1:.4f}".format(
            zmax - zmin, 180.0 / (zmax - zmin) if zmax > zmin else 0.0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))