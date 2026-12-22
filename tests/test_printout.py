from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clo_mcp.plan import Plan
from clo_mcp.printout import grid, plot


class SheetTests(unittest.TestCase):
    def test_grid(self):
        page, surface, count = grid(365, 188, "a4", 10, 12)
        self.assertEqual(page, (210, 297))
        self.assertEqual(surface, (190, 262))
        self.assertEqual(count, (2, 1))
        self.assertEqual(grid(370, 188, "a4", 10, 12)[2], (3, 1))
        self.assertEqual(grid(370, 188, "plotter", 10, 12)[2], (1, 1))

    def test_scale_and_alignment(self):
        plan = Plan.model_validate_json((Path(__file__).parents[1] / "examples/pouch.json").read_bytes())
        with TemporaryDirectory() as d:
            path = Path(d) / "pouch.pdf"
            info = plot(path, plan)
            self.assertEqual(info["pages"], 2)
            payload = path.read_bytes()
            self.assertIn(b"/PrintScaling /None", payload)
            self.assertTrue(payload.startswith(b"%PDF-"))
            self.assertIn(b"%%EOF", payload[-20:])

    def test_guardrails(self):
        with self.assertRaises(ValueError):
            grid(8000, 8000, "letter", 10, 12)
        with self.assertRaises(ValueError):
            grid(8000, 8000, "plotter", 10, 12)
