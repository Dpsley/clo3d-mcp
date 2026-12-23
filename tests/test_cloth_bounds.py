import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bridge.clo_bridge import BRIDGE_VERSION, Garment, _panel_bounds, _set_weld
from clo_mcp.arrangement import movement
from clo_mcp.session import Session
from clo_mcp.transport import matching_native


class BoundsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.panel = self.root / "sample.obj"
        self.panel.write_text(
            "v 2 -7 3\nv 1 4 9\nv -2 1 6\ng Front panel\nf 1/5/4 2/6/3 3/7/2\n"
            "v 999 999 999\ng Button_4\nf 2 3 4\n"
            "v 3 4 5\ng Binding\nf 1 2 5\ng Topstitch_7\nf 1 2 4\n"
        )

    def test_faces_exclude_hardware(self):
        result = _panel_bounds(self.panel, ["Front panel", "Binding"])
        self.assertEqual(result["min"], [-2, -7, 3])
        self.assertEqual(result["max"], [3, 4, 9])
        self.assertEqual(result["vertex_count"], 4)
        self.assertIsNone(movement(result, {**result, "source": "solver"}))

    def test_unmatched_and_invalid_faces_fail(self):
        with self.assertRaisesRegex(RuntimeError, "match"):
            _panel_bounds(self.panel, ["Back"])
        self.panel.write_text("v 1 1 1\ng Front\nf 1 2 3\n")
        with self.assertRaisesRegex(ValueError, "face index"):
            _panel_bounds(self.panel, ["Front"])

    def test_solver_signatures_empty_and_bad_shapes(self):
        utility, pattern = Mock(), Mock()
        pattern.GetPatternCount.return_value = 1
        g = Garment(pattern, utility, None, None, None)
        for getter in (lambda: [10, 4, -3, 3, 2, 1], lambda out: out.extend([10, 4, -3, 3, 2, 1])):
            utility.GetClothPositions = getter
            data = g.dispatch("get_cloth_bounds", {})
            self.assertEqual(data["source"], "solver")
            self.assertEqual(data["min"], [3, 2, -3])
            self.assertEqual(data["max"], [10, 4, 1])
        utility.GetClothPositions = lambda out: None
        self.assertIsNone(g.dispatch("get_cloth_bounds", {})["vertex_count"])
        pattern.GetPatternCount.return_value = 0
        self.assertEqual(g.dispatch("get_cloth_bounds", {})["vertex_count"], 0)
        utility.GetClothPositions = lambda: [1, 2]
        with self.assertRaisesRegex(RuntimeError, "format"):
            g.dispatch("get_cloth_bounds", {})

    def test_mesh_export_preserves_pattern_groups_and_cleans_up(self):
        pattern, export = Mock(), Mock()
        pattern.GetPatternCount.return_value = 2
        pattern.GetPatternPieceName.side_effect = ["Front panel", "Binding"].__getitem__
        g = Garment(pattern, None, None, export, None)

        def write(path, opts):
            self.assertFalse(opts.bExportAvatar)
            self.assertFalse(opts.bSingleObject)
            self.assertFalse(opts.bSaveInZip)
            Path(path).write_bytes(self.panel.read_bytes())

        export.ExportOBJ.side_effect = write
        with patch("bridge.clo_bridge.HOME", self.root):
            self.assertEqual(g.dispatch("get_panel_bounds", {})["vertex_count"], 4)
        self.assertEqual(list(self.root.iterdir()), [self.panel])

    def test_unbound_weld_enum_preserves_caller_warning(self):
        class Options:
            @property
            def weldType(self):
                raise TypeError("Unable to convert function return value to a Python type!")

        g = Garment(None, None, None, None, None)
        g.option_type = lambda _: Options()
        notes = []
        self.assertTrue(g.options({"bWeld": False}, notes).bThin)
        self.assertIn("default", notes[0])
        opts = Mock(bWeld=True)
        self.assertTrue(_set_weld(opts, False))
        self.assertFalse(opts.bWeld)

    def test_native_fallback_requires_the_same_live_host(self):
        with patch.dict(os.environ, {"CLO3D_MCP_DIR": str(self.root)}):
            script = dict(protocol=1, session="test", heartbeat=time.time(), pid=52)
            (self.root / "session.json").write_text(json.dumps(script))
            native = dict(time=time.time(), implementation="native", state="listening", pid=52)
            for change in [{}, {"pid": 53}, {"time": 0}, {"state": "busy"}, {"implementation": "script"}]:
                (self.root / "status.json").write_text(json.dumps({**native, **change}))
                self.assertEqual(matching_native(self.root), not change)

    def test_mesh_fallback_is_optional(self):
        link = Mock(backend="script")
        link.call.side_effect = [dict(source="unavailable"), dict(source="unavailable"),
                                 dict(source="garment_obj", vertex_count=20)]
        session = Session(link, read_only=True)
        self.assertEqual(session.bounds()["source"], "unavailable")
        self.assertEqual(session.bounds(True)["vertex_count"], 20)
        link.call.assert_called_with("get_panel_bounds", timeout=120)

    def test_bridge_version_matches_manifest(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(BRIDGE_VERSION, json.loads((root / ".codex-plugin/plugin.json").read_text("utf-8"))["version"])
