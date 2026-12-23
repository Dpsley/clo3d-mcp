"""Local stdio entry point. Listing and installing the tools do not require CLO."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import (
    __version__,
    archive,
    arrangement,
    assembly,
    blocks,
    cad,
    collision,
    construction,
    delivery,
    diagram,
    edit,
    files,
    inspection,
    marker,
    measure,
    mesh,
    plan,
    printout,
    proofs,
    textile,
    weave,
)
from .geometry import outline, seam_fit
from .session import Session, workspace
from .transport import BridgeError, Link, active_backend


def geometry_tools(mcp, scene):
    @mcp.tool(annotations=inspection.READ)
    def check_outline(points: list[list[float]]) -> dict[str, object]:
        """Check a straight-sided pattern before cutting. Supply [x,y] pairs without repeating the first point."""
        return outline(points)

    @mcp.tool(annotations=inspection.READ)
    def compare_seams(reference_mm: float, other_mm: float, ease_mm: float = 0,
                      tolerance_mm: float = 1) -> dict[str, object]:
        """Compare two seam lengths. Positive ease means the second edge should be longer."""
        return seam_fit(reference_mm, other_mm, ease_mm, tolerance_mm)


GROUPS = {
    "inspect": (inspection.register, assembly.register),
    "draft": (geometry_tools, blocks.register, plan.register, marker.register, diagram.register, printout.register),
    "edit": (edit.register, construction.register),
    "files": (files.register, archive.register, cad.register),
    "fit": (measure.register, proofs.register, arrangement.register, collision.register),
    "fabric": (textile.register, weave.register),
    "mesh": (mesh.register, delivery.register),
}


def build_server(scene, groups=None):
    mcp = FastMCP("CLO 3D", instructions=(
        "Use millimeters and zero-based indices. Inspect the active document before editing. "
        "Preview drafts and protect unsaved changes. Never replay a timed-out edit automatically."
    ))
    # FastMCP 1.x otherwise advertises the SDK version during initialize.
    mcp._mcp_server.version = __version__
    for name in dict.fromkeys(groups or GROUPS):
        for register in GROUPS[name]:
            register(mcp, scene)
    return mcp


def bridge_source():
    here = Path(__file__).resolve().parent
    bundled = here / "clo_bridge.py"
    if bundled.is_file():
        return bundled
    return here.parents[1] / "bridge" / "clo_bridge.py"


def install_bridge(directory):
    folder = Path(directory).expanduser().resolve()
    body = bridge_source().read_bytes()
    path = folder / f"clo_bridge-{__version__}.py"
    folder.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != body:
            raise FileExistsError("A different bridge already exists. Select another directory.")
    else:
        with path.open("xb") as out:
            out.write(body)
    return path


def main():
    parser = argparse.ArgumentParser(description="CLO 3D pattern and fitting server")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--backend", choices=("script", "native", "auto"),
                        default=os.environ.get("CLO_MCP_BACKEND", "script"))
    parser.add_argument("--workspace", type=Path, help="Override the local input and output directory")
    parser.add_argument("--group", choices=list(GROUPS), action="append",
                        help="Expose only these groups. Repeat to combine them. Defaults to all.")
    parser.add_argument("--read-only", action="store_true", help="Exclude editing and file output tools")
    cmd = parser.add_mutually_exclusive_group()
    cmd.add_argument("--check", action="store_true", help="Check the active CLO link and exit")
    cmd.add_argument("--list-tools", action="store_true", help="List tools as JSON without connecting to CLO")
    cmd.add_argument("--install-bridge", nargs="?", const="", metavar="DIR",
                     help="Copy the bundled CLO script into DIR or the workspace bridge folder")
    args = parser.parse_args()
    root = (args.workspace or workspace()).expanduser().resolve()
    try:
        if args.install_bridge is not None:
            dest = install_bridge(args.install_bridge or root / "bridge")
            print(f"Open this file in CLO using Edit > Python Script and run it once per session.\n{dest}")
            return
        backend = active_backend() if args.backend == "auto" else args.backend
        scene = Session(Link(backend), root=root, read_only=args.read_only, auto=args.backend == "auto")
        if args.check:
            print(json.dumps(scene.status(), indent=2))
            return
        mcp = build_server(scene, args.group)
        if args.list_tools:
            print(json.dumps([{"name": t.name, "description": t.description,
                               "read_only": t.annotations.readOnlyHint}
                              for t in asyncio.run(mcp.list_tools())], indent=2))
            return
        mcp.run(transport="stdio")
    except (OSError, ValueError, BridgeError) as error:
        print(f"clo-mcp: {error}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
