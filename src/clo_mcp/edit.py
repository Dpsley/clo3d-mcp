"""Editing operations. All indices are checked against the active document."""

import math
from typing import Literal

from .geometry import outline, seam_fit
from .inspection import EDIT, READ
from .session import ensure_file, local_file
from .transport import BridgeError


def number(value, lower, upper):
    if not lower <= value <= upper:
        raise ValueError(f"{value} is outside [{lower}, {upper}]")
    return value


def text(value):
    clean = value.strip()
    if not 1 <= len(clean) <= 160 or not clean.isprintable():
        raise ValueError("Provide 1 to 160 printable characters")
    return clean


def vertices(points, closed=True):
    """CLO uses 0 for corners, 2 for polyline controls and 3 for Bezier controls."""
    if not (3 if closed else 2) <= len(points) <= 512:
        raise ValueError("Unexpected vertex count")
    result = []
    for row in points:
        if len(row) not in (2, 3) or (len(row) == 3 and row[2] not in (0, 2, 3)):
            raise ValueError("Points must be [x, y] or [x, y, 0|2|3]")
        result.append([number(float(r), -100000, 100000) for r in row[:2]] +
                      [int(row[2]) if len(row) == 3 else 0])
    if result[0][2] or (not closed and result[-1][2]):
        raise ValueError("Start a line at a corner. An open line also ends at a corner.")
    if closed:
        outline([r[:2] for r in result])
        if sum(r[2] == 0 for r in result) < 3:
            raise ValueError("Use at least three corners")
    elif any(math.dist(a[:2], b[:2]) < 0.1 for a, b in zip(result, result[1:])):
        raise ValueError("Consecutive points are too close")
    return result


def create(scene, name, points, fabric=None, distance=15, expected=None):
    name = text(name)
    checked = vertices(points)
    number(distance, 2, 100)
    if fabric is not None:
        scene.index("fabric", fabric)
    before = scene.query("get_project_info")["pattern_count"]
    if expected is not None and before != expected:
        raise BridgeError("Pattern count changed while cutting. Inspect the active document.")
    scene.change("create_pattern", points=checked)
    after = scene.query("get_project_info")["pattern_count"]
    if after != before + 1:
        raise BridgeError("Unexpected piece count. Inspect the active document before retrying.")
    scene.change("set_pattern_name", pattern_index=before, name=name)
    scene.change("set_pattern_state", pattern_index=before, particle_distance=distance)
    if fabric is not None:
        scene.change("assign_fabric", pattern_index=before, fabric_index=fabric, assign_option=0)
    return before


def sew(scene, a, b, same, ease, tolerance, allow_difference=False, book=None):
    if a == b:
        raise ValueError("Pick two different edges")
    catalog = book or scene.book()
    first = catalog.edge(*a)
    second = catalog.edge(*b)
    match = seam_fit(first["mm"], second["mm"], ease, tolerance)
    if not match["within_tolerance"] and not allow_difference:
        raise ValueError(f"Edge mismatch of {match['residual_mm']} mm after ease. Review the edges.")
    added = scene.change("sew_lines", pattern_a=a[0], line_a=a[1], internal_shape_a=a[2],
                         pattern_b=b[0], line_b=b[1], internal_shape_b=b[2],
                         direction_a=True, direction_b=same)
    if not added.get("sewn"):
        raise BridgeError("CLO did not confirm sewing. Inspect the seams before continuing.")
    return {**added, "comparison": match}


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def annotations(piece: int) -> dict[str, object]:
        """Read the cutting notes attached to one panel."""
        scene.index("pattern", piece)
        return scene.query("get_pattern_annotations", pattern_index=piece)

    @tool(annotations=READ)
    def button_pairs(max_distance_mm: float = 25, alignment_mm: float = 2) -> dict[str, object]:
        """Ask CLO for actual button fasteners if the connected API supports them."""
        if "button_pairs" not in scene.status()["capabilities"]:
            rows = scene.book().pieces
            return {"supported": False, "fastened": None,
                    "buttons": sum(r["buttons"] for r in rows), "holes": sum(r["holes"] for r in rows),
                    "reason": "The bridge cannot inspect fasteners. Use Fasten Button in CLO."}
        return scene.query("button_pairs", distance=number(max_distance_mm, 0.1, 200),
                           tolerance=number(alignment_mm, 0, 100))

    if scene.read_only:
        return

    @tool(annotations=EDIT)
    def create_pattern(name: str, points: list[list[float]], fabric: int | None = None,
                       particle_mm: float = 15) -> dict[str, object]:
        """Create a named panel in mm. Corners are [x,y], curve controls are [x,y,2] or [x,y,3]. CLO closes it."""
        idx = create(scene, name, points, fabric, particle_mm)
        return scene.book().piece(idx)

    @tool(annotations=EDIT)
    def rename_pattern(piece: int, name: str) -> dict[str, object]:
        """Rename one pattern piece."""
        scene.index("pattern", piece)
        return scene.change("set_pattern_name", pattern_index=piece, name=text(name))

    @tool(annotations=EDIT)
    def move_pattern(piece: int, dx_mm: float, dy_mm: float) -> dict[str, object]:
        """Move a pattern relative to its current position in the 2D layout, without redraping."""
        scene.index("pattern", piece)
        return scene.change("move_pattern_2d", pattern_index=piece, dx=number(dx_mm, -10000, 10000),
                            dy=number(dy_mm, -10000, 10000))

    @tool(annotations=EDIT)
    def duplicate_pattern(piece: int, name: str, dx_mm: float, dy_mm: float,
                          mirror: bool = False) -> dict[str, object]:
        """Copy a panel with a 2D offset and optional horizontal flip. Check sewing on the copy."""
        scene.index("pattern", piece)
        clean = text(name)
        before = scene.query("get_project_info")["pattern_count"]
        position = scene.query("get_pattern_state", pattern_index=piece)["position_2d"]
        target = [position[0] + number(dx_mm, -10000, 10000), position[1] + number(dy_mm, -10000, 10000)]
        # Some native builds place the copy at an absolute center. Check the actual origin on both.
        scene.change("copy_pattern", pattern_index=piece, x=target[0], y=target[1])
        if scene.query("get_project_info")["pattern_count"] != before + 1:
            raise BridgeError("No unique new piece")
        scene.change("set_pattern_name", pattern_index=before, name=clean)
        if mirror:
            scene.change("flip_pattern", pattern_index=before, horizontal=True)
        at = scene.query("get_pattern_state", pattern_index=before)["position_2d"]
        if math.dist(at, target) > 0.1:
            scene.change("move_pattern_2d", pattern_index=before, dx=target[0]-at[0], dy=target[1]-at[1])
            at = scene.query("get_pattern_state", pattern_index=before)["position_2d"]
        if math.dist(at, target) > 0.1:
            raise BridgeError(f"Copy {before} exists. Expected center {target}, got {at}.")
        return {"center_mm": at, **scene.book().piece(before)}

    @tool(annotations=EDIT)
    def flip_pattern(piece: int, horizontal: bool) -> dict[str, object]:
        """Flip one piece horizontally or vertically in CLO."""
        scene.index("pattern", piece)
        return scene.change("flip_pattern", pattern_index=piece, horizontal=horizontal)

    @tool(annotations=EDIT)
    def add_internal(piece: int, points: list[list[float]], closed: bool = False) -> dict[str, object]:
        """Add a fold, inset, dart guide or closed internal shape. Returns its actual CLO edge indices."""
        panel = scene.book().piece(piece)
        before = len(panel["internal"])
        scene.change("add_internal_shape", pattern_index=piece, points=vertices(points, closed), closed=closed)
        after = scene.book().piece(piece)["internal"]
        if len(after) != before + 1:
            raise BridgeError("Could not verify an additional internal shape")
        return after[-1]

    @tool(annotations=EDIT)
    def add_note(piece: int, label: str, x_mm: float, y_mm: float) -> dict[str, object]:
        """Add a printable note at a pattern coordinate, such as a cut quantity or grain instruction."""
        scene.index("pattern", piece)
        return scene.change("add_pattern_annotation", pattern_index=piece, text=text(label),
                            x=number(x_mm, -100000, 100000), y=number(y_mm, -100000, 100000))

    @tool(annotations=EDIT)
    def sew_edges(piece_a: int, edge_a: int, piece_b: int, edge_b: int,
                  inner_a: int | None = None, inner_b: int | None = None,
                  same_direction: bool = False, ease_mm: float = 0, tolerance_mm: float = 2,
                  allow_difference: bool = False) -> dict[str, object]:
        """Sew two outline or internal edges after a length check. Reverse the second edge by default."""
        return sew(scene, (piece_a, edge_a, inner_a), (piece_b, edge_b, inner_b),
                   same_direction, ease_mm, tolerance_mm, allow_difference)

    @tool(annotations=EDIT)
    def topstitch(piece: int, edge: int, style: int = 0) -> dict[str, object]:
        """Add an existing CLO topstitch style to an outline edge."""
        scene.book().edge(piece, edge)
        number(style, 0, len(scene.query("list_topstitch_styles")["styles"]) - 1)
        return scene.change("add_topstitch", pattern_index=piece, line_index=edge, style_index=style)

    @tool(annotations=EDIT)
    def seam_tape(piece: int, edge: int, enabled: bool = True) -> dict[str, object]:
        """Stabilize or release an edge with seam tape."""
        scene.book().edge(piece, edge)
        return scene.change("set_seam_taping", pattern_index=piece, line_index=edge, enabled=enabled)

    @tool(annotations=EDIT)
    def elastic(piece: int, edge: int, ratio_pct: int, strength: float = 10,
                enabled: bool = True) -> dict[str, object]:
        """Set elastic at one validated edge. A ratio of 90 contracts its target length by ten percent."""
        scene.book().edge(piece, edge)
        return scene.change("set_elastic", pattern_index=piece, line_index=edge, enabled=enabled,
                            ratio=number(ratio_pct, 1, 200), strength=number(strength, 0, 100))

    @tool(annotations=EDIT)
    def pattern_settings(pieces: list[int], particle_mm: float | None = None,
                         layer: int | None = None, frozen: bool | None = None,
                         strengthened: bool | None = None, solidified: bool | None = None,
                         hidden: bool | None = None, grain_deg: float | None = None) -> dict[str, object]:
        """Set only the specified properties across selected panels. Validate all indices before writing."""
        if not 1 <= len(pieces) <= 256 or len(set(pieces)) != len(pieces):
            raise ValueError("Choose 1 to 256 distinct pieces")
        limit = scene.query("get_project_info")["pattern_count"]
        for i in pieces:
            number(i, 0, limit - 1)
        options = dict(particle_distance=particle_mm, layer=layer, frozen=frozen, strengthened=strengthened,
                       solidified=solidified, hidden_3d=hidden, grain_degrees=grain_deg)
        if all(v is None for v in options.values()):
            raise ValueError("Provide at least one setting")
        if particle_mm is not None:
            number(particle_mm, 2, 100)
        if layer is not None:
            number(layer, -10, 10)
        if grain_deg is not None:
            number(grain_deg, -360, 360)
        results = []
        for i in pieces:
            results.append(scene.change("set_pattern_state", pattern_index=i, **options))
        return {"pieces": results}

    @tool(annotations=EDIT)
    def shrinkage(piece: int, weft_pct: float = 100, warp_pct: float = 100) -> dict[str, object]:
        """Set the fabric's finished width and height in percent, without resizing the avatar."""
        scene.index("pattern", piece)
        return scene.change("set_shrinkage", pattern_index=piece,
                            width_percent=number(weft_pct, 50, 150), height_percent=number(warp_pct, 50, 150))

    @tool(annotations=EDIT)
    def place_pattern(piece: int, arrangement: int, x: int = 50, y: int = 50,
                      offset: int = 50, shape: Literal["Flat", "Curved"] = "Curved",
                      orientation: int | None = None) -> dict[str, object]:
        """Place on an avatar arrangement point. Relative placement and offset range from 0 to 100."""
        scene.index("pattern", piece)
        available = scene.query("get_arrangement_list")["arrangements"]
        if not available:
            raise ValueError("The avatar has no arrangement points")
        number(arrangement, 0, len(available)-1)
        if orientation is not None:
            number(orientation, 0, 360)
        return scene.change("place_pattern", pattern_index=piece, arrangement_index=arrangement,
                            position_x=number(x, 0, 100), position_y=number(y, 0, 100),
                            offset=number(offset, 0, 100), shape_style=shape, orientation=orientation)

    @tool(annotations=EDIT)
    def import_fabric(file: str) -> dict[str, object]:
        """Add a workspace ZFAB or JFAB to the open project's fabric list."""
        path = local_file(scene.root, file, (".zfab", ".jfab"))
        ensure_file(path)
        return scene.change("add_fabric", file_path=path.as_posix())

    @tool(annotations=EDIT)
    def assign_fabric(pieces: list[int], fabric: int) -> dict[str, object]:
        """Assign a fabric to selected panels. Read every assignment back from CLO."""
        scene.index("fabric", fabric)
        count = scene.query("get_project_info")["pattern_count"]
        if not 1 <= len(pieces) <= 256:
            raise ValueError("Choose 1 to 256 panels")
        for i in pieces:
            number(i, 0, count - 1)
        for i in dict.fromkeys(pieces):
            scene.change("assign_fabric", pattern_index=i, fabric_index=fabric, assign_option=0)
            if scene.query("get_fabric_for_pattern", pattern_index=i)["fabric_index"] != fabric:
                raise BridgeError(f"Fabric not applied to piece {i}")
        return {"pieces": pieces, "fabric": fabric}

    @tool(annotations=EDIT)
    def fabric_color(fabric: int, rgb: str, side: Literal["front", "back", "edge"] = "front") -> dict[str, object]:
        """Change a fabric's PBR base color with a six-digit sRGB hex value, e.g. #58616A."""
        scene.index("fabric", fabric)
        raw = rgb.removeprefix("#")
        if len(raw) != 6 or any(c not in "0123456789abcdefABCDEF" for c in raw):
            raise ValueError("Expected #RRGGBB")
        r, g, b = bytes.fromhex(raw)
        return scene.change("set_fabric_color", fabric_index=fabric, r=r, g=g, b=b,
                            material_face=["front", "back", "edge"].index(side))

    @tool(annotations=EDIT)
    def select_colorway(index: int) -> dict[str, object]:
        """Switch the active colorway by index."""
        scene.index("colorway", index)
        return scene.change("set_current_colorway", colorway_index=index)

    @tool(annotations=EDIT)
    def import_avatar(file: str, scale: float = 1.0, keep_position: bool = True,
                      replace_current: bool = False) -> dict[str, object]:
        """Replace the active avatar with a workspace OBJ (mm), AVT or AVAC. CLO may display an import dialog."""
        if not replace_current:
            raise ValueError("Confirm avatar replacement with replace_current")
        path = local_file(scene.root, file, (".obj", ".avt", ".avac"))
        ensure_file(path)
        if path.suffix.lower() == ".obj":
            scene.change("import_obj", file_path=path.as_posix(), object_type=0,
                         align_to_ground=not keep_position, scale=number(scale, .0001, 1000), timeout=120)
        else:
            scene.change("import_avatar", file_path=path.as_posix(), timeout=120)
        return scene.query("get_avatars")

    @tool(annotations=EDIT)
    def show_avatar(visible: bool) -> dict[str, object]:
        """Show or hide the avatar in the 3D view."""
        return scene.change("show_hide_avatar", show=visible)

    @tool(annotations=EDIT)
    def fit_map(mode: Literal["off", "stress", "strain"]) -> dict[str, object]:
        """Display CLO's stress or strain overlay, or return to regular shading."""
        return scene.change("set_fit_map", mode=mode)

    @tool(annotations=EDIT)
    def simulation_preset(preset: Literal["normal", "animation", "fitting", "fast"]) -> dict[str, object]:
        """Switch simulation quality. Fast requests GPU simulation."""
        i = ["normal", "animation", "fitting", "fast"].index(preset)
        return scene.change("set_simulation_quality", quality=i, simulation_mode=int(i == 3))

    @tool(annotations=EDIT)
    def simulate(steps: int = 50) -> dict[str, object]:
        """Drape the scene by a bounded number of steps. Returns observed bounds before and after the solve."""
        number(steps, 1, 2000)
        before = scene.query("get_cloth_bounds")
        result = scene.change("simulate", steps=steps, timeout=300)
        after = scene.query("get_cloth_bounds")
        if result.get("simulated") is False:
            raise BridgeError("Simulation returned failure")
        observed = bool(after.get("vertex_count")) and "min" in after and "max" in after
        return {"before": before, "after": after, "solve": result, "bounds_available": observed,
                "note": "Check the drape in 3D." if observed else "No cloth positions reported. Inspect the 3D view."}

    @tool(annotations=EDIT)
    def release_pins(remove_all: bool = False) -> dict[str, object]:
        """Remove all temporary pins. This affects the entire open garment."""
        if not remove_all:
            raise ValueError("Set remove_all to remove every pin in the project")
        return scene.change("remove_all_pins")

    @tool(annotations=EDIT)
    def sew_partial(piece_a: int, edge_a: int, start_a: float, end_a: float,
                    piece_b: int, edge_b: int, start_b: float, end_b: float,
                    same_direction: bool = False, ease_mm: float = 0, tolerance_mm: float = 2,
                    apply: bool = False) -> dict[str, object]:
        """Check or sew two outline intervals. Each interval uses increasing fractions from 0 to 1."""
        if (piece_a, edge_a) == (piece_b, edge_b):
            raise ValueError("Choose distinct edges")
        book = scene.book()
        sides, sizes = [], []
        for piece, edge, low, high, forward in (
            (piece_a, edge_a, start_a, end_a, True), (piece_b, edge_b, start_b, end_b, same_direction)
        ):
            if not 0 <= low < high <= 1:
                raise ValueError("Use 0 <= start < end <= 1")
            sizes.append(book.edge(piece, edge)["mm"] * (high - low))
            sides.append(dict(piece=piece, edge=edge, span=[low, high], forward=forward))
        comparison = seam_fit(*sizes, ease_mm, tolerance_mm)
        supported = "partial_seams" in scene.status()["capabilities"]
        result = dict(applied=False, supported=supported, comparison=comparison, sides=sides)
        if apply and supported and comparison["within_tolerance"]:
            result.update(scene.change("sew_partial", a=sides[0], b=sides[1]), applied=True)
        return result

    @tool(annotations=EDIT)
    def unfasten_buttons(release_all: bool = False) -> dict[str, object]:
        """Release every fastener while keeping heads and holes. Saves a checkpoint first."""
        if not release_all:
            raise ValueError("Use release_all to release all buttons in the garment")
        if "unfasten" not in scene.status()["capabilities"]:
            raise BridgeError("CLO does not expose UnfastenAllButtons through this connection")
        safety = scene.checkpoint("Before-unfastening")
        return {**safety, **scene.change("unfasten")}

    @tool(annotations=EDIT)
    def convert_button_trims(trim_style: int, make_heads: bool = True,
                             replace_trims: bool = False) -> dict[str, object]:
        """Replace one style of glued trims with CLO button heads or holes. Source trims are removed."""
        if not replace_trims or trim_style < 0:
            raise ValueError("Choose one non-negative trim style and confirm replace_trims")
        if "trim_buttons" not in scene.status()["capabilities"]:
            raise BridgeError("CLO does not expose ConvertTrimsToButtons through this connection")
        safety = scene.checkpoint("Before-trim-conversion")
        return {**safety, **scene.change("trim_buttons", style=trim_style, head=make_heads)}

    @tool(annotations=EDIT)
    def fasten_buttons(max_distance_mm: float = 25, create_holes: bool = False,
                       apply: bool = False) -> dict[str, object]:
        """Preview or apply CLO's native garment-wide fastening. Requires a compatible CLO API and bridge."""
        before = button_pairs(max_distance_mm)
        caps = scene.status()["capabilities"]
        if not apply or not before.get("supported", True):
            return {"applied": False, "preview": before}
        if "fasten_buttons" not in caps or (create_holes and "buttonholes" not in caps):
            raise BridgeError("This host has no compatible fastening API")
        safety = scene.checkpoint("Before-buttons")
        added = scene.change("make_buttonholes") if create_holes else None
        result = scene.change("fasten_buttons", distance=max_distance_mm)
        return {"applied": True, **safety, "holes": added, "result": result,
                "after": button_pairs(max_distance_mm)}
