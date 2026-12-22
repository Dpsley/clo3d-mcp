"""Small, periodic weave studies. The tile repeats on full yarn boundaries."""

import zlib
from math import cos, sin, tau
from struct import pack
from typing import Literal

from mcp.server.fastmcp import Image
from pydantic import Field

from .inspection import EDIT, READ, WRITE
from .plan import Model
from .textile import Color, require, texture


class Weave(Model):
    pattern: Literal["plain", "twill", "herringbone", "gingham", "pinstripe", "windowpane", "plaid"] = "gingham"
    ground: Color = "#E8E1CF"
    yarn: Color = "#36556B"
    accent: Color = "#9E4F38"
    repeat_mm: float = Field(default=30, ge=2, le=500)
    threads: Literal[32, 64, 96, 128, 192, 256] = 64
    relief: float = Field(default=.24, ge=0, le=.7)
    roughness: float = Field(default=.78, ge=.05, le=.98)
    normal_y: Literal["up", "down"] = "up"


def _block(code, body):
    return pack(">I", len(body)) + code + body + pack(">I", zlib.crc32(code+body))


def png(n, size_mm, pixels):
    if len(pixels) != n*n*3:
        raise ValueError("RGB tile size mismatch")
    ppm = round(n*1000/size_mm)
    raw = b"".join(b"\0"+pixels[k:k+n*3] for k in range(0, len(pixels), n*3))
    return (b"\x89PNG\r\n\x1a\n" + _block(b"IHDR", pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + _block(b"pHYs", pack(">IIB", ppm, ppm, 1)) + _block(b"IDAT", zlib.compress(raw, 6))
            + _block(b"IEND", b""))


def _thread(pattern, k, count, warp):
    t = k*32//count
    if pattern in ("plain", "twill", "herringbone"):
        return int(warp)
    if pattern == "gingham":
        return int(t < 16)
    if pattern == "pinstripe":
        return 1 if warp and t in (0, 2) else 0
    if pattern == "windowpane":
        return 1 if t in (0, 1) else 0
    if t in (3, 21):
        return 2
    return int(7 <= t < 14 or 17 <= t < 19 or t >= 29)


def _over(pattern, i, j):
    if pattern == "twill":
        return (i+j) % 4 < 2
    if pattern == "herringbone":
        return (min(i % 16, 15-i % 16)+j) % 4 < 2
    return (i+j) % 2 == 0


def tiles(spec: Weave, base_only=False):
    colors = [bytes.fromhex(c.lstrip("#")) for c in (spec.ground, spec.yarn, spec.accent)]
    count, samples = spec.threads, 4
    n = count*samples
    buffers = {"base": bytearray()}
    if not base_only:
        buffers.update(normal=bytearray(), roughness=bytearray())
    # Cache the complete yarn cell, including the direction of its normal.
    cells = {}
    for warp in (True, False):
        for index, rgb in enumerate(colors):
            for y in range(samples):
                row = {k: bytearray() for k in buffers}
                for x in range(samples):
                    a, b = (x, y) if warp else (y, x)
                    phase = tau*(a+.5)/samples
                    height = -.5*cos(phase)+.5
                    shade = (.88+.12*height)*(.98+.02*cos(tau*(b+.5)/samples))
                    row["base"].extend(round(c*shade) for c in rgb)
                    if base_only:
                        continue
                    slope = -spec.relief*sin(phase)
                    dx, dy = (slope, 0) if warp else (0, slope)
                    if spec.normal_y == "up":
                        dy = -dy
                    strength = 1/(1+dx*dx+dy*dy)**.5
                    row["normal"].extend(round(127.5*(1+v*strength)) for v in (dx, dy, 1))
                    rough = round(255*min(1, spec.roughness+.05*(1-height)))
                    row["roughness"].extend([rough]*3)
                cells[warp, index, y] = row
    for j in range(count):
        courses = []
        for i in range(count):
            warp = _over(spec.pattern, i, j)
            courses.append((warp, _thread(spec.pattern, i if warp else j, count, warp)))
        for y in range(samples):
            for key, dest in buffers.items():
                dest.extend(b"".join(cells[warp, index, y][key] for warp, index in courses))
    return {key: png(n, spec.repeat_mm, data) for key, data in buffers.items()}


def register(server, scene):
    @server.tool(annotations=READ)
    def preview_weave(spec: Weave) -> Image:
        """See a seamless woven swatch as a PNG. Works offline without writing any files."""
        return Image(data=tiles(spec, True)["base"], format="png")

    if scene.read_only:
        return

    @server.tool(annotations=WRITE)
    def make_weave(spec: Weave, label: str = "Weave") -> dict[str, object]:
        """Write matching base color, tangent normal and roughness PNGs plus the repeat and yarn settings."""
        folder = scene.new_folder("weaves", label)
        files = {}
        for channel, pixels in tiles(spec).items():
            file = folder / (channel+".png")
            file.write_bytes(pixels)
            files[channel] = file.relative_to(scene.root).as_posix()
        (folder / "weave.json").write_text(spec.model_dump_json(indent=2)+"\n", encoding="utf-8")
        return {"maps": files, "repeat_mm": spec.repeat_mm, "pixels": spec.threads*4,
                "note": "The PNG records physical resolution. Confirm the repeat size in CLO.",
                **scene.manifest(folder)}

    @server.tool(annotations=EDIT)
    def dress_fabric(fabric: int, spec: Weave, label: str = "Weave", use_pbr: bool = True,
                     apply: bool = False) -> dict[str, object]:
        """Preview or generate and apply a weave. PBR channels require the script bridge. Checkpoints before edits."""
        scene.index("fabric", fabric)
        supported = "fabric_maps" in scene.status()["capabilities"]
        channels = ["base", "normal", "roughness"] if use_pbr else ["base"]
        if not apply:
            return dict(applied=False, channels=channels, supported=supported or not use_pbr,
                        spec=spec.model_dump(), fabric=fabric)
        if use_pbr:
            require(scene, "fabric_maps")
        result = make_weave(spec, label)
        result.update(applied=False, completed=[], **scene.checkpoint("Before-weave"))
        try:
            for channel in channels:
                path = scene.root / result["maps"][channel]
                row = texture(scene, fabric, path, channel)
                if row.get("assigned", row.get("set", True)) is False:
                    raise RuntimeError(f"CLO did not load {channel}")
                result["completed"].append(channel)
            result["applied"] = True
        except Exception as exc:
            result["error"] = str(exc)
        return result
