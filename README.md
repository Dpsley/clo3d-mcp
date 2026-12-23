# CLO 3D MCP

Draft garments from measurements, sew them in CLO and verify the actual seam lengths through the Model Context Protocol.

[Pattern Desk website](https://clo3d-mcp.gauzyagate7.chatgpt.site/en.html) · [Tool reference](docs/tools.md) · [Client setup](docs/setup.md) · [Releases](https://github.com/Dpsley/clo3d-mcp/releases)

![A draped teal tee and its triangular simulation mesh](examples/tee.png)

Five panels, 15 seams, 13,569 triangles. This tee was drafted through MCP, simulated in CLO and [rendered in Blender](examples/render_tee.py). The colors and lighting are part of the render.

## Pattern Desk for the OpenAI directory

[Pattern Desk](https://github.com/Dpsley/clo3d-mcp/tree/main/directory/pattern-desk) is a separate, skills-only package. Its five skills review measurements, seam lengths, plaid matching, fit photos and sample changes in a conversation. It cannot control CLO. Download the [directory ZIP](https://github.com/Dpsley/clo3d-mcp/releases/download/pattern-desk-v0.1.4/pattern-desk-openai-0.1.4.zip) or run `python scripts/package_directory.py`. The release tag contains just this package, so its GitHub source ZIP has the same plugin files.

## Install the plugin

For an approved **OpenAI Platform** desktop submission, use [clo3d-mcp-openai-windows-0.2.1.zip](https://github.com/Dpsley/clo3d-mcp/releases/download/v0.2.1/clo3d-mcp-openai-windows-0.2.1.zip). It bundles the server and its libraries for Windows x64 with Python 3.12. [Local MCP submissions](https://developers.openai.com/plugins/deploy/desktop-only) require organization approval. The following instructions cover personal installation.

Download [clo3d-mcp-plugin-0.2.1.zip](https://github.com/Dpsley/clo3d-mcp/releases/download/v0.2.1/clo3d-mcp-plugin-0.2.1.zip) and import the ZIP in your plugin manager. Use [clo3d-mcp.plugin](https://github.com/Dpsley/clo3d-mcp/releases/download/v0.2.1/clo3d-mcp.plugin) if it asks for a `.plugin` file. Both contain the same files. GitHub's automatic source archives are for development.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. The client must be able to run `uvx` on its PATH. On the first run, it downloads the matching server wheel from GitHub Releases and resolves Python dependencies.

To install directly from GitHub in Codex CLI, run these two commands instead of importing the ZIP.

```sh
codex plugin marketplace add Dpsley/clo3d-mcp --ref v0.2.1
codex plugin add clo3d-mcp@dpsley
```

Open `bridge/clo_bridge.py` from the extracted download in CLO under **Edit → Python Script** and run it once per CLO session. You can also [download just the bridge](https://github.com/Dpsley/clo3d-mcp/releases/download/v0.2.1/clo_bridge.py). The native adapter can handle many operations on its own. For per-panel collision control, run the included script and call `session_info`.

Start a new chat and ask for the active CLO project and version. The plugin checks for the bundled script first, then a live native bridge. It keeps that choice for the server process. If you started a native bridge after the client, restart the client. If the project already has a manual MCP entry, use only one connection at a time.

## Standalone MCP setup

Use this path for clients without plugin support.

Use Python 3.10+ and [uv](https://docs.astral.sh/uv/). Copy the bundled script to the workspace.

```sh
uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.2.1 clo-mcp --install-bridge
```

In CLO on Windows, open the printed file with [Edit → Python Script](https://developer.clo3d.com/python.html) and run it once per session. Keep CLO open. The [script](bridge/clo_bridge.py) runs on the application's event loop.

```sh
uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.2.1 clo-mcp --check
```

Register the stdio server with your client. For Codex, run

```sh
codex mcp add clo-patterns -- uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.2.1 clo-mcp
```

If you already run a compatible native CLO bridge, append `--backend native` to both commands. That adapter uses the existing bridge's local mailbox. Don't start a second listener on that mailbox. Append `--read-only` for inspection without editing or file export.

To load fewer tools, append `--group inspect --group draft` or combine any of `inspect`, `draft`, `edit`, `files`, `fabric`, `fit` and `mesh`. Run `clo-mcp --list-tools` to see the selected tools offline.

## Cut and sew a pouch

Open a spare CLO project. Pass the contents of [pouch.json](examples/pouch.json) as the `plan` argument to `preview_plan`. It checks two panels and five seams offline. Edge 0 on each panel stays open.

Pass the same plan to `apply_plan` with `apply=true`. The server saves a checkpoint, cuts both pieces, adds the fold guides and reads back the edge positions before sewing. Run `inspect_seams` to verify the result. If an operation stops partway through, inspect the reported piece indices before retrying. CLO does not supply an atomic undo for a multi-step draft.

Use `trace_plan` to recover an existing cut. It lists partial or turned seams that need manual work. `resize_plan` scales the outlines and their guides, then reports where the new sizes no longer match. Curved seams use CLO's arc lengths before stitching.

Use `print_plan` for one-to-one PDF output. Choose `a4`, `a3`, `letter` or `plotter`. The default tiled layout uses 12 mm of overlap. Choose **Actual size** in the [print dialog](https://helpx.adobe.com/uk/acrobat/desktop/print-documents/set-up-and-print-pdfs/page-size.html), measure the 100 mm rule and align the crosses. The printer accepts straight lines and cubic Béziers. It does not add seam allowances.

## Draft from measurements

Start with `draft_tshirt`, `draft_trousers`, `draft_skirt` or `draft_pocket`. All dimensions are in millimeters. The templates produce a plan that you can edit before cutting. They are fitting blocks without seam allowances. Arrange them on the intended avatar before simulation.

For a tee, try a 980 mm chest, 100 mm total ease, 450 mm shoulder span and 225 mm sleeve length. The sleeve cap is solved against the armhole curves. The neck binding is cut to 94% of the neckline by default. After `apply_plan`, pass its `created` mapping to `verify_plan` as `pieces` along with the original plan. It checks edge identities, stitching direction and the residual length after easing. The ordinary `inspect_seams` report shows raw length differences.

![Numbered front, back, sleeves and neck binding from draft_tshirt](examples/tee.svg)

This layout uses `draft_tshirt`, `nest_plan` and `draw_plan`. Numbers inside panels identify the pieces. Circles identify the edges on each piece. Dashed lines mark folds.

## Drape the tee

1. Load a compatible avatar and check `arrangement_points`. The placement preset looks for torso, upper arm and collar points by name.
2. Run `arrange_block` with `block="tshirt"` and the piece mapping returned by `apply_plan`. Review the placements, then run with `apply=true`. Left and right refer to the wearer.
3. Use `preview_3d` to check the initial placement. `settle` advances the simulation in short runs until the bounding box stabilizes or the step budget is spent.
4. Inspect the result with `fit_report`. Adjust placements with `arrange_batch` and keep useful ones with `capture_placement`.

## First fitting

1. Call `session_info`, then `list_patterns`. Indices start at zero.
2. Use `pattern_diagram` to label the edges. Bézier paths use their handles. Other curve types show the control polygon. Use `inspect_pattern` for the actual arc lengths.
3. Compare a 245 mm armhole and a 251 mm sleeve cap with `compare_seams(245, 251, 6)`. The residual is zero because the sleeve includes 6 mm of ease.
4. Run `inspect_seams` to check partial and reversed seams. Check whether a mismatch represents deliberate ease.
5. Use `mesh_budget` to find dense pieces and `export_views` for front, back and side views. `export_mesh` writes thin garments without their avatars by default.

`check_outline` and `compare_seams` also work offline. For example, `[[0,0],[0,42],[362,42],[362,0]]` is a cuff with an 808 mm perimeter. Do not repeat the first vertex.

## Adjust contact between panels

For a waistband that catches on a tucked shirt, inspect the front panels before changing the entire garment. Use the bundled script and the `fit` group. In `session_info`, look for `collision_read` and `collision_write`. All values here are millimeters. The [CLO collision setting](https://support.clo3d.com/hc/en-us/articles/115002798068-Adjust-Collision-Thickness) controls contact during simulation. It leaves rendered fabric thickness alone.

1. Read `collision_settings` with `{"pieces":[1,2]}`. Check the panel names, layers, particle distances and existing values. Without a selection the tool pages through the project.
2. Preview `set_collision_thickness` with `{"pieces":[1,2],"thickness_mm":3.5}`. Check the proposed changes.
3. To apply, send the same arguments with `"preview_only":false` and the returned `revision` as `expected_revision`. The bridge checks every panel after writing. Save the returned `restore` object.
4. Simulate a short pass and inspect the fit. To undo the thickness edit, pass the `restore` object to `apply_collision_profile`, review the preview, then repeat with `"preview_only":false`. This restores the settings. Re-simulate to evaluate the drape.

Use `apply_collision_profile` to set different distances in one edit, for example `{"settings":[{"piece":1,"thickness_mm":3.5},{"piece":2,"thickness_mm":4}]}`. The server accepts 1–256 distinct indices and 0–100 mm per piece. The revision covers the document name and path, pattern order, names and collision values. It cannot detect every geometry change. Review the active project and selection after opening or editing a garment.

## Working in CLO

| Task | Tools |
| --- | --- |
| Pattern cutting | `create_pattern`, `duplicate_pattern`, `move_pattern`, `flip_pattern`, `add_internal`, `add_note` |
| Layout | `nest_plan`, `draw_plan`, `cut_list`, `arrange_2d` |
| Construction | `attach_pocket`, `attach_band`, `offset_guides`, `tack_row`, `sew_edges`, `topstitch`, `elastic`, `seam_tape` |
| Inspection | `project_audit`, `inspect_assembly`, `open_edges`, `find_seam_candidates`, `measure_edge_run`, `inspect_placket` |
| Fit | `place_pattern`, `pattern_settings`, `shrinkage`, `simulate`, `release_pins`, `fit_map` |
| Materials | `import_fabric`, `assign_fabric`, `fabric_color`, `fabric_usage`, `select_colorway` |
| Delivery | `checkpoint`, `open_project`, `export_views`, `export_mesh`, `export_fabric` |

For a patch pocket, give `attach_pocket` a host piece index and the global 2D coordinates of the top left corner. It checks the pocket path against the host outline, creates a separate panel and sews the lower five edges. Place it in 3D before simulating. Use `inspect_assembly` to identify disconnected pieces and overlapped seams.

`button_pairs` reports actual fastening only when the connected API supports it. A sewn tack is never counted as a button. `fasten_buttons` previews by default. CLO 2025.2 does not expose the newer fastening calls through the tested bridge.

## Fabrics

Read `material_summary` and separate the back with `link_material` before applying independent face colors. `apply_palette` previews the changes and reads each color back after applying it. `fabric_physics` requires a complete set of values because CLO replaces the physical model. Use a measured fabric when those values are unknown. The reported weight and thickness do not establish that the drape is right.

For a repeating textile, pass `{"spec":{"pattern":"herringbone","ground":"#554E44","yarn":"#918C78","repeat_mm":24}}` to `preview_weave`. The client receives an image. `make_weave` writes matching color, normal and roughness maps. Use `dress_fabric` with `use_pbr=false` for the base map alone on the native adapter.

## Measure an avatar

`measure_avatar` takes an OBJ in the workspace and a map of sample heights. For a Y-up avatar in millimeters, try `{"file":"body.obj","heights_mm":{"waist":1040,"chest":1280}}`. Set `up="Z"` and `units_to_mm=1000` for a Z-up mesh in meters. Heights start at the lowest referenced vertex unless you supply `floor_mm`.

Use `measure_profile` to locate landmarks first. Arms and legs can appear as separate contours. Each closed contour has a tape measurement around its convex hull and a separate surface length. `compare_fit` compares circumferences on aligned meshes. A positive difference alone cannot rule out clipping.

## Game meshes

`inspect_obj` separates garment triangles from groups named `Topstitch_*`. It also reports missing UVs and normals, degenerate triangles, bounds and optional edge incidence. UVs outside the unit square can be intentional.

Use `export_for_game` to keep the full export and make a second, compact OBJ. The default removes geometric topstitch groups and converts Y-up millimeters to Z-up meters. For centimeters use `target="centimeters_z_up"`. Use `prepare_obj` on an existing file to specify its units and vertical offset. Both tools copy supported maps found alongside the OBJ and report unresolved references. They do not bake stitches or create skin weights.

### Measuring the drape

`cloth_bounds` reports the source of the measurement. Solver positions and exported mesh vertices can have different counts at seams. If the Python API returns no positions, `auto` can read them through a native adapter in the same CLO process. Without that adapter, the tool measures the faces in a temporary garment OBJ and removes it. Pass `mesh_fallback=false` to skip this step. The iterative `settle` tool uses temporary OBJs only when explicitly enabled.

If a CLO build cannot expose its weld setting to Python, `export_mesh` returns the files with a warning. Verify the seam topology before using the mesh in production.

## CAD and fitting reviews

Use `export_dxf` for AAMA, ASTM or Gerber-compatible output. `inspect_dxf` reads CLO-style block names and layer 1 spans from ASCII files. For an on-screen check, `preview_3d` sends one of the four CLO views to the client. `fit_report` and `compare_colorways` save local HTML galleries and flag byte-identical frames.

`export_tech_pack` writes CLO's native JSON and supporting files. Review this directory before sharing. It can contain project archives, avatars, images and machine-specific paths. CLO may change the active document to the exported project.

## Checkpoints and handoff

`new_project` saves a ZPRJ before clearing the scene. Find earlier copies with `list_checkpoints`. `extract_garment` reads one embedded ZPAC from a workspace project without opening it. `export_garment` does the same for the active document on the native adapter. Its Save As step changes the active path.

If a command takes too long, check CLO for a dialog. Use `pending_commands` and `late_result` with the returned ticket to collect a delayed reply. Never repeat an edit until you know its outcome.

## Files and compatibility

Outputs go to new folders under `~/Documents/CLO-MCP`. Set `CLO_MCP_WORKSPACE` in both CLO and the server to choose another folder. A checkpoint uses Save As, so check the active path before saving again. A timeout does not retry the command. Look for an open dialog before continuing.

Both the bundled script and the native adapter have been exercised in CLO 2025.2.236 on Windows. Live script checks covered a 24-panel garment, collision edits and restoration, seam geometry, mesh counts and OBJ export. Neither connection exposes a generic Python execution command or opens a network port. Trust only local clients you want to operate your CLO session.

## Development

```sh
uv sync
uv run python -m unittest discover -s tests
```

MIT license. Independent project, unaffiliated with CLO Virtual Fashion.
