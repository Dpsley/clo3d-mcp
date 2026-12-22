from itertools import combinations
from unittest import TestCase
from xml.etree import ElementTree

from clo_mcp.blocks import tee
from clo_mcp.diagram import plan_map
from clo_mcp.marker import nested, Roll
from clo_mcp.plan import Plan


def sample():
    return Plan.model_validate(tee(980, 680, 450, 184, 225, 340, 100, 240, .94)["plan"])


class TestMarker(TestCase):
    def test_grid_and_separation(self):
        plan = sample()
        marker = nested(plan, Roll(width_mm=1240, margin_mm=8, gap_mm=14, repeat_x_mm=20, repeat_y_mm=25))
        self.assertTrue(marker["preview"]["ready"])
        rows = marker["rolls"][0]["placements"]
        for pos in rows:
            self.assertLessEqual(pos["x_mm"]+pos["width_mm"], 1232)
            self.assertAlmostEqual((pos["x_mm"]-8) % 20, 0)
            self.assertAlmostEqual((pos["y_mm"]-8) % 25, 0)
        for a, b in combinations(rows, 2):
            self.assertTrue(any(x[k]+x[d]+14 <= y[k]+1e-5 for x, y in ((a, b), (b, a))
                                for k, d in (("x_mm", "width_mm"), ("y_mm", "height_mm"))))
        self.assertEqual(plan.panels[0].points[0], [0, 0])

    def test_separate_materials(self):
        plan = sample()
        plan.panels[-1].fabric = 1
        self.assertEqual(len(nested(plan, Roll())["rolls"]), 2)
        with self.assertRaisesRegex(ValueError, "too wide"):
            nested(plan, Roll(width_mm=500))

    def test_diagram_controls_and_escaped_labels(self):
        plan = sample()
        plan.panels[0].name = "A&B"
        drawing = plan_map(plan, "Sew <along>")
        root = ElementTree.fromstring(drawing)
        self.assertIn("A&amp;B", drawing)
        curves = [p for p in root.iter("{http://www.w3.org/2000/svg}path") if "C" in p.get("d", "")]
        self.assertEqual(len(curves), 4)
