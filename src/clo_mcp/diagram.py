"""Lightweight vector maps for the 2D window and portable drafts."""

from html import escape
from math import dist

from .inspection import WRITE
from .marker import bounds, flatten
from .plan import Plan, preview, split_lines


def _live_lines(edges):
    return [[[x, y, 3 if kind == "Bezier Curve" else 0]
             for (x, y), kind in zip(e["points"], e["types"])] for e in edges]


def live_map(pieces):
    rows = [(p["piece"], p["name"], _live_lines(p["edges"]),
             [_live_lines(g["edges"]) for g in p["internal"]]) for p in pieces if p["edges"]]
    return draw(rows, "Pattern index", True)


def plan_map(plan, title, labels=True):
    preview(plan)
    rows = [(i, p.name or p.key, split_lines(p.points),
             [split_lines(g.points, g.closed) for g in p.internal]) for i, p in enumerate(plan.panels)]
    return draw(rows, title, labels)


def _path(lines):
    if not lines:
        return ""
    def pt(v):
        return f"{v[0]:.3f},{v[1]:.3f}"
    parts = ["M"+pt(lines[0][0])]
    for line in lines:
        if len(line) == 4 and all(v[2] == 3 for v in line[1:3]):
            parts.append("C" + " ".join(map(pt, line[1:])))
        else:
            parts.extend("L"+pt(v) for v in line[1:])
    return " ".join(parts)


def draw(rows, title, labels):
    coords = [v for _, _, lines, _ in rows for line in lines for v in line]
    if not coords:
        raise ValueError("No visible outlines")
    left, low, right, high = bounds(coords)
    scale = min(1152 / max(1, right-left), 1060 / max(1, high-low))
    w = 1240
    h = round((high-low)*scale+166)
    x0 = (w-(right-left)*scale)/2
    y0 = 112

    def xy(p):
        return [round(x0+(p[0]-left)*scale, 3), round(y0+(high-p[1])*scale, 3), *p[2:]]

    name = escape(title.strip()[:56])
    chunks = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
              'font-family="Arial, Helvetica, sans-serif" fill="#192d43">',
              f'<title>{name}</title>',
              f'<rect width="{w}" height="{h}" fill="#f8f8f5"/>',
              '<path d="M44 76H1196" stroke="#b5bfbe"/>',
              f'<text x="44" y="52" font-weight="bold" font-size="26">{name}</text>',
              f'<text x="1196" y="50" text-anchor="end" font-size="16" fill="#506776">'
              f'{len(rows)} pieces  /  {right-left:.1f} × {high-low:.1f} mm</text>',
              '<defs><pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse">'
              '<circle cx="1" cy="1" r="0.9" fill="#c6cec9"/></pattern></defs>',
              f'<rect x="28" y="90" width="1184" height="{h-122}" fill="url(#grid)"/>']
    captions = []
    labels_used = []
    for idx, label, edges, guides in rows:
        lines = [list(map(xy, line)) for line in edges]
        x, y, u, v = bounds([p for line in lines for p in line])
        cx, cy = (x+u)/2, (y+v)/2
        label = escape(str(label))
        chunks += [f'<g><title>{idx} · {label}</title>',
                   f'<path d="{_path(lines)} Z" fill="#e1edf2" stroke="#174c69" '
                   'stroke-width="1.8" stroke-linejoin="round"/>']
        for guide in guides:
            d = _path([list(map(xy, line)) for line in guide])
            chunks.append(f'<path d="{d}" fill="none" stroke="#bd4c23" stroke-width="1.5" '
                          'stroke-dasharray="6 3"/>')
        if labels:
            for i, line in enumerate(lines):
                values = flatten(line)
                if len(values) <= 2:
                    a, b = values[0], values[-1]
                    mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
                else:
                    mx, my = values[len(values)//2]
                if any(dist((mx, my), pos) < 20 for pos in labels_used):
                    continue
                labels_used.append((mx, my))
                captions += [f'<circle cx="{mx:.2f}" cy="{my:.2f}" r="10.5" fill="#184965" stroke="#f8f8f5"/>',
                             f'<text x="{mx:.2f}" y="{my+4.4:.2f}" font-size="12" font-weight="bold" '
                             f'text-anchor="middle" fill="#fff">{i}</text>']
        short = min(u-x, v-y) < 53
        if short:
            cy = y-24
        size = min(19, max(10, (u-x-24)/max(1, len(label)+4)*1.6))
        name_y = cy + (.34*size)
        captions += [f'<text x="{cx:.2f}" y="{name_y:.2f}" text-anchor="middle" '
                     f'font-size="{size:.2f}" font-weight="bold">{idx}  /  {label}</text>']
        chunks.append("</g>")
    return "\n".join(chunks + captions + ["</svg>", ""])


def register(server, scene):
    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def draw_plan(plan: Plan, label: str = "Draft", edge_numbers: bool = True) -> dict[str, object]:
        """Write a numbered SVG map offline. Cubic curves use their handles. Polylines show the control polygon."""
        svg = plan_map(plan, label, edge_numbers)
        path = scene.output("diagrams", label, ".svg")
        path.write_text(svg, encoding="utf-8")
        return scene.manifest(path.parent)
