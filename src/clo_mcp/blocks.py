"""Parametric slopers with explicit edge correspondence, in millimeters."""

from math import dist, hypot

from .edit import number
from .inspection import READ
from .plan import End, Guide, Join, Panel, Plan, preview


def cubic(a, b, c, d, steps=96):
    last, total = a[:2], 0.
    for i in range(1, steps+1):
        t = i / steps
        s = 1 - t
        current = [a[j]*s**3 + 3*b[j]*t*s*s + 3*c[j]*s*t*t + d[j]*t**3 for j in (0, 1)]
        total += dist(last, current)
        last = current
    return total


def seam(first, edge, second, other, ease=0, same=False, inner=None):
    return Join(a=End(piece=first, edge=edge), b=End(piece=second, edge=other, inner=inner),
                ease_mm=round(ease, 3), same_direction=same)


def offset(rows, x, y):
    return [[round(p[0]+x, 4), round(p[1]+y, 4), *p[2:]] for p in rows]


class Draft:
    def __init__(self):
        self.panels = []
        self.seams = []
        self.x = 0

    def add(self, key, name, pts, guides=(), **kw):
        shift = self.x - min(p[0] for p in pts)
        pts = offset(pts, shift, 0)
        lines = [Guide(points=offset(g, shift, 0)) for g in guides]
        self.panels.append(Panel(key=key, name=name, points=pts, internal=lines, **kw))
        self.x = max(p[0] for p in pts) + 60

    def band(self, key, name, sources, height, ratio=1, closed=True):
        # The lower edge runs right to left, opposite to the garment's upper edge.
        stops = [0.]
        for _, _, length in sources:
            stops.append(stops[-1] + length*ratio)
        w = stops[-1]
        pts = [[0, 0], [0, height], [w, height], [w, 0]]
        pts.extend([[v, 0] for v in reversed(stops[1:-1])])
        self.add(key, name, pts, [[[2, height/2], [w-2, height/2]]], particle_mm=8)
        if closed:
            self.seams.append(seam(key, 0, key, 2))
        for i, (p, edge, length) in enumerate(sources):
            self.seams.append(seam(p, edge, key, 2+len(sources)-i, length*(ratio-1)))

    def result(self, measurements, fitting):
        plan = Plan(panels=self.panels, seams=self.seams)
        return dict(plan=plan.portable(), preview=preview(plan),
                    dimensions_mm={k: round(v, 2) for k, v in measurements.items()}, fitting=fitting)


def tee(chest, length, shoulders, neck, sleeve, opening, ease, depth, rib):
    number(chest, 440, 2200)
    number(ease, 0, 450)
    number(length, 270, 1500)
    number(shoulders, 180, 850)
    number(neck, 75, shoulders*.77)
    number(depth, 95, length*.68)
    number(rib, .75, 1.05)
    number(sleeve, 65, 1100)
    w, s, n = (chest + ease) / 4, shoulders / 2, neck / 2
    if not .52*w <= s <= 1.15*w:
        raise ValueError("Check shoulder span relative to chest and ease")
    drop = min(shoulders * .069, depth*.22)
    y = length-depth
    arm = [[-w, y], [-w+depth*.26, y+depth*.04, 3],
           [-s+depth*.11, length-drop-depth*.38, 3], [-s, length-drop]]
    arm_length = cubic(*arm)
    cap = min(.45*arm_length, .58*sleeve)

    def half(width):
        return [[-width, sleeve-cap], [-width*.6, sleeve-cap*.98, 3],
                [-width*.47, sleeve, 3], [0, sleeve]]

    lo, hi = 1., arm_length
    for _ in range(35):
        mid = (lo + hi) / 2
        if cubic(*half(mid)) < arm_length:
            lo = mid
        else:
            hi = mid
    radius = hi
    number(opening, 80, 2.45*radius)
    draft = Draft()
    neck_edges = []

    def other(side):
        return [[-x, y, *flag] for x, y, *flag in reversed(side[:-1])]

    for key, dip in (("front", .46*neck), ("back", .14*neck)):
        if dip >= depth*.84:
            raise ValueError("Neck drop must be above the bottom of the armhole")
        neck_left = [[-n, length], [-n, length-.58*dip, 3],
                     [-.52*n, length-dip, 3], [0, length-dip]]
        left = [[-w, 0], *arm, *neck_left]
        neck_edges += [(key, edge, cubic(*neck_left)) for edge in (3, 4)]
        draft.add(key, key.title(), left + other(left), [[[-w+3, 22], [w-3, 22]]])
    draft.seams.extend(seam("front", i, "back", 7-i) for i in (0, 2, 5, 7))
    # Garment left is the wearer's left, on the right of a front view.
    for key, left in (("left", False), ("right", True)):
        profile = [[-opening/2, 0], *half(radius)]
        guide = min(18, (sleeve-cap)*.55)
        inset = opening/2+(radius-opening/2)*guide/(sleeve-cap) - 3
        draft.add(key, key.title()+" sleeve", profile + other(profile),
                  [[[-inset, guide], [inset, guide]]])
        draft.seams.extend([seam(key, 0, key, 3), seam("front", 1 if left else 6, key, 2 if left else 1),
                            seam("back", 6 if left else 1, key, 1 if left else 2)])
    draft.band("rib", "Neck binding", neck_edges, 36, rib)
    return draft.result(dict(finished_chest=w*4, upper_arm=2*radius, sleeve_opening=opening,
                             cap_height=cap, armhole_half=arm_length, neck_seam=sum(v[2] for v in neck_edges)),
                        "Knit block. Check upper-arm clearance and head passage. The binding is shorter when "
                        "rib_ratio is below one. Hem lines are guides. No seam allowances are included.")


def trousers(hip, waist, rise, inseam, hem, ease, waist_ease, band):
    number(hip, 420, 2200)
    number(waist, .48*hip, 1.28*hip)
    number(rise, 110, 620)
    number(inseam, 50, 1400)
    number(ease, 0, 400)
    number(waist_ease, 0, 180)
    number(band, 18, 110)
    h, w = (hip+ease)/4, (waist+waist_ease)/4
    front, back = hip*.045, hip*.088
    thigh = 2*h + front + back
    number(hem, max(120, thigh*.3), thigh*1.25)
    taper = (thigh-hem)/2
    inner, outer = taper*.56, taper*.44
    if abs(inner) >= inseam*.82:
        raise ValueError("Increase hem circumference for this short inseam")
    leg = (inseam**2-inner**2)**.5
    top = leg + rise
    draft = Draft()
    for tag, ext in (("front", front), ("back", back)):
        # Open the upper front rise for a fly. Both back center segments remain closed.
        outline = [[-ext+inner, 0], [-ext, leg], [-ext*.24, leg+.04*rise, 3],
                   [0, leg+.22*rise, 3], [0, leg+.44*rise], [0, top],
                   [w, top], [h, leg+.55*rise], [h-outer, 0]]
        fold = min(27, leg*.35)
        left = -ext+inner*(1-fold/leg)+3
        right = h-outer*(1-fold/(leg+.55*rise))-3
        draft.add(tag+"A", tag.title()+" A", outline, [[[left, fold], [right, fold]]])
        mirrored = [[-x, y, *t] for x, y, *t in reversed(outline)]
        draft.add(tag+"B", tag.title()+" B", mirrored, [[[-right, fold], [-left, fold]]])
        draft.seams.append(seam(tag+"A", 1, tag+"B", 4))
        if tag == "back":
            draft.seams.append(seam(tag+"A", 2, tag+"B", 3))
    for front_key, rear in (("frontA", "backB"), ("frontB", "backA")):
        draft.seams.extend(seam(front_key, k, rear, 5-k)
                           for k in ((0, 4, 5) if front_key == "frontA" else (5, 1, 0)))
    draft.band("waist", "Waistband", [(k, i, w) for k, i in
               (("frontA", 3), ("backB", 2), ("backA", 3), ("frontB", 2))], band, closed=False)
    return draft.result(dict(waist=4*w, hip=4*h, inseam=inseam, thigh=thigh, hem=hem,
                             front_opening=.56*rise),
                        "Straight-leg block. The center front and waistband ends stay open for a fly. "
                        "Check rise and seat on the target avatar before fitting the closure.")


def skirt(waist, hip, length, depth, sweep, ease, band):
    number(waist, 300, 2100)
    number(hip, waist*.76, waist*2.15)
    number(length, 180, 1600)
    number(depth, 75, length*.8)
    number(ease, 0, 300)
    number(sweep, hip+ease, 5000)
    number(band, 15, 120)
    w, h, bottom = (waist+20)/4, (hip+ease)/4, sweep/4
    side = [[-bottom, 0], [-h, length-depth], [-w, length], [w, length],
            [h, length-depth], [bottom, 0]]
    draft = Draft()
    for key in ("front", "back"):
        inset = bottom-(bottom-h)*18/(length-depth)-3
        draft.add(key, key.title(), side, [[[-inset, 18], [inset, 18]]])
    draft.seams.extend(seam("front", i, "back", 4-i) for i in (0, 3, 4))
    draft.band("waist", "Waistband", [("front", 2, 2*w), ("back", 2, 2*w)], band, closed=False)
    return draft.result(dict(waist=w*4, hip=h*4, sweep=bottom*4, side_opening=hypot(w-h, depth)),
                        "Two-panel skirt with 20 mm of total waist ease. One upper side seam is open "
                        "for a zipper. The waist and hem guides do not set fold angles.")


def pocket(width, height, clip, turn):
    number(width, 35, 550)
    number(height, 40, 750)
    number(clip, 3, min(width*.45, height*.43))
    number(turn, 7, height*.36)
    draft = Draft()
    draft.add("pocket", "Patch pocket", [[0, height], [width, height], [width, clip],
              [width-clip, 0], [clip, 0], [0, clip]], [[[2, height-turn], [width-2, height-turn]]],
              particle_mm=7, layer=1)
    return draft.result(dict(width=width, visible_height=height-turn, turnback=turn),
                        "Top fold guide included. The five lower edges can be sewn to a matching internal path.")


def register(server, scene):
    @server.tool(annotations=READ)
    def draft_tshirt(chest_mm: float = 980, length_mm: float = 680, shoulders_mm: float = 450,
                     neck_width_mm: float = 184, sleeve_length_mm: float = 225,
                     sleeve_opening_mm: float = 340, chest_ease_mm: float = 100,
                     armhole_depth_mm: float = 240, rib_ratio: float = .94) -> dict[str, object]:
        """Draft a knit tee with a measured sleeve cap, separate neck binding, four hem guides and all seams."""
        return tee(chest_mm, length_mm, shoulders_mm, neck_width_mm, sleeve_length_mm, sleeve_opening_mm,
                   chest_ease_mm, armhole_depth_mm, rib_ratio)

    @server.tool(annotations=READ)
    def draft_trousers(hip_mm: float = 1000, waist_mm: float = 840, rise_mm: float = 290,
                       inseam_mm: float = 780, hem_mm: float = 400, hip_ease_mm: float = 70,
                       waist_ease_mm: float = 20, band_height_mm: float = 40) -> dict[str, object]:
        """Draft trousers or shorts with paired legs, a longer back fork and an open fly. Hem is circumference."""
        return trousers(hip_mm, waist_mm, rise_mm, inseam_mm, hem_mm, hip_ease_mm, waist_ease_mm, band_height_mm)

    @server.tool(annotations=READ)
    def draft_skirt(waist_mm: float = 740, hip_mm: float = 980, length_mm: float = 620,
                    hip_depth_mm: float = 195, hem_sweep_mm: float = 1420, hip_ease_mm: float = 55,
                    band_height_mm: float = 36) -> dict[str, object]:
        """Draft an A-line skirt with a separate waist and side zipper opening. Sweep is the total hem length."""
        return skirt(waist_mm, hip_mm, length_mm, hip_depth_mm, hem_sweep_mm, hip_ease_mm, band_height_mm)

    @server.tool(annotations=READ)
    def draft_pocket(width_mm: float = 138, height_mm: float = 178, corner_mm: float = 18,
                     turnback_mm: float = 24) -> dict[str, object]:
        """Draft a patch pocket with clipped corners and a marked turnback."""
        return pocket(width_mm, height_mm, corner_mm, turnback_mm)
