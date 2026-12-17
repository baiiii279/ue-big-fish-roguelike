import json
import struct
import sys
from pathlib import Path

CT = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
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
    fmt, size = CT[acc["componentType"]]
    n = NC[acc["type"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or size * n
    out = []
    for i in range(acc["count"]):
        vals = struct.unpack_from("<" + fmt * n, binbuf, start + i * stride)
        out.append(vals if n > 1 else vals[0])
    return out


def to_ue(v):
    x, y, z = v
    return (x * SCALE, -z * SCALE, y * SCALE)


def convert(glb, obj_out):
    js, binbuf = load(glb)
    prim = js["meshes"][0]["primitives"][0]
    pos = [to_ue(p) for p in read_accessor(js, binbuf, prim["attributes"]["POSITION"])]
    nrm = [to_ue(n) for n in read_accessor(js, binbuf, prim["attributes"]["NORMAL"])]
    uv = read_accessor(js, binbuf, prim["attributes"]["TEXCOORD_0"])
    idx = read_accessor(js, binbuf, prim["indices"])

    obj_out = Path(obj_out)
    outdir = obj_out.parent
    outdir.mkdir(parents=True, exist_ok=True)

    mtl = js["materials"][0]
    mat_name = obj_out.stem + "_mat"
    tex_name = obj_out.stem + "_basecolor.jpg"
    img_bv = js["images"][mtl["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["bufferView"]
    bv = js["bufferViews"][img_bv]
    start = bv.get("byteOffset", 0)
    (outdir / tex_name).write_bytes(binbuf[start:start + bv["byteLength"]])
    (outdir / (obj_out.stem + ".mtl")).write_text(
        "newmtl {0}\nKa 1.000 1.000 1.000\nKd 1.000 1.000 1.000\nKs 0.000 0.000 0.000\n"
        "d 1.0\nillum 1\nmap_Kd {1}\n".format(mat_name, tex_name), encoding="ascii")

    lines = ["mtllib {0}.mtl".format(obj_out.stem)]
    lines += ["v {0:.6f} {1:.6f} {2:.6f}".format(*p) for p in pos]
    lines += ["vt {0:.6f} {1:.6f}".format(u, v) for u, v in uv]
    lines += ["vn {0:.6f} {1:.6f} {2:.6f}".format(*n) for n in nrm]
    lines.append("usemtl {0}".format(mat_name))
    lines.append("s off")
    for i in range(0, len(idx), 3):
        a, b2, c = idx[i] + 1, idx[i + 1] + 1, idx[i + 2] + 1
        lines.append("f {0}/{0}/{0} {1}/{1}/{1} {2}/{2}/{2}".format(a, b2, c))
    obj_out.write_text("\n".join(lines) + "\n", encoding="ascii")
    zs = [p[2] for p in pos]
    return len(pos), len(idx) // 3, min(zs), max(zs)


def main(argv):
    if len(argv) < 2:
        print("usage: python Tools/glb_to_obj.py SRC.glb OUT_DIR [SRC.glb OUT_DIR ...]")
        return 2
    pairs = list(zip(argv[0::2], argv[1::2]))
    for src, outdir in pairs:
        src_path = Path(src)
        dst = Path(outdir) / (src_path.stem.replace("_textured", "") + ".obj")
        verts, tris, zmin, zmax = convert(src_path, dst)
        print("{0} verts={1} tris={2} zen={3:.4f} ztop={4:.4f} -> {5}".format(
            src_path.name, verts, tris, zmin, zmax, dst))
        print("模型高 {0:.4f}，世界高按 180 换算缩放 {1:.4f}".format(
            zmax - zmin, 180.0 / (zmax - zmin) if zmax > zmin else 0.0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))