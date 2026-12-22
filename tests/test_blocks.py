import unittest

from clo_mcp.blocks import pocket, skirt, tee, trousers
from clo_mcp.plan import Plan, preview, verify_joins


class BlockTests(unittest.TestCase):
    def assert_draft(self, result, pieces, seams):
        plan = Plan.model_validate(result["plan"])
        report = preview(plan)
        self.assertEqual(len(plan.panels), pieces)
        self.assertEqual(len(plan.seams), seams)
        self.assertEqual(report["mismatches"], [])
        return plan

    def test_knit_blocks(self):
        for sizes in [(980, 680, 450, 184, 225, 340, 100, 240, .94),
                      (630, 430, 290, 130, 365, 165, 90, 155, .97),
                      (1350, 800, 540, 215, 615, 220, 100, 305, 1)]:
            data = tee(*sizes)
            plan = self.assert_draft(data, 5, 15)
            self.assertEqual(len(data["preview"]["check_in_clo"]), 8)
            self.assertAlmostEqual(sum(s.ease_mm for s in plan.seams),
                                   data["dimensions_mm"]["neck_seam"] * (sizes[-1] - 1), places=2)

    def test_lowers(self):
        self.assert_draft(trousers(1000, 840, 290, 780, 400, 70, 20, 40), 5, 13)
        self.assert_draft(trousers(790, 710, 200, 190, 450, 90, 20, 35), 5, 13)
        self.assert_draft(skirt(740, 980, 620, 195, 1420, 55, 36), 3, 5)
        self.assert_draft(pocket(138, 178, 18, 24), 1, 0)
        with self.assertRaises(ValueError):
            trousers(1250, 930, 320, 50, 270, 70, 25, 45)

    def test_observed_direction_and_ease(self):
        from types import SimpleNamespace

        from clo_mcp.blocks import seam
        left = dict(piece=2, inner=None, spans=[dict(edge=1)], mm=106, forward=True)
        right = dict(piece=1, inner=None, spans=[dict(edge=2)], mm=100, forward=False)
        book = SimpleNamespace(seams=[{"seam": 3, "pairs": [{"a": left, "b": right}]}],
                               edge=lambda piece, *_: {"mm": 106 if piece == 2 else 100})
        def check():
            return verify_joins(book, [seam("a", 2, "b", 1, 6)], {"a": 1, "b": 2})
        self.assertTrue(check()["verified"])
        right["forward"] = True
        self.assertEqual(check()["issues"][0]["problem"], "direction")
        right["mm"] = 55
        self.assertEqual(check()["issues"][0]["problem"], "missing or partial")
