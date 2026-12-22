"""Rebuild the tool index from the same functions the MCP client sees."""

import asyncio
from pathlib import Path

from clo_mcp.server import GROUPS, build_server
from clo_mcp.session import Session
from clo_mcp.transport import Link


async def generate():
    scene = Session(Link())
    rows = ["# Tool reference", "", "Tools are grouped by the repeatable `--group` option. "
            "Use `--read-only` for operations marked Read. Indices start at zero. Lengths are in millimeters.", "",
            "Some features require the bundled script or a newer CLO API. "
            "Check `session_info` for the connected host's capabilities.", ""]
    for name in GROUPS:
        server = build_server(scene, [name])
        tools = await server.list_tools()
        rows += [f"## {name.title()}", "", "| Tool | Access | Use |", "| --- | --- | --- |"]
        for t in sorted(tools, key=lambda a: a.name):
            mode = "Read" if t.annotations.readOnlyHint else ("Edit" if t.annotations.destructiveHint else "Write")
            summary = " ".join(t.description.split()).replace("|", "&#124;")
            rows += [f"| `{t.name}` | {mode} | {summary} |"]
        rows.append("")
    return "\n".join(rows)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "docs" / "tools.md"
    path.write_text(asyncio.run(generate()), encoding="utf-8", newline="\n")
