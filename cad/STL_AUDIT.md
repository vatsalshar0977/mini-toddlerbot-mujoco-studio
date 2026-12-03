# Audit of the uploaded STL set

**Subject:** the 14 files in `cad/stl_incoming/` (13 unique parts + 1 assembly), pulled from `origin/main`.
**Method:** every file parsed as binary STL. Measured: triangle/vertex counts, bounding boxes, enclosed volume, boundary-loop topology, genus, wall thickness (600 ray casts per part), circular bore diameters (cross-section circle fits), assembly island decomposition, mirror-symmetry via KD-tree, and solid interference via 2D boolean cross-sections.
**Every number below is measured. Nothing is asserted from the model's intent.**

---

## Verdict

The geometry is **real, and mostly good**. 10 of the 14 files are clean, closed and correct, the hardware features are all genuinely there, and the volume accounting is exact.

But there are **five concrete defects**, and **three of them are real bugs, not cosmetic**: the shoulder caps are not handed, one arm sits 4 mm inside the torso, and the robot is **26 mm taller and 20 mm deeper than every document in the repo says**.

None of this is "the upload is broken". It's a model that needs five specific fixes before you print 342 cm³ of plastic.

---

## 1. What is genuinely right

| Check | Result |
|---|---|
| All files parse as valid binary STL | **14 / 14** |
| Placeholder or degenerate meshes | **none** (2,413 – 22,850 tris per part) |
| Volume accounting | 13 files ×1 + `arm_link` + `shoulder_cap` = **342.825 cm³** vs assembly **342.837 cm³** — **matches to 0.01 cm³**, so nothing is missing or double-placed |
| Feet on the bed | both feet start at exactly **Z = 0.0** |
| Real MG90S hardware features present | **7.05 mm** bearing bores (683ZZ), **4.90 mm** horn bores, **2.15 mm** M2 clearance, **1.85 mm** holes on **7.5 mm pitch** = M2 servo-tab pattern |
| Design holes are clean | every single boundary loop in the whole set is **0.09 – 0.44 mm** across. That is a *crack*, not a hole. **No design hole leaks.** |
| `arm_link` is genuinely non-handed | self-symmetric about X to **0.077 mm** → using one file for both arms is **correct**, do not re-model it |
| L/R pairs are true mirrors | `foot`, `thigh_link`, `hip_bracket` all verified congruent under Y-mirror, placed at **±26.0 mm** |

Weight check: 342.84 cm³ at PLA 1.24 g/cm³ ≈ **425 g**. Size your servo torque against that, not against a 200 g spec sheet.

---

## 2. The defects

### D1 — `shoulder_cap` is not handed, so one arm wears the cap backwards ★ worst

Only one `shoulder_cap.stl` exists, but the assembly uses it on both arms.

**The part is genuinely asymmetric** — mirroring it about its own X mid-plane leaves a **4.00 mm** deviation at the worst vertex. So it *must* be a handed part.

**The two placements are congruent under a 180° rotation about Z, and under nothing else:**

| Transform | Congruent? |
|---|---|
| identity | no |
| mirror Y | no |
| mirror X | no |
| **rotate 180° about Z** | **YES** |

A 180° spin is not a mirror. If the cap is a handed cowl — and the bore pattern says it is (a 7.05 mm bearing boss off-centre at Z 0, two 2.65 mm holes at X ±8) — then **one arm's cap faces the wrong way**.

It is also placed **0.5 mm off centre**: cap A spans X −17.5…+17.0, cap B spans X −17.0…+17.5.

**Fix:** export a mirrored `shoulder_cap_R`, place both at X ±17.25.

---

### D2 — The left arm is 4 mm inside the torso, and the two arms are not symmetric ★

The arms are *not* mirror-placed. Their Y centres are:

| | Y span | centre |
|---|---|---|
| arm at −Y | −51.0 … −41.0 | **−46.0** |
| arm at +Y | +51.0 … +61.0 | **+56.0** |

**A 10 mm mismatch on a part that is symmetric to 0.08 mm.** They should be at ±46 or ±56, not one of each.

The torso spans Y −45 … +45, so the −Y arm's inner **4 mm is inside the torso's outer wall** — for the arm's entire 88 mm length. Confirmed by 2D cross-section containment: **62 of 432** section points of the −Y arm fall inside the torso outline; **0** for the +Y arm.

Result: the left arm will not seat without filing, and cannot swing freely.

**Fix:** re-place both arms symmetrically at ±56 (clear of the torso), or move them to ±46 and cut a 4 mm relief in the torso side wall.

**Other interference** (2D boolean cross-sections, exact):

| Pair | Max overlap area | Where |
|---|---|---|
| `head_visor_body` × `neck_pan` | **132 mm²** | Z = 268 — visor bottom sits 4.5 mm into the neck turret |
| `shoulder_cap` × `arm_link` | **79 mm²** | Z 224–236 |
| `torso_shell` × `shoulder_cap` | **57 mm²** | X ≈ ±8 |

---

### D3 — Height and footprint contradict every document in the repo

| | Repo says | Real files | Error |
|---|---|---|---|
| Height | 285 mm | **310.5 mm** | **+25.5 mm (8.9%)** |
| Width | 70 mm | **74.5 mm** | +4.5 mm |
| Depth | 106 mm | **126 mm** | **+20 mm (18.9%)** |

Stale sources: `cad/EXPORT_REPORT.md` (285 / 70 / 106), `cad/generate_claude_flaws_pdf.py` (285), `cad/merge_assembled_stl.py` (hard-coded 0→285), `cad/assemble_blender.py` (241–285).

Anything sized from those numbers — shelf clearance, cable runs, camera height, balance maths — is wrong by up to 20 mm.

**Real stack (z, mm):**
`foot 0–27 · thigh 21–117.2 · hip 112–152 · torso 148–244 · neck_pan 244–268.5 · visor 264–300.5 · top_cap 300.5–310.5`

The uploaded parts supersede my CSG model. The docs must be regenerated from the assembly.

---

### D4 — Six parts are not watertight

| Part | Open edges | Non-manifold | What it actually is |
|---|---|---|---|
| `shoulder_cap` | 4 | **10** | 1 solid shell (4,094 mm³) + **5 sliver shells of 1–3 triangles each** |
| `thigh_link` L/R | 1 | **6** | zero-area sliver at a seam |
| `hip_bracket` L/R | 4 | 5 | slivers + 1 triangle of negative volume |
| `torso_shell` | 3 | **8** | a 2.89 mm slit, only 0.27 mm wide |
| `neck_pan` | 6 | 0 | two cracks, 0.35 and 0.44 mm |
| `head_visor_body` | 3 | 0 | one 0.09 mm crack |

**Clean:** `arm_link`, `flat_foot` L/R, `head_top_cap`, `torso_lid`.

None of these are design features. They are sub-millimetre cracks and degenerate triangles — a 30-second repair in Netfabb or Windows 3D Builder. Most slicers paper over them silently, but a slicer that "repairs" by deleting a sliver can leave a pinhole in a wall.

---

### D5 — Thin walls where it matters

Median wall, and 1st-percentile (600 ray casts per part):

| Part | median | p1 | note |
|---|---|---|---|
| `head_top_cap` | **1.50 mm** | **1.00 mm** | thinnest part in the model — and it is the crown |
| `torso_shell` | 3.00 | 1.15 | |
| `head_visor_body` | 3.00 | 1.35 | |
| `thigh_link` | 3.50 | 0.04 | p1 is a sliver, see D4 |
| `torso_lid` | 3.00 | 0.47 | |
| `hip_bracket` | 5.06 | 0.02 | p1 is a sliver, see D4 |
| `arm_link` | 10.00 | 0.05 | p1 is a sliver, see D4 |

`head_top_cap` at 1.5 mm median on a 48 × 63 mm lid is three perimeters. Fine for a shelf; marginal for something that gets picked up by the head.

---

## 3. What I could not determine

- Whether D1's 180° rotation happens to be harmless because the cap's boss is centred in practice. The mesh is asymmetric by 4 mm, so I'm treating it as a defect — but if you know the cap is a plain cowl, this drops to cosmetic.
- Whether the D2 overlaps are deliberate press-fits. 213 mm² over 88 mm is a clash, not a press-fit.
- Print orientation, material, nozzle. All wall numbers assume FDM at 0.4 mm.

---

## 4. Fix list, in order

| # | Fix | Which |
|---|---|---|
| 1 | Export a mirrored `shoulder_cap_R`; place both at X ±17.25 | D1 |
| 2 | Re-place both `arm_link`s symmetrically at ±56 (or relief the torso wall) | D2 |
| 3 | Lift `head_visor_body` 4.5 mm, or cut the neck turret down | D2 |
| 4 | Regenerate `EXPORT_REPORT.md`, the flaws PDF, `merge_assembled_stl.py`, `assemble_blender.py` from 310.5 / 74.5 / 126 | D3 |
| 5 | Repair the 6 non-watertight parts, then re-run `cad/audit_incoming_stls.py` | D4 |
| 6 | Thicken `head_top_cap` to ≥ 2.4 mm | D5 |

Items 1–3 and 6 need model changes. Item 4 is documentation, and I can do it now. Item 5 is a five-minute slicer job on your side.

---

*Reproduce with:* `python3 cad/audit_incoming_stls.py cad/stl_incoming/*.stl`
*Measured 2026-11-30 against the `origin/main` files now in `cad/stl_incoming/`.*
