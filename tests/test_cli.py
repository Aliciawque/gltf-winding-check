import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "gltf_winding_check.py"


def model(nodes, roots=None, mode=4):
    return {"asset":{"version":"2.0"}, "nodes":nodes,
            "scenes":[{"nodes":[0] if roots is None else roots}],
            "meshes":[{"primitives":[{"mode":mode}]}]}


class Cases(unittest.TestCase):
    def run_case(self, asset, *options, glb=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ("in.glb" if glb else "in.gltf")
            b = json.dumps(asset).encode()
            if glb:
                b += b" " * (-len(b) % 4)
                b = struct.pack("<4sIII4s", b"glTF", 2, 20+len(b), len(b), b"JSON") + b
            path.write_bytes(b)
            p = subprocess.run([sys.executable,str(TOOL),str(path),*options],capture_output=True,text=True)
            return p.returncode, json.loads(p.stdout) if p.stdout else p.stderr

    def test_parent_mirrors_child(self):
        c, p = self.run_case(model([{"scale":[-1,1,1],"children":[1]}, {"mesh":0}]))
        self.assertEqual((c, p["clockwise"],p["nodes"][0]["node"]), (0,1,1))

    def test_double_mirror(self):
        c, p = self.run_case(model([{"scale":[-1,1,1],"children":[1]}, {"mesh":0,"scale":[1,-1,1]}]),"--reject-mirrored")
        self.assertEqual((c,p["clockwise"],p["counterclockwise"]),(0,0,1))

    def test_parity_with_tiny_axes(self):
        c, p = self.run_case(model([{"mesh":0,"scale":[-1e-190,1e-190,1e-190]}]))
        self.assertEqual((c,p["clockwise"]),(0,1))

    def test_zero_scale(self):
        c,p = self.run_case(model([{"mesh":0,"scale":[-1,0,1]}]))
        self.assertEqual((c,p["degenerate_or_near_singular"]),(1,1))

    def test_matrix_negative_and_translation(self):
        matrix=[0,-1,0,0,-1,0,0,0,0,0,1,0,10,20,30,1]
        c,p = self.run_case(model([{"matrix":matrix,"mesh":0}],mode=6),"--reject-mirrored",glb=True)
        self.assertEqual((c,p["clockwise"]),(1,1))

    def test_near_singular_matrix_is_not_clean(self):
        m=[1,0,0,0,1,1e-13,0,0,0,0,1,0,0,0,0,1]
        c,p=self.run_case(model([{"matrix":m,"mesh":0}]))
        self.assertEqual((c,p["degenerate_or_near_singular"]),(1,1))

    def test_all_scenes_unreachable_nodes_excluded(self):
        a=model([{"mesh":0}, {"mesh":0,"scale":[-1,1,1]}])
        a["scenes"].append({"nodes":[0]})
        c,p = self.run_case(a)
        self.assertEqual((c,p["scene_count"],p["counterclockwise"],p["clockwise"]),(0,2,2,0))

    def test_lines_are_not_triangles(self):
        c,p = self.run_case(model([{"mesh":0,"scale":[-1,1,1]}],mode=1))
        self.assertEqual((c,p["nodes"]),(0,[]))

    def test_cycle_is_invalid(self):
        c,p = self.run_case(model([{"children":[1]}, {"children":[0]}]))
        self.assertEqual(c,2)
        self.assertIn("reached twice", p)

    def test_skin_and_gpu_instancing_separate(self):
        c,p = self.run_case(model([{"mesh":0,"skin":0},{"mesh":0,"extensions":{"EXT_mesh_gpu_instancing":{}}}],[0,1]))
        self.assertEqual(c,2)
        self.assertEqual([x["reason"] for x in p["unsupported"]],["skin","gpu_instancing"])
        self.assertEqual(p["nodes"],[])

    def test_transforms_are_not_mixed(self):
        c,_=self.run_case(model([{"mesh":0,"matrix":[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],"scale":[1,1,1]}]))
        self.assertEqual(c,2)

    def test_two_nodes_same_mesh_remain_distinct(self):
        c,p = self.run_case(model([{"mesh":0}, {"mesh":0,"scale":[-1,1,1]}],[0,1],mode=5))
        self.assertEqual((c,p["counterclockwise"],p["clockwise"]),(0,1,1))
