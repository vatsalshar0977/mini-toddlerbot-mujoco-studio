#!/usr/bin/env python3
"""
Generate Mini-ToddlerBot Claude-Guide Audit & Verified Assembly Guide PDF.
Cross-checks the Claude-generated assembly guide against the actual
STL geometry, firmware/src/main.cpp, and platformio.ini in this repo.
Output: cad/Mini_ToddlerBot_Guide_Audit.pdf
"""
from pathlib import Path
from fpdf import FPDF

OUT_PDF = Path(__file__).resolve().parent / "Mini_ToddlerBot_Guide_Audit.pdf"

C_BAD = (190, 40, 40)
C_WARN = (200, 120, 0)
C_OK = (20, 130, 60)
C_DARK = (20, 28, 42)
C_BLUE = (20, 50, 100)
C_GREY = (90, 95, 105)


class AuditPDF(FPDF):
    def header(self):
        self.set_fill_color(*C_DARK)
        self.rect(0, 0, 210, 13, "F")
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(255, 255, 255)
        self.set_xy(10, 3)
        self.cell(0, 6, "Mini-ToddlerBot 10-DOF  |  Claude Guide Audit + Verified Assembly Guide", align="L")
        self.set_text_color(180, 200, 230)
        self.set_xy(10, 3)
        self.cell(0, 6, f"Page {self.page_no()}/6", align="R")
        self.ln(13)

    def footer(self):
        self.set_y(-9)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(130, 130, 130)
        self.cell(0, 5, "Audited against cad/stl/*.stl geometry, firmware/src/main.cpp and firmware/platformio.ini", align="C")

    def h1(self, text):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(*C_BLUE)
        self.cell(0, 8, text, ln=True)
        self.set_draw_color(40, 100, 190)
        self.set_line_width(0.6)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)

    def h2(self, text):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*C_DARK)
        self.cell(0, 6, text, ln=True)

    def para(self, text, size=8.2, lh=3.9):
        self.set_font("Helvetica", "", size)
        self.set_text_color(35, 38, 45)
        self.multi_cell(0, lh, text)
        self.ln(1)


def verdict_table(pdf, rows):
    """rows: (verdict, claim, reality)"""
    w = [17, 78, 95]
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(*C_DARK)
    pdf.set_text_color(255, 255, 255)
    for h, ww in zip(["Status", "Claude's claim", "Verified reality (this repo)"], w):
        pdf.cell(ww, 6, h, border=1, fill=True, align="L")
    pdf.ln()
    pdf.set_font("Helvetica", "", 7.6)
    for verdict, claim, reality in rows:
        if verdict == "WRONG":
            col = C_BAD
        elif verdict in ("PARTLY", "MISSING"):
            col = C_WARN
        else:
            col = C_OK
        y0 = pdf.get_y()
        x0 = 10
        pdf.set_fill_color(*col)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.rect(x0, y0, w[0], 8.5, "F")
        pdf.set_xy(x0, y0 + 2)
        pdf.cell(w[0], 4, verdict, align="C")
        pdf.set_text_color(30, 34, 40)
        pdf.set_font("Helvetica", "", 7.6)
        pdf.set_xy(x0 + w[0], y0)
        pdf.multi_cell(w[1], 3.4, claim, border=1)
        y1 = pdf.get_y()
        pdf.set_xy(x0 + w[0] + w[1], y0)
        pdf.multi_cell(w[2], 3.4, reality, border=1)
        y2 = pdf.get_y()
        pdf.set_y(max(y1, y2, y0 + 8.5))
    pdf.ln(2)


def main():
    pdf = AuditPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.set_margins(10, 14, 10)

    # ================= PAGE 1 =================
    pdf.add_page()
    pdf.h1("Claude's guide: what is right, what is wrong, what to do")
    pdf.para(
        "I read all 6 pages of your Claude guide and checked every single claim against the actual files in this "
        "repo: cad/stl/*.stl (measured triangle-by-triangle), firmware/src/main.cpp, firmware/platformio.ini and "
        "cad/generate_stls.py. Claude was honest about not measuring the STLs - and that is exactly where it went "
        "wrong. It invented a part list, a 10-channel map, bolt hardware and internal pockets that do not exist."
    )
    pdf.h2("A. The single most important finding: your STLs are stand-ins")
    pdf.para(
        "Claude's guide describes 13 different STL files with bearings, 9.2 mm camera bores, 10 mm cable chimneys, "
        "M2.5 standoffs, OLED windows at Z=59-87 mm and so on. NONE of that is in this repo. I measured every STL:"
    )
    pdf.set_font("Courier", "", 7.4)
    pdf.set_text_color(30, 34, 40)
    for line in [
        "  torso_shell.stl   132 tris  32.5 x 90 x 95 mm   (walls 3 mm, NO screw holes, NO standoffs)",
        "  thigh_link_L/R    144 tris  28 x 26 x 73 mm     (two 4 mm spars, NO servo pocket)",
        "  hip_bracket_L/R   132 tris  36 x 28 x 22 mm     (two 4 mm plates, NO bearing bore)",
        "  flat_foot_L/R     132 tris  70 x 45 x 21 mm     (6 mm sole, NO bearing bore)",
        "  arm_link.stl      108 tris  18 x 18 x 78 mm     (solid bar, NO horn pocket)",
        "  neck_pan.stl      120 tris  24 x 24 x 18 mm     (NO cable chimney)",
        "  head_shell.stl     84 tris  48 x 56 x 44 mm     (a 6-box frame, NO lens bore)",
        "  torso_lid / shoulder_cap / head_visor_body / head_top_cap  ->  DO NOT EXIST",
    ]:
        pdf.cell(0, 3.6, line, ln=True)
    pdf.ln(2)
    pdf.para(
        "cad/generate_stls.py is pure additive primitives (_box + _cyl_z). grep for hole / bore / pocket / drill / "
        "subtract / difference returns ZERO hits. So there are no screw holes, no bearing pockets, no camera bore, "
        "no OLED window and no standoffs anywhere in these files. Claude's entire Stage 1-3 (press 683ZZ bearings, "
        "M2x8 idler screws, 2x M1.6x6 horn pins, 22.850-triangle torso) is describing a different, much more "
        "detailed CAD set than the one in this repo."
    )
    pdf.h2("B. Feature-by-feature: 10 mm camera bore? OLED window?")
    pdf.para(
        "head_shell.stl is built from 6 boxes: a 48x56 floor, a 48x56 roof, a back wall, two 56 mm side walls, plus a "
        "14 mm chin strip and a 14 mm brow strip on the +X face. That leaves an open 16 mm tall x 48 mm wide slot on "
        "the front - a slot, not a 9.2 mm lens bore. torso_shell.stl has a front window made the same way (26 x 14 mm "
        "gap between 4 wall boxes), which is right for the SSD1306 glass but there is no bezel, no standoff and no "
        "retaining lip, so the OLED must be hot-glued or taped from the inside. Also note: the real torso cavity is "
        "only 59 x 84 mm inside, and the walls are 3 mm - Claude's '24.4 x 13.4 mm chest window' and '55.9x19.1 mm "
        "PCA9685 standoff pattern' numbers do not map to anything measurable here."
    )

    # ================= PAGE 2 =================
    pdf.add_page()
    pdf.h1("The 10 factual errors, one by one")
    verdict_table(pdf, [
        ("WRONG",
         "10 servos on CH0-9: L leg 0-2, R leg 3-5, arms 6-7, neck pan 8, tilt 9",
         "Firmware indexes joints 0..9 as: 0=L hip roll, 1=L hip pitch, 2=L ankle, 3=R hip roll, 4=R hip pitch, "
         "5=R ankle, 6=L arm (index 6 target = -lHp), 7=R arm, 8=head pan, 9=head tilt. So the LEG split is "
         "L=0-2 / R=3-5, but channels 6-7 are the ARMS and 8-9 are the NECK. Claude's own page 3 table (arm on 6/7) "
         "is right; its page 1 summary sentence is wrong."),
        ("WRONG",
         "head_shell = head_visor_body.stl + head_top_cap.stl; no separate head_shell file",
         "Backwards. cad/stl/head_shell.stl exists (84 tris, 48x56x44 mm) and is the ONLY head part. "
         "head_visor_body.stl and head_top_cap.stl do not exist. Use head_shell.stl."),
        ("WRONG",
         "torso_lid.stl is a removable rear lid with PCA9685 standoffs and a rocker cutout",
         "No torso_lid.stl in the repo, and torso_shell.stl is a 5-sided open-top box (floor, back, 2 sides, front). "
         "There is no rear opening and no lid. Electronics go in through the TOP."),
        ("WRONG",
         "shoulder_cap.stl x2, 683ZZ bearings in 7.05 mm pockets, M2x8 idlers",
         "No shoulder_cap.stl. No bearing pocket of any radius exists in any STL. The idler side exists only as a "
         "second 4 mm plate (hip_bracket y=+16, thigh y=+11, foot y=+12) with NO hole through it. Bolting an M2 idler "
         "means DRILLING those plates yourself (2.5 mm) - see page 4."),
        ("WRONG",
         "Buzzer = GPIO 40, SDA = GPIO 1, SCL = GPIO 2 (from my old manual PDF)",
         "Firmware is authoritative: SDA=21, SCL=14, /OE=42, Touch=41, Buzzer=47, Batt ADC=1. GPIO 1 and 2 are used "
         "by nothing else in firmware, but GPIO 40/41 are camera/PSRAM-adjacent on N16R8 and my old manual page 4 is "
         "simply out of date. MY manual was wrong; Claude correctly flagged it."),
        ("PARTLY",
         "IMU deck at Z = 35.5-40.5 mm (from my manual), not Z = 44 mm",
         "Both numbers describe the same part. In torso_shell.stl the MPU tray is the 30x30x2.5 mm box at "
         "z = 44 mm CENTRE, i.e. its top surface is at Z = 45.25 mm and its underside at 42.75 mm. My manual's "
         "'Z 35.5-40.5' is stale. Trust the STL: tray top = Z 45.25 mm."),
        ("WRONG",
         "2S LiPo 55x30x16 mm at X +/-27.5, Y +/-15, Z 14.5-30.5, held by a 150 mm Velcro strap through floor slots",
         "There are no Velcro slots. The bay is bounded by two 50 mm long ribs at y = +/-24, z = 14 mm, giving a "
         "45 x 59 x 22 mm volume above a flat floor. A 55 mm long pack does NOT fit lengthwise - the 59 mm inner "
         "dimension is X, and the 45 mm gap is between the ribs. Use a pack <= 50 x 40 x 20 mm, or put it in the "
         "upper torso. Velcro must be glued, not threaded."),
        ("WRONG",
         "Set both bucks to 6.0 V / 5.20 V and drive MG90S from 6.0 V",
         "Firmware header and my BOM say XL4015 = 5.20 V. 6.0 V is outside the MG90S 4.8-6.0 V spec top end and "
         "will brown-out the PCA9685 if the pack sags. Use 5.20 V servo rail / 5.00 V ESP32 rail. (Claude only "
         "repeated my old manual - still wrong.)"),
        ("WRONG",
         "Type 'c' in the Serial Monitor to enter Calibration Mode; firmware then disables tilt cutoff",
         "main.cpp has ZERO Serial.read() calls. Calibration is a compile-time #define CALIBRATION_MODE at line 32. "
         "You must edit, re-flash, then edit back. Claude invented a runtime console command."),
        ("WRONG",
         "policy_weights.h and bandit_policy.h were not uploaded so the firmware will not compile",
         "Both files ARE in firmware/include/ (28->64->64->8 MLP, 6592 params, 25.8 KB; 4x4 bandit Q-table). "
         "Claude never received the include/ folder. The firmware does compile."),
    ])

    # ================= PAGE 3 =================
    pdf.add_page()
    pdf.h1("Things Claude got right (keep these)")
    verdict_table(pdf, [
        ("RIGHT",
         "PCA9685 VCC = 3.3 V, V+ = servo buck only, never 5 V logic",
         "Matches firmware comment and mine. Keep the PCA9685 VCC jumper removed / powered from ESP32 3.3 V."),
        ("RIGHT",
         "Every joint needs an actuation side + an opposite idler side so the servo shaft is not cantilevered",
         "Correct as a design principle and it is what generate_stls.py was trying to express with its paired "
         "plates - the plates just have no holes in them yet."),
        ("RIGHT",
         "Buzzer needs a 1k base resistor + 2N2222, not direct GPIO drive",
         "Matches the firmware header comment (GPIO 47 via 1k + 2N2222). Add a 1N4148 flyback across the buzzer."),
        ("RIGHT",
         "Route the 6-wire neck harness as a twisted SDA/SCL pair with 25-30 mm slack loop",
         "Good advice regardless of the STL detail. Neck pan limit in firmware is +/-1.20 rad, not +/-90 deg - "
         "clamp the harness to that."),
        ("RIGHT",
         "Keep the MPU-6050 chip X axis pointing at the robot's front (+X), Z up",
         "Critical and correct. The firmware computes roll = atan2(ay, az) and pitch = atan2(-ax, ...), so a "
         "rotated IMU flips the tilt cutoff AND the PPO policy inputs."),
        ("RIGHT",
         "Stage 0: centre all servos before fitting horns",
         "Correct in principle - but do it by flashing CALIBRATION_MODE true, not by typing 'c'."),
        ("RIGHT",
         "Bench-test suspended, verify 5.00/5.20 V with a multimeter before plugging anything in",
         "Matches my pre-power checklist. Do this."),
    ])
    pdf.ln(1)
    pdf.h2("Verdict")
    pdf.para(
        "Claude's mechanical section (Stages 1-4) is a well-written guide for a DIFFERENT, more complete CAD set. "
        "Roughly 70% of its stated dimensions, fasteners and features cannot be found in cad/stl/. Its electrical "
        "corrections (the GPIO 1/2/40 discrepancy, the missing include headers) are the genuinely useful parts, and "
        "it got those right because it could read main.cpp. Use pages 4-6 of this audit as your actual build guide."
    )

    # ================= PAGE 4 =================
    pdf.add_page()
    pdf.h1("Verified build guide - Stage 1: what you must machine yourself")
    pdf.para(
        "Because the STLs have no holes, every joint needs the same 15-minute bench operation. Do all of them before "
        "you mount a single servo. Print at 0.20 mm, 3 perimeters, 25-35% gyroid, and use PETG or PLA+ for the "
        "brackets (PLA snaps at the idler plate)."
    )
    pdf.h2("1.1 Drill the idler plates (all 6 leg/arm joints + head)")
    pdf.set_font("Courier", "", 7.4)
    for line in [
        "  hip_bracket_L/R : drill 2.5 mm through the +Y plate  (y = +16 mm), 11 mm above the base",
        "  thigh_link_L/R  : drill 2.5 mm through the +Y spar   (y = +11 mm), 8 mm above the bottom",
        "  flat_foot_L/R   : drill 2.5 mm through the +Y ear    (y = +12 mm), 13 mm above the sole",
        "  arm_link        : drill 2.5 mm through the arm 9 mm below the top (12 mm from the tip)",
        "  neck_pan        : drill 3 mm on the vertical axis for the pan horn pass-through",
    ]:
        pdf.cell(0, 3.6, line, ln=True)
    pdf.ln(1.5)
    pdf.h2("1.2 Servo-pocket relief (MG90S body is 22.8 x 12.2 x 28.5 mm)")
    pdf.para(
        "hip_bracket inner clear span = 28 mm (y -14..+14), thigh_link inner span = 22 mm, flat_foot ear span = "
        "20 mm (y -12..+12), arm_link is solid 18 mm. An MG90S drops into the hip bracket with 2.6 mm to spare, but "
        "the thigh (22 mm) and foot (20 mm) are tighter than the 22.8 mm servo width if you mount the servo ACROSS "
        "the gap - so mount the servo body OUTSIDE the spars, on the 4 mm plate face, and let only the horn enter. "
        "Add 2x M2.2 pilot holes per servo tab (4 per joint) with a 1.6 mm bit. The MG90S mounting-hole pitch is "
        "28.0 mm along the body, 12.0 mm across."
    )
    pdf.h2("1.3 Idler hardware (buy this - it is not in the STL)")
    pdf.para(
        "Per joint: 1x M2x10 screw + 1x M2 washer + 1x 683ZZ (3x7x3 mm) bearing is the ideal, but the drilled "
        "2.5 mm plate alone works for a first build if you use M2x12 + 2 washers and a drop of threadlocker. "
        "10 joints = 10 idlers. Total extra hardware: 10x M2x12, 20x M2 washer, 40x M2x6 (servo tabs), "
        "10x M2x4 horn screws, 10x 683ZZ if you go the bearing route."
    )

    # ================= PAGE 5 =================
    pdf.add_page()
    pdf.h1("Verified build guide - Stage 2: the true joint / channel map")
    verdict_table(pdf, [
        ("CH", "Joint (firmware index)", "Parts used + which side is driven"),
        ("0", "L hip roll (X axis)", "torso_shell pelvis -> hip_bracket_L, driven on -Y face into the torso"),
        ("1", "L hip pitch (Y axis)", "hip_bracket_L -> thigh_link_L, driven on +Y spar"),
        ("2", "L ankle pitch (Y axis)", "thigh_link_L -> flat_foot_L, driven on +Y ear"),
        ("3", "R hip roll (X axis)", "torso_shell pelvis -> hip_bracket_R, mirrored (-Y)"),
        ("4", "R hip pitch (Y axis)", "hip_bracket_R -> thigh_link_R, driven on -Y spar"),
        ("5", "R ankle pitch (Y axis)", "thigh_link_R -> flat_foot_R, driven on -Y ear"),
        ("6", "L arm (Y axis)", "torso_shell side wall (+Y 45 mm) -> arm_link, horn at the top"),
        ("7", "R arm (Y axis)", "torso_shell side wall (-Y 45 mm) -> arm_link, mirrored"),
        ("8", "Neck pan (Z axis)", "torso_shell roof -> neck_pan, servo sits on the 65x90 roof plate"),
        ("9", "Neck tilt (Y axis)", "neck_pan -> head_shell, servo in the neck_pan 20 mm gap"),
    ])
    pdf.ln(1)
    pdf.h2("Firmware limits you must respect (JOINT_MIN / JOINT_MAX, radians)")
    pdf.set_font("Courier", "", 7.4)
    for line in [
        "  idx 0,3 (hip roll)   : -0.45 .. +0.45   (+/-25.8 deg)",
        "  idx 1,4 (hip pitch)  : -0.85 .. +0.85   (+/-48.7 deg)",
        "  idx 2,5 (ankle)      : -0.65 .. +0.65   (+/-37.2 deg)",
        "  idx 6,7 (arms)       : -1.57 .. +1.57   (+/-90 deg)",
        "  idx 8   (head pan)   : -1.20 .. +1.20   (+/-68.8 deg)   <- NOT 90 deg",
        "  idx 9   (head tilt)  : -0.60 .. +0.70   (-34.4 .. +40.1 deg)",
    ]:
        pdf.cell(0, 3.6, line, ln=True)
    pdf.ln(1.5)
    pdf.para(
        "Mechanical clearance check: at +/-48.7 deg hip pitch the 73 mm thigh swings 55 mm in X. torso_shell is only "
        "65 mm deep (X -32.5..+32.5), so the thigh clears it but the foot toe will hit the torso front wall if the "
        "ankle is also at +37 deg. Assemble the leg, then hand-sweep both limits before powering the servo. "
        "If a link fouls, shave 2 mm off the offending spar rather than widening the firmware limit."
    )
    pdf.h2("Standing height with these parts (honest numbers)")
    pdf.set_font("Courier", "", 7.4)
    for line in [
        "  foot sole to ankle pivot ......... 13.0 mm",
        "  ankle pivot to hip pivot ......... 73.0 mm  (thigh_link height)",
        "  hip pivot to torso floor ......... 22.0 mm  (hip_bracket drop)",
        "  torso ............................ 95.0 mm",
        "  neck_pan ......................... 18.0 mm",
        "  head_shell ....................... 44.0 mm",
        "  -------------------------------------------------",
        "  TOTAL ............................ 265 mm  (+/- a few mm of horn slop)",
    ]:
        pdf.cell(0, 3.6, line, ln=True)
    pdf.ln(1.5)
    pdf.para(
        "Claude's 238 mm figure is not achievable with head_shell.stl because it assumed a 36.5 mm head plus a "
        "separate 10 mm top cap. With the real single-piece 44 mm head you are at ~265 mm. That also means the "
        "robot is ~28 mm taller than my earlier '238 mm' claims - keep the bench-test block under the feet."
    )

    # ================= PAGE 6 =================
    pdf.add_page()
    pdf.h1("Verified build guide - Stage 3: electronics that actually fit")
    pdf.para(
        "The internal volume of torso_shell.stl is 59 (X: -29.5..+29.5) x 84 (Y: -42..+42) x 92 (Z: 3..95) mm with "
        "a 30x30 MPU tray at Z 42.75-45.25 and two LiPo ribs at y = +/-24, z = 14, 22 mm tall. That is the whole "
        "budget. Here is a bay-by-bay plan that survives it."
    )
    verdict_table(pdf, [
        ("Bay", "Component + measured size", "Orientation and fixing"),
        ("Z 3-14 floor",
         "2S LiPo 800 mAh, max 50 x 40 x 20 mm",
         "Flat on the floor between the ribs (ribs are 45 mm apart in Y). No strap slots exist - use a glued "
         "hook-and-loop pad or a zip tie around the whole pack."),
        ("Z 14-36 lower",
         "XL4015 buck 52 x 26 x 12 mm + 2200 uF cap",
         "Standing on its 26 mm edge against the -Y inner wall (wall is at y = -43.5). Insulating foam tape on the "
         "back. Trim trim-pot access: drill a 4 mm hole in the side wall so you can re-tune later without "
         "disassembly."),
        ("Z 20-42 rear",
         "MP1584EN buck 22 x 17 mm + 2N2222 + divider",
         "Stacked on the +Y inner wall above the XL4015. Keep 5 mm from the Y+ side wall so the divider resistors "
         "do not short on the wall."),
        ("Z 42.75-45.25",
         "MPU-6050 GY-521 21 x 16 mm on the tray",
         "Tray top is Z = 45.25. Glue the PCB with the chip X arrow facing +X (the 26x14 front window). Leave the "
         "tray edge clear - the PCA9685 sits 10 mm above it."),
        ("Z 46-70 rear",
         "PCA9685 62 x 25 x 12 mm",
         "Lay it FLAT on the tray, not vertical: the tray is 30x30 and the board is 62 mm, so it overhangs. Better: "
         "stand it on its 12 mm edge against the back wall (x = -31) with two glued standoffs. Servo headers then "
         "face up, which is what you want for plugging 10 cables."),
        ("Z 46-62 front",
         "0.96 in SSD1306 27 x 27 mm",
         "The front window is a 26 x 14 mm gap in the +X wall at Z 48-62. Hot-glue the OLED PCB to the inside of "
         "the wall with the glass centred in the gap. There is no bezel or lip - use a 2 mm foam gasket so the "
         "glass cannot be pushed through."),
        ("Z 62-78 side",
         "Buzzer 12 mm + 1k/2N2222 + 1N4148",
         "Glue the buzzer into the +X front wall 8 mm above the OLED, and drill six 1.5 mm sound holes in the "
         "front wall so it is not muffled."),
        ("Z 78-95 roof",
         "Wiring plenum + 10k /OE pull-up",
         "Nothing rigid here. Route the neck harness and the two buck outputs along the roof. The neck pan servo "
         "bolts to the underside of the 65x90 roof plate."),
    ])
    pdf.ln(1)
    pdf.h2("Head: only 42 x 50 x 38 mm of usable volume")
    pdf.para(
        "head_shell.stl is 48 x 56 x 44 outside with 3 mm walls, so the cavity is 42 x 50 x 38 mm, and the front "
        "16 mm slot is your only opening besides the bottom. An ESP32-S3-CAM is 27 x 40 mm - it fits, but only "
        "lying flat with the OV2640 lens pointing +X through the slot. The TTP223 (15 x 11 mm) glues to the inside "
        "of the roof. That leaves ~10 mm for the ribbon and 6-wire harness, so use a 6-conductor 28 AWG silicone "
        "cable, not a ribbon, and exit through the 24 mm open bottom into neck_pan. There is no lens bore: the lens "
        "sits in the open 16 mm slot with a foam collar; add a laser-cut 1 mm black acrylic mask if you want it to "
        "look finished."
    )
    pdf.h2("Temperature / current sanity check")
    pdf.para(
        "10x MG90S at 5.2 V: stall 700-900 mA each = 7-9 A worst case. The XL4015 is a 5 A part. It will current-limit "
        "and the rail will sag on a full-leg push. Mitigation: set the XL4015 current limit to 4.2 A, fit a 2200 uF "
        "low-ESR cap AT the PCA9685 V+ terminal (not at the buck), and never command hip roll + hip pitch together "
        "at full speed. The firmware gait already keeps amplitude to 0.22 rad for this reason - do not raise it."
    )

    pdf.output(str(OUT_PDF))
    print(f"Generated: {OUT_PDF} ({OUT_PDF.stat().st_size} bytes, {pdf.page_no()} pages)")


if __name__ == "__main__":
    main()
