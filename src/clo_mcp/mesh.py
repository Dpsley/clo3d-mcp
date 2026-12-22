"""Read local geometry only. OBJ commands and external references are never executed."""

import math
from array import array
from collections import Counter
from pathlib import Path
from typing import Literal

from .edit import number
from .inspection import READ
from .session import local_file

Axis = Literal["X", "Y", "Z"]


def source(root, name):
    path = local_file(root, name, (".obj",))
    if not 0 < path.stat().st_size <= 384*1024*1024:
        raise ValueError("Choose a non-empty OBJ no larger than 384 MiB")
    return path


def rows(path):
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for i, line in enumerate(stream, 1):
            if len(line) > 262144:
                raise ValueError(f"Line {i} is too long")
            fields = line.partition("#")[0].strip().split(None, 1)
            if fields:
                yield i, fields[0], fields[1] if len(fields) == 2 else ""


def vector(line, raw, size):
    parts = raw.split()
    if len(parts) < size:
        raise ValueError(f"Incomplete vector at line {line}")
    values = tuple(float(v) for v in parts[:size])
    if not all(abs(v) <= 1e9 for v in values):
        raise ValueError(f"Invalid coordinate at line {line}")
    return values


def corner(raw, counts, line):
    fields = raw.split("/")
    if not fields[0] or len(fields) > 3:
        raise ValueError(f"Invalid OBJ reference at line {line}")
    values = [-1, -1, -1]
    for k, s in enumerate(fields):
        if not s:
            continue
        i = int(s)
        index = i-1 if i > 0 else counts[k]+i
        if not 0 <= index < counts[k]:
            raise ValueError(f"Index outside available OBJ data at line {line}")
        values[k] = index
    return tuple(values)


def stitch(group):
    return group.casefold().startswith(("topstitch_", "topstitch ", "topstitch-"))


def face_area(a, b, c):
    x, y, z = (b[i]-a[i] for i in range(3))
    u, v, w = (c[i]-a[i] for i in range(3))
    return math.hypot(y*w-z*v, z*u-x*w, x*v-y*u)/2


class Mesh:
    def __init__(self, path: Path, scale=1, skip_stitches=False, topology=False, sections=False,
                 exclude=()):
        number(scale, .0001, 100000)
        self.vertices = []
        self.triangles = array("I")
        counts = [0, 0, 0]
        self.groups, self.materials = Counter(), Counter()
        self.edges = Counter() if topology else None
        self.faces = self.ntri = self.degenerate = self.missing_uv = self.unmapped = 0
        self.area = self.stitches = self.omitted = self.no_normal = 0
        self.unsafe_libraries = 0
        self.low = [math.inf]*3
        self.high = [-math.inf]*3
        self.uv_outside = 0
        material = group = "default"
        seen_group = False
        for line, kind, value in rows(path):
            if kind == "v":
                v = tuple(x*scale for x in vector(line, value, 3))
                self.vertices.append(v)
                counts[0] += 1
                if counts[0] > 2_500_000:
                    raise ValueError("OBJ exceeds 2.5 million vertices")
            elif kind == "vt":
                uv = vector(line, value, 2)
                self.uv_outside += int(any(u < 0 or u > 1 for u in uv))
                counts[1] += 1
            elif kind == "vn":
                vector(line, value, 3)
                counts[2] += 1
            elif kind == "usemtl":
                material = value[:160]
            elif kind == "mtllib":
                if any(c in value for c in ("/", "\\", ":")) or ".." in value:
                    self.unsafe_libraries += 1
            elif kind == "g" or (kind == "o" and not seen_group):
                group = value[:160]
                seen_group = seen_group or kind == "g"
            elif kind == "f":
                parts = value.split()
                if not 3 <= len(parts) <= 1024:
                    raise ValueError(f"Unsupported polygon at line {line}")
                n = len(parts)-2
                if (skip_stitches and stitch(group)) or group in exclude:
                    self.omitted += n
                    continue
                corners = [corner(v, counts, line) for v in parts]
                ids = [c[0] for c in corners]
                self.faces += 1
                self.ntri += n
                if self.ntri > 5_000_000 or (topology and self.ntri > 1_000_000):
                    raise ValueError("Triangle limit exceeded. Split large meshes or disable topology checks.")
                self.groups[group] += n
                self.materials[material] += n
                if len(self.groups) > 50000 or len(self.materials) > 50000:
                    raise ValueError("Too many OBJ groups or materials")
                if stitch(group):
                    self.stitches += n
                self.missing_uv += int(any(c[1] == -1 for c in corners))
                self.no_normal += int(any(c[2] == -1 for c in corners))
                self.unmapped += int(material == "default")
                for i, j in enumerate(ids):
                    v = self.vertices[j]
                    for k in (0, 1, 2):
                        if self.low[k] > v[k]:
                            self.low[k] = v[k]
                        if self.high[k] < v[k]:
                            self.high[k] = v[k]
                    if topology:
                        a, b = ids[i-1], j
                        self.edges[(min(a, b) << 32) + max(a, b)] += 1
                for a, b in zip(ids[1:], ids[2:]):
                    tri = (ids[0], a, b)
                    if sections:
                        self.triangles.extend(tri)
                    elif not skip_stitches or not stitch(group):
                        area = face_area(*(self.vertices[i] for i in tri))
                        if area < 1e-8:
                            self.degenerate += 1
                        self.area += area
        self.counts = counts
        self.scale = scale
        if not self.faces:
            raise ValueError("No matching polygon faces")

    def report(self, budget=0, limit=30):
        number(limit, 1, 200)
        number(budget, 0, 100_000_000)
        stats = dict(vertices=self.counts[0], uv_coordinates=self.counts[1], normals=self.counts[2],
                     faces=self.faces, triangles=self.ntri, topstitch_triangles=self.stitches,
                     triangles_without_topstitch=self.ntri-self.stitches, degenerate_triangles=self.degenerate,
                     bounds_mm=[list(map(lambda x: round(x, 4), p)) for p in (self.low, self.high)],
                     size_mm=[round(b-a, 4) for a, b in zip(self.low, self.high)],
                     surface_m2=round(self.area/1_000_000, 6), faces_missing_uv=self.missing_uv,
                     uv_outside_unit_square=self.uv_outside, faces_missing_normals=self.no_normal,
                     faces_without_material=self.unmapped, nonlocal_mtl_references=self.unsafe_libraries,
                     group_count=len(self.groups), material_count=len(self.materials),
                     groups=dict(self.groups.most_common(limit)), materials=dict(self.materials.most_common(limit)),
                     units_to_mm=self.scale, over_by=max(0, self.ntri-budget) if budget else None)
        if self.edges is not None:
            stats["boundary_edges"] = sum(n == 1 for n in self.edges.values())
            stats["nonmanifold_edges"] = sum(n > 2 for n in self.edges.values())
        return stats


def register(server, scene):
    @server.tool(annotations=READ)
    def inspect_obj(file: str, units_to_mm: float = 1, triangle_budget: int = 0, topology: bool = False,
                    group_limit: int = 30) -> dict[str, object]:
        """Audit a workspace OBJ for count, size, UVs, normals, stitch cost and optional edge incidence."""
        mesh = Mesh(source(scene.root, file), units_to_mm, topology=topology)
        return mesh.report(triangle_budget, group_limit)

    @server.tool(annotations=READ)
    def compare_obj(before: str, after: str, before_to_mm: float = 1, after_to_mm: float = 1) -> dict[str, object]:
        """Compare two mesh exports by triangle count, stitch cost, materials, dimensions and surface area."""
        a = Mesh(source(scene.root, before), before_to_mm).report()
        b = Mesh(source(scene.root, after), after_to_mm).report()
        keys = ("triangles", "vertices", "topstitch_triangles", "material_count", "surface_m2",
                "faces_missing_uv", "degenerate_triangles")
        return {"change": {k: round(b[k]-a[k], 6) for k in keys},
                "size_change_mm": [round(y-x, 4) for x, y in zip(a["size_mm"], b["size_mm"])],
                "triangles_removed_pct": round((1-b["triangles"]/a["triangles"])*100, 2)}
