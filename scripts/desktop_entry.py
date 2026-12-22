"""Launcher for the bundled Windows build. Run with CPython 3.12 -I -S -B."""

import struct
import sys
from pathlib import Path

if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
    raise SystemExit("Install 64-bit CPython 3.12 for Windows to use the bundled edition.")

lib = Path(__file__).resolve().parent / "lib"
sys.path[:0] = [str(lib), str(lib / "win32"), str(lib / "win32/lib"), str(lib / "pywin32_system32")]


def start():
    from clo_mcp.server import main

    main()


if __name__ == "__main__":
    start()
