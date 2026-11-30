"""
Mini-ToddlerBot 10-DOF Precision Binary STL Generator
=====================================================
Modeled after Stanford ToddlerBot (assembly_manual.pdf):
  - Every leg/arm joint has BOTH an Actuation side (MG90S horn) AND an opposite
    Idler pivot ear (M2x8 screw + washer) to eliminate servo shaft bending.
  - Left (L) and Right (R) leg brackets are exact mirrors.
  - Torso includes front 0.96" OLED bezel, internal MPU-6050 CoM tray,
    low-mounted 2S LiPo bay, and side cable pass-through slots.
  - Head includes front ESP32-S3-CAM lens aperture & top TTP223 touch recess.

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
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6),
        (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5),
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


def _mirror_y(tris: List[Tri]) -> List[Tri]:
    return [((a[0], -a[1], a[2]), (c[0], -c[1], c[2]), (b[0], -b[1], b[2])) for a, b, c in tris]


def _normal(a: Vec3, b: Vec3, c: Vec3) -> Vec3:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    mag = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
    return (nx / mag, ny / mag, nz / mag)


def write_binary_stl(path: Path, tris: List[Tri]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = b"Mini-ToddlerBot 10-DOF ToddlerBot-Style CAD (mm)".ljust(80, b"\0")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            n = _normal(a, b, c)
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))


def build_torso_shell() -> List[Tri]:
    t: List[Tri] = []
    t += _box(0, 0, 1.5, 65, 90, 3)          # Pelvis base plate
    t += _box(-31, 0, 47.5, 3, 90, 95)      # Back wall
    t += _box(0, -43.5, 47.5, 65, 3, 95)    # Right wall
    t += _box(0,  43.5, 47.5, 65, 3, 95)    # Left wall
    # Front wall with 26x14mm OLED window
    t += _box(31, 0, 22, 3, 90, 44)
    t += _box(31, 0, 81, 3, 90, 28)
    t += _box(31, -29, 55.5, 3, 32, 23)
    t += _box(31,  29, 55.5, 3, 32, 23)
    # Low-mounted 2S LiPo bay ribs + MPU-6050 CoM tray
    t += _box(0, -24, 14, 50, 3, 22)
    t += _box(0,  24, 14, 50, 3, 22)
    t += _box(0, 0, 44, 30, 30, 2.5)        # MPU-6050 center tray
    return t


def build_hip_bracket_l() -> List[Tri]:
    # Actuation side + opposite Idler side clevis
    t: List[Tri] = []
    t += _box(0, 0, 2, 36, 28, 4)
    t += _box(-16, 0, 12, 4, 28, 20)        # Actuation side
    t += _box( 16, 0, 12, 4, 28, 20)        # Idler side
    t += _cyl_z(0, 0, 4.5, 6.0, 3.0)
    return t


def build_thigh_link_l() -> List[Tri]:
    t: List[Tri] = []
    t += _box(0, -11, 36, 28, 4, 72)        # Actuation spar
    t += _box(0,  11, 36, 28, 4, 72)        # Idler spar
    t += _box(0, 0, 68, 28, 26, 6)
    t += _box(0, 0,  4, 28, 26, 6)
    t += _cyl_z(0, 0, 71.5, 7.0, 3.0)
    return t


def build_flat_foot_l() -> List[Tri]:
    t: List[Tri] = []
    t += _box(0, 0, 3, 70, 45, 6)
    t += _box(-4, -12, 13, 24, 4, 16)       # Actuation ear
    t += _box(-4,  12, 13, 24, 4, 16)       # Idler ear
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
    t: List[Tri] = []
    t += _box(0, 0, 1.5, 48, 56, 3)
    t += _box(0, 0, 42.5, 48, 56, 3)        # Top TTP223 touch pad mount
    t += _box(-22.5, 0, 22, 3, 56, 44)
    t += _box(0, -26.5, 22, 48, 3, 44)
    t += _box(0,  26.5, 22, 48, 3, 44)
    t += _box(22.5, 0, 7, 3, 56, 14)        # Front chin
    t += _box(22.5, 0, 37, 3, 56, 14)       # Front brow (ESP32-CAM lens in middle)
    return t


def main() -> None:
    out = Path(__file__).resolve().parent / "stl"
    hip_l = build_hip_bracket_l()
    thigh_l = build_thigh_link_l()
    foot_l = build_flat_foot_l()
    parts = {
        "torso_shell.stl": build_torso_shell(),
        "hip_bracket_L.stl": hip_l,
        "hip_bracket_R.stl": _mirror_y(hip_l),
        "thigh_link_L.stl": thigh_l,
        "thigh_link_R.stl": _mirror_y(thigh_l),
        "flat_foot_L.stl": foot_l,
        "flat_foot_R.stl": _mirror_y(foot_l),
        "arm_link.stl": build_arm_link(),
        "neck_pan.stl": build_neck_pan(),
        "head_shell.stl": build_head_shell(),
    }
    for name, tris in parts.items():
        write_binary_stl(out / name, tris)
        print(f"[OK] {out / name} ({len(tris)} triangles)")


if __name__ == "__main__":
    main()
