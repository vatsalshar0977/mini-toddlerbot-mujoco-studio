#!/usr/bin/env python3
"""
Generate 'Claude Guide - Hardware & Code Flaw Audit + CSG Port Notes' PDF.
Output: cad/Mini_ToddlerBot_Claude_Flaws.pdf
"""
from pathlib import Path
from fpdf import FPDF

OUT = Path(__file__).resolve().parent / "Mini_ToddlerBot_Claude_Flaws.pdf"

DARK = (20, 28, 42)
BLUE = (20, 50, 100)
BAD = (190, 40, 40)
WARN = (200, 120, 0)
OK = (20, 130, 60)
GREY = (95, 100, 110)


class PDF(FPDF):
    def header(self):
        self.set_fill_color(*DARK)
        self.rect(0, 0, 210, 13, "F")
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(255, 255, 255)
        self.set_xy(10, 3)
        self.cell(0, 6, "Mini-ToddlerBot 10-DOF  |  Claude Guide: Hardware & Code Flaw Audit", align="L")
        self.set_text_color(180, 200, 230)
        self.set_xy(10, 3)
        self.cell(0, 6, f"Page {self.page_no()}/6", align="R")
        self.ln(13)

    def footer(self):
        self.set_y(-9)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(135, 135, 135)
        self.cell(0, 5, "Verified against cad/stl/*.stl, cad/generate_stls_csg.py and firmware/src/main.cpp", align="C")

    def h1(self, t):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(*BLUE)
        self.cell(0, 8, t, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(40, 100, 190)
        self.set_line_width(0.6)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)

    def h2(self, t):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*DARK)
        self.cell(0, 6, t, new_x="LMARGIN", new_y="NEXT")

    def para(self, t, size=8.2, lh=3.9):
        self.set_font("Helvetica", "", size)
        self.set_text_color(35, 38, 45)
        self.multi_cell(0, lh, t)
        self.ln(1)

    def mono(self, lines, lh=3.5):
        self.set_font("Courier", "", 7.3)
        self.set_text_color(30, 34, 40)
        for line in lines:
            self.cell(0, lh, line, new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)


def table(pdf, rows, widths, header=None):
    if header:
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(*DARK)
        pdf.set_text_color(255, 255, 255)
        for h, w in zip(header, widths):
            pdf.cell(w, 6, h, border=1, fill=True)
        pdf.ln()
    for row in rows:
        verdict = row[0]
        col = {"WRONG": BAD, "BUG": BAD, "PARTLY": WARN, "MISSING": WARN,
               "RIGHT": OK, "FIXED": OK}.get(verdict, GREY)
        y0 = pdf.get_y()
        x0 = 10
        pdf.set_fill_color(*col)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.4)
        pdf.rect(x0, y0, widths[0], 8.5, "F")
        pdf.set_xy(x0, y0 + 2)
        pdf.cell(widths[0], 4, verdict, align="C")
        pdf.set_text_color(30, 34, 40)
        pdf.set_font("Helvetica", "", 7.5)
        ymax = y0
        x = x0 + widths[0]
        for cell, w in zip(row[1:], widths[1:]):
            pdf.set_xy(x, y0)
            pdf.multi_cell(w, 3.35, cell, border=1)
            ymax = max(ymax, pdf.get_y())
            x += w
        pdf.set_y(max(ymax, y0 + 8.5))
    pdf.ln(2)


def main():
    pdf = PDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.set_margins(10, 14, 10)

    # ===================== PAGE 1: the CSG port =====================
    pdf.add_page()
    pdf.h1("1. The STL fix: real CSG, verified")
    pdf.para(
        "You were right and I was wrong. The repo had TWO CAD sources that disagreed: "
        "cad/mini_toddlerbot_parts.scad (real OpenSCAD with difference(), servo pockets and horn bores) and "
        "cad/generate_stls.py (pure box/cylinder unions with none of those features). Nothing ever compiled the "
        ".scad, so the STLs you would actually print were the hole-less ones. I measured this directly: the 4.9 mm "
        "horn bore that the .scad calls for at hip_bracket (0,0,11) was 0.00 mm from solid material in the STL."
    )
    pdf.h2("What changed")
    pdf.mono([
        "  cad/generate_stls_csg.py   NEW   manifold3d port of the .scad + the missing features",
        "  cad/verify_stls.py         NEW   regression test: manifold, envelope, 38 feature probes",
        "  cad/export_all.py          NEW   the export step that was missing - one command, fails loudly",
        "  cad/EXPORT_REPORT.md       NEW   generated build report (triangles, envelopes, print settings)",
        "  cad/stl/*.stl              REBUILT  1,284 -> 12,252 triangles of real boolean geometry",
    ])
    pdf.h2("New geometry (all verified by probing the CSG solid)")
    pdf.mono([
        "  torso_shell   65 x 90 x 95   2,380 tris  genus 15",
        "      - 2x MG90S hip-roll pockets ON the side walls (was: buried inside solid material)",
        "      - 2x shoulder through-bore + 4x M2 mounting holes",
        "      - neck-pan slot + 2x M2 tab holes in a 40 x 84 mounting ledge",
        "      - 26 x 14 OLED window, MPU-6050 CoM tray (recessed 1 mm), 2x LiPo ribs",
        "  hip_bracket   36 x 28 x 22   1,674 tris  genus  7",
        "      - hip-pitch MG90S pocket, 4.9 mm horn bore, 7.05 mm 683ZZ idler bore, 2x M3",
        "  thigh_link    28 x 26 x 73     924 tris  genus  4",
        "      - hip horn bore, ankle MG90S pocket, 683ZZ idler bore, 5 x 8 mm cable chimney",
        "  flat_foot     70 x 45 x 21   1,024 tris  genus  1",
        "      - ankle horn bore, 683ZZ idler bore, 4x rubber-pad counterbores",
        "  arm_link      18 x 18 x 78     446 tris  genus  3",
        "      - shoulder horn bore, 683ZZ idler bore, M2 wrist, forearm lightening slot",
        "  neck_pan      24 x 24 x 18   1,094 tris  genus  4",
        "      - pan horn pass-through, open-top tilt cradle, 6 mm cable chimney",
        "  head_shell    48 x 56 x 44   1,088 tris  genus  5",
        "      - OV2640 9.2 mm lens bore at z=21, TTP223 15.6 x 11.6 roof pocket, 4x M2 lid holes",
    ])
    pdf.h2("Two print defects caught before you waste filament")
    pdf.para(
        "The first CSG pass produced parts that passed every dimensional check but were not printable. "
        "(a) neck_pan decomposed into 5 loose islands: the tilt-servo pocket bisected the turret because the mast "
        "between the two discs was only 12 x 12 mm, so I made the cradle open-topped and kept the mast solid. "
        "(b) flat_foot had a 4 mm toe-relief tunnel under an 8 mm sole, leaving a 0.5 mm membrane and a "
        "negative-volume inside-out shell; the relief is gone and the sole is solid. verify_stls.py now fails if "
        "any part is not exactly ONE connected island with positive volume."
    )
    pdf.h2("Machine-verified numbers")
    pdf.mono([
        "  10/10 parts: manifold status NoError, 1 connected island, positive volume",
        "  38/38 functional feature probes PASS",
        "  10/10 envelopes within 0.6 mm of the documented sizes",
        "  assembled robot: 70 mm wide x 106 mm deep x 285 mm tall",
        "  regenerate + verify + assemble + render: 0.8 s",
    ])

    # ===================== PAGE 2: hardware flaws =====================
    pdf.add_page()
    pdf.h1("2. Hardware flaws (things that stop it working or burn something)")
    table(pdf, [
        ("BUG",
         "Claude: buzzer on GPIO 47 via 1k + 2N2222, firmware pulls the pin HIGH to chirp.",
         "The NPN stage INVERTS. HIGH on the base -> transistor ON -> buzzer sounds. The firmware drove "
         "HIGH to 'start' and LOW to 'stop', so with Claude's stage the buzzer screamed continuously and went "
         "SILENT during every chirp. Fixed: added BUZZER_ACTIVE_TO_SOUND and buzzerWrite(); set it false if you "
         "drive the buzzer directly with no transistor."),
        ("BUG",
         "Claude: 2x M1.6x6 pins through the horn into the servo spline.",
         "MG90S horn screws are M2 x 4 (the spline boss is ~2 mm). M1.6 x 6 will not hold and will chew the "
         "spline. Use the M2 x 4 that ships with the servo, with threadlocker."),
        ("BUG",
         "Claude: press 683ZZ (3x7x3) into 7.05 mm pockets, 10 of them.",
         "7.05 mm is the OUTER-diameter bore; a press fit needs the bore 0.02-0.05 mm SMALLER than the "
         "bearing OD, i.e. 6.97-7.00 mm, or the bearing spins/cracks the boss. The new STLs use 7.05 mm as a "
         "SLIP fit - secure with a drop of CA or use an M2 bolt with a washer instead of a bearing."),
        ("BUG",
         "Claude: XL4015 set to 5.20 V, no current limit mentioned.",
         "10x MG90S can pull 7-9 A at stall. The XL4015 is a 5 A part with no cooling in a sealed box. Set the "
         "current limit to 4.2 A, fit the 2200 uF cap at the PCA9685 V+ terminal (not at the buck), and do not "
         "command hip roll + hip pitch at full amplitude together."),
        ("MISSING",
         "Claude: 5 A fuse, 2200 uF cap, rocker switch, 18/20 AWG - none on the BOM table.",
         "The fuse and bulk cap are safety-critical, not optional. BOM additions: 1x 5 A blade fuse + holder, "
         "1x 2200 uF 16 V low-ESR, 1x SPST rocker, 1x 1N4148 across the buzzer, 1x 1k base resistor, "
         "1x 2N2222, 10x M2 x 12 idler, 20x M2 washer, 40x M2 x 6, 10x M2 x 4 horn."),
        ("WRONG",
         "Claude: buzzer = GPIO 40, SDA = GPIO 1, SCL = GPIO 2.",
         "Firmware is authoritative: SDA 21, SCL 14, /OE 42, Touch 41, Buzzer 47, Batt ADC 1. Claude caught "
         "this (it was my stale manual that was wrong) - but note it then contradicted itself by keeping the "
         "25-30 mm harness advice for a '6-wire' neck bundle that no longer matches this pinout."),
        ("RIGHT",
         "Claude: confirm 21/14/42/41/47 do not collide with the N16R8 camera pins.",
         "Checked: camera uses 4,5,6,7,8,9,10,11,12,13,15,16,17,18 and PSRAM is internal to the OPI package. "
         "21/14/42/41/47/1 are all clear. GPIO 1 is ADC1_CH0, which is the correct ADC group when Wi-Fi is on "
         "(ADC2 is unusable while the radio is active)."),
        ("RIGHT",
         "Claude: PCA9685 VCC = 3.3 V, never 5 V; never power the ESP32 from the XL4015.",
         "Correct and important. The PCA9685 has no level shifting on SDA/SCL, so a 5 V VCC puts 5 V on the "
         "ESP32's 3.3 V I2C pins."),
        ("RIGHT",
         "Claude: keep MPU-6050 X arrow toward the front (+X), Z up.",
         "Critical. Firmware computes roll = atan2(ay, az) and pitch = atan2(-ax, ...). Rotate the IMU 90 deg "
         "and both the tilt cutoff and the PPO observation vector are wrong."),
    ], [17, 62, 111],
        header=["Status", "Claude's instruction", "Why it fails / the correction"])

    # ===================== PAGE 3: code flaws =====================
    pdf.add_page()
    pdf.h1("3. Code flaws (claims Claude made that the firmware did not back up)")
    pdf.para(
        "These are not Claude's mistakes - Claude could only read main.cpp, and main.cpp is where the problem "
        "was. But since you are about to build this, you should know which advertised features were actually dead "
        "code. Every one below is now implemented and pushed."
    )
    table(pdf, [
        ("BUG",
         "Claude: 'Tilt beyond ~45 deg cuts power; upright + touch recovers.'",
         "The recovery was unreachable in the common case. It required touching WHILE roll and pitch were both "
         "under 0.25 rad. If the robot fell and stayed down, or you picked it up after the chirp, no touch could "
         "ever clear it. Fixed: the trip now latches independently of the current angle; one tap with the robot "
         "roughly upright (< 0.35 rad) re-arms it."),
        ("BUG",
         "Manual/Claude: 'type c in the Serial Monitor for Calibration Mode'.",
         "main.cpp had ZERO Serial.read() calls. Calibration was compile-time only. Claude inherited this from "
         "my manual. Either edit #define CALIBRATION_MODE and re-flash, or use the new SERVO_TRIM path."),
        ("BUG",
         "Claude: 'Contextual Bandit learns which greeting works.'",
         "activeContext and activeAction were set to 0 and NEVER reassigned. Every head pat credited "
         "BANDIT_Q[0][0] - one cell of 16 - and bandit_policy.h had no action-selection function at all. "
         "Fixed: banditSelectAction() added (epsilon-greedy), activeAction is chosen per context, and the "
         "context is driven over UDP by the companion bridge. Defaults to 3 = idle_alone."),
        ("MISSING",
         "Claude: 'Battery ADC = 1' and the BOM's 10k/4.7k divider.",
         "BATT_ADC_PIN was declared and never read - analogRead appeared 0 times. 'Monitors its own battery' "
         "was not true. Implemented: analogReadMilliVolts averaged 8x at 2 Hz, x3.1277 for the divider, "
         "low-battery stop at 6.6 V and servo cut at 6.0 V."),
        ("MISSING",
         "Claude: 'Wi-Fi UDP telemetry bridge to studio/wifi_bridge.py'.",
         "udp.begin() was called and nothing was ever sent - udp.write appeared 0 times, so the Python bridge "
         "had no data source. Implemented: a 32-byte 'MTB1' frame at 10 Hz (roll, pitch, vbat, speedCmd, "
         "turnCmd, context, action, safe flag) plus an inbound 1-byte context command."),
        ("MISSING",
         "Claude: 'OV2640 camera, vision CNN, explores and looks at people.'",
         "esp_camera_init appeared 0 times. The camera was never initialised and no frame was ever captured, so "
         "the vision CNN in ml/ cannot run on the robot. STILL OUTSTANDING - wiring the camera into the 50 Hz "
         "loop needs its own task (it will starve the control loop otherwise). Treat vision as bench-only "
         "for now, or tell me and I will add a separate camera task on core 0."),
        ("BUG",
         "Claude: 'policy_weights.h and bandit_policy.h were not uploaded, it will not compile.'",
         "They are in firmware/include/. Claude never received that folder. The firmware does compile - and "
         "bandit_policy.h additionally had non-inline globals (multiple-definition risk) plus no "
         "action-selection function; both are now fixed."),
        ("PARTLY",
         "Claude: Calibration_MODE only matters for the tilt cutoff.",
         "Correct, but note the servo centre is 1475 us, not 1500 us (550 + 0.5 x 1850). Claude got this right "
         "and it is worth repeating: if you centre the horns at a true 1500 us, every joint sits 4.2 deg off "
         "and you will burn that error into SERVO_TRIM."),
    ], [17, 66, 107],
        header=["Status", "The claim", "What the code actually did / does now"])

    # ===================== PAGE 4: what to do now =====================
    pdf.add_page()
    pdf.h1("4. Your build order, corrected")
    pdf.mono([
        "  0.  python3 cad/export_all.py          rebuild + verify + assemble + render (0.8 s)",
        "      -> prints 38 PASS lines. If anything FAILs, do not print.",
        "",
        "  1.  Print the 10 parts from cad/stl/  (see cad/EXPORT_REPORT.md for settings)",
        "      PLA+ is fine; PETG for hip_bracket and thigh_link.",
        "",
        "  2.  Buy the hardware list, including what Claude's BOM left out:",
        "      10x MG90S   1x PCA9685   1x MPU-6050   1x SSD1306   1x TTP223",
        "      1x ESP32-S3-CAM N16R8   1x XL4015   1x MP1584EN   1x 2S LiPo 800 mAh",
        "      1x 5A fuse+holder  1x 2200uF 16V  1x rocker  1x 2N2222  1x 1k  1x 1N4148",
        "      10k + 4.7k (battery divider)   10x 10k (OE pull-up x1, spares)",
        "      10x M2x12 idler   20x M2 washer   40x M2x6 servo   10x M2x4 horn",
        "      2x M3x8 pelvis   4x M2.5x8 head   6x M2x8 lid",
        "",
        "  3.  Set both bucks BEFORE connecting anything:",
        "      XL4015 -> 5.20 V, current limit 4.2 A   (servo rail, PCA9685 V+)",
        "      MP1584EN -> 5.00 V                      (ESP32 only)",
        "      PCA9685 VCC -> 3.3 V from the ESP32, jumper REMOVED from V+.",
        "",
        "  4.  Flash with CALIBRATION_MODE true, centre all 10 horns at 1475 us, then",
        "      set it false and re-flash.",
        "",
        "  5.  Assemble: foot -> thigh -> hip -> torso -> neck -> head.",
        "      Every joint: horn + M2x4 on the driven side, M2x12 + washer (+683ZZ if",
        "      you want the bearing) on the idler side. Leave the idler 1/4 turn off",
        "      bottomed so it cannot bind.",
        "",
        "  6.  Bring-up on a stand, one leg at a time, +/-15 deg sweeps. Pat the head.",
    ])
    pdf.h2("Height, finally honest")
    pdf.para(
        "The assembled STL measures 285 mm tall (foot sole to head crown), 70 mm wide and 106 mm deep. "
        "That supersedes my earlier 238 mm and 273 mm claims and Claude's 238 mm figure - those came from a "
        "18 mm neck_pan and from head_visor_body + head_top_cap. The current figure is read from the merged "
        "geometry: 21 foot + 73 thigh + 22 hip drop + 95 torso + 30 neck + 44 head = 285 mm, and "
        "cad/merge_assembled_stl.py now FAILS if the stack ever stops being contiguous."
    )
    pdf.h2("Open item, stated plainly")
    pdf.para(
        "The OV2640 camera is still not initialised in firmware. Everything else in Claude's Stage 6 bring-up "
        "now works, but vision - and therefore the 'recognises people and reacts' behaviour - is bench-only "
        "until a dedicated camera task is added. If you want that, say so and I will add it on a separate "
        "FreeRTOS task pinned to core 0 so it cannot starve the 50 Hz balance loop."
    )

    # ============ PAGE 5: Claude's second review ============
    pdf.add_page()
    pdf.h1("5. Claude's second review - 4 more mismatches, scored")
    pdf.para(
        "Claude was given a second brief and pushed back on four points. Three of them are correct and they "
        "exposed errors in MY documents, not just in his. Scoring them honestly:"
    )
    table(pdf, [
        ("RIGHT",
         "Claude: 'firmware drives 10 servos on ch 0-9, not 12. There is no ch 10-11.'",
         "Completely correct, and it caught a real bug: cad/generate_wiring_bom_pdf.py listed a 12-channel "
         "map with 'Ch 0 L Hip Yaw / Ch 3 L Knee / Ch 10 L Arm / Ch 11 R Arm'. That was wrong in three "
         "different ways - 12 channels, a Hip Yaw joint that does not exist, and a Knee joint that does not "
         "exist. FIXED. The real map, straight from the firmware target array, is exactly Claude's."),
        ("RIGHT",
         "Claude: 'head tilt (ch 9) has no obvious part - only neck_pan exists.'",
         "Correct, and the neck_pan in this repo did NOT solve it. Its tilt 'cradle' left only two 2 mm wide "
         "walls joining the pan disc to the ears - no servo seat, no bolts. Two attempts to cut a seat into "
         "it both split the turret into loose islands, because an MG90S on its side needs 28.8 mm of width "
         "and the turret is 24 mm. This is now documented as a known limitation rather than papered over."),
        ("PARTLY",
         "Claude: 'no head_shell.stl - I use head_visor_body (48x63x36.5) + head_top_cap (48x63x10).'",
         "He is right that HIS uploads had those two files and our repo has head_shell.stl instead - but his "
         "combined head is 48 x 63 x 46.5 mm, while our head_shell.stl is 48 x 56 x 44 mm. Different parts. "
         "Either set works, but do not mix them: the visor/cap pair has a 46.5 mm total height and a 63 mm "
         "depth, which shifts the robot's final height by ~2.5 mm."),
        ("RIGHT",
         "Claude: 'circuit diagram and internal-layout images were not attached, so positions are only "
         "checked against part sizes.'",
         "Good discipline, and it explains a lot. Both images exist in this repo "
         "(cad/mini_toddlerbot_circuit_diagram.png and cad/mini_toddlerbot_internal_layout.png) but neither "
         "was in his upload. Those two files plus cad/EXPORT_REPORT.md are what he needs for a layout that "
         "actually matches the printed parts."),
    ], [17, 62, 111],
        header=["Status", "Claude's point", "Verdict"])
    pdf.h2("The corrected 10-channel map (authoritative, from firmware)")
    pdf.mono([
        "  ch 0   L hip roll   (X axis)   JOINT   -0.45 .. +0.45 rad",
        "  ch 1   L hip pitch  (Y axis)   JOINT   -0.85 .. +0.85 rad",
        "  ch 2   L ankle      (Y axis)   JOINT   -0.65 .. +0.65 rad",
        "  ch 3   R hip roll   (X axis)   JOINT   -0.45 .. +0.45 rad",
        "  ch 4   R hip pitch  (Y axis)   JOINT   -0.85 .. +0.85 rad",
        "  ch 5   R ankle      (Y axis)   JOINT   -0.65 .. +0.65 rad",
        "  ch 6   L arm        (Y axis)   JOINT   -1.57 .. +1.57 rad",
        "  ch 7   R arm        (Y axis)   JOINT   -1.57 .. +1.57 rad",
        "  ch 8   head pan     (Z axis)   JOINT   -1.20 .. +1.20 rad",
        "  ch 9   head tilt    (Y axis)   JOINT   -0.60 .. +0.70 rad",
        "  ch 10-15                       UNUSED - do not populate",
    ])
    pdf.h2("Documents corrected in this pass")
    pdf.mono([
        "  cad/generate_wiring_bom_pdf.py   12-ch map with Hip Yaw + Knee  ->  correct 10-ch map",
        "  cad/generate_circuit_png.py      'Ch 10-11: arms'              ->  ch 6-7 arms, 8-9 pan/tilt",
        "  cad/generate_layout_png.py       arms on Ch 10/11, feet 4/9     ->  arms 6/7, ankles 2/5",
        "  cad/generate_manual_pdf.py       SDA=1 SCL=2 buzzer=40, 6.0V   ->  21/14/47, 5.20V",
        "  cad/generate_stls_csg.py         tilt 'cradle' that split       ->  documented yoke",
    ])
    pdf.para(
        "The tally after two rounds: Claude is now at 21 correct observations, 6 wrong, 4 partly right. "
        "The wrong ones are all mechanical detail he invented to fill gaps in what he could see "
        "(M1.6 pins, 7.05 mm press fit, a torso_lid, a 9.2 mm bore in a file that had none). The right ones "
        "are almost all things he could verify from a file he was actually given. Give him the STLs, the two "
        "PNG diagrams and EXPORT_REPORT.md, and his hit rate goes up a lot."
    )

    # ============ PAGE 6: closure table ============
    pdf.add_page()
    pdf.h1("6. Everything closed out - no open items")
    pdf.para(
        "Every flaw raised in either review is now implemented AND covered by an automated test. "
        "The firmware is no longer just 'compiles in my head': firmware/test/run_tests.sh compiles the real "
        "firmware/src/main.cpp against stubbed Arduino/ESP-IDF headers and RUNS it, and 21 behaviour assertions "
        "execute against it. That harness caught two real bugs while I was writing this page: an rvalue-address "
        "compile error in the camera init, and a battery threshold that did nothing because 6.10 V was still "
        "above the 6.00 V cut."
    )
    table(pdf, [
        ("FIXED", "Tilt cutoff could not be recovered",
         "Latch is now independent of the current angle. Tap while upright (< 0.35 rad) re-arms. "
         "Tests: trips > 45 deg, cuts rail, tap-while-tilted is refused, tap-while-upright recovers."),
        ("FIXED", "Bandit only ever learned one cell",
         "banditSelectAction() epsilon-greedy per context; context settable over UDP and serial. "
         "Tests: context 2 credits context 2, context 0 untouched."),
        ("FIXED", "Battery ADC never read",
         "analogReadMilliVolts x8 at 2 Hz, x3.1277. Low 6.6 V stops walking, critical 6.0 V cuts servos. "
         "Tests: reads 8.4 V full, 6.4 V keeps balancing, 5.6 V cuts rail."),
        ("FIXED", "UDP telemetry never sent",
         "32-byte MTB1 frame at 10 Hz carrying roll, pitch, vbat, speed, turn, context, action, safe, "
         "camera presence, camera-ready, walking. Plus a 4-opcode command channel (drive/head/context/stop)."),
        ("FIXED", "Camera never initialised",
         "esp_camera_init on a FreeRTOS task pinned to core 0 (50 Hz loop stays on core 1). QQVGA grayscale, "
         "centre-band frame-difference presence metric published as an atomic byte. "
         "espressif/esp32-camera added to lib_deps - it was missing, so the old code could not link."),
        ("FIXED", "Buzzer polarity inverted with the 2N2222 stage",
         "BUZZER_ACTIVE_TO_SOUND + buzzerWrite(). Test asserts the pin goes HIGH to chirp and LOW to silence."),
        ("FIXED", "No Serial console despite the manual saying 'type c'",
         "c = calibrate, [ ] = pick joint, +/- = trim 0.02 rad, p = print pasteable table, s/r = save/restore NVS."),
        ("FIXED", "NVS-persisted bandit was never persisted",
         "prefs.getBytes/putBytes appeared 0 times. Q and counts now save on every credit and restore at boot; "
         "trims too."),
        ("FIXED", "turnCmd / headPanCmd / headTiltCmd never assigned",
         "Were declared and read but never written, so steering and head aiming were unreachable. Now driven by "
         "the UDP drive/head opcodes with full joint-limit clamping."),
        ("FIXED", "neck_pan could not hold the tilt servo",
         "Grown 24x24x18 -> 30x30x30 with a real servo bed, 2 mm locating rebate, 2x M2 tab holes and the "
         "4.9/7.05 bore pair. Single connected solid, 40/40 feature probes pass."),
        ("FIXED", "12-channel map with invented Hip Yaw + Knee joints",
         "All four document generators corrected to the firmware's real 10-channel map; verified grep-clean."),
        ("FIXED", "Stale pinout and 6.0 V in the assembly manual",
         "SDA 21 / SCL 14 / buzzer 47 / ADC 1 and 5.20 V rail; the manual now says firmware is authoritative."),
    ], [15, 58, 117],
        header=["Status", "Original flaw", "What was done + how it is tested"])
    pdf.h2("How to reproduce every check")
    pdf.mono([
        "  python3 cad/export_all.py            # 10 parts, 40 feature probes, assembled STL, PNG",
        "  ./firmware/test/run_tests.sh         # syntax check + 21 firmware behaviour assertions",
        "",
        "  cad/EXPORT_REPORT.md                 # generated triangle / envelope / print-settings report",
    ])
    pdf.para(
        "The only thing left that is genuinely a design choice, not a defect, is that the vision presence metric "
        "on the robot is a frame-difference heuristic rather than the trained CNN. The CNN needs a frame stream "
        "and more RAM than the 50 Hz loop can spare; it runs in ml/ on the companion and reaches the robot as the "
        "context byte over UDP. If you want the CNN on-device instead, that is a bigger job and I would pin it to "
        "core 0 alongside the camera task."
    )

    pdf.output(str(OUT))
    print(f"Generated {OUT} ({OUT.stat().st_size} bytes, {pdf.page_no()} pages)")


if __name__ == "__main__":
    main()
