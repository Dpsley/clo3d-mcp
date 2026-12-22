from typing import Literal

from .inspection import EDIT, WRITE
from .session import ensure_file, local_file


def register(server, scene):
    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def checkpoint(label: str = "work") -> dict[str, object]:
        """Save the live project to a new verified ZPRJ in the workspace. This may change CLO's active path."""
        return scene.checkpoint(label)

    @server.tool(annotations=EDIT)
    def open_project(file: str, replace_current: bool = False) -> dict[str, object]:
        """Open a workspace ZPRJ, replacing the current project. Checkpoint unsaved work first."""
        if not replace_current:
            raise ValueError("Set replace_current only after safeguarding the open project")
        path = local_file(scene.root, file, (".zprj",))
        ensure_file(path, True)
        result = scene.change("open_file", file_path=path.as_posix(), timeout=120)
        if result.get("opened") is False:
            raise RuntimeError("CLO declined to open the file")
        return scene.query("get_project_info")

    @server.tool(annotations=WRITE)
    def export_mesh(label: str, format: Literal["obj", "fbx", "glb", "gltf"] = "obj",
                    include_avatar: bool = False, weld: bool = True,
                    thin: bool = True, scale: float = 1.0) -> dict[str, object]:
        """Export to a new folder. Defaults to thin welded cloth without the avatar. Returns files and byte counts."""
        return scene.export(label, format, include_avatar, weld, thin, scale)

    @server.tool(annotations=WRITE)
    def export_views(label: str = "fit") -> dict[str, object]:
        """Write CLO's multiview snapshots to a new workspace folder and report files actually present."""
        path = scene.output("views", label, ".png")
        scene.change("export_snapshot", file_path=path.as_posix(), timeout=120)
        return scene.manifest(path.parent)

    @server.tool(annotations=WRITE)
    def export_fabric(fabric: int, label: str) -> dict[str, object]:
        """Export one assigned fabric as a reusable ZFAB file."""
        scene.index("fabric", fabric)
        path = scene.output("fabrics", label, ".zfab")
        scene.change("export_fabric", file_path=path.as_posix(), fabric_index=fabric, timeout=60)
        ensure_file(path)
        return scene.manifest(path.parent)
