from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clo_mcp.delivery import compact
from clo_mcp.mesh import Mesh


CLO = """mtllib garment.mtl
v 0 0 0
v 10 0 0
v 10 0 20
v 0 0 20
v 10 10 15
vn 0 -1 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
g Topstitch_17
f 1 2 5
g Fabric
usemtl Linen
f -5/4/1 -4/3/1 -3/2/1 -2/1/1
"""


class TestMesh(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "garment.obj"
        self.path.write_text(CLO, encoding="utf-8")
        self.dest = self.root / "out" / "game.obj"
        self.dest.parent.mkdir()

    def test_report(self):
        r = Mesh(self.path, topology=True).report(budget=2)
        self.assertEqual(r["topstitch_triangles"], 1)
        self.assertEqual(r["triangles_without_topstitch"], 2)
        self.assertEqual(r["over_by"], 1)
        self.assertEqual(r["size_mm"], [10, 10, 20])
        self.assertEqual(r["faces_missing_uv"], 1)
        self.assertEqual(r["boundary_edges"], 5)

    def test_compact(self):
        (self.root / "linen.jpg").write_bytes(b"sample")
        (self.root / "garment.mtl").write_text("newmtl Linen\nKd 1 1 1\nmap_Kd linen.jpg\n"
                                              "map_Ks ../other.jpg\nmap_Ka external.png\n")
        res = compact(self.path, self.dest, "meters_z_up", offset_mm=2)
        self.assertEqual(res["textures"], 1)
        self.assertEqual(res["skipped_maps"], 2)
        self.assertEqual(res["mesh"]["faces_missing_normals"], 0)
        self.assertEqual(res["mesh"]["size_mm"], [10, 20, 0])
        self.assertEqual(res["mesh"]["bounds_mm"][0][2], 2)
        self.assertEqual(res["mesh"]["vertices"], 4)
        self.assertEqual(res["mesh"]["triangles"], 2)
        self.assertIn("f 1/4/1 2/3/1 3/2/1 4/1/1", self.dest.read_text())
        self.assertNotIn("other.jpg", (self.dest.parent / "materials.mtl").read_text())
        self.assertEqual(self.path.read_text(), CLO)

    def test_missing_and_invalid_data(self):
        for bad in ["v 0 nan 1", "f 1 0 5", "f 1/1/4 2 3", "f 1 2", "f 1 2 -7"]:
            self.path.write_text(CLO + bad + "\n")
            with self.assertRaises(ValueError):
                Mesh(self.path)

    def test_keep_or_exclude(self):
        result = compact(self.path, self.dest, drop_stitch=False, exclude_groups=["Fabric"])
        self.assertEqual(result["kept_triangles"], 1)
        self.assertEqual(result["mesh"]["vertices"], 3)
