#!/usr/bin/env python3
"""Put both arm links in a symmetric, non-colliding position.

The shipped assembly has the arms at Y = -46 and Y = +56.  The part is
Y-symmetric (the two instances are congruent under translation, max vertex
deviation 0.08 mm), so the asymmetry is a placement bug, not a modelling bug.
The +Y arm is clean: its inner face is 6.00 mm outside the torso side wall at
Y = +45.  The -Y arm's inner face sits at Y = -41, which is 4.00 mm *inside*
the torso bounding box and inside the torso's outer wall.

The +Y placement already mates with its shoulder cap, so it is treated as the
reference and the -Y arm is moved to the mirror of it: Y = -56.

Verifies afterwards that
  * the two arms are at equal and opposite Y centres
  * neither arm's face intersects the torso's Y extent
  * both arms are still congruent to each other (max vertex deviation)

Usage:
    python3 cad/fix_assembly.py            # writes cad/stl_fixed/Assembly_arms_fixed.stl
    python3 cad/fix_assembly.py --check    # report only
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import trimesh

CAD = Path(__file__).resolve().parent
SRC = CAD / "stl_incoming" / "Mini_ToddlerBot_10DOF_Full_Assembly.stl"
DST = CAD / "stl_fixed" / "Mini_ToddlerBot_10DOF_Full_Assembly_arms_fixed.stl"

ARM_TRIS = 3120
TOL = 0.05


def split_islands(mesh: trimesh.Trimesh):
    """Split a merged STL back into its welded connected components."""
    verts = np.round(np.asarray(mesh.vertices, float), 3)
    uniq, inv = np.unique(verts, axis=0, return_inverse=True)
    faces = inv[np.asarray(mesh.faces, int)]

    parent = np.arange(len(uniq))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in faces:
        for a, b in ((f[0], f[1]), (f[1], f[2])):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
    roots = np.array([find(v) for v in range(len(uniq))])

    tris_of_vertex: dict[int, list[int]] = {int(r): [] for r in set(roots.tolist())}
    for ti, f in enumerate(faces):
        tris_of_vertex[find(int(f[0]))].append(ti)

    all_faces = np.asarray(mesh.faces, int)
    all_verts = np.asarray(mesh.vertices, float)
    islands = []
    for r, ti in tris_of_vertex.items():
        if not ti:
            continue
        face_block = all_faces[np.asarray(ti, int)]
        used = np.unique(face_block)
        remap = np.full(len(all_verts), -1, dtype=int)
        remap[used] = np.arange(len(used))
        islands.append(
            trimesh.Trimesh(all_verts[used], remap[face_block], process=False)
        )
    return islands


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if not SRC.exists():
        print(f"missing {SRC}", file=sys.stderr)
        return 1

    asm = trimesh.load(SRC, process=False)
    islands = split_islands(asm)

    arms = [i for i in islands if len(i.faces) == ARM_TRIS]
    if len(arms) != 2:
        print(f"expected 2 arm islands, found {len(arms)}", file=sys.stderr)
        return 1
    arms.sort(key=lambda a: np.asarray(a.vertices)[:, 1].mean())
    left, right = arms

    lv = np.asarray(left.vertices, float)
    rv = np.asarray(right.vertices, float)
    l_c = float((lv[:, 1].min() + lv[:, 1].max()) / 2)
    r_c = float((rv[:, 1].min() + rv[:, 1].max()) / 2)

    torso = max(islands, key=lambda i: len(i.faces))
    t_lo, t_hi = float(torso.bounds[0][1]), float(torso.bounds[1][1])

    print(f"before:  left arm centre Y {l_c:+7.2f}   right arm centre Y {r_c:+7.2f}")
    print(f"         torso Y extent {t_lo:+.2f} .. {t_hi:+.2f}")
    print(f"         left arm inner face {lv[:, 1].max():+.2f} "
          f"({'INSIDE torso' if lv[:, 1].max() > t_lo else 'clear'})")
    print(f"         right arm inner face {rv[:, 1].min():+.2f} "
          f"({'INSIDE torso' if rv[:, 1].min() < t_hi else 'clear'})")

    target = abs(r_c)                     # keep the +Y arm where it is
    dy = -target - l_c                    # move the -Y arm to its mirror

    moved = left.copy()
    moved.apply_translation([0.0, dy, 0.0])
    mv = np.asarray(moved.vertices, float)

    # ---- verification -------------------------------------------------
    ok = True
    new_l_c = float((mv[:, 1].min() + mv[:, 1].max()) / 2)
    if abs(new_l_c + target) > TOL:
        print(f"FAIL: left arm centre {new_l_c:+.2f}, expected {-target:+.2f}")
        ok = False
    if mv[:, 1].max() > t_lo + TOL:
        print(f"FAIL: left arm still reaches Y {mv[:, 1].max():+.2f} (torso starts {t_lo:+.2f})")
        ok = False
    if rv[:, 1].min() < t_hi - TOL:
        print(f"FAIL: right arm reaches Y {rv[:, 1].min():+.2f} (torso ends {t_hi:+.2f})")
        ok = False

    # congruence: the moved arm must still be the same solid as the right arm
    a = mv - mv.mean(0)
    b = rv - rv.mean(0)
    from scipy.spatial import cKDTree

    d, _ = cKDTree(b).query(a)
    print(f"\nafter:   left arm centre Y {new_l_c:+7.2f}   right arm centre Y {r_c:+7.2f}")
    print(f"         left arm spans Y {mv[:, 1].min():+7.2f} .. {mv[:, 1].max():+7.2f}")
    print(f"         right arm spans Y {rv[:, 1].min():+7.2f} .. {rv[:, 1].max():+7.2f}")
    print(f"         arms congruent: max vertex deviation {d.max():.3f} mm")
    print(f"         armpit gap: {abs(rv[:, 1].min() - t_hi):.2f} mm right, "
          f"{abs(mv[:, 1].max() - t_lo):.2f} mm left")
    if d.max() > 0.2:
        print("FAIL: the two arms are no longer the same solid")
        ok = False

    if not ok:
        print("\nnot writing output")
        return 1

    if args.check:
        print("\n--check: nothing written")
        return 0

    rest = [i for i in islands if len(i.faces) != ARM_TRIS]
    out = trimesh.util.concatenate(rest + [moved, right])
    DST.parent.mkdir(exist_ok=True)
    out.export(DST)
    print(f"\nwrote {DST}  ({len(out.faces)} triangles, was {len(asm.faces)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
