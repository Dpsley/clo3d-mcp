"""stdio entry point for the CLO pattern tools."""

import argparse
import os

from mcp.server.fastmcp import FastMCP

from .geometry import outline, seam_fit
from . import inspection, files, edit, plan, blocks, marker, diagram, mesh, delivery, measure
from .session import Session
from .transport import Link

mcp = FastMCP("CLO 3D", instructions="All pattern coordinates are in millimeters. Indices start at zero.")


@mcp.tool(annotations=inspection.READ)
def check_outline(points: list[list[float]]) -> dict:
    """Check a straight-sided pattern before cutting. Supply [x,y] pairs without repeating the first point."""
    return outline(points)


@mcp.tool(annotations=inspection.READ)
def compare_seams(reference_mm: float, other_mm: float, ease_mm: float = 0,
                  tolerance_mm: float = 1) -> dict:
    """Compare two seam lengths. Positive ease means the second edge should be longer."""
    return seam_fit(reference_mm, other_mm, ease_mm, tolerance_mm)


def main():
    parser = argparse.ArgumentParser(description="CLO 3D pattern and fitting server")
    parser.add_argument("--backend", choices=("script", "native"),
                        default=os.environ.get("CLO_MCP_BACKEND", "script"))
    parser.add_argument("--read-only", action="store_true", help="Only expose inspection and geometry tools")
    parser.add_argument("--check", action="store_true", help="Check the active CLO link and exit")
    args = parser.parse_args()
    scene = Session(Link(args.backend), read_only=args.read_only)
    if args.check:
        import json
        print(json.dumps(scene.status(), indent=2))
        return
    inspection.register(mcp, scene)
    files.register(mcp, scene)
    edit.register(mcp, scene)
    plan.register(mcp, scene)
    blocks.register(mcp, scene)
    marker.register(mcp, scene)
    diagram.register(mcp, scene)
    mesh.register(mcp, scene)
    delivery.register(mcp, scene)
    measure.register(mcp, scene)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
