"""One-to-one vector output, independent of CLO's interactive print settings."""

from math import ceil
from typing import Literal

from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .edit import number
from .inspection import WRITE
from .marker import bounds
from .plan import Plan, preview, split_lines

Sheet = Literal["a4", "a3", "letter", "plotter"]
PAPER = {"a4": (210, 297), "a3": (297, 420), "letter": (215.9, 279.4)}


def grid(width, height, paper, margin, overlap):
    number(margin, 6, 40)
    number(overlap, 0, 40)
    if paper == "plotter":
        page = (max(width, 188) + 2*margin, height+2*margin+15)
        if max(page) > 5000:
            raise ValueError("Plotter page exceeds 5 m. Use smaller groups of panels.")
    else:
        page = PAPER[paper]
    w, h = page[0] - 2*margin, page[1] - 2*margin - 15
    cols = max(1, ceil((width-overlap)/(w-overlap)-1e-8))
    rows = max(1, ceil((height-overlap)/(h-overlap)-1e-8))
    if cols*rows > 240:
        raise ValueError("Draft needs over 240 sheets. Nest it or split it into smaller groups.")
    return page, (w, h), (cols, rows)


def _path(c, lines, closed):
    drawing = c.beginPath()
    drawing.moveTo(*lines[0][0][:2])
    for segment in lines:
        if len(segment) == 2:
            drawing.lineTo(*segment[-1][:2])
        elif len(segment) == 4 and all(v[2] == 3 for v in segment[1:3]):
            drawing.curveTo(*(value for v in segment[1:] for value in v[:2]))
        else:
            raise ValueError("Print uses straight lines and cubic Beziers. Export other curve types through DXF.")
    if closed:
        drawing.close()
    c.drawPath(drawing)


def _cross(c, x, y):
    c.line(x-2, y, x+2, y)
    c.line(x, y-2, x, y+2)


def _page_header(c, margin, w, h, col, row, cols, rows):
    y = margin+h+6
    c.setFillColorRGB(.08, .1, .14)
    c.setStrokeColorRGB(.1, .1, .1)
    c.setLineWidth(.25)
    c.setFont("Helvetica-Bold", 3.4)
    c.drawString(margin, y+2, f"ROW {row+1}/{rows}   COL {col+1}/{cols}")
    c.setFont("Helvetica", 2.8)
    c.drawString(margin, y-2, "Print at actual size")
    end = margin+w
    c.line(end-100, y, end, y)
    for t in range(11):
        x = end-100+t*10
        half = 2 if t % 5 == 0 else .9
        c.line(x, y-half, x, y+half)
    c.drawCentredString(end-50, y+3, "100 mm")
    c.setStrokeColorRGB(.57, .59, .61)
    c.setLineWidth(.12)
    c.rect(margin, margin, w, h)


def plot(path, plan, paper="a4", margin=10, overlap=12):
    preview(plan)
    shapes = [(p, split_lines(p.points), [(split_lines(g.points, g.closed), g.closed) for g in p.internal])
              for p in plan.panels]
    pts = [v for panel in plan.panels for shape in [panel, *panel.internal] for v in shape.points]
    left, low, right, high = bounds(pts)
    width, height = right-left+8, high-low+8
    (pw, ph), (w, h), (cols, rows) = grid(width, height, paper, margin, overlap)
    c = Canvas(str(path), pagesize=(pw*mm, ph*mm), pageCompression=1, invariant=True)
    c.setTitle("Pattern sheets")
    c.setAuthor("CLO 3D MCP")
    c.setViewerPreference("PrintScaling", "None")
    for row in range(rows):
        for col in range(cols):
            x0 = left-4+col*(w-overlap)
            y1 = high+4-row*(h-overlap)
            y0 = y1-h
            c.scale(mm, mm)
            _page_header(c, margin, w, h, col, row, cols, rows)
            c.saveState()
            frame = c.beginPath()
            frame.rect(margin, margin, w, h)
            c.clipPath(frame, stroke=0)
            c.translate(margin-x0, margin-y0)
            for panel, lines, guides in shapes:
                x, y, u, v = bounds(panel.points)
                if x > x0+w or y > y1 or u < x0 or v < y0:
                    continue
                c.setStrokeColorRGB(.03, .04, .08)
                c.setLineWidth(.28)
                c.setDash()
                _path(c, lines, True)
                c.setFont("Helvetica-Bold", min(5, max(2, (u-x)/(len(panel.key)+2))))
                c.drawCentredString((x+u)/2, (y+v)/2+1.5, panel.key)
                c.setStrokeColorRGB(.23, .38, .56)
                c.setLineWidth(.22)
                c.setDash(3, 1)
                for guide, closed in guides:
                    _path(c, guide, closed)
            c.setDash()
            c.setLineWidth(.18)
            c.setStrokeColorRGB(.35, .35, .35)
            if overlap:
                for x in (x0 + overlap/2, x0 + w - overlap/2):
                    for y in (y0 + overlap/2, y1 - overlap/2):
                        _cross(c, x, y)
            c.restoreState()
            c.showPage()
    c.save()
    return dict(pages=cols*rows, rows=rows, columns=cols, page_mm=[pw, ph],
                overlap_mm=overlap if cols*rows > 1 else 0, scale=1,
                note="Print at 100%. Measure the 100 mm line before cutting. No seam allowances were added.")


def register(server, scene):
    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def print_plan(plan: Plan, label: str = "Pattern", paper: Sheet = "a4",
                   margin_mm: float = 10, overlap_mm: float = 12) -> dict[str, object]:
        """Print a plan at 1:1 as PDF on A4, A3, US Letter or one plotter sheet. Includes alignment crosses."""
        file = scene.output("patterns", label, ".pdf")
        result = plot(file, plan, paper, margin_mm, overlap_mm)
        return {**result, **scene.manifest(file.parent)}
