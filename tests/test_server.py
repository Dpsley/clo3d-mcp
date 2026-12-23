import os
import sys
import tempfile
import unittest
from importlib.metadata import version
from unittest.mock import Mock

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from clo_mcp.server import bridge_source, build_server, install_bridge
from clo_mcp.session import Session
from clo_mcp.transport import Link


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_without_clo(self):
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "clo_mcp.server", "--group", "draft", "--read-only"],
                                       env={**os.environ, "PYTHONUTF8": "1"})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                reply = await client.initialize()
                self.assertEqual(reply.serverInfo.version, version("dpsley-clo3d-mcp"))
                page = await client.list_tools()
                names = {t.name for t in page.tools}
                self.assertIn("preview_plan", names)
                self.assertNotIn("apply_plan", names)
                self.assertNotIn("session_info", names)
                result = await client.call_tool("draft_tshirt", {"chest_mm": 995})
                self.assertFalse(result.isError)
                plan = result.structuredContent["plan"]
                self.assertEqual(len(plan["panels"]), 5)
                second = await client.call_tool("preview_plan", {"plan": plan})
                self.assertTrue(second.structuredContent["ready"])

    async def test_read_only_surface(self):
        tools = await build_server(Session(Link(), read_only=True)).list_tools()
        self.assertTrue(all(tool.annotations.readOnlyHint for tool in tools))
        self.assertTrue(all(tool.outputSchema for tool in tools if tool.name != "preview_weave"))
        self.assertEqual(len(tools), len({tool.name for tool in tools}))

    def test_session_identifies_server_and_bridge_independently(self):
        for bridge_version in ("0.1.3", None):
            link = Mock(backend="script")
            ping = {"in_clo3d": True}
            if bridge_version:
                ping["bridge_version"] = bridge_version
            link.call.side_effect = [ping, {"name": "Jacket"}]
            status = Session(link).status()
            self.assertEqual(status["server_version"], version("dpsley-clo3d-mcp"))
            self.assertEqual(status["bridge_version"], bridge_version)

    def test_extract_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = install_bridge(tmp)
            self.assertEqual(path.read_bytes(), bridge_source().read_bytes())
            self.assertEqual(install_bridge(tmp), path)
            path.write_text("# local edit")
            with self.assertRaises(FileExistsError):
                install_bridge(tmp)
            self.assertEqual(path.read_text(), "# local edit")
