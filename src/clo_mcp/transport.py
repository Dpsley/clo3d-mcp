"""Local-only command transport.

The bundled CLO script takes ownership of a request by renaming it before
invoking CLO. A timeout is not a reason to run the operation a second time.
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import uuid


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
            request.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
    raise BridgeError(f"{command} timed out. Check CLO for a dialog and inspect the scene before retrying.")


class Link:
    def __init__(self, backend: str = "script", directory: Path | None = None):
        if backend not in ("script", "native"):
            raise ValueError("Expected script or native")
        self.backend = backend
        self.directory = directory or (home() if backend == "script" else legacy_home())
        self.lock = threading.RLock()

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
