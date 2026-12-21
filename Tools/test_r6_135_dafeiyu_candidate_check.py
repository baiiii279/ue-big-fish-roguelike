import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import r6_135_dafeiyu_candidate_check as candidate_check


def make_fixture(path, width=0.81, height=0.9, depth=0.45, scale=2.0, textured=True, blank=False):
    half = width / 2.0
    hd = depth / 2.0
    positions = [(-half, 0, -hd), (half, 0, -hd), (half, 0, hd), (-half, 0, hd), (-half, height, -hd), (half, height, -hd), (half, height, hd), (-half, height, hd)]
    uvs = [(0.25, 0.25), (0.25, 0.25), (0.75, 0.75), (0.75, 0.75), (0.25, 0.25), (0.25, 0.25), (0.75, 0.75), (0.75, 0.75)]
    faces = [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 1, 5, 6, 1, 6, 2, 2, 6, 7, 2, 7, 3, 3, 7, 4, 3, 4, 0]
    tex = Image.new('RGB', (1024, 1024), (255, 255, 255))
    if not blank:
        for x in range(512):
            for y in range(1024):
                tex.putpixel((x, y), (30, 70, 170))
    bio = io.BytesIO(); tex.save(bio, format='PNG'); image = bio.getvalue()
    chunks = [
        struct.pack('<%sf' % (len(positions) * 3), *[c for p in positions for c in p]),
        struct.pack('<%sf' % (len(uvs) * 2), *[c for p in uvs for c in p]),
        struct.pack('<%sH' % len(faces), *faces),
        image,
    ]
    payload = b''; views = []
    for i, chunk in enumerate(chunks):
        while len(payload) % 4: payload += b'\x00'
        views.append({'buffer': 0, 'byteOffset': len(payload), 'byteLength': len(chunk), 'target': 34962 if i < 2 else (34963 if i == 2 else None)})
        if views[-1]['target'] is None: del views[-1]['target']
        payload += chunk
    while len(payload) % 4: payload += b'\x00'
    prim = {'attributes': {'POSITION': 0, 'TEXCOORD_0': 1}, 'indices': 2, 'material': 0}
    material = {'pbrMetallicRoughness': {}}
    gltf = {'asset': {'version': '2.0', 'generator': 'r6-135-test'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}], 'meshes': [{'primitives': [prim]}], 'materials': [material], 'accessors': [
        {'bufferView': 0, 'componentType': 5126, 'count': len(positions), 'type': 'VEC3', 'min': [-half, 0, -hd], 'max': [half, height, hd]},
        {'bufferView': 1, 'componentType': 5126, 'count': len(uvs), 'type': 'VEC2'},
        {'bufferView': 2, 'componentType': 5123, 'count': len(faces), 'type': 'SCALAR'},
    ], 'bufferViews': views, 'buffers': [{'byteLength': len(payload)}]}
    if abs(scale - 1.0) > 1e-9: gltf['nodes'][0]['scale'] = [scale, scale, scale]
    if textured:
        material['pbrMetallicRoughness']['baseColorTexture'] = {'index': 0}
        gltf['textures'] = [{'source': 0}]
        gltf['images'] = [{'bufferView': 3, 'mimeType': 'image/png'}]
    jb = json.dumps(gltf, separators=(',', ':')).encode('utf-8'); jb += b' ' * ((4 - len(jb) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(payload)
    glb = struct.pack('<III', 0x46546C67, 2, total) + struct.pack('<II', len(jb), 0x4E4F534A) + jb + struct.pack('<II', len(payload), 0x004E4942) + payload
    Path(path).write_bytes(glb)


class CandidateCheckTests(unittest.TestCase):
    def test_normalized_scaled_cube_passes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'good.glb'; make_fixture(p)
            r = candidate_check.check_candidate(p)
            self.assertTrue(r['ok'], r['problems'])
            self.assertAlmostEqual(r['metrics']['height'], 1.8, places=4)
            self.assertAlmostEqual(r['metrics']['width_height'], 1.62 / 1.8, places=4)
            self.assertGreater(r['metrics']['painted_fraction'], 0.25)

    def test_blank_texture_is_rejected_as_clay(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'blank.glb'; make_fixture(p, blank=True)
            r = candidate_check.check_candidate(p)
            self.assertFalse(r['ok'])
            self.assertTrue(any('涂色' in x for x in r['problems']), r['problems'])

    def test_untextured_model_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'untextured.glb'; make_fixture(p, textured=False)
            r = candidate_check.check_candidate(p)
            self.assertFalse(r['ok'])
            self.assertTrue(any('贴图' in x for x in r['problems']), r['problems'])

    def test_wrong_height_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'tall.glb'; make_fixture(p, scale=2.2)
            r = candidate_check.check_candidate(p)
            self.assertFalse(r['ok'])
            self.assertTrue(any('高度' in x for x in r['problems']), r['problems'])

    def test_adult_old_model_is_rejected_by_silhouette_ratio(self):
        root = Path(__file__).resolve().parents[1]
        old = root / '设计' / '美术' / 'Q版AI娘' / '3D' / 'hunyuan_dafeiyu_q_web.glb'
        if not old.exists(): self.skipTest('old source model not present')
        r = candidate_check.check_candidate(old)
        self.assertFalse(r['ok'])
        self.assertTrue(any('轮廓' in x or '高度' in x for x in r['problems']), r['problems'])

    def test_cli_writes_json_and_returns_nonzero_for_bad_model(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'bad.glb'; make_fixture(p, blank=True); out = Path(d) / 'report.json'
            code = candidate_check.main([str(p), '--json', str(out)])
            self.assertNotEqual(code, 0)
            self.assertTrue(out.exists())
            self.assertFalse(json.loads(out.read_text(encoding='utf-8'))['ok'])


if __name__ == '__main__':
    unittest.main()