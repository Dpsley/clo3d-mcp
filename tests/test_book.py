from unittest import TestCase

from clo_mcp.book import Book
from clo_mcp.edit import sew, vertices


def rectangle(x0, uid):
    points = [[x0, 0], [x0, 40], [x0 + 100, 40], [x0 + 100, 0]]
    lines = []
    for a, b in zip(points, points[1:] + points[:1]):
        lines.append({"PointList": [{"Position": dict(x=x, y=y)} for x, y in (a, b)]})
    return {"ID": uid, "Name": "<cuff>", "ShapeInfo": {"LineList": lines}}


def sample():
    a, b = rectangle(0, "l"), rectangle(140, "r")
    return Book({"export": {"PatternList": [a, b], "SeamLinePairGroupList": [
        {"Name": "half", "PairList": [{
            "First": {"ShapeID": "l", "LengthParam": {"fStart": .1, "fEnd": .3}, "Direction": True},
            "Second": {"ShapeID": "r", "LengthParam": {"fStart": .3, "fEnd": .1}, "Direction": False},
        }]},
        {"Name": "wrap", "PairList": [{
            "First": {"ShapeID": "l", "LengthParam": {"fStart": .9, "fEnd": .2}, "Direction": True},
            "Second": {"ShapeID": "r", "LengthParam": {"fStart": .5, "fEnd": .1}, "Direction": False},
        }]}
    ]}})


class TestBook(TestCase):
    def test_partial_and_reversed(self):
        rows = sample().seam_report(issues_only=False)
        self.assertEqual(rows["over_tolerance"], 1)
        self.assertEqual(rows["largest_difference_mm"], 28)
        self.assertEqual(rows["rows"][1]["a"]["mm"], 56)
        self.assertEqual(len(rows["rows"][0]["a"]["spans"]), 3)

    def test_openings_and_components(self):
        from clo_mcp.assembly import assembly, uncovered
        result = assembly(sample())
        self.assertEqual(result["components"], [[0, 1]])
        self.assertEqual(result["isolated"], [])
        self.assertGreater(len(result["unsewn"]), 1)
        gaps, double = uncovered(100, [(0, 20), (10, 40), (60, 90)])
        self.assertEqual(gaps, [(40, 60), (90, 100)])
        self.assertEqual(double, [(10, 20)])
        self.assertEqual(uncovered(100, [(0, 35), (35.001, 100)])[0], [])

    def test_svg(self):
        diagram = sample().drawing([])
        self.assertIn("&lt;cuff&gt;", diagram)
        self.assertNotIn("<cuff>", diagram)

    def test_checks_before_write(self):
        with self.assertRaisesRegex(ValueError, "mismatch"):
            sew(None, (0, 0, None), (1, 1, None), False, 0, 2, book=sample())
        with self.assertRaisesRegex(ValueError, "No edge"):
            sample().edge(0, -1)

    def test_curve_types(self):
        self.assertEqual(vertices([[1, 2], [3, 5, 2], [6, 8]], False)[1][-1], 2)
        with self.assertRaises(ValueError):
            vertices([[1, 2], [3, 5, 9], [6, 8]], False)
