"""Directional, rectangular markers. Use one roll per fabric and one cut per piece."""

from collections import defaultdict
from math import ceil, dist

from pydantic import Field

from .edit import number
from .inspection import EDIT, READ
from .plan import Model, Plan, preview, split_lines


class Roll(Model):
    width_mm: float = Field(default=1500, ge=40, le=12000)
    margin_mm: float = Field(default=10, ge=0, le=500)
    gap_mm: float = Field(default=8, ge=0, le=300)
    repeat_x_mm: float = Field(default=0, ge=0, le=2000)
    repeat_y_mm: float = Field(default=0, ge=0, le=2000)


def bounds(pts):
    x, y = zip(*(p[:2] for p in pts))
    return (min(x), min(y), max(x), max(y))


def flatten(line, n=32):
    if len(line) != 4 or any(p[2] != 3 for p in line[1:3]):
        return [v[:2] for v in line]
    a, b, c, d = line
    return [[(1-t)**3*a[i]+3*t*(1-t)**2*b[i]+3*t*t*(1-t)*c[i]+t**3*d[i]
             for i in (0, 1)] for t in (j/n for j in range(n+1))]


def area(points):
    pairs = zip(points, points[1:] + points[:1])
    return abs(sum(a[0]*b[1] - a[1]*b[0] for a, b in pairs)*.5)


def rect(key, points, outline):
    x, y, u, v = bounds(points)
    if u-x < .01 or v-y < .01:
        raise ValueError(f"Empty panel {key}")
    return dict(piece=key, width_mm=u-x, height_mm=v-y, x=x, y=y, area=area(outline))


def _grid(value, base, repeat):
    if repeat <= 0:
        return value
    return base + repeat*ceil((value-base)/repeat-1e-10)


def _place(rows, roll):
    margin, gap = roll.margin_mm, roll.gap_mm
    filled = []
    top = margin
    for row in rows:
        w, h = row["width_mm"], row["height_mm"]
        # The next left edge either touches the selvage margin or clears an existing box.
        candidates = sorted({margin, *(p["x_mm"]+p["width_mm"]+gap for p in filled)})
        choices = []
        for origin in candidates:
            x = _grid(origin, margin, roll.repeat_x_mm)
            if x+w > roll.width_mm-margin+1e-6:
                continue
            y = margin
            obstacles = sorted((p["y_mm"], p["y_mm"]+p["height_mm"]) for p in filled
                               if p["x_mm"] < x+w+gap-1e-6 and x < p["x_mm"]+p["width_mm"]+gap-1e-6)
            for low, high in obstacles:
                if y+h+gap <= low+1e-6:
                    break
                y = _grid(max(y, high+gap), margin, roll.repeat_y_mm)
            choices.append((max(top, y+h), y, x))
        if not choices:
            raise ValueError(f"{row['piece']} is too wide for the usable roll")
        top, y, x = min(choices)
        filled.append(dict(piece=row["piece"], x_mm=x, y_mm=y, width_mm=w, height_mm=h,
                           dx_mm=x-row["x"], dy_mm=y-row["y"]))
    return top+margin, filled


def pack(rows, roll):
    if not 1 <= len(rows) <= 128:
        raise ValueError("A marker needs 1 to 128 panels")
    trials = []
    for order in ("height_mm", "width_mm", "area"):
        trials.append(_place(sorted(rows, key=lambda a: -a[order]), roll))
    length, arranged = min(trials, key=lambda q: q[0])
    cut = sum(r["area"] for r in rows)
    return dict(width_mm=roll.width_mm, length_mm=round(length, 3), purchase_m=ceil(length)/1000,
                cut_area_m2=round(cut/1e6, 5), estimated_use_pct=round(100*cut/(length*roll.width_mm), 2),
                placements=[{k: round(v, 5) if isinstance(v, float) else v for k, v in p.items()} for p in arranged])


def nested(plan, roll):
    preview(plan)
    copy = plan.model_copy(deep=True)
    by_key = {p.key: p for p in copy.panels}
    fabrics = defaultdict(list)
    for panel in plan.panels:
        shape = [v for line in split_lines(panel.points) for v in flatten(line)[:-1]]
        fabrics[panel.fabric].append(rect(panel.key, panel.points, shape))
    results = []
    offset = 0
    for fabric, items in fabrics.items():
        marker = pack(items, roll)
        results.append(dict(fabric=fabric, origin_x_mm=offset, **marker))
        for pos in marker["placements"]:
            p = by_key[pos["piece"]]
            for shape in [p, *p.internal]:
                for v in shape.points:
                    v[0] = round(v[0]+pos["dx_mm"]+offset, 5)
                    v[1] = round(v[1]+pos["dy_mm"], 5)
        offset += roll.width_mm + 80
    return {"plan": copy.portable(), "rolls": results, "preview": preview(copy),
            "method": "Fixed orientation. Rectangles enclose control points. Repeats snap lower left corners. "
                      "Areas are estimates and exclude allowances, end losses and shrinkage."}


def _book_rows(book, selected):
    if not selected or len(selected) != len(set(selected)):
        raise ValueError("Select distinct pieces")
    rows = []
    for i in selected:
        p = book.piece(i)
        raw, surface = [], []
        for edge in p["edges"]:
            raw.extend(edge["points"])
            kind = [3 if t == "Bezier Curve" else 0 for t in edge["types"]]
            surface += flatten([[*v, k] for v, k in zip(edge["points"], kind)])[:-1]
        rows.append(rect(i, raw, surface))
    return rows


def register(server, scene):
    @server.tool(annotations=READ)
    def nest_plan(plan: Plan, roll: Roll | None = None) -> dict[str, object]:
        """Fit a draft to rolls without rotating panels. Set margins, cutting gap and horizontal or vertical repeats."""
        return nested(plan, roll or Roll())

    @server.tool(annotations=READ)
    def cut_list(pieces: list[int] | None = None, roll: Roll | None = None,
                 price_per_meter: float | None = None) -> dict[str, object]:
        """Estimate live cloth usage by fabric. Includes linear meters, cut areas, placements and optional cost."""
        if price_per_meter is not None:
            number(price_per_meter, 0, 1_000_000)
        book = scene.book()
        selected = list(range(len(book.pieces))) if pieces is None else pieces
        rows = _book_rows(book, selected)
        groups = defaultdict(list)
        for row in rows:
            i = row["piece"]
            f = scene.query("get_fabric_for_pattern", pattern_index=i)["fabric_index"]
            groups[f].append(row)
        markers = [dict(fabric=f, **pack(data, roll or Roll())) for f, data in groups.items()]
        meters = sum(m["purchase_m"] for m in markers)
        return {"rolls": markers, "total_m": round(meters, 3),
                "estimated_cost": round(meters*price_per_meter, 2) if price_per_meter is not None else None,
                "method": "One cut per live piece. Fixed orientation, rectangular bounds. Check nap and allowances."}

    if scene.read_only:
        return

    @server.tool(annotations=EDIT)
    def arrange_2d(pieces: list[int], roll: Roll | None = None, origin_x_mm: float = 0,
                   origin_y_mm: float = 0, apply: bool = False, checkpoint: bool = True) -> dict[str, object]:
        """Arrange selected pieces on one strip in 2D only. Preview translations first. Unselected panels stay put."""
        book = scene.book()
        result = pack(_book_rows(book, pieces), roll or Roll())
        result.update(applied=False, moved=[])
        for p in result["placements"]:
            p["dx_mm"] = number(p["dx_mm"]+origin_x_mm, -10000, 10000)
            p["dy_mm"] = number(p["dy_mm"]+origin_y_mm, -10000, 10000)
            p["x_mm"] += origin_x_mm
            p["y_mm"] += origin_y_mm
        if not apply:
            return result
        if checkpoint:
            result.update(scene.checkpoint("Before-layout"))
        try:
            for p in result["placements"]:
                scene.change("move_pattern_2d", pattern_index=p["piece"], dx=p["dx_mm"], dy=p["dy_mm"])
                result["moved"].append(p["piece"])
            actual = _book_rows(scene.book(), result["moved"])
            for p, r in zip(result["placements"], actual):
                if dist([p["x_mm"], p["y_mm"]], [r["x"], r["y"]]) > .1:
                    raise ValueError(f"Unexpected position for piece {p['piece']}")
            result["applied"] = True
        except Exception as exc:
            result["error"] = str(exc)
        return result
