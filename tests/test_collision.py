import unittest
from unittest.mock import Mock, patch

from bridge.clo_bridge import Garment
from clo_mcp.server import build_server
from clo_mcp.session import Session


class Host:
    backend = "script"

    def __init__(self):
        self.path = "C:/patterns/shirt.zprj"
        self.names = ["Back", "Cuff L", "Cuff R", "Collar"]
        self.mm = [2.5, 1.0, 3.5, 2.5]
        self.writes = []
        self.failure = None
        self.api = Garment(self, self, None, None, None)

    def call(self, operation, timeout=1, **args):
        return self.api.dispatch(operation, {k: v for k, v in args.items() if v is not None})

    def GetProjectName(self):
        return "Shirt"

    def GetProjectFilePath(self):
        return self.path

    def GetPatternCount(self):
        return len(self.names)

    def GetPatternPieceName(self, i):
        return self.names[i]

    def GetPatternLayer(self, i):
        return 2

    def GetParticleDistanceOfPattern(self, i):
        return 10.0

    def GetSimulationQuality(self):
        return 2, 0

    def GetAddlThicknessCollisionValue(self, i):
        return self.mm[i]

    def SetAddlThicknessCollision(self, i, mm):
        self.writes.append((i, mm))
        self.mm[i] = mm
        if self.failure:
            self.failure(i, mm)


class CollisionTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()
        self.before = self.host.mm.copy()
        self.rev = self.host.call("collision_settings")["revision"]

    def write(self, settings, **opts):
        return self.host.call("collision_profile", settings=settings, expected_revision=self.rev,
                              preview_only=False, **opts)

    def test_read_caps_page_and_selection(self):
        self.assertIn("collision_read", self.host.call("ping")["capabilities"])
        self.assertIn("collision_write", self.host.call("ping")["capabilities"])
        page = self.host.call("collision_settings", limit=2)
        self.assertEqual(page["next_offset"], 2)
        self.assertEqual(page["simulation_quality"], [2, 0])
        self.assertEqual(page["pieces"][0], dict(piece=0, thickness_mm=2.5, name="Back", layer=2, particle_mm=10))
        self.assertIsNone(self.host.call("collision_settings", offset=2)["next_offset"])
        named = self.host.call("collision_settings", pieces=[3, 0])
        self.assertEqual([row["name"] for row in named["pieces"]], ["Collar", "Back"])
        self.assertEqual(named["revision"], page["revision"])
        for pieces in [[], [0, 0], [1, -1], [4], [True]]:
            with self.assertRaises(ValueError):
                self.host.call("collision_settings", pieces=pieces)

    def test_only_changes_are_written_and_reversible(self):
        profile = [dict(piece=i, thickness_mm=mm) for i, mm in enumerate([2.5, 0, 6.25])]
        diff = self.host.call("collision_profile", settings=profile)
        self.assertEqual(len(diff["changes"]), 2)
        self.assertEqual(self.host.writes, [])
        self.assertTrue(diff["preview_only"])
        applied = self.write(profile)
        self.assertEqual(applied["written"], 2)
        self.assertEqual(applied["changes"][0]["actual_mm"], 0)
        self.assertEqual(self.host.mm, [2.5, 0, 6.25, 2.5])
        self.assertNotEqual(self.rev, applied["revision"])
        self.assertEqual(self.host.call("collision_profile", settings=profile,
                                       expected_revision=applied["revision"], preview_only=False)["written"], 0)
        self.assertEqual(self.host.writes, [(1, 0), (2, 6.25)])
        restored = self.host.call("collision_profile", **applied["restore"], preview_only=False)
        self.assertEqual(restored["revision"], self.rev)
        self.assertEqual(self.host.mm, self.before)

    def test_bad_request_never_leaves_a_partial_edit(self):
        valid = dict(piece=1, thickness_mm=4)
        cases = [[], [valid, valid], [valid, {"piece": 1}], [valid, dict(valid, other=0)],
                 [valid] * 257, [valid, dict(valid, piece=True)], [valid, dict(valid, piece=5)]]
        for mm in [-0.1, 100.01, float("nan"), float("inf"), False, "0.5"]:
            cases.append([valid, dict(piece=2, thickness_mm=mm)])
        for rows in cases:
            with self.assertRaises(ValueError):
                self.write(rows)
        for flag in [0, "false", False]:
            with self.assertRaises(ValueError):
                self.host.call("collision_profile", settings=[valid], preview_only=flag)
        self.assertEqual(self.host.writes, [])

    def test_revision_covers_project_identity_names_and_unselected_values(self):
        for field, value in [("path", "d:/work/shirt.zprj"), ("names", ["A", "B", "C", "D"]),
                             ("mm", [2.5, 1.0, 3.5, 2.6])]:
            old = getattr(self.host, field)
            setattr(self.host, field, value)
            with self.assertRaisesRegex(ValueError, "stale"):
                self.write([dict(piece=0, thickness_mm=5)])
            setattr(self.host, field, old)
        self.assertEqual(self.host.writes, [])

    def test_rollback_after_clamp_exception_or_symmetric_change(self):
        def fail(i, mm):
            if i == 2 and mm == 6:
                raise RuntimeError("CLO reported a failure after writing")

        def clamp(i, mm):
            if mm == 6:
                self.host.mm[i] = 5.9

        def reflect(i, mm):
            if mm == 6:
                self.host.mm[3] = 6

        for failure in [fail, clamp, reflect]:
            self.host.failure = failure
            with self.assertRaisesRegex(RuntimeError, "verified after rollback"):
                self.write([dict(piece=0, thickness_mm=5), dict(piece=2, thickness_mm=6)])
            self.assertEqual(self.host.mm, self.before)

    def test_incomplete_rollback_names_the_panel(self):
        def stuck(i, mm):
            self.host.mm[i] = 8

        self.host.failure = stuck
        with self.assertRaisesRegex(RuntimeError, r"Rollback could not be verified.*\[2\]"):
            self.write([dict(piece=2, thickness_mm=6)])

    def test_never_restore_into_another_project(self):
        def switched(i, mm):
            self.host.path = "D:/another/project.zprj"

        self.host.failure = switched
        with self.assertRaisesRegex(RuntimeError, "Document or pattern list changed"):
            self.write([dict(piece=0, thickness_mm=5)])
        self.assertEqual(len(self.host.writes), 1)


class CollisionServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.host = Host()
        self.app = build_server(Session(self.host), ["fit"])

    async def output(self, name, args):
        result = await self.app.call_tool(name, args)
        return result[1] if isinstance(result, tuple) else result

    async def test_read_only_and_native(self):
        read = await build_server(Session(self.host, read_only=True), ["fit"]).list_tools()
        self.assertEqual([t.name for t in read if "collision" in t.name], ["collision_settings"])
        self.host.backend = "native"
        with self.assertRaisesRegex(Exception, "clo_bridge.py"):
            await self.output("collision_settings", {})
        self.host.backend = "script"
        self.host.SetAddlThicknessCollision = None
        data = await self.output("collision_settings", {"pieces": [0]})
        with self.assertRaisesRegex(Exception, "matching clo_bridge.py"):
            await self.output("set_collision_thickness", dict(pieces=[0], thickness_mm=2,
                                                              expected_revision=data["revision"], preview_only=False))

    async def test_edits_require_valid_input_and_confirmation(self):
        args = dict(pieces=[1, 2], thickness_mm=4.5)
        for extra in [dict(pieces=[1, 1]), dict(pieces=[False]), dict(pieces=[]), dict(thickness_mm=True),
                      dict(thickness_mm=-1), dict(preview_only=False), dict(preview_only="false")]:
            with self.assertRaises(Exception):
                await self.output("set_collision_thickness", {**args, **extra})
        diff = await self.output("set_collision_thickness", args)
        self.assertFalse(self.host.writes)
        applied = await self.output("set_collision_thickness", dict(**args, expected_revision=diff["revision"],
                                                                    preview_only=False))
        self.assertEqual(self.host.mm[1:3], [4.5, 4.5])
        await self.output("apply_collision_profile", dict(**applied["restore"], preview_only=False))
        self.assertEqual(self.host.mm[1:3], [1.0, 3.5])


class ReconnectionTests(unittest.TestCase):
    def link(self, backend):
        link = Mock(backend=backend)
        link.pending.return_value = []
        link.call.side_effect = lambda name, **_: {"in_clo3d": True} if name == "ping" else {"name": "Coat"}
        return link

    @patch("clo_mcp.session.active_backend", return_value="script")
    @patch("clo_mcp.session.Link")
    def test_auto_refresh_changes_adapter_only_at_inspection(self, factory, detect):
        original, new = self.link("native"), self.link("script")
        factory.return_value = new
        scene = Session(original, auto=True)
        scene.query("get_project_info")
        self.assertIs(scene.link, original)
        detect.assert_not_called()
        self.assertEqual(scene.status()["backend"], "script")
        self.assertIs(scene.link, new)
        self.assertEqual(Session(original).status()["backend"], "native")

    @patch("clo_mcp.session.active_backend", return_value="script")
    @patch("clo_mcp.session.Link")
    def test_refresh_keeps_pending_or_failed_connection(self, factory, detect):
        original, new = self.link("native"), self.link("script")
        factory.return_value = new
        scene = Session(original, auto=True)
        original.pending.return_value = [{"ticket": "waiting"}]
        self.assertEqual(scene.status()["backend"], "native")
        factory.assert_not_called()
        original.pending.return_value = []
        new.call.side_effect = RuntimeError("CLO busy")
        with self.assertRaisesRegex(RuntimeError, "busy"):
            scene.status()
        self.assertIs(scene.link, original)
