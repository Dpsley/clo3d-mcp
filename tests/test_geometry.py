import unittest

from clo_mcp.geometry import outline, seam_fit


class TestGeometry(unittest.TestCase):
    def test_cuff(self):
        cuff = outline([[0, 0], [0, 42], [362, 42], [362, 0]])
        self.assertEqual(cuff["area_cm2"], 152.04)
        self.assertEqual(cuff["edges_mm"], [42, 362, 42, 362])
        self.assertEqual(cuff["perimeter_mm"], 808)
        self.assertEqual(cuff["winding"], "clockwise")

    def test_invalid_cut(self):
        for poly in ([[0, 0], [20, 20], [20, 0], [0, 20]],
                     [[0, 0], [20, 0], [10, 0], [0, 20]],
                     [[0, 0], [0, 20], [20, 0], [0, 0]],
                     [[0, 0], [0, 20], [float("inf"), 0]]):
            with self.subTest(poly=poly), self.assertRaises(ValueError):
                outline(poly)

    def test_intentional_ease(self):
        self.assertTrue(seam_fit(245, 251, 6)["within_tolerance"])
        self.assertFalse(seam_fit(245, 251)["within_tolerance"])
        self.assertEqual(seam_fit(245, 242, -3)["residual_mm"], 0)
