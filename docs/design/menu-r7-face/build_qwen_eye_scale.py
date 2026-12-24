import json
import os

import bpy
import numpy as np
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.abspath(os.path.join(ROOT, "..", "..", "..", "可复用模型资产", "R7_DafeiyuRefine"))
WORK_BLEND = os.path.join(MODEL_DIR, "Dafeiyu_R7_Face_Work.blend")
FINAL_BLEND = os.path.join(MODEL_DIR, "Dafeiyu_R7_Final.blend")
BASE_COORDS = os.path.join(MODEL_DIR, "base_co_local.npy")
SPEC_PATH = os.path.join(ROOT, "variant_specs.json")
RENDER_DIR = os.path.join(ROOT, "renders")


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def apply_qwen_final(points, qwen):
    for eye in qwen["eye_centers"]:
        cx = eye["x"]
        cz = eye["z"]
        tx = eye["inward"] if cx < 0 else -eye["inward"]
        radius = np.hypot((points[:, 0] - cx) / qwen["rx"], (points[:, 2] - cz) / qwen["rz"])
        y = points[:, 1]
        wy = smooth((y - qwen["y_filter"][0]) / qwen["y_blend"])
        wy *= 1.0 - smooth((y - qwen["y_filter"][1]) / qwen["y_blend"])
        weight = (1.0 - smooth((radius - qwen["radial_core"]) / (qwen["radial_edge"] - qwen["radial_core"]))) * wy
        scale = qwen["eye_scale"]
        cy = qwen["depth_center"]
        tz = qwen["down"]
        points[:, 0] += weight * (cx + scale * (points[:, 0] - cx) + tx - points[:, 0])
        points[:, 1] += weight * (cy + scale * (points[:, 1] - cy) - points[:, 1])
        points[:, 2] += weight * (cz + scale * (points[:, 2] - cz) + tz - points[:, 2])
    z = points[:, 2]
    weight = smooth((z - qwen["head_width_fade"][0]) / (qwen["head_width_fade"][1] - qwen["head_width_fade"][0]))
    center_x = qwen["head_center_x"]
    points[:, 0] = center_x + (points[:, 0] - center_x) * (1.0 - weight * qwen["head_width_scale"])
    return points


def main():
    with open(SPEC_PATH, encoding="utf-8") as handle:
        qwen = json.load(handle)["qwen_final"]
    bpy.ops.wm.open_mainfile(filepath=WORK_BLEND)
    obj = bpy.data.objects["Mesh_0"]
    scale = float(obj.scale.x)
    base = np.load(BASE_COORDS).astype(np.float64)
    points = apply_qwen_final(base * scale, qwen)
    obj.data.vertices.foreach_set("co", (points / scale).astype(np.float32).ravel())
    obj.data.update()
    scene = bpy.context.scene
    camera = scene.camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1.12
    for view, location in (("front", (0.0, -3.3, 1.32)), ("34", (2.1, -2.55, 1.42))):
        camera.location = location
        camera.rotation_euler = ((Vector((0.0, 0.0, 1.32)) - camera.location).to_track_quat("-Z", "Y").to_euler())
        scene.render.filepath = os.path.join(RENDER_DIR, "qwen_s122_head097_%s.png" % view)
        bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=FINAL_BLEND, check_existing=False)


if __name__ == "__main__":
    main()
