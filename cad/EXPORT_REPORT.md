# Mini-ToddlerBot - CAD Export Report

> **⚠️ SUPERSEDED — DO NOT USE THESE DIMENSIONS.**
>
> This report describes `cad/stl/`, the **rebuilt CSG approximation**, not the
> real parts. The real parts in `cad/stl_incoming/` measure
> **310.5 × 74.5 × 126.0 mm**, not the **285 × 70 × 106 mm** below.
>
> The stack-up is also different: real feet are 27 mm (not 21), thighs 96.2 mm
> (not 73), torso 96 mm (not 95), neck 24.5 mm (not 30), head 46.5 mm (not 44).
>
> See **`cad/REAL_PARTS.md`** for measured numbers and `cad/STL_AUDIT.md` for
> the audit. This file is kept only because `cad/export_all.py` regenerates it.

Generated 2026-12-02 17:30:34 by `cad/export_all.py`.

Source of truth **for `cad/stl/`**: `cad/generate_stls_csg.py`. Do not hand-edit the STLs.

## Pipeline

- 1/4 generate CSG STLs - **PASS**
- 2/4 verify manifold + features + servo fit - **PASS**
- 3/4 assemble Mini_ToddlerBot_Assembled.stl - **PASS**
- 4/4 render inspection PNG - **PASS**

## Parts

| File | Triangles | Envelope (mm) | Sits on bed at z | Size |
|---|---:|---|---:|---:|
| `Mini_ToddlerBot_Assembled.stl` | 13,016 | 70.0 x 106.0 x 285.0 | 0.0 | 636 KB |
| `arm_link.stl` | 446 | 18.0 x 18.0 x 78.0 | 0.0 | 22 KB |
| `flat_foot_L.stl` | 1,024 | 70.0 x 45.0 x 21.0 | 0.0 | 50 KB |
| `flat_foot_R.stl` | 1,024 | 70.0 x 45.0 x 21.0 | 0.0 | 50 KB |
| `head_shell.stl` | 1,088 | 48.0 x 56.0 x 44.0 | 0.0 | 53 KB |
| `hip_bracket_L.stl` | 1,674 | 36.0 x 28.0 x 22.0 | 0.0 | 82 KB |
| `hip_bracket_R.stl` | 1,674 | 36.0 x 28.0 x 22.0 | 0.0 | 82 KB |
| `neck_pan.stl` | 1,448 | 30.0 x 30.0 x 30.0 | 0.0 | 71 KB |
| `thigh_link_L.stl` | 900 | 28.0 x 26.0 x 73.0 | 0.0 | 44 KB |
| `thigh_link_R.stl` | 900 | 28.0 x 26.0 x 73.0 | 0.0 | 44 KB |
| `torso_shell.stl` | 2,392 | 65.0 x 90.0 x 95.0 | 0.0 | 117 KB |

**Total:** 11 files, 25,586 triangles.

**Assembled robot:** 70 mm wide x 106 mm deep x **285 mm tall**  (foot sole z=0 to head crown)

## Print settings

- 0.20 mm layer, 0.40 mm nozzle, 3 perimeters, 25-35% gyroid
- PLA+ or PETG; PETG preferred for `hip_bracket` and `thigh_link`
- Supports: tree/organic, only under the hip bracket and the head lens bore
- Every part prints in the orientation it is exported in (origin on the bed)
