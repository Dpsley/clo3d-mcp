from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clo_mcp.measure import measure


def tube(start, x, width, height, close=True):
    points = [(a, y, b) for y in (0, height)
              for a, b in ((x, 0), (x+width, 0), (x+width, width), (x, width))]
    result = [f"v {a} {b} {c}" for a, b, c in points]
    for i in range(4 if close else 3):
        a, b = start+i, start+(i+1) % 4
        result.append(f"f {a} {b} {b+4} {a+4}")
    return result


class TestMeasure(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.obj = Path(tmp.name) / "body.obj"

    def test_components_and_units(self):
        self.obj.write_text("\n".join(tube(1, 0, 20, 100)+tube(9, -15, 5, 50)))
        data = measure(self.obj, {"lower": 400, "upper": 670}, 10)
        self.assertEqual(data["height_mm"], 1000)
        lower, upper = data["sections"].values()
        self.assertEqual([r["tape_mm"] for r in lower["contours"]], [800, 200])
        self.assertEqual([r["tape_mm"] for r in upper["contours"]], [800])

    def test_open_mesh_never_implies_closed_tape(self):
        self.obj.write_text("\n".join(tube(1, 3, 10, 100, close=False)))
        data = measure(self.obj, {"middle": 55, "above": 150})
        row = data["sections"]["middle"]["contours"][0]
        self.assertEqual(row["surface_path_mm"], 30)
        self.assertIsNone(row["tape_mm"])
        self.assertEqual(data["sections"]["above"]["count"], 0)

    def test_vertical_z(self):
        self.obj.write_text("\n".join(tube(1, 0, 10, 100)))
        data = measure(self.obj, {"middle": 5}, up="Z")
        self.assertEqual(data["plane_axes"], "XY")
        self.assertEqual(data["height_mm"], 10)
        self.assertEqual(data["sections"]["middle"]["count"], 2)
