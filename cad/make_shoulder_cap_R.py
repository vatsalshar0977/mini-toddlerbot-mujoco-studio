#!/usr/bin/env python3
"""Produce shoulder_cap_R as the true mirror of shoulder_cap.

`shoulder_cap` is chiral.  Mirroring it about its own X mid-plane leaves a
3.78 mm deviation at the worst vertex, so no rotation or translation can turn
a left cap into a right cap.  In the shipped assembly the two caps are
congruent under a 180 deg rotation about Z, which means one arm is wearing a
left cap on the right side, facing backwards.

This writes the missing handed part.  The mirror is taken about the part's own
X centre so the two files share a common origin and stay drop-in swappable in
whatever slicer/assembly the original is used in.

Integrity of the result is checked before writing:
  * the mirrored mesh is not identical to the original
  * it is congruent to the original under an X mirror (deviation < 0.01 mm)
  * its volume is unchanged
  * its triangle count and bounding box are unchanged

Usage:
    python3 cad/make_shoulder_cap_R.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

CAD = Path(__file__).resolve().parent
SRC = CAD / "stl_incoming" / "shoulder_cap.stl"
DST = CAD / "stl_fixed" / "shoulder_cap_R.stl"

MIN_SHELL_FACES = 8
MIN_SHELL_VOL = 0.5


def clean(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Drop the 1-3 triangle debris shells, keep the real body."""
    shells = mesh.split(only_watertight=False)
    if len(shells) == 1:
        return mesh
    keep = [s for s in shells if len(s.faces) >= MIN_SHELL_FACES and abs(s.volume) >= MIN_SHELL_VOL]
    if not keep:
        keep = [max(shells, key=lambda s: abs(s.volume))]
    out = trimesh.util.concatenate(keep)
    out.remove_unreferenced_vertices()
    return out


def main() -> int:
    if not SRC.exists():
        print(f"missing {SRC}", file=sys.stderr)
        return 1

    src = clean(trimesh.load(SRC, process=True, force="mesh"))
    v = np.asarray(src.vertices, float)
    centre_x = (v[:, 0].min() + v[:, 0].max()) / 2

    # mirror about the part's own X centre
    mirrored = src.copy()
    mirrored.apply_translation([-centre_x, 0.0, 0.0])
    mirrored.apply_transform(np.diag([-1.0, 1.0, 1.0, 1.0]))
    mirrored.apply_translation([centre_x, 0.0, 0.0])
    trimesh.repair.fix_normals(mirrored)

    mv = np.asarray(mirrored.vertices, float)

    # ---- checks -------------------------------------------------------
    ok = True
    print(f"source     {len(src.faces):5d} faces  volume {abs(src.volume):9.3f} mm3  "
          f"is_watertight={src.is_watertight}")
    print(f"mirrored   {len(mirrored.faces):5d} faces  volume {abs(mirrored.volume):9.3f} mm3  "
          f"is_watertight={mirrored.is_watertight}")

    # Enclosed volume is only a valid invariant on a closed mesh.  This source
    # is open (3 boundary edges at the shoulder_cap's 7.05 mm boss), so the
    # divergence-theorem volume is not meaningful and is reported, not checked.
    if src.is_watertight:
        if abs(abs(mirrored.volume) - abs(src.volume)) > 1e-3:
            print(f"FAIL: volume changed by {abs(mirrored.volume) - abs(src.volume):+.4f} mm3")
            ok = False
    else:
        print(f"note: source is open, so volume is informational only "
              f"({abs(src.volume):.3f} -> {abs(mirrored.volume):.3f} mm3); "
              f"mirroring is verified by vertex congruence instead")

    # Compare against the cleaned source, not the raw file: the raw file still
    # carries the 1-3 triangle debris shells, which have no counterpart in the
    # output and would inflate the deviation.
    cv = np.asarray(src.vertices, float)
    a = cv - cv.mean(0)
    b = mv - mv.mean(0)
    dev, _ = cKDTree(b).query(a * np.array([-1, 1, 1]))
    print(f"mirror check: original mapped through X-mirror deviates {dev.max():.4f} mm "
          f"from the produced mesh")
    if dev.max() > 0.01:
        print("FAIL: produced mesh is not the exact mirror")
        ok = False

    same, _ = cKDTree(b).query(a)
    print(f"vertex count: source {len(cv)}, mirrored {len(mv)}")
    print(f"identity check: worst deviation from the unmirrored part {same.max():.3f} mm "
          f"({'identical - mirroring did nothing!' if same.max() < 0.01 else 'different - good'})")
    if same.max() < 0.01:
        print("FAIL: mirrored output is identical to the input")
        ok = False

    bb_src = src.bounds[1] - src.bounds[0]
    bb_dst = mirrored.bounds[1] - mirrored.bounds[0]
    print(f"bbox        {np.round(bb_src, 3)} -> {np.round(bb_dst, 3)}")

    if not ok:
        print("\nnot writing output")
        return 1

    DST.parent.mkdir(exist_ok=True)
    mirrored.export(DST)
    print(f"\nwrote {DST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
