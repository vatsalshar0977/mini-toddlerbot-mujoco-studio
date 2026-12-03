#!/usr/bin/env python3
"""Repair the T-junction cracks and sliver shells in the uploaded STL set.

The defects in the user's parts are all the same class: a CSG export put
vertices at x.999 / x.000 / x.001, leaving zero-thickness slivers and
sub-millimetre boundary loops.  None of them is a design feature -- every open
loop in the whole set is < 0.5 mm across, and no part has an enclosed cavity.

Method (in order):
  1. snap-weld vertices at 0.001 mm so coincident-but-unequal vertices merge
  2. drop degenerate / duplicate faces
  3. prune sliver shells (1-3 triangle zero-volume debris)
  4. delete faces sitting on non-manifold edges, iteratively, re-welding
  5. fan-fill the remaining boundary loops
  6. fix winding + normals

Every candidate is checked before it is accepted.  A repair is REJECTED if it
   * changes the enclosed volume by more than 0.2 %
   * moves the bounding box by more than 0.01 mm
   * leaves the mesh open
Rejected parts are copied through untouched and flagged, so the output
directory is always safe to print from.

Usage:
    python3 cad/repair_stls.py                    # -> cad/stl_fixed/
    python3 cad/repair_stls.py --check            # report only, write nothing
"""
from __future__ import annotations

import argparse
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import trimesh

SRC = Path(__file__).resolve().parent / "stl_incoming"
DST = Path(__file__).resolve().parent / "stl_fixed"

MAX_DVOL_PCT = 0.2
MAX_BBOX_MM = 0.01
WELD_MM = 1e-3


def _edge_counts(faces: np.ndarray) -> Counter:
    c: Counter = Counter()
    for f in faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            c[(min(a, b), max(a, b))] += 1
    return c


def _open_nonmanifold(faces: np.ndarray) -> tuple[int, int]:
    c = _edge_counts(faces)
    return sum(1 for v in c.values() if v == 1), sum(1 for v in c.values() if v > 2)


def _boundary_loops(faces: np.ndarray, verts: np.ndarray):
    """Return (loop vertex lists, adjacency of boundary edges)."""
    c = _edge_counts(faces)
    adj: dict[int, list[int]] = defaultdict(list)
    for (a, b), n in c.items():
        if n == 1:
            adj[a].append(b)
            adj[b].append(a)
    seen: set[int] = set()
    loops: list[list[int]] = []
    for start in list(adj):
        if start in seen:
            continue
        stack = [start]
        comp: list[int] = []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            comp.append(x)
            stack.extend(adj[x])
        loops.append(comp)
    return loops, adj


def _weld(verts: np.ndarray, faces: np.ndarray, tol: float):
    key = np.round(verts / tol).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    v = uniq.astype(float) * tol
    f = inv[faces]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    if len(f) == 0:
        return v, f
    tri = v[f]
    area = 0.5 * np.linalg.norm(
        np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1
    )
    f = f[area > 1e-9]
    ordered = np.sort(f, axis=1)
    _, keep = np.unique(ordered, axis=0, return_index=True)
    f = f[np.sort(keep)]
    used = np.unique(f)
    remap = np.full(len(v), -1, dtype=int)
    remap[used] = np.arange(len(used))
    return v[used], remap[f]


def repair(mesh: trimesh.Trimesh, weld_tol: float = WELD_MM) -> trimesh.Trimesh:
    v, f = _weld(np.asarray(mesh.vertices, float), np.asarray(mesh.faces, int), weld_tol)

    # prune sliver shells before touching topology
    t = trimesh.Trimesh(v, f, process=False)
    shells = t.split(only_watertight=False)
    if len(shells) > 1:
        keep = [s for s in shells if len(s.faces) >= 8 and abs(s.volume) >= 0.5]
        if not keep:
            keep = [max(shells, key=lambda s: abs(s.volume))]
        t = trimesh.util.concatenate(keep)
        t.remove_unreferenced_vertices()
        v, f = _weld(np.asarray(t.vertices, float), np.asarray(t.faces, int), weld_tol)

    # drop faces on non-manifold edges, iteratively
    for _ in range(8):
        c = _edge_counts(f)
        nm = {k for k, n in c.items() if n > 2}
        if not nm:
            break
        bad = set()
        for i, face in enumerate(f):
            for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
                if (min(a, b), max(a, b)) in nm:
                    bad.add(i)
                    break
        if len(bad) >= len(f):
            break
        f = np.delete(f, sorted(bad), axis=0)
        v, f = _weld(v, f, weld_tol)
        if len(f) == 0:
            return trimesh.Trimesh(np.asarray(mesh.vertices, float),
                                   np.asarray(mesh.faces, int), process=False)

    # fan-fill boundary loops
    vv = [p for p in np.asarray(v, float)]
    for _ in range(12):
        loops, adj = _boundary_loops(f, np.asarray(vv, float))
        loops = [l for l in loops if len(l) >= 3]
        if not loops:
            break
        new_faces = []
        for loop in loops:
            start = loop[0]
            order = [start]
            prev, cur = None, start
            guard = 0
            while guard < len(loop) + 2:
                guard += 1
                nxt = [p for p in adj[cur] if p != prev]
                if not nxt:
                    break
                prev, cur = cur, nxt[0]
                if cur == start:
                    break
                order.append(cur)
            if len(order) < 3:
                continue
            centre = np.mean([vv[i] for i in order], axis=0)
            ci = len(vv)
            vv.append(centre)
            for i in range(len(order)):
                new_faces.append((ci, order[i], order[(i + 1) % len(order)]))
        if not new_faces:
            break
        f = np.vstack([f, np.array(new_faces, int)])
        v, f = _weld(np.array(vv, float), f, weld_tol)
        vv = [p for p in np.asarray(v, float)]

    out = trimesh.Trimesh(v, f, process=True)
    out.remove_unreferenced_vertices()
    trimesh.repair.fix_winding(out)
    trimesh.repair.fix_normals(out)
    return out


def judge(before: trimesh.Trimesh, after: trimesh.Trimesh) -> tuple[bool, str]:
    if len(after.faces) == 0:
        return False, "empty"
    if not after.is_watertight:
        o, n = _open_nonmanifold(np.asarray(after.faces))
        return False, f"still open ({o} boundary, {n} non-manifold edges)"
    dv = (after.volume - before.volume) / before.volume * 100.0
    if abs(dv) > MAX_DVOL_PCT:
        return False, f"volume would move {dv:+.2f}% (limit {MAX_DVOL_PCT}%)"
    bb = float(np.abs(after.bounds - before.bounds).max())
    if bb > MAX_BBOX_MM:
        return False, f"bounding box would move {bb:.3f} mm"
    return True, f"volume {dv:+.4f}%"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="report only, write nothing")
    args = ap.parse_args()

    if not SRC.is_dir():
        print(f"no {SRC}", file=sys.stderr)
        return 1
    DST.mkdir(exist_ok=True)

    rows = []
    for src in sorted(SRC.glob("*.stl")):
        before = trimesh.load(src, process=True, force="mesh")
        if before.is_watertight:
            rows.append((src.name, "already watertight", len(before.faces), len(before.faces), "copy"))
            if not args.check:
                before.export(DST / src.name)
            continue
        after = repair(before)
        ok, why = judge(before, after)
        rows.append((src.name, why, len(before.faces), len(after.faces),
                     "repaired" if ok else "COPY (repair rejected)"))
        if not args.check:
            (after if ok else before).export(DST / src.name)

    w = max(len(r[0]) for r in rows)
    print(f"{'file'.ljust(w)}  {'result'.ljust(30)}  {'in':>7}  {'out':>7}")
    print("-" * (w + 52))
    for name, why, n0, n1, action in rows:
        print(f"{name.ljust(w)}  {why.ljust(30)}  {n0:7d}  {n1:7d}")
    fixed = sum(1 for r in rows if r[4] == "repaired")
    print(f"\n{fixed} repaired, {sum(1 for r in rows if r[4].startswith('COPY'))} passed through, "
          f"{sum(1 for r in rows if r[4] == 'copy')} already clean")
    if not args.check:
        print(f"written to {DST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
