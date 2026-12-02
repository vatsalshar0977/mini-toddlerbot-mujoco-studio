#!/usr/bin/env python3
"""
Generate Mini-ToddlerBot Wiring, BOM & 3D Printing Guide PDF
Output: cad/Mini_ToddlerBot_Wiring_BOM_Printing_Guide.pdf
"""
from pathlib import Path
from fpdf import FPDF

OUT_PDF = Path(__file__).resolve().parent / "Mini_ToddlerBot_Wiring_BOM_Printing_Guide.pdf"


class GuidePDF(FPDF):
    def header(self):
        self.set_fill_color(20, 28, 42)
        self.rect(0, 0, 210, 14, "F")
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(255, 255, 255)
        self.set_xy(10, 3.5)
        self.cell(0, 7, "Mini-ToddlerBot (10-DOF ESP32-S3-CAM) - Wiring, BOM & 3D Printing Guide", align="L")
        self.set_text_color(180, 200, 230)
        self.set_xy(10, 3.5)
        self.cell(0, 7, f"Page {self.page_no()}/3", align="R")
        self.ln(14)

    def footer(self):
        self.set_y(-10)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, "100% Local ML (CPG + PPO Residual + Contextual Bandit) | Hardware-Verified ESP32-S3-CAM N16R8 Pinout", align="C")

    def section_title(self, title: str):
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(20, 50, 100)
        self.cell(0, 8, title, ln=True)
        self.set_draw_color(40, 100, 190)
        self.set_line_width(0.6)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)


def build_pdf():
    pdf = GuidePDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)

    # =========================================================================
    # PAGE 1: FINAL COMPONENT LIST (BOM) & KNOWN COMPONENT FAULTS / FIXES
    # =========================================================================
    pdf.add_page()
    pdf.section_title("1. Final Component List (BOM) & Known Component Faults")

    bom_rows = [
        ("Qty", "Component", "Role", "Known Faults / Gotchas & Firmware/Hardware Fixes"),
        ("1", "ESP32-S3-CAM (N16R8)", "Main brain, Wi-Fi SoftAP, 50 Hz ML",
         "PSRAM/Cam pin conflicts on GPIOs 4-13, 15-18, 38-40, 48. Use I2C=21/14, OE=42, Touch=41, Buzzer=47, ADC=1."),
        ("10", "MG90S Metal-Gear Servos", "10-DOF (4/leg + 2 arms)",
         "High stall current (700-900mA each). Never power from ESP32 5V! Use XL4015 5.2V 5A+ buck. Run USB-C trim cal."),
        ("1", "PCA9685 16-Ch PWM (0x40)", "50 Hz servo PWM over I2C",
         "Startup twitch before I2C init. Wire /OE to GPIO 42 (+10k pull-up to 3.3V) so servos stay off until centered."),
        ("1", "MPU-6050 (GY-521, 0x68)", "6-axis IMU (roll/pitch/gyro)",
         "Gyro drift at boot. Keep robot still for 1s on power-up; firmware runs 200-sample gyro bias calibration."),
        ("1", "0.96\" SSD1306 OLED (0x3C)", "Animated companion face",
         "Full-frame I2C updates can stall 50 Hz loop. Firmware throttles OLED rendering to ~10 Hz."),
        ("1", "TTP223 Touch Sensor", "Head pat & fall-recovery trigger",
         "False triggers near servo power wires. Keep signal wire short on GPIO 41."),
        ("1", "Active Piezo Buzzer", "Emotional chirps / low-batt alarm",
         "Never use delay() in balance loop. Firmware uses non-blocking millis() state machine on GPIO 47."),
        ("1", "2S LiPo (7.4V) + 2x Bucks", "XL4015 (Servos) + MP1584EN (ESP32)",
         "Sharing 1 buck causes ESP32 brownout resets. Use 2 separate bucks with common GND. PCA9685 VCC = 3.3V!"),
        ("2", "10k + 4.7k Resistors", "2S LiPo ADC voltage divider",
         "VBAT -> 10k -> GPIO 1 -> 4.7k -> GND (scales 8.4V max to ~2.68V, safe for 3.3V ESP32 ADC)."),
    ]

    col_w = [10, 42, 42, 96]
    for r_idx, row in enumerate(bom_rows):
        is_hdr = (r_idx == 0)
        pdf.set_font("Helvetica", "B" if is_hdr else "", 8)
        if is_hdr:
            pdf.set_fill_color(30, 60, 110)
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_fill_color(245, 248, 252) if r_idx % 2 == 0 else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(20, 20, 20)

        x_start = 10
        y_start = pdf.get_y()
        # Calculate row height based on wrapped text in last column
        lines = pdf.multi_cell(col_w[3], 4.5, row[3], split_only=True)
        row_h = max(6.5, len(lines) * 4.5 + 2)

        for c_idx, val in enumerate(row):
            pdf.set_xy(x_start + sum(col_w[:c_idx]), y_start)
            pdf.rect(x_start + sum(col_w[:c_idx]), y_start, col_w[c_idx], row_h, "DF" if is_hdr or r_idx % 2 == 0 else "D")
            pdf.set_xy(x_start + sum(col_w[:c_idx]) + 1, y_start + 1)
            pdf.multi_cell(col_w[c_idx] - 2, 4.2, val, align="C" if c_idx == 0 else "L")
        pdf.set_y(y_start + row_h)

    pdf.ln(5)
    pdf.section_title("2. PCA9685 10-DOF Servo Channel Mapping")
    ch_rows = [
        ("Ch 0: L Hip Roll", "Ch 1: L Hip Pitch", "Ch 2: L Ankle", "Ch 3: R Hip Roll", "Ch 4: R Hip Pitch"),
        ("Ch 5: R Ankle", "Ch 6: L Arm", "Ch 7: R Arm", "Ch 8: Head Pan", "Ch 9: Head Tilt"),
        ("Ch 10-15: SPARE / UNUSED (firmware drives 10 servos only)", "", ""),
    ]
    pdf.set_font("Helvetica", "", 8.5)
    for row in ch_rows:
        for cell in row:
            pdf.cell(38, 6.5, cell, border=1, align="C")
        pdf.ln()

    # =========================================================================
    # PAGE 2: CIRCUIT DIAGRAM & WIRING SCHEMATIC
    # =========================================================================
    pdf.add_page()
    pdf.section_title("3. Circuit Diagram & Conflict-Free ESP32-S3-CAM Schematic")

    # Draw Power Distribution Box
    pdf.set_draw_color(40, 40, 40)
    pdf.set_line_width(0.4)

    # 2S LiPo
    pdf.set_fill_color(255, 235, 220)
    pdf.rect(12, 32, 36, 18, "DF")
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_xy(12, 35)
    pdf.multi_cell(36, 4.5, "2S LiPo Battery\n7.4V (8.4V max)", align="C")

    # Buck 1 (MP1584EN)
    pdf.set_fill_color(225, 245, 225)
    pdf.rect(62, 26, 42, 14, "DF")
    pdf.set_xy(62, 28)
    pdf.multi_cell(42, 4.2, "Buck #1: MP1584EN\n5.00V 3A -> ESP32 5V", align="C")

    # Buck 2 (XL4015)
    pdf.set_fill_color(225, 245, 225)
    pdf.rect(62, 44, 42, 14, "DF")
    pdf.set_xy(62, 46)
    pdf.multi_cell(42, 4.2, "Buck #2: XL4015\n5.20V 5A+ -> PCA9685 V+", align="C")

    # Voltage Divider
    pdf.set_fill_color(250, 245, 210)
    pdf.rect(62, 62, 42, 14, "DF")
    pdf.set_xy(62, 64)
    pdf.multi_cell(42, 4.2, "Voltage Divider\n10k + 4.7k -> GPIO 1", align="C")

    # Wiring lines from LiPo
    pdf.line(48, 41, 55, 41)
    pdf.line(55, 33, 55, 69)
    pdf.line(55, 33, 62, 33)
    pdf.line(55, 51, 62, 51)
    pdf.line(55, 69, 62, 69)

    # ESP32-S3-CAM Central Block
    pdf.set_fill_color(220, 232, 250)
    pdf.rect(118, 26, 78, 56, "DF")
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(118, 28)
    pdf.cell(78, 5, "ESP32-S3-CAM (N16R8)", align="C", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pins_text = (
        "5V / GND   <-- Buck #1 (5.00V)\n"
        "GPIO 1     <-- LiPo ADC Divider\n"
        "GPIO 21    <-> I2C SDA (400 kHz)\n"
        "GPIO 14    --> I2C SCL (400 kHz)\n"
        "GPIO 42    --> PCA9685 /OE (+10k to 3.3V)\n"
        "GPIO 41    <-- TTP223 Touch Sensor\n"
        "GPIO 47    --> Active Piezo Buzzer (+)\n"
        "3.3V / GND --> Logic Rail (PCA, MPU, OLED)"
    )
    pdf.set_xy(121, 35)
    pdf.multi_cell(72, 4.8, pins_text, align="L")

    # Lines from Bucks/Divider to ESP32
    pdf.line(104, 33, 118, 33)
    pdf.line(104, 69, 118, 69)

    # I2C Bus & Peripherals
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_xy(12, 92)
    pdf.cell(0, 6, "Shared I2C Bus (GPIO 21 SDA / GPIO 14 SCL) & Logic Peripherals:", ln=True)

    periphs = [
        ("PCA9685 (0x40)", "VCC=3.3V (NEVER 5V!)\nV+=5.2V (Buck #2)\n/OE=GPIO 42\n10x MG90S Servos", (235, 240, 255)),
        ("MPU-6050 (0x68)", "VCC=3.3V\nGND=Common GND\nSDA=21, SCL=14\nFlat on torso", (235, 255, 240)),
        ("SSD1306 OLED (0x3C)", "VCC=3.3V\nGND=Common GND\nSDA=21, SCL=14\nHead faceplate", (255, 240, 245)),
        ("TTP223 + Buzzer", "Touch SIG=GPIO 41\nBuzzer (+)=GPIO 47\nBoth share 3.3V/GND", (255, 248, 225)),
    ]
    for i, (title, body, col) in enumerate(periphs):
        px = 12 + i * 47
        pdf.set_fill_color(*col)
        pdf.rect(px, 100, 44, 32, "DF")
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_xy(px, 102)
        pdf.cell(44, 4.5, title, align="C")
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_xy(px + 1.5, 108)
        pdf.multi_cell(41, 4.2, body, align="L")

    pdf.set_y(140)
    pdf.section_title("4. Critical Wiring Warnings")
    pdf.set_font("Helvetica", "", 8.5)
    warnings = [
        "1. COMMON GROUND: Connect GND of 2S LiPo, Buck #1, Buck #2, ESP32-S3, PCA9685, MPU-6050, and OLED together.",
        "2. PCA9685 VCC = 3.3V: Power PCA9685 logic VCC from ESP32 3.3V so I2C stays at 3.3V. Only V+ terminal gets 5.2V.",
        "3. /OE KILL-SWITCH: Add a 10k pull-up resistor from PCA9685 /OE to 3.3V so servos stay disabled during ESP32 reset.",
        "4. RESERVED PINS: Do NOT use GPIOs 4-13, 15-18, 38-40, or 48 (reserved for ESP32-S3-CAM camera & OPI PSRAM).",
    ]
    for w in warnings:
        pdf.multi_cell(0, 5.2, w)
        pdf.ln(1)

    # =========================================================================
    # PAGE 3: 3D PRINTING GUIDELINES & PRE-FLIGHT CHECKLIST
    # =========================================================================
    pdf.add_page()
    pdf.section_title("5. 3D Printing Guidelines (cad/stl/*.stl)")

    print_rows = [
        ("Setting / Part", "Recommended Value", "Notes"),
        ("Material", "PLA+ or PETG", "Avoid brittle standard PLA for hip/ankle clevises."),
        ("Layer Height", "0.20 mm (0.16 mm for hips/thighs)", "Finer layers improve MG90S servo pocket tolerances."),
        ("Walls / Perimeters", "3 - 4 perimeters", "Critical for M2/M3 clevis screw strength."),
        ("Infill", "25-35% Gyroid (legs/torso), 15-20% (head/arms)", "Keeps center of mass low and torso rigid."),
        ("Supports", "Tree supports (touching buildplate only)", "Needed for clevis overhangs & head_shell cutouts."),
        ("L/R Mirroring", "Use *_L.stl and *_R.stl files", "Exact mirrored geometry for left/right legs."),
        ("Foot Traction", "Print flat_foot_L/R.stl flat on bed", "Add thin rubber/foam tape on sole for floor grip."),
    ]
    p_col_w = [42, 62, 86]
    for r_idx, row in enumerate(print_rows):
        is_hdr = (r_idx == 0)
        pdf.set_font("Helvetica", "B" if is_hdr else "", 8)
        if is_hdr:
            pdf.set_fill_color(30, 60, 110)
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_fill_color(245, 248, 252) if r_idx % 2 == 0 else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(20, 20, 20)
        y_start = pdf.get_y()
        for c_idx, val in enumerate(row):
            pdf.set_xy(10 + sum(p_col_w[:c_idx]), y_start)
            pdf.cell(p_col_w[c_idx], 6.5, val, border=1, fill=True)
        pdf.ln()

    pdf.ln(6)
    pdf.section_title("6. Pre-Flight Hardware & Firmware Verification Checklist")
    pdf.set_font("Helvetica", "", 8.5)
    checks = [
        "[ ] Dry-fit one MG90S into hip_bracket_L.stl; lightly file pocket if tight (never force).",
        "[ ] Verify Buck #1 outputs 5.00V and Buck #2 outputs 5.20V BEFORE connecting ESP32 or servos.",
        "[ ] Flash firmware/ via PlatformIO (pio run -t upload) with CALIBRATION_MODE = true first.",
        "[ ] Remove servo horns, power on, and center all 10 servos via USB-C Serial Monitor (115200 baud).",
        "[ ] Attach servo horns at 0-deg neutral pose, then set CALIBRATION_MODE = false and re-flash.",
        "[ ] Keep robot still for 1 second on boot for MPU-6050 gyro bias calibration.",
        "[ ] Test 45-deg tilt safety cutoff (servos disable) and tap TTP223 head sensor to recover.",
    ]
    for c in checks:
        pdf.cell(0, 6, c, ln=True)

    pdf.output(str(OUT_PDF))
    print(f"Generated: {OUT_PDF} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    build_pdf()
