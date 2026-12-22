import unittest
from unittest.mock import Mock

from bridge.clo_bridge import Garment


class HardwareTests(unittest.TestCase):
    def test_button_calls_belong_to_utility(self):
        utility = Mock(spec=["GetButtonPairInfoAsJson", "FastenButtons", "UnfastenAllButtons",
                             "CreateButtonholesForButtonHeads", "GetTrimStyleCount", "ConvertTrimsToButtons"])
        utility.GetButtonPairInfoAsJson.return_value = '{"stats": {"fastened": 3}}'
        utility.FastenButtons.return_value = 2
        utility.UnfastenAllButtons.return_value = 5
        utility.CreateButtonholesForButtonHeads.return_value = 1
        utility.GetTrimStyleCount.return_value = 6
        utility.ConvertTrimsToButtons.return_value = 4
        host = Garment(None, utility, None, None, None)
        self.assertIn("button_pairs", host.dispatch("ping", {})["capabilities"])
        self.assertEqual(host.dispatch("button_pairs", dict(distance=20, tolerance=1)),
                         {"report": {"stats": {"fastened": 3}}})
        self.assertEqual(host.dispatch("make_buttonholes", {}), {"created": 1})
        self.assertEqual(host.dispatch("fasten_buttons", {"distance": 15}), {"count": 2})
        self.assertEqual(host.dispatch("unfasten", {}), {"removed": 5})
        self.assertEqual(host.dispatch("trim_buttons", {"style": 4, "head": True}), {"converted": 4})
        with self.assertRaises(ValueError):
            host.dispatch("trim_buttons", {"style": -1, "head": False})

    def test_no_button_api(self):
        host = Garment(None, None, None, None, None)
        self.assertFalse(host.dispatch("ping", {})["button_api"])

    def test_partial_sewing_returns_zero_on_success(self):
        pattern = Mock(spec=["GetSeamlinePairGroupCount", "AddSeamlinePairGroupPartial"])
        pattern.GetSeamlinePairGroupCount.side_effect = [3, 4, 4]
        pattern.AddSeamlinePairGroupPartial.side_effect = [0, -1]
        host = Garment(pattern, None, None, None, None)
        host.capture = lambda: {"line_lengths": [{"outline": [100, 100, 100, 100]}]}
        sides = {"a": dict(piece=0, edge=0, span=(0, .3), forward=True),
                 "b": dict(piece=0, edge=2, span=(.4, .7), forward=False)}
        self.assertEqual(host.dispatch("sew_partial", sides), {"sewn": True, "seam_index": 3})
        pattern.AddSeamlinePairGroupPartial.assert_called_once_with(0, 0, 0, .3, True, 0, 2, .4, .7, False)
        with self.assertRaises(RuntimeError):
            host.dispatch("sew_partial", sides)
