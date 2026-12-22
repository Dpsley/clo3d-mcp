import unittest

from clo_mcp.arrangement import Mount, layout, movement, resolve


class MountingTests(unittest.TestCase):
    def test_arrangements_use_names_ignoring_order(self):
        points = [dict(index=5, point="Chest", x=75), dict(index=2, point="Back", x=0)]
        result = resolve([Mount(piece=0, point="back", y=60), Mount(piece=1, point="Chest", x=40)],
                         points, 2)
        self.assertEqual([r["index"] for r in result], [2, 5])
        self.assertEqual([r["x"] for r in result], [0, 40])
        with self.assertRaises(ValueError):
            resolve([Mount(piece=0, point="Collar")], points, 2)
        with self.assertRaises(ValueError):
            resolve([Mount(piece=0, point="Back")]*2, points, 2)

    def test_complete_block(self):
        mapping = {"front": 4, "back": 5, "left": 6, "right": 7, "rib": 8}
        placements = layout("tshirt", mapping)
        self.assertEqual(placements[-1].point, "Neck_Collar")
        self.assertEqual(placements[2].piece, 6)
        del mapping["rib"]
        with self.assertRaises(ValueError):
            layout("tshirt", mapping)

    def test_bounds_changes(self):
        left = dict(min=(0, 1, 2), max=(1, 2, 3), vertex_count=500)
        right = dict(left, max=(4, 6, 3))
        self.assertEqual(movement(left, right), 5)
        self.assertIsNone(movement(left, {}))
        self.assertIsNone(movement(left, dict(right, vertex_count=10)))
