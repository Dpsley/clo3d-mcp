import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from clo_mcp.transport import active_backend
from scripts.build_openai import ASSETS, LOCAL, check_members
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

    def test_project_website(self):
        manifest = config(".codex-plugin/plugin.json")
        homepage = manifest["homepage"]
        self.assertEqual(homepage, "https://clo3d-mcp.gauzyagate7.chatgpt.site/en.html")
        self.assertEqual(config(".claude-plugin/plugin.json")["homepage"], homepage)
        self.assertEqual(manifest["interface"]["websiteURL"], homepage)
        self.assertEqual(manifest["repository"], "https://github.com/Dpsley/clo3d-mcp")
        for field, url in (("privacyPolicyURL", homepage), ("websiteURL", homepage + ".invalid"),
                           ("websiteURL", manifest["repository"] + "-fork"), ("websiteURL", None)):
            with self.subTest(field=field, url=url), self.assertRaises(ValueError):
                validate_interface({"interface": {**manifest["interface"], field: url}})

    def test_desktop_manifest(self):
        manifest = config(".codex-plugin/plugin.json")
        validate_interface(manifest)
        self.assertEqual(manifest["interface"]["capabilities"], ["Read", "Write"])
        self.assertNotIn("screenshots", manifest["interface"])
        for unwanted in (None, [], ["./example.png"]):
            with self.assertRaisesRegex(ValueError, "Remove interface[.]screenshots"):
                validate_interface({"interface": {**manifest["interface"], "screenshots": unwanted}})
        for field in ("capabilities", "defaultPrompt"):
            for bad in (None, "Read", {}, [True], ["Read", 0], [""]):
                with self.subTest(field=field, bad=bad):
                    entry = dict(manifest["interface"])
                    if bad is None:
                        del entry[field]
                    else:
                        entry[field] = bad
                    with self.assertRaisesRegex(ValueError, "interface[.]" + field):
                        validate_interface({"interface": entry})

    def test_submission_limits_and_icons(self):
        manifest = config(".codex-plugin/plugin.json")
        ui = manifest["interface"]
        for field in ("composerIcon", "logo"):
            name = ui[field].removeprefix("./")
            self.assertIn(name, ASSETS)
            self.assertIn(name, FILES)
            svg = ElementTree.fromstring((ROOT / name).read_bytes())
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertGreaterEqual(int(svg.get("width")), 48)
            self.assertEqual(svg.get("width"), svg.get("height"))
        for changes in ({"category": "Design"}, {"shortDescription": "x" * 31},
                        {"logo": "./missing.png"}, {"defaultPrompt": ["x" * 129]},
                        {"defaultPrompt": ["Check  fit", "check fit"]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_interface({"interface": {**ui, **changes}})
        server = LOCAL["mcpServers"]["clo3d-patterns"]
        self.assertEqual(server["type"], "stdio")
        self.assertIn("${PLUGIN_ROOT}/server/run.py", server["args"])
        self.assertFalse(any("https:" in arg for arg in server["args"]))
        with tempfile.TemporaryDirectory() as temp:
            bundle, _ = package(Path(temp))
            with ZipFile(bundle) as archive:
                self.assertEqual(check_members(archive)[0], len(FILES))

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
