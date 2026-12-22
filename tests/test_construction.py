import unittest

from clo_mcp.construction import _begin, inside


class ConstructionTests(unittest.TestCase):
    def test_strictly_inside(self):
        shape = [[0, 0], [100, 0], [100, 80], [60, 80], [60, 40], [40, 40], [40, 80], [0, 80]]
        self.assertTrue(inside(shape, [[5, 65], [5, 10], [95, 10], [95, 70]]))
        self.assertFalse(inside(shape, [[5, 65], [95, 65]]))
        self.assertFalse(inside(shape, [[0, 0], [10, 10]]))
        self.assertFalse(inside(shape, [[110, 0], [195, 65]]))

    def test_checkpoints_alongside_instructions(self):
        class Scene:
            def checkpoint(self, name):
                return {"checkpoint": name+".zprj", "note": "Check the path"}
        state = _begin(Scene(), "Before-pocket", {"placement": "Place over the anchor"})
        self.assertFalse(state["applied"])
        self.assertEqual(state["created"], {})
        self.assertEqual(state["checkpoint"], "Before-pocket.zprj")
