#!/usr/bin/env python3
"""
Generate a 100% exact, pin-to-pin connected circuit diagram PNG for Mini-ToddlerBot.
Output: cad/mini_toddlerbot_circuit_diagram.png
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_PNG = Path(__file__).resolve().parent / "mini_toddlerbot_circuit_diagram.png"
W, H = 1800, 1100


def get_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_box(draw, x, y, w, h, title, lines, fill, border=(35, 45, 65)):
    draw.rectangle([x, y, x + w, y + h], fill=fill, outline=border, width=3)
    draw.rectangle([x, y, x + w, y + 36], fill=border)
    f_title = get_font(18, bold=True)
    f_body = get_font(15, bold=False)
    draw.text((x + 12, y + 8), title, fill=(255, 255, 255), font=f_title)
    cy = y + 46
    for line in lines:
        draw.text((x + 12, cy), line, fill=(20, 25, 35), font=f_body)
        cy += 24


def wire(draw, pts, color, width=4, dot_start=False, dot_end=False):
    draw.line(pts, fill=color, width=width, joint="curve")
    r = 6
    if dot_start:
        sx, sy = pts[0]
        draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=color)
    if dot_end:
        ex, ey = pts[-1]
        draw.ellipse([ex - r, ey - r, ex + r, ey + r], fill=color)


def main():
    img = Image.new("RGB", (W, H), (250, 252, 255))
    draw = ImageDraw.Draw(img)

    f_hdr = get_font(26, bold=True)
    f_sub = get_font(16, bold=False)
    f_lbl = get_font(14, bold=True)

    # Header
    draw.rectangle([0, 0, W, 72], fill=(20, 28, 42))
    draw.text((30, 14), "Mini-ToddlerBot (10-DOF ESP32-S3-CAM) — Exact Wiring & Circuit Schematic", fill=(255, 255, 255), font=f_hdr)
    draw.text((30, 45), "Conflict-Free N16R8 Pinout | Dual-Buck Power | Common GND | 400 kHz I2C Bus", fill=(180, 205, 240), font=f_sub)

    # Colors
    C_VBAT = (200, 30, 30)      # Red: Battery / 5V
    C_3V3  = (230, 120, 0)      # Orange: 3.3V Logic
    C_GND  = (30, 30, 30)       # Black: Common GND
    C_SDA  = (20, 110, 220)     # Blue: I2C SDA (GPIO 21)
    C_SCL  = (20, 160, 80)      # Green: I2C SCL (GPIO 14)
    C_SIG  = (140, 40, 180)     # Purple: Digital/ADC Signals

    # ---------------- LEFT: POWER DISTRIBUTION ----------------
    draw_box(draw, 40, 120, 250, 140, "2S LiPo Battery", [
        "7.4V Nominal (8.4V Max)",
        "VBAT (+)  ---> Bus",
        "GND  (-)  ---> Common GND",
    ], fill=(255, 235, 230))

    draw_box(draw, 370, 110, 280, 110, "Buck #1: MP1584EN", [
        "IN+ / IN-  <-- 2S LiPo",
        "OUT+ = 5.00V (3A)",
        "Feeds ESP32 5V / VIN",
    ], fill=(230, 248, 230))

    draw_box(draw, 370, 250, 280, 110, "Buck #2: XL4015", [
        "IN+ / IN-  <-- 2S LiPo",
        "OUT+ = 5.20V (5A+)",
        "Feeds PCA9685 V+ Rail",
    ], fill=(230, 248, 230))

    draw_box(draw, 370, 390, 280, 120, "Battery ADC Divider", [
        "VBAT -> [10k] -> Node",
        "Node -> [4.7k] -> GND",
        "Node -> ESP32 GPIO 1",
    ], fill=(255, 248, 215))

    # LiPo -> Bucks & Divider (VBAT Red)
    wire(draw, [(290, 175), (330, 175), (330, 155), (370, 155)], C_VBAT, dot_start=True)
    wire(draw, [(330, 175), (330, 295), (370, 295)], C_VBAT, dot_start=True)
    wire(draw, [(330, 295), (330, 435), (370, 435)], C_VBAT, dot_start=True)

    # ---------------- CENTER: ESP32-S3-CAM ----------------
    draw_box(draw, 740, 140, 340, 460, "ESP32-S3-CAM (N16R8)", [
        "5V / VIN  <-- Buck #1 (5.00V)",
        "GND       <-- Common GND",
        "3.3V OUT  --> Logic Rail",
        "",
        "GPIO 1    <-- Batt ADC Divider",
        "GPIO 21   <-> I2C SDA (400kHz)",
        "GPIO 14   --> I2C SCL (400kHz)",
        "GPIO 42   --> PCA9685 /OE",
        "GPIO 41   <-- TTP223 Touch",
        "GPIO 47   --> Piezo Buzzer (+)",
        "",
        "Reserved (DO NOT USE):",
        "4-13, 15-18, 38-40, 48",
    ], fill=(225, 238, 255))

    # Buck #1 -> ESP32 5V
    wire(draw, [(650, 165), (740, 165)], C_VBAT, dot_end=True)
    draw.text((662, 145), "5.00V", fill=C_VBAT, font=f_lbl)

    # Divider -> ESP32 GPIO 1
    wire(draw, [(650, 450), (695, 450), (695, 290), (740, 290)], C_SIG, dot_end=True)
    draw.text((656, 430), "ADC", fill=C_SIG, font=f_lbl)

    # ---------------- RIGHT: PERIPHERALS ----------------
    draw_box(draw, 1220, 100, 520, 200, "PCA9685 16-Ch PWM (I2C: 0x40)", [
        "VCC = 3.3V (NEVER 5V!)   |   V+ = 5.20V (Buck #2)",
        "SDA = GPIO 21   |   SCL = GPIO 14",
        "/OE = GPIO 42 (+10k pull-up to 3.3V)",
        "Ch 0-4: Left Leg (Hip Yaw/Roll/Pitch, Knee, Ankle)",
        "Ch 5-9: Right Leg  |  Ch 10-11: L/R Arms (10x MG90S)",
    ], fill=(238, 242, 255))

    draw_box(draw, 1220, 330, 520, 130, "MPU-6050 6-Axis IMU (I2C: 0x68)", [
        "VCC = 3.3V   |   GND = Common GND",
        "SDA = GPIO 21   |   SCL = GPIO 14",
        "Mounted flat on torso (200-sample gyro cal on boot)",
    ], fill=(235, 255, 240))

    draw_box(draw, 1220, 490, 520, 130, "0.96\" SSD1306 OLED (I2C: 0x3C)", [
        "VCC = 3.3V   |   GND = Common GND",
        "SDA = GPIO 21   |   SCL = GPIO 14",
        "Head faceplate (throttled to ~10 Hz)",
    ], fill=(255, 240, 248))

    draw_box(draw, 1220, 650, 520, 115, "TTP223 Touch Sensor (Head Pat)", [
        "VCC = 3.3V   |   GND = Common GND",
        "SIG = GPIO 41 (Pat / 45-deg Fall Recovery)",
    ], fill=(255, 248, 225))

    draw_box(draw, 1220, 795, 520, 115, "Active Piezo Buzzer", [
        "(+) = GPIO 47 (Non-blocking millis() chirps)",
        "(-) = Common GND",
    ], fill=(255, 248, 225))

    # Buck #2 (5.20V) -> PCA9685 V+
    wire(draw, [(650, 305), (710, 305), (710, 80), (1180, 80), (1180, 155), (1220, 155)], C_VBAT, dot_end=True)
    draw.text((880, 60), "5.20V Servo Power Rail (Buck #2 XL4015)", fill=C_VBAT, font=f_lbl)

    # ESP32 3.3V Rail -> PCA9685, MPU6050, OLED, TTP223
    wire(draw, [(1080, 238), (1120, 238), (1120, 705), (1220, 705)], C_3V3, dot_start=True)
    wire(draw, [(1120, 175), (1220, 175)], C_3V3, dot_start=True, dot_end=True)
    wire(draw, [(1120, 385), (1220, 385)], C_3V3, dot_start=True, dot_end=True)
    wire(draw, [(1120, 545), (1220, 545)], C_3V3, dot_start=True, dot_end=True)
    draw.text((1126, 155), "3.3V", fill=C_3V3, font=f_lbl)

    # I2C SDA (GPIO 21) -> PCA9685, MPU6050, OLED
    wire(draw, [(1080, 314), (1150, 314), (1150, 570), (1220, 570)], C_SDA, dot_start=True, dot_end=True)
    wire(draw, [(1150, 200), (1220, 200)], C_SDA, dot_start=True, dot_end=True)
    wire(draw, [(1150, 410), (1220, 410)], C_SDA, dot_start=True, dot_end=True)
    draw.text((1156, 316), "SDA", fill=C_SDA, font=f_lbl)

    # I2C SCL (GPIO 14) -> PCA9685, MPU6050, OLED
    wire(draw, [(1080, 338), (1175, 338), (1175, 595), (1220, 595)], C_SCL, dot_start=True, dot_end=True)
    wire(draw, [(1175, 225), (1220, 225)], C_SCL, dot_start=True, dot_end=True)
    wire(draw, [(1175, 435), (1220, 435)], C_SCL, dot_start=True, dot_end=True)
    draw.text((1180, 340), "SCL", fill=C_SCL, font=f_lbl)

    # GPIO 42 -> PCA9685 /OE
    wire(draw, [(1080, 362), (1200, 362), (1200, 250), (1220, 250)], C_SIG, dot_start=True, dot_end=True)
    draw.text((1086, 365), "/OE (42)", fill=C_SIG, font=f_lbl)

    # GPIO 41 <- TTP223 Touch
    wire(draw, [(1080, 386), (1100, 386), (1100, 730), (1220, 730)], C_SIG, dot_start=True, dot_end=True)

    # GPIO 47 -> Buzzer (+)
    wire(draw, [(1080, 410), (1090, 410), (1090, 850), (1220, 850)], C_SIG, dot_start=True, dot_end=True)

    # ---------------- BOTTOM: COMMON GROUND BUS ----------------
    gnd_y = 970
    wire(draw, [(165, 260), (165, gnd_y), (1480, gnd_y)], C_GND, width=5, dot_start=True)
    wire(draw, [(510, 220), (510, gnd_y)], C_GND, dot_start=True, dot_end=True)
    wire(draw, [(510, 360), (510, gnd_y)], C_GND, dot_start=True, dot_end=True)
    wire(draw, [(510, 510), (510, gnd_y)], C_GND, dot_start=True, dot_end=True)
    wire(draw, [(910, 600), (910, gnd_y)], C_GND, dot_start=True, dot_end=True)
    wire(draw, [(1480, 910), (1480, gnd_y)], C_GND, dot_start=True, dot_end=True)
    draw.text((760, gnd_y + 12), "COMMON GROUND (GND) BUS — All Modules & Bucks Connected", fill=C_GND, font=get_font(17, bold=True))

    # Legend
    lx, ly = 40, 1025
    legend = [
        ("VBAT / 5V Power", C_VBAT),
        ("3.3V Logic", C_3V3),
        ("Common GND", C_GND),
        ("I2C SDA (GPIO 21)", C_SDA),
        ("I2C SCL (GPIO 14)", C_SCL),
        ("Signals (/OE, Touch, Buzzer, ADC)", C_SIG),
    ]
    for label, col in legend:
        draw.rectangle([lx, ly, lx + 26, ly + 16], fill=col)
        draw.text((lx + 34, ly - 1), label, fill=(20, 20, 20), font=f_lbl)
        lx += 275

    img.save(str(OUT_PNG))
    print(f"Generated: {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
