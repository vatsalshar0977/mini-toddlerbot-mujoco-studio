"""
Pure-Python Binary STL Generator for Mini-ToddlerBot 10-DOF
-----------------------------------------------------------
Generates ready-to-slice binary .stl files in cad/stl/ matching the exact
millimeter dimensions of model/mini_toddlerbot.xml & MG90S servos.

Usage:
    python3 cad/generate_stls.py
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import List, Tuple

Vec3 = Tuple[float, float, float]
Tri = Tuple[Vec3, Vec3, Vec3]


def _box_tris(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> List[Tri]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    z0, z1 = cz - hz, cz + hz
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2),  # -Z
        (4, 5, 6), (4, 6, 7),  # +Z
        (0, 1, 5), (0, 5, 4),  # -Y
        (2, 3, 7), (2, 7, 6),  # +Y
        (0, 4, 7), (0, 7, 3),  # -X
        (1, 2, 6), (1, 6, 5),  # +X
    ]
    return [(v[a], v[b], v[c]) for a, b, c in faces]


def _normal(a: Vec3, b: Vec3, c: Vec3) -> Vec3:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    mag = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
    return (nx / mag, ny / mag, nz / mag)


def write_binary_stl(path: Path, tris: List[Tri]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = b"Mini-ToddlerBot 10-DOF CAD (mm)".ljust(80, b"\0")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            n = _normal(a, b, c)
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))


def main() -> None:
    out = Path(__file__).resolve().parent / "stl"
    parts = {
        "torso_shell.stl": _box_tris(0, 0, 47.5, 65.0, 90.0, 95.0),
        "hip_bracket.stl": _box_tris(0, 0, 11.0, 36.0, 28.0, 22.0),
        "thigh_link.stl": _box_tris(0, 0, 36.0, 30.0, 26.0, 72.0),
        "flat_foot.stl": _box_tris(0, 0, 6.0, 70.0, 45.0, 12.0),
        "arm_link.stl": _box_tris(0, 0, 37.5, 22.0, 18.0, 75.0),
        "neck_pan.stl": _box_tris(0, 0, 9.0, 24.0, 24.0, 18.0),
        "head_shell.stl": _box_tris(0, 0, 22.0, 48.0, 56.0, 44.0),
    }
    for name, tris in parts.items():
        write_binary_stl(out / name, tris)
        print(f"[OK] Generated {out / name} ({len(tris)} triangles)")


if __name__ == "__main__":
    main()
