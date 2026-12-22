"""Project history and single-file garment delivery."""

from collections import Counter
import json
from pathlib import Path
import shutil
import zipfile

from .edit import number
from .inspection import READ, EDIT, WRITE
from .session import ensure_file, local_file
from .transport import BridgeError


def inventory(path):
    ensure_file(path, True)
    with zipfile.ZipFile(path) as archive:
        entries = [e for e in archive.infolist() if not e.is_dir()]
        extensions = Counter(Path(item.filename).suffix.lower() for item in entries)
        return {"bytes": path.stat().st_size, "entries": len(entries),
                "unpacked_bytes": sum(e.file_size for e in entries),
                "extensions": dict(extensions.most_common(32)),
                "contains_garment": any(k in extensions for k in (".zpac", ".pac")),
                "avatars": extensions[".avt"] + extensions[".avac"]}


def garment_from_project(project, dest):
    """Stream one ZPAC under a fixed local name. Never extract paths from a project."""
    with zipfile.ZipFile(project) as z:
        matches = [item for item in z.infolist() if item.filename.lower().endswith(".zpac")]
        if len(matches) != 1:
            raise ValueError(f"Expected a single embedded garment. Found {len(matches)}.")
        if not 0 < matches[0].file_size <= 1024**3:
            raise ValueError("Check embedded garment size")
        with z.open(matches[0]) as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target, 1024*1024)
    if not inventory(dest)["contains_garment"]:
        raise BridgeError("No PAC found inside the garment")
    return dest.stat().st_size


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def pending_commands() -> dict[str, object]:
        """List receipts for commands that CLO took but did not finish before their timeout."""
        return {"pending": scene.link.pending()}

    @tool(annotations=READ)
    def list_checkpoints(limit: int = 20) -> dict[str, object]:
        """List recent ZPRJ checkpoints inside the workspace. No document is opened."""
        number(limit, 1, 200)
        root = scene.root / "checkpoints"
        files = [p for p in root.glob("*/*.zprj") if p.is_file() and p.resolve().is_relative_to(scene.root)]
        files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return {"total": len(files), "files": [dict(file=f.relative_to(scene.root).as_posix(),
                bytes=f.stat().st_size, modified_unix=int(f.stat().st_mtime)) for f in files[:limit]]}

    @tool(annotations=READ)
    def inspect_archive(file: str) -> dict[str, object]:
        """Inspect the contents of a workspace ZPRJ, ZPAC, AVT or ZFAB without unpacking it."""
        return inventory(local_file(scene.root, file, (".zprj", ".zpac", ".avt", ".zfab")))

    @tool(annotations=READ)
    def garment_metadata() -> dict[str, object]:
        """Read the current garment's information fields. Empty user fields are normal in a fresh document."""
        row = scene.query("get_garment_info")
        fields = row.get("garment_info", {})
        return {"fields": json.loads(fields) if isinstance(fields, str) else fields}

    if scene.read_only:
        return

    @tool(annotations=WRITE)
    def late_result(ticket: str) -> dict[str, object]:
        """Collect a late response from this server after closing any CLO dialog. Never reruns the command."""
        return scene.link.collect(ticket)

    @tool(annotations=EDIT)
    def new_project(confirm: bool = False) -> dict[str, object]:
        """Save the current scene to a new checkpoint before starting an empty project."""
        if not confirm:
            raise ValueError("Set confirm to checkpoint and replace the active scene")
        saved = scene.checkpoint("Before-new")
        try:
            scene.change("new_project", timeout=90)
            current = scene.query("get_project_info")
            return {**saved, "created": current["pattern_count"] == 0, "project": current}
        except Exception as error:
            return {**saved, "created": False, "error": str(error)}

    @tool(annotations=EDIT)
    def export_garment(label: str) -> dict[str, object]:
        """Write a reusable ZPAC. The native adapter saves a ZPRJ checkpoint first, which changes the active path."""
        dest = scene.output("garments", label, ".zpac")
        result = {}
        if scene.link.backend == "script":
            scene.change("export_garment", file_path=dest.as_posix(), timeout=120)
        else:
            result = scene.checkpoint(label)
            result["checkpoint_bytes"] = result.pop("bytes")
            garment_from_project(scene.root / result["checkpoint"], dest)
        if not inventory(dest)["contains_garment"]:
            raise BridgeError("Check garment file contents")
        return {**result, **scene.manifest(dest.parent)}

    @tool(annotations=WRITE)
    def extract_garment(project: str, label: str) -> dict[str, object]:
        """Copy the single ZPAC embedded in an existing ZPRJ. Works offline without modifying the project."""
        source = local_file(scene.root, project, (".zprj",))
        ensure_file(source, True)
        dest = scene.output("garments", label, ".zpac")
        garment_from_project(source, dest)
        return scene.manifest(dest.parent)

    @tool(annotations=EDIT)
    def load_garment(file: str, replace_current: bool = False) -> dict[str, object]:
        """Open a workspace garment after saving a checkpoint. Review any CLO import options in the app."""
        if not replace_current:
            raise ValueError("Set replace_current to checkpoint and load the garment")
        path = local_file(scene.root, file, (".zpac",))
        if not inventory(path)["contains_garment"]:
            raise ValueError("Missing PAC in the garment file")
        saved = scene.checkpoint("Before-garment")
        result = scene.change("open_file", file_path=path.as_posix(), timeout=120)
        return {**saved, "response": result, "active": scene.query("get_project_info")}

    @tool(annotations=WRITE)
    def export_pose(label: str = "Pose") -> dict[str, object]:
        """Save the current rigged avatar pose to a workspace POS file."""
        if not scene.query("get_avatars")["avatars"]:
            raise ValueError("Load a rigged avatar first")
        dest = scene.output("poses", label, ".pos")
        scene.change("save_pose", file_path=dest.as_posix(), timeout=60)
        ensure_file(dest)
        return scene.manifest(dest.parent)

    @tool(annotations=EDIT)
    def apply_pose(file: str, translation: bool = False, ground: bool = False) -> dict[str, object]:
        """Load a compatible POS pose on the current rigged avatar before arranging cloth."""
        if not scene.query("get_avatars")["avatars"]:
            raise ValueError("Load a rigged avatar first")
        path = local_file(scene.root, file, (".pos",))
        ensure_file(path)
        return scene.change("load_pose", file_path=path.as_posix(), pose_and_translation=translation,
                            bottom_to_ground=ground, timeout=90)
