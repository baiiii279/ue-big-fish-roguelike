import json
import os

import bpy
import numpy as np
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
REFINEMENT_DIR = os.path.abspath(os.path.join(ROOT, "..", "..", "..", "可复用模型资产", "R7_DafeiyuRefine"))
BASE_COORDS = os.path.join(REFINEMENT_DIR, "base_co_local.npy")
SPEC_PATH = os.path.join(ROOT, "variant_specs.json")
RENDER_DIR = os.path.join(ROOT, "renders")
CAMERA_TARGET = Vector((0.0, 0.0, 1.32))


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def apply_variant(obj, base, spec, params, final_face=None):
    scale = float(obj.scale.x)
    points = base.astype(np.float64) * scale
    original_y = points[:, 1].copy()
    for center in spec["centers"]:
        dx = (points[:, 0] - center["x"]) / spec["rx"]
        dz = (points[:, 2] - center["z"]) / spec["rz"]
        radius = np.sqrt(dx * dx + dz * dz)
        falloff = 1.0 - smooth((radius - spec["falloff"][0]) / (spec["falloff"][1] - spec["falloff"][0]))
        depth_filter = (points[:, 1] > spec["depth_filter"][0]) & (points[:, 1] < spec["depth_filter"][1])
        weight = falloff * depth_filter
        points[:, 0] = center["x"] + (points[:, 0] - center["x"]) * (1.0 - weight * (1.0 - params["sx"]))
        sz = np.where(points[:, 2] >= center["z"], params["sz_top"], params["sz_bottom"])
        points[:, 2] = center["z"] + (points[:, 2] - center["z"]) * (1.0 - weight * (1.0 - sz))
        points[:, 1] = points[:, 1] + weight * (
            params["recess_m"] + params["flatten"] * np.maximum(0.0, center["depth_ref"] - original_y)
        )
    if final_face:
        z = points[:, 2]
        weight = smooth((z - final_face["fade_in"][0]) / (final_face["fade_in"][1] - final_face["fade_in"][0]))
        weight *= 1.0 - smooth((z - final_face["fade_out"][0]) / (final_face["fade_out"][1] - final_face["fade_out"][0]))
        center_x = final_face["center_x"]
        points[:, 0] = center_x + (points[:, 0] - center_x) * (1.0 - weight * final_face["face_slim"])
    obj.data.vertices.foreach_set("co", (points / scale).astype(np.float32).ravel())
    obj.data.update()


def render_variant(scene, camera, name):
    views = {
        "front": (0.0, -3.3, 1.32),
        "34": (2.1, -2.55, 1.42),
        "side": (3.3, 0.0, 1.32),
    }
    for view, location in views.items():
        camera.location = location
        camera.rotation_euler = ((CAMERA_TARGET - camera.location).to_track_quat("-Z", "Y").to_euler())
        scene.render.filepath = os.path.join(RENDER_DIR, "%s_%s.png" % (name, view))
        bpy.ops.render.render(write_still=True)


def main():
    spec = json.loads(open(SPEC_PATH, encoding="utf-8").read())
    base = np.load(BASE_COORDS).astype(np.float32)
    obj = bpy.data.objects["Mesh_0"]
    scene = bpy.context.scene
    camera = scene.camera
    render_variant(scene, camera, "00_original")
    render_prefix = {"A": "v1_subtle", "B": "v2_soft", "C": "v3_slim", "R": "ref_eyes"}
    for key, params in spec["variants"].items():
        apply_variant(obj, base, spec, params)
        render_variant(scene, camera, render_prefix[key])
    if "final" in spec:
        final_face = spec["final"]
        apply_variant(obj, base, spec, spec["variants"][final_face["eyes"]], final_face)
        render_variant(scene, camera, "b_slim085")
    obj.data.vertices.foreach_set("co", base.ravel())
    obj.data.update()


if __name__ == "__main__":
    main()
