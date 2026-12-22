import unittest

from pydantic import ValidationError

from clo_mcp.textile import Physical, Swatch, describe


class FabricTests(unittest.TestCase):
    def test_face_links_width_and_color(self):
        row = dict(name="Linen", fabric_info_json={"rollWidth": 44, "styleChipList": [
            {"bIsBackFaceMaterial": True, "materialFront": {"baseColor": [0., .5, 1.], "roughness": .67}}
        ]})
        report = describe(row)
        self.assertAlmostEqual(report["width_mm"], 1117.6)
        self.assertTrue(report["chips"][0]["separate_back"])
        self.assertEqual(report["chips"][0]["front"]["color"], "#0080FF")
        self.assertEqual(report["chips"][0]["front"]["roughness"], .67)

    def test_physical_record(self):
        profile = Physical(name="Trial", gsm=219, thickness_mm=.65, stretch_weft=85000, stretch_warp=90000,
                           shear=8000, bend_weft=1600, bend_warp=1800, bend_bias=1200, buckle_ratio=.7,
                           buckle_stiffness=.76, friction=.06, damping=.00015)
        record = profile.jfab("Cotton")["mapPhysical"]
        self.assertAlmostEqual(record["fDensity"], .000219)
        self.assertEqual(record["fThickness"], .65)
        self.assertEqual(record["fBuLR"], .7)
        self.assertEqual(record["fBvK"], 1800)
        self.assertEqual(record["fBhK"], 1200)
        self.assertEqual(record["fBucklingStiffnessV"], .76)
        with self.assertRaises(ValidationError):
            Physical(name="Partial", gsm=120)

    def test_swatch(self):
        for bad in ["#ABC", "FFE 00", "green", "##123456"]:
            with self.assertRaises(ValidationError):
                Swatch(fabric=0, color=bad)
