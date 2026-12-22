# CLO 3D MCP

A local MCP server for sewing patterns. Start with a flat outline and compare the edges you plan to sew, including any intentional ease.

```sh
uvx --from git+https://github.com/Dpsley/clo3d-mcp clo-mcp
```

The server uses stdio. The geometry tools work without a running CLO session.

| Tool | Example | Result |
| --- | --- | --- |
| `check_outline` | `[[0,0],[0,42],[362,42],[362,0]]` | A 152.04 cm² cuff with an 808 mm perimeter |
| `compare_seams` | 245 mm armhole, 251 mm sleeve cap, 6 mm of ease | 0 mm residual |

Coordinates are in millimeters. Edge zero connects the first two vertices. The last edge closes the outline.

## Development

```sh
uv sync
uv run python -m unittest discover -s tests
```

MIT license. Independent project, unaffiliated with CLO Virtual Fashion.
