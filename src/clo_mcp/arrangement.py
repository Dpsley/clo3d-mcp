"""Named arrangement points and bounded simulation in the current CLO session."""

from math import dist
from typing import Annotated, Literal

from pydantic import Field

from .edit import number
from .inspection import EDIT, READ
from .plan import Index, Model

Position = Annotated[int, Field(ge=0, le=100)]
Block = Literal["tshirt", "trousers", "skirt"]


class Mount(Model):
    piece: Index
    point: str | int
    x: Position | None = None
    y: Position | None = None
    offset: Position | None = None
    shape: Literal["Curved", "Flat"] | None = None
    orientation: int | None = Field(default=None, ge=0, le=360)


LAYOUTS = {
    "tshirt": {
        "front": ("Body_Front_Center_3", 50, 60, 65),
        "back": ("Body_Back_Center_3", 0, 60, 65),
        "left": ("Arm_Outside_1_L", 50, 71, 55),
        "right": ("Arm_Outside_1_R", 50, 71, 55),
        "rib": ("Neck_Collar", 50, 48, 54),
    },
    "trousers": {
        "frontA": ("Leg_Front_L", 75, 67, 85),
        "frontB": ("Leg_Front_R", 75, 67, 85),
        "backA": ("Leg_Back_R", 25, 67, 85),
        "backB": ("Leg_Back_L", 25, 67, 85),
        "waist": ("Body_Back_Waist", 0, 48, 75),
    },
    "skirt": {
        "front": ("Leg_Skirt_Front", None, None, 70),
        "back": ("Leg_Skirt_Back", None, None, 70),
        "waist": ("Body_Front_Waist", 75, 48, 75),
    },
}


def layout(block, pieces):
    expected = LAYOUTS[block]
    if set(expected) != set(pieces):
        raise ValueError("Provide the complete mapping for "+", ".join(expected))
    return [Mount(piece=pieces[key], point=point, x=x, y=y, offset=z,
                  shape="Flat" if block == "trousers" and key != "waist" else "Curved")
            for key, (point, x, y, z) in expected.items()]


def points(scene):
    rows = scene.query("get_arrangement_list")["arrangements"]
    return [dict(point=row["ArrangementName"], index=int(row.get("ArrangementIndex", n)),
                 x=int(row.get("ArrangementOffsetX", 50)), y=int(row.get("ArrangementOffsetY", 50)),
                 offset=int(row.get("ArrangementOffsetZ", 50)), shape=row.get("ArrangementType", "Curved"),
                 orientation=int(row.get("ArrangementOrientation", 180))) for n, row in enumerate(rows)]


def resolve(items, rows, count):
    if not 1 <= len(items) <= 128 or len({v.piece for v in items}) != len(items):
        raise ValueError("Use one placement per piece, up to 128 pieces")
    instructions = []
    for item in items:
        number(item.piece, 0, count-1)
        if isinstance(item.point, int):
            hits = [r for r in rows if r["index"] == item.point]
        else:
            hits = [r for r in rows if r["point"].casefold() == item.point.casefold()]
        if len(hits) != 1:
            raise ValueError(f"No unique match for {item.point}. Check arrangement_points on the active avatar.")
        args = item.model_dump(exclude_none=True, exclude={"point"})
        instructions.append({**hits[0], **args})
    return instructions


def arrange(scene, items, apply, checkpoint):
    count = scene.query("get_project_info")["pattern_count"]
    instructions = resolve(items, points(scene), count)
    result = dict(applied=False, placements=instructions, completed=[])
    if not apply:
        return result
    if checkpoint:
        result.update(scene.checkpoint("Before-placement"))
    try:
        for i in instructions:
            response = scene.change("place_pattern", pattern_index=i["piece"], arrangement_index=i["index"],
                                    position_x=i["x"], position_y=i["y"], offset=i["offset"],
                                    shape_style=i["shape"], orientation=i["orientation"])
            actual = response.get("arrangement")
            if not actual:
                actual = scene.query("get_pattern_state", pattern_index=i["piece"])["arrangement"]
            if actual["ArrangementName"] != i["point"]:
                raise RuntimeError(f"Placement readback differs on piece {i['piece']}")
            result["completed"].append(i["piece"])
        result["applied"] = True
    except Exception as exc:
        result["error"] = str(exc)
    return result


def movement(before, after):
    if not before.get("vertex_count") or not after.get("vertex_count"):
        return None
    if before["vertex_count"] != after["vertex_count"] or before.get("source") != after.get("source"):
        return None
    return max(dist(before[k], after[k]) for k in ("min", "max"))


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def arrangement_points(search: str = "") -> dict[str, object]:
        """Find available avatar placement points by partial name and return their actual defaults."""
        rows = [r for r in points(scene) if search.casefold() in r["point"].casefold()]
        return {"points": rows, "count": len(rows)}

    @tool(annotations=READ)
    def capture_placement(pieces: list[int]) -> dict[str, object]:
        """Record current named placements for later use with arrange_batch. Excludes free 3D moves."""
        if not 1 <= len(pieces) <= 128 or len(set(pieces)) != len(pieces):
            raise ValueError("Choose distinct pieces")
        valid = {row["point"] for row in points(scene)}
        count = scene.query("get_project_info")["pattern_count"]
        placements, missing = [], []
        for i in pieces:
            number(i, 0, count-1)
            row = scene.query("get_pattern_state", pattern_index=i)["arrangement"]
            if row["ArrangementName"] not in valid:
                missing.append(i)
                continue
            placements.append(Mount(piece=i, point=row["ArrangementName"], x=int(row["ArrangementOffsetX"]),
                                    y=int(row["ArrangementOffsetY"]), offset=int(row["ArrangementOffsetZ"]),
                                    orientation=int(row["ArrangementOrientation"]),
                                    shape=row["ArrangementType"]).model_dump())
        return {"placements": placements, "unassigned": missing}

    if scene.read_only:
        return

    @tool(annotations=EDIT)
    def arrange_batch(placements: list[Mount], apply: bool = False, checkpoint: bool = True) -> dict[str, object]:
        """Resolve names or IDs on the current avatar. Reject the entire placement list if any point is missing."""
        return arrange(scene, placements, apply, checkpoint)

    @tool(annotations=EDIT)
    def arrange_block(block: Block, pieces: dict[str, int], apply: bool = False,
                      checkpoint: bool = True) -> dict[str, object]:
        """Place a drafted tee, skirt or trousers using the created mapping. Check the preview against your avatar."""
        return arrange(scene, layout(block, pieces), apply, checkpoint)

    @tool(annotations=EDIT)
    def reset_arrangement(confirm: bool = False) -> dict[str, object]:
        """Checkpoint the current drape before restoring CLO's arrangement for all panels."""
        if not confirm:
            raise ValueError("Set confirm to reset all cloth positions")
        saved = scene.checkpoint("Before-reset")
        return {**saved, "result": scene.change("reset_arrangement")}

    @tool(annotations=EDIT)
    def settle(steps_per_pass: int = 25, max_passes: int = 8, movement_mm: float = 1.5,
               consecutive: int = 2, mesh_fallback: bool = False) -> dict[str, object]:
        """Simulate until outer bounds stabilize. Set mesh_fallback=true to allow a temporary OBJ per pass on older hosts."""
        number(steps_per_pass, 1, 200)
        number(max_passes, 1, 30)
        number(consecutive, 1, max_passes)
        number(movement_mm, .001, 100)
        if steps_per_pass*max_passes > 2000:
            raise ValueError("Maximum simulation budget is 2000 steps")
        before = scene.bounds(mesh_fallback)
        history, stable = [], 0
        for i in range(max_passes):
            result = scene.change("simulate", steps=steps_per_pass, timeout=300)
            if result.get("simulated") is False:
                raise RuntimeError(f"CLO stopped on pass {i+1}")
            after = scene.bounds(mesh_fallback)
            delta = movement(before, after)
            history.append(dict(steps=(i+1)*steps_per_pass, vertices=after.get("vertex_count", 0),
                                bounds_change_mm=round(delta, 4) if delta is not None else None))
            stable = stable+1 if delta is not None and delta <= movement_mm else 0
            before = after
            if stable >= consecutive or not after.get("vertex_count"):
                break
        return dict(passes=history, final_bounds=before, bounds_stable=stable >= consecutive,
                    note="Inspect seams, folds and intersections in the final views.")
