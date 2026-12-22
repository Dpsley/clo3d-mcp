"""Small, deterministic pattern checks. Coordinates and lengths are millimeters."""

from math import dist, isfinite


def seam_fit(a: float, b: float, ease: float = 0, tolerance: float = 1) -> dict:
    if not all(map(isfinite, (a, b, ease, tolerance))):
        raise ValueError("Lengths must be finite")
    if min(a, b, a + ease) <= 0 or tolerance < 0:
        raise ValueError("Use positive lengths and a non-negative tolerance")
    gap = b - a - ease
    return {
        "reference_mm": round(a, 3),
        "other_mm": round(b, 3),
        "ease_mm": round(ease, 3),
        "residual_mm": round(gap, 3),
        "within_tolerance": abs(gap) <= tolerance + 1e-8,
    }


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _intersect(a, b, c, d):
    for axis in (0, 1):
        if max(a[axis], b[axis]) < min(c[axis], d[axis]):
            return False
        if max(c[axis], d[axis]) < min(a[axis], b[axis]):
            return False
    return (_cross(a, b, c) * _cross(a, b, d) <= 0
            and _cross(c, d, a) * _cross(c, d, b) <= 0)


def outline(points: list[list[float]]) -> dict:
    if not 3 <= len(points) <= 512:
        raise ValueError("Supply 3 to 512 unclosed outline vertices")
    if any(len(p) != 2 or not all(isfinite(x) and abs(x) <= 100000 for x in p)
           for p in points):
        raise ValueError("Expected finite [x, y] pairs within 100 meters of the origin")
    edges = list(zip(points, points[1:] + points[:1]))
    lengths = [dist(a, b) for a, b in edges]
    for i, (a, b) in enumerate(edges):
        if lengths[i] < 0.1:
            raise ValueError(f"Edge {i} is shorter than 0.1 mm. CLO closes the outline.")
        c = edges[i - 1][0]
        if _cross(c, a, b) == 0 and dist(c, b) < max(dist(c, a), dist(a, b)):
            raise ValueError(f"Backtracking at vertex {i}")
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            if _intersect(a, b, *edges[j]):
                raise ValueError(f"Edges {i} and {j} intersect")
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges) / 2
    if abs(area) < 1:
        raise ValueError("Pattern area must be at least one square millimeter")
    return {
        "winding": "clockwise" if area < 0 else "counterclockwise",
        "area_cm2": round(abs(area) / 100, 4),
        "perimeter_mm": round(sum(lengths), 3),
        "edges_mm": [round(x, 3) for x in lengths],
    }
