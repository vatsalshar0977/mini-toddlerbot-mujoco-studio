"""
Generates cad/Mini_ToddlerBot_Assembly_Manual.pdf
-------------------------------------------------
4-Page Step-by-Step Assembly & Electronics Fitment Manual modeled after
Stanford ToddlerBot's assembly_manual.pdf, scaled for 10x MG90S + ESP32-S3-CAM.

Usage:
    python3 cad/generate_manual_pdf.py
"""

from __future__ import annotations

from pathlib import Path
from fpdf import FPDF


class ManualPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(40, 90, 160)
        self.cell(0, 8, "Mini-ToddlerBot 10-DOF | Assembly & Electronics Fitment Manual", align="L")
        self.ln(10)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, f"Page {self.page_no()}/4 | Stanford ToddlerBot-Inspired MG90S Build", align="C")


def build_pdf(out_path: Path) -> None:
    pdf = ManualPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    # --- PAGE 1: Parts Checklist & Slicer Settings ---
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(20, 30, 45)
    pdf.cell(0, 10, "1. 3D-Printed Parts, Hardware & Slicer Settings", ln=True)
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Recommended FDM Slicer Settings (PLA+ or PETG):", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(
        0, 6,
        "- Layer Height: 0.20 mm | Nozzle: 0.40 mm\n"
        "- Wall Loops: 3 perimeters (critical for MG90S mounting tabs)\n"
        "- Infill: 20% Gyroid | Supports: Tree/Organic for overhanging clevis ears\n"
        "- Print flat-on-bed orientation for maximum layer-shear strength."
    )
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "3D-Printed STL Checklist (cad/stl/):", ln=True)
    pdf.set_font("Helvetica", "", 10)
    parts = [
        ("torso_shell.stl", "x1", "65x90x95mm hollow torso, OLED window, LiPo bay, MPU-6050 tray"),
        ("hip_bracket_L.stl / _R.stl", "x1 each", "Mirrored U-clevis (Actuation + Idler sides), 22mm drop"),
        ("thigh_link_L.stl / _R.stl", "x1 each", "Mirrored 76mm twin-spar thigh with ankle servo pocket"),
        ("flat_foot_L.stl / _R.stl", "x1 each", "Mirrored 70x45mm sole plate + twin ankle clevis ears"),
        ("arm_link.stl", "x2", "75mm rounded arm with MG90S horn boss"),
        ("neck_pan.stl", "x1", "2-DOF pan-to-tilt neck turret"),
        ("head_shell.stl", "x1", "48x56x44mm head with OV2640 lens hole & TTP223 recess"),
    ]
    for name, qty, desc in parts:
        pdf.cell(55, 6, name, border=1)
        pdf.cell(18, 6, qty, border=1, align="C")
        pdf.cell(0, 6, desc, border=1, ln=True)

    # --- PAGE 2: Mechanical Assembly (Actuation + Idler) ---
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "2. Mechanical Assembly (ToddlerBot Actuation + Idler)", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(
        0, 6,
        "CRITICAL RULE: Every revolute joint uses BOTH an Actuation Side (MG90S spline horn)\n"
        "AND an opposite Idler Side (M2x8 screw + washer pivot) so the servo shaft never bends.\n\n"
        "Step 1 - Zero All 10 MG90S Servos BEFORE Installing Horns:\n"
        "  Flash firmware/src/main.cpp, open Serial Monitor (115200), type 'c' to enter\n"
        "  Calibration Mode. All servos move to 90 deg neutral. Press horns onto splines\n"
        "  so legs hang straight down and feet are flat.\n\n"
        "Step 2 - Left & Right Legs (Mirrored):\n"
        "  - Mount l_hip_roll & r_hip_roll servos in torso pelvis (+/-26mm Y = 52mm spacing).\n"
        "  - Attach hip_bracket_L / hip_bracket_R (Actuation side to horn, Idler to M2 pivot).\n"
        "  - Install l_hip_pitch / r_hip_pitch servos -> attach thigh_link_L / thigh_link_R.\n"
        "  - Install l_ankle_pitch / r_ankle_pitch servos -> attach flat_foot_L / flat_foot_R.\n\n"
        "Step 3 - Arms & 2-DOF Head:\n"
        "  - Mount l_shoulder_pitch & r_shoulder_pitch at Y = +/-43.5mm -> attach arm_link.\n"
        "  - Mount head_pan in torso top -> attach neck_pan -> mount head_tilt -> head_shell."
    )

    # --- PAGE 3: Internal Electronics Packaging Map ---
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "3. Torso & Head Electronics Packaging Map", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(
        0, 6,
        "Keep heavy components as LOW as possible to lower the Center of Mass (CoM):\n\n"
        "  [Pelvis Bottom (Z = 4..20mm)]   : 2S 7.4V 800-1000mAh LiPo (<65g) between ribs\n"
        "  [Lower Side Wall]               : XL4015 5A Buck (set to 5.20V, limit 4.2A) + 2200uF 16V Cap\n"
        "  [Center CoM Tray (Z = 44mm)]    : MPU-6050 IMU mounted FLAT, X-arrow forward\n"
        "  [Mid-Torso Vertical Standoffs]  : PCA9685 16-Ch Driver + MP1584EN 3A Buck (5.0V)\n"
        "  [Front Torso Window (Z = 55mm)] : 0.96\" SSD1306 I2C OLED facing forward (+X)\n"
        "  [Side/Back Switch]              : 5A Inline Fuse + Main Rocker Power Switch\n"
        "  [Inside Head Shell]             : ESP32-S3-CAM (OV2640 lens through 9mm front hole)\n"
        "  [Head Inner Ceiling]            : TTP223 Touch Sensor (senses pats through 1.5mm PLA)\n"
        "  [Upper Torso]                   : 3.3V Active Piezo Buzzer"
    )

    # --- PAGE 4: Dual-Buck Wiring & Pre-Power-On Checklist ---
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "4. Dual-Buck Wiring & Pre-Power-On Safety Checklist", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(
        0, 6,
        "POWER RAILS (NEVER power 10x MG90S from ESP32 5V pin!):\n"
        "  2S LiPo (7.4V) -> 5A Fuse -> Main Switch\n"
        "    -> Branch A: XL4015 Buck (adjusted to 5.20V) + 2200uF -> PCA9685 V+ ONLY\n"
        "    -> Branch B: MP1584EN Buck (adjusted to 5.0V) -> ESP32-S3 5V + PCA9685 VCC\n"
        "  * Tie ALL GND wires together (Battery, Both Bucks, PCA9685, ESP32-S3).\n\n"
        "SIGNAL PINOUT (ESP32-S3-CAM):\n"
        "  - GPIO 21 : I2C SDA -> PCA9685 (0x40), MPU-6050 (0x68), OLED (0x3C)\n"
        "  - GPIO 14 : I2C SCL -> PCA9685, MPU-6050, OLED\n"
        "  - GPIO 42 : PCA9685 /OE (Output Enable) + 10k pull-up to 3.3V\n"
        "  - GPIO 41 : TTP223 Touch Sensor OUT\n"
        "  - GPIO 47 : Active Piezo Buzzer via 1k + 2N2222 (inverting!)\n"
        "  - GPIO 1  : 2S LiPo ADC via 10k / 4.7k divider\n"
        "  NOTE: GPIO 1/2 and GPIO 40 were WRONG in earlier revisions of this\n"
        "        manual. firmware/src/main.cpp is authoritative.\n\n"
        "PRE-POWER-ON MULTIMETER CHECKLIST:\n"
        "  [ ] Continuity test: NO short between +V and GND on either buck.\n"
        "  [ ] Verify XL4015 = 5.20V and MP1584EN = 5.00V BEFORE connecting anything.\n"
        "  [ ] Bench-test with robot suspended off the ground first!"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    print(f"[OK] Generated {out_path}")


if __name__ == "__main__":
    build_pdf(Path(__file__).resolve().parent / "Mini_ToddlerBot_Assembly_Manual.pdf")
