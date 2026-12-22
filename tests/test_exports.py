from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clo_mcp.cad import inspect
from clo_mcp.proofs import captures, gallery, inline
from clo_mcp.weave import Weave, tiles


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_dxf_fields(self):
        lines = [
            (0, "SECTION"), (2, "BLOCKS"), (0, "BLOCK"), (2, "Cuff_M"), (0, "POLYLINE"), (8, 1),
            (0, "VERTEX"), (10, 0), (20, 0), (0, "VERTEX"), (10, 100), (20, 50), (0, "SEQEND"),
            (0, "TEXT"), (1, "PIECE NAME: Cuff"), (0, "TEXT"), (1, "SIZE: M"), (0, "ENDBLK"),
            (0, "TEXT"), (1, "UNITS: METRIC"), (0, "ENDSEC"), (0, "EOF")
        ]
        path = self.root / "test.dxf"
        path.write_text("".join(f"{key}\n{value}\n" for key, value in lines))
        report = inspect(path)
        self.assertEqual(report["units"], "METRIC")
        self.assertEqual(report["blocks"][0]["span_file_units"], [100, 50])
        self.assertEqual(report["blocks"][0]["piece_name"], "Cuff")
        path.write_text("0\nSECTION\n")
        with self.assertRaises(ValueError):
            inspect(path)

    def test_image_gallery(self):
        image = self.root / "frame.png"
        image.write_bytes(tiles(Weave(threads=32), True)["base"])
        shots = captures(self.root)
        self.assertEqual(shots[0]["width"], 128)
        self.assertEqual(inline(image, 64).to_image_content().mimeType, "image/png")
        repeats = gallery(self.root, "A&B", [("One", "1", shots), ("<Two>", "2", shots)])
        self.assertEqual(repeats, [["1/frame.png", "2/frame.png"]])
        page = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertIn("A&amp;B", page)
        self.assertIn("&lt;Two&gt;", page)
