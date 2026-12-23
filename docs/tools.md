# Tool reference

Tools are grouped by the repeatable `--group` option. Use `--read-only` for operations marked Read. Indices start at zero. Lengths are in millimeters.

Some features require the bundled script or a newer CLO API. Check `session_info` for the connected host's capabilities.

## Inspect

| Tool | Access | Use |
| --- | --- | --- |
| `cloth_bounds` | Read | Read bounds in mm. If solver positions are unavailable, allow a temporary garment OBJ unless mesh_fallback=false. |
| `fabric_usage` | Read | Map every piece to a fabric index. Includes unused fabrics and unassigned pieces. |
| `find_seam_candidates` | Read | Rank unsewn outline edges by length after ease. Confirm orientation and intent before sewing. |
| `inspect_assembly` | Read | Find disconnected pieces, multiple stitches on the same span and unsewn edges. Open hems are normal. |
| `inspect_fabric` | Read | Read a fabric's name and properties. Include the detailed material record only on request. |
| `inspect_pattern` | Read | Inspect the exterior and internal edges with CLO lengths, grain, notches and hardware counts. |
| `inspect_placket` | Read | Separate sewn tacks from real buttons and holes. Check spacing and straightness of a vertical row. |
| `inspect_seams` | Read | Find length differences, including partial and reversed seams. Inspect ease before altering a piece. |
| `list_arrangements` | Read | List placement surfaces available on the current avatar. |
| `list_avatars` | Read | List avatar names and indices without exporting their geometry. |
| `list_colorways` | Read | List the garment's colorways and current selection. |
| `list_fabrics` | Read | List fabrics in the current colorway. |
| `list_patterns` | Read | List piece names and zero-based indices for the active project. |
| `list_topstitches` | Read | List topstitch styles that are available for assignment. |
| `match_edges` | Read | Check two live edges before sewing. Specify an inner index only for an internal shape. |
| `measure_edge_run` | Read | Sum an ordered run of adjacent edges such as a neckline or armhole. Supports crossing the start point. |
| `mesh_budget` | Read | Rank simulated pattern meshes by vertex count. CLO face counts may include quads. |
| `open_edges` | Read | Locate full or partial openings on one piece and measure each free span from its line start. |
| `pattern_bounds` | Read | Read a piece's 2D bounding box from CLO. |
| `pattern_diagram` | Write | Write an SVG index to the workspace. Cubic curves are drawn from handles. Check CLO before cutting. |
| `pattern_state` | Read | Read layer, grain, shrinkage, 2D position and arrangement for one piece. |
| `project_audit` | Read | Check seam resolution, open boundaries, connectivity and simulated mesh load together. |
| `session_info` | Read | Refresh the connection and report server, bridge and CLO versions, active project, workspace and capabilities. |

## Draft

| Tool | Access | Use |
| --- | --- | --- |
| `apply_plan` | Edit | Append panels with guides, verify CLO lengths, then sew. Defaults to preview. Save As precedes cutting. |
| `arrange_2d` | Edit | Arrange selected pieces on one strip in 2D only. Preview translations first. Unselected panels stay put. |
| `check_outline` | Read | Check a straight-sided pattern before cutting. Supply [x,y] pairs without repeating the first point. |
| `compare_seams` | Read | Compare two seam lengths. Positive ease means the second edge should be longer. |
| `cut_list` | Read | Estimate live cloth usage by fabric. Includes linear meters, cut areas, placements and optional cost. |
| `draft_pocket` | Read | Draft a patch pocket with clipped corners and a marked turnback. |
| `draft_skirt` | Read | Draft an A-line skirt with a separate waist and side zipper opening. Sweep is the total hem length. |
| `draft_trousers` | Read | Draft trousers or shorts with paired legs, a longer back fork and an open fly. Hem is circumference. |
| `draft_tshirt` | Read | Draft a knit tee with a measured sleeve cap, separate neck binding, four hem guides and all seams. |
| `draw_plan` | Write | Write a numbered SVG map offline. Cubic curves use their handles. Polylines show the control polygon. |
| `load_plan` | Read | Read a draft under the workspace and check its panel keys, line indices, shapes and seam lengths. |
| `nest_plan` | Read | Fit a draft to rolls without rotating panels. Set margins, cutting gap and horizontal or vertical repeats. |
| `preview_plan` | Read | Check a draft offline. Curved seams need a second check in CLO before sewing. |
| `print_plan` | Write | Print a plan at 1:1 as PDF on A4, A3, US Letter or one plotter sheet. Includes alignment crosses. |
| `resize_plan` | Read | Scale selected panels about their centers including all guides. Preserve indices and recheck ease. |
| `save_plan` | Write | Save a reusable draft as JSON in a new workspace folder. Includes the checks in the response. |
| `sew_batch` | Edit | Map keys to live piece indices. Check the entire seam sequence before making the first stitch. |
| `trace_plan` | Read | Recover an editable draft from live geometry. Lists skipped partial, turned and external seams. |
| `verify_plan` | Read | Match planned seams to actual groups. Detect missing, duplicated, reversed or out-of-tolerance pairs. |

## Edit

| Tool | Access | Use |
| --- | --- | --- |
| `add_internal` | Edit | Add a fold, inset, dart guide or closed internal shape. Returns its actual CLO edge indices. |
| `add_note` | Edit | Add a printable note at a pattern coordinate, such as a cut quantity or grain instruction. |
| `annotations` | Read | Read the cutting notes attached to one panel. |
| `assign_fabric` | Edit | Assign a fabric to selected panels. Read every assignment back from CLO. |
| `attach_band` | Edit | Cut and sew a hem band, cuff or facing with a center fold guide and optional negative ease. |
| `attach_pocket` | Edit | Add a clipped pocket to an existing piece. Top left is in global 2D mm. Five edges sew to an internal path. |
| `button_pairs` | Read | Ask CLO for actual button fasteners if the connected API supports them. |
| `convert_button_trims` | Edit | Replace one style of glued trims with CLO button heads or holes. Source trims are removed. |
| `create_pattern` | Edit | Create a named panel in mm. Corners are [x,y], curve controls are [x,y,2] or [x,y,3]. CLO closes it. |
| `duplicate_pattern` | Edit | Copy a panel with a 2D offset and optional horizontal flip. Check sewing on the copy. |
| `elastic` | Edit | Set elastic at one validated edge. A ratio of 90 contracts its target length by ten percent. |
| `fabric_color` | Edit | Change a fabric's PBR base color with a six-digit sRGB hex value, e.g. #58616A. |
| `fasten_buttons` | Edit | Preview or apply CLO's native garment-wide fastening. Requires a compatible CLO API and bridge. |
| `fit_map` | Edit | Display CLO's stress or strain overlay, or return to regular shading. |
| `flip_pattern` | Edit | Flip one piece horizontally or vertically in CLO. |
| `import_avatar` | Edit | Replace the active avatar with a workspace OBJ (mm), AVT or AVAC. CLO may display an import dialog. |
| `import_fabric` | Edit | Add a workspace ZFAB or JFAB to the open project's fabric list. |
| `move_pattern` | Edit | Move a pattern relative to its current position in the 2D layout, without redraping. |
| `offset_guides` | Edit | Offset an outline edge into parallel internal fold or pleat guides. Verify the resulting shape count. |
| `pattern_settings` | Edit | Set only the specified properties across selected panels. Validate all indices before writing. |
| `place_pattern` | Edit | Place on an avatar arrangement point. Relative placement and offset range from 0 to 100. |
| `release_pins` | Edit | Remove all temporary pins. This affects the entire open garment. |
| `rename_pattern` | Edit | Rename one pattern piece. |
| `seam_tape` | Edit | Stabilize or release an edge with seam tape. |
| `select_colorway` | Edit | Switch the active colorway by index. |
| `sew_edges` | Edit | Sew two outline or internal edges after a length check. Reverse the second edge by default. |
| `sew_partial` | Edit | Check or sew two outline intervals. Each interval uses increasing fractions from 0 to 1. |
| `show_avatar` | Edit | Show or hide the avatar in the 3D view. |
| `shrinkage` | Edit | Set the fabric's finished width and height in percent, without resizing the avatar. |
| `simulate` | Edit | Drape the scene by a bounded number of steps. Returns observed bounds before and after the solve. |
| `simulation_preset` | Edit | Switch simulation quality. Fast requests GPU simulation. |
| `tack_row` | Edit | Add a vertical row of short sewn connections at two sets of 2D coordinates. These are permanent seams. |
| `topstitch` | Edit | Add an existing CLO topstitch style to an outline edge. |
| `unfasten_buttons` | Edit | Release every fastener while keeping heads and holes. Saves a checkpoint first. |

## Files

| Tool | Access | Use |
| --- | --- | --- |
| `append_dxf` | Edit | Check an ASCII pattern DXF, then optionally append it to the active project through the script bridge. |
| `apply_pose` | Edit | Load a compatible POS pose on the current rigged avatar before arranging cloth. |
| `checkpoint` | Write | Save the live project to a new verified ZPRJ in the workspace. This may change CLO's active path. |
| `export_dxf` | Write | Export working patterns for CAD. Read the resulting block table back from the DXF file. |
| `export_fabric` | Write | Export one assigned fabric as a reusable ZFAB file. |
| `export_garment` | Edit | Write a reusable ZPAC. The native adapter saves a ZPRJ checkpoint first, which changes the active path. |
| `export_mesh` | Write | Export to a new folder. Defaults to thin welded cloth without the avatar. Returns files and byte counts. |
| `export_pose` | Write | Save the current rigged avatar pose to a workspace POS file. |
| `export_views` | Write | Write CLO's multiview snapshots to a new workspace folder and report files actually present. |
| `extract_garment` | Write | Copy the single ZPAC embedded in an existing ZPRJ. Works offline without modifying the project. |
| `garment_metadata` | Read | Read the current garment's information fields. Empty user fields are normal in a fresh document. |
| `inspect_archive` | Read | Inspect the contents of a workspace ZPRJ, ZPAC, AVT or ZFAB without unpacking it. |
| `inspect_dxf` | Read | Read ASCII DXF block names, sizes, layers and boundary spans without opening CLO. |
| `late_result` | Write | Collect a late response from this server after closing any CLO dialog. Never reruns the command. |
| `list_checkpoints` | Read | List recent ZPRJ checkpoints inside the workspace. No document is opened. |
| `load_garment` | Edit | Open a workspace garment after saving a checkpoint. Review any CLO import options in the app. |
| `new_project` | Edit | Save the current scene to a new checkpoint before starting an empty project. |
| `open_project` | Edit | Open a workspace ZPRJ, replacing the current project. Checkpoint unsaved work first. |
| `pending_commands` | Read | List receipts for commands that CLO took but did not finish before their timeout. |

## Fit

| Tool | Access | Use |
| --- | --- | --- |
| `apply_collision_profile` | Edit | Preview individual collision settings or a previous edit's restore data. Pass expected_revision and preview_only=false to write and verify. |
| `arrange_batch` | Edit | Resolve names or IDs on the current avatar. Reject the entire placement list if any point is missing. |
| `arrange_block` | Edit | Place a drafted tee, skirt or trousers using the created mapping. Check the preview against your avatar. |
| `arrangement_points` | Read | Find available avatar placement points by partial name and return their actual defaults. |
| `capture_placement` | Read | Record current named placements for later use with arrange_batch. Excludes free 3D moves. |
| `collision_settings` | Read | Read additional collision thickness in mm, particle distance, layer and revision. Select pieces or page the project. |
| `compare_colorways` | Edit | Capture the same views in each colorway and restore the active selection, including on failure. |
| `compare_fit` | Read | Compare largest closed body and cloth contours at common heights. Positive offset raises the garment. |
| `export_tech_pack` | Edit | Export CLO JSON and images. Native output may include a project, avatar and local paths. Inspect before sharing. |
| `fit_report` | Edit | Capture regular, stress and strain views and a local HTML gallery. Finish in return_to shading. |
| `measure_avatar` | Read | Slice an OBJ at named heights above the mesh floor, e.g. {"waist": 1020}. Report each contour in mm. |
| `measure_profile` | Read | Sweep a range of heights and find narrow and wide closed contours. Inspect landmark heights manually. |
| `preview_3d` | Write | Return one CLO snapshot directly in the MCP client. Full-size views stay in the workspace. |
| `reset_arrangement` | Edit | Checkpoint the current drape before restoring CLO's arrangement for all panels. |
| `set_collision_thickness` | Edit | Preview uniform additional collision thickness for 1–256 pieces. Apply with expected_revision and preview_only=false. Does not simulate. |
| `settle` | Edit | Simulate until outer bounds stabilize. Set mesh_fallback=true to allow a temporary OBJ per pass on older hosts. |
| `turntable` | Write | Ask CLO for a full turntable image sequence. Frame count depends on the bridge. |
| `viewport_thumbnail` | Write | Capture a CLO thumbnail and return the actual pixel dimensions. |

## Fabric

| Tool | Access | Use |
| --- | --- | --- |
| `apply_palette` | Edit | Preview a coordinated palette on the current colorway. Check indices and face links before applying. |
| `assign_map` | Edit | Apply a workspace image. The script bridge also supports normal, roughness, metalness and opacity maps. |
| `copy_colorway` | Edit | Copy a colorway. Unlink all properties by default so experiments stay independent. |
| `dress_fabric` | Edit | Preview or generate and apply a weave. PBR channels require the script bridge. Checkpoints before edits. |
| `estimate_mass` | Read | Estimate dry textile mass from cut_list area, grams per square meter and the number of plies. |
| `fabric_details` | Edit | Rename or describe a textile. Supply CLO fields such as Content or SupplierName. Physics stays separate. |
| `fabric_physics` | Edit | Preview a full JFAB physical record. Applying replaces the model and checkpoints the project first. |
| `fabric_width` | Edit | Set the print layout width in mm. Read back the width from the fabric data. |
| `link_material` | Edit | Link the back or edge to the front, or separate it for an independent color and material. |
| `make_weave` | Write | Write matching base color, tangent normal and roughness PNGs plus the repeat and yarn settings. |
| `material_summary` | Read | Read width in mm, face links, base colors, roughness, opacity and material types without thumbnails. |
| `preview_weave` | Read | See a seamless woven swatch as a PNG. Works offline without writing any files. |
| `rename_colorway` | Edit | Set and read back a colorway name via the script bridge. |
| `surface_finish` | Edit | Change only specified surface intensities in percent. Requires the script bridge. |

## Mesh

| Tool | Access | Use |
| --- | --- | --- |
| `compare_obj` | Read | Compare two mesh exports by triangle count, stitch cost, materials, dimensions and surface area. |
| `export_for_game` | Write | Export thin cloth, keep the full OBJ and produce a verified, compact copy with a triangle report. |
| `inspect_obj` | Read | Audit a workspace OBJ for count, size, UVs, normals, stitch cost and optional edge incidence. |
| `prepare_obj` | Write | Write a compact OBJ with selected groups, UVs and normals. Optionally rotate and scale for a DCC. |
