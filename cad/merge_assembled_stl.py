#!/usr/bin/env python3
"""
Merge all Mini-ToddlerBot STL parts into a single assembled binary STL.
Output: cad/stl/Mini_ToddlerBot_Assembled.stl
"""
import math
import struct
from pathlib import Path
from typing import List, Tuple

STL_DIR = Path(__file__).resolve().parent / "stl"
OUT_STL = STL_DIR / "Mini_ToddlerBot_Assembled.stl"

Vec3 = Tuple[float, float, float]
Tri = Tuple[Vec3, Vec3, Vec3]


def read_binary_stl(path: Path) -> List[Tri]:
    data = path.read_bytes()
    if len(data) < 84:
        return []
    count = struct.unpack_from("<I", data, 80)[0]
    tris: List[Tri] = []
    offset = 84
    for _ in range(count):
        if offset + 50 > len(data):
            break
        vals = struct.unpack_from("<12fH", data, offset)
        v1 = (vals[3], vals[4], vals[5])
        v2 = (vals[6], vals[7], vals[8])
        v3 = (vals[9], vals[10], vals[11])
        tris.append((v1, v2, v3))
        offset += 50
    return tris


def rot_xyz(v: Vec3, rx_deg: float, ry_deg: float, rz_deg: float) -> Vec3:
    x, y, z = v
    rx, ry, rz = map(math.radians, (rx_deg, ry_deg, rz_deg))
    # Rx
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    # Ry
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    # Rz
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return (x, y, z)


def transform_tris(tris: List[Tri], rot_deg: Vec3, loc_mm: Vec3) -> List[Tri]:
    rx, ry, rz = rot_deg
    tx, ty, tz = loc_mm
    out: List[Tri] = []
    for v1, v2, v3 in tris:
        tv = []
        for v in (v1, v2, v3):
            x, y, z = rot_xyz(v, rx, ry, rz)
            tv.append((x + tx, y + ty, z + tz))
        out.append((tv[0], tv[1], tv[2]))
    return out


def normal_of(v1: Vec3, v2: Vec3, v3: Vec3) -> Vec3:
    ax, ay, az = v2[0] - v1[0], v2[1] - v1[1], v2[2] - v1[2]
    bx, by, bz = v3[0] - v1[0], v3[1] - v1[1], v3[2] - v1[2]
    nx = ay * bz - az * by
    ny = az * bx - ax * bz
    nz = ax * by - ay * bx
    length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / length, ny / length, nz / length)


def write_binary_stl(path: Path, tris: List[Tri]) -> None:
    header = b"Mini-ToddlerBot 10-DOF Assembled Robot (mm)".ljust(80, b"\0")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for v1, v2, v3 in tris:
            n = normal_of(v1, v2, v3)
            f.write(struct.pack("<12fH", *n, *v1, *v2, *v3, 0))


def height_of(tris: List[Tri]) -> float:
    zs = [v[2] for t in tris for v in t]
    return max(zs) - min(zs)


def main() -> None:
    # Verified stack-up (mm, bed origin -> assembled), read from the actual
    # part heights so it cannot silently drift again:
    #   foot 21 + thigh 73 + hip drop 22 + torso 95 + neck 30 + head 44
    #   = 0..21, 21..94, 94..116, 116..211, 211..241, 241..285
    # This used to place the head at 229 (the OLD 18 mm neck_pan), which
    # buried the head 12 mm inside the enlarged turret.
    parts = [
        ("torso_shell.stl",     (0, 0, 0),   (0, 0, 116)),
        ("neck_pan.stl",        (0, 0, 0),   (0, 0, 211)),
        ("head_shell.stl",      (0, 0, 0),   (0, 0, 241)),
        ("hip_bracket_L.stl",   (0, 0, 0),   (0, 26, 94)),
        ("hip_bracket_R.stl",   (0, 0, 0),   (0, -26, 94)),
        ("thigh_link_L.stl",    (0, 0, 0),   (0, 26, 21)),
        ("thigh_link_R.stl",    (0, 0, 0),   (0, -26, 21)),
        ("flat_foot_L.stl",     (0, 0, 0),   (0, 26, 0)),
        ("flat_foot_R.stl",     (0, 0, 0),   (0, -26, 0)),
        ("arm_link.stl",        (0, 0, 0),   (0, 44, 211 - 78)),
        ("arm_link.stl",        (0, 0, 0),   (0, -44, 211 - 78)),
    ]

    all_tris: List[Tri] = []
    used = 0
    for fname, rot, loc in parts:
        p = STL_DIR / fname
        if not p.exists():
            print(f"[SKIP] {fname} not in {STL_DIR}")
            continue
        tris = read_binary_stl(p)
        all_tris.extend(transform_tris(tris, rot, loc))
        used += 1

    # Sanity: the 6 stack parts must tile the height with no gap or overlap.
    stack = ["flat_foot_L.stl", "thigh_link_L.stl", "hip_bracket_L.stl",
             "torso_shell.stl", "neck_pan.stl", "head_shell.stl"]
    placed = {name: [loc[2], loc[2] + height_of(read_binary_stl(STL_DIR / name))]
              for name, _rot, loc in parts if name in stack}
    ordered = [placed[n] for n in stack]
    for (lo_a, hi_a), (lo_b, _hi_b), name in zip(ordered, ordered[1:], stack[1:]):
        if abs(hi_a - lo_b) > 0.01:
            raise SystemExit(
                f"stack-up broken: {name} starts at {lo_b:.1f} but the part below ends at {hi_a:.1f}"
            )
    print(f"  stack verified: {ordered[0][0]:.0f} -> {ordered[-1][1]:.0f} mm "
          f"({ordered[-1][1] - ordered[0][0]:.0f} mm tall)")

    write_binary_stl(OUT_STL, all_tris)
    print(f"Generated {OUT_STL} from {used} parts ({len(all_tris)} triangles, {OUT_STL.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
