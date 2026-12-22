"""Build the separate, conversation-only Pattern Desk archive."""
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .build_openai import check_members
    from .package_plugin import ROOT, validate_interface
else:
    from build_openai import check_members
    from package_plugin import ROOT, validate_interface

SOURCE = ROOT / "directory" / "pattern-desk"
SKILLS = ("finished-measurements", "fit-review", "garment-handoff", "match-checks", "seam-audit")
MANIFEST = ".codex-plugin/plugin.json"
PATHS = {MANIFEST, "assets/icon.svg", "assets/logo.svg", "PRIVACY.md", "README.md", "LICENSE"}
PATHS.update(f"skills/{name}/SKILL.md" for name in SKILLS)


def validate_upload(file):
    """Check release downloads and the single wrapper in GitHub source archives."""
    with ZipFile(file) as archive:
        files = [f for f in archive.namelist() if not f.endswith("/")]
        prefix = "" if MANIFEST in files else files[0].split("/")[0] + "/"
        if len(files) != len(PATHS) or set(files) != {prefix + rel for rel in PATHS}:
            raise ValueError("Unexpected content in the directory package")
        manifest = json.loads(archive.read(prefix + MANIFEST))
        if manifest["name"] != "pattern-desk" or manifest["skills"] != "./skills/":
            raise ValueError("Invalid directory plugin identity")
        if set(manifest) - {"name", "version", "description", "author", "homepage", "repository",
                            "license", "keywords", "skills", "interface"}:
            raise ValueError("Unexpected manifest fields")
        validate_interface(manifest)
        for skill in SKILLS:
            file = archive.read(f"{prefix}skills/{skill}/SKILL.md").decode().replace("\r\n", "\n")
            header = rf"^---\nname: {skill}\ndescription: [^:\n]{{1,1024}}\n---\n\s*# "
            if not re.match(header, file) or len(skill + ":pattern-desk") > 64:
                raise ValueError(f"Invalid skill metadata: {skill}")
        for path in PATHS:
            if archive.read(prefix + path) != (SOURCE / path).read_bytes():
                raise ValueError(f"File no longer matches source: {path}")
        return manifest


def build(dest: Path):
    sources = sorted(f for f in SOURCE.rglob("*") if f.is_file())
    if {p.relative_to(SOURCE).as_posix() for p in sources} != PATHS:
        raise ValueError("Review any unexpected directory files before packaging")
    manifest = json.loads((SOURCE / MANIFEST).read_bytes())
    version = manifest["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a release version")
    dest.mkdir(parents=True, exist_ok=True)
    file = dest / f"pattern-desk-openai-{version}.zip"
    with ZipFile(file, "w") as archive:
        for path in sources:
            if path.resolve() != path:
                raise ValueError("Linked files are not allowed")
            info = ZipInfo(path.relative_to(SOURCE).as_posix(), (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(file) as archive:
        check_members(archive)
    validate_upload(file)
    return file


if __name__ == "__main__":
    print(build(ROOT / "dist"))
