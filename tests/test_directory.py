import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.package_directory import MANIFEST, PATHS, SKILLS, build, validate_upload


class DirectoryTests(unittest.TestCase):
    def test_directory_upload(self):
        with tempfile.TemporaryDirectory() as temp:
            path = build(Path(temp))
            original = path.read_bytes()
            self.assertEqual(original, build(Path(temp)).read_bytes())
            with ZipFile(path) as archive:
                self.assertEqual(set(archive.namelist()), PATHS)
                self.assertIn(MANIFEST, archive.namelist())
                self.assertEqual(sum(name.endswith("/SKILL.md") for name in archive.namelist()), len(SKILLS))
            manifest = validate_upload(path)
            self.assertNotIn("mcpServers", manifest)
            self.assertNotIn("screenshots", manifest["interface"])
            self.assertNotIn("requires_local_executor", manifest)
            with ZipFile(path, "a") as archive:
                archive.writestr(".mcp.json", "{}")
            with self.assertRaisesRegex(ValueError, "Unexpected content"):
                validate_upload(path)
