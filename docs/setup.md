# Connecting a client

The server runs as a local stdio process. A separate bridge inside CLO performs the operations on the active document. The draft checks, PDF printer, swatches and OBJ measurements work without an open CLO session.

## Plugin installation

The [release page](https://github.com/Dpsley/clo3d-mcp/releases/tag/v0.2.1) includes the plugin ZIP and the equivalent `.plugin` file. Follow the [plugin instructions](../README.md#install-the-plugin) for the packaged integration. The following JSON and terminal commands are for manual registration.

If you see **Invalid plugin package**, import `clo3d-mcp-plugin-0.2.1.zip` directly. The archive root must contain `.codex-plugin/plugin.json`, `.claude-plugin/plugin.json`, `.mcp.json` and `skills/clo3d/SKILL.md`. A wheel, source tarball or Python script cannot be installed by a plugin importer.

The plugin uses `--backend auto`. Call `session_info` after starting the bundled script. This rechecks the available bridges, preferring the script. The server keeps the current connection while a late result is outstanding. To select one bridge explicitly, use the manual instructions below. If a freshly installed client cannot launch `uvx`, check its PATH and restart it. For the CLI installer, `codex mcp list` should include `clo3d-patterns`.

## Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. Run this command in a terminal.

   ```sh
   uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.2.1 clo-mcp --install-bridge
   ```

2. Open the printed Python file in CLO using **Edit → Python Script** and run it. Repeat this step after restarting CLO. The script uses the Python runtime supplied by the app.
3. Check connectivity with the following command.

   ```sh
   uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.2.1 clo-mcp --check
   ```

4. Add the server to your MCP client and restart the client if it does not refresh its tool list. Start with `session_info` and check the active project name.

### Check which versions are running

The MCP handshake, `clo-mcp --version` and the `server_version` field in `session_info` and `clo-mcp --check` identify the installed server. `bridge_version` identifies the script currently running in CLO. An adapter that provides no version returns `null` for this field.

After a server update, restart the MCP client if it still reports the previous release. Run the new script in CLO when you need an updated bridge. The 0.2.1 server works with an active 0.2.0 bridge.

## JSON client configuration

Merge this server into your existing `mcpServers` object.

```json
{
  "mcpServers": {
    "clo": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Dpsley/clo3d-mcp@v0.2.1", "clo-mcp"]
    }
  }
}
```

If the client cannot find `uvx`, use the absolute path printed by `Get-Command uvx` on Windows. Some clients use a different key for local servers. Keep the executable and arguments as separate entries.

## Existing native bridge

If [mcp-for-clo3d](https://github.com/ttiimmaacc/mcp-for-clo3d) is already running inside CLO, skip the script step. Append `--backend native` to the server command, including the connection check. In JSON, add `"--backend", "native"` after `"clo-mcp"`. Only one client should operate the native mailbox at a time. This project does not redistribute the native plugin.

| Capability | Native adapter | Bundled script |
| --- | --- | --- |
| Inspection, cutting, sewing, simulation, snapshots and mesh export | Exercised on Windows with CLO 2025.2.236 | Requires corresponding CLO Python functions |
| ZPAC handoff | Extracted from a verified project checkpoint | Direct export |
| Base texture and material colors | Supported | Supported |
| Additional collision thickness | Unavailable | `collision_settings`, `set_collision_thickness`, `apply_collision_profile` |
| Additional material maps, colorway creation and DXF append | Unavailable | Requires supporting API functions |
| Button pairing, fastening and partial edge sewing | Unavailable on the tested host | Detected at runtime on newer CLO versions |

Windows testing used CLO 2025.2.236 with both adapters. The script reported 24 panels and 66 seam groups in the test document. A four-panel edit was verified and reversed, with all 20 other values unchanged. macOS is unverified. A host without a supported main-thread event loop cannot run the script.

## Collision settings

Use `--group fit` for the collision tools and `--group inspect` for `session_info`. The packaged plugin includes both groups. A manual `--backend native` session stays on the native adapter. Select `auto` or `script` to use the bundled bridge.

The bridge verifies all collision values after an edit, including unselected pieces. If CLO clamps a value or modifies a linked panel, the bridge tries to restore the original settings and reports the result. Inspect the garment if rollback could not be verified. No collision command saves the project or advances the simulation. After a stale revision, read the current selection again. Keep a project checkpoint for changes in shape or drape.

## Reading cloth bounds

CLO versions differ in how they return `GetClothPositions`. The bridge checks both the return value and the older output-list signature. When neither yields data, automatic mode can read solver positions from an idle native adapter with the same live process ID. This exception is limited to bounds reads. The active bridge remains unchanged.

In script mode, `cloth_bounds` can measure a temporary thin OBJ using the named pattern groups. It excludes unrelated groups such as hardware, checks that all requested groups are present and removes the temporary directory after the call. The OBJ result reports exported mesh vertices. Use `mesh_fallback=false` to skip temporary exports. For repeated measurements in `settle`, the fallback defaults to off to avoid unnecessary disk activity.

## Workspace and recovery

- Set `CLO_MCP_WORKSPACE` in both the client and the CLO environment to use a different directory. The default is `~/Documents/CLO-MCP`. File arguments are paths relative to this directory with forward slashes.
- Use `--read-only` to exclude edits and exports. For small client tool lists, repeat `--group`. For example, `--group inspect --group fit` enables project checks, avatar measurements and placement.
- Set `CLO_MCP_HOME` on both sides only if you need a separate script mailbox. The native adapter reads `CLO3D_MCP_DIR` or the system temporary directory's `clo3d_mcp` subfolder.
- Keep one CLO instance per mailbox. Close pending dialogs in CLO. Use `pending_commands` and `late_result` after a timeout. Checkpoint before major edits. Save As can change the active document.
- Use trusted local files and clients. CLO can load resources referenced by project files. Review exports for private paths and assets before sharing. Neither bridge requires an HTTP listener.

## From source

```sh
git clone https://github.com/Dpsley/clo3d-mcp.git
cd clo3d-mcp
uv sync --frozen
uv run clo-mcp --list-tools
uv run python -m unittest discover -s tests
```

## OpenAI Platform

The [OpenAI desktop build](https://github.com/Dpsley/clo3d-mcp/releases/download/v0.2.1/clo3d-mcp-openai-windows-0.2.1.zip) is a Windows x64 package for organizations approved to submit local MCP servers. The server runs through the Windows Python launcher with CPython 3.12 x64. Runtime dependencies are included. The package does not install Python, CLO or any system service.

1. Check [desktop submission eligibility](https://developers.openai.com/plugins/deploy/desktop-only). For eligible organizations the portal labels the desktop path **Skills only**. Include the local server from the first upload.
2. Select the Windows ZIP itself. A warning that MCP configuration will be skipped means the submission would lose live CLO tools. Resolve eligibility before proceeding.
3. Review the [listing requirements](https://developers.openai.com/plugins/deploy/submission-errors) and test results. Confirm the publisher identity matches the supplied URLs. Upload validation and directory approval are separate steps.

To test a download, extract the package to an empty folder. From that folder run

```powershell
py -3.12 -I -S -B -X utf8 server/run.py --version
py -3.12 -I -S -B -X utf8 server/run.py --list-tools
py -3.12 -I -S -B -X utf8 server/run.py --backend auto --check
```

The first two commands work offline. For the last one, first open CLO with a compatible native bridge or run the included `bridge/clo_bridge.py` via **Edit → Python Script**. Review [privacy](privacy.md) and [terms](terms.md) before sharing projects or exports.

## Build a release

Keep the package and both plugin manifests on the same version. Update the versioned download links, then run

```sh
uv build --wheel
uv run --frozen python scripts/package_plugin.py --update-pin
uv run --frozen python -m unittest discover -s tests
uv build --sdist
```

On Windows with CPython 3.12 x64 installed, run `python scripts/build_openai.py` last. The script resolves libraries from the hashed lockfile in a temporary directory, copies runtime files and license notices, and checks the final ZIP against the documented archive limits.

Commit the resulting `.mcp.json` before tagging. Upload the exact wheel used to generate the pin. The ZIP and `.plugin` files in `dist/` are identical. Running the packaging script without `--update-pin` keeps the committed wheel reference.

See the [CLO Python API](https://developer.clo3d.com/python.html), [CLO API reference](https://developer.clo3d.com/list.html) and [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for the underlying interfaces.
