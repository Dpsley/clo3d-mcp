"""Refresh the README example from the public default block."""

from pathlib import Path

from clo_mcp.blocks import tee
from clo_mcp.diagram import plan_map
from clo_mcp.marker import nested, Roll
from clo_mcp.plan import Plan

root = Path(__file__).resolve().parents[1]
block = tee(980, 680, 450, 184, 225, 340, 100, 240, .94)
draft = Plan.model_validate(block["plan"])
marker = nested(draft, Roll(width_mm=1560, margin_mm=28, gap_mm=32))
placed = Plan.model_validate(marker["plan"])
svg = plan_map(placed, "Crew neck tee")
(root / "examples/tee.svg").write_text(svg, encoding="utf-8", newline="\n")
