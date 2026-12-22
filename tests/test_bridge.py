from pathlib import Path
import tempfile
import threading
import time
import unittest
import uuid
import json

from bridge.clo_bridge import Listener
from clo_mcp.transport import Link, BridgeError
from clo_mcp.session import Session, local_file, safe_name


class Echo:
    def __init__(self):
        self.calls = []

    def dispatch(self, command, data):
        self.calls.append((command, data))
        return {"received": data}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.api = Echo()
        self.listener = Listener(self.api, self.directory)
        self.listener.advertise()
        self.link = Link("script", self.directory)

    def test_round_trip(self):
        stop = threading.Event()

        def run():
            while not stop.wait(.005):
                self.listener.tick()

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        try:
            self.assertEqual(self.link.call("draft", timeout=1, name="Crème"),
                             {"received": {"name": "Crème"}})
        finally:
            stop.set()
            worker.join()
        self.assertEqual(len(self.api.calls), 1)
        self.assertEqual([x.name for x in self.directory.iterdir()], ["session.json"])

    def test_timeout_does_not_run_later(self):
        with self.assertRaises(BridgeError):
            self.link.call("draft", timeout=.03)
        self.listener.tick()
        self.assertEqual(self.api.calls, [])

    def test_expired_or_foreign_session(self):
        for session, age in [(self.listener.session, -2), ("other", 60)]:
            token = str(uuid.uuid4())
            path = self.directory / (token + ".request")
            path.write_text(json.dumps({"id": token, "expires": time.time() + age, "protocol": 1,
                                        "session": session, "type": "sew", "params": {}}))
            self.listener.tick()
            self.assertEqual(json.loads(path.with_suffix(".reply").read_text())["status"], "error")
        self.assertEqual(self.api.calls, [])

    def test_native_preserves_occupied_mailbox(self):
        path = self.directory / "request.json"
        path.write_text("pending")
        with self.assertRaises(BridgeError):
            Link("native", self.directory).call("ping", timeout=.01)
        self.assertEqual(path.read_text(), "pending")

    def test_paths_and_access(self):
        for item in ["../other.zprj", "/private/file.zprj", "folder/file.py", "a:x.zprj"]:
            with self.assertRaises(ValueError):
                local_file(self.directory, item, (".zprj",))
        for item in ["..", "CON", "a/b", "LPT1", "name."]:
            with self.assertRaises(ValueError):
                safe_name(item)
        with self.assertRaises(PermissionError):
            Session(self.link, self.directory, True).change("create_pattern")
