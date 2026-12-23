"""Local-only command transport.

The bundled CLO script takes ownership of a request by renaming it before
invoking CLO. A timeout is not a reason to run the operation a second time.
"""

import json
import os
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class BridgeError(RuntimeError):
    """The operation did not complete, or CLO could not confirm what happened."""


def home() -> Path:
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "state")
    return Path(os.environ.get("CLO_MCP_HOME") or local / "clo-pattern-mcp").expanduser().resolve()


def legacy_home() -> Path:
    return Path(os.environ.get("CLO3D_MCP_DIR") or Path(tempfile.gettempdir()) / "clo3d_mcp")


def read_message(file: Path) -> dict:
    if file.stat().st_size > 32 * 1024 * 1024:
        raise BridgeError("CLO response exceeds 32 MiB. Request a smaller selection.")
    message = json.loads(file.read_text(encoding="utf-8-sig"))
    if not isinstance(message, dict):
        raise BridgeError("CLO response must be a JSON object")
    return message


@contextmanager
def _exclusive(directory: Path):
    # All instances of this server sharing the old single-slot mailbox serialize here.
    with (directory / "clo-mcp.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise BridgeError("Another CLO command is in progress") from exc
        yield


def _send(request: Path, response: Path, command: str, params: dict,
          ticket: str, timeout: float, session: str | None) -> dict:
    if request.exists() or response.exists():
        if response.exists() and not response.is_symlink():
            pending = read_message(response).get("id")
            if (isinstance(pending, str) and len(pending) == 36 and pending.isascii()
                    and all(c in "0123456789abcdef-" for c in pending)
                    and response.with_name(pending+".late").exists()):
                raise BridgeError(f"Collect the completed response with late_result, ticket {pending}")
        raise BridgeError("CLO mailbox is occupied. No files were replaced.")
    payload = {"id": ticket, "type": command, "params": params}
    if session:
        payload.update(session=session, expires=time.time() + timeout, protocol=1)
    temp = request.with_name(ticket + ".part")
    try:
        with temp.open("x", encoding="utf-8") as file:
            json.dump(payload, file, allow_nan=False)
        # Hard-linking a complete message publishes it without replacing someone else's request.
        os.link(temp, request)
    except FileExistsError as exc:
        raise BridgeError("Another request reached CLO first") from exc
    finally:
        temp.unlink(missing_ok=True)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if response.exists():
            try:
                reply = read_message(response)
                if reply.get("id") != ticket:
                    raise BridgeError("Unrelated response in CLO mailbox. Left it intact.")
                response.unlink()
            except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                time.sleep(0.04)
                continue
            if reply.get("status") != "success":
                raise BridgeError(str(reply.get("message") or reply.get("error") or "CLO refused the command"))
            result = reply.get("result")
            return result if isinstance(result, dict) else {"value": result}
        time.sleep(0.04)
    try:
        if request.exists() and read_message(request).get("id") == ticket:
            request.unlink()
            raise BridgeError(f"{command} expired before CLO took the request. Check the bridge.")
    except (OSError, ValueError):
        pass
    # The host may already be inside a modal operation. Keep its ownership receipt across restarts.
    with request.with_name(ticket+".late").open("x", encoding="utf-8") as file:
        json.dump({"id": ticket, "command": command, "time": time.time()}, file)
    raise BridgeError(f"{command} is still pending. Check CLO and call late_result with ticket {ticket}. "
                      "Do not repeat the edit.")


def active_backend() -> str:
    """Choose a live mailbox at startup or inspection. Never reroute a pending edit."""
    now = time.time()
    for backend, path in (("script", home() / "session.json"),
                          ("native", legacy_home() / "status.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 8192:
                continue
            status = read_message(path)
            if backend == "script":
                if status.get("protocol") != 1 or not status.get("session"):
                    continue
                stamp = status["heartbeat"]
            else:
                if status.get("implementation") != "native" or status.get("state") not in ("listening", "busy"):
                    continue
                stamp = status["time"]
            if abs(now - float(stamp)) <= 15:
                return backend
        except (OSError, KeyError, TypeError, ValueError, OverflowError, BridgeError):
            continue
    return "script"


def matching_native(script: Path) -> bool:
    """Only share a read with the native adapter in the very same CLO process."""
    try:
        paths = (script / "session.json", legacy_home() / "status.json")
        if any(f.is_symlink() or f.stat().st_size > 8192 for f in paths):
            return False
        a, b = map(read_message, paths)
        now = time.time()
        return (a.get("protocol") == 1 and type(a.get("pid")) is int and a["pid"] > 0
                and a["pid"] == b.get("pid") and b.get("implementation") == "native"
                and b.get("state") == "listening" and abs(now - a["heartbeat"]) <= 15
                and abs(now - b["time"]) <= 15)
    except (OSError, KeyError, TypeError, ValueError, BridgeError):
        return False


class Link:
    def __init__(self, backend: str = "script", directory: Path | None = None):
        if backend not in ("script", "native"):
            raise ValueError("Expected script or native")
        self.backend = backend
        self.directory = directory or (home() if backend == "script" else legacy_home())
        self.lock = threading.RLock()

    def pending(self):
        rows = []
        for f in self.directory.glob("*.late"):
            if f.is_symlink() or f.stat().st_size > 1024:
                continue
            try:
                entry = read_message(f)
                if str(uuid.UUID(f.stem)) == f.stem == entry["id"]:
                    rows.append({"ticket": f.stem, "command": entry["command"], "time": entry["time"]})
            except (KeyError, ValueError, OSError, BridgeError):
                continue
        return sorted(rows, key=lambda x: x["time"], reverse=True)[:50]

    def collect(self, ticket):
        if str(uuid.UUID(ticket)) != ticket:
            raise ValueError("Invalid ticket")
        marker = self.directory / (ticket+".late")
        filename = "response.json" if self.backend == "native" else ticket+".reply"
        response = self.directory / filename
        with self.lock, _exclusive(self.directory):
            if (not marker.is_file() or marker.is_symlink() or read_message(marker).get("id") != ticket):
                raise BridgeError("This ticket does not belong to an outstanding command")
            if not response.exists():
                return {"pending": True, "ticket": ticket}
            reply = read_message(response)
            if response.is_symlink() or reply.get("id") != ticket:
                raise BridgeError("Different response in the mailbox. Left it intact.")
            response.unlink()
            marker.unlink()
            return {"pending": False, "response": reply}

    def call(self, operation: str, timeout: float = 25, **kwargs) -> dict:
        if not operation.isidentifier() or operation.startswith("_"):
            raise ValueError("Invalid command")
        params = {k: v for k, v in kwargs.items() if v is not None}
        ticket = str(uuid.uuid4())
        with self.lock:
            if self.backend == "native":
                if not self.directory.is_dir():
                    raise BridgeError("No compatible native CLO mailbox. Check the bridge in CLO.")
                with _exclusive(self.directory):
                    status = self.directory / "status.json"
                    if status.is_file() and not status.is_symlink():
                        try:
                            state = read_message(status)
                        except (OSError, ValueError):
                            state = {}
                        if state.get("state") == "busy" and abs(time.time()-state.get("time", 0)) < 300:
                            raise BridgeError("CLO is handling another request. Check the active operation first.")
                    return _send(self.directory / "request.json", self.directory / "response.json",
                                 operation, params, ticket, timeout, None)
            state = self.directory / "session.json"
            if not state.is_file():
                raise BridgeError("Run clo_bridge.py once in the CLO Script Editor.")
            current = read_message(state)
            if current.get("protocol") != 1 or not current.get("session"):
                raise BridgeError("Bridge protocol mismatch. Run the matching CLO script.")
            if abs(time.time() - current.get("heartbeat", 0)) > 15:
                raise BridgeError("CLO is busy or its bridge has stopped. Check the Script Editor.")
            return _send(self.directory / (ticket + ".request"), self.directory / (ticket + ".reply"),
                         operation, params, ticket, timeout, current["session"])
