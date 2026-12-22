"""Seam coverage, connectivity and open-edge matching for a single scene capture."""

from collections import defaultdict

from .edit import number
from .geometry import seam_fit
from .inspection import READ


def uncovered(length, intervals, threshold=.05):
    cursor, gaps, overlaps = 0., [], []
    for lo, hi in sorted(intervals):
        if lo > cursor+threshold:
            gaps.append((round(cursor, 3), round(lo, 3)))
        if min(hi, cursor) > lo+threshold:
            overlaps.append((round(lo, 3), round(min(hi, cursor), 3)))
        cursor = max(hi, cursor)
    if length > cursor+threshold:
        gaps.append((round(cursor, 3), round(length, 3)))
    return gaps, overlaps


def coverage(book):
    intervals = defaultdict(list)
    graph = {p["piece"]: set() for p in book.pieces}
    unresolved = set()
    for group in book.seams:
        for pair in group["pairs"]:
            a, b = pair["a"], pair["b"]
            if not all(side.get("spans") for side in (a, b)):
                unresolved.add(group["seam"])
                continue
            i, j = a["piece"], b["piece"]
            graph[i].add(j)
            graph[j].add(i)
            for side in (a, b):
                for span in side["spans"]:
                    ref = side["piece"], span["edge"], side.get("inner")
                    intervals[ref].append((span["from_mm"], span["to_mm"]))
    return graph, intervals, sorted(unresolved)


def assembly(book, threshold=.05):
    graph, intervals, unresolved = coverage(book)
    components, seen = [], set()
    for i in graph:
        if i in seen:
            continue
        queue, group = [i], []
        while queue:
            node = queue.pop()
            if node in seen:
                continue
            group.append(node)
            seen.add(node)
            queue.extend(graph[node]-seen)
        components.append(sorted(group))
    gaps, overlaps = [], []
    for piece in book.pieces:
        for edge in piece["edges"]:
            key = (piece["piece"], edge["edge"], None)
            missing, duplicate = uncovered(edge["mm"], intervals[key], threshold)
            for items, out in [(missing, gaps), (duplicate, overlaps)]:
                for a, b in items:
                    out.append(dict(piece=key[0], edge=key[1], from_mm=a, to_mm=b,
                                    length_mm=round(b-a, 3), full_edge=not intervals[key]))
    return dict(components=components, isolated=[i for i in graph if not (graph[i]-{i})],
                unsewn=gaps, overlapping=overlaps, unresolved_groups=unresolved)


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def inspect_assembly(minimum_mm: float = .1, limit: int = 50) -> dict[str, object]:
        """Find disconnected pieces, multiple stitches on the same span and unsewn edges. Open hems are normal."""
        number(limit, 1, 200)
        report = assembly(scene.book(), number(minimum_mm, .005, 100))
        for key in ("unsewn", "overlapping"):
            rows = report[key]
            report[key+"_count"] = len(rows)
            report[key] = sorted(rows, key=lambda a: -a["length_mm"])[:limit]
        return report

    @tool(annotations=READ)
    def open_edges(piece: int, minimum_mm: float = .1) -> dict[str, object]:
        """Locate full or partial openings on one piece and measure each free span from its line start."""
        book = scene.book()
        book.piece(piece)
        report = assembly(book, number(minimum_mm, .005, 1000))
        rows = [r for r in report["unsewn"] if r["piece"] == piece]
        return dict(openings=rows, total_mm=round(sum(r["length_mm"] for r in rows), 3),
                    unresolved_groups=report["unresolved_groups"])

    @tool(annotations=READ)
    def find_seam_candidates(piece: int, edge: int, ease_mm: float = 0, tolerance_mm: float = 3,
                             include_same_piece: bool = False, limit: int = 15) -> dict[str, object]:
        """Rank unsewn outline edges by length after ease. Confirm orientation and intent before sewing."""
        number(limit, 1, 100)
        book = scene.book()
        source = book.edge(piece, edge)
        seam_fit(source["mm"], source["mm"], ease_mm, tolerance_mm)
        _, intervals, unresolved = coverage(book)
        matches = []
        for p in book.pieces:
            if not include_same_piece and p["piece"] == piece:
                continue
            for line in p["edges"]:
                addr = p["piece"], line["edge"], None
                if addr in intervals or addr == (piece, edge, None):
                    continue
                fit = seam_fit(source["mm"], line["mm"], ease_mm, tolerance_mm)
                if fit["within_tolerance"]:
                    matches.append(dict(piece=p["piece"], name=p["name"], edge=line["edge"],
                                        length_mm=fit["other_mm"], residual_mm=fit["residual_mm"],
                                        approximate=source["approximate"] or line["approximate"]))
        matches.sort(key=lambda m: abs(m["residual_mm"]))
        return dict(source_mm=source["mm"], source_has_stitches=(piece, edge, None) in intervals,
                    candidates=matches[:limit], total=len(matches), unresolved_groups=unresolved)

    @tool(annotations=READ)
    def measure_edge_run(piece: int, edges: list[int], inner: int | None = None) -> dict[str, object]:
        """Sum an ordered run of adjacent edges such as a neckline or armhole. Supports crossing the start point."""
        if not 1 <= len(edges) <= 512 or len(edges) != len(set(edges)):
            raise ValueError("Provide 1 to 512 distinct edges")
        book = scene.book()
        rows = [book.edge(piece, i, inner) for i in edges]
        for a, b in zip(rows, rows[1:]):
            if a["points"][-1] != b["points"][0]:
                raise ValueError("Edges must follow each other in outline order")
        return {"length_mm": round(sum(e["mm"] for e in rows), 3),
                "parts_mm": [e["mm"] for e in rows], "approximate": any(e["approximate"] for e in rows),
                "start": rows[0]["points"][0], "end": rows[-1]["points"][-1]}

    @tool(annotations=READ)
    def project_audit(tolerance_mm: float = 2, triangle_budget: int = 60000) -> dict[str, object]:
        """Check seam resolution, open boundaries, connectivity and simulated mesh load together."""
        number(triangle_budget, 1, 100_000_000)
        book = scene.book()
        report = assembly(book)
        checks = book.seam_report(tolerance_mm)
        meshes = scene.query("get_mesh_counts")["patterns"]
        vertices, triangles, unclassified = 0, 0, 0
        for mesh in meshes:
            vertices += int(mesh.get("Vertex Count", 0))
            count = int(mesh.get("Face Count", 0))
            kind = str(mesh.get("Mesh Type", "")).lower()
            if "quad" in kind:
                triangles += count*2
            elif "tri" in kind:
                triangles += count
            else:
                unclassified += count
        return dict(pieces=len(book.pieces), seam_groups=len(book.seams), components=report["components"],
                    isolated=report["isolated"], unresolved=report["unresolved_groups"],
                    gap_count=len(report["unsewn"]), overlap_count=len(report["overlapping"]),
                    length_differences=checks["over_tolerance"], largest_raw_mm=checks["largest_difference_mm"],
                    buttons=sum(p["buttons"] for p in book.pieces), holes=sum(p["holes"] for p in book.pieces),
                    simulation=dict(vertices=vertices, estimated_triangles=triangles, unclassified_faces=unclassified,
                                    budget=triangle_budget, over_by=max(0, triangles-triangle_budget)),
                    note="Open edges and ease can be intentional. Inspect the exported OBJ for the final budget.")
