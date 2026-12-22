"""Build the Windows x64, CPython 3.12 bundle for local MCP submissions."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .package_plugin import ROOT, config, validate_interface
else:
    from package_plugin import ROOT, config, validate_interface

# These are the only project files carried into the upload outside the server.
ASSETS = (
    ".codex-plugin/plugin.json",
    "assets/logo.svg",
    "assets/icon.svg",
    "bridge/clo_bridge.py",
    "skills/clo3d/SKILL.md",
    "LICENSE",
)
LOCAL = {"mcpServers": {"clo3d-patterns": {
    "type": "stdio",
    "command": "py",
    "args": ["-3.12", "-I", "-S", "-B", "-X", "utf8", "${PLUGIN_ROOT}/server/run.py", "--backend", "auto"],
    "cwd": "${PLUGIN_ROOT}",
}}}


def runtime_file(path):
    # Keep package metadata, licenses and libraries. Skip installer records,
    # console launchers, editor integrations, COM demos and the upstream tests.
    if path.parts[0].endswith(".dist-info"):
        return path.name not in {"INSTALLER", "REQUESTED", "RECORD", "direct_url.json"}
    if path.parts[0] in {"adodbapi", "bin", "isapi", "pythonwin", "win32com", "win32comext"}:
        return False
    if any(p.lower() in {"test", "tests", "demos", "demo", "__pycache__"} for p in path.parts):
        return False
    return path.name != ".lock" and path.suffix.lower() not in {
        ".pyc", ".pyo", ".exe", ".pth", ".chm", ".bat", ".cmd", ".ps1", ".pyw",
    }


def check_members(archive):
    seen = set()
    expanded = 0
    for member in archive.infolist():
        name = member.filename
        key = unicodedata.normalize("NFC", name).casefold()
        parts = name.split("/")
        if (key in seen or "\\" in name or name.strip() != name or ":" in name or len(parts) > 20
                or any(p in {"", ".", ".."} for p in parts) or member.file_size > 100 * 1024**2
                or member.external_attr >> 28 != 8 or member.flag_bits & 1):
            raise ValueError(f"Invalid archive entry: {name}")
        expanded += member.file_size
        seen.add(key)
    if len(seen) > 5000 or expanded > 512 * 1024**2 or archive.testzip() is not None:
        raise ValueError("Invalid archive or exceeded directory size limits")
    return len(seen), expanded


def build(dest, dependencies, wheel):
    manifest = config(".codex-plugin/plugin.json")
    validate_interface(manifest)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    pin = config(".mcp.json")["mcpServers"]["clo3d-patterns"]["args"][1]
    if not pin.endswith("/" + wheel.name + "#sha256=" + digest):
        raise ValueError("The package pin does not match the wheel")
    output = dest / f"clo3d-mcp-openai-windows-{manifest['version']}.zip"
    with ZipFile(output, "w") as archive:
        def add(name, data):
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)

        for file in ASSETS:
            add(file, (ROOT / file).read_bytes())
        add(".mcp.json", (json.dumps(LOCAL, indent=2) + "\n").encode())
        add("server/run.py", (ROOT / "scripts/desktop_entry.py").read_bytes())
        with ZipFile(wheel) as package:
            for file in package.namelist():
                if not file.endswith("/"):
                    add("server/lib/" + file, package.read(file))
        for path in sorted(dependencies.rglob("*")):
            rel = path.relative_to(dependencies)
            if path.is_file() and runtime_file(rel):
                if path.is_symlink() or not path.resolve().is_relative_to(dependencies.resolve()):
                    raise ValueError(f"Linked library file: {rel}")
                add("server/lib/" + rel.as_posix(), path.read_bytes())

    if output.stat().st_size > 100_000_000:
        raise ValueError("Compressed archive exceeds 100 MB")
    with ZipFile(output) as archive:
        count, expanded = check_members(archive)
        print(f"{output.name}: {count} files, {output.stat().st_size} compressed, {expanded} expanded")
    return output


def main():
    if sys.platform != "win32":
        raise SystemExit("Use Windows x64 to build the Windows distribution.")
    version = config(".codex-plugin/plugin.json")["version"]
    dest = ROOT / "dist"
    wheel = dest / f"dpsley_clo3d_mcp-{version}-py3-none-any.whl"
    with tempfile.TemporaryDirectory() as temp:
        deps, lock = Path(temp) / "lib", Path(temp) / "requirements.txt"
        subprocess.run(["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "-o", str(lock)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["uv", "pip", "install", "--target", str(deps), "--link-mode", "copy", "--python",
                        "3.12", "--no-python-downloads", "--only-binary", ":all:", "--require-hashes",
                        "-r", str(lock)], cwd=ROOT, check=True)
        build(dest, deps, wheel)


if __name__ == "__main__":
    main()
