"""Build the two importable plugin files from a small, explicit file list."""

import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".codex-plugin/plugin.json",
    ".claude-plugin/plugin.json",
    ".mcp.json",
    ".agents/plugins/marketplace.json",
    "skills/clo3d/SKILL.md",
    "bridge/clo_bridge.py",
    "docs/setup.md",
    "docs/tools.md",
    "examples/pouch.json",
    "LICENSE",
    "README.md",
)


def config(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def validate_interface(manifest):
    """Enforce desktop importer checks that CLI installation alone can miss."""
    ui = manifest.get("interface")
    if not isinstance(ui, dict):
        raise TypeError("Missing interface")
    for field in ("capabilities", "defaultPrompt", "screenshots"):
        values = ui.get(field)
        if not isinstance(values, list) or not all(isinstance(s, str) and s.strip() for s in values):
            raise ValueError(f"interface.{field} must be a list of strings")
    if not ui["capabilities"]:
        raise ValueError("Declare the server's read and write capabilities")
    if len(ui["defaultPrompt"]) > 3 or any(len(s) > 512 for s in ui["defaultPrompt"]):
        raise ValueError("Invalid starter prompts")
    for path in ui["screenshots"]:
        if not path.startswith("./") or path[2:] not in FILES:
            raise ValueError(f"Screenshot missing from plugin: {path}")


def package(dest, *, update_pin=False):
    codex = config(".codex-plugin/plugin.json")
    claude = config(".claude-plugin/plugin.json")
    validate_interface(codex)
    name, version = codex["name"], codex["version"]
    if (name, version) != (claude["name"], claude["version"]):
        raise ValueError("Manifest names or versions differ")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("Invalid plugin name")
    metadata = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if f'version = "{version}"' not in metadata.splitlines():
        raise ValueError("Python and plugin versions differ")

    cfg = config(".mcp.json")
    args = cfg["mcpServers"]["clo3d-patterns"]["args"]
    if update_pin:
        wheel = ROOT / "dist" / f"dpsley_clo3d_mcp-{version}-py3-none-any.whl"
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        args[1] = f"{codex['repository']}/releases/download/v{version}/{wheel.name}#sha256={digest}"
        (ROOT / ".mcp.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    dest.mkdir(parents=True, exist_ok=True)
    outputs = [dest / f"{name}-plugin-{version}.zip", dest / f"{name}.plugin"]
    with tempfile.TemporaryDirectory() as temp:
        file = Path(temp) / "bundle.zip"
        with ZipFile(file, "w") as archive:
            for path in FILES:
                src = ROOT / path
                if src.resolve() != src or not src.is_file():
                    raise ValueError(f"Missing or linked plugin file: {path}")
                content = src.read_bytes()
                if path == "README.md":
                    text = content.decode("utf-8")
                    install = text.split("## Install the plugin", 1)[1].split("## Standalone MCP setup", 1)[0]
                    content = ("# CLO 3D MCP\n\n[Setup](docs/setup.md) · [Tools](docs/tools.md)\n\n"
                               "## Install the plugin" + install.rstrip() + "\n").encode()
                info = ZipInfo(path, (2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
        data = file.read_bytes()
    for output in outputs:
        output.write_bytes(data)
    return outputs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--update-pin", action="store_true", help="Pin the freshly built release wheel")
    for result in package(ROOT / "dist", **vars(cli.parse_args())):
        print(result)
