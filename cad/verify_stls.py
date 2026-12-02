#!/usr/bin/env python3
"""
Mini-ToddlerBot - STL geometry regression test
==============================================

Verifies that the CSG-exported STLs in cad/stl/ are valid watertight solids
AND that every functional feature is present: servo pockets, horn bores,
683ZZ idler bores, tab holes, the OLED window, the OV2640 lens bore, the
TTP223 pocket, the MPU-6050 tray and the LiPo ribs.

The test runs solid-material probes against the CSG kernel (not against the
exported float32 vertices), then additionally re-reads each exported .stl to
confirm the file on disk matches.

Exit code 0 = everything passed. Non-zero = a feature regressed.

Usage:
    python3 cad/verify_stls.py
"""
from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path

from manifold3d import Error, Manifold

HERE = Path(__file__).resolve().parent
STL_DIR = HERE / "stl"

# Expected outer envelopes (X, Y, Z) in mm - must match the assembly manual.
ENVELOPES = {
    "torso_shell": (65.0, 90.0, 95.0),
    "hip_bracket_L": (36.0, 28.0, 22.0),
    "hip_bracket_R": (36.0, 28.0, 22.0),
    "thigh_link_L": (28.0, 26.0, 73.0),
    "thigh_link_R": (28.0, 26.0, 73.0),
    "flat_foot_L": (70.0, 45.0, 21.0),
    "flat_foot_R": (70.0, 45.0, 21.0),
    "arm_link": (18.0, 18.0, 78.0),
    "neck_pan": (30.0, 30.0, 30.0),
    "head_shell": (48.0, 56.0, 44.0),
}


def load_generator():
    spec = importlib.util.spec_from_file_location("gen", HERE / "generate_stls_csg.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def solid_at(m: Manifold, pt, r: float = 0.4) -> bool:
    """True if material occupies pt (probe sphere removed changes the volume)."""
    probe = Manifold.sphere(r, 12).translate(list(pt))
    return (m.volume() - (m - probe).volume()) > 1e-6


def read_stl_bbox(path: Path):
    d = path.read_bytes()
    n = struct.unpack_from("<I", d, 80)[0]
    o = 84
    lo = [1e9] * 3
    hi = [-1e9] * 3
    for _ in range(n):
        v = struct.unpack_from("<12fH", d, o)
        o += 50
        for k in range(3, 12, 3):
            for a in range(3):
                lo[a] = min(lo[a], v[k + a])
                hi[a] = max(hi[a], v[k + a])
    return n, lo, hi


def main() -> int:
    gen = load_generator()
    failures = []

    hip = gen.build_hip_bracket_l()
    thigh = gen.build_thigh_link_l()
    foot = gen.build_flat_foot_l()

    solids = {
        "torso_shell": gen.build_torso_shell(),
        "hip_bracket_L": hip,
        "hip_bracket_R": gen.mirror_y(hip),
        "thigh_link_L": thigh,
        "thigh_link_R": gen.mirror_y(thigh),
        "flat_foot_L": foot,
        "flat_foot_R": gen.mirror_y(foot),
        "arm_link": gen.build_arm_link(),
        "neck_pan": gen.build_neck_pan(),
        "head_shell": gen.build_head_shell(),
    }

    print("=" * 74)
    print("1. MANIFOLD + ENVELOPE + ON-DISK CHECK")
    print("=" * 74)
    for name, m in solids.items():
        if m.status() != Error.NoError:
            failures.append(f"{name}: manifold status {m.status()}")
            print(f"  FAIL  {name:15s} manifold status {m.status()}")
            continue
        if m.is_empty():
            failures.append(f"{name}: empty solid")
            print(f"  FAIL  {name:15s} empty solid")
            continue
        bb = m.bounding_box()
        size = (bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])
        want = ENVELOPES[name]
        bad = [f"{ax} {g:.1f}!={w:.1f}" for ax, g, w in zip("XYZ", size, want) if abs(g - w) > 0.6]
        if bad:
            failures.append(f"{name}: envelope {' '.join(bad)}")
            print(f"  FAIL  {name:15s} envelope {' '.join(bad)}")
            continue
        if bb[2] < -0.01:
            failures.append(f"{name}: below print bed z={bb[2]:.2f}")
            print(f"  FAIL  {name:15s} below bed z={bb[2]:.2f}")
            continue

        # A printable part must be ONE connected solid, all of it positive
        # volume (a negative-volume island means an inside-out shell).
        islands = m.decompose()
        if len(islands) != 1:
            failures.append(f"{name}: {len(islands)} disconnected islands")
            print(f"  FAIL  {name:15s} {len(islands)} disconnected islands - not printable as one part")
            continue
        if any(c.volume() <= 0.0 for c in islands):
            failures.append(f"{name}: non-positive island volume")
            print(f"  FAIL  {name:15s} non-positive island volume")
            continue

        # on-disk STL must match the in-memory solid
        path = STL_DIR / f"{name}.stl"
        if not path.exists():
            failures.append(f"{name}: {path.name} missing")
            print(f"  FAIL  {name:15s} {path.name} missing")
            continue
        ntri, lo, hi = read_stl_bbox(path)
        disk = (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])
        if any(abs(a - b) > 0.6 for a, b in zip(disk, want)):
            failures.append(f"{name}: on-disk STL is stale")
            print(f"  FAIL  {name:15s} on-disk STL is stale - re-run generate_stls_csg.py")
            continue
        print(f"  ok    {name:15s} {ntri:5d} tris  {size[0]:5.1f}x{size[1]:5.1f}x{size[2]:5.1f} mm  genus={m.genus():2d}")

    print()
    print("=" * 74)
    print("2. FUNCTIONAL FEATURE PROBES  (solid = material, open = cut feature)")
    print("=" * 74)

    probes = [
        # (part, point, expected_solid, description)
        ("torso_shell", (0, 0, 50), False, "hollow electronics bay"),
        ("torso_shell", (0, 0, 30), False, "LiPo bay (between ribs)"),
        ("torso_shell", (0, 0, 44), True, "MPU-6050 CoM tray"),
        ("torso_shell", (0, 24, 14), True, "LiPo retaining rib"),
        ("torso_shell", (32.0, 0, 60), False, "OLED 26x14 front window"),
        ("torso_shell", (32.0, 0, 80), True, "box wall above the OLED"),
        ("torso_shell", (-10, 43.5, 8), False, "L hip-roll MG90S pocket"),
        ("torso_shell", (-10, -43.5, 8), False, "R hip-roll MG90S pocket"),
        ("torso_shell", (0, 43.5, 78), False, "L shoulder through-bore"),
        ("torso_shell", (-9.65, 43.5, 78), False, "L shoulder M2 hole"),
        ("torso_shell", (0, 0, 92), False, "neck-pan servo slot"),
        ("torso_shell", (18, 0, 92), True, "neck-pan mounting ledge"),
        ("torso_shell", (13.9, 0, 92), False, "pan servo tab M2 hole"),

        ("hip_bracket_L", (0, 0, 8), False, "hip-pitch MG90S pocket"),
        ("hip_bracket_L", (0, 0, 11), False, "683ZZ 7.05mm idler bore"),
        ("hip_bracket_L", (-11, 0, 11), False, "M3 pelvis bolt hole"),
        ("hip_bracket_L", (15, 12, 20), True, "solid corner material"),

        ("thigh_link_L", (0, 0, 64), False, "hip-pitch 4.9mm horn bore"),
        ("thigh_link_L", (0, 0, 12), False, "ankle MG90S pocket"),
        ("thigh_link_L", (0, 0, 12), False, "ankle 683ZZ idler bore"),
        ("thigh_link_L", (-9, 0, 36), False, "cable chimney 5x8mm"),
        ("thigh_link_L", (10, 0, 50), True, "solid spar material"),

        ("flat_foot_L", (-4, 0, 14), False, "ankle 4.9mm horn bore"),
        ("flat_foot_L", (-24, 15, 1), False, "rubber pad counterbore"),
        ("flat_foot_L", (30, 0, 2), True, "toe sole below the relief"),
        ("flat_foot_L", (30, 0, 5.5), True, "toe sole solid (no thin membrane)"),

        ("arm_link", (0, 0, 70), False, "shoulder 4.9mm horn bore"),
        ("arm_link", (0, 0, 38), False, "forearm lightening slot"),
        ("arm_link", (0, 0, 10), True, "wrist material"),

        ("neck_pan", (0, 0, 3), False, "pan horn pass-through"),
        ("neck_pan", (0, 0, 25), False, "tilt servo bed (open-top slot)"),
        ("neck_pan", (5.5, 0, 12), True, "solid mast bridges disc to cradle"),
        ("neck_pan", (13.9, 0, 16), False, "tilt tab M2 hole"),
        
        ("neck_pan", (-8, 0, 9), False, "8mm cable chimney"),

        ("head_shell", (23, 0, 21), False, "OV2640 9.2mm lens bore"),
        ("head_shell", (23, 7, 21), True, "wall beside the lens bore"),
        ("head_shell", (0, 0, 42.5), False, "TTP223 15.6x11.6 roof pocket"),
        ("head_shell", (20, 20, 42.5), True, "roof away from the pocket"),
        ("head_shell", (-12, 0, 2), False, "camera cable pass-through"),
        ("head_shell", (0, 0, 40), False, "interior cavity"),
    ]

    for part, pt, want, desc in probes:
        got = solid_at(solids[part], pt)
        if got == want:
            print(f"  ok    {part:15s} {desc:38s} {'solid' if want else 'open'}")
        else:
            failures.append(f"{part} @ {pt}: {desc} expected {'solid' if want else 'open'}")
            print(f"  FAIL  {part:15s} {desc:38s} expected={'solid' if want else 'open'} got={'solid' if got else 'open'}")

    # ---- 3. will an actual MG90S body fit in each pocket? ----------------
    print()
    print("=" * 74)
    print("3. SERVO FIT  (MG90S body 23.0 x 12.4 x 28.8 mm, 8-corner clearance)")
    print("=" * 74)

    # (part, centre of the servo body, which part box it lives in)
    servo_sites = [
        ("torso_shell",   "L hip-roll",  (-10.0, 43.5, 14.0)),
        ("torso_shell",   "R hip-roll",  (-10.0, -43.5, 14.0)),
        ("hip_bracket_L", "hip-pitch",   (0.0, 0.0, 11.0)),
        ("thigh_link_L",  "ankle-pitch", (0.0, 0.0, 14.6)),
        ("arm_link",      "shoulder",    (0.0, 0.0, 56.0)),
        ("neck_pan",      "neck-tilt",   (0.0, 0.0, 20.0)),
    ]
    hx, hy, hz = 23.0 / 2 - 0.3, 12.4 / 2 - 0.3, 28.8 / 2 - 0.3
    for part, joint, (cx, cy, cz) in servo_sites:
        m = solids[part]
        blocked = 0
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    if solid_at(m, (cx + sx * hx, cy + sy * hy, cz + sz * hz), r=0.35):
                        blocked += 1
        if blocked == 0:
            print(f"  ok    {part:15s} {joint:12s} full body clears")
        else:
            failures.append(f"{part} {joint}: {blocked}/8 servo corners blocked")
            print(f"  FAIL  {part:15s} {joint:12s} {blocked}/8 corners blocked")

    print()
    if failures:
        print(f"RESULT: {len(failures)} FAILURE(S)")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"RESULT: ALL PASSED  ({sum(m.num_tri() for m in solids.values())} triangles, "
          f"{len(probes)} feature probes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
