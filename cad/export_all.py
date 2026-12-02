#!/usr/bin/env python3
"""
Mini-ToddlerBot - single-command CAD export pipeline
====================================================

This is the export step that was missing from the repo. Before this file
existed, `cad/mini_toddlerbot_parts.scad` was hand-maintained OpenSCAD that
nothing ever compiled, while `cad/generate_stls.py` produced a completely
different (hole-less) set of STLs. The two drifted apart silently.

Now there is exactly one source of truth - `cad/generate_stls_csg.py` - and
this script runs the whole chain and fails loudly if any link is broken:

    1. generate   cad/stl/*.stl          (boolean CSG, real servo pockets)
    2. verify     manifold + envelopes + 38 functional feature probes
    3. assemble   cad/stl/Mini_ToddlerBot_Assembled.stl
    4. inspect    cad/stl_inspection.png (3 orthographic views per part)
    5. report     cad/EXPORT_REPORT.md

Usage:
    python3 cad/export_all.py            # full pipeline
    python3 cad/export_all.py --verify   # verify only, do not regenerate

Exit code 0 = everything rebuilt and verified. Non-zero = do not print.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import struct
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STL_DIR = HERE / "stl"
REPORT = HERE / "EXPORT_REPORT.md"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), HERE / name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stl_stats(path: Path):
    d = path.read_bytes()
    n = struct.unpack_from("<I", d, 80)[0]
    o, lo, hi = 84, [1e9] * 3, [-1e9] * 3
    for _ in range(n):
        v = struct.unpack_from("<12fH", d, o)
        o += 50
        for k in range(3, 12, 3):
            for a in range(3):
                lo[a] = min(lo[a], v[k + a])
                hi[a] = max(hi[a], v[k + a])
    return n, lo, hi


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="verify only, regenerate nothing")
    ap.add_argument("--no-inspect", action="store_true", help="skip the PNG render")
    args = ap.parse_args()

    steps: list[tuple[str, str]] = []
    started = _dt.datetime.now()

    def run(label, fn, *a):
        print(f"\n>>> {label}")
        try:
            rc = fn(*a)
        except SystemExit as e:                      # modules that exit()
            rc = e.code or 0
        except Exception:
            traceback.print_exc()
            rc = 1
        ok = (rc == 0) if isinstance(rc, int) else True
        steps.append((label, "PASS" if ok else "FAIL"))
        print(f"<<< {label}: {'PASS' if ok else 'FAIL'}")
        return ok

    gen = _load("generate_stls_csg.py")
    ver = _load("verify_stls.py")
    mrg = _load("merge_assembled_stl.py")
    ins = _load("inspect_stls.py")

    if not args.verify:
        STL_DIR.mkdir(parents=True, exist_ok=True)
        if not run("1/4 generate CSG STLs", gen.main):
            return 1

    if not run("2/4 verify manifold + features + servo fit", ver.main):
        return 1

    if not args.verify:
        if not run("3/4 assemble Mini_ToddlerBot_Assembled.stl", mrg.main):
            return 1
        if not args.no_inspect:
            if not run("4/4 render inspection PNG", ins.main):
                return 1

    # ---------------- report ----------------
    rows = []
    total = 0
    for stl in sorted(STL_DIR.glob("*.stl")):
        n, lo, hi = stl_stats(stl)
        total += n
        rows.append(
            f"| `{stl.name}` | {n:,} | {hi[0]-lo[0]:.1f} x {hi[1]-lo[1]:.1f} x {hi[2]-lo[2]:.1f} "
            f"| {lo[2]:.1f} | {stl.stat().st_size/1024:.0f} KB |"
        )

    asm = STL_DIR / "Mini_ToddlerBot_Assembled.stl"
    height = ""
    if asm.exists():
        _, lo, hi = stl_stats(asm)
        height = (
            f"\n**Assembled robot:** {hi[0]-lo[0]:.0f} mm wide x {hi[1]-lo[1]:.0f} mm deep x "
            f"**{hi[2]-lo[2]:.0f} mm tall**  (foot sole z=0 to head crown)\n"
        )

    REPORT.write_text(
        "# Mini-ToddlerBot - CAD Export Report\n\n"
        f"Generated {started:%Y-%m-%d %H:%M:%S} by `cad/export_all.py`.\n\n"
        "Source of truth: **`cad/generate_stls_csg.py`**. Do not hand-edit the STLs.\n\n"
        "## Pipeline\n\n"
        + "\n".join(f"- {s} - **{r}**" for s, r in steps)
        + "\n\n## Parts\n\n"
        "| File | Triangles | Envelope (mm) | Sits on bed at z | Size |\n"
        "|---|---:|---|---:|---:|\n"
        + "\n".join(rows)
        + f"\n\n**Total:** {len(rows)} files, {total:,} triangles.\n"
        + height
        + "\n## Print settings\n\n"
        "- 0.20 mm layer, 0.40 mm nozzle, 3 perimeters, 25-35% gyroid\n"
        "- PLA+ or PETG; PETG preferred for `hip_bracket` and `thigh_link`\n"
        "- Supports: tree/organic, only under the hip bracket and the head lens bore\n"
        "- Every part prints in the orientation it is exported in (origin on the bed)\n",
        encoding="utf-8",
    )

    print(f"\nWrote {REPORT}")
    print(f"Done in {(_dt.datetime.now()-started).total_seconds():.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
