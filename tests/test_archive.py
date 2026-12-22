from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid
import zipfile

from clo_mcp.archive import garment_from_project, inventory
from clo_mcp.transport import Link, BridgeError


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_extract_one_member_under_chosen_name(self):
        inside = BytesIO()
        with zipfile.ZipFile(inside, "w") as pack:
            pack.writestr("garment.pac", b"sample")
        path = self.root / "sample.zprj"
        with zipfile.ZipFile(path, "w") as project:
            project.writestr("../out.zpac", inside.getvalue())
            project.writestr("sample.avt", b"avatar")
        self.assertEqual(inventory(path)["avatars"], 1)
        dest = self.root / "file.zpac"
        garment_from_project(path, dest)
        self.assertEqual(dest.read_bytes(), inside.getvalue())
        with self.assertRaises(FileExistsError):
            garment_from_project(path, dest)
        with zipfile.ZipFile(path, "a") as project:
            project.writestr("other.zpac", inside.getvalue())
        with self.assertRaises(ValueError):
            garment_from_project(path, self.root / "ambiguous.zpac")

    def test_collect_only_owned_reply(self):
        link = Link("native", self.root)
        token = str(uuid.uuid4())
        receipt = self.root / (token+".late")
        receipt.write_text(json.dumps({"id": token, "time": 0, "command": "capture"}))
        self.assertEqual(link.pending()[0]["ticket"], token)
        self.assertTrue(link.collect(token)["pending"])
        late = self.root / "response.json"
        late.write_text(json.dumps({"id": str(uuid.uuid4())}))
        with self.assertRaises(BridgeError):
            link.collect(token)
        self.assertTrue(late.exists())
        late.write_text(json.dumps({"id": token, "status": "success", "result": {"frames": 2}}))
        self.assertEqual(link.collect(token)["response"]["result"]["frames"], 2)
        self.assertFalse(late.exists())
        self.assertEqual(link.pending(), [])
