"""Scene access, workspace boundaries and verified file outputs."""

from pathlib import Path
import json
import os
import re
import time
import uuid
import zipfile

from .book import Book
from .transport import BridgeError, Link


def workspace() -> Path:
    return Path(os.environ.get("CLO_MCP_WORKSPACE") or Path.home() / "Documents" / "CLO-MCP").expanduser().resolve()


def safe_name(label: str) -> str:
    if (not re.fullmatch(r"[\w][\w .-]{0,80}", label) or label.endswith((" ", "."))
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", label)):
        raise ValueError("Use a short file name without path separators or a reserved device name")
    return label


def local_file(root: Path, relative: str, extensions: tuple[str, ...]) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ":" in relative or ".." in candidate.parts or "\\" in relative:
        raise ValueError("Use a relative workspace path with forward slashes")
    path = (root / candidate).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in extensions:
        raise ValueError("Expected a file under the workspace with extension " + ", ".join(extensions))
    return path


def ensure_file(file: Path, archive: bool = False) -> int:
    if not file.is_file() or file.stat().st_size == 0:
        raise BridgeError(f"CLO did not write {file.name}")
    if archive:
        if not zipfile.is_zipfile(file):
            raise BridgeError(f"Expected a CLO archive in {file.name}")
        with zipfile.ZipFile(file) as z:
            if not z.namelist():
                raise BridgeError(f"Empty CLO archive: {file.name}")
    return file.stat().st_size


class Session:
    def __init__(self, link: Link, root: Path | None = None, read_only=False):
        self.link = link
        self.root = (root or workspace()).resolve()
        self.read_only = read_only

    def query(self, op, **args):
        return self.link.call(op, **args)

    def writable(self):
        if self.read_only:
            raise PermissionError("The server was started in read-only mode")

    def change(self, op, **args):
        self.writable()
        return self.query(op, **args)

    def book(self):
        return Book(self.query("get_pattern_geometry", timeout=40))

    def status(self):
        ping = self.query("ping", timeout=4)
        if not ping.get("in_clo3d"):
            raise BridgeError("The bridge is not running inside CLO")
        info = self.query("get_project_info")
        return {"backend": self.link.backend, "read_only": self.read_only,
                "workspace": str(self.root), "project": info,
                "capabilities": ping.get("capabilities", []),
                "implementation": ping.get("implementation", "compatible"),
                "button_api": bool(ping.get("button_api", False))}

    def index(self, kind, i):
        if i < 0:
            raise ValueError("Negative indices are not valid")
        info = self.query("get_project_info")
        if i >= info[kind + "_count"]:
            raise ValueError(f"No {kind} {i} in the active project")
        return i

    def new_folder(self, category, label):
        self.writable()
        stem = safe_name(label)
        folder = self.root / category / f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        if not folder.resolve().is_relative_to(self.root):
            raise ValueError("Output directory points outside the workspace")
        folder.mkdir(parents=True, exist_ok=False)
        return folder

    def output(self, category, label, extension):
        return self.new_folder(category, label) / (label + extension)

    def checkpoint(self, label):
        file = self.output("checkpoints", label, ".zprj")
        self.change("save_project" if self.link.backend == "script" else "save_file",
                    file_path=file.as_posix(), timeout=120)
        size = ensure_file(file, True)
        return {"checkpoint": file.relative_to(self.root).as_posix(), "bytes": size,
                "note": "CLO Save As may have changed the active document path."}

    def export(self, label, fmt, avatar=False, weld=True, thin=True, scale=1.0):
        if fmt not in ("obj", "fbx", "glb", "gltf"):
            raise ValueError("Unsupported mesh format")
        if not 0.0001 <= scale <= 1000:
            raise ValueError("Scale is outside the supported range")
        dest = self.output("exports", label, "." + fmt)
        options = dict(bExportGarment=True, bExportAvatar=avatar, bWeld=weld,
                       bThin=thin, scale=scale)
        self.change("export_" + fmt, file_path=dest.as_posix(), options=options, timeout=180)
        ensure_file(dest)
        return self.manifest(dest.parent)

    def manifest(self, folder):
        files = sorted(f for f in folder.rglob("*")
                       if f.is_file() and f.resolve().is_relative_to(self.root))
        entries = [{"file": p.relative_to(self.root).as_posix(), "bytes": p.stat().st_size}
                   for p in files]
        if not entries:
            raise BridgeError("No output files were found")
        return {"files": entries, "bytes": sum(item["bytes"] for item in entries)}
