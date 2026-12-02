"""
Blender Assembly Script for Mini-ToddlerBot (10-DOF)
Run inside Blender:
  blender --background --python cad/assemble_blender.py
Or open in Blender -> Scripting tab -> Run Script.
Outputs: cad/Mini_ToddlerBot_Final.blend
"""
import math
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parent
STL_DIR = ROOT / "stl"
OUT_BLEND = ROOT / "Mini_ToddlerBot_Final.blend"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name: str, hex_col: str, roughness: float, spec: float, coat: float):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        r = int(hex_col[1:3], 16) / 255.0
        g = int(hex_col[3:5], 16) / 255.0
        b = int(hex_col[5:7], 16) / 255.0
        bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = spec
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
    return mat


def import_part(stl_name: str, obj_name: str, rot_deg, loc_mm, mat, collection):
    stl_path = STL_DIR / stl_name
    if not stl_path.exists():
        print(f"[WARN] Missing STL: {stl_path}")
        return None
    bpy.ops.wm.stl_import(filepath=str(stl_path), global_scale=0.001)
    obj = bpy.context.active_object
    obj.name = obj_name
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    obj.location = tuple(v * 0.001 for v in loc_mm)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def main():
    clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    col = bpy.data.collections.new("Mini_ToddlerBot_10DOF")
    scene.collection.children.link(col)

    mat_black = make_material("MAT_Matte_Black", "#181A1D", 0.58, 0.35, 0.05)
    mat_red = make_material("MAT_Crimson_Red", "#B0121B", 0.42, 0.45, 0.15)

    # Assembled stack-up, mm -> m, matching cad/merge_assembled_stl.py.
    # foot 0-21, thigh 21-94, hip 94-116, torso 116-211, neck 211-241,
    # head 241-285 (neck_pan grew to 30 mm tall, so +12 vs the old 273).
    # Only the 10 real CSG parts exist; the previous version of this file
    # referenced torso_lid / shoulder_cap / head_visor_body / head_top_cap,
    # none of which exist in cad/stl/.
    parts = [
        ("torso_shell.stl",   "torso_shell",   (0, 0, 0), (0, 0, 116),  mat_black, None),
        ("neck_pan.stl",      "neck_pan",      (0, 0, 0), (0, 0, 211),  mat_black, "torso_shell"),
        ("head_shell.stl",    "head_shell",    (0, 0, 0), (0, 0, 241),  mat_red,   "neck_pan"),
        ("hip_bracket_L.stl", "hip_bracket_L", (0, 0, 0), (0,  26, 94), mat_red,   "torso_shell"),
        ("hip_bracket_R.stl", "hip_bracket_R", (0, 0, 0), (0, -26, 94), mat_red,   "torso_shell"),
        ("thigh_link_L.stl",  "thigh_link_L",  (0, 0, 0), (0,  26, 21), mat_black, "hip_bracket_L"),
        ("thigh_link_R.stl",  "thigh_link_R",  (0, 0, 0), (0, -26, 21), mat_black, "hip_bracket_R"),
        ("flat_foot_L.stl",   "flat_foot_L",   (0, 0, 0), (0,  26,  0), mat_black, "thigh_link_L"),
        ("flat_foot_R.stl",   "flat_foot_R",   (0, 0, 0), (0, -26,  0), mat_black, "thigh_link_R"),
        ("arm_link.stl",      "arm_link_L",    (0, 0, 0), (0,  44, 133), mat_black, "torso_shell"),
        ("arm_link.stl",      "arm_link_R",    (0, 0, 0), (0, -44, 133), mat_black, "torso_shell"),
    ]

    objs = {}
    for stl_name, obj_name, rot, loc, mat, _ in parts:
        obj = import_part(stl_name, obj_name, rot, loc, mat, col)
        if obj:
            objs[obj_name] = obj

    for _, obj_name, _, _, _, parent_name in parts:
        if parent_name and obj_name in objs and parent_name in objs:
            objs[obj_name].parent = objs[parent_name]
            objs[obj_name].matrix_parent_inverse = objs[parent_name].matrix_world.inverted()

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(f"Saved Blender assembly: {OUT_BLEND}")


if __name__ == "__main__":
    main()
