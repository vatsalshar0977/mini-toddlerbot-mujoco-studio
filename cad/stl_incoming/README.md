# Drop your STL files here

**Put every `.stl` you actually have into this folder, then tell me and I'll run the audit.**

Nothing here is authoritative yet — this is a staging area. Once I've checked the
files I'll tell you what to keep, what to replace, and what is missing.

---

## How to upload

**Option A — GitHub web UI (easiest)**

1. Open `cad/stl_incoming/` in the repo on github.com
2. **Add file ▾ → Upload files**
3. Drag all your `.stl` files in
4. **Commit changes**

**Option B — from your machine**

```bash
cp /path/to/your/parts/*.stl cad/stl_incoming/
git add cad/stl_incoming
git commit -m "Add my STLs"
git push
```

**Option C — zip them**

If you have a lot, upload a single `parts.zip` and I'll unpack it.

---

## What to include

Every printable part you actually have, named however you like. Please include:

- the four head/torso parts you mentioned: `head_visor_body`, `head_top_cap`,
  `shoulder_cap`, `torso_lid` (or whatever they are really called)
- anything else you printed successfully
- if you have **both** an old and a new version of a part, put both in — put the
  newer one in a subfolder named `new/`

Do **not** rename files to match my conventions. Keep your original names; I'll
work out what is what from the geometry.

---

## What I will check

`cad/audit_incoming_stls.py` runs automatically over everything in this folder
and reports, per file:

| Check | Why it matters |
|---|---|
| **Parses as binary or ASCII STL** | A "STL" that is actually a 3MF/OBJ will fail to print |
| **Watertight / manifold** | Non-manifold meshes slice badly or not at all |
| **Connected islands** | A part that splits into pieces will fall apart on the bed |
| **Triangles, bbox, volume** | Separates real CSG CAD (thousands of tris) from placeholders (84–144) |
| **Below-bed check** | Geometry dipping below z=0 won't sit on the plate |
| **Holes present?** | Counts through-bores so I can tell if a part has real servo pockets |
| **Duplicate detection** | Catches copies of the same part under two names |
| **Servo fit** | Places an 8-corner probe of the real MG90S body (23.0 × 12.4 × 28.8 mm) |
| **Stack reconciliation** | Compares your part heights against my stack-up and reports the new total height |

## Then I will

1. Tell you **which of my CAD files your parts supersede** (if any)
2. Re-point `assemble_blender.py` and `merge_assembled_stl.py` at your real parts
3. Report the **true standing height** and any interference
4. Flag anything that **cannot be printed or assembled** as-is
5. Update `verify_stls.py` so the checks run against your parts, not mine

---

## Run it yourself first (optional)

No dependencies beyond the standard library:

```bash
python3 cad/audit_incoming_stls.py
```

Add `--servo-fit` to include the MG90S clearance probes (needs `manifold3d`,
which my generator already uses).
