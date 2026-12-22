import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from clo_mcp.transport import active_backend
from scripts.package_plugin import FILES, ROOT, config, package, validate_interface


class PluginTests(unittest.TestCase):
    def test_import_layout_and_content(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle, plugin = package(Path(temp))
            self.assertEqual(bundle.read_bytes(), plugin.read_bytes())
            with ZipFile(bundle) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.namelist(), list(FILES))
                manifest = json.loads(archive.read(".codex-plugin/plugin.json"))
                self.assertEqual(manifest["name"], "clo3d-mcp")
                other = json.loads(archive.read(".claude-plugin/plugin.json"))
                self.assertEqual(other["version"], manifest["version"])
                self.assertIn(manifest["mcpServers"].removeprefix("./"), FILES)
                folder = manifest["skills"].removeprefix("./")
                skill = archive.read(folder + "clo3d/SKILL.md")
                self.assertTrue(skill.startswith(b"---\nname: clo3d\ndescription: "))
                self.assertEqual(archive.read("bridge/clo_bridge.py"), (ROOT / "bridge/clo_bridge.py").read_bytes())
                for path in archive.namelist():
                    self.assertFalse(path.startswith(("/", "\\")))
                    self.assertNotIn("..", Path(path).parts)
                    self.assertNotIn("\\", path)

    def test_desktop_manifest(self):
        manifest = config(".codex-plugin/plugin.json")
        validate_interface(manifest)
        self.assertEqual(manifest["interface"]["capabilities"], ["Read", "Write"])
        self.assertIsInstance(manifest["interface"]["screenshots"], list)
        for field in ("capabilities", "defaultPrompt", "screenshots"):
            for bad in (None, "Read", {}, [True], ["Read", 0], [""]):
                with self.subTest(field=field, bad=bad):
                    entry = dict(manifest["interface"])
                    if bad is None:
                        del entry[field]
                    else:
                        entry[field] = bad
                    with self.assertRaisesRegex(ValueError, "interface[.]" + field):
                        validate_interface({"interface": entry})

    def test_installer_and_server_match(self):
        manifest = config(".codex-plugin/plugin.json")
        entry, = config(".agents/plugins/marketplace.json")["plugins"]
        self.assertEqual(entry["source"], {"source": "local", "path": "./"})
        self.assertEqual(entry["name"], manifest["name"])
        server = config(".mcp.json")["mcpServers"]["clo3d-patterns"]
        self.assertEqual(server["command"], "uvx")
        args = server["args"]
        self.assertEqual(args[:1] + args[2:], ["--from", "clo-mcp", "--backend", "auto"])
        version = manifest["version"]
        url, digest = args[1].split("#sha256=")
        filename = f"dpsley_clo3d_mcp-{version}-py3-none-any.whl"
        self.assertEqual(url, f"{manifest['repository']}/releases/download/v{version}/{filename}")
        self.assertRegex(digest, re.compile("^[a-f0-9]{64}$"))
        self.assertIn(f"{manifest['name']}-plugin-{version}.zip", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_startup_selection(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ, {"CLO_MCP_HOME": temp, "CLO3D_MCP_DIR": temp}
        ):
            native = Path(temp) / "status.json"
            script = Path(temp) / "session.json"
            self.assertEqual(active_backend(), "script")
            state = {"implementation": "native", "state": "listening", "time": time.time() - 300}
            native.write_text(json.dumps(state))
            self.assertEqual(active_backend(), "script")
            state["time"] = time.time()
            native.write_text(json.dumps(state))
            self.assertEqual(active_backend(), "native")
            script.write_text("{")
            self.assertEqual(active_backend(), "native")
            script.write_text(json.dumps({"protocol": 1, "session": "live", "heartbeat": time.time()}))
            self.assertEqual(active_backend(), "script")
            script.write_text(json.dumps({"protocol": 1, "session": "old", "heartbeat": 0}))
            self.assertEqual(active_backend(), "native")
            native.write_text("[]")
            self.assertEqual(active_backend(), "script")
