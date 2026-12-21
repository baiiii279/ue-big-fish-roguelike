# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / '设计' / '美术' / '技能源'
FAN_NAME = 'SM_GptSkillFan'
LANE_NAME = 'SM_GptSkillLane'
MESH_NAMES = (FAN_NAME, LANE_NAME)
FAN_RADIUS = 100.0
FAN_SEGMENTS = 24
FAN_HALF_DEG = 30.0
LANE_LENGTH = 100.0
LANE_HALF_WIDTH = 100.0
MATERIAL = 'M_DustRing'


class Mesh:
    def __init__(self):
        self.verts = []
        self.uvs = []
        self.normals = []
        self.faces = []

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2):
        ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
        length = math.sqrt(nx * nx + ny * ny + nz * nz)
        if length < 1e-9:
            return
        normal = (nx / length, ny / length, nz / length)
        base = len(self.verts)
        for point, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            self.verts.append((float(point[0]), float(point[1]), float(point[2])))
            self.uvs.append((float(uv[0]), float(uv[1])))
            self.normals.append(normal)
        self.faces.append((base + 1, base + 2, base + 3))


def _planar_uv(point, half_x, half_y):
    return (0.5 + point[0] / (2.0 * half_x), 0.5 + point[1] / (2.0 * half_y))


def build_fan():
    mesh = Mesh()
    total = FAN_HALF_DEG * 2.0
    for index in range(FAN_SEGMENTS):
        a0 = math.radians(-FAN_HALF_DEG + total * index / FAN_SEGMENTS)
        a1 = math.radians(-FAN_HALF_DEG + total * (index + 1) / FAN_SEGMENTS)
        p0 = (0.0, 0.0, 0.0)
        p1 = (FAN_RADIUS * math.cos(a0), FAN_RADIUS * math.sin(a0), 0.0)
        p2 = (FAN_RADIUS * math.cos(a1), FAN_RADIUS * math.sin(a1), 0.0)
        uv0 = _planar_uv(p0, FAN_RADIUS, FAN_RADIUS)
        uv1 = _planar_uv(p1, FAN_RADIUS, FAN_RADIUS)
        uv2 = _planar_uv(p2, FAN_RADIUS, FAN_RADIUS)
        mesh.add_tri(p0, p1, p2, uv0, uv1, uv2)
    return mesh


def build_lane():
    mesh = Mesh()
    p0 = (0.0, -LANE_HALF_WIDTH, 0.0)
    p1 = (LANE_LENGTH, -LANE_HALF_WIDTH, 0.0)
    p2 = (LANE_LENGTH, LANE_HALF_WIDTH, 0.0)
    p3 = (0.0, LANE_HALF_WIDTH, 0.0)
    uvs = [(p[0] / LANE_LENGTH, (p[1] + LANE_HALF_WIDTH) / (2.0 * LANE_HALF_WIDTH)) for p in (p0, p1, p2, p3)]
    mesh.add_tri(p0, p1, p2, uvs[0], uvs[1], uvs[2])
    mesh.add_tri(p0, p2, p3, uvs[0], uvs[2], uvs[3])
    return mesh


def build_meshes():
    return {FAN_NAME: build_fan(), LANE_NAME: build_lane()}


def mesh_path(name):
    return SOURCE_DIR / (name + '.obj')


def mesh_facts(mesh):
    xs = [v[0] for v in mesh.verts]
    ys = [v[1] for v in mesh.verts]
    zs = [v[2] for v in mesh.verts]
    return {
        'triangles': len(mesh.faces),
        'bounds': {
            'min': [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
            'max': [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
        },
    }


def write_obj(mesh, path, name):
    lines = ['o ' + name, 'usemtl ' + MATERIAL]
    for v in mesh.verts:
        lines.append('v %.4f %.4f %.4f' % v)
    for uv in mesh.uvs:
        lines.append('vt %.5f %.5f' % uv)
    for n in mesh.normals:
        lines.append('vn %.5f %.5f %.5f' % n)
    for a, b, c in mesh.faces:
        lines.append('f %d/%d/%d %d/%d/%d %d/%d/%d' % (a, a, a, b, b, b, c, c, c))
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')


def write_all():
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    meshes = build_meshes()
    for name, mesh in meshes.items():
        write_obj(mesh, mesh_path(name), name)
    manifest = {
        'origin': 'procedural, project original',
        'license': 'CC0-1.0',
        'generator': 'python Tools/gen_123_gpt_skill_meshes.py',
        'axes': 'UE X forward (fan axis / lane start toward +X), Y right, Z up; units cm',
        'material': '/Game/Game/Art/Env/M_DustRing.M_DustRing',
        'meshes': {
            name: {
                'file': mesh_path(name).name,
                'triangles': mesh_facts(mesh)['triangles'],
                'bounds_cm': mesh_facts(mesh)['bounds'],
                'z_plane': 0.0,
                'pivot': 'origin',
            }
            for name, mesh in meshes.items()
        },
        'import': {
            'tool': 'editor_toolset.toolsets.static_mesh.StaticMeshTools.import_file',
            'folder_path': '/Game/Game/Art/Env',
            'import_materials': False,
            'import_textures': False,
            'combine_meshes': True,
        },
        'scale': {
            FAN_NAME: 'XY = Range / 100, Z = 1; calibrated for SpreadDegrees=60',
            LANE_NAME: 'X = Range / 100, Y = 1, Z = 1; width 200 cm',
        },
    }
    (SOURCE_DIR / 'gpt_skill_warning_meshes.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def geometry_problems():
    problems = []
    meshes = build_meshes()
    fan = meshes[FAN_NAME]
    lane = meshes[LANE_NAME]
    fan_facts = mesh_facts(fan)
    lane_facts = mesh_facts(lane)
    if fan_facts['triangles'] != FAN_SEGMENTS:
        problems.append('fan triangles=%d' % fan_facts['triangles'])
    if lane_facts['triangles'] != 2:
        problems.append('lane triangles=%d' % lane_facts['triangles'])
    for mesh, label in ((fan, FAN_NAME), (lane, LANE_NAME)):
        if any(abs(v[2]) > 1e-6 for v in mesh.verts):
            problems.append(label + ' not on z=0')
        if any(n[2] < 0.999 for n in mesh.normals):
            problems.append(label + ' normal not +Z')
    for v in fan.verts:
        radius = math.hypot(v[0], v[1])
        if radius > FAN_RADIUS + 1e-4:
            problems.append('fan vertex outside radius: %r' % (v,))
            break
        if radius > 1e-4 and abs(radius - FAN_RADIUS) > 1e-3:
            problems.append('fan vertex not on outer arc: %r' % (v,))
            break
    if any(abs(math.degrees(math.atan2(v[1], v[0]))) > FAN_HALF_DEG + 1e-4 for v in fan.verts if math.hypot(v[0], v[1]) > 1e-4):
        problems.append('fan vertex outside 60 degree sector')
    if fan_facts['bounds']['min'] != [0.0, -50.0, 0.0] or fan_facts['bounds']['max'] != [100.0, 50.0, 0.0]:
        problems.append('fan bounds=%r' % (fan_facts['bounds'],))
    if lane_facts['bounds']['min'] != [0.0, -100.0, 0.0] or lane_facts['bounds']['max'] != [100.0, 100.0, 0.0]:
        problems.append('lane bounds=%r' % (lane_facts['bounds'],))
    if not any(abs(v[0] - FAN_RADIUS) < 1e-4 and abs(v[1]) < 1e-4 for v in fan.verts):
        problems.append('fan has no +X apex')
    return problems


def file_problems():
    problems = []
    for name in MESH_NAMES:
        path = mesh_path(name)
        if not path.is_file():
            problems.append('missing source OBJ: %s' % path.relative_to(ROOT))
            continue
        text = path.read_text(encoding='utf-8').splitlines()
        faces = sum(1 for line in text if line.startswith('f '))
        verts = sum(1 for line in text if line.startswith('v '))
        want = mesh_facts(build_meshes()[name])['triangles']
        if faces != want or verts != want * 3:
            problems.append('%s OBJ face/vert count mismatch: faces=%d verts=%d want=%d' % (name, faces, verts, want))
    return problems


def self_check():
    problems = geometry_problems() + file_problems()
    print('GPT_SKILL_MESH_CHECK problems=%d' % len(problems), flush=True)
    for item in problems:
        print(' - ' + item, flush=True)
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Generate the #123 GPT warning meshes as OBJ sources')
    parser.add_argument('--self-check', action='store_true', help='check generated files without rewriting them')
    args = parser.parse_args(argv)
    if args.self_check:
        return self_check()
    write_all()
    return self_check()


if __name__ == '__main__':
    raise SystemExit(main())
