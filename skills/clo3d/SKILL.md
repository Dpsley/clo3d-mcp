---
name: clo3d
description: Use for garment design in CLO 3D, including sewing patterns, avatar measurements, seam checks, drape simulation, fabric changes, and garment export.
---

# CLO 3D

Call `session_info` before editing. Check the active document, bridge capabilities and workspace. If CLO is offline, work with a draft or an exported file and label the result accordingly. The plugin includes `bridge/clo_bridge.py` for CLO's Python Script window. A working native bridge can run on its own.

## Draft and fit

- Use millimeters for pattern dimensions. Check the avatar and intended ease. State the finished dimensions before cutting.
- Start from `draft_tshirt`, `draft_trousers`, `draft_skirt` or `draft_pocket` when appropriate. Use `preview_plan` to check the edited cut. Keep intentional ease separate from sewing mistakes.
- Checkpoint substantial changes. `apply_plan` with `apply=true` saves a checkpoint and adds pieces to the active project. Save As may change the document path.
- Recheck piece and edge indices after changing an outline. Inspect sewing direction and seam lengths with `inspect_seams`. Leave intentional openings alone.
- For contact problems, inspect `collision_settings` and the active piece names with the bundled script. Preview `set_collision_thickness` or `apply_collision_profile` on the smallest useful selection. Apply only with the current revision and explicit write intent. Keep the returned restore data and check the new drape after a short simulation.
- Arrange on the avatar before running `simulate` in small batches. Inspect front, side and back views using `preview_3d` or `export_views`. Check the seat and crotch on trousers, and the neckline, armholes and cuffs on shirts. For a seated garment, inspect it on a seated avatar when available.

## Hand off

Run `project_audit` and check `mesh_budget` before exporting. Use unique workspace-relative file names. Verify the files and report unresolved issues. If a command times out, check `pending_commands` and `late_result` before retrying. Do not replay an edit whose outcome is unknown.
