#!/usr/bin/env python3
"""
Mini-ToddlerBot 10-DOF - Real CSG STL generator
===============================================

Replaces the old "boxes on boxes" generator with genuine boolean geometry, so
the exported STLs actually contain the MG90S servo pockets, 4.9 mm horn bores,
M2 tab holes and 683ZZ idler bores the design calls for.

Reconciliation rules used here
------------------------------
Outer envelopes are kept EXACTLY as documented in
`cad/Mini_ToddlerBot_Assembly_Manual.pdf` and measured in `cad/Guide_Audit`
(torso 65x90x95, hip 36x28x22, thigh 28x26x73, foot 70x45x21, arm 18x18x78,
neck 24x24x18, head 48x56x44). Internal features are taken from
`cad/mini_toddlerbot_parts.scad` (MG90S envelope, horn_bore 4.9, m2_hole 2.1,
ear_cc 27.8) plus the features the audit flagged as missing.

Fixes applied vs the .scad (all flagged in the audit PDF)
--------------------------------------------------------
  * hip pockets sat at y = +/-26, buried inside a solid wall (inner face
    y = +/-40) so they could never cut. Now centred on the wall at y = +/-43.5.
  * shoulder pockets: a 28.8 mm servo cannot enter sideways through a 3 mm
    wall, so they are a through-bore + 2x M2 mounting holes.
  * added the missing OV2640 9.2 mm lens bore and TTP223 roof pocket.
  * added the missing MPU-6050 CoM tray and LiPo retaining ribs - both span
    wall to wall so they are printable, not floating shelves.
  * idler side is a real 7.05 mm 683ZZ bore instead of a plain plate.

Usage:
    python3 cad/generate_stls_csg.py
"""
from __future__ import annotations

import struct
from pathlib import Path

from manifold3d import Error, Manifold

OUT_DIR = Path(__file__).resolve().parent / "stl"

# --------------------------------------------------------------------------
# MG90S servo envelope (+0.25 mm print clearance) - from the .scad
# --------------------------------------------------------------------------
MG_W = 12.4       # body thickness
MG_L = 23.0       # body length
MG_H = 28.8       # body height
EAR_CC = 27.8     # mounting-hole pitch
M2_HOLE = 2.1     # M2 clearance hole
M3_HOLE = 3.2
HORN_BORE = 4.9   # MG90S horn boss + clearance
IDLER_BORE = 7.05 # 683ZZ (3x7x3) press-fit
SEG = 48          # circular segments

WALL = 3.0        # standard shell wall


# --------------------------------------------------------------------------
# primitive helpers - all centred at c
# --------------------------------------------------------------------------
def cube(sx: float, sy: float, sz: float, c=(0.0, 0.0, 0.0)) -> Manifold:
    return Manifold.cube([sx, sy, sz], center=True).translate(list(c))


def cyl(d: float, h: float, axis: str = "z", c=(0.0, 0.0, 0.0)) -> Manifold:
    m = Manifold.cylinder(h, d / 2.0, d / 2.0, SEG, center=True)
    if axis == "x":
        m = m.rotate([0, 90, 0])
    elif axis == "y":
        m = m.rotate([90, 0, 0])
    return m.translate(list(c))


def cut(base: Manifold, tools) -> Manifold:
    out = base
    for t in tools:
        if t is None or t.is_empty():
            continue
        out = out - t
    return out


def add(base: Manifold, tools) -> Manifold:
    out = base
    for t in tools:
        if t is None or t.is_empty():
            continue
        out = out + t
    return out


def mg90s_pocket(clearance: float = 0.25) -> Manifold:
    """Servo body cavity + the two M2 tab holes, body axis along X.

    Centred on the origin, exactly like the .scad: cube centred at origin,
    ear holes at +/-EAR_CC/2 along X drilled through the +/-Y faces.
    """
    body = cube(MG_L + 2 * clearance, MG_W + 2 * clearance, MG_H + 2 * clearance)
    ears = cyl(M2_HOLE, MG_W + 20.0, "y", (-EAR_CC / 2.0, 0, 0)) + cyl(
        M2_HOLE, MG_W + 20.0, "y", (EAR_CC / 2.0, 0, 0)
    )
    return body + ears


def chamfered_box(sx, sy, sz, z0, ch=0.8) -> Manifold:
    """Box on the bed from z0 to z0+sz, with 4 vertical edges chamfered."""
    body = cube(sx, sy, sz, (0, 0, z0 + sz / 2))
    # subtract the 4 vertical corners with 45-deg rotated prisms
    for sx_, sy_ in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        w = cube(2 * ch * 1.4142, 2 * ch * 1.4142, sz + 2)
        w = w.rotate([0, 0, 45])
        w = w.translate([sx_ * sx / 2, sy_ * sy / 2, z0 + sz / 2])
        body = body - w
    return body


# --------------------------------------------------------------------------
# 1. Torso shell - 65 x 90 x 95, open top, 3 mm walls
# --------------------------------------------------------------------------
def build_torso_shell() -> Manifold:
    W, D, H = 65.0, 90.0, 95.0
    shell = cube(W, D, H, (0, 0, H / 2))

    cuts = [
        # Hollow interior: 59 x 84, from the floor top (z=3) to the open top.
        cube(W - 2 * WALL, D - 2 * WALL, H, (0, 0, WALL + H / 2)),
        # Front 0.96" SSD1306 window: 26 wide x 14 tall, centred at z = 60.
        cube(WALL + 2, 26.0, 14.0, (W / 2, 0, 60.0)),
    ]

    # Hip-roll servo pockets, centred ON the side walls so they really cut.
    for sy in (1, -1):
        cuts.append(mg90s_pocket().translate([-10.0, sy * 43.5, 8.0]))

    # Shoulder mounts: through-bore + 2x M2 per side.
    for sy in (1, -1):
        cuts.append(cyl(10.0, WALL + 4, "y", (0, sy * 43.5, 78.0)))
        cuts.append(cyl(M2_HOLE, WALL + 4, "y", (-9.65, sy * 43.5, 78.0)))
        cuts.append(cyl(M2_HOLE, WALL + 4, "y", (9.65, sy * 43.5, 78.0)))

    # NOTE: the torso is deliberately open-topped (electronics go in from
    # above), so there is no roof to cut a pan-servo pocket into. A 6 mm neck
    # shelf is added below and the pocket is cut through that instead.

    # --- inert features added after hollowing (all span wall-to-wall) -------
    tray = cube(W - 2 * WALL, 30.0, 2.5, (0, 0, 44.0))          # MPU-6050 deck
    ribs = cube(W - 2 * WALL, 3.0, 22.0, (0, 24.0, 14.0)) + \
           cube(W - 2 * WALL, 3.0, 22.0, (0, -24.0, 14.0))      # LiPo ribs
    neck_shelf = cube(40.0, D - 2 * WALL, 6.0, (0, 0, 89.0))
    stiff = cube(6.0, D - 2 * WALL, 6.0, (-15.0, 0, 83.0)) + \
            cube(6.0, D - 2 * WALL, 6.0, (15.0, 0, 83.0))

    body = cut(shell, cuts)

    # Recess the tray top face so the IMU can sit flush: 26 x 16 pocket, 1 mm.
    body = cut(body, [cube(26.0, 16.0, 2.0, (0, 0, 45.0))])

    body = add(body, [tray, ribs, neck_shelf, stiff])

    # Pan-servo mount: the neck shelf acts as a mounting LEDGE. The servo body
    # drops through a 33.5 x 12.9 slot and its tabs land on the shelf top face
    # at z = 95 (the rim), with 2x M2 screws through the tab holes.
    body = cut(body, [
        # 36 x 36 clearance for the enlarged 30 x 30 x 30 neck turret.
        cube(36.0, 36.0, 14.0, (0, 0, 89.0)),
        cyl(M2_HOLE, 14.0, "z", (-13.9, 0, 89.0)),
        cyl(M2_HOLE, 14.0, "z", (13.9, 0, 89.0)),
        # Wire pass-through from the servo bay down into the electronics bay.
        cyl(8.0, 16.0, "z", (-15.0, 0, 82.0)),
    ])

    # M2 holes around the top rim for a lid / neck mount.
    lid_holes = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            lid_holes.append(cyl(M2_HOLE, 10.0, "z", (sx * 26.0, sy * 38.0, H - 5)))
    return cut(body, lid_holes)


# --------------------------------------------------------------------------
# 2. Hip bracket - 36 x 28 x 22 (22 mm drop from roll to pitch)
# --------------------------------------------------------------------------
def build_hip_bracket_l() -> Manifold:
    body = chamfered_box(36, 28, 22, 0.0)
    cuts = [
        # Hip-pitch servo pocket, opening downward.
        mg90s_pocket().translate([0, 0, 8.0]),
        # Horn bore up through the top (drive shaft passes into the thigh).
        cyl(HORN_BORE, 26.0, "z", (0, 12.0, 11.0)),
        # 683ZZ idler bore on the -X (outer) face.
        cyl(IDLER_BORE, 40.0, "x", (0, 0, 11.0)),
        # 2x M3 bolts up into the pelvis.
        cyl(M3_HOLE, 26.0, "z", (-11.0, 0, 11.0)),
        cyl(M3_HOLE, 26.0, "z", (11.0, 0, 11.0)),
    ]
    return cut(body, cuts)


# --------------------------------------------------------------------------
# 3. Thigh link - 28 x 26 x 73 (hip-pitch to ankle, 76 mm pivot pitch)
# --------------------------------------------------------------------------
def build_thigh_link_l() -> Manifold:
    body = chamfered_box(28, 26, 73, 0.0)
    cuts = [
        # Hip-pitch horn bore at the top: 4.9 mm through the +Y face.
        cyl(HORN_BORE, 34.0, "y", (0, 0, 64.0)),
        # Ankle servo pocket: the body is 28.8 mm tall, so a pocket centred at
        # z=12 only cleared 24 mm and the servo's top corners fouled solid
        # material at z=28. Centred at z=14.6 it clears the full body, and the
        # 4 mm that protrudes below the base is correct - that is where the
        # ankle horn mates with the foot clevis.
        mg90s_pocket().translate([0, 0, 14.6]),
        # 683ZZ idler bore coaxial with the ankle on the -Y side.
        cyl(IDLER_BORE, 34.0, "y", (0, 0, 12.0)),
        # Cable chimney: 5 x 8 mm, running the full height.
        cube(5.0, 8.0, 73.0, (-9.0, 0, 36.5)),
        # Lightening pockets.
        cube(14.0, 10.0, 16.0, (0, 0, 38.0)),
        cube(14.0, 10.0, 12.0, (0, 0, 22.0)),
    ]
    return cut(body, cuts)


# --------------------------------------------------------------------------
# 4. Flat foot - 70 x 45 x 21 (8 mm sole + 16 mm ankle tower)
# --------------------------------------------------------------------------
def build_flat_foot_l() -> Manifold:
    sole = chamfered_box(70, 45, 8, 0.0, ch=1.5)
    tower = chamfered_box(26, 26, 16, 5.0, ch=1.0).translate([-4.0, 0, 0])
    body = add(sole, [tower])

    cuts = [
        # Ankle horn bore through both clevis ears.
        cyl(HORN_BORE, 30.0, "y", (-4.0, 0, 14.0)),
        # 683ZZ idler bore coaxially on the -Y ear.
        cyl(IDLER_BORE, 32.0, "y", (-4.0, 0, 14.0)),
        # Rubber foot-pad counterbores in the sole underside.
        cyl(6.0, 3.0, "z", (-24.0, 15.0, 1.0)),
        cyl(6.0, 3.0, "z", (-24.0, -15.0, 1.0)),
        cyl(6.0, 3.0, "z", (24.0, 15.0, 1.0)),
        cyl(6.0, 3.0, "z", (24.0, -15.0, 1.0)),
        # NOTE: no toe relief pocket. An 8 mm sole with a 4 mm tunnel leaves a
        # 0.5 mm membrane that fails in the printer, so the sole stays solid
        # (which is also what we want for a low centre of mass).
    ]
    return cut(body, cuts)


# --------------------------------------------------------------------------
# 5. Arm link - 18 x 18 x 78
# --------------------------------------------------------------------------
def build_arm_link() -> Manifold:
    body = chamfered_box(18, 18, 78, 0.0, ch=1.0)
    cuts = [
        # Shoulder horn bore through the top.
        cyl(HORN_BORE, 22.0, "y", (0, 0, 70.0)),
        # 683ZZ idler bore coaxial.
        cyl(IDLER_BORE, 22.0, "y", (0, 0, 70.0)),
        # M2 wrist hole.
        cyl(M2_HOLE, 22.0, "y", (0, 0, 5.0)),
        # Lightening slot through the forearm.
        cube(8.0, 22.0, 40.0, (0, 0, 38.0)),
    ]
    return cut(body, cuts)


# --------------------------------------------------------------------------
# 6. Neck pan turret - 24 x 24 x 18
# --------------------------------------------------------------------------
def build_neck_pan() -> Manifold:
    """2-DOF neck turret: 30 x 30 x 30.

    This used to be 24 x 24 x 18 and physically could not hold the tilt servo:
    an MG90S lying on its side to put the shaft on Y needs 28.8 mm of width,
    which does not fit in 24 mm. Two attempts to cut a seat into the small
    turret split it into loose islands. Enlarging to 30 x 30 x 30 gives the
    servo a real bed with 0.6 mm clearance plus a bolt-through tab pattern,
    while keeping the pan disc and both tilt ears as one solid.

    Stack inside the turret:
      z  0.0 -  6.0   pan disc (24 dia) - sits on the torso neck ledge
      z  6.0 - 18.0   mast, carries the pan horn bore
      z 15.0 - 30.0   tilt cradle: open-top slot for the servo body
    """
    disc = Manifold.cylinder(6.0, 12.0, 12.0, SEG, center=True).translate([0, 0, 3.0])
    mast = cube(14.0, 14.0, 14.0, (0, 0, 11.0))
    body = add(disc, [mast])

    # Two tilt ears on +/-Y, bored for the horn (4.9) and the 683ZZ idler (7.05).
    ears = chamfered_box(30.0, 30.0, 15.0, 15.0, ch=1.0)
    body = add(body, [ears])

    cuts = [
        # Pan horn pass-through on the vertical axis (inside the 14 mm mast).
        cyl(HORN_BORE, 22.0, "z", (0, 0, 5.0)),
        # Tilt servo BED: open-top slot from z=16 to z=30. Below z=16 the mast
        # is solid, which is what keeps the turret as one printable piece.
        cube(MG_L + 1.0, MG_W + 0.6, 15.0, (0, 0, 23.0)),
        # ...and a 2 mm deep locating rebate so the servo body cannot slide.
        cube(MG_L + 1.6, MG_W + 1.2, 2.0, (0, 0, 17.0)),
        # Two M2 tab holes, drilled on Y through the ear walls.
        cyl(M2_HOLE, 32.0, "y", (-EAR_CC / 2.0, 0, 16.0)),
        cyl(M2_HOLE, 32.0, "y", (EAR_CC / 2.0, 0, 16.0)),
        # Tilt horn bore through the +Y ear, 683ZZ idler bore on the -Y ear.
        cyl(HORN_BORE, 34.0, "y", (0, 0, 22.0)),
        cyl(IDLER_BORE, 34.0, "y", (0, 0, 22.0)),
        # Cable chimney through the pan disc, clear of the horn bore.
        cyl(6.0, 20.0, "z", (-8.5, 0, 4.0)),
    ]
    return cut(body, cuts)


# --------------------------------------------------------------------------
# 7. Head shell - 48 x 56 x 44, 9.2 mm lens bore, TTP223 roof pocket
# --------------------------------------------------------------------------
def build_head_shell() -> Manifold:
    W, D, H = 48.0, 56.0, 44.0
    shell = chamfered_box(W, D, H, 0.0, ch=2.0)

    cuts = [
        # Interior cavity: 42 x 50, floor 3 mm, roof 3 mm.
        cube(W - 2 * WALL, D - 2 * WALL, H - 6.0, (0, 0, 3.0 + (H - 6.0) / 2)),
        # OV2640 lens bore: 9.2 mm, level at z = 21, looking +X.
        cyl(9.2, WALL + 8, "x", (W / 2, 0, 21.0)),
        # TTP223 pocket in the roof: 15.6 x 11.6 x 2.
        cube(15.6, 11.6, 2.0, (0, 0, H - 1.0)),
        # Camera ribbon / cable pass-through in the floor toward the rear.
        cube(12.0, 22.0, 10.0, (-12.0, 0, 2.0)),
        # Speaker vents on both cheeks.
        cube(26.0, 2.0, 3.0, (0, D / 2, 31.0)),
        cube(26.0, 2.0, 3.0, (0, -D / 2, 31.0)),
        # 4x M2 lid holes in the roof.
        cyl(M2_HOLE, 8.0, "z", (17.0, 22.0, H - 2)),
        cyl(M2_HOLE, 8.0, "z", (-17.0, 22.0, H - 2)),
        cyl(M2_HOLE, 8.0, "z", (17.0, -22.0, H - 2)),
        cyl(M2_HOLE, 8.0, "z", (-17.0, -22.0, H - 2)),
    ]
    return cut(shell, cuts)


# --------------------------------------------------------------------------
# STL writer
# --------------------------------------------------------------------------
def _normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    m = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
    return nx / m, ny / m, nz / m


def write_binary_stl(path: Path, m: Manifold,
                     header: bytes = b"Mini-ToddlerBot 10-DOF CSG (mm)") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh = m.to_mesh()
    verts = mesh.vert_properties
    tris = mesh.tri_verts
    with open(path, "wb") as f:
        f.write(header.ljust(80, b"\0"))
        f.write(struct.pack("<I", len(tris)))
        for i0, i1, i2 in tris:
            a = tuple(float(x) for x in verts[i0][:3])
            b = tuple(float(x) for x in verts[i1][:3])
            c = tuple(float(x) for x in verts[i2][:3])
            f.write(struct.pack("<12fH", *_normal(a, b, c), *a, *b, *c, 0))


def mirror_y(m: Manifold) -> Manifold:
    return m.mirror([0, 1, 0])


def validate(name: str, m: Manifold, expect_bbox) -> None:
    if m.is_empty():
        raise SystemExit(f"[FAIL] {name}: CSG produced an empty solid")
    if m.status() != Error.NoError:
        raise SystemExit(f"[FAIL] {name}: manifold status {m.status()}")
    bb = m.bounding_box()
    for got, want, label in zip(
        (bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]), expect_bbox, ("X", "Y", "Z")
    ):
        if abs(got - want) > 0.6:
            raise SystemExit(f"[FAIL] {name}: {label} size {got:.1f} != expected {want:.1f}")
    if bb[2] < -0.01:
        raise SystemExit(f"[FAIL] {name}: dips below the print bed (z_min={bb[2]:.2f})")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    hip_l = build_hip_bracket_l()
    thigh_l = build_thigh_link_l()
    foot_l = build_flat_foot_l()

    parts = {
        "torso_shell.stl": (build_torso_shell(), (65, 90, 95)),
        "hip_bracket_L.stl": (hip_l, (36, 28, 22)),
        "hip_bracket_R.stl": (mirror_y(hip_l), (36, 28, 22)),
        "thigh_link_L.stl": (thigh_l, (28, 26, 73)),
        "thigh_link_R.stl": (mirror_y(thigh_l), (28, 26, 73)),
        "flat_foot_L.stl": (foot_l, (70, 45, 21)),
        "flat_foot_R.stl": (mirror_y(foot_l), (70, 45, 21)),
        "arm_link.stl": (build_arm_link(), (18, 18, 78)),
        "neck_pan.stl": (build_neck_pan(), (30, 30, 30)),
        "head_shell.stl": (build_head_shell(), (48, 56, 44)),
    }

    print(f"{'part':22s} {'tris':>7s} {'vol cm^3':>9s}  bbox (mm)")
    total = 0
    for name, (m, expect) in parts.items():
        validate(name, m, expect)
        write_binary_stl(OUT_DIR / name, m)
        bb = m.bounding_box()
        total += m.num_tri()
        print(
            f"{name:22s} {m.num_tri():7d} {m.volume()/1000:9.2f}  "
            f"X[{bb[0]:6.1f},{bb[3]:6.1f}] Y[{bb[1]:6.1f},{bb[4]:6.1f}] Z[{bb[2]:6.1f},{bb[5]:6.1f}]"
        )
    print(f"\n{len(parts)} parts, {total} triangles -> {OUT_DIR}")


if __name__ == "__main__":
    main()
