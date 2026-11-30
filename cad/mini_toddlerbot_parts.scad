// Mini-ToddlerBot 10-DOF Parametric 3D-Printable Chassis (OpenSCAD)
// Matches model/mini_toddlerbot.xml exact dimensions + MG90S tolerances.
// Print in PLA+ or PETG: 0.20mm layer, 3 walls, 20% gyroid infill.

$fn = 48;

// MG90S Servo Exact Dimensions + 0.25mm PLA Clearance
mg90s_w = 12.4;
mg90s_l = 23.0;
mg90s_h = 28.8;
ear_cc  = 27.8;
m2_hole = 2.1;
horn_bore = 4.9;

module mg90s_pocket() {
    cube([mg90s_l, mg90s_w, mg90s_h], center=true);
    translate([-ear_cc/2, 0, 0]) cylinder(d=m2_hole, h=mg90s_h+10, center=true);
    translate([ ear_cc/2, 0, 0]) cylinder(d=m2_hole, h=mg90s_h+10, center=true);
}

// 1. Torso Shell (65 x 90 x 95 mm) with 52mm hip spacing & OLED/LiPo bays
module torso_shell() {
    difference() {
        minkowski() {
            cube([61, 86, 91], center=true);
            sphere(r=2);
        }
        // Hollow electronics & low-mounted 2S LiPo bay
        translate([0, 0, 2]) cube([55, 78, 82], center=true);
        // Front 0.96" OLED cutout (27.3 x 14mm visible)
        translate([31, 0, 10]) cube([6, 26, 14], center=true);
        // Left & Right Hip Roll MG90S pockets (+/-26mm Y = 52mm spacing)
        translate([0,  26, -42]) rotate([0, 90, 0]) mg90s_pocket();
        translate([0, -26, -42]) rotate([0, 90, 0]) mg90s_pocket();
        // Left & Right Shoulder MG90S pockets
        translate([0,  42, 28]) rotate([90, 0, 0]) mg90s_pocket();
        translate([0, -42, 28]) rotate([90, 0, 0]) mg90s_pocket();
        // Head Pan servo pocket
        translate([0, 0, 44]) mg90s_pocket();
    }
}

// 2. Hip Bracket (connects Hip Roll -> Hip Pitch, 22mm drop)
module hip_bracket() {
    difference() {
        cube([34, 26, 24], center=true);
        translate([0, 0, -2]) mg90s_pocket();
        translate([0, 0, 11]) cylinder(d=horn_bore, h=6, center=true);
    }
}

// 3. Thigh Link (76mm hip-pitch to ankle-pitch)
module thigh_link() {
    difference() {
        cube([28, 24, 76], center=true);
        translate([0, 0,  26]) rotate([90, 0, 0]) cylinder(d=horn_bore, h=28, center=true);
        translate([0, 0, -26]) rotate([90, 0, 0]) mg90s_pocket();
    }
}

// 4. Flat Foot (70 x 45 x 12 mm)
module flat_foot() {
    difference() {
        union() {
            cube([70, 45, 8], center=true);
            translate([-4, 0, 10]) cube([26, 26, 16], center=true);
        }
        translate([-4, 0, 12]) rotate([90, 0, 0]) cylinder(d=horn_bore, h=30, center=true);
    }
}

// Preview layout
translate([0, 0, 50]) torso_shell();
translate([80,  26, 12]) hip_bracket();
translate([80, -26, 12]) hip_bracket();
translate([130, 26, 38]) thigh_link();
translate([130,-26, 38]) thigh_link();
translate([190, 30, 4])  flat_foot();
translate([190,-30, 4])  flat_foot();
