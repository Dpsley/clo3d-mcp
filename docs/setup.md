# Connecting a client

The server runs as a local stdio process. A separate bridge inside CLO performs the operations on the active document. The draft checks, PDF printer, swatches and OBJ measurements work without an open CLO session.

## Plugin installation

The [release page](https://github.com/Dpsley/clo3d-mcp/releases/tag/v0.1.2) includes the plugin ZIP and the equivalent `.plugin` file. Follow the [plugin instructions](../README.md#install-the-plugin) for the packaged integration. The following JSON and terminal commands are for manual registration.

If you see **Invalid plugin package**, import `clo3d-mcp-plugin-0.1.2.zip` directly. The archive root must contain `.codex-plugin/plugin.json`, `.claude-plugin/plugin.json`, `.mcp.json` and `skills/clo3d/SKILL.md`. A wheel, source tarball or Python script cannot be installed by a plugin importer.

The plugin uses `--backend auto`. To select one bridge explicitly, use the manual instructions below. If a freshly installed client cannot launch `uvx`, check its PATH and restart it. For the CLI installer, `codex mcp list` should include `clo3d-patterns`.

## Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. Run this command in a terminal.

   ```sh
   uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.1.2 clo-mcp --install-bridge
   ```

2. Open the printed Python file in CLO using **Edit → Python Script** and run it. Repeat this step after restarting CLO. The script uses the Python runtime supplied by the app.
3. Check connectivity with the following command.

   ```sh
   uvx --from git+https://github.com/Dpsley/clo3d-mcp@v0.1.2 clo-mcp --check
   ```

4. Add the server to your MCP client and restart the client if it does not refresh its tool list. Start with `session_info` and check the active project name.

## JSON client configuration

Merge this server into your existing `mcpServers` object.

```json
{
  "mcpServers": {
    "clo": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Dpsley/clo3d-mcp@v0.1.2", "clo-mcp"]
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
| Additional material maps, colorway creation and DXF append | Unavailable | Requires supporting API functions |
| Button pairing, fastening and partial edge sewing | Unavailable on the tested host | Detected at runtime on newer CLO versions |

The independent script has protocol and adapter tests. Live testing used the native adapter. macOS is unverified. A host without a supported main-thread event loop cannot run the script.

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

## Build a release

Keep the package and both plugin manifests on the same version. Update the versioned download links, then run

```sh
uv build --wheel
uv run --frozen python scripts/package_plugin.py --update-pin
uv run --frozen python -m unittest discover -s tests
uv build --sdist
```

Commit the resulting `.mcp.json` before tagging. Upload the exact wheel used to generate the pin. The ZIP and `.plugin` files in `dist/` are identical. Running the packaging script without `--update-pin` keeps the committed wheel reference.

See the [CLO Python API](https://developer.clo3d.com/python.html), [CLO API reference](https://developer.clo3d.com/list.html) and [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for the underlying interfaces.
