"""Compact OBJ delivery. Preserve independent position, UV and normal index streams."""

from array import array
from pathlib import Path
import math
import shutil
from typing import Literal

from .edit import number
from .inspection import WRITE
from .mesh import Axis, Mesh, corner, rows, source, stitch, vector

Target = Literal["original", "meters_z_up", "centimeters_z_up", "millimeters_y_up"]
SCALE = {"meters_z_up": (1000, 2), "centimeters_z_up": (10, 2), "millimeters_y_up": (1, 1)}
STREAMS = {"v": 0, "vt": 1, "vn": 2}


def _local(folder, name, suffixes):
    if not name or name.startswith("-") or name.startswith(("//", "\\\\")):
        return None
    candidate = Path(name)
    if ".." in candidate.parts:
        return None
    # Prefer the basename alongside the export. CLO may have stored an obsolete absolute path.
    local = (folder / candidate.name).resolve()
    if (local.parent == folder and local.is_file() and local.suffix.lower() in suffixes
            and ":" not in local.name and local.stat().st_size <= 96*1024*1024):
        return local
    return None


def _materials(folder, libraries, used, dest):
    """Copy recognized local maps only. Never preserve host paths or shell directives."""
    out, images, found = [], {}, set()
    omitted = 0
    size = 0
    for lib in sorted(libraries):
        file = _local(folder, lib, (".mtl",))
        if not file or file.stat().st_size > 4_000_000:
            continue
        take = False
        for line, kind, value in rows(file):
            if kind == "newmtl":
                take = value in used and value not in found
                if take:
                    found.add(value)
                    out.append("newmtl "+value)
            elif take and kind in ("Ka", "Kd", "Ks", "Ke", "Ns", "Ni", "d", "Tr", "illum", "Pr", "Pm"):
                if not 1 <= len(value.split()) <= 3 or not all(math.isfinite(float(x)) for x in value.split()):
                    raise ValueError(f"Bad material property on line {line}")
                out.append(kind+" "+value)
            elif take and kind.lower() in ("map_ka", "map_kd", "map_ks", "map_d", "bump", "map_bump",
                                          "disp", "norm", "map_pr", "map_pm", "map_ke"):
                tex = _local(folder, value, (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".tga", ".bmp", ".exr"))
                if not tex:
                    omitted += 1
                    continue
                if tex not in images:
                    size += tex.stat().st_size
                    if size > 512*1024*1024 or len(images) >= 128:
                        raise ValueError("Too many maps in the material library")
                    name = f"map_{len(images)+1:03d}"+tex.suffix.lower()
                    shutil.copyfile(tex, dest.parent / name)
                    images[tex] = name
                out.append(kind+" "+images[tex])
    if out:
        dest.write_text("\n".join(out)+"\n", encoding="utf-8")
    return dict(materials_written=len(found), unresolved_materials=sorted(used-found),
                textures=len(images), skipped_maps=omitted)


def _records(path, drop_stitch, excluded):
    counts = [0, 0, 0]
    group, mat, smoothing = "default", "", "off"
    grouped = False
    for line, kind, value in rows(path):
        if kind in STREAMS:
            counts[STREAMS[kind]] += 1
            if counts[STREAMS[kind]] > 3_000_000:
                raise ValueError("OBJ stream exceeds three million entries")
            yield kind, (line, value)
        elif kind == "mtllib":
            yield kind, value
        elif kind == "g" or (kind == "o" and not grouped):
            group = value or "default"
            grouped = grouped or kind == "g"
        elif kind == "usemtl":
            mat = value
        elif kind == "s":
            smoothing = value
        elif kind == "f":
            parts = value.split()
            if not 3 <= len(parts) <= 1024:
                raise ValueError(f"Unsupported polygon at line {line}")
            if (drop_stitch and stitch(group)) or group in excluded:
                yield "skipped", len(parts)-2
            else:
                yield "f", (group, mat, smoothing, [corner(c, counts, line) for c in parts])


def compact(path, dest, target="original", units_to_mm=1, up="Y", offset_mm=0,
            drop_stitch=True, exclude_groups=(), textures=True):
    number(units_to_mm, .0001, 100000)
    number(offset_mm, -100000, 100000)
    axis = "XYZ".index(up)
    output_scale, out_axis = (units_to_mm, axis) if target == "original" else SCALE[target]
    mapping = [array("I"), array("I"), array("I")]
    libraries, materials = set(), set()
    removed = kept = 0
    excluded = set(exclude_groups)
    before = path.stat()
    for kind, data in _records(path, drop_stitch, excluded):
        if kind in STREAMS:
            mapping[STREAMS[kind]].append(0)
        elif kind == "mtllib":
            libraries.add(data)
        elif kind == "skipped":
            removed += data
        elif kind == "f":
            _, material, _, corners = data
            if material:
                materials.add(material)
            kept += len(corners)-2
            for c in corners:
                for t, j in enumerate(c):
                    if j >= 0:
                        mapping[t][j] = 1
    if not kept:
        raise ValueError("No faces would remain after filtering")
    if len(libraries) > 16 or len(materials) > 8192:
        raise ValueError("Too many material libraries or groups")
    for indices in mapping:
        idx = 0
        for i, used in enumerate(indices):
            if used:
                idx += 1
                indices[i] = idx
    mtl = dest.with_name("materials.mtl")
    assets = _materials(path.parent, libraries if textures else (), materials, mtl)
    cursor = [0, 0, 0]
    state = [None, None, None]
    with dest.open("x", encoding="utf-8", newline="\n") as out:
        out.write(f"# OBJ | {output_scale:g} mm per unit | {'XYZ'[out_axis]} up\n")
        if mtl.is_file():
            out.write("mtllib materials.mtl\n")
        for kind, data in _records(path, drop_stitch, excluded):
            if kind in STREAMS:
                k = STREAMS[kind]
                i = cursor[k]
                cursor[k] += 1
                if not mapping[k][i]:
                    continue
                v = list(vector(*data, 2 if k == 1 else 3))
                if k == 0:
                    v[axis] += offset_mm/units_to_mm
                    v = [x*units_to_mm/output_scale for x in v]
                if k != 1 and axis != out_axis:
                    v[axis], v[out_axis] = -v[out_axis], v[axis]
                out.write(kind+" "+" ".join(f"{x:.12g}" for x in v)+"\n")
            elif kind == "f":
                for index, tag in enumerate(("g", "usemtl", "s")):
                    if state[index] != data[index] and data[index]:
                        if not data[index].isprintable() or len(data[index]) > 500:
                            raise ValueError(f"Invalid {tag} name")
                        out.write(tag+" "+data[index]+"\n")
                        state[index] = data[index]
                refs = ["/".join(str(mapping[k][j]) if j >= 0 else "" for k, j in enumerate(c)).rstrip("/")
                        for c in data[3]]
                out.write("f "+" ".join(refs)+"\n")
    after = path.stat()
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise ValueError("The source changed during compaction. Discard this output.")
    report = Mesh(dest, output_scale).report()
    if report["triangles"] != kept:
        raise ValueError("Output triangle count changed. Inspect the exported OBJ.")
    return {"removed_triangles": removed, "kept_triangles": kept, "up": "XYZ"[out_axis],
            "mesh": report, **assets}


def register(server, scene):
    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def prepare_obj(file: str, label: str, target: Target = "original", units_to_mm: float = 1,
                    up: Axis = "Y", vertical_offset_mm: float = 0, remove_topstitch: bool = True,
                    exclude_groups: list[str] | None = None, copy_materials: bool = True) -> dict[str, object]:
        """Write a compact OBJ with selected groups, UVs and normals. Optionally rotate and scale for a DCC."""
        path = source(scene.root, file)
        dest = scene.output("delivery", label, ".obj")
        result = compact(path, dest, target, units_to_mm, up, vertical_offset_mm,
                         remove_topstitch, exclude_groups or [], copy_materials)
        return {**result, **scene.manifest(dest.parent)}

    @server.tool(annotations=WRITE)
    def export_for_game(label: str, target: Target = "meters_z_up", remove_topstitch: bool = True,
                        triangle_budget: int = 60000) -> dict[str, object]:
        """Export thin cloth, keep the full OBJ and produce a verified, compact copy with a triangle report."""
        number(triangle_budget, 1, 100_000_000)
        full = scene.export(label, "obj")
        relative = next(item["file"] for item in full["files"] if item["file"].lower().endswith(".obj"))
        path = source(scene.root, relative)
        dest = scene.output("delivery", label, ".obj")
        result = compact(path, dest, target, drop_stitch=remove_topstitch)
        result["mesh"]["over_by"] = max(0, result["kept_triangles"]-triangle_budget)
        return {"source": relative, **result, **scene.manifest(dest.parent)}
