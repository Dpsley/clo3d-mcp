"""stdio entry point for the CLO pattern tools."""

from mcp.server.fastmcp import FastMCP

from .geometry import outline, seam_fit

mcp = FastMCP("CLO 3D", instructions="All pattern coordinates are in millimeters. Indices start at zero.")


@mcp.tool()
def check_outline(points: list[list[float]]) -> dict:
    """Check a straight-sided pattern before cutting. Supply [x,y] pairs without repeating the first point."""
    return outline(points)


@mcp.tool()
def compare_seams(reference_mm: float, other_mm: float, ease_mm: float = 0,
                  tolerance_mm: float = 1) -> dict:
    """Compare two seam lengths. Positive ease means the second edge should be longer."""
    return seam_fit(reference_mm, other_mm, ease_mm, tolerance_mm)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
