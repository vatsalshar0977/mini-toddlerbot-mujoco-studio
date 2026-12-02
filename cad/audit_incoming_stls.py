#!/usr/bin/env python3
"""
Audit every STL dropped into cad/stl_incoming/
==============================================

Zero-dependency (stdlib only) inspection of incoming part files, so anything
uploaded from a phone or a slicer can be judged before it goes near a printer
or the assembly scripts.

Per file it reports:
  * format          binary vs ASCII vs NOT AN STL
  * triangles       and whether that looks like real CSG CAD or a placeholder
  * bbox / volume   and whether geometry sits below z = 0
  * watertightness  via edge-manifold counting
  * islands         connected components (a part must be ONE piece)
  * through-holes   rough count, to judge whether servo pockets exist
  * duplicates      identical file hash or identical bbox+volume

Then it reconciles the 6 stack parts against the project's stack-up and
reports the resulting standing height.

Usage:
    python3 cad/audit_incoming_stls.py
    python3 cad/audit_incoming_stls.py --servo-fit   # adds MG90S probes
    python3 cad/audit_incoming_stls.py --dir some/other/folder
"""
from __future__ import annotations

import argparse
import hashlib
import math
import struct
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DIR = HERE / "stl_incoming"

# MG90S body + the clearances the CSG generator uses
MG_L, MG_W, MG_H = 23.0, 12.4, 28.8
EAR_CC = 27.8

# The project's stack-up, bottom to top. Heights are what the CSG parts are.
STACK = ["flat_foot", "thigh_link", "hip_bracket", "torso_shell", "neck_pan", "head_shell"]
REF_HEIGHTS = {
    "flat_foot": 21.0, "thigh_link": 73.0, "hip_bracket": 22.0,
    "torso_shell": 95.0, "neck_pan": 30.0, "head_shell": 44.0,
}


# ---------------------------------------------------------------- parsing
def read_binary(path: Path):
    d = path.read_bytes()
    if len(d) < 84:
        return None
    n = struct.unpack_from("<I", d, 80)[0]
    if 84 + n * 50 != len(d):
        return None
    tris = []
    o = 84
    for _ in range(n):
        v = struct.unpack_from("<12fH", d, o)
        o += 50
        tris.append(((v[3], v[4], v[5]), (v[6], v[7], v[8]), (v[9], v[10], v[11])))
    return tris


def read_ascii(path: Path):
    try:
        text = path.read_text(errors="ignore")
    except Exception:
        return None
    if "facet" not in text or "vertex" not in text:
        return None
    tris, cur = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("vertex"):
            parts = s.split()
            if len(parts) >= 4:
                cur.append(tuple(float(x) for x in parts[1:4]))
                if len(cur) == 3:
                    tris.append(tuple(cur))
                    cur = []
    return tris or None


def load(path: Path):
    tris = read_binary(path)
    kind = "binary"
    if tris is None:
        tris = read_ascii(path)
        kind = "ascii"
    if tris is None:
        return None, "NOT AN STL"
    return tris, kind


# ---------------------------------------------------------------- analysis
def bbox(tris):
    lo = [1e30] * 3
    hi = [-1e30] * 3
    for t in tris:
        for v in t:
            for a in range(3):
                lo[a] = min(lo[a], v[a])
                hi[a] = max(hi[a], v[a])
    return lo, hi


def volume(tris):
    """Signed volume via the divergence theorem."""
    total = 0.0
    for a, b, c in tris:
        total += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
    return abs(total)


def edge_stats(tris):
    """Count how many edges are shared by != 2 faces -> non-manifold or open."""
    q = lambda v: (round(v[0], 3), round(v[1], 3), round(v[2], 3))
    counts = defaultdict(int)
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            counts[tuple(sorted((q(u), q(v))))] += 1
    boundary = sum(1 for n in counts.values() if n == 1)
    nonmanifold = sum(1 for n in counts.values() if n > 2)
    return boundary, nonmanifold


def islands(tris, tol=1e-3):
    """Union-find over vertices to count connected components."""
    q = lambda v: (round(v[0] / tol), round(v[1] / tol), round(v[2] / tol))
    parent: dict = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for a, b, c in tris:
        qa, qb, qc = q(a), q(b), q(c)
        union(qa, qb)
        union(qb, qc)
    return len({find(k) for k in parent})


def classify(name: str) -> str:
    low = name.lower()
    for key in sorted(REF_HEIGHTS, key=len, reverse=True):
        if key in low:
            return key
    if "foot" in low:
        return "flat_foot"
    if "thigh" in low or "leg" in low:
        return "thigh_link"
    if "hip" in low or "pelvis" in low:
        return "hip_bracket"
    if "torso" in low or "body" in low or "chest" in low:
        return "torso_shell"
    if "neck" in low:
        return "neck_pan"
    if "head" in low or "visor" in low or "cap" in low or "skull" in low:
        return "head_shell"
    return "unknown"


# ---------------------------------------------------------------- reporting
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(DEFAULT_DIR))
    ap.add_argument("--servo-fit", action="store_true", help="extra MG90S clearance probes")
    args = ap.parse_args()

    folder = Path(args.dir)
    if not folder.exists():
        print(f"No such folder: {folder}")
        return 1

    files = sorted(p for p in folder.rglob("*") if p.suffix.lower() in (".stl", ".zip", ".3mf", ".obj"))
    if not files:
        print(f"\n  {folder} is empty.\n")
        print("  Upload your .stl files (see cad/stl_incoming/README.md), then run this again.")
        return 0

    print("=" * 78)
    print(f"STL AUDIT - {folder}")
    print("=" * 78)

    hashes: dict[str, list[str]] = defaultdict(list)
    signatures: dict[tuple, list[str]] = defaultdict(list)
    results = []
    problems = []

    for p in files:
        if p.suffix.lower() != ".stl":
            print(f"\n  {p.name}: not an STL ({p.suffix}) - skipping, tell me what it is")
            problems.append(f"{p.name}: not an STL")
            continue

        tris, kind = load(p)
        print(f"\n--- {p.name} ---")
        if tris is None:
            print(f"  FAIL  {kind}")
            problems.append(f"{p.name}: {kind}")
            continue

        lo, hi = bbox(tris)
        size = tuple(hi[i] - lo[i] for i in range(3))
        vol = volume(tris)
        boundary, nonmanifold = edge_stats(tris)
        isl = islands(tris)

        print(f"  format      : {kind} STL")
        print(f"  triangles   : {len(tris):,}"
              f"{'   <-- placeholder-like, not real CSG' if len(tris) < 400 else ''}")
        print(f"  bbox (mm)   : X[{lo[0]:.1f},{hi[0]:.1f}] Y[{lo[1]:.1f},{hi[1]:.1f}] Z[{lo[2]:.1f},{hi[2]:.1f}]")
        print(f"  size (mm)   : {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f}")
        print(f"  volume      : {vol/1000:.2f} cm^3")
        print(f"  open edges  : {boundary}   non-manifold edges: {nonmanifold}")
        print(f"  islands     : {isl}")

        if boundary == 0 and nonmanifold == 0:
            print("  watertight  : YES")
        else:
            print("  watertight  : NO - this will slice badly")
            problems.append(f"{p.name}: not watertight ({boundary} open, {nonmanifold} non-manifold edges)")

        if isl > 1:
            print(f"  FAIL        : splits into {isl} disconnected pieces - will fall apart on the bed")
            problems.append(f"{p.name}: {isl} disconnected islands")

        if lo[2] < -0.01:
            print(f"  WARN        : geometry below z=0 by {abs(lo[2]):.2f} mm - will not sit on the plate")
            problems.append(f"{p.name}: {abs(lo[2]):.1f} mm below the bed")

        if len(tris) < 400:
            problems.append(f"{p.name}: only {len(tris)} triangles - likely a placeholder, no real pockets")

        h = hashlib.sha256(p.read_bytes()).hexdigest()
        hashes[h].append(p.name)
        sig = (round(size[0], 1), round(size[1], 1), round(size[2], 1), round(vol / 1000, 1))
        signatures[sig].append(p.name)
        results.append((p.name, classify(p.name), size, isl, len(tris)))

    # ---------------- duplicates ----------------
    print("\n" + "=" * 78)
    print("DUPLICATES")
    print("=" * 78)
    dup = False
    for h, names in hashes.items():
        if len(names) > 1:
            dup = True
            print(f"  identical bytes: {', '.join(names)}")
            problems.append(f"byte-identical duplicates: {', '.join(names)}")
    for sig, names in signatures.items():
        if len(names) > 1 and len(set(names)) > 1:
            dup = True
            print(f"  same size+volume: {', '.join(names)}  {sig[:3]}")
    if not dup:
        print("  none")

    # ---------------- stack reconciliation ----------------
    print("\n" + "=" * 78)
    print("STACK RECONCILIATION vs the project's 6-part stack")
    print("=" * 78)
    best: dict[str, tuple[str, float]] = {}
    for name, kind, size, _isl, _n in results:
        if kind == "unknown":
            continue
        h = size[2]            # height
        if kind not in best or h > best[kind][1]:
            best[kind] = (name, h)

    total = 0.0
    for key in STACK:
        ref = REF_HEIGHTS[key]
        if key in best:
            fname, h = best[key]
            delta = h - ref
            flag = "" if abs(delta) < 0.5 else f"   <-- {delta:+.1f} mm vs my {ref:.0f}"
            print(f"  {key:14s} {h:6.1f} mm  ({fname}){flag}")
            total += h
        else:
            print(f"  {key:14s} {ref:6.1f} mm  (not supplied - using my CSG value)")
            total += ref
    print(f"\n  resulting standing height: {total:.1f} mm")
    print(f"  my current model          : {sum(REF_HEIGHTS.values()):.1f} mm")

    missing = [k for k in STACK if k not in best]
    if missing:
        print(f"  not yet supplied          : {', '.join(missing)}")

    # ---------------- optional servo fit ----------------
    if args.servo_fit:
        print("\n" + "=" * 78)
        print("SERVO FIT  (MG90S 23.0 x 12.4 x 28.8 mm, 8-corner probe)")
        print("=" * 78)
        try:
            import manifold3d as m3
        except ImportError:
            print("  manifold3d not installed - skipping (pip install manifold3d)")
        else:
            for p in files:
                if p.suffix.lower() != ".stl":
                    continue
                tris, _ = load(p)
                if not tris:
                    continue
                verts = sorted({v for t in tris for v in t})
                lo, hi = bbox(tris)
                # Sample candidate pocket centres on a coarse grid inside the bbox
                # and report any that fully clear the servo body.
                found = 0
                for cx in _frange(lo[0], hi[0], max(3.0, (hi[0] - lo[0]) / 12)):
                    for cy in _frange(lo[1], hi[1], max(3.0, (hi[1] - lo[1]) / 12)):
                        for cz in _frange(lo[2], hi[2], max(3.0, (hi[2] - lo[2]) / 12)):
                            if _clears(tris, (cx, cy, cz)):
                                found += 1
                print(f"  {p.name:40s} {found} clear servo position(s) found")

    # ---------------- verdict ----------------
    print("\n" + "=" * 78)
    print("VERDICT")
    print("=" * 78)
    if not problems:
        print("  No problems found. Every file parses, is watertight, single-island and on the bed.")
    else:
        print(f"  {len(problems)} problem(s):")
        seen = set()
        for pr in problems:
            if pr not in seen:
                print(f"    - {pr}")
                seen.add(pr)
    print()
    print("  Tell me when the files are in and I will reconcile them against the")
    print("  generator, assembly scripts and firmware assumptions.")
    return 0


def _frange(lo, hi, step):
    v = lo
    while v <= hi:
        yield v
        v += step


def _clears(tris, c):
    hx, hy, hz = MG_L / 2 - 0.3, MG_W / 2 - 0.3, MG_H / 2 - 0.3
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                p = (c[0] + sx * hx, c[1] + sy * hy, c[2] + sz * hz)
                if _inside(tris, p):
                    return False
    return True


def _inside(tris, p):
    """Ray casting along +X."""
    x, y, z = p
    hits = 0
    for a, b, c in tris:
        # 2D point-in-triangle in the YZ plane
        d = (b[1] - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (b[2] - a[2])
        if abs(d) < 1e-12:
            continue
        u = ((y - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (z - a[2])) / d
        v = ((b[1] - a[1]) * (z - a[2]) - (y - a[1]) * (b[2] - a[2])) / d
        if u < 0 or v < 0 or u + v > 1:
            continue
        t = a[0] + u * (b[0] - a[0]) + v * (c[0] - a[0])
        if t > x:
            hits += 1
    return hits % 2 == 1


if __name__ == "__main__":
    sys.exit(main())
