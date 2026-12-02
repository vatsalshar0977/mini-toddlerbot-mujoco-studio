#!/usr/bin/env python3
"""
Generate multi-view internal placement diagram PNG for Mini-ToddlerBot.
Output: cad/mini_toddlerbot_internal_layout.png
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_PNG = Path(__file__).resolve().parent / "mini_toddlerbot_internal_layout.png"
W, H = 1800, 1000


def get_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def box(draw, x, y, w, h, label, fill, border=(30, 40, 60), text_col=(15, 20, 30), font_size=14):
    draw.rectangle([x, y, x + w, y + h], fill=fill, outline=border, width=2)
    f = get_font(font_size, bold=True)
    lines = label.split("\n")
    ty = y + (h - len(lines) * (font_size + 4)) // 2
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=f)
        tw = bbox[2] - bbox[0]
        draw.text((x + (w - tw) // 2, ty), line, fill=text_col, font=f)
        ty += font_size + 4


def main():
    img = Image.new("RGB", (W, H), (248, 250, 254))
    draw = ImageDraw.Draw(img)

    f_hdr = get_font(26, bold=True)
    f_sub = get_font(16, bold=False)
    f_sec = get_font(20, bold=True)

    # Header
    draw.rectangle([0, 0, W, 72], fill=(20, 28, 42))
    draw.text((30, 14), "Mini-ToddlerBot — Multi-View Internal Component Placement", fill=(255, 255, 255), font=f_hdr)
    draw.text((30, 45), "Exact Fitment Inside head_shell.stl, torso_shell.stl & 10-DOF Limb Clevises", fill=(180, 205, 240), font=f_sub)

    # ================= VIEW 1: FRONT VIEW =================
    draw.text((140, 95), "1. FRONT VIEW", fill=(20, 50, 100), font=f_sec)
    # Head
    draw.rectangle([130, 140, 310, 270], fill=(230, 236, 245), outline=(40, 50, 70), width=3)
    box(draw, 160, 185, 120, 45, "OV2640 Camera\n(Front Slot)", (40, 45, 55), text_col=(255, 255, 255), font_size=13)
    # Neck
    box(draw, 195, 270, 50, 25, "Neck", (200, 210, 225), font_size=12)
    # Torso
    draw.rectangle([90, 295, 350, 535], fill=(230, 236, 245), outline=(40, 50, 70), width=3)
    box(draw, 155, 350, 130, 65, "0.96\" OLED\n(26x14mm Window)", (25, 35, 65), text_col=(120, 220, 255), font_size=13)
    # Arms
    box(draw, 35, 305, 50, 165, "L Arm\nMG90S\n(Ch 10)", (255, 235, 210), font_size=12)
    box(draw, 355, 305, 50, 165, "R Arm\nMG90S\n(Ch 11)", (255, 235, 210), font_size=12)
    # Legs
    box(draw, 110, 535, 85, 70, "L Hip\nCh 0,1", (220, 245, 225), font_size=12)
    box(draw, 245, 535, 85, 70, "R Hip\nCh 5,6", (220, 245, 225), font_size=12)
    box(draw, 115, 605, 75, 130, "L Thigh\nCh 2,3", (220, 245, 225), font_size=12)
    box(draw, 250, 605, 75, 130, "R Thigh\nCh 7,8", (220, 245, 225), font_size=12)
    box(draw, 100, 735, 105, 45, "L Foot (Ch 4)", (210, 230, 250), font_size=12)
    box(draw, 235, 735, 105, 45, "R Foot (Ch 9)", (210, 230, 250), font_size=12)

    # ================= VIEW 2: SIDE CUTAWAY =================
    draw.text((660, 95), "2. SIDE CUTAWAY (INTERNAL)", fill=(20, 50, 100), font=f_sec)
    # Head cutaway
    draw.rectangle([660, 140, 880, 270], fill=(242, 245, 250), outline=(40, 50, 70), width=3)
    box(draw, 680, 146, 180, 26, "TTP223 Touch (Top Roof)", (255, 245, 200), font_size=12)
    box(draw, 700, 185, 150, 65, "ESP32-S3-CAM\n(42x50mm Cavity)", (210, 230, 255), font_size=13)
    draw.text((888, 205), "<- Lens Front", fill=(200, 40, 40), font=get_font(13, bold=True))

    # Torso cutaway
    draw.rectangle([620, 295, 920, 635], fill=(242, 245, 250), outline=(40, 50, 70), width=3)
    box(draw, 632, 315, 45, 180, "PCA\n9685\nBack\nWall", (225, 235, 255), font_size=12)
    box(draw, 700, 320, 130, 60, "XL4015 + MP1584EN\n(Upper Bucks)", (225, 248, 225), font_size=12)
    box(draw, 700, 405, 130, 45, "MPU-6050 Tray\n(z=44mm Flat)", (255, 230, 230), font_size=12)
    box(draw, 875, 365, 35, 90, "O\nL\nE\nD", (25, 35, 65), text_col=(120, 220, 255), font_size=12)
    box(draw, 650, 515, 230, 95, "2S LiPo Battery Bay\n(Bottom: 45x59x22mm)", (255, 225, 210), font_size=13)
    draw.text((620, 650), "Back (-X)                                    Front (+X)", fill=(80, 80, 80), font=get_font(13, bold=True))

    # ================= VIEW 3: TOP-DOWN TORSO =================
    draw.text((1200, 95), "3. TOP-DOWN TORSO (59x84mm)", fill=(20, 50, 100), font=f_sec)
    draw.rectangle([1180, 150, 1660, 550], fill=(242, 245, 250), outline=(40, 50, 70), width=4)
    # Front OLED
    box(draw, 1340, 155, 160, 30, "Front OLED Window", (25, 35, 65), text_col=(120, 220, 255), font_size=12)
    # Back PCA9685
    box(draw, 1240, 505, 360, 38, "PCA9685 (62x25mm) Mounted on Back Wall", (225, 235, 255), font_size=13)
    # Center MPU-6050
    box(draw, 1340, 310, 160, 90, "MPU-6050\n30x30mm Tray\n(Center of Mass)", (255, 230, 230), font_size=13)
    # Left/Right Bucks & Buzzer
    box(draw, 1195, 230, 120, 110, "XL4015\nBuck #2\n(5.20V)", (225, 248, 225), font_size=12)
    box(draw, 1525, 230, 120, 70, "MP1584EN\nBuck #1 (5V)", (225, 248, 225), font_size=12)
    box(draw, 1525, 315, 120, 55, "Piezo Buzzer\n+ Divider", (255, 245, 200), font_size=12)
    # Bottom LiPo indicator
    box(draw, 1250, 420, 340, 65, "2S LiPo (Below Tray at z=14mm)", (255, 225, 210), font_size=13)

    # Bottom summary bar
    draw.rectangle([40, 820, 1760, 960], fill=(235, 242, 252), outline=(40, 90, 170), width=2)
    draw.text((65, 835), "Quick Routing Tip:", fill=(20, 50, 100), font=get_font(18, bold=True))
    tips = (
        "1. Run 4 wires (3.3V, GND, SDA-21, SCL-14) + 1 wire (Touch-41) down through the neck_pan.stl center hole from Head to Torso.\n"
        "2. Keep MPU-6050 flat and rigid on the z=44mm tray so roll/pitch match the 50 Hz balance controller.\n"
        "3. Plug all 10 MG90S servo cables into PCA9685 Ch 0-11 along the back wall before closing the torso."
    )
    draw.text((65, 868), tips, fill=(25, 30, 40), font=get_font(15, bold=False))

    img.save(str(OUT_PNG))
    print(f"Generated: {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
