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

    # Exact 15-part assembly (mm -> m)
    parts = [
        ("torso_shell.stl",     "torso_shell",     (0, 90, 180),  (0, 0, 98),      mat_black, None),
        ("torso_lid.stl",       "torso_lid",       (0, -90, 180), (-32.5, 0, 98),  mat_black, "torso_shell"),
        ("hip_bracket_L.stl",   "hip_bracket_L",   (0, 0, 0),     (0, 26, 76),     mat_red,   "torso_shell"),
        ("hip_bracket_R.stl",   "hip_bracket_R",   (0, 0, 0),     (0, -26, 76),    mat_red,   "torso_shell"),
        ("thigh_link_L.stl",    "thigh_link_L",    (0, 90, 0),    (0, 26, 27),     mat_black, "hip_bracket_L"),
        ("thigh_link_R.stl",    "thigh_link_R",    (0, 90, 0),    (0, -26, 27),    mat_black, "hip_bracket_R"),
        ("flat_foot_L.stl",     "flat_foot_L",     (0, 0, 0),     (0, 26, 0),      mat_red,   "thigh_link_L"),
        ("flat_foot_R.stl",     "flat_foot_R",     (0, 0, 0),     (0, -26, 0),     mat_red,   "thigh_link_R"),
        ("arm_link.stl",        "arm_link_L",      (-90, 0, 0),   (0, 45, 165),    mat_black, "torso_shell"),
        ("arm_link.stl",        "arm_link_R",      (-90, 0, 180), (0, -45, 165),   mat_black, "torso_shell"),
        ("shoulder_cap.stl",    "shoulder_cap_L",  (90, 0, 0),    (0, 45, 165),    mat_red,   "torso_shell"),
        ("shoulder_cap.stl",    "shoulder_cap_R",  (90, 0, 180),  (0, -45, 165),   mat_red,   "torso_shell"),
        ("neck_pan.stl",        "neck_pan",        (0, 0, 0),     (0, 0, 193),     mat_black, "torso_shell"),
        ("head_visor_body.stl", "head_visor_body", (0, 0, 0),     (0, 0, 200),     mat_black, "neck_pan"),
        ("head_top_cap.stl",    "head_top_cap",    (180, 0, 0),   (0, 0, 238),     mat_red,   "head_visor_body"),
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
