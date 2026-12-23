"""Read tools deliberately return small, addressable slices of the scene."""

from mcp.types import ToolAnnotations

from .geometry import seam_fit

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
EDIT = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def session_info() -> dict[str, object]:
        """Refresh the connection and report server, bridge and CLO versions, active project, workspace and capabilities."""
        return scene.status()

    @tool(annotations=READ)
    def list_patterns() -> dict[str, object]:
        """List piece names and zero-based indices for the active project."""
        return scene.query("get_pattern_list")

    @tool(annotations=READ)
    def inspect_pattern(piece: int, include_points: bool = True) -> dict[str, object]:
        """Inspect the exterior and internal edges with CLO lengths, grain, notches and hardware counts."""
        row = scene.book().piece(piece)
        if not include_points:
            for shape in [row, *row["internal"]]:
                for edge in shape["edges"]:
                    edge.pop("points")
                    edge.pop("types")
        return row

    @tool(annotations=READ)
    def pattern_state(piece: int) -> dict[str, object]:
        """Read layer, grain, shrinkage, 2D position and arrangement for one piece."""
        scene.index("pattern", piece)
        return scene.query("get_pattern_state", pattern_index=piece)

    @tool(annotations=READ)
    def pattern_bounds(piece: int) -> dict[str, object]:
        """Read a piece's 2D bounding box from CLO."""
        scene.index("pattern", piece)
        return scene.query("get_bounding_box", pattern_index=piece)

    @tool(annotations=READ)
    def inspect_seams(tolerance_mm: float = 2, piece: int | None = None,
                      issues_only: bool = True, offset: int = 0, limit: int = 25) -> dict[str, object]:
        """Find length differences, including partial and reversed seams. Inspect ease before altering a piece."""
        if not 0 <= offset or not 1 <= limit <= 100:
            raise ValueError("Use a non-negative offset and a limit between 1 and 100")
        r = scene.book().seam_report(tolerance_mm, piece, issues_only)
        r["total_rows"] = len(r["rows"])
        r["rows"] = r["rows"][offset:offset+limit]
        return r

    @tool(annotations=READ)
    def match_edges(piece_a: int, edge_a: int, piece_b: int, edge_b: int,
                    inner_a: int | None = None, inner_b: int | None = None,
                    ease_mm: float = 0, tolerance_mm: float = 1) -> dict[str, object]:
        """Check two live edges before sewing. Specify an inner index only for an internal shape."""
        book = scene.book()
        a, b = book.edge(piece_a, edge_a, inner_a), book.edge(piece_b, edge_b, inner_b)
        return {**seam_fit(a["mm"], b["mm"], ease_mm, tolerance_mm),
                "approximate": a["approximate"] or b["approximate"]}

    @tool(annotations=READ)
    def inspect_placket(piece: int, tolerance_mm: float = 1.5) -> dict[str, object]:
        """Separate sewn tacks from real buttons and holes. Check spacing and straightness of a vertical row."""
        if not 0 <= tolerance_mm <= 100:
            raise ValueError("Expected 0 to 100 mm")
        return scene.book().placket(piece, tolerance_mm)

    @tool(annotations=READ)
    def list_fabrics() -> dict[str, object]:
        """List fabrics in the current colorway."""
        return scene.query("get_fabric_list")

    @tool(annotations=READ)
    def inspect_fabric(fabric: int, full: bool = False) -> dict[str, object]:
        """Read a fabric's name and properties. Include the detailed material record only on request."""
        scene.index("fabric", fabric)
        row = scene.query("get_fabric_info", fabric_index=fabric)
        if not full:
            row.pop("fabric_info_json", None)
        return row

    @tool(annotations=READ)
    def fabric_usage() -> dict[str, object]:
        """Map every piece to a fabric index. Includes unused fabrics and unassigned pieces."""
        pieces = scene.query("get_pattern_list")["patterns"]
        fabrics = scene.query("get_fabric_list")["fabrics"]
        usage = {row["index"]: [] for row in fabrics}
        unknown = []
        for p in pieces:
            fabric = scene.query("get_fabric_for_pattern", pattern_index=p["index"])["fabric_index"]
            usage.get(fabric, unknown).append(p["index"])
        return {"fabrics": [{**f, "pieces": usage[f["index"]]} for f in fabrics],
                "unassigned": unknown}

    @tool(annotations=READ)
    def mesh_budget(vertex_limit: int = 30000) -> dict[str, object]:
        """Rank simulated pattern meshes by vertex count. CLO face counts may include quads."""
        data = scene.query("get_mesh_counts")
        counts = [{"piece": i, "vertices": int(r.get("Vertex Count", 0)),
                   "faces": int(r.get("Face Count", 0)), "mesh": r.get("Mesh Type")}
                  for i, r in enumerate(data["patterns"])]
        total = sum(v["vertices"] for v in counts)
        return {"vertices": total, "faces": sum(v["faces"] for v in counts),
                "over_by": max(0, total - vertex_limit),
                "pieces": sorted(counts, key=lambda x: -x["vertices"])}

    @tool(annotations=READ)
    def list_avatars() -> dict[str, object]:
        """List avatar names and indices without exporting their geometry."""
        return scene.query("get_avatars")

    @tool(annotations=READ)
    def list_colorways() -> dict[str, object]:
        """List the garment's colorways and current selection."""
        return scene.query("get_colorways")

    @tool(annotations=READ)
    def list_arrangements() -> dict[str, object]:
        """List placement surfaces available on the current avatar."""
        return scene.query("get_arrangement_list")

    @tool(annotations=READ)
    def list_topstitches() -> dict[str, object]:
        """List topstitch styles that are available for assignment."""
        return scene.query("list_topstitch_styles")

    @tool(annotations=READ)
    def cloth_bounds(mesh_fallback: bool = True) -> dict[str, object]:
        """Read bounds in mm. If solver positions are unavailable, allow a temporary garment OBJ unless mesh_fallback=false."""
        return scene.bounds(mesh_fallback)

    if scene.read_only:
        return

    @tool(annotations=WRITE)
    def pattern_diagram(label: str = "patterns", pieces: list[int] | None = None) -> dict[str, object]:
        """Write an SVG index to the workspace. Cubic curves are drawn from handles. Check CLO before cutting."""
        text = scene.book().drawing(pieces or [])
        path = scene.output("diagrams", label, ".svg")
        path.write_text(text, encoding="utf-8")
        return scene.manifest(path.parent)
