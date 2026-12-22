import unittest
import zlib
from struct import unpack

from clo_mcp.weave import Weave, tiles


def read_png(body):
    assert body.startswith(b"\x89PNG\r\n\x1a\n")
    blocks, cursor = {}, 8
    while cursor < len(body):
        size = unpack(">I", body[cursor:cursor+4])[0]
        code, start = body[cursor+4:cursor+8], cursor+8
        data = body[start:start+size]
        checksum = unpack(">I", body[start+size:start+size+4])[0]
        assert zlib.crc32(code+data) == checksum
        blocks[code] = data
        cursor = start+size+4
    return blocks


class SwatchTests(unittest.TestCase):
    def test_consistent_maps(self):
        spec = Weave(pattern="twill", repeat_mm=32, threads=32)
        result = tiles(spec)
        self.assertEqual(result["base"], tiles(spec, base_only=True)["base"])
        for data in result.values():
            parts = read_png(data)
            self.assertEqual(unpack(">II", parts[b"IHDR"][:8]), (128, 128))
            self.assertEqual(unpack(">IIB", parts[b"pHYs"]), (4000, 4000, 1))
            self.assertEqual(len(zlib.decompress(parts[b"IDAT"])), 128*(128*3+1))

    def test_normal_conventions(self):
        a = tiles(Weave(threads=32, normal_y="up"))
        b = tiles(Weave(threads=32, normal_y="down"))
        self.assertEqual(a["base"], b["base"])
        self.assertNotEqual(a["normal"], b["normal"])
        self.assertEqual(a["roughness"], b["roughness"])

    def test_patterns_are_distinct(self):
        names = ["plain", "twill", "herringbone", "plaid", "windowpane", "gingham", "pinstripe"]
        swatches = {tiles(Weave(pattern=name, threads=32), base_only=True)["base"] for name in names}
        self.assertEqual(len(swatches), len(names))
