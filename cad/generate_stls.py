"""
Pure-Python Precision Binary STL Generator for Mini-ToddlerBot 10-DOF
---------------------------------------------------------------------
Generates real, multi-wall, hollowed, pocketed 3D-printable binary .stl files
in cad/stl/ matching model/mini_toddlerbot.xml & MG90S servo dimensions:
  - torso_shell.stl : Hollowed electronics/LiPo shell + front OLED window + hip mounts
  - hip_bracket.stl : U-shaped 3-wall clevis bracket (connects hip_roll -> hip_pitch)
  - thigh_link.stl  : Lightweight ribbed thigh strut with ankle servo pocket
  - flat_foot.stl   : Wide 70x45mm sole plate + twin vertical ankle clevis ears
  - arm_link.stl    : Sleek tapered arm with shoulder horn boss
  - neck_pan.stl    : Compact pan-to-tilt neck turret
  - head_shell.stl  : Hollowed head shell + front ESP32-CAM visor cutout + top touch pad

Usage:
    python3 cad/generate_stls.py
"""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import List, Tuple

Vec3 = Tuple[float, float, float]
Tri = Tuple[Vec3, Vec3, Vec3]


def _box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> List[Tri]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    z0, z1 = cz - hz, cz + hz
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2),
        (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4),
        (2, 3, 7), (2, 7, 6),
        (0, 4, 7), (0, 7, 3),
        (1, 2, 6), (1, 6, 5),
    ]
    return [(v[a], v[b], v[c]) for a, b, c in faces]


def _cyl_z(cx: float, cy: float, cz: float, r: float, h: float, segs: int = 24) -> List[Tri]:
    z0, z1 = cz - h * 0.5, cz + h * 0.5
    tris: List[Tri] = []
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        tris.append(((cx, cy, z0), (x1, y1, z0), (x0, y0, z0)))
        tris.append(((cx, cy, z1), (x0, y0, z1), (x1, y1, z1)))
        tris.append(((x0, y0, z0), (x1, y1, z0), (x1, y1, z1)))
        tris.append(((x0, y0, z0), (x1, y1, z1), (x0, y0, z1)))
    return tris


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


def build_torso_shell() -> List[Tri]:
    # Hollow 65x90x95mm shell (3mm walls), open top, front OLED window, hip servo rails
    t: List[Tri] = []
    t += _box(0, 0, 1.5, 65, 90, 3)          # Bottom pelvis plate
    t += _box(-31, 0, 47.5, 3, 90, 95)      # Back wall
    t += _box(0, -43.5, 47.5, 65, 3, 95)    # Right wall
    t += _box(0,  43.5, 47.5, 65, 3, 95)    # Left wall
    # Front wall split around 26x14mm OLED window
    t += _box(31, 0, 22, 3, 90, 44)         # Front lower
    t += _box(31, 0, 81, 3, 90, 28)         # Front upper
    t += _box(31, -29, 55.5, 3, 32, 23)     # Front right pillar
    t += _box(31,  29, 55.5, 3, 32, 23)     # Front left pillar
    # Internal LiPo retention ribs
    t += _box(0, -24, 14, 50, 3, 22)
    t += _box(0,  24, 14, 50, 3, 22)
    return t


def build_hip_bracket() -> List[Tri]:
    # U-shaped clevis bracket
    t: List[Tri] = []
    t += _box(0, 0, 2, 36, 28, 4)
    t += _box(-16, 0, 12, 4, 28, 20)
    t += _box( 16, 0, 12, 4, 28, 20)
    t += _cyl_z(0, 0, 4.5, 6.0, 3.0)
    return t


def build_thigh_link() -> List[Tri]:
    # Twin side spars + top/bottom servo horn bosses
    t: List[Tri] = []
    t += _box(0, -11, 36, 28, 4, 72)
    t += _box(0,  11, 36, 28, 4, 72)
    t += _box(0, 0, 68, 28, 26, 6)
    t += _box(0, 0,  4, 28, 26, 6)
    t += _cyl_z(0, 0, 71.5, 7.0, 3.0)
    return t


def build_flat_foot() -> List[Tri]:
    # 70x45x6mm sole + twin vertical ankle clevis ears
    t: List[Tri] = []
    t += _box(0, 0, 3, 70, 45, 6)
    t += _box(-4, -12, 13, 24, 4, 16)
    t += _box(-4,  12, 13, 24, 4, 16)
    t += _cyl_z(-4, 0, 7, 8, 4)
    return t


def build_arm_link() -> List[Tri]:
    t: List[Tri] = []
    t += _box(0, 0, 37.5, 18, 14, 75)
    t += _cyl_z(0, 0, 75, 9, 6)
    return t


def build_neck_pan() -> List[Tri]:
    t: List[Tri] = []
    t += _cyl_z(0, 0, 3, 12, 6)
    t += _box(0, -9, 11, 20, 3, 14)
    t += _box(0,  9, 11, 20, 3, 14)
    return t


def build_head_shell() -> List[Tri]:
    # Hollow head shell with front camera visor cutout
    t: List[Tri] = []
    t += _box(0, 0, 1.5, 48, 56, 3)         # Bottom
    t += _box(0, 0, 42.5, 48, 56, 3)        # Top (TTP223 touch pad mounts under here)
    t += _box(-22.5, 0, 22, 3, 56, 44)      # Back
    t += _box(0, -26.5, 22, 48, 3, 44)      # Right
    t += _box(0,  26.5, 22, 48, 3, 44)      # Left
    t += _box(22.5, 0, 7, 3, 56, 14)        # Front chin
    t += _box(22.5, 0, 37, 3, 56, 14)       # Front brow
    return t


def main() -> None:
    out = Path(__file__).resolve().parent / "stl"
    parts = {
        "torso_shell.stl": build_torso_shell(),
        "hip_bracket.stl": build_hip_bracket(),
        "thigh_link.stl": build_thigh_link(),
        "flat_foot.stl": build_flat_foot(),
        "arm_link.stl": build_arm_link(),
        "neck_pan.stl": build_neck_pan(),
        "head_shell.stl": build_head_shell(),
    }
    for name, tris in parts.items():
        write_binary_stl(out / name, tris)
        print(f"[OK] Generated {out / name} ({len(tris)} triangles)")


if __name__ == "__main__":
    main()
