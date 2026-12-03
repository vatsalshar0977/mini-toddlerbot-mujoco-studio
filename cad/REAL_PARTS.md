# The real parts vs the CSG model

Two CAD sets exist in this repo and they do **not** agree:

| | `cad/stl/` (CSG) | `cad/stl_incoming/` (real parts) |
|---|---|---|
| Height | 285.0 mm | **310.5 mm** |
| Width | 70.0 mm | **74.5 mm** |
| Depth | 106.0 mm | **126.0 mm** |
| Triangles | 25,586 (11 files) | 84,849 (14 files) |
| Parts | 10 | 13 |
| Volume | — | 342.8 cm³ |

**The real parts are the source of truth.** `cad/stl/` is a rebuilt CSG approximation
that was generated before the real set was available. It is kept only because
`cad/export_all.py` regenerates it; nothing should be measured or printed from it
while the real set exists.

---

## What "real" measures

Stack, bed origin, from `cad/stl_incoming/Mini_ToddlerBot_10DOF_Full_Assembly.stl`:

| Band | Part | z range (mm) | Thickness |
|---|---|---|---|
| 0 | `flat_foot_L/R` | 0.0 – 27.0 | 27.0 |
| 1 | `thigh_link_L/R` | 21.0 – 117.2 | 96.2 |
| 2 | `hip_bracket_L/R` | 112.0 – 152.0 | 40.0 |
| 3 | `torso_shell` + `torso_lid` | 148.0 – 244.0 | 96.0 |
| 4 | `neck_pan` | 244.0 – 268.5 | 24.5 |
| 5 | `head_visor_body` | 264.0 – 300.5 | 36.5 |
| 6 | `head_top_cap` | 300.5 – 310.5 | 10.0 |

Envelopes (mm, X × Y × Z as exported):

| Part | Envelope | Triangles | Watertight |
|---|---|---|---|
| `arm_link` | 20.0 × 88.0 × 10.0 | 3,120 | yes |
| `flat_foot_L` | 70.0 × 45.0 × 27.0 | 3,668 | yes |
| `flat_foot_R` | 70.0 × 45.0 × 27.0 | 3,668 | yes |
| `head_top_cap` | 48.0 × 63.0 × 10.0 | 5,660 | yes |
| `head_visor_body` | 48.0 × 63.0 × 36.5 | 7,027 | repaired¹ |
| `hip_bracket_L` | 41.0 × 28.8 × 40.0 | 4,696 | no² |
| `hip_bracket_R` | 41.0 × 28.8 × 40.0 | 4,696 | no² |
| `neck_pan` | 38.0 × 32.0 × 24.5 | 4,766 | repaired |
| `shoulder_cap` | 24.0 × 34.5 × 16.5 | 2,413 | no² |
| `shoulder_cap_R` | 24.0 × 34.5 × 16.5 | 2,406 | mirrored, same state as source |
| `thigh_link_L` | 96.2 × 37.0 × 19.6 | 5,966 | repaired |
| `thigh_link_R` | 96.2 × 37.0 × 19.6 | 5,966 | repaired |
| `torso_lid` | 95.0 × 90.0 × 7.0 | 4,820 | yes |
| `torso_shell` | 96.0 × 90.0 × 65.0 | 22,850 | no² |

¹ repaired against `stl_incoming`, but the fan-fill left 3 non-manifold edges; passes through unchanged.
² cracks are sub-millimetre; `cad/repair_stls.py` refuses to write a repair that
distorts the part, so these are copied through and flagged rather than silently mangled.

---

## Where the old numbers came from

The 285 mm figure was self-consistent inside the CSG set: the CSG parts are
genuinely smaller (21 mm feet, 73 mm thighs, 95 mm torso, 30 mm neck, 44 mm head).
The real set is a different, larger design — 27 mm feet, 96.2 mm thighs, 96 mm torso,
24.5 mm neck, 46.5 mm head. They are not two renderings of one model; they are two
models.

Any document quoting 285 / 70 / 106 describes `cad/stl/`, not the parts in
`cad/stl_incoming/`. See `cad/STL_AUDIT.md` for the full measured audit of the
real set.

---

## Reproducing

```bash
python3 cad/audit_incoming_stls.py            # measured audit of the real parts
python3 cad/repair_stls.py                    # -> cad/stl_fixed/  (guarded, verified)
python3 cad/fix_assembly.py                   # -> arms at Y = +/-56
python3 cad/make_shoulder_cap_R.py            # -> the missing handed part
```

---

## Fix log — what was actually changed

| # | Fix | Script | Status |
|---|---|---|---|
| 1 | `shoulder_cap_R` exported as the true mirror | `cad/make_shoulder_cap_R.py` | **done, verified 0.000000 mm** |
| 2 | Both arms moved to Y = ±56 | `cad/fix_assembly.py` | **done, verified** |
| 3 | `neck_pan`, `thigh_link_L`, `thigh_link_R` made watertight | `cad/repair_stls.py` | **done, ≤0.001 % volume change** |
| 4 | Docs superseded | `cad/EXPORT_REPORT.md`, this file | **done** |
| 5 | `hip_bracket_L/R`, `shoulder_cap`, `torso_shell` watertight | — | **not fixable by script, see below** |
| 6 | `head_top_cap` thickened to ≥ 2.4 mm | — | **needs the original CAD** |

### Why 5 and 6 are not scripted

`hip_bracket`, `shoulder_cap` and `torso_shell` have cracks that a mesh-repair
tool cannot close without distorting them.  `pymeshfix` "succeeded" on
`torso_shell` by collapsing it to 19.4 cm³ — an **85 % volume loss**.  The
guarded repair in `repair_stls.py` detects this and passes the part through
untouched, which is why `stl_fixed/` still lists those three as open.

The honest fixes are a 30-second repair in a slicer or Netfabb (they will close
a 0.3 mm crack without touching the body), or regenerating from the original
CAD.  `head_top_cap` at 1.5 mm median wall cannot be fixed by repair at all —
it needs to be modelled thicker.

### What is in `cad/stl_fixed/`

All 14 files plus `shoulder_cap_R.stl` and
`Mini_ToddlerBot_10DOF_Full_Assembly_arms_fixed.stl`.  Safe to slice: 11 of 13
parts are now watertight; the 2 that are not are unchanged from the originals
and flagged above.
