"""Cross sections at explicit heights. Keep the arms, torso and legs as separate contours."""

from bisect import bisect_left
from collections import defaultdict
from math import dist

from .edit import number, text
from .inspection import READ
from .mesh import Axis, Mesh, source


def perimeter(points):
    return sum(dist(a, b) for a, b in zip(points, points[1:]+points[:1]))


def hull(points):
    def chain(path):
        result = []
        for x, y in path:
            while len(result) > 1:
                (a, b), (u, v) = result[-2:]
                if (u-a)*(y-b) > (v-b)*(x-a):
                    break
                result.pop()
            result.append((x, y))
        return result[:-1]
    pts = sorted(set(points))
    return chain(pts)+chain(reversed(pts))


def contours(segments, min_tape_mm=5):
    graph = defaultdict(set)
    for a, b in segments:
        if a != b:
            graph[a].add(b)
            graph[b].add(a)
    results = []
    visited = set()
    for root in graph:
        if root in visited:
            continue
        queue = [root]
        comp = []
        while queue:
            p = queue.pop()
            if p in visited:
                continue
            comp.append(p)
            visited.add(p)
            queue.extend(graph[p]-visited)
        if len(comp) < 2:
            continue
        outer = hull(comp)
        tape = perimeter(outer)
        if tape < min_tape_mm:
            continue
        closed = len(outer) > 2 and all(len(graph[p]) == 2 for p in comp)
        traced = sum(dist(p, q) for p in comp for q in graph[p])/2
        x, y = zip(*comp)
        results.append(dict(closed=closed, tape_mm=round(tape, 2) if closed else None,
                            convex_hull_mm=round(tape, 2), surface_path_mm=round(traced, 2),
                            span_mm=[round(max(x)-min(x), 2), round(max(y)-min(y), 2)],
                            center_mm=[round((lo+hi)/2, 2) for lo, hi in
                                       [(min(x), max(x)), (min(y), max(y))]]))
    return sorted(results, key=lambda a: -a["convex_hull_mm"])


def sections(mesh, axis, heights, join_mm=.01, minimum=5):
    """Intersect triangles only at levels between their lowest and highest vertex."""
    if not 1 <= len(heights) <= 64:
        raise ValueError("Supply 1 to 64 heights")
    number(join_mm, .0001, 1)
    number(minimum, 0, 100000)
    for z in heights:
        number(z, -1e7, 1e7)
    levels = sorted(set(heights))
    horizontal = [k for k in range(3) if k != axis]
    segments = defaultdict(list)

    def cut(a, b, level):
        t = (level-a[axis])/(b[axis]-a[axis])
        return tuple(round((a[j]+t*(b[j]-a[j]))/join_mm)*join_mm for j in horizontal)

    tri = mesh.triangles
    vertices = mesh.vertices
    total = 0
    for i in range(0, len(tri), 3):
        a, b, c = sorted((vertices[tri[i]], vertices[tri[i+1]], vertices[tri[i+2]]),
                         key=lambda p: p[axis])
        if c[axis] <= levels[0] or a[axis] > levels[-1]:
            continue
        lo, hi = bisect_left(levels, a[axis]), bisect_left(levels, c[axis])
        for k in range(lo, hi):
            z = levels[k]
            first = cut(a, c, z)
            last = cut(a, b, z) if b[axis] > z else cut(b, c, z)
            if first != last:
                segments[z].append((first, last))
                total += 1
            if total > 1_000_000:
                raise ValueError("Too many section segments. Choose fewer heights.")
    return {h: contours(segments[h], minimum) for h in levels}


def measure(path, labels, scale=1, up="Y", floor=None, limit=5, join=.01, minimum=5):
    if not 1 <= len(labels) <= 64:
        raise ValueError("Supply 1 to 64 names and sample heights")
    number(limit, 1, 20)
    for name in labels:
        text(name)
    mesh = Mesh(path, scale, skip_stitches=True, sections=True)
    axis = "XYZ".index(up)
    origin = mesh.low[axis] if floor is None else number(floor, -1e7, 1e7)
    results = sections(mesh, axis, [v+origin for v in labels.values()], join, minimum)
    return dict(height_mm=round(mesh.high[axis]-mesh.low[axis], 2), floor_mm=round(origin, 4),
                up=up, plane_axes="XYZ".replace(up, ""), omitted_topstitch_triangles=mesh.omitted,
                sections={k: dict(height_mm=h, count=len(results[h+origin]), contours=results[h+origin][:limit])
                          for k, h in labels.items()},
                method="Contours sorted by hull length. Tape is the convex perimeter of a closed contour. "
                       "Open or branching contours have no tape reading. Check for joined arms or extra layers.")


def register(server, scene):
    @server.tool(annotations=READ)
    def measure_avatar(file: str, heights_mm: dict[str, float], up: Axis = "Y", units_to_mm: float = 1,
                       floor_mm: float | None = None, limit: int = 5, join_mm: float = .01,
                       min_contour_mm: float = 30) -> dict[str, object]:
        """Slice an OBJ at named heights above the mesh floor, e.g. {"waist": 1020}. Report each contour in mm."""
        return measure(source(scene.root, file), heights_mm, units_to_mm, up, floor_mm,
                       limit, join_mm, min_contour_mm)

    @server.tool(annotations=READ)
    def measure_profile(file: str, start_mm: float, end_mm: float, samples: int = 20, up: Axis = "Y",
                        units_to_mm: float = 1, floor_mm: float | None = None) -> dict[str, object]:
        """Sweep a range of heights and find narrow and wide closed contours. Inspect landmark heights manually."""
        number(samples, 2, 64)
        if start_mm >= end_mm:
            raise ValueError("End height must be greater than start height")
        heights = {str(i): start_mm+i*(end_mm-start_mm)/(samples-1) for i in range(samples)}
        data = measure(source(scene.root, file), heights, units_to_mm, up, floor_mm, limit=4)
        readings = []
        for row in data["sections"].values():
            main = next((p for p in row["contours"] if p["closed"]), None)
            readings.append(dict(height_mm=round(row["height_mm"], 2), contours=row["count"],
                                 tape_mm=main["tape_mm"] if main else None))
        valid = [row for row in readings if row["tape_mm"] is not None]
        return dict(samples=readings, narrowest=min(valid, key=lambda r: r["tape_mm"], default=None),
                    widest=max(valid, key=lambda r: r["tape_mm"], default=None),
                    method="Largest closed component at each height. Switching components can change readings.")

    @server.tool(annotations=READ)
    def compare_fit(avatar: str, garment: str, heights_mm: dict[str, float], up: Axis = "Y",
                    units_to_mm: float = 1, garment_offset_mm: float = 0, join_mm: float = .05) -> dict[str, object]:
        """Compare largest closed body and cloth contours at common heights. Positive offset raises the garment."""
        body = measure(source(scene.root, avatar), heights_mm, units_to_mm, up, join=join_mm)
        floor = body["floor_mm"] - number(garment_offset_mm, -100000, 100000)
        cloth = measure(source(scene.root, garment), heights_mm, units_to_mm, up, floor, join=join_mm)
        results = []
        for label, h in heights_mm.items():
            first, second = [data["sections"][label]["contours"] for data in (body, cloth)]
            a, b = [v[0]["tape_mm"] if v else None for v in (first, second)]
            gap = round(b-a, 2) if a and b else None
            results.append(dict(section=label, height_mm=h, body_mm=a, garment_mm=b, ease_mm=gap,
                                multiple_contours=len(first)>1 or len(second)>1))
        return {"results": results, "method": "Largest contour per mesh. Open cuts have no reading. "
                "Circumference alone cannot establish clearance or detect penetration."}
