"""Portable pattern drafts. The same cut can be checked offline or sewn in CLO."""

from math import dist
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .edit import create, number, sew, text, vertices
from .geometry import outline, seam_fit
from .inspection import EDIT, READ, WRITE
from .session import local_file
from .transport import BridgeError

Key = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,47}$")]
Index = Annotated[int, Field(ge=0, le=99999)]
Points = Annotated[list[list[float]], Field(min_length=2, max_length=512)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Guide(Model):
    points: Points
    closed: bool = False


class Panel(Model):
    key: Key
    points: Points
    name: str | None = None
    internal: list[Guide] = Field(default_factory=list, max_length=64)
    fabric: Index | None = None
    particle_mm: float = Field(default=15, ge=2, le=100)
    layer: int = Field(default=0, ge=-10, le=10)
    grain_deg: float = Field(default=0, ge=-360, le=360)


class End(Model):
    piece: Key
    edge: Index
    inner: Index | None = None

    def address(self, lookup):
        if self.piece not in lookup:
            raise ValueError(f"No panel with key {self.piece}")
        return lookup[self.piece], self.edge, self.inner


class Join(Model):
    a: End
    b: End
    same_direction: bool = False
    ease_mm: float = 0
    tolerance_mm: float = Field(default=2, ge=0, le=100)


class Plan(Model):
    version: Literal[1] = 1
    panels: list[Panel] = Field(min_length=1, max_length=128)
    seams: list[Join] = Field(default_factory=list, max_length=768)

    def portable(self):
        return {"version": 1, **self.model_dump(exclude_defaults=True, mode="json")}


def split_lines(points, closed=True):
    """Collapse curve controls into a single addressable CLO line."""
    checked = vertices(points, closed)
    line = [checked[0]]
    lines = []
    for p in checked[1:] + (checked[:1] if closed else []):
        line.append(p)
        if p[2] == 0:
            lines.append(line)
            line = [p]
    return lines


def _routes(seams, lookup):
    seen = set()
    for i, join in enumerate(seams):
        a, b = join.a.address(lookup), join.b.address(lookup)
        if a == b:
            raise ValueError(f"Seam {i} would sew an edge to itself")
        key = frozenset((a, b))
        if key in seen:
            raise ValueError(f"Seam {i} duplicates another pair")
        seen.add(key)
        yield i, join, a, b


def preview(plan: Plan):
    lookup = {}
    edges = {}
    pieces = []
    total = sum(len(p.points) + sum(len(g.points) for g in p.internal) for p in plan.panels)
    if total > 16000:
        raise ValueError("A single draft can have at most 16,000 points")
    for p in plan.panels:
        if p.key in lookup:
            raise ValueError("Duplicate panel key " + p.key)
        lookup[p.key] = p.key
        text(p.name if p.name is not None else p.key)
        lines = split_lines(p.points)
        for k, line in enumerate(lines):
            edges[p.key, k, None] = line
        for n, guide in enumerate(p.internal):
            for k, line in enumerate(split_lines(guide.points, guide.closed)):
                edges[p.key, k, n] = line
        area = outline([v[:2] for v in p.points])
        pieces.append(dict(key=p.key, edges=len(lines), internal=len(p.internal),
                           area_cm2=area["area_cm2"], winding=area["winding"],
                           control_polygon=any(len(line) > 2 for line in lines)))
    checks, deferred, failed = [], [], []
    for i, j, a, b in _routes(plan.seams, lookup):
        for addr in [a, b]:
            if addr not in edges:
                raise ValueError(f"Seam {i} references a missing edge {addr}")
        if any(len(edges[ref]) > 2 for ref in [a, b]):
            deferred.append(i)
            continue
        fit = seam_fit(*(dist(edges[ref][0][:2], edges[ref][-1][:2]) for ref in (a, b)),
                       j.ease_mm, j.tolerance_mm)
        checks.append({"seam": i, **fit})
        if not fit["within_tolerance"]:
            failed.append(i)
    return dict(ready=not failed, panels=pieces, seams=len(plan.seams), checks=checks,
                check_in_clo=deferred, mismatches=failed)


def _live_checks(book, seams, lookup):
    checks = []
    existing = set()
    for group in book.seams:
        for pair in group["pairs"]:
            if all(len(side.get("spans", [])) == 1 for side in pair.values()):
                existing.add(frozenset((side["piece"], side["spans"][0]["edge"], side["inner"])
                                       for side in pair.values()))
    for i, j, a, b in _routes(seams, lookup):
        if frozenset((a, b)) in existing:
            raise ValueError(f"Seam {i} already connects those two edges")
        rows = book.edge(*a), book.edge(*b)
        if any(r["approximate"] for r in rows):
            raise ValueError(f"Cannot confirm arc length for seam {i}")
        fit = seam_fit(rows[0]["mm"], rows[1]["mm"], j.ease_mm, j.tolerance_mm)
        checks.append({"seam": i, **fit})
    return checks


def verify_joins(book, seams, lookup):
    """Match requested pairs to the observed line spans, allowing for CLO reordering."""
    indexed = {}
    for group in book.seams:
        for pair in group["pairs"]:
            keys = []
            for side in (pair["a"], pair["b"]):
                if len(side.get("spans", [])) != 1:
                    break
                addr = (side["piece"], side["spans"][0]["edge"], side["inner"])
                if abs(book.edge(*addr)["mm"] - side["mm"]) > .05:
                    break
                keys.append(addr)
            if len(keys) == 2:
                indexed.setdefault(frozenset(keys), []).append((keys, group["seam"], pair))
    issues, matched, residuals = [], [], []
    for i, j, a, b in _routes(seams, lookup):
        hits = indexed.get(frozenset((a, b)), [])
        if len(hits) != 1:
            issues.append(dict(seam=i, problem="missing or partial" if not hits else "duplicate"))
            continue
        keys, group, pair = hits[0]
        u, v = (pair["a"], pair["b"]) if keys[0] == a else (pair["b"], pair["a"])
        fit = seam_fit(u["mm"], v["mm"], j.ease_mm, j.tolerance_mm)
        residuals.append(abs(fit["residual_mm"]))
        if (u["forward"] == v["forward"]) != j.same_direction:
            issues.append(dict(seam=i, group=group, problem="direction"))
        elif not fit["within_tolerance"]:
            issues.append(dict(seam=i, group=group, problem="length", **fit))
        else:
            matched.append(group)
    return dict(verified=not issues, matched=len(matched), expected=len(seams), issues=issues,
                max_residual_mm=max(residuals, default=0))


def _stitch(scene, book, seams, lookup, result):
    checks = _live_checks(book, seams, lookup)
    issues = [v for v in checks if not v["within_tolerance"]]
    if issues:
        result.update(mismatches=issues)
        raise ValueError("Live seam lengths outside tolerance. No seams were added.")
    for i, j, a, b in _routes(seams, lookup):
        result["stage"] = f"sew {i}"
        sew(scene, a, b, j.same_direction, j.ease_mm, j.tolerance_mm, book=book)
        result["sewn"].append(i)
    if seams:
        result["stage"] = "verify seams"
        current = scene.book()
        if len(current.seams) != len(book.seams) + len(seams):
            raise BridgeError("Unexpected final seam count. Inspect the document.")
        result["verification"] = verify_joins(current, seams, lookup)
        if not result["verification"]["verified"]:
            raise BridgeError("CLO reported a different seam arrangement. Check verification before continuing.")
    result.update(stage="done", applied=True)


def apply_plan(scene, plan: Plan, checkpoint=True):
    scene.writable()
    report = preview(plan)
    if not report["ready"]:
        return dict(applied=False, stage="preflight", preview=report)
    info = scene.query("get_project_info")
    start = info["pattern_count"]
    for p in plan.panels:
        if p.fabric is not None and p.fabric >= info["fabric_count"]:
            raise ValueError(f"Fabric {p.fabric} for {p.key} does not exist")
    result = dict(applied=False, created={}, sewn=[], initial_count=start)
    if checkpoint:
        result.update(scene.checkpoint("Before-cut"))
    try:
        for n, p in enumerate(plan.panels):
            result["stage"] = "cut " + p.key
            i = create(scene, p.name or p.key, p.points, p.fabric, p.particle_mm, expected=start+n)
            result["created"][p.key] = i
            if p.layer or p.grain_deg:
                scene.change("set_pattern_state", pattern_index=i, layer=p.layer, grain_degrees=p.grain_deg)
            for k, g in enumerate(p.internal):
                result["stage"] = f"guide {k} on {p.key}"
                scene.change("add_internal_shape", pattern_index=i,
                             points=vertices(g.points, g.closed), closed=g.closed)
        result["stage"] = "verify panels"
        book = scene.book()
        if len(book.pieces) != start + len(plan.panels):
            raise BridgeError("Unexpected pattern count")
        for p in plan.panels:
            i = result["created"][p.key]
            row = book.piece(i)
            if row["name"] != (p.name or p.key) or len(row["internal"]) != len(p.internal):
                raise BridgeError(f"Check the name or internal lines on {p.key}")
            shapes = [(row, split_lines(p.points))]
            shapes += [(r, split_lines(g.points, g.closed)) for r, g in zip(row["internal"], p.internal)]
            for shape, lines in shapes:
                if len(shape["edges"]) != len(lines):
                    raise BridgeError(f"Line count changed on {p.key}")
                for edge, line in zip(shape["edges"], lines):
                    if any(dist(edge["points"][k], line[k][:2]) > .1 for k in (0, -1)):
                        raise BridgeError(f"Line coordinates or ordering changed on {p.key}")
            if p.fabric is not None:
                actual = scene.query("get_fabric_for_pattern", pattern_index=i)["fabric_index"]
                if actual != p.fabric:
                    raise BridgeError(f"Unexpected fabric on {p.key}")
        _stitch(scene, book, plan.seams, result["created"], result)
    except Exception as error:
        result.update(error=str(error), recovery="Inspect list_patterns and inspect_seams before retrying.")
    return result


def transform(plan, width, height, mirror, keys):
    number(width, .25, 4)
    number(height, .25, 4)
    selected = set(keys) if keys is not None else {p.key for p in plan.panels}
    if not selected or selected - {p.key for p in plan.panels}:
        raise ValueError("Choose one or more valid panel keys")
    copy = plan.model_copy(deep=True)
    for panel in copy.panels:
        if panel.key not in selected:
            continue
        x, y = zip(*(v[:2] for v in panel.points))
        cx, cy = (max(x) + min(x)) / 2, (max(y) + min(y)) / 2
        for shape in [panel, *panel.internal]:
            for p in shape.points:
                p[0] = round(cx + (p[0] - cx) * (-width if mirror else width), 5)
                p[1] = round(cy + (p[1] - cy) * height, 5)
        if mirror:
            panel.grain_deg = -panel.grain_deg
    return copy


def _points(shape, closed):
    mapping = {"Straight": 0, "Polyline": 2, "Bezier Curve": 3}
    points = []
    for edge in shape["edges"]:
        for xy, kind in zip(edge["points"][:-1], edge["types"][:-1]):
            if kind not in mapping:
                raise ValueError(f"Unsupported CLO point type {kind}")
            points.append(xy + ([mapping[kind]] if mapping[kind] else []))
    if not closed:
        points.append(shape["edges"][-1]["points"][-1])
    return points


def extract(book, pieces):
    selected = pieces if pieces is not None else list(range(len(book.pieces)))
    if not selected or len(selected) != len(set(selected)):
        raise ValueError("Choose distinct, non-empty pieces")
    keys = {i: f"p{i}" for i in selected}
    panels, joins, skipped = [], [], []
    for i in selected:
        p = book.piece(i)
        guides = [Guide(points=_points(inner, inner["closed"]), closed=inner["closed"])
                  for inner in p["internal"] if inner["edges"]]
        if len(guides) != len(p["internal"]):
            raise ValueError(f"Piece {i} contains an empty internal shape")
        panels.append(Panel(key=keys[i], name=p["name"] or keys[i], points=_points(p, True),
                            internal=guides, grain_deg=p["grain_deg"] or 0))
    for group in book.seams:
        for pair in group["pairs"]:
            a, b = pair["a"], pair["b"]
            ends = []
            for side in (a, b):
                if side.get("piece") not in keys or len(side.get("spans", [])) != 1:
                    break
                edge = side["spans"][0]["edge"]
                actual = book.edge(side["piece"], edge, side["inner"])["mm"]
                if abs(actual - side["mm"]) > .05:
                    break
                ends.append(End(piece=keys[side["piece"]], edge=edge, inner=side["inner"]))
            if len(ends) != 2 or group["turned"]:
                skipped.append(group["seam"])
                continue
            joins.append(Join(a=ends[0], b=ends[1], same_direction=a["forward"] == b["forward"],
                              ease_mm=round(b["mm"] - a["mm"], 3)))
    plan = Plan(panels=panels, seams=joins)
    return dict(plan=plan.portable(), skipped_seams=sorted(set(skipped)), preview=preview(plan),
                scope="2D shapes and entire edge pairs. Ease is inferred. No hardware, fabric, folds or 3D state.")


def register(server, scene):
    @server.tool(annotations=READ)
    def preview_plan(plan: Plan) -> dict[str, object]:
        """Check a draft offline. Curved seams need a second check in CLO before sewing."""
        return preview(plan)

    @server.tool(annotations=READ)
    def resize_plan(plan: Plan, width_factor: float = 1, height_factor: float = 1,
                    mirror: bool = False, keys: list[str] | None = None) -> dict[str, object]:
        """Scale selected panels about their centers including all guides. Preserve indices and recheck ease."""
        copy = transform(plan, width_factor, height_factor, mirror, keys)
        return {"plan": copy.portable(), "preview": preview(copy)}

    @server.tool(annotations=READ)
    def trace_plan(pieces: list[int] | None = None) -> dict[str, object]:
        """Recover an editable draft from live geometry. Lists skipped partial, turned and external seams."""
        return extract(scene.book(), pieces)

    @server.tool(annotations=READ)
    def verify_plan(plan: Plan, pieces: dict[str, int]) -> dict[str, object]:
        """Match planned seams to actual groups. Detect missing, duplicated, reversed or out-of-tolerance pairs."""
        preview(plan)
        if len(set(pieces.values())) != len(pieces) or set(pieces) != {p.key for p in plan.panels}:
            raise ValueError("Map each panel key to a distinct piece from apply_plan.created")
        book = scene.book()
        for i in pieces.values():
            book.piece(i)
        return verify_joins(book, plan.seams, pieces)

    @server.tool(annotations=READ)
    def load_plan(file: str) -> dict[str, object]:
        """Read a draft under the workspace and check its panel keys, line indices, shapes and seam lengths."""
        path = local_file(scene.root, file, (".json",))
        if path.stat().st_size > 2_000_000:
            raise ValueError("Draft exceeds 2 MB")
        plan = Plan.model_validate_json(path.read_bytes())
        return {"plan": plan.portable(), "preview": preview(plan)}

    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def save_plan(plan: Plan, label: str = "cut") -> dict[str, object]:
        """Save a reusable draft as JSON in a new workspace folder. Includes the checks in the response."""
        report = preview(plan)
        path = scene.output("plans", label, ".json")
        path.write_text(plan.model_dump_json(exclude_defaults=True, indent=2) + "\n", encoding="utf-8")
        return {"preview": report, **scene.manifest(path.parent)}

    @server.tool(name="apply_plan", annotations=EDIT)
    def cut(plan: Plan, apply: bool = False, checkpoint: bool = True) -> dict[str, object]:
        """Append panels with guides, verify CLO lengths, then sew. Defaults to preview. Save As precedes cutting."""
        if not apply:
            return dict(applied=False, preview=preview(plan))
        return apply_plan(scene, plan, checkpoint)

    @server.tool(annotations=EDIT)
    def sew_batch(pieces: dict[str, int], seams: list[Join], apply: bool = False,
                  checkpoint: bool = True) -> dict[str, object]:
        """Map keys to live piece indices. Check the entire seam sequence before making the first stitch."""
        if not 1 <= len(seams) <= 768 or len(set(pieces.values())) != len(pieces):
            raise ValueError("Supply 1 to 768 seam pairs and distinct piece indices")
        book = scene.book()
        checks = _live_checks(book, seams, pieces)
        result = dict(applied=False, checks=checks, sewn=[])
        if not apply or any(not v["within_tolerance"] for v in checks):
            return result
        if checkpoint:
            result.update(scene.checkpoint("Before-sewing"))
        try:
            _stitch(scene, book, seams, pieces, result)
        except Exception as error:
            result.update(error=str(error), recovery="Inspect the current seam list before retrying.")
        return result
