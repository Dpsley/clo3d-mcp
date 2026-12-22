"""Read back ASCII DXF blocks, including the layer-one pattern boundary."""

from collections import Counter
import math
from typing import Literal

from .edit import number
from .inspection import EDIT, READ, WRITE
from .session import local_file, ensure_file
from .textile import require


def entities(path):
    if not 0 < path.stat().st_size <= 100*1024*1024:
        raise ValueError("Check DXF size")
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        kind, data = None, {}
        for code in stream:
            key = code.strip()
            raw = next(stream, None)
            if raw is None or not key.isdecimal():
                raise ValueError("Expected paired group codes in an ASCII DXF")
            value = raw.strip()
            if key == "0":
                if kind:
                    yield kind, data
                kind, data = value, {}
            else:
                data[key] = value
        if kind:
            yield kind, data


def inspect(path, limit=100):
    number(limit, 1, 200)
    rows, tags = [], Counter()
    piece, layer, units = None, None, None
    for kind, attrs in entities(path):
        tags[kind] += 1
        if kind == "BLOCK":
            piece = dict(block=attrs.get("2"), boundary_vertices=0, layers=set(), xy=[])
        elif kind == "POLYLINE" and piece is not None:
            layer = attrs.get("8")
            piece["layers"].add(layer)
        elif kind == "VERTEX" and layer == "1" and piece is not None:
            point = [float(attrs[k]) for k in ("10", "20")]
            if not all(map(math.isfinite, point)):
                raise ValueError("Non-finite DXF coordinate")
            piece["xy"].append(point)
        elif kind == "SEQEND":
            layer = None
        elif kind == "TEXT":
            key, _, value = attrs.get("1", "").partition(":")
            if key == "UNITS":
                units = value.strip()
            elif piece is not None and key in ("PIECE NAME", "SIZE", "QUANTITY"):
                piece[key.lower().replace(" ", "_")] = value.strip()
        elif kind == "ENDBLK" and piece is not None:
            points = piece.pop("xy")
            piece["layers"] = sorted(v for v in piece["layers"] if v)
            piece["boundary_vertices"] = len(points)
            if points:
                piece["span_file_units"] = [round(max(z)-min(z), 4) for z in zip(*points)]
            if len(rows) < limit:
                rows.append(piece)
            layer, piece = None, None
    if not tags["EOF"] or not tags["SECTION"]:
        raise ValueError("Incomplete ASCII DXF")
    return dict(block_count=tags["BLOCK"], inserts=tags["INSERT"], units=units,
                polylines=tags["POLYLINE"], blocks=rows,
                scope="CLO-style layer 1 polylines. Coordinates use the file's declared units.")


def register(server, scene):
    @server.tool(annotations=READ)
    def inspect_dxf(file: str, limit: int = 100) -> dict[str, object]:
        """Read ASCII DXF block names, sizes, layers and boundary spans without opening CLO."""
        return inspect(local_file(scene.root, file, (".dxf",)), limit)

    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def export_dxf(label: str, format: Literal["aama", "astm", "gerber"] = "aama",
                   metric: bool = True, scale: float = 1, rotate_deg: float = 0,
                   straighten: bool = False, optimize: bool = False,
                   include_grading: bool = True, include_baselines: bool = True) -> dict[str, object]:
        """Export working patterns for CAD. Read the resulting block table back from the DXF file."""
        if not scene.query("get_project_info")["pattern_count"]:
            raise ValueError("No pattern pieces to export")
        file = scene.output("patterns", label, ".dxf")
        scene.change("export_dxf", file_path=file.as_posix(), format=["aama", "astm", "gerber"].index(format),
                     metric=metric, scale=number(scale, .01, 100), rotate=number(rotate_deg, -360, 360),
                     bounding_box=2, curves_to_straight=straighten, optimize_curve_points=optimize,
                     without_grading=not include_grading, without_baselines=not include_baselines,
                     remove_duplicate_notches=True, timeout=180)
        ensure_file(file)
        return {**scene.manifest(file.parent), "cad": inspect(file)}

    @server.tool(annotations=EDIT)
    def append_dxf(file: str, scale: float = 1, rotate_deg: float = 0, distribute: bool = True,
                   apply: bool = False) -> dict[str, object]:
        """Check an ASCII pattern DXF, then optionally append it to the active project through the script bridge."""
        path = local_file(scene.root, file, (".dxf",))
        details = inspect(path)
        number(scale, .01, 100)
        number(rotate_deg, -360, 360)
        if not apply:
            return dict(applied=False, cad=details)
        require(scene, "dxf_in")
        count = scene.query("get_project_info")["pattern_count"]
        result = scene.checkpoint("Before-DXF")
        imported = scene.change("import_dxf", file_path=path.as_posix(), scale=scale,
                                rotate=rotate_deg, distribute=distribute, timeout=120)
        actual = scene.query("get_pattern_list")["patterns"]
        return {**result, "applied": bool(imported["imported"]) and len(actual) > count, "appended": actual[count:]}
