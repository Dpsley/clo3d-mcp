"""Inspect CLO's own pictures. Identical captures are reported, even when CLO returned success."""

from hashlib import sha256
from html import escape
from io import BytesIO
import json
from typing import Literal

from mcp.server.fastmcp import Image
from PIL import Image as Raster

from .edit import number
from .inspection import WRITE, EDIT
from .session import ensure_file

View = Literal["front", "back", "left", "right"]
Mode = Literal["off", "stress", "strain"]


def captures(folder):
    photos = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg") or not path.is_file():
            continue
        if not path.resolve().is_relative_to(folder.resolve()):
            continue
        if not 0 < path.stat().st_size <= 96*1024*1024:
            raise ValueError(f"Check image size in {path.name}")
        with Raster.open(path) as img:
            width, height = img.size
            if width*height > 40_000_000:
                raise ValueError("Check capture dimensions")
            img.verify()
        photos.append(dict(file=path.relative_to(folder).as_posix(), width=width, height=height,
                           digest=sha256(path.read_bytes()).hexdigest()))
    if not photos:
        raise ValueError("CLO produced no readable pictures. Check the active view and export settings.")
    return photos


def snapshots(scene, folder, prefix):
    path = folder / (prefix+".png")
    scene.change("export_snapshot", file_path=path.as_posix(), timeout=120)
    return captures(folder)


def inline(file, size):
    with Raster.open(file) as im:
        im.thumbnail((size, size), Raster.Resampling.LANCZOS)
        buf = BytesIO()
        im.save(buf, "PNG")
    return Image(data=buf.getvalue(), format="png")


def gallery(folder, title, pages):
    """Build a local gallery with relative file links and no remote resources."""
    html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f'<title>{escape(title)}</title><style>',
            'body{margin:3vw;background:#f7f7f4;color:#183346;font:16px/1.5 system-ui,sans-serif}',
            'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}',
            'img{width:100%;height:auto}figure{margin:0}figcaption{font-size:.875rem}',
            'h2{border-top:1px solid #b4c6cf;padding-top:1em}</style>',
            f'<h1>{escape(title)}</h1>']
    seen, repeats = {}, []
    for section, sub, pictures in pages:
        html.append(f"<h2>{escape(section)}</h2><main>")
        for shot in pictures:
            file = sub+"/"+shot["file"]
            src = escape(file, quote=True)
            caption = escape(shot["file"])
            if shot["digest"] in seen:
                repeats.append([seen[shot["digest"]], file])
            seen[shot["digest"]] = file
            html.append(f'<figure><a href="{src}"><img loading="lazy" src="{src}" alt="{caption}"></a>'
                        f'<figcaption>{caption}</figcaption></figure>')
        html.append("</main>")
    html.append("</html>")
    (folder / "index.html").write_text("\n".join(html), encoding="utf-8")
    return repeats


def register(server, scene):
    if scene.read_only:
        return
    tool = server.tool

    @tool(annotations=WRITE)
    def preview_3d(view: View = "front", max_side: int = 1024) -> Image:
        """Return one CLO snapshot directly in the MCP client. Full-size views stay in the workspace."""
        number(max_side, 128, 2048)
        folder = scene.new_folder("views", "Preview")
        pictures = snapshots(scene, folder, "view")
        photo = next((p for p in pictures if view in p["file"].lower()), None)
        if not photo:
            raise ValueError(f"CLO did not export a named {view} view. Check export_views.")
        return inline(folder / photo["file"], max_side)

    @tool(annotations=WRITE)
    def viewport_thumbnail(label: str = "Current") -> dict[str, object]:
        """Capture a CLO thumbnail and return the actual pixel dimensions."""
        file = scene.output("views", label, ".png")
        scene.change("export_thumbnail", file_path=file.as_posix(), width=1024, height=1024, timeout=90)
        return {"images": captures(file.parent), **scene.manifest(file.parent)}

    @tool(annotations=WRITE)
    def turntable(label: str = "Turntable") -> dict[str, object]:
        """Ask CLO for a full turntable image sequence. Frame count depends on the bridge."""
        file = scene.output("turntables", label, ".png")
        scene.change("export_turntable", file_path=file.as_posix(), timeout=300)
        photos = captures(file.parent)
        return {"frames": len(photos), "unique_frames": len({p["digest"] for p in photos}),
                **scene.manifest(file.parent)}

    @tool(annotations=EDIT)
    def fit_report(label: str = "Fitting", modes: list[Mode] | None = None,
                   return_to: Mode = "off") -> dict[str, object]:
        """Capture regular, stress and strain views and a local HTML gallery. Finish in return_to shading."""
        choices = ["off", "stress", "strain"] if modes is None else modes
        if not choices or len(set(choices)) != len(choices):
            raise ValueError("Choose distinct fit modes")
        folder = scene.new_folder("reports", label)
        pages = []
        try:
            for mode in choices:
                sub = folder / mode
                sub.mkdir()
                scene.change("set_fit_map", mode=mode)
                pages.append(("Regular" if mode == "off" else mode.title(), mode, snapshots(scene, sub, mode)))
        finally:
            scene.change("set_fit_map", mode=return_to)
        repeats = gallery(folder, label, pages)
        return {"gallery": (folder / "index.html").relative_to(scene.root).as_posix(),
                "identical_files": repeats, "return_to": return_to,
                "note": "Check the images. Some CLO versions omit diagnostic overlays from snapshots.",
                **scene.manifest(folder)}

    @tool(annotations=EDIT)
    def compare_colorways(indices: list[int], label: str = "Colorways") -> dict[str, object]:
        """Capture the same views in each colorway and restore the active selection, including on failure."""
        if not 1 <= len(indices) <= 12 or len(set(indices)) != len(indices):
            raise ValueError("Choose 1 to 12 separate colorways")
        state = scene.query("get_colorways")
        names = {r["index"]: r["name"] for r in state["colorways"]}
        if not set(indices) <= names.keys():
            raise ValueError("Unknown colorway")
        folder = scene.new_folder("reports", label)
        pages = []
        try:
            for i in indices:
                sub = folder / f"set-{i}"
                sub.mkdir()
                scene.change("set_current_colorway", colorway_index=i)
                if scene.query("get_colorways")["current_index"] != i:
                    raise RuntimeError(f"Could not switch to colorway {i}")
                pages.append((names[i], sub.name, snapshots(scene, sub, "view")))
        finally:
            scene.change("set_current_colorway", colorway_index=state["current_index"])
        repeats = gallery(folder, label, pages)
        return {"gallery": (folder / "index.html").relative_to(scene.root).as_posix(),
                "identical_files": repeats, "active": scene.query("get_colorways")["current_index"],
                **scene.manifest(folder)}

    @tool(annotations=EDIT)
    def export_tech_pack(label: str) -> dict[str, object]:
        """Export CLO JSON and images. Native output may include a project, avatar and local paths. Inspect before sharing."""
        before = scene.query("get_project_info")["project_path"]
        file = scene.output("tech-packs", label, ".json")
        scene.change("export_tech_pack", file_path=file.as_posix(), timeout=300)
        after = scene.query("get_project_info")["project_path"]
        ensure_file(file)
        with file.open(encoding="utf-8-sig") as src:
            info = json.load(src)
        counts = {key: len(info.get(key, [])) for key in
                  ("patternList", "fabricList", "colorwayList", "materialList", "topStitchList")}
        return {"counts": counts, "active_path_changed": before != after, "before": before, "after": after,
                "review_before_sharing": True, **scene.manifest(file.parent)}
