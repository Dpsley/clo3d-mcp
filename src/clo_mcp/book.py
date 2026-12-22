"""Read the line indices that the sewing API actually uses.

CLO stores each end of a seam as a fraction of a whole outline or internal
shape. A seam may cover several edges, part of an edge, or run in reverse.
"""

from collections import defaultdict
from html import escape
from math import dist, isfinite
from statistics import median

from .geometry import seam_fit


def _lines(shape, lengths):
    rows = []
    for i, line in enumerate(shape.get("LineList", [])):
        raw = line["PointList"]
        points = [[float(v["Position"][a]) for a in ("x", "y")] for v in raw]
        exact = i < len(lengths) and isfinite(lengths[i]) and lengths[i] > 0
        length = lengths[i] if exact else sum(dist(a, b) for a, b in zip(points, points[1:]))
        rows.append({
            "edge": i, "mm": round(length, 5), "points": points,
            "types": [v.get("PointType", "Straight") for v in raw],
            "approximate": not exact and len(points) > 2,
        })
    return rows


def _span(end, shapes):
    shape = shapes.get(end["ShapeID"])
    if shape is None:
        return {"unresolved": True}
    piece, inner, lines = shape
    param = end["LengthParam"]
    start, stop = param["fStart"], param["fEnd"]
    total = sum(row["mm"] for row in lines)
    if not total or not (0 <= start <= 1 and 0 <= stop <= 1):
        return {"piece": piece, "unresolved": True}
    forward = bool(end.get("Direction", stop > start))
    # Seam spans can cross the start vertex on a closed piece.
    if forward:
        intervals = [(start, stop)] if start <= stop else [(start, 1), (0, stop)]
    else:
        intervals = [(stop, start)] if stop <= start else [(0, start), (stop, 1)]
    cursor = 0.0
    covered = []
    length = 0.0
    for row in lines:
        up = cursor + row["mm"]
        for low, high in intervals:
            a = max(cursor, low * total)
            b = min(up, high * total)
            if b - a > 0.005:
                covered.append({"edge": row["edge"], "from_mm": round(a - cursor, 3),
                                "to_mm": round(b - cursor, 3)})
                length += b - a
        cursor = up
    return {"piece": piece, "inner": inner, "forward": forward, "spans": covered,
            "mm": round(length, 3), "approximate": any(line["approximate"] for line in lines)}


class Book:
    def __init__(self, capture):
        data = capture["export"]
        self.pieces = []
        self.seams = []
        shapes = {}
        sizes = capture.get("line_lengths", [])
        for i, raw in enumerate(data["PatternList"]):
            table = sizes[i] if i < len(sizes) else {}
            exterior = _lines(raw["ShapeInfo"], table.get("outline", []))
            shapes[raw["ID"]] = (i, None, exterior)
            inners = []
            children = table.get("internal_shapes", [])
            for k, shape in enumerate(raw.get("InternalLineList", [])):
                lines = _lines(shape, children[k] if k < len(children) else [])
                shapes[shape["ID"]] = (i, k, lines)
                inners.append({"inner": k, "closed": bool(shape.get("IsClosed")),
                               "type": shape.get("ShapeType"), "fold": shape.get("FoldData"),
                               "edges": lines})
            self.pieces.append({
                "piece": i, "name": raw.get("Name", ""),
                "grain_deg": raw.get("fGrainlineAngle"),
                "perimeter_mm": round(sum(row["mm"] for row in exterior), 2),
                "edges": exterior, "internal": inners,
                "notches": len(raw.get("NotchList", [])),
                "buttons": len(raw.get("ButtonHeadList", [])),
                "holes": len(raw.get("ButtonHoleList", [])),
                "half_symmetric": bool(raw.get("IsHalfSymmetric")),
            })
        names = capture.get("seam_names", [])
        for i, group in enumerate(data.get("SeamLinePairGroupList", [])):
            name = group.get("Name", "")
            pairs = []
            for entry in group.get("PairList", []):
                a, b = [_span(entry[k], shapes) for k in ("First", "Second")]
                pairs.append({"a": a, "b": b})
            idx = names.index(name) if name and names.count(name) == 1 else i
            self.seams.append({"seam": idx, "name": name, "pairs": pairs,
                               "turned": bool(group.get("bIsTurned"))})

    def piece(self, index):
        if not 0 <= index < len(self.pieces):
            raise ValueError(f"No pattern piece {index}")
        return self.pieces[index]

    def edge(self, piece, edge, inner=None):
        data = self.piece(piece)
        if inner is not None:
            if not 0 <= inner < len(data["internal"]):
                raise ValueError(f"No internal shape {inner} on piece {piece}")
            data = data["internal"][inner]
        if not 0 <= edge < len(data["edges"]):
            raise ValueError(f"No edge {edge} on piece {piece}")
        return data["edges"][edge]

    def seam_report(self, tolerance=2.0, piece=None, issues_only=True):
        if not isfinite(tolerance) or tolerance < 0:
            raise ValueError("Invalid seam tolerance")
        if piece is not None:
            self.piece(piece)
        examined = 0
        unresolved = 0
        rows = []
        differences = []
        for group in self.seams:
            for pair in group["pairs"]:
                a, b = pair["a"], pair["b"]
                if piece is not None and piece not in (a.get("piece"), b.get("piece")):
                    continue
                examined += 1
                row = {"seam": group["seam"], **pair}
                if min(a.get("mm", 0), b.get("mm", 0)) <= 0:
                    row["issue"] = "Could not resolve this seam's endpoints"
                    unresolved += 1
                else:
                    diff = seam_fit(a["mm"], b["mm"], 0, tolerance)
                    delta = diff["residual_mm"]
                    row["difference_mm"] = delta
                    if diff["within_tolerance"] and issues_only:
                        continue
                    if not diff["within_tolerance"]:
                        differences.append(abs(delta))
                rows.append(row)
        rows.sort(key=lambda r: abs(r.get("difference_mm", 0)), reverse=True)
        return {"groups": len(self.seams), "pairs_checked": examined,
                "unresolved": unresolved, "over_tolerance": len(differences),
                "largest_difference_mm": max(differences, default=0), "rows": rows,
                "interpretation": "A length difference can be deliberate ease or gathering."}

    def placket(self, piece, tolerance=1.5):
        row = self.piece(piece)
        # Report short sewn tacks separately from hardware. They are never counted as fastened buttons.
        tacks = []
        for seam in self.seams:
            for pair in seam["pairs"]:
                a, b = pair["a"], pair["b"]
                if b.get("piece") == piece:
                    a, b = b, a
                if a.get("piece") != piece or a.get("inner") is None or b.get("inner") is None:
                    continue
                if a.get("mm", 100) > 20 or b.get("mm", 100) > 20 or not a["spans"]:
                    continue
                edge = self.edge(piece, a["spans"][0]["edge"], a["inner"])
                first, last = edge["points"][0], edge["points"][-1]
                x, y = [(a0 + b0) * 0.5 for a0, b0 in zip(first, last)]
                tacks.append({"seam": seam["seam"], "other": b["piece"], "x": x, "y": y})
        tacks.sort(key=lambda p: -p["y"])
        gaps = [round(a["y"] - b["y"], 3) for a, b in zip(tacks, tacks[1:])]
        x = median([p["x"] for p in tacks]) if tacks else 0
        return {"piece": piece, "buttons": row["buttons"], "buttonholes": row["holes"],
                "fastening": "Unknown. Use button_pairs if supported.",
                "short_internal_seams": tacks, "vertical_spacing_mm": gaps,
                "off_axis_seams": [p["seam"] for p in tacks if abs(p["x"] - x) > tolerance]}

    def drawing(self, selected):
        pieces = [self.piece(i) for i in selected] if selected else self.pieces
        coords = [p for piece in pieces for line in piece["edges"] for p in line["points"]]
        if not coords:
            raise ValueError("No pattern outlines")
        x, y = zip(*coords)
        span = max(max(x) - min(x), max(y) - min(y), 80)
        font = span * 0.011
        pad = font * 3
        w, h = max(x) - min(x) + 2 * pad, max(y) - min(y) + 2 * pad
        chunks = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.2f} {h:.2f}" '
                  f'font-family="sans-serif" font-size="{font:.2f}" fill="#173329">',
                  '<rect width="100%" height="100%" fill="#f7f5eb"/>']

        def xy(p):
            return round(p[0] - min(x) + pad, 3), round(max(y) - p[1] + pad, 3)

        def path(lines):
            return " ".join(f"{u},{v}" for line in lines for u, v in map(xy, line["points"]))

        for piece in pieces:
            lines = piece["edges"]
            if not lines:
                continue
            chunks.append(f'<polygon points="{path(lines)}" stroke="#286654" '
                          f'stroke-width="{font * .10}" fill="#ddede4"/>')
            for inner in piece["internal"]:
                chunks.append(f'<polyline points="{path(inner["edges"])}" stroke="#ab663c" '
                              f'stroke-width="{font * .08}" fill="none"/>')
            for line in lines:
                a, b = map(xy, (line["points"][0], line["points"][-1]))
                chunks.append(f'<text x="{(a[0]+b[0])/2}" y="{(a[1]+b[1])/2}" '
                              f'text-anchor="middle" fill="#803012">{line["edge"]}</text>')
            u, v = xy(lines[0]["points"][0])
            title = escape(str(piece["name"]))
            chunks.append(f'<text x="{u}" y="{v-font}">{piece["piece"]} · {title}</text>')
        return "\n".join(chunks + ["</svg>"])
