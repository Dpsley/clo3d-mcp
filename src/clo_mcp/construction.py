"""Operations that add guides, facing strips, patch pockets and sewn tacks."""

from math import dist

from .blocks import offset, pocket, seam
from .diagram import _live_lines
from .edit import create, number, text, vertices
from .geometry import _intersect
from .inspection import EDIT
from .marker import bounds, flatten
from .plan import End, Join, _stitch
from .transport import BridgeError


def boundary(row):
    return [point for edge in _live_lines(row["edges"]) for point in flatten(edge)[:-1]]


def inside(points, path):
    """Require the path to be strictly internal, including across concave corners."""
    polygon = list(zip(points, points[1:]+points[:1]))
    x, y = path[0]
    crosses = sum((a[1] > y) != (b[1] > y) and
                  x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0] for a, b in polygon)
    if crosses % 2 == 0:
        return False
    return not any(_intersect(a, b, p, q) for a, b in polygon for p, q in zip(path, path[1:]))


def _begin(scene, name, extra):
    return dict(applied=False, created={}, sewn=[], stage="prepare", **extra, **scene.checkpoint(name))


def _failed(result, exc):
    return {**result, "error": str(exc), "recovery": "Inspect the last stage and the checkpoint before retrying."}


def _line(scene, i, points):
    scene.change("add_internal_shape", pattern_index=i, points=vertices(points, False), closed=False)


def _check_path(row, index, points):
    if index >= len(row["internal"]):
        raise BridgeError(f"No internal line {index} on piece {row['piece']}")
    rows = row["internal"][index]["edges"]
    if len(rows) != len(points)-1:
        raise BridgeError("CLO changed the number of segments")
    for e, a, b in zip(rows, points, points[1:]):
        if dist(e["points"][0], a) > .1 or dist(e["points"][-1], b) > .1:
            raise BridgeError("CLO changed an internal segment. Check direction before sewing.")


def register(server, scene):
    if scene.read_only:
        return
    tool = server.tool

    @tool(annotations=EDIT)
    def attach_pocket(piece: int, left_mm: float, top_mm: float, width_mm: float = 138,
                      height_mm: float = 158, corner_mm: float = 18, turnback_mm: float = 20,
                      name: str = "Patch pocket", fabric: int | None = None, apply: bool = False) -> dict[str, object]:
        """Add a clipped pocket to an existing piece. Top left is in global 2D mm. Five edges sew to an internal path."""
        book = scene.book()
        host = book.piece(piece)
        text(name)
        raw = pocket(width_mm, height_mm, corner_mm, turnback_mm)["plan"]["panels"][0]
        anchor = offset(raw["points"][1:], left_mm, top_mm-height_mm)+[[left_mm, top_mm]]
        if not inside(boundary(host), anchor + [anchor[0]]):
            raise ValueError("The pocket would cross or touch the panel edge")
        x = max(v[0] for p in book.pieces for e in p["edges"] for v in e["points"])+55
        cut = offset(raw["points"], x, top_mm-height_mm)
        fold = offset(raw["internal"][0]["points"], x, top_mm-height_mm)
        vertices(cut)
        if fabric is None:
            fabric = scene.query("get_fabric_for_pattern", pattern_index=piece)["fabric_index"]
        scene.index("fabric", fabric)
        k = len(host["internal"])
        joins = [seam("pocket", i+1, "base", i, same=True, inner=k) for i in range(5)]
        details = dict(host=piece, internal=k, anchor=anchor, cut=cut, fold=fold, fabric=fabric,
                       placement="Place the pocket over its anchor before simulation. Its top edge stays open.")
        if not apply:
            return dict(applied=False, **details)
        result = _begin(scene, "Before-pocket", details)
        try:
            result["stage"] = "cut pocket"
            j = create(scene, name, cut, fabric, 8, expected=len(book.pieces))
            result["created"]["pocket"] = j
            scene.change("set_pattern_state", pattern_index=j, layer=1)
            result["stage"] = "mark pocket"
            _line(scene, j, fold)
            _line(scene, piece, anchor)
            actual = scene.book()
            _check_path(actual.piece(piece), k, anchor)
            _check_path(actual.piece(j), 0, fold)
            _stitch(scene, actual, joins, {"base": piece, "pocket": j}, result)
            return result
        except Exception as exc:
            return _failed(result, exc)

    @tool(annotations=EDIT)
    def attach_band(piece: int, edge: int, width_mm: float, name: str = "Band",
                    ratio: float = 1, close_ends: bool = False, fabric: int | None = None,
                    apply: bool = False) -> dict[str, object]:
        """Cut and sew a hem band, cuff or facing with a center fold guide and optional negative ease."""
        text(name)
        number(width_mm, 6, 300)
        book = scene.book()
        row = book.edge(piece, edge)
        if row["approximate"]:
            raise ValueError("A confirmed CLO edge length is required")
        length = number(row["mm"]*number(ratio, .45, 1.5), 10, 10000)
        x, y, _, _ = bounds(boundary(book.piece(piece)))
        y = min(v[1] for p in book.pieces for e in p["edges"] for v in e["points"])-50-width_mm
        cut = offset([[0, 0], [0, width_mm], [length, width_mm], [length, 0]], x, y)
        fold = offset([[1, width_mm/2], [length-1, width_mm/2]], x, y)
        vertices(cut)
        if fabric is None:
            fabric = scene.query("get_fabric_for_pattern", pattern_index=piece)["fabric_index"]
        scene.index("fabric", fabric)
        joins = [seam("host", edge, "strip", 3, length-row["mm"])]
        if close_ends:
            joins.append(seam("strip", 0, "strip", 2))
        preview = dict(cut=cut, fold=fold, band_mm=length, ease_mm=length-row["mm"], fabric=fabric)
        if not apply:
            return dict(applied=False, **preview)
        result = _begin(scene, "Before-band", preview)
        try:
            result["stage"] = "cut band"
            j = create(scene, name, cut, fabric, min(width_mm/2, 10), expected=len(book.pieces))
            result["created"]["strip"] = j
            _line(scene, j, fold)
            actual = scene.book()
            _check_path(actual.piece(j), 0, fold)
            _stitch(scene, actual, joins, {"host": piece, "strip": j}, result)
            return result
        except Exception as exc:
            return _failed(result, exc)

    @tool(annotations=EDIT)
    def tack_row(first: int, second: int, first_x_mm: float, first_y_mm: float,
                 second_x_mm: float, second_y_mm: float, count: int, pitch_mm: float,
                 tack_mm: float = 5, apply: bool = False) -> dict[str, object]:
        """Add a vertical row of short sewn connections at two sets of 2D coordinates. These are permanent seams."""
        number(tack_mm, 1, 20)
        number(count, 1, 32)
        number(pitch_mm, 5, 600)
        if first == second:
            raise ValueError("Choose distinct panels")
        book = scene.book()
        marks, indices = {}, {}
        for i, x, y in ((first, first_x_mm, first_y_mm), (second, second_x_mm, second_y_mm)):
            panel = book.piece(i)
            poly = boundary(panel)
            marks[i] = [[[x-tack_mm/2, y-j*pitch_mm], [x+tack_mm/2, y-j*pitch_mm]] for j in range(count)]
            if not all(inside(poly, pair) for pair in marks[i]):
                raise ValueError(f"Tack outside piece {i}")
            indices[i] = len(panel["internal"])
        if not apply:
            return {"applied": False, "marks": marks, "hardware": False}
        result = _begin(scene, "Before-tacks", {"marks": marks, "hardware": False})
        try:
            joins = []
            for n in range(count):
                result["stage"] = f"mark tack {n}"
                for i in (first, second):
                    _line(scene, i, marks[i][n])
                joins.append(Join(a=End(piece="first", edge=0, inner=indices[first]+n),
                                  b=End(piece="second", edge=0, inner=indices[second]+n),
                                  same_direction=True))
            actual = scene.book()
            for i in (first, second):
                for n, pair in enumerate(marks[i]):
                    _check_path(actual.piece(i), indices[i]+n, pair)
            _stitch(scene, actual, joins, {"first": first, "second": second}, result)
            return result
        except Exception as exc:
            return _failed(result, exc)

    @tool(annotations=EDIT)
    def offset_guides(piece: int, edge: int, distance_mm: float, count: int = 1,
                      reverse: bool = False, extend: bool = False) -> dict[str, object]:
        """Offset an outline edge into parallel internal fold or pleat guides. Verify the resulting shape count."""
        book = scene.book()
        book.edge(piece, edge)
        before = len(book.piece(piece)["internal"])
        scene.change("offset_internal_line", pattern_index=piece, line_index=edge,
                     distance=number(distance_mm, .1, 2000), count=number(count, 1, 32),
                     reverse=reverse, extend=extend)
        after = scene.book().piece(piece)["internal"]
        return {"requested": count, "created": len(after)-before, "guides": after[before:],
                "verified": len(after)-before == count}
